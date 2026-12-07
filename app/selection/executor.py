"""Single-writer course-selection execution with per-stage timing."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from .client import SelectionAuthRequired


class SelectionExecutor:
    _registry_lock = threading.Lock()
    _student_locks: dict[str, threading.Lock] = {}

    def __init__(self, client, *, poll_interval: float | Callable[[], float] = 0.1,
                 sleep: Callable[[float], None] = time.sleep,
                 progress: Callable[[dict[str, Any]], None] | None = None):
        self.client = client
        self.poll_interval = poll_interval
        self.sleep = sleep
        self.progress = progress or (lambda event: None)
        self.lock = threading.Lock()
        self.cancel = threading.Event()

    def _interval(self) -> float:
        value = self.poll_interval() if callable(self.poll_interval) else self.poll_interval
        return max(0.0, float(value))

    def _submit_while_polling(self, item, class_id, started, stages):
        """Observe shared status during the write, without attributing it yet.

        The caller retains the student writer lock until this worker is joined,
        including cancellation and read failures. A read failure cannot cancel
        an HTTP write that may already have reached the service.
        """
        done = threading.Event()
        outcome = {}

        def submit():
            submitted_at = time.perf_counter()
            try:
                outcome["response"] = self.client.submit(item)
            except Exception as exc:
                outcome["error"] = exc
            finally:
                outcome["duration_ms"] = round((time.perf_counter() - submitted_at) * 1000, 3)
                done.set()

        worker = threading.Thread(target=submit, name="selection-submit")
        worker.start()
        try:
            while not done.is_set() and not self.cancel.is_set():
                poll_started = time.perf_counter()
                try:
                    status = self.client.student_status()
                except Exception as exc:
                    # Recheck after the submit response. This early read can
                    # describe a previous operation or a transient connection.
                    self._event("status_error", class_id, started,
                                message=str(exc), during_submit=True)
                    break
                stage = {"phase": "status", "duration_ms": round(
                    (time.perf_counter() - poll_started) * 1000, 3),
                    "code": status.get("code"), "message": self._safe_message(status.get("msg")),
                    "during_submit": True, "attributed": False}
                stages.append(stage)
                self._event("status", class_id, started, **{k: v for k, v in stage.items() if k != "phase"})
                # Wake as soon as the response arrives. A zero test interval
                # still yields execution to the HTTP worker.
                done.wait(max(self._interval(), 0.001))
        finally:
            worker.join()
        if "error" in outcome:
            raise outcome["error"]
        return outcome["response"], outcome["duration_ms"]

    def _event(self, phase: str, class_id: str, started: float, **extra) -> None:
        if isinstance(extra.get("message"), str):
            extra["message"] = extra["message"].replace(str(getattr(self.client, "number", "")), '<\u5b66\u53f7>') if getattr(self.client, "number", "") else extra["message"]
        self.progress({"phase": phase, "class_id": class_id,
                       "elapsed_ms": round((time.perf_counter() - started) * 1000, 3), **extra})

    def _safe_message(self, value: Any) -> Any:
        number = str(getattr(self.client, "number", ""))
        return value.replace(number, '<\u5b66\u53f7>') if number and isinstance(value, str) else value

    def _one(self, item: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        class_id = item["class_id"]
        stages: list[dict[str, Any]] = []
        if class_id in self.client.selected_ids():
            self._event("already_selected", class_id, started)
            return {"class_id": class_id, "result": "already_selected", "stages": stages,
                    "total_ms": round((time.perf_counter() - started) * 1000, 3)}
        self._event("submit_started", class_id, started)
        try:
            response, submit_ms = self._submit_while_polling(item, class_id, started, stages)
        except SelectionAuthRequired:
            self._event("auth_required", class_id, started)
            raise
        except Exception as exc:
            # A timed-out write may have succeeded. The caller must reconcile
            # selected IDs before any retry; this method never blindly replays.
            self._event("uncertain", class_id, started, message=str(exc))
            return {"class_id": class_id, "result": "uncertain", "message": str(exc),
                    "stages": stages, "total_ms": round((time.perf_counter() - started) * 1000, 3)}
        stages.append({"phase": "submit", "duration_ms": submit_ms,
                       "code": response.get("code"), "message": self._safe_message(response.get("msg"))})
        self._event("submit_response", class_id, started, code=response.get("code"), message=response.get("msg"),
                    duration_ms=stages[-1]["duration_ms"])
        if response.get("code") != "1":
            return {"class_id": class_id, "result": "rejected", "message": self._safe_message(response.get("msg")),
                    "stages": stages, "total_ms": round((time.perf_counter() - started) * 1000, 3)}
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline and not self.cancel.is_set():
            poll_start = time.perf_counter()
            try:
                status = self.client.student_status()
            except Exception as exc:
                self._event("status_error", class_id, started, message=str(exc))
                return {"class_id": class_id, "result": "uncertain", "message": str(exc),
                        "stages": stages, "total_ms": round((time.perf_counter() - started) * 1000, 3)}
            stages.append({"phase": "status", "duration_ms": round((time.perf_counter() - poll_start) * 1000, 3),
                           "code": status.get("code"), "message": self._safe_message(status.get("msg"))})
            self._event("status", class_id, started, code=status.get("code"), message=status.get("msg"),
                        duration_ms=stages[-1]["duration_ms"])
            if status.get("code") in ("1", "-1"):
                verify_start = time.perf_counter()
                try:
                    selected = class_id in self.client.selected_ids()
                except Exception as exc:
                    self._event("verify_error", class_id, started, message=str(exc))
                    return {"class_id": class_id, "result": "uncertain",
                            "message": self._safe_message(str(exc)), "stages": stages,
                            "total_ms": round((time.perf_counter() - started) * 1000, 3)}
                stages.append({"phase": "verify", "duration_ms": round((time.perf_counter() - verify_start) * 1000, 3),
                               "selected": selected})
                self._event("verify", class_id, started, selected=selected,
                            duration_ms=stages[-1]["duration_ms"])
                if selected:
                    return {"class_id": class_id, "result": "selected", "stages": stages,
                            "total_ms": round((time.perf_counter() - started) * 1000, 3)}
                if status.get("code") == "-1":
                    return {"class_id": class_id, "result": "failed", "message": self._safe_message(status.get("msg")),
                            "stages": stages, "total_ms": round((time.perf_counter() - started) * 1000, 3)}
            self.sleep(self._interval())
        result = "cancelled" if self.cancel.is_set() else "timeout"
        self._event(result, class_id, started)
        return {"class_id": class_id, "result": result, "stages": stages,
                "total_ms": round((time.perf_counter() - started) * 1000, 3)}

    def run(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        student = str(getattr(self.client, "number", ""))
        with self._registry_lock:
            student_lock = self._student_locks.setdefault(student, threading.Lock())
        with student_lock, self.lock:
            started = time.perf_counter()
            results = []
            for item in items:
                if self.cancel.is_set():
                    break
                results.append(self._one(item))
                if results[-1]["result"] in ("uncertain", "timeout", "cancelled"):
                    break
            return {"steps": results, "total_ms": round((time.perf_counter() - started) * 1000, 3)}

    def withdraw(self, class_id: str) -> dict[str, Any]:
        student = str(getattr(self.client, "number", ""))
        with self._registry_lock:
            student_lock = self._student_locks.setdefault(student, threading.Lock())
        with student_lock, self.lock:
            start = time.perf_counter()
            stages = []
            if class_id not in self.client.selected_ids():
                return {"class_id": class_id, "result": "already_absent", "stages": stages, "total_ms": 0}
            self._event("withdraw_started", class_id, start)
            request_start = time.perf_counter()
            try:
                response = self.client.delete(class_id)
            except Exception as exc:
                return {"class_id": class_id, "result": "uncertain", "message": self._safe_message(str(exc)),
                        "stages": stages, "total_ms": round((time.perf_counter() - start) * 1000, 3)}
            stages.append({"phase": "withdraw", "duration_ms": round((time.perf_counter() - request_start) * 1000, 3),
                           "code": response.get("code"), "message": self._safe_message(response.get("msg"))})
            self._event("withdraw_response", class_id, start, code=response.get("code"), message=response.get("msg"),
                        duration_ms=stages[-1]["duration_ms"])
            if response.get("code") != "1":
                return {"class_id": class_id, "result": "rejected", "message": self._safe_message(response.get("msg")),
                        "stages": stages, "total_ms": round((time.perf_counter() - start) * 1000, 3)}
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                poll_start = time.perf_counter()
                try:
                    state = self.client.student_status()
                except Exception as exc:
                    self._event("status_error", class_id, start, message=str(exc))
                    return {"class_id": class_id, "result": "uncertain",
                            "message": self._safe_message(str(exc)), "stages": stages,
                            "total_ms": round((time.perf_counter() - start) * 1000, 3)}
                stages.append({"phase": "status", "duration_ms": round((time.perf_counter() - poll_start) * 1000, 3),
                               "code": state.get("code"), "message": self._safe_message(state.get("msg"))})
                self._event("status", class_id, start, code=state.get("code"), message=state.get("msg"),
                            duration_ms=stages[-1]["duration_ms"])
                if state.get("code") in ("1", "-1"):
                    verify_start = time.perf_counter()
                    try:
                        absent = class_id not in self.client.selected_ids()
                    except Exception as exc:
                        self._event("verify_error", class_id, start, message=str(exc))
                        return {"class_id": class_id, "result": "uncertain",
                                "message": self._safe_message(str(exc)), "stages": stages,
                                "total_ms": round((time.perf_counter() - start) * 1000, 3)}
                    stages.append({"phase": "verify", "duration_ms": round((time.perf_counter() - verify_start) * 1000, 3),
                                   "absent": absent})
                    self._event("verify", class_id, start, absent=absent,
                                duration_ms=stages[-1]["duration_ms"])
                    if absent:
                        return {"class_id": class_id, "result": "withdrawn", "stages": stages,
                                "total_ms": round((time.perf_counter() - start) * 1000, 3)}
                    if state.get("code") == "-1":
                        return {"class_id": class_id, "result": "failed", "message": self._safe_message(state.get("msg")),
                                "stages": stages, "total_ms": round((time.perf_counter() - start) * 1000, 3)}
                self.sleep(self._interval())
            return {"class_id": class_id, "result": "uncertain", "message": '\u9000\u9009\u72b6\u6001\u5c1a\u672a\u786e\u8ba4\uff0c\u8bf7\u5237\u65b0\u5df2\u9009\u5217\u8868',
                    "stages": stages, "total_ms": round((time.perf_counter() - start) * 1000, 3)}
