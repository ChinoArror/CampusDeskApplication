"""Translate Campus Desk task settings to the shared selection scheduler."""

from datetime import datetime, timezone
from pathlib import Path

from app.selection.scheduler import SelectionScheduler
from app.selection.store import SelectionStore
from app.utils.migrate_data import DATA_DIRECTORY

from desktop_ui.gateway import failure, receipt, success


class SerializedScheduler(SelectionScheduler):
    def __init__(self, lock, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.lock = lock

    def tick(self, *, now=None):
        if self.lock.acquire(blocking=False):
            try:
                self.lock_wait_since = None
                super().tick(now=now)
            finally:
                self.lock.release()
        else:
            # Another provider operation holds the lock: scans that come due now run late and say why (W05).
            stamp = self._now() if now is None else now
            self.heartbeat_at = stamp
            if self.lock_wait_since is None:
                self.lock_wait_since = stamp
            for key, due in self.next_scan.items():
                if due <= stamp:
                    self.lock_waited[key] = True


class SelectionAutomation:
    QUEUE = "campus-desk"

    def __init__(self, provider, page, store=None, power=None):
        self.provider = provider
        self.page = page
        self.store = store or SelectionStore(Path(DATA_DIRECTORY) / "campus-desk-selection.sqlite")
        self.power = power  # None uses the Windows sleep inhibitor; offline runs pass a recording adapter.
        self.scheduler = None
        self.restarts = 0
        self.last_restart_reason = None

    def stop(self):
        if self.scheduler:
            self.scheduler.executor.cancel.set()
            self.scheduler.stop()
            self.scheduler = None

    def restore(self):
        provider = self.provider
        if provider.settings is None or provider.account is None:
            return
        saved_batch = provider.settings.value(f"selectionBatch/{provider.account.uuid}", "", type=str)
        if not saved_batch:
            return
        scope = provider.account.uuid, saved_batch
        workflows = getattr(provider, "workflows", None)
        if any(entry["data"].get("enabled") for kind in ("watch", "rush") for entry in self.store.list(*scope, kind))                 or (workflows is not None and workflows.armed(saved_batch)):
            client = provider.selection()
            if client.batch["code"] == saved_batch:
                if self.scheduler and self.scheduler.retry_after == float("inf"):
                    self.stop()
                self._start(client, scope)

    def _start(self, client, scope):
        if self.scheduler and (self.scheduler.account, self.scheduler.batch) == scope:
            if self.scheduler.alive():
                if self.scheduler.retry_after == float("inf"):
                    # An explicit rule re-enable or successful session restore
                    # supplies a newly validated client to the existing thread.
                    self.scheduler.client = client
                    self.scheduler.executor = self.provider._executor(client)
                    self.scheduler.retry_after = 0
                    self.scheduler.blocked_reason = None
                    self.scheduler.next_scan.clear()
                return
            # An existing scheduler whose thread died is replaced, never trusted as healthy (W04).
            self.restarts += 1
            self.last_restart_reason = self.scheduler.last_error or "The scheduler thread had stopped."
            self.provider.report_selection({"phase": "scheduler_restarted", "message": self.last_restart_reason})
        self.stop()
        client.expected_batch = scope[1]
        registration = getattr(self.provider, "registration", None)
        writes = getattr(registration, "writes", None)
        if writes is not None and writes.open_records(scope):
            try:
                registration.reconcile()  # Resolve an interrupted write from the enrolled list; never replay it.
            except Exception:  # noqa: BLE001 - the guard below keeps new writes blocked until it resolves.
                pass

        def reconnect():
            settings = self.provider.settings
            if settings is None or not settings.value("selectionReconnect", False, type=bool):
                return False
            account = self.provider.account
            session = account.session_manager.get_session("course_selection")
            session.invalidate_login()
            self.provider.clients.pop("course_selection", None)
            client.session = self.provider.session("course_selection")
            client.bootstrap()

        self.scheduler = SerializedScheduler(self.provider.lock, self.store, *scope, client,
                                             self.provider._executor(client), progress=self.provider.report_selection,
                                             refresh_client=reconnect, power=self.power)
        if writes is not None:
            self.scheduler.write_guard = lambda: (
                "A previous enrollment write is still being reconciled; no new write is sent until it resolves."
                if writes.open_records(scope) else None)
        workflows = getattr(self.provider, "workflows", None)
        if workflows is not None:
            batch = scope[1]
            self.scheduler.tick_hooks.append(lambda now: workflows.tick(now, batch, client))
            self.scheduler.awake_hooks.append(lambda now: workflows.keep_awake(now, batch))
        self.scheduler.start()

    def call(self, operation, params):
        provider = self.provider
        # Listing persisted rules must not rotate the scheduler's business token.
        client = provider.registration.client if operation == "watchlist.list" else None
        if client is None:
            client = provider.selection()
            if operation == "watchlist.list":
                provider.registration.client = client
        scope = provider.account.uuid, client.batch["code"]
        if provider.settings:
            provider.settings.setValue(f"selectionBatch/{scope[0]}", scope[1])
        area, action = operation.split(".")
        kind = "watch" if area == "watchlist" else "rush"
        if kind == "watch":
            if action == "status":
                return success(self.watch_status(scope))
            return self._watch(action, params, client, scope)
        return self._queue(action, params, client, scope)

    def watch_status(self, scope, now=None):
        """Status envelope for every watch rule of the scope (W02, W03)."""
        import time as _time

        now = _time.time() if now is None else now
        scheduler = self.scheduler if self.scheduler and (self.scheduler.account, self.scheduler.batch) == scope \
            else None
        alive = bool(scheduler and scheduler.alive())
        heartbeat = scheduler.heartbeat_at if scheduler else None
        items = []
        for entry in self.store.list(*scope, "watch"):
            task = entry["data"]
            target = task["targets"][0]
            state = task.get("state") or ("armed" if task.get("enabled") else "paused")
            reason = task.get("blocked_reason")
            if not task.get("enabled") and state not in ("verified", "expired", "unknown_result"):
                state = "paused" if task.get("status") != "expired" else "expired"
            elif task.get("enabled"):
                if scheduler is None:
                    state, reason = "stopped", "The scheduler is not running. Sign in or choose Resume."
                elif not alive:
                    state, reason = "stalled", f"The scheduler stopped: {scheduler.last_error or 'no heartbeat'}"
                elif scheduler.retry_after > now:
                    state = "auth_required" if scheduler.retry_after == float("inf") else "backoff"
                    reason = scheduler.blocked_reason or "Waiting before the next attempt"
                elif scheduler.lock_wait_since is not None and now - scheduler.lock_wait_since > 2:
                    reason = (f"Waiting for another operation to finish "
                              f"({round(now - scheduler.lock_wait_since)} s)")
            next_scan = task.get("next_scan_at")
            if scheduler is not None and task.get("enabled") and scheduler.retry_after > now and \
                    scheduler.retry_after != float("inf"):
                next_scan = max(next_scan or 0, scheduler.retry_after)
            items.append({
                "task_id": entry["key"], "section_id": target["class_id"], "course": target.get("course_name") or "",
                "account_key": scope[0], "batch": scope[1], "term": None, "enabled": bool(task.get("enabled")),
                "scheduler_alive": alive, "state": state, "configured_interval_seconds": task.get("interval_seconds"),
                "last_attempt_at": stamp(task.get("last_attempt_at") or task.get("last_scan_at")),
                "last_success_at": stamp(task.get("last_success_at")), "next_scan_at": stamp(next_scan),
                "observed_interval_seconds": task.get("observed_interval_seconds"),
                "current_capacity": task.get("current_capacity"), "current_enrolled": task.get("current_enrolled"),
                "last_error": task.get("last_error"), "heartbeat_at": stamp(heartbeat), "blocked_reason": reason,
                "starts_at": task.get("start_at"), "ends_at": task.get("end_at"),
                "keep_awake": bool(task.get("prevent_sleep", True)),
            })
        return {"items": items, "scheduler_alive": alive, "heartbeat_at": stamp(heartbeat),
                "restarts": self.restarts, "last_restart_reason": self.last_restart_reason,
                "keep_awake_active": bool(scheduler and getattr(scheduler.power, "active", False)),
                "checked_at": stamp(now)}

    def _target(self, key, client):
        cached = self.provider.section_cache.get(key)
        if not cached or cached[0] != client.batch["code"]:
            return None
        section = cached[1]
        return {field: section[field] for field in ("class_id", "category", "course_number", "course_name", "credit")}

    def _watch(self, action, params, client, scope):
        if action == "list":
            envelope = {item["task_id"]: item for item in self.watch_status(scope)["items"]}
            rows = []
            for entry in self.store.list(*scope, "watch"):
                task = entry["data"]
                target = task["targets"][0]
                checked = task.get("last_scan_at")
                alternatives = len(task["targets"]) - 1
                course = (target["course_name"] or "") + (f" (+{alternatives} alternative"
                                                          f"{'s' if alternatives > 1 else ''})" if alternatives else "")
                state = envelope.get(entry["key"], {})
                capacity, enrolled = state.get("current_capacity"), state.get("current_enrolled")
                rows.append({"id": entry["key"], "section_id": target["class_id"], "course": course,
                             "observed_interval_seconds": task.get("observed_interval_seconds"),
                             "enabled": task["enabled"], "status": status(task), "interval_seconds": task["interval_seconds"],
                             "starts_at": task["start_at"], "ends_at": task["end_at"], "keep_awake": task["prevent_sleep"],
                             "last_checked_at": datetime.fromtimestamp(checked, timezone.utc).isoformat() if checked else None,
                             # Status envelope (W03): attempt versus confirmed success, next due time and seats.
                             "state": STATE_LABELS.get(state.get("state"), str(state.get("state") or "").capitalize()),
                             "last_attempt_at": state.get("last_attempt_at"), "last_success_at": state.get("last_success_at"),
                             "next_scan_at": state.get("next_scan_at"),
                             "seats": f"{enrolled} of {capacity}" if capacity is not None and enrolled is not None else None,
                             "blocked_reason": state.get("blocked_reason"), "last_error": state.get("last_error"),
                             "heartbeat_at": state.get("heartbeat_at"), "scheduler_alive": state.get("scheduler_alive")})
            data = self.page(rows, params)
            if data.get("ok"):
                alive = bool(self.scheduler and self.scheduler.alive())
                data["data"]["meta"] = {"running": alive or any(row["enabled"] for row in rows)}
            return data
        key = params.get("section_id") or params["id"]
        task = self.store.get(*scope, "watch", key)
        if action == "remove":
            self.store.remove(*scope, "watch", key)
            return success(receipt(key))
        if action == "add":
            target = self._target(key, client)
            if target is None:
                return failure("not_found", "error.not_found")
            if task:
                return success(receipt(key))
            # Another section of a course already watched becomes its next ordered alternative.
            group = next((entry for entry in self.store.list(*scope, "watch")
                          if entry["data"]["targets"][0]["course_number"] == target["course_number"]), None)
            if group is not None:
                targets = group["data"]["targets"]
                if all(item["class_id"] != key for item in targets):
                    targets.append(target)
                    self.store.put(*scope, "watch", group["key"], group["data"])
                return success(receipt(group["key"]))
            task = {"targets": [target]}
        elif task is None:
            return failure("not_found", "error.not_found")
        if params["starts_at"] and params["ends_at"] and instant(params["starts_at"]) >= instant(params["ends_at"]):
            return failure("invalid_state", "error.task_dates")
        enabled = params.get("enabled", False)
        task.update(enabled=enabled, interval_seconds=params["interval_seconds"], start_at=params["starts_at"],
                    end_at=params["ends_at"], prevent_sleep=params["keep_awake"], status="armed" if enabled else "paused")
        self.store.put(*scope, "watch", key, task)
        if enabled:
            self._start(client, scope)
        return success(receipt(key))

    def _queue(self, action, params, client, scope):
        task = self.store.get(*scope, "rush", self.QUEUE) or {"enabled": False, "candidates": [],
            "start_at": None, "end_at": None, "prevent_sleep": True, "status": "draft", "policy": {}}
        candidates = task["candidates"]
        policy = task["policy"]
        if action == "list":
            rows = [{"id": item["class_id"], "section_id": item["class_id"], "course": item["course_name"] or "",
                     "priority": item["priority"], "enabled": task["enabled"], "status": status(task),
                     "starts_at": task["start_at"], "ends_at": task["end_at"], "keep_awake": task["prevent_sleep"],
                     "max_enrollments": policy.get("max_success", 1), "credit_limit": policy.get("max_total_credits"),
                     "stop_on_failure": policy.get("on_other") == "stop"}
                    for item in sorted(candidates, key=lambda row: row["priority"])]
            return self.page(rows, params)
        key = params.get("section_id") or params["id"]
        if action == "test":
            # Read-only connection check; Test enrollment is a separate, confirmed write.
            return self.provider.registration.check_connection({"id": key})
        if action in ("add", "remove") and task["enabled"]:
            return failure("invalid_state", "error.queue_armed")
        if action == "add":
            target = self._target(key, client)
            if target is None:
                return failure("not_found", "error.not_found")
            candidates[:] = [item for item in candidates if item["class_id"] != key]
            candidates.append(dict(target, priority=params["priority"]))
        elif action == "remove":
            candidates[:] = [item for item in candidates if item["class_id"] != key]
        elif action == "configure":
            if params["enabled"] and not params["starts_at"]:
                return failure("invalid_state", "error.task_dates")
            if params["ends_at"] and params["starts_at"] and instant(params["ends_at"]) <= instant(params["starts_at"]):
                return failure("invalid_state", "error.task_dates")
            if params["enabled"] and instant(params["starts_at"]) <= datetime.now(timezone.utc):
                return failure("invalid_state", "error.task_future")
            groups = {}
            for item in sorted(candidates, key=lambda row: row["priority"]):
                groups.setdefault(item["course_number"], []).append(item)
            mode = "stop" if params["stop_on_failure"] else "next_course"
            task.update(enabled=params["enabled"], start_at=params["starts_at"], end_at=params["ends_at"],
                        prevent_sleep=params["keep_awake"], status="armed" if params["enabled"] else "paused",
                        groups=[{"targets": group} for group in groups.values()],
                        policy={"max_success": params["max_enrollments"], "max_total_credits": params["credit_limit"],
                                "on_full": "stop" if params["stop_on_failure"] else "next_teacher",
                                "on_conflict": mode, "on_other": mode})
        self.store.put(*scope, "rush", self.QUEUE, task)
        if task["enabled"]:
            self._start(client, scope)
        return success(receipt(key))


STATE_LABELS = {
    "waiting_start": "Waiting for start", "scanning": "Scanning", "waiting_interval": "Waiting for interval",
    "full": "Full", "vacancy_found": "Vacancy found", "submitting": "Submitting", "verified": "Verified",
    "auth_required": "Sign-in required", "backoff": "Retrying after a pause", "retry": "Read failed; retrying",
    "paused": "Paused", "stopped": "Stopped", "stalled": "Scheduler stalled", "expired": "Expired",
    "unknown": "Unknown availability", "unknown_result": "Result unknown; review", "blocked": "Blocked",
    "skipped": "Skipped", "armed": "Armed",
}


def stamp(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return str(value)


def instant(value):
    return datetime.fromisoformat(value)


def status(task):
    return str(task.get("status") or ("armed" if task["enabled"] else "paused")).replace("_", " ").capitalize()
