"""Execute a compiled registration workflow plan one node at a time (S13).

The runner never sends two writes at once: every Try Section node goes through
the journaling executor, whose per-student lock is shared with manual, test
and vacancy-watch writes. A node advances only on a known outcome. Uncertain
outcomes, lost authorization and restarts pause the run with the attempt
recorded; recovery reconciles against the enrolled list and never replays.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any, Callable

from .client import SelectionAuthRequired

NODE_STATES = ("queued", "submitted", "processing", "verified", "rejected", "skipped", "paused", "canceled",
               "uncertain")
TERMINAL_RUN_STATES = {"completed", "exhausted", "review", "canceled", "expired", "dry_run"}
# Native business messages, kept as escaped constants (see rules.py), plus the
# English phrases used by the synthetic fixture client.
FULL_MARKERS = ("\u6ee1", "\u5bb9\u91cf", "is full", "no seats")
CONFLICT_MARKERS = ("\u51b2\u7a81", "conflict")
CREDIT_MARKERS = ("\u5b66\u5206", "credit", "requirement", "prerequisite")
BUSY_MARKERS = ("\u4e0a\u6b21\u63d0\u4ea4\u7684\u9009\u8bfe\u8fd8\u6ca1\u6709\u5904\u7406\u5b8c", "still being processed")
BUSY_POLLS = 30


def classify(message: Any) -> str:
    """Map a definitive rejection message to a Try Section output port."""
    value = str(message or "")
    folded = value.casefold()
    if any(marker in value or marker in folded for marker in BUSY_MARKERS):
        return "busy"
    if any(marker in value or marker in folded for marker in FULL_MARKERS):
        return "full"
    if any(marker in value or marker in folded for marker in CONFLICT_MARKERS):
        return "conflict"
    if any(marker in value or marker in folded for marker in CREDIT_MARKERS):
        return "credit"
    return "rejected"


def blank_node() -> dict[str, Any]:
    return {"state": "queued", "outcome": None, "message": "", "submit_ms": None, "poll_ms": None,
            "verify_ms": None, "total_ms": None, "elapsed_ms": None, "started": None, "finished": None,
            "op_id": None, "attempts": 0, "polls": 0}


class WorkflowRunner:
    """Runs compiled plans for one account and round and keeps their live state."""

    def __init__(self, store, scope: Callable[[], tuple[str, str] | None], *,
                 executor_factory: Callable[[Callable[[dict], None]], Any],
                 client: Callable[[], Any], clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep,
                 notify: Callable[[str, str], None] | None = None,
                 availability: Callable[[str], bool | None] | None = None,
                 redact: Callable[[Any], str] = str):
        self.store = store
        self.scope = scope
        self.executor_factory = executor_factory
        self.client = client
        self.clock = clock
        self.sleep = sleep
        self.notify = notify or (lambda title, detail: None)
        self.availability = availability or (lambda section_id: None)
        self.redact = redact
        self.lock = threading.Lock()
        self.runs: dict[str, dict[str, Any]] = {}
        self.stops: dict[str, threading.Event] = {}

    # ----- records ---------------------------------------------------------

    def new_run(self, workflow: dict, plan: dict, *, dry_run: bool = False) -> dict[str, Any]:
        run_id = "wfrun-" + uuid.uuid4().hex[:10]
        run = {"run_id": run_id, "workflow": workflow["id"], "workflow_name": workflow["name"],
               "revision": plan["revision"], "plan": copy.deepcopy(plan), "dry_run": dry_run,
               "state": "armed", "reason": "", "active": None, "path": [], "edges": [], "successes": 0,
               "nodes": {node_id: blank_node() for node_id in plan["order"]}, "created": self.clock(),
               "started": None, "finished": None, "end": None, "scope": list(self.scope() or ())}
        self.save(run)
        return run

    def save(self, run: dict[str, Any]) -> None:
        with self.lock:
            self.runs[run["run_id"]] = run
            snapshot = copy.deepcopy(run)
        scope = run.get("scope")
        if self.store is not None and scope and not run.get("dry_run"):
            self.store.put(scope[0], scope[1], "workflow_run", run["run_id"], snapshot)

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self.lock:
            run = self.runs.get(run_id)
            if run is not None:
                return copy.deepcopy(run)
        scope = self.scope()
        if self.store is None or not scope:
            return None
        stored = self.store.get(*scope, "workflow_run", run_id)
        if stored is not None:
            with self.lock:
                self.runs.setdefault(run_id, stored)
        return copy.deepcopy(stored) if stored else None

    def _live(self, run_id: str) -> dict[str, Any]:
        with self.lock:
            return self.runs[run_id]

    def stop(self, run_id: str) -> None:
        """Block new submissions; a request already in flight is still polled and verified."""
        self.stops.setdefault(run_id, threading.Event()).set()

    # ----- recovery ------------------------------------------------------

    def recover(self, run: dict[str, Any]) -> dict[str, Any]:
        """A run found `running` after a restart or wake: reconcile the open node, never resend it."""
        if run["state"] != "running":
            return run
        node_id = run.get("active")
        node = run["nodes"].get(node_id) if node_id else None
        if node is not None and node["state"] in ("submitted", "processing", "queued"):
            try:
                selected = False
                if node["state"] != "queued":
                    client = self.client()
                    for _ in range(BUSY_POLLS):  # Let the processing state settle before reading the list.
                        if client.student_status().get("code") in ("1", "-1"):
                            break
                        self.sleep(0.1)
                    selected = run["plan"]["steps"][node_id]["section"]["class_id"] in client.selected_ids()
            except Exception:  # noqa: BLE001 - recovery must not fail on a read error.
                selected = None
            if selected:
                node.update(state="verified", outcome="verified", message="Verified after restart (reconciled).")
            elif node["state"] == "queued":
                node.update(state="paused", message="Interrupted before the request was sent.")
            else:
                node.update(state="uncertain", outcome="uncertain",
                            message="Interrupted while the request was in flight. The enrolled list does not show "
                                    "it yet; review before resuming." if selected is False else
                            "Interrupted while the request was in flight; reconcile before resuming.")
        run.update(state="paused", reason="The app stopped during this run. Pending attempts were reconciled, "
                                           "not resent. Review and resume when ready.")
        self.save(run)
        return run

    # ----- execution -----------------------------------------------------

    def execute(self, run_id: str, *, resume: bool = False, simulate: dict[str, str] | None = None) -> dict:
        run = self._live(run_id)
        plan = run["plan"]
        steps = plan["steps"]
        stop = self.stops.setdefault(run_id, threading.Event())
        if resume:
            current, stop = self._resume_target(run), stop
            stop.clear()
            if current is None:
                return copy.deepcopy(run)
        else:
            current = steps[plan["start"]]["routes"].get("next")
            run["path"] = [plan["start"]]
            run["nodes"][plan["start"]].update(state="verified", outcome="next", started=self.clock(),
                                               finished=self.clock())
            run["edges"] = []
            if current:
                run["edges"].append([plan["start"], "next", current])
        run.update(state="running", started=run["started"] or self.clock(), reason="")
        self.save(run)
        previous = run["path"][-1] if run["path"] else plan["start"]
        while current:
            step = steps[current]
            run["active"] = current
            if current not in run["path"]:
                run["path"].append(current)
            if step["type"] == "end":
                run["nodes"][current].update(state="verified", outcome=step["kind"], started=self.clock(),
                                             finished=self.clock())
                state = {"completed": "completed", "exhausted": "exhausted"}.get(step["kind"], "review")
                self._finish(run, "dry_run" if run["dry_run"] else state, step["label"], end=current)
                return copy.deepcopy(run)
            if step["type"] == "condition":
                port = self._condition(run, step)
            else:
                deadline = plan.get("deadline")
                if deadline and not run["dry_run"] and self.clock() >= _timestamp(deadline):
                    run["nodes"][current].update(state="skipped", message="The deadline passed before this node.")
                    self._finish(run, "expired", "The deadline passed; no further requests were sent.")
                    return copy.deepcopy(run)
                if stop.is_set():
                    run["nodes"][current].update(state="canceled", message="Stopped before this request was sent.")
                    self._finish(run, "canceled", "Stopped. No new requests were sent.")
                    return copy.deepcopy(run)
                if run["dry_run"]:
                    port = self._simulate(run, current, step, simulate or {})
                else:
                    port = self._try(run, current, step)
                if port in ("uncertain", "paused"):
                    return copy.deepcopy(run)
                if port == "verified":
                    run["successes"] += 1
            target = step["routes"].get(port)
            if target is None:
                node = run["nodes"][current]
                node["message"] = (node["message"] + " " if node["message"] else "") + \
                    "No edge is configured for this outcome."
                run.update(state="paused", reason="An outcome without a configured edge needs review.")
                self.save(run)
                self.notify("Registration workflow paused", f"{step['title']}: outcome needs review.")
                return copy.deepcopy(run)
            run["edges"].append([current, port, target])
            previous, current = current, target
            self.save(run)
        del previous
        self._finish(run, "review", "The plan ended without an End node.")
        return copy.deepcopy(run)

    def _resume_target(self, run):
        node_id = run.get("active")
        if not node_id or run["state"] in TERMINAL_RUN_STATES:
            return None
        step = run["plan"]["steps"][node_id]
        node = run["nodes"][node_id]
        if step["type"] != "try":
            return node_id
        if node["state"] == "verified":
            run["successes"] += 0
            target = step["routes"].get("verified")
            if target:
                run["edges"].append([node_id, "verified", target])
            return target
        # Reconcile before any later write: a request that already landed is never resent.
        try:
            if step["section"]["class_id"] in self.client().selected_ids():
                node.update(state="verified", outcome="verified", message="Verified during reconciliation.")
                run["successes"] += 1
                target = step["routes"].get("verified")
                if target:
                    run["edges"].append([node_id, "verified", target])
                return target
        except SelectionAuthRequired:
            run.update(state="paused", reason="Sign in again, then resume.")
            self.save(run)
            return None
        if node["state"] == "rejected" and node.get("outcome") in step["routes"]:
            target = step["routes"][node["outcome"]]
            run["edges"].append([node_id, node["outcome"], target])
            return target
        node.update(state="queued", message="Resumed by the user after reconciliation.")
        return node_id

    def _finish(self, run, state, reason, *, end=None):
        for node_id, node in run["nodes"].items():
            if node["state"] == "queued":
                node["state"] = "skipped"
        run.update(state=state, reason=reason, finished=self.clock(), end=end, active=end or run.get("active"))
        self.save(run)
        if not run["dry_run"]:
            title = {"completed": "Registration workflow completed", "exhausted": "Alternatives exhausted",
                     "canceled": "Registration workflow stopped", "expired": "Registration workflow expired"}.get(
                state, "Registration workflow needs review")
            self.notify(title, f"{run['workflow_name']}: {reason}")

    def _condition(self, run, step):
        node = run["nodes"][step["id"]]
        node.update(started=self.clock())
        metric = step.get("metric")
        value: Any = None
        if metric == "successes":
            value = run["successes"]
        elif metric == "enrolled_credits":
            try:
                value = sum(float(row.get("credit") or 0) for row in self.client().selected_rows())
            except (TypeError, ValueError, SelectionAuthRequired):
                value = None
            except Exception:  # noqa: BLE001 - an unreadable list is "unknown", not a crash.
                value = None
        elif metric == "availability":
            available = self.availability(step.get("section_id") or "")
            port = "unknown" if available is None else ("true" if available else "false")
            node.update(state="verified", outcome=port, finished=self.clock(),
                        message={"true": "Open seats were last observed.", "false": "No open seats were last observed.",
                                 "unknown": "Availability is unknown."}[port])
            return port
        if value is None:
            node.update(state="verified", outcome="unknown", finished=self.clock(), message="The value is unknown.")
            return "unknown"
        target = float(step.get("value") or 0)
        result = {">=": value >= target, "<=": value <= target, "==": value == target}[step.get("op") or ">="]
        node.update(state="verified", outcome="true" if result else "false", finished=self.clock(),
                    message=f"Value {value:g}.")
        return "true" if result else "false"

    def _simulate(self, run, node_id, step, simulate):
        node = run["nodes"][node_id]
        port = simulate.get(node_id) or simulate.get(step["section"]["class_id"])
        if port is None:
            observed = self.availability(step["section"]["class_id"])
            port = "full" if observed is False else "verified"
        node.update(state="verified" if port == "verified" else "rejected", outcome=port,
                    started=self.clock(), finished=self.clock(),
                    message="Dry run: no request was sent. " + ("Assumed confirmed." if port == "verified" else
                                                                f"Assumed {port}."))
        return port

    def _try(self, run, node_id, step):
        node = run["nodes"][node_id]
        section = step["section"]
        node.update(state="queued", started=self.clock(), message="", attempts=node["attempts"])
        node["submit_ms"] = node["poll_ms"] = node["verify_ms"] = None
        self.save(run)

        def listener(event):
            if event.get("class_id") != section["class_id"]:
                return
            phase = event.get("phase")
            with self.lock:
                if phase == "submit_started":
                    node.update(state="submitted", attempts=node["attempts"] + 1)
                elif phase == "submit_response":
                    node["submit_ms"] = round((node["submit_ms"] or 0) + float(event.get("duration_ms") or 0), 1)
                    if str(event.get("code")) == "1":
                        node["state"] = "processing"
                elif phase == "status":
                    node["poll_ms"] = round((node["poll_ms"] or 0) + float(event.get("duration_ms") or 0), 1)
                    node["polls"] += 1
                    node["state"] = "processing"
                elif phase == "verify":
                    node["verify_ms"] = round((node["verify_ms"] or 0) + float(event.get("duration_ms") or 0), 1)
                if event.get("elapsed_ms") is not None:
                    node["elapsed_ms"] = event["elapsed_ms"]
            if phase == "submit_started":
                self.save(run)  # Persisted before the request is sent, so a crash leaves a recoverable record.

        executor = self.executor_factory(listener)
        retries = max(0, int(step.get("busy_retries", 1)))
        while True:
            try:
                outcome = executor.run([section])["steps"][0]
            except SelectionAuthRequired:
                sent = node["state"] in ("submitted", "processing")
                node.update(state="uncertain" if sent else "paused", outcome="uncertain" if sent else None,
                            finished=self.clock(), message="Authorization was lost. Sign in again; the attempt is "
                                                           "recorded and will be reconciled before any later write.")
                run.update(state="paused", reason="Authorization was lost during the run.")
                self.save(run)
                self.notify("Registration workflow paused", "Sign in again to continue.")
                return "paused"
            node["op_id"] = outcome.get("op_id")
            node["total_ms"] = round(float(outcome.get("total_ms") or 0), 1)
            result = outcome["result"]
            message = self.redact(outcome.get("message") or "")
            if result in ("selected", "already_selected"):
                if result == "already_selected":
                    message = "Already enrolled; the exact section ID was found in the enrolled list."
                node.update(state="verified", outcome="verified", message=message or "Verified in the enrolled list.",
                            finished=self.clock())
                return "verified"
            if result in ("uncertain", "timeout", "cancelled"):
                node.update(state="uncertain", outcome="uncertain", finished=self.clock(),
                            message=(message + " " if message else "") + "The result is not confirmed. The attempt "
                            "is recorded; reconcile before any later write.")
                run.update(state="paused", reason="An uncertain result paused the run.")
                self.save(run)
                self.notify("Registration workflow paused", f"{step['title']}: result not confirmed.")
                return "uncertain"
            port = classify(outcome.get("message"))
            if port == "busy":
                verdict = self._wait_busy(section["class_id"], node)
                if verdict == "verified":
                    node.update(state="verified", outcome="verified", finished=self.clock(),
                                message="Verified while reconciling a busy response.")
                    return "verified"
                if verdict == "stable" and retries > 0 and not self.stops.get(run["run_id"], threading.Event()).is_set():
                    retries -= 1
                    node["message"] = "The service was busy; retrying once after reconciliation."
                    continue
                node.update(state="paused", outcome="busy", finished=self.clock(),
                            message=(message + " " if message else "") + "The service stayed busy.")
                run.update(state="paused", reason="The service stayed busy; review and resume.")
                self.save(run)
                return "paused"
            node.update(state="rejected", outcome=port, message=message, finished=self.clock())
            return port

    def _wait_busy(self, class_id, node):
        client = self.client()
        for _ in range(BUSY_POLLS):
            try:
                state = client.student_status()
            except Exception:  # noqa: BLE001
                return "unknown"
            node["polls"] += 1
            if state.get("code") in ("1", "-1"):
                try:
                    return "verified" if class_id in client.selected_ids() else "stable"
                except Exception:  # noqa: BLE001
                    return "unknown"
            self.sleep(0.1)
        return "unknown"


def _timestamp(value):
    from datetime import datetime
    return datetime.fromisoformat(str(value)).timestamp()
