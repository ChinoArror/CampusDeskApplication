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

    def tick(self, *, now: float | None = None) -> None:
        now = self._now() if now is None else now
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
        queried: dict[tuple[str, str], list] = {}  # One capacity query per course per tick.
        for entry in sorted(self.store.list(self.account, self.batch, "watch"), key=lambda item: item["key"]):
            key, task = entry["key"], entry["data"]
            if not task.get("enabled") or not self._due(task.get("start_at"), now):
                continue
            if task.get("end_at") and self._due(task["end_at"], now):
                task.update(enabled=False, status="expired")
                self.store.put(self.account, self.batch, "watch", key, task)
                continue
            interval = max(1.0, min(3600.0, float(task.get("interval_seconds") or 15)))
            if now < self.next_scan.get(key, 0):
                continue
            if now - self.last_query < self.query_gap:
                continue  # Shared rate limit: this scan waits for the next tick.
            self.next_scan[key] = now + interval
            previous = task.get("last_scan_at")
            task["last_scan_at"] = now
            task["observed_interval_seconds"] = round(now - previous, 3) if previous else None
            self.store.put(self.account, self.batch, "watch", key, task)
            self._emit("watch_scan", key=key, interval_seconds=interval,
                       observed_seconds=task["observed_interval_seconds"])
            open_targets = []
            for item in task.get("targets") or []:
                query = (item["category"], item["course_number"])
                try:
                    if query not in queried:
                        self.last_query = now
                        queried[query] = self.client.list_courses(item["category"], keyword=item["course_number"])[0]
                    rows = queried[query]
                except SelectionAuthRequired:
                    self._auth_pause(now)
                    return
                except Exception as exc:
                    self._emit("watch_query_error", key=key, message=str(exc))
                    continue
                for course in rows:
                    if course.get("courseNumber") != item["course_number"]:
                        continue
                    for section in course.get("tcList") or [course]:
                        if section.get("teachingClassID") == item["class_id"] and section.get("isFull") != "1":
                            open_targets.append(item)
            if not open_targets:
                continue
            try:
                self.client.bootstrap()
            except SelectionAuthRequired:
                self._auth_pause(now)
                return
            if self.client.batch.get("canSelect") != "1":
                self._emit("watch_waiting_open", key=key)
                continue
            if self.stop_event.is_set():
                return
            try:
                operation_started = time.perf_counter()
                result = run_groups(self.executor, [{"targets": open_targets}], progress=self.progress)
            except SelectionAuthRequired:
                self._auth_pause(now)
                return
            except Exception as exc:
                task.update(enabled=False, status="needs_review", error=self._safe_error(exc))
                self.store.put(self.account, self.batch, "watch", key, task)
                self._emit("watch_result", key=key, message=self._safe_error(exc))
                return
            task["last_result"] = result
            total_ms = round((time.perf_counter() - operation_started) * 1000, 3)
            uncertain = any(attempt.get("result") in ("uncertain", "timeout", "cancelled")
                            for group in result for attempt in group.get("attempts") or [])
            if result and result[0].get("selected_class_id"):
                task.update(enabled=False, status="selected")
            elif uncertain:
                task.update(enabled=False, status="needs_review")
            self.store.put(self.account, self.batch, "watch", key, task)
            self.store.put(self.account, self.batch, "operation", str(uuid.uuid4()),
                           {"kind": "watch", "task": key, "time": now,
                            "total_ms": total_ms, "result": result})
            self._emit("watch_result", key=key, result=result, total_ms=total_ms)

    def _auth_pause(self, now: float) -> None:
        self._emit("auth_required")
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
                self._emit("session_restored")
            except Exception as exc:
                self._emit("relogin_failed", message=str(exc))
                self.retry_delay = min(300.0, self.retry_delay * 2)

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
                self.update_power()
                try:
                    self.tick()
                except Exception as exc:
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
