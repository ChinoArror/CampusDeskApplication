"""Local waitlist scanning and scheduled rush execution."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime
from typing import Any, Callable

from .client import SelectionAuthRequired
from .power import SleepInhibitor
from .rules import run_groups


_FLAGS = {"1": True, "true": True, "yes": True, "0": False, "false": False, "no": False}


def count_value(value: Any) -> int | None:
    """A seat count, or None when the service sent nothing usable."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return int(number) if number >= 0 and number.is_integer() else None


def vacancy_state(section: dict[str, Any]) -> str:
    """Shared, conservative availability rule (W06): "open", "full" or "unknown".

    `isFull` may arrive as a string, number or boolean. A full flag wins. Counts
    that show every seat taken also win over an open flag. Without a usable
    flag, counts decide; without either, the state is unknown and never open.
    """
    raw = section.get("isFull")
    if isinstance(raw, bool):
        full = raw
    elif isinstance(raw, (int, float)):
        full = {1: True, 0: False}.get(int(raw)) if float(raw).is_integer() else None
    elif raw is None:
        full = None
    else:
        full = _FLAGS.get(str(raw).strip().casefold())
    capacity, selected = count_value(section.get("classCapacity")), count_value(section.get("numberOfSelected"))
    counted = capacity is not None and selected is not None and capacity > 0
    if full is True or (counted and selected >= capacity):
        return "full"
    if full is False or counted:
        return "open"
    return "unknown"


class SelectionScheduler:
    def __init__(self, store, account: str, batch: str, client, executor, *,
                 progress: Callable[[dict[str, Any]], None] | None = None,
                 refresh_client: Callable[[], None] | None = None,
                 health_enabled: Callable[[], bool] | None = None,
                 power: SleepInhibitor | None = None, query_gap: float = 1.0,
                 clock: Callable[[], float] = time.time):
        self.store = store
        self.account = account
        self.batch = batch
        self.client = client
        self.executor = executor
        self.progress = progress or (lambda _: None)
        self.refresh_client = refresh_client
        self.health_enabled = health_enabled or (lambda: False)
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.next_scan: dict[str, float] = {}
        self.retry_after = 0.0
        self.retry_delay = 15.0
        self.health_next = 0.0
        # Keep-awake is requested only while eligible work is actually active (S04).
        self.power = power or SleepInhibitor(enabled=True)
        # One shared minimum gap between capacity queries across every watch task (S11).
        self.query_gap = query_gap
        self.last_query = 0.0
        self.clock = clock
        self.last_tick: float | None = None
        # Extra work driven by the same clock and lock, e.g. registration workflows: hook(now).
        self.tick_hooks: list[Callable[[float], None]] = []
        self.awake_hooks: list[Callable[[float], bool]] = []
        # Watch status envelope (W02-W05): heartbeat, blocking reasons and deferred scans.
        self.heartbeat_at: float | None = None
        self.blocked_reason: str | None = None
        self.stopped_reason: str | None = None
        self.last_error: str | None = None
        self.lock_wait_since: float | None = None
        self.delays: dict[str, str] = {}
        self.lock_waited: dict[str, bool] = {}
        self.write_guard: Callable[[], str | None] | None = None

    def _emit(self, phase: str, **kwargs) -> None:
        self.progress({"phase": phase, **kwargs})

    def _safe_error(self, error: Exception) -> str:
        message = str(error)
        number = str(getattr(self.client, "number", "") or "")
        return message.replace(number, '<\u5b66\u53f7>') if number else message

    @staticmethod
    def _timestamp(value: Any) -> float | None:
        if not value:
            return None
        try:
            if isinstance(value, (int, float)):
                return float(value)
            return datetime.fromisoformat(str(value)).timestamp()
        except ValueError:
            return None

    @classmethod
    def _due(cls, value: Any, now: float) -> bool:
        timestamp = cls._timestamp(value)
        return timestamp is None or timestamp <= now

    def _active_tasks(self) -> list[dict[str, Any]]:
        return [entry["data"] for kind in ("watch", "rush")
                for entry in self.store.list(self.account, self.batch, kind)
                if entry["data"].get("enabled")]

    INACTIVE = {"paused", "draft", "waiting_auth", "needs_review", "finished", "missed", "expired", "selected",
                "imported_needs_review", "exported_needs_review"}

    def eligible_for_keep_awake(self, now: float | None = None) -> bool:
        """True only when an enabled keep-awake task is inside its window and can act now."""
        now = self._now() if now is None else now
        if now < self.retry_after or self.stop_event.is_set():
            return False
        try:
            if any(hook(now) for hook in self.awake_hooks):
                return True
        except Exception as exc:  # noqa: BLE001 - a hook failure must not stop the scheduler loop.
            self._emit("keep_awake_error", message=str(exc))
        for kind in ("watch", "rush"):
            for entry in self.store.list(self.account, self.batch, kind):
                task = entry["data"]
                if not task.get("enabled") or not task.get("prevent_sleep", True):
                    continue
                if str(task.get("status") or "") in self.INACTIVE:
                    continue
                if not self._due(task.get("start_at"), now):
                    continue  # Armed future work must not hold the machine awake.
                if task.get("end_at") and self._due(task["end_at"], now):
                    continue
                return True
        return False

    def _now(self) -> float:
        return self.clock() + getattr(self.client, "server_offset_seconds", 0.0)

    def alive(self) -> bool:
        return bool(self.thread and self.thread.is_alive() and not self.stop_event.is_set())

    def tick(self, *, now: float | None = None) -> None:
        now = self._now() if now is None else now
        self.heartbeat_at = now
        if self.last_tick is not None and now - self.last_tick > 120:
            # The machine slept or the process stalled: rescan watch targets before acting.
            self.next_scan.clear()
            self._emit("resumed_after_gap", gap_seconds=round(now - self.last_tick, 1))
        self.last_tick = now
        if now < self.retry_after or self.stop_event.is_set():
            return
        if self.health_enabled() and now >= self.health_next:
            self.health_next = now + 60
            try:
                self.client.student_status()
                self.retry_delay = 15.0
            except SelectionAuthRequired:
                self._auth_pause(now)
                return
            except Exception as exc:
                self._emit("health_error", message=str(exc))
        for hook in self.tick_hooks:
            try:
                hook(now)
            except SelectionAuthRequired:
                self._auth_pause(now)
                return
        for entry in self.store.list(self.account, self.batch, "rush"):
            task = entry["data"]
            if not task.get("enabled") or not self._due(task.get("start_at"), now):
                continue
            start_time = self._timestamp(task.get("start_at"))
            if task.get("status") == "running":
                task.update(enabled=False, status="needs_review")
                self.store.put(self.account, self.batch, "rush", entry["key"], task)
                self._emit("rush_needs_review", key=entry["key"])
                continue
            if start_time is None or now - start_time > 10:
                task.update(enabled=False, status="missed")
                self.store.put(self.account, self.batch, "rush", entry["key"], task)
                self._emit("rush_missed", key=entry["key"])
                continue
            if task.get("end_at") and self._due(task["end_at"], now):
                task.update(enabled=False, status="expired")
                self.store.put(self.account, self.batch, "rush", entry["key"], task)
                continue
            try:
                self.client.bootstrap()
            except SelectionAuthRequired:
                self._auth_pause(now)
                return
            if self.client.batch.get("canSelect") != "1":
                self._emit("rush_waiting_open", key=entry["key"])
                continue
            self._emit("rush_started", key=entry["key"])
            task["status"] = "running"
            self.store.put(self.account, self.batch, "rush", entry["key"], task)
            if self.stop_event.is_set():
                return
            try:
                operation_started = time.perf_counter()
                result = run_groups(self.executor, task.get("groups") or [], progress=self.progress,
                                    policy=task.get("policy"))
            except SelectionAuthRequired:
                task["status"] = "waiting_auth"
                self.store.put(self.account, self.batch, "rush", entry["key"], task)
                self._auth_pause(now)
                return
            except Exception as exc:
                task.update(enabled=False, status="needs_review", error=self._safe_error(exc))
                self.store.put(self.account, self.batch, "rush", entry["key"], task)
                self._emit("rush_needs_review", key=entry["key"], message=self._safe_error(exc))
                return
            uncertain = any(attempt.get("result") in ("uncertain", "timeout", "cancelled")
                            for group in result for attempt in group.get("attempts") or [])
            total_ms = round((time.perf_counter() - operation_started) * 1000, 3)
            task.update(enabled=False, status="needs_review" if uncertain else "finished", result=result)
            self.store.put(self.account, self.batch, "rush", entry["key"], task)
            self.store.put(self.account, self.batch, "operation", str(uuid.uuid4()),
                           {"kind": "rush", "task": entry["key"], "time": now,
                            "total_ms": total_ms, "result": result})
            self._emit("rush_finished", key=entry["key"], result=result, total_ms=total_ms)
        queried: dict[tuple[str, str], Any] = {}  # One capacity query per course per tick.
        for entry in sorted(self.store.list(self.account, self.batch, "watch"), key=lambda item: item["key"]):
            if self.stop_event.is_set() or now < self.retry_after:
                return
            if self._scan_watch(entry, now, queried) is False:
                return

    # ----- vacancy watch (W01-W07) ------------------------------------------

    def _set_state(self, key: str, task: dict[str, Any], state: str, **fields) -> None:
        changed = task.get("state") != state or any(task.get(name) != value for name, value in fields.items())
        task["state"] = state
        task.update(fields)
        if changed:
            self.store.put(self.account, self.batch, "watch", key, task)

    def _scan_watch(self, entry: dict[str, Any], now: float, queried: dict) -> bool | None:
        """One watch task for this tick. Returns False when the whole tick must stop.

        Every scheduled scan ends in exactly one `watch_scan_result` event: full,
        vacancy, unknown, failed or skipped, with the seat counts it read.
        """
        key, task = entry["key"], entry["data"]
        if not task.get("enabled"):
            return None
        start_at = self._timestamp(task.get("start_at"))
        if not self._due(task.get("start_at"), now):
            self._set_state(key, task, "waiting_start", next_scan_at=start_at, blocked_reason=None)
            return None
        if task.get("end_at") and self._due(task["end_at"], now):
            task.update(enabled=False, status="expired", state="expired", next_scan_at=None)
            self.store.put(self.account, self.batch, "watch", key, task)
            self._emit("watch_expired", key=key)
            return None
        interval = max(1.0, min(3600.0, float(task.get("interval_seconds") or 15)))
        due = self.next_scan.get(key)
        if due is None:
            due = now
            self.next_scan[key] = due
        if now < due:
            if task.get("state") not in ("waiting_interval", "full", "vacancy_found", "unknown", "retry"):
                self._set_state(key, task, "waiting_interval", next_scan_at=due)
            return None
        if now - self.last_query < self.query_gap:
            self.delays.setdefault(key, "shared query limit")  # The scan runs on a later tick.
            return None
        delay_reason = self.delays.pop(key, None)
        if self.lock_waited.pop(key, None):
            delay_reason = "provider lock held by another operation"
        # Scheduling is anchored to the due time, so tick granularity never accumulates drift.
        following = due + interval
        if following <= now:
            following = now + interval
        self.next_scan[key] = following
        previous = task.get("last_attempt_at") or task.get("last_scan_at")
        observed = round(now - previous, 3) if previous else None
        task.update(last_attempt_at=now, last_scan_at=now, observed_interval_seconds=observed,
                    next_scan_at=following, state="scanning", blocked_reason=None)
        self.store.put(self.account, self.batch, "watch", key, task)
        self._emit("watch_scan", key=key, interval_seconds=interval, observed_seconds=observed)
        targets = task.get("targets") or []
        label = (targets[0].get("course_name") if targets else "") or key
        report = {"key": key, "label": label, "started": now, "delay_reason": delay_reason,
                  "observed_seconds": observed, "interval_seconds": interval}
        open_targets, seen, failures = [], [], []
        for item in targets:
            query = (item["category"], item["course_number"])
            try:
                if query not in queried:
                    # Catalog reads may have rotated the token since this
                    # scheduler was created. Refresh once for this scan batch.
                    if not queried:
                        self.client.bootstrap()
                    self.last_query = now
                    queried[query] = self.client.list_courses(item["category"], keyword=item["course_number"])[0]
                rows = queried[query]
            except SelectionAuthRequired:
                self._set_state(key, task, "auth_required", last_error="Authorization required",
                                blocked_reason="Sign-in required before scanning can continue")
                self._emit("watch_scan_result", outcome="failed", message="Authorization required", **report)
                self._auth_pause(now)
                return False
            except Exception as exc:  # noqa: BLE001 - a failed read is recorded and retried at the next due time.
                expected = getattr(self.client, "expected_batch", None)
                if expected and self.client.batch.get("code") != expected:
                    self._pause_scope("round_changed", self._safe_error(exc))
                    self._emit("watch_scan_result", outcome="skipped", message=self._safe_error(exc), **report)
                    return False
                failures.append(self._safe_error(exc))
                continue
            for course in rows:
                if course.get("courseNumber") != item["course_number"]:
                    continue
                for section in course.get("tcList") or [course]:
                    if section.get("teachingClassID") != item["class_id"]:
                        continue
                    state = vacancy_state(section)
                    seen.append((item, state, count_value(section.get("classCapacity")),
                                 count_value(section.get("numberOfSelected"))))
                    if state == "open":
                        open_targets.append(item)
        if failures and not seen:
            self._set_state(key, task, "retry", last_error=failures[0])
            self._emit("watch_scan_result", outcome="failed", message=failures[0], **report)
            return None
        first = seen[0] if seen else None
        capacity, enrolled = (first[2], first[3]) if first else (None, None)
        success_fields = {"last_success_at": now, "current_capacity": capacity, "current_enrolled": enrolled,
                          "last_error": failures[0] if failures else None}
        if not seen:
            # The read succeeded but the exact section was not in the response: unknown, never "open".
            self._set_state(key, task, "unknown", **success_fields)
            self._emit("watch_scan_result", outcome="unknown",
                       message="The exact section was not in the capacity response", **report)
            return None
        if not open_targets:
            unknown = all(state == "unknown" for _item, state, _capacity, _enrolled in seen)
            self._set_state(key, task, "unknown" if unknown else "full", **success_fields)
            if capacity is not None and enrolled is not None:
                seats = f"{enrolled} of {capacity} seats taken"
            else:
                seats = "Seat counts were not provided"
            self._emit("watch_scan_result", outcome="unknown" if unknown else "full", capacity=capacity,
                       enrolled=enrolled, message=seats, **report)
            return None
        self._set_state(key, task, "vacancy_found", **success_fields)
        self._emit("watch_scan_result", outcome="vacancy", capacity=capacity, enrolled=enrolled,
                   message=f"Vacancy found: {enrolled} of {capacity} seats taken", **report)
        blocked = self.write_guard() if self.write_guard else None
        if blocked:
            self._set_state(key, task, "blocked", blocked_reason=blocked)
            self._emit("watch_blocked", key=key, message=blocked)
            return None
        try:
            self.client.bootstrap()
        except SelectionAuthRequired:
            self._set_state(key, task, "auth_required", blocked_reason="Sign-in required before enrolling")
            self._auth_pause(now)
            return False
        except RuntimeError as exc:
            # The client refuses a changed round; every task of this scope pauses with the reason (W05).
            self._pause_scope("round_changed", self._safe_error(exc))
            return False
        if self.client.batch.get("canSelect") != "1":
            self._set_state(key, task, "skipped", blocked_reason="Selection is not open for this round")
            self._emit("watch_scan_result", outcome="skipped",
                       message="Skipped enrollment: selection is not open for this round", **report)
            self._emit("watch_waiting_open", key=key)
            return None
        if self.stop_event.is_set():
            return False
        self._set_state(key, task, "submitting")
        try:
            operation_started = time.perf_counter()
            result = run_groups(self.executor, [{"targets": open_targets}], progress=self.progress)
        except SelectionAuthRequired:
            self._set_state(key, task, "auth_required", blocked_reason="Authorization was lost during the write")
            self._auth_pause(now)
            return False
        except Exception as exc:  # noqa: BLE001
            task.update(enabled=False, status="needs_review", state="unknown_result", error=self._safe_error(exc))
            self.store.put(self.account, self.batch, "watch", key, task)
            self._emit("watch_result", key=key, message=self._safe_error(exc))
            return False
        task["last_result"] = result
        total_ms = round((time.perf_counter() - operation_started) * 1000, 3)
        attempts = [attempt for group in result for attempt in group.get("attempts") or []]
        uncertain = any(attempt.get("result") in ("uncertain", "timeout", "cancelled") for attempt in attempts)
        if result and result[0].get("selected_class_id"):
            task.update(enabled=False, status="selected", state="verified", next_scan_at=None)
        elif uncertain:
            task.update(enabled=False, status="needs_review", state="unknown_result", next_scan_at=None)
        else:
            # Lost the vacancy race (the seat filled before the write): keep watching (W06).
            task.update(state="full", last_error="The seat was taken before enrollment; watching continues")
        self.store.put(self.account, self.batch, "watch", key, task)
        self.store.put(self.account, self.batch, "operation", str(uuid.uuid4()),
                       {"kind": "watch", "task": key, "time": now, "total_ms": total_ms, "result": result})
        self._emit("watch_result", key=key, result=result, total_ms=total_ms)
        return None

    def _pause_scope(self, reason: str, message: str) -> None:
        for entry in self.store.list(self.account, self.batch, "watch"):
            task = entry["data"]
            if task.get("enabled"):
                task.update(enabled=False, status="paused", state="paused", blocked_reason=message)
                self.store.put(self.account, self.batch, "watch", entry["key"], task)
        self.stopped_reason = message
        self._emit("watch_paused", reason=reason, message=message)

    def _auth_pause(self, now: float) -> None:
        self._emit("auth_required")
        self.blocked_reason = "Authorization required"
        self.retry_after = float("inf") if self.refresh_client is None else now + self.retry_delay
        if self.refresh_client:
            try:
                restored = self.refresh_client()
                if restored is False:
                    self.retry_after = float("inf")
                    self._emit("auth_paused")
                    return
                self.retry_after = 0
                self.retry_delay = 15.0
                self.health_next = now + 60
                self.blocked_reason = None
                self._emit("session_restored")
            except Exception as exc:
                self._emit("relogin_failed", message=str(exc))
                self.retry_delay = min(300.0, self.retry_delay * 2)
                self.blocked_reason = f"Reconnect failed; retrying in {round(self.retry_delay)} s"

    def update_power(self) -> None:
        try:
            self.power.set_active(self.eligible_for_keep_awake())
        except OSError as exc:
            self._emit("keep_awake_error", message=str(exc))

    def release_power(self) -> None:
        try:
            self.power.set_active(False)
        except OSError as exc:
            self._emit("keep_awake_error", message=str(exc))

    def _loop(self) -> None:
        try:
            while not self.stop_event.is_set():
                self.heartbeat_at = self.clock()
                self.update_power()
                try:
                    self.tick()
                except Exception as exc:
                    self.last_error = str(exc)
                    self._emit("scheduler_error", message=str(exc))
                self.update_power()
                self.stop_event.wait(0.5)
        finally:
            self.release_power()

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._loop, name="xkfw-scheduler", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread and self.thread.is_alive() and threading.current_thread() is not self.thread:
            self.thread.join(timeout=5)
        self.release_power()
