"""Preselection pool and registration workflows for the Campus Desk contract (S13).

`WorkflowService` owns the pool (local saves of exact teaching sections), the
named workflow graphs and their runs. Graph rules live in
`app.selection.workflow`; execution lives in `app.selection.workflow_runner`.
Scheduled runs are driven by the shared `SelectionScheduler` through a tick
hook, so they use the scheduler's clock, its keep-awake adapter and the same
provider lock as queued and watched writes.

Pool entries and workflows are stored under the account with a cross-round
scope, so drafts survive a round change. Each record keeps its own account,
term and round; a section from another round must be matched again before a
workflow that uses it can be armed.
"""

from __future__ import annotations

import copy
import time
from datetime import datetime, timezone
from typing import Any, Callable

from app.selection import workflow as wf
from app.selection.client import SelectionAuthRequired
from app.selection.workflow_runner import WorkflowRunner

from desktop_ui.gateway import failure, receipt, success

ALL_ROUNDS = "~all-rounds"
SECTION_FIELDS = ("class_id", "category", "course_number", "course_name", "class_index", "teacher", "credit",
                  "place", "has_test", "test_class_id", "need_book")
LATE_GRACE_SECONDS = 10
KEEP_AWAKE_LEAD_SECONDS = 600
STALE_SECONDS = 6 * 3600
RUN_STATES = {"armed": "Armed", "running": "Running", "paused": "Paused", "missed": "Start missed",
              "waiting": "Waiting for the round to open", "completed": "Completed",
              "exhausted": "Alternatives exhausted", "review": "Needs review", "canceled": "Stopped",
              "expired": "Expired", "draft": "Draft", "dry_run": "Dry run finished"}


def iso(stamp: float | None) -> str | None:
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp else None


class WorkflowService:
    def __init__(self, provider, *, clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep):
        self.provider = provider
        self.clock = clock
        registration = provider.registration
        self.registration = registration
        self.runner = WorkflowRunner(
            self.store, registration.scope,
            executor_factory=lambda listener: registration.executor(self._client(), "workflow", listener=listener),
            client=self._client, clock=clock, sleep=sleep, notify=registration.notify,
            availability=self.availability, redact=registration.redact)
        self.recovered: set[str] = set()

    # ----- scope ---------------------------------------------------------

    @property
    def store(self):
        return self.provider.automation.store if self.provider.automation else None

    def _client(self):
        registration = self.registration
        if registration.client is None:
            registration.connect()
        return registration.client

    def account(self) -> str:
        return self.provider.account.uuid

    def current(self) -> tuple[str, str, str]:
        client = self.registration.connect()
        batch = client.batch or {}
        return self.account(), str(batch.get("schoolTerm") or ""), str(batch.get("code") or "")

    def handlers(self) -> dict[str, Callable]:
        return {"pool.list": self.pool_list, "pool.add": self.pool_add, "pool.remove": self.pool_remove,
                "workflow.list": self.list, "workflow.get": self.get, "workflow.create": self.create,
                "workflow.save": self.save, "workflow.rename": self.rename, "workflow.delete": self.delete,
                "workflow.validate": self.validate, "workflow.arm": self.arm, "workflow.disarm": self.disarm,
                "workflow.dry_run": self.dry_run, "workflow.start_late": self.start_late,
                "workflow.resume": self.resume, "workflow.rematch": self.rematch}

    # ----- pool ----------------------------------------------------------

    def availability(self, class_id: str) -> bool | None:
        cached = self.registration.section_cache.get(class_id)
        if cached is not None:
            row = self.registration._normalize(cached[1], cached[0], "", False)
            return None if row["full"] is None else not row["full"]
        entry = self.store.get(self.account(), ALL_ROUNDS, "pool", class_id) if self.store else None
        if entry is None:
            return None
        full = entry["display"].get("full")
        return None if full is None else not full

    def pool_add(self, params):
        account, term, batch = self.current()
        cached = self.registration.section_cache.get(params["section_id"])
        if cached is None or cached[0] != batch:
            return failure("not_found", "error.not_found")
        raw = cached[1]
        if raw.get("category") in ("QXKC",):
            return failure("invalid_state", "error.registration_read_only")
        display = self.registration._normalize(raw, batch, raw.get("fetched_at") or iso(self.clock()), False)
        key = display["id"]
        existing = self.store.get(account, ALL_ROUNDS, "pool", key)
        entry = {"section": {name: raw.get(name) for name in SECTION_FIELDS if raw.get(name) is not None},
                 "display": {name: display[name] for name in (
                     "code", "course", "section", "teacher", "meeting", "credits", "category", "category_id",
                     "capacity", "enrolled", "remaining", "full", "conflict_state", "availability", "read_only")},
                 "account": account, "term": term, "batch": batch,
                 "added": (existing or {}).get("added") or self.clock(), "observed": self.clock()}
        self.store.put(account, ALL_ROUNDS, "pool", key, entry)
        return success(receipt(key, message_key="result.pool_duplicate" if existing else "result.pool_added",
                               message_args={"section": wf.section_label(entry["section"])}))

    def pool_remove(self, params):
        self.store.remove(self.account(), ALL_ROUNDS, "pool", params["id"])
        return success(receipt(params["id"]))

    def pool_rows(self) -> list[dict[str, Any]]:
        try:
            batch = self.registration.client.batch.get("code") if self.registration.client else None
        except AttributeError:
            batch = None
        rows = []
        for item in self.store.list(self.account(), ALL_ROUNDS, "pool"):
            entry, display = item["data"], item["data"]["display"]
            other_round = batch is not None and entry["batch"] != batch
            stale = self.clock() - entry["observed"] > STALE_SECONDS
            state = ("Other round" if other_round else "Read-only" if display.get("read_only") else
                     "Full" if display.get("full") else "Conflict" if display.get("conflict_state") == "yes" else
                     "Unknown availability" if display.get("full") is None else "Available")
            seats = (f"{display['enrolled']} of {display['capacity']} taken"
                     if display.get("capacity") is not None and display.get("enrolled") is not None else
                     "Seats unknown")
            rows.append({
                "id": item["key"], "section_id": item["key"], "code": display.get("code") or "",
                "course": display.get("course") or "", "section": display.get("section") or "",
                "teacher": display.get("teacher") or "", "meeting": display.get("meeting") or "",
                "credits": display.get("credits"), "category": display.get("category") or "",
                "seats": seats, "conflict_state": display.get("conflict_state") or "unknown",
                "state": state + (" · stale" if stale and not other_round else ""),
                "observed_at": iso(entry["observed"]), "batch": entry["batch"], "term": entry["term"],
                "usable": not other_round and not display.get("read_only"), "label": wf.section_label(entry["section"]),
                "section_data": dict(entry["section"], batch=entry["batch"], read_only=bool(display.get("read_only"))),
            })
        rows.sort(key=lambda row: (row["code"], row["section"]))
        return rows

    def pool_list(self, params):
        self.current()
        rows = self.pool_rows()
        keyword = params.get("keyword", "").strip().casefold()
        if keyword:
            rows = [row for row in rows if keyword in " ".join(str(row[name]) for name in (
                "code", "course", "section", "teacher", "category")).casefold()]
        start = int(params.get("cursor") or 0)
        end = start + params["limit"]
        return success({"items": rows[start:end], "next_cursor": str(end) if end < len(rows) else None,
                        "total": len(rows)})

    # ----- workflow records ---------------------------------------------

    def _load(self, workflow_id):
        stored = self.store.get(self.account(), ALL_ROUNDS, "workflow", workflow_id)
        return wf.load(stored) if stored else None

    def _put(self, graph):
        graph["updated"] = self.clock()
        self.store.put(self.account(), ALL_ROUNDS, "workflow", graph["id"], graph)

    def _migrate_queue(self, account, term, batch):
        """Once per account and round, turn the older queue into an unarmed, reviewable workflow."""
        marker = self.store.get(account, batch, "config", "workflow-migrated")
        if marker:
            return
        queue = self.store.get(account, batch, "rush", "campus-desk")
        self.store.put(account, batch, "config", "workflow-migrated", {"time": self.clock()})
        if not queue:
            return
        graph = wf.migrate_queue(queue, account, term, batch)
        if graph is not None:
            graph["created"] = self.clock()
            self._put(graph)

    def _summary(self, graph):
        run = self.runner.get(graph["run_id"]) if graph.get("run_id") else None
        start = next((node for node in graph["nodes"] if node["type"] == "start"), {})
        state = graph.get("state", "draft")
        if run and state in ("armed", "running"):
            state = run["state"] if run["state"] not in ("armed",) else state
        return {"id": graph["id"], "name": graph["name"], "state": RUN_STATES.get(state, state.capitalize()),
                "state_id": state, "revision": graph["revision"], "batch": graph["batch"], "term": graph["term"],
                "starts_at": start.get("start_at"), "nodes": len(graph["nodes"]),
                "sections": sum(node["type"] == "try" for node in graph["nodes"]),
                "updated": iso(graph.get("updated")), "migrated": graph.get("migrated_from") == "queue"}

    def list(self, params):
        account, term, batch = self.current()
        self._migrate_queue(account, term, batch)
        rows = [self._summary(wf.load(item["data"])) for item in self.store.list(account, ALL_ROUNDS, "workflow")]
        rows.sort(key=lambda row: row["name"].casefold())
        return success({"items": rows, "next_cursor": None, "total": len(rows)})

    def _diagnostics(self, graph):
        batch = self.registration.client.batch.get("code") if self.registration.client else None
        issues = wf.validate(graph, current_batch=batch)
        lines, plan = [], None
        if not wf.blocking(issues):
            plan = wf.compile_plan(graph, current_batch=batch)
            lines = wf.preview(plan, device_zone=datetime.now().astimezone().tzinfo)
        return issues, lines, plan

    def get(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        issues, lines, _plan = self._diagnostics(graph)
        run = self.run_state({"id": graph["id"]}).get("data", {}).get("run")
        return success({"workflow": graph, "diagnostics": issues, "preview": lines, "run": run,
                        "summary": self._summary(graph)})

    def create(self, params):
        account, term, batch = self.current()
        graph = wf.new_workflow(params["name"], account, term, batch)
        graph["created"] = self.clock()
        self._put(graph)
        return success(receipt(graph["id"], message_key="result.workflow_created",
                               message_args={"name": graph["name"]}))

    def _editable(self, graph):
        if graph.get("state") in ("armed", "running"):
            return failure("invalid_state", "error.workflow_armed")
        return None

    def save(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        problem = self._editable(graph)
        if problem:
            return problem
        if params["revision"] != graph["revision"]:
            return failure("invalid_state", "error.workflow_revision")
        try:
            incoming = wf.load(dict(params["graph"], format=wf.FORMAT, version=wf.VERSION))
        except wf.WorkflowError:
            return failure("invalid_state", "error.workflow_shape")
        graph.update(nodes=incoming["nodes"], edges=incoming["edges"], revision=graph["revision"] + 1)
        if graph.get("state") not in ("draft",):
            graph["state"] = "draft"
        self._put(graph)
        return success(receipt(graph["id"], message_key="result.workflow_saved",
                               message_args={"revision": str(graph["revision"])}))

    def rename(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        graph["name"] = params["name"].strip() or graph["name"]
        self._put(graph)
        return success(receipt(graph["id"]))

    def delete(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        problem = self._editable(graph)
        if problem:
            return problem
        self.store.remove(self.account(), ALL_ROUNDS, "workflow", graph["id"])
        return success(receipt(graph["id"]))

    def validate(self, params):
        self.current()
        try:
            graph = wf.load(dict(params["graph"], format=wf.FORMAT, version=wf.VERSION))
        except wf.WorkflowError:
            return failure("invalid_state", "error.workflow_shape")
        stored = self._load(graph.get("id") or "") if graph.get("id") else None
        graph.setdefault("revision", (stored or {}).get("revision", 1))
        graph.setdefault("name", (stored or {}).get("name", "Workflow"))
        graph.setdefault("id", "unsaved")
        issues, lines, _plan = self._diagnostics(graph)
        return success({"diagnostics": issues, "preview": lines})

    def rematch(self, params):
        """Match a node's section again in the current round: same course code and section index only."""
        account, _term, batch = self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        problem = self._editable(graph)
        if problem:
            return problem
        node = next((item for item in graph["nodes"] if item["id"] == params["node_id"]), None)
        if node is None or node["type"] != "try" or not node.get("section"):
            return failure("not_found", "error.not_found")
        old = node["section"]
        matches = [item["data"] for item in self.store.list(account, ALL_ROUNDS, "pool")
                   if item["data"]["batch"] == batch
                   and item["data"]["section"].get("course_number") == old.get("course_number")
                   and str(item["data"]["section"].get("class_index")) == str(old.get("class_index"))]
        if len(matches) != 1:
            return failure("invalid_state", "error.workflow_rematch", {"count": str(len(matches))})
        node["section"] = dict(matches[0]["section"], batch=batch)
        graph["revision"] += 1
        self._put(graph)
        return success(receipt(graph["id"], message_key="result.workflow_rematched"))

    # ----- arming and runs ----------------------------------------------

    def arm(self, params):
        account, _term, batch = self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        if graph.get("state") in ("armed", "running"):
            return failure("invalid_state", "error.workflow_armed")
        if params["revision"] != graph["revision"]:
            return failure("invalid_state", "error.workflow_revision")
        if graph["account"] != account:
            return failure("invalid_state", "error.workflow_account")
        issues = wf.validate(graph, current_batch=batch, now=datetime.fromtimestamp(self.clock(), timezone.utc))
        errors = wf.blocking(issues)
        if errors:
            return failure("invalid_state", "error.workflow_invalid", {"message": errors[0]["message"],
                                                                       "count": str(len(errors))})
        plan = wf.compile_plan(graph, current_batch=batch)
        start = datetime.fromisoformat(plan["start_at"]).timestamp()
        if start + LATE_GRACE_SECONDS < self.clock():
            return failure("invalid_state", "error.task_future")
        run = self.runner.new_run(graph, plan)
        graph.update(state="armed", armed_revision=graph["revision"], armed_batch=batch, run_id=run["run_id"],
                     late_start=False)
        self._put(graph)
        self._ensure_scheduler(batch)
        return success(receipt(graph["id"], message_key="result.workflow_armed",
                               message_args={"name": graph["name"]}))

    def _ensure_scheduler(self, batch):
        automation = self.provider.automation
        if automation is None:
            return
        client = self.provider.selection()
        automation._start(client, (self.account(), batch))
        if automation.scheduler is not None:
            automation.scheduler.update_power()

    def disarm(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        run = self.runner.get(graph.get("run_id")) if graph.get("run_id") else None
        if graph.get("state") == "running" or (run and run["state"] == "running"):
            # A running workflow is stopped instead: no new submissions, the in-flight one is still verified.
            self.runner.stop(run["run_id"])
            return success(receipt(graph["id"], message_key="result.workflow_stopping"))
        if run and run["state"] in ("armed", "missed", "waiting", "paused"):
            run.update(state="canceled", reason="Disarmed by the user.", finished=self.clock())
            for node in run["nodes"].values():
                if node["state"] == "queued":
                    node["state"] = "skipped"
            self.runner.save(run)
        graph["state"] = "draft"
        self._put(graph)
        scheduler = self.provider.automation.scheduler if self.provider.automation else None
        if scheduler is not None:
            scheduler.update_power()
        return success(receipt(graph["id"], message_key="result.workflow_disarmed"))

    def stop(self, params):
        """Served outside the provider lock so it works while a run holds it."""
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        if graph.get("run_id"):
            self.runner.stop(graph["run_id"])
        return success(receipt(graph["id"], message_key="result.workflow_stopping"))

    def start_late(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None or not graph.get("run_id"):
            return failure("not_found", "error.not_found")
        run = self.runner.get(graph["run_id"])
        if run is None or run["state"] != "missed":
            return failure("invalid_state", "error.workflow_not_missed")
        run.update(state="armed", reason="Late start approved by the user.")
        self.runner.save(run)
        graph.update(state="armed", late_start=True)
        self._put(graph)
        self._ensure_scheduler(graph["armed_batch"])
        return success(receipt(graph["id"], message_key="result.workflow_late_start"))

    def resume(self, params):
        self.current()
        graph = self._load(params["id"])
        if graph is None or not graph.get("run_id"):
            return failure("not_found", "error.not_found")
        run = self.runner.get(graph["run_id"])
        if run is None or run["state"] != "paused":
            return failure("invalid_state", "error.workflow_not_paused")
        graph["state"] = "running"
        self._put(graph)
        result = self.runner.execute(run["run_id"], resume=True)
        self._settle(graph, result)
        return success(receipt(graph["id"], message_key="result.workflow_resumed",
                               message_args={"state": RUN_STATES.get(result["state"], result["state"])}))

    def dry_run(self, params):
        """Walk the compiled plan with assumed outcomes. Never calls a provider write."""
        _account, _term, batch = self.current()
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        errors = wf.blocking(wf.validate(graph, current_batch=batch))
        if errors:
            return failure("invalid_state", "error.workflow_invalid", {"message": errors[0]["message"],
                                                                       "count": str(len(errors))})
        plan = wf.compile_plan(graph, current_batch=batch)
        run = self.runner.new_run(graph, plan, dry_run=True)
        result = self.runner.execute(run["run_id"], simulate=params.get("simulate") or {})
        return success({"run": self._run_view(result)})

    def _settle(self, graph, run):
        graph = self._load(graph["id"]) or graph
        graph["state"] = {"paused": "running", "running": "running"}.get(run["state"], "finished")
        if run["state"] == "paused":
            graph["state"] = "paused"
        self._put(graph)

    def _run_view(self, run):
        if run is None:
            return None
        view = copy.deepcopy(run)
        view.pop("plan", None)
        view["state_label"] = RUN_STATES.get(run["state"], run["state"].capitalize())
        view["started_at"], view["finished_at"] = iso(run.get("started")), iso(run.get("finished"))
        view["elapsed_ms"] = round(((run.get("finished") or self.clock()) - run["started"]) * 1000) \
            if run.get("started") else None
        view["titles"] = {node_id: step["title"] for node_id, step in run["plan"]["steps"].items()}
        return view

    def run_state(self, params):
        """Lock-free live state for the canvas and inspector."""
        graph = self._load(params["id"])
        if graph is None:
            return failure("not_found", "error.not_found")
        run = self.runner.get(graph["run_id"]) if graph.get("run_id") else None
        return success({"run": self._run_view(run), "state": graph.get("state", "draft")})

    # ----- scheduler hook -------------------------------------------------

    def armed(self, batch: str) -> list[dict[str, Any]]:
        if self.store is None or self.provider.account is None:
            return []
        rows = []
        for item in self.store.list(self.account(), ALL_ROUNDS, "workflow"):
            graph = item["data"]
            if graph.get("state") in ("armed", "running") and graph.get("armed_batch") == batch:
                rows.append(graph)
        return rows

    def keep_awake(self, now: float, batch: str) -> bool:
        """Armed runs hold the machine awake from a lead window before the start until they finish."""
        for graph in self.armed(batch):
            run = self.runner.get(graph.get("run_id") or "")
            if run is None or not run["plan"].get("keep_awake", True):
                continue
            if run["state"] == "running":
                return True
            if run["state"] not in ("armed", "waiting"):
                continue
            start = datetime.fromisoformat(run["plan"]["start_at"]).timestamp()
            deadline = run["plan"].get("deadline")
            if deadline and now >= datetime.fromisoformat(deadline).timestamp():
                continue
            if now >= start - KEEP_AWAKE_LEAD_SECONDS:
                return True
        return False

    def tick(self, now: float, batch: str, client) -> None:
        for graph in self.armed(batch):
            run = self.runner.get(graph.get("run_id") or "")
            if run is None:
                continue
            if run["state"] == "running" and run["run_id"] not in self.runner.stops and \
                    run["run_id"] not in self.recovered:
                # Found running without a live executor: the app restarted or the machine woke.
                self.recovered.add(run["run_id"])
                self.runner.recover(run)
                graph["state"] = "paused"
                self._put(graph)
                continue
            if run["state"] not in ("armed", "waiting"):
                continue
            plan = run["plan"]
            start = datetime.fromisoformat(plan["start_at"]).timestamp()
            if now < start:
                continue
            deadline = plan.get("deadline")
            if deadline and now >= datetime.fromisoformat(deadline).timestamp():
                run.update(state="expired", reason="The deadline passed before the run could start.",
                           finished=now)
                self.runner.save(run)
                graph["state"] = "finished"
                self._put(graph)
                continue
            if now - start > LATE_GRACE_SECONDS and not graph.get("late_start") and run["state"] == "armed":
                late = round(now - start)
                run.update(state="missed", reason=f"The start was missed by {late} seconds (the app was closed or "
                                                  "the computer was asleep). Choose Start late or Disarm.")
                self.runner.save(run)
                self.registration.notify("Registration workflow start missed", f"{graph['name']}: decide whether "
                                                                              "to start late.")
                continue
            sections_batch = {plan["steps"][node_id]["section"].get("batch", batch) for node_id in plan["order"]
                              if plan["steps"][node_id]["type"] == "try"}
            if graph["account"] != self.account() or sections_batch - {batch}:
                run.update(state="paused", reason="The account or round changed after arming.")
                self.runner.save(run)
                continue
            try:
                client.bootstrap()
            except SelectionAuthRequired:
                run.update(state="waiting", reason="Waiting for sign-in.")
                self.runner.save(run)
                raise
            if client.batch.get("code") != batch:
                run.update(state="paused", reason="The registration round changed after arming.")
                self.runner.save(run)
                continue
            if str(client.batch.get("canSelect")) != "1":
                if run["state"] != "waiting":
                    run.update(state="waiting", reason="The round is not open yet. Waiting until the deadline.")
                    self.runner.save(run)
                continue
            # This bootstrap can replace the business token held by a client
            # created for a previous catalog read. All run reads and writes
            # must use the client whose session was just validated.
            self.registration.client = client
            graph["state"] = "running"
            self._put(graph)
            run["state"] = "armed"
            self.runner.save(run)
            result = self.runner.execute(run["run_id"])
            self._settle(graph, result)
