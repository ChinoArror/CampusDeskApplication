"""Registration service shared by the live adapter and the offline fixture.

`RegistrationService` implements the registration operations of the Campus
Desk contract on top of any object with the `SelectionClient` interface. The
live provider passes the real client; offline runs pass
`registration_fixture.SyntheticSelectionClient`. Both therefore exercise the
same catalog scan, activity journal, write journal and test-enrollment code.

Nothing here keeps credentials. Records are stored under an opaque account
key plus the registration round, and every message shown to people is
redacted first.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from app.selection.client import (COURSE_ENDPOINT, FILTERS, SelectionAuthRequired,
                                  SelectionCategoryClosed, flatten_courses)
from app.selection.executor import SelectionExecutor
from app.selection.meetings import overlaps, parse_meetings, unreadable_parts

from desktop_ui.gateway import failure, read_json, receipt, success

CAMPUS_TIMEZONE = ZoneInfo("Asia/Shanghai")
CATEGORY_LABELS = read_json("wire_fields.en.json")["registration.query"]["category_values"]
# Display order of the categories the service may offer.
CATEGORY_ORDER = ("TJKC", "FANKC", "FAWKC", "XGXK", "SYKC", "CXKC", "TYKC", "FXKC", "QXKC")
READ_ONLY = {"QXKC"}
NOT_LISTABLE = {"SYKC": "Linked labs are chosen together with their primary section."}
FILTER_LABELS = {"nature": "Course nature", "course_kind": "Course type", "grade": "Program year",
                 "department": "Department", "major": "Major", "general_kind": "General education category",
                 "section": "Course block", "retake_kind": "Retake type", "credit_kind": "Credit category"}
FILTER_DICTIONARY = {"nature": "KCXZ", "course_kind": "KCLB", "general_kind": "XGXKLB", "section": "KCBK",
                     "retake_kind": "CXCKLX", "credit_kind": "XFLB"}
SORTS = {"default": "Service order", "course": "Course code", "teacher": "Instructor",
         "seats": "Most seats left", "credits": "Credits"}
SERVER_PAGE_SIZE = 50
MAX_PAGES = 200
HISTORY_CAP = 100
RUN_RETENTION = 200
HEALTH_REUSE_SECONDS = 60
RECENT_BUSINESS_READ = 60
STAGE_NAMES = {
    "submit_started": "Submit started", "submit_response": "Submit", "status": "Status poll",
    "verify": "Exact verification", "already_selected": "Already enrolled", "uncertain": "Result uncertain",
    "timeout": "Timed out", "cancelled": "Cancelled", "status_error": "Status read failed",
    "verify_error": "Verification failed", "auth_required": "Authorization lost", "precheck": "Precheck",
    "withdraw_started": "Withdrawal started", "withdraw_response": "Withdraw",
    "target_started": "Target started", "credit_limit_reached": "Credit limit reached",
    "rush_started": "Scheduled run started", "rush_finished": "Scheduled run finished",
    "watch_scan": "Vacancy scan", "watch_result": "Vacancy watch result", "rush_missed": "Start window missed",
    "rush_needs_review": "Needs review", "auth_paused": "Paused for sign-in", "session_restored": "Session restored",
}
# A scheduled run starts at rush_started; a vacancy-watch write starts at its first target.
START_PHASES = {"rush_started": "queue", "target_started": "watch"}
END_PHASES = {"rush_finished", "rush_needs_review", "watch_result"}
# Frequent bookkeeping events that are not part of a write run.
# Scan outcomes are separate top-level records in the unified activity log (A01), not journal runs.
IGNORED_PHASES = {"watch_scan", "rush_waiting_open", "watch_waiting_open", "watch_scan_result", "watch_blocked",
                  "watch_expired", "watch_paused", "scheduler_restarted"}
TERMINAL_RESULTS = {"selected": "Completed", "already_selected": "Completed", "rejected": "Rejected",
                    "failed": "Failed", "uncertain": "Needs review", "timeout": "Needs review",
                    "cancelled": "Cancelled", "withdrawn": "Completed", "already_absent": "Completed"}


def now_iso(clock: Callable[[], float]) -> str:
    return datetime.fromtimestamp(clock(), timezone.utc).isoformat()


def number_or_none(value: Any) -> float | None:
    """Parse a numeric string or number; a missing or malformed value is unknown, not zero."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def count_or_none(value: Any) -> int | None:
    parsed = number_or_none(value)
    return int(parsed) if parsed is not None and parsed >= 0 and parsed.is_integer() else None


def flag_or_none(value: Any) -> bool | None:
    if value is True or str(value) == "1":
        return True
    if value is False or str(value) == "0":
        return False
    return None


def text(value: Any) -> str:
    return "" if value is None else str(value)


class Redactor:
    """Remove the student number, business token and long digit runs from text."""

    MARKER = '<\u5b66\u53f7>'

    def __init__(self, client_ref: Callable[[], Any]):
        self.client_ref = client_ref

    def __call__(self, value: Any) -> str:
        message = text(value)
        client = self.client_ref()
        for secret in (getattr(client, "number", ""), getattr(client, "token", "")):
            if secret:
                message = message.replace(str(secret), "[redacted]")
        message = message.replace(self.MARKER, "[student ID]")
        return re.sub(r"\d{8,}", "[redacted]", message)


class ActivityJournal:
    """Thread-safe execution progress, readable while a write is still running.

    Executor and scheduler events land in an in-memory buffer guarded by its
    own short lock, never by the provider or executor lock. Each finished run
    is stored with its stages so the history survives restarts; the newest
    RUN_RETENTION runs per account and round are kept.
    """

    def __init__(self, store, scope: Callable[[], tuple[str, str] | None], redact: Callable[[Any], str],
                 clock: Callable[[], float] = time.time):
        self.store = store
        self.scope = scope
        self.redact = redact
        self.clock = clock
        self.lock = threading.Lock()
        self.runs: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        self.local = threading.local()
        self.loaded_scope = None
        # Bridges to the unified activity log: a pending record at start, the terminal record once at finish.
        self.on_start: Callable[[dict[str, Any]], None] | None = None
        self.on_finish: Callable[[dict[str, Any]], None] | None = None

    def _load(self):
        scope = self.scope()
        if scope == self.loaded_scope or scope is None or self.store is None:
            return
        self.loaded_scope = scope
        stored = sorted(self.store.list(*scope, "run"), key=lambda entry: entry["data"].get("started", 0))
        with self.lock:
            for entry in stored:
                if entry["key"] not in self.runs:
                    self.runs[entry["key"]] = entry["data"]
                    self.order.append(entry["key"])

    def start(self, kind: str, targets: list[str]) -> str:
        run_id = "run-" + uuid.uuid4().hex[:10]
        scope = self.scope()
        run = {"run_id": run_id, "kind": kind, "targets": list(targets), "total": len(targets), "completed": 0,
               "state": "Running", "started": self.clock(), "finished": None, "stages": [],
               "scope": list(scope) if scope else None}
        with self.lock:
            self.runs[run_id] = run
            self.order.append(run_id)
        self.local.run_id = run_id
        if self.on_start is not None:
            try:
                self.on_start(json.loads(json.dumps(run)))
            except Exception:  # noqa: BLE001 - the journal must keep working if the log is unavailable.
                pass
        return run_id

    def current(self) -> str | None:
        return getattr(self.local, "run_id", None)

    def event(self, event: dict[str, Any]) -> None:
        phase = text(event.get("phase"))
        if phase in IGNORED_PHASES:
            return
        run_id = event.get("run_id") or self.current()
        if run_id is None and phase in START_PHASES:
            run_id = self.start(START_PHASES[phase], [])
        if run_id is None:
            run_id = self.start(phase.split("_", 1)[0] or "event", [])
            self.local.run_id = None
            self._append(run_id, event)
            self.finish(run_id, None)
            return
        self._append(run_id, event)
        if phase in END_PHASES:
            self.finish(run_id, None)

    def _append(self, run_id: str, event: dict[str, Any]) -> None:
        phase = text(event.get("phase"))
        stage = {"stage": STAGE_NAMES.get(phase, phase.replace("_", " ").capitalize()), "phase": phase,
                 "class_id": text(event.get("class_id") or event.get("key")),
                 "at": self.clock(), "elapsed_ms": event.get("elapsed_ms"),
                 "duration_ms": event.get("duration_ms"), "code": text(event.get("code")),
                 "message": self.redact(event.get("message")), "transport": text(event.get("transport") or "")}
        if "selected" in event:
            stage["verified"] = bool(event["selected"])
        if "absent" in event:
            stage["verified"] = bool(event["absent"])
        with self.lock:
            run = self.runs.get(run_id)
            if run is None:
                return
            run["stages"].append(stage)
            if phase in ("verify", "already_selected", "uncertain", "timeout", "cancelled") or (
                    phase == "submit_response" and str(event.get("code")) != "1"):
                run["completed"] = min(run["total"] or run["completed"] + 1, run["completed"] + 1)

    def finish(self, run_id: str, result: str | None, message: str = "") -> dict[str, Any] | None:
        with self.lock:
            run = self.runs.get(run_id)
            if run is None:
                return None
            run["finished"] = self.clock()
            run["state"] = TERMINAL_RESULTS.get(result or "", run["state"] if result is None else "Finished")
            if result is None and run["state"] == "Running":
                run["state"] = "Finished"
            if message:
                run["message"] = self.redact(message)
            snapshot = json.loads(json.dumps(run))
        if getattr(self.local, "run_id", None) == run_id:
            self.local.run_id = None
        if self.on_finish is not None:
            try:
                self.on_finish(snapshot)
            except Exception:  # noqa: BLE001
                pass
        scope = run.get("scope")
        if self.store is not None and scope:
            self.store.put(scope[0], scope[1], "run", run_id, snapshot)
            stored = self.store.list(scope[0], scope[1], "run")
            for entry in sorted(stored, key=lambda item: item["data"].get("started", 0))[:-RUN_RETENTION]:
                self.store.remove(scope[0], scope[1], "run", entry["key"])
        return snapshot

    def active(self) -> bool:
        with self.lock:
            return any(run["state"] == "Running" for run in self.runs.values())

    def rows(self) -> list[dict[str, Any]]:
        """One record per stage, newest run first, ready for the activity page."""
        self._load()
        scope = self.scope()
        with self.lock:
            runs = [json.loads(json.dumps(self.runs[key])) for key in reversed(self.order)]
        rows = []
        for run in runs:
            if scope and run.get("scope") and tuple(run["scope"]) != tuple(scope):
                continue
            started = run["started"]
            total_ms = round(((run["finished"] or self.clock()) - started) * 1000)
            summary = (f"{run['kind'].capitalize()} run · {run['state']} · "
                       f"{run['completed']} of {run['total']} targets · {total_ms} ms")
            for index, stage in enumerate(run["stages"] or [{"stage": "Started", "class_id": "", "at": started,
                                                              "elapsed_ms": 0, "duration_ms": None, "code": "",
                                                              "message": "", "phase": "started"}]):
                stage_ms = stage.get("duration_ms")
                rows.append({
                    "id": f"{run['run_id']}-{index}", "section_id": stage["class_id"] or run["kind"],
                    "stage": stage["stage"],
                    "elapsed_ms": max(0, round(stage["elapsed_ms"] or (stage["at"] - started) * 1000)),
                    "status": stage["code"] or ("Verified" if stage.get("verified") else
                                                "Not found" if stage.get("verified") is False else run["state"]),
                    "message": stage["message"], "run_id": run["run_id"], "run_summary": summary,
                    "run_state": run["state"], "run_kind": run["kind"], "completed": run["completed"],
                    "total": run["total"], "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
                    "finished_at": (datetime.fromtimestamp(run["finished"], timezone.utc).isoformat()
                                    if run["finished"] else None),
                    "stage_ms": None if stage_ms is None else round(float(stage_ms), 1),
                    "total_ms": total_ms,
                })
        return rows


class WriteJournal:
    """Persistent identity for every registration write (S18).

    A record is stored before the write is sent, then updated with the
    verified outcome. A record left pending or uncertain (crash, timeout after
    sending) is reconciled against the authoritative enrolled list; it is
    never replayed.
    """

    OPEN = ("pending", "uncertain")

    def __init__(self, store, clock: Callable[[], float] = time.time):
        self.store = store
        self.clock = clock

    def begin(self, scope, kind: str, class_id: str, flow: str) -> str:
        op_id = "op-" + uuid.uuid4().hex[:12]
        self.store.put(scope[0], scope[1], "journal", op_id, {
            "op_id": op_id, "kind": kind, "class_id": class_id, "flow": flow, "state": "pending",
            "created": self.clock(), "batch": scope[1]})
        return op_id

    def finish(self, scope, op_id: str, state: str, result: dict[str, Any] | None = None) -> None:
        record = self.store.get(scope[0], scope[1], "journal", op_id) or {"op_id": op_id}
        record.update(state=state, updated=self.clock())
        if result:
            record["result"] = {key: result.get(key) for key in ("result", "total_ms") if key in result}
        self.store.put(scope[0], scope[1], "journal", op_id, record)

    def open_records(self, scope) -> list[dict[str, Any]]:
        return [entry["data"] for entry in self.store.list(scope[0], scope[1], "journal")
                if entry["data"].get("state") in self.OPEN]

    def reconcile(self, scope, selected_ids: set[str]) -> list[dict[str, Any]]:
        resolved = []
        for record in self.open_records(scope):
            present = record["class_id"] in selected_ids
            if record["kind"] == "add":
                state = "verified_selected" if present else "verified_not_applied"
            else:
                state = "verified_absent" if not present else "verified_still_enrolled"
            self.finish(scope, record["op_id"], state)
            resolved.append(dict(record, state=state))
        return resolved


class JournalingExecutor:
    """Executor wrapper that gives each write an identity and a journal record.

    Manual, test, watch and queue flows all use this wrapper over the shared
    `SelectionExecutor`, whose per-student lock keeps one write in flight.
    """

    def __init__(self, executor: SelectionExecutor, journal: WriteJournal, scope: Callable[[], tuple],
                 flow: str):
        self.executor = executor
        self.client = executor.client
        self.cancel = executor.cancel
        self.journal = journal
        self.scope = scope
        self.flow = flow

    def run(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        steps, started = [], time.perf_counter()
        for item in items:
            scope = self.scope()
            op_id = self.journal.begin(scope, "add", item["class_id"], self.flow)
            try:
                outcome = self.executor.run([item])
            except SelectionAuthRequired:
                self.journal.finish(scope, op_id, "uncertain")
                raise
            step = outcome["steps"][0] if outcome["steps"] else {"class_id": item["class_id"], "result": "cancelled"}
            state = {"selected": "verified_selected", "already_selected": "verified_selected",
                     "rejected": "rejected", "failed": "rejected"}.get(step["result"], "uncertain")
            self.journal.finish(scope, op_id, state, step)
            step["op_id"] = op_id
            steps.append(step)
        return {"steps": steps, "total_ms": round((time.perf_counter() - started) * 1000, 3)}

    def withdraw(self, class_id: str) -> dict[str, Any]:
        scope = self.scope()
        op_id = self.journal.begin(scope, "delete", class_id, self.flow)
        result = self.executor.withdraw(class_id)
        state = {"withdrawn": "verified_absent", "already_absent": "verified_absent",
                 "rejected": "rejected", "failed": "rejected"}.get(result["result"], "uncertain")
        self.journal.finish(scope, op_id, state, result)
        result["op_id"] = op_id
        return result


class IncompleteRead(Exception):
    def __init__(self, category: str, page: int, fetched_sections: int):
        super().__init__(category)
        self.category, self.page, self.fetched_sections = category, page, fetched_sections


def paginate(rows: list[dict[str, Any]], params: dict[str, Any], *, total: int | None, meta=None):
    cursor = params.get("cursor")
    if cursor is not None and not str(cursor).isdecimal():
        return failure("invalid_cursor", "error.invalid_cursor")
    start = int(cursor or 0)
    end = start + params["limit"]
    data = {"items": rows[start:end], "next_cursor": str(end) if end < len(rows) else None, "total": total}
    if meta is not None:
        data["meta"] = meta
    return success(data)


class RegistrationService:
    def __init__(self, client: Callable[[], Any], store, account: Callable[[], tuple[str, str] | None], *,
                 clock: Callable[[], float] = time.time, server_page_size: int = SERVER_PAGE_SIZE,
                 poll_interval: float = 0.1, sleep: Callable[[float], None] = time.sleep,
                 notify: Callable[[str, str], None] | None = None):
        """`client` returns a bootstrapped selection client for the active account.

        `account` returns (opaque account key, display label) or None.
        """
        self._client_factory = client
        self.store = store
        self.account = account
        self.clock = clock
        self.server_page_size = server_page_size
        self.poll_interval = poll_interval
        saved_poll = store.get("application", "settings", "config", "executor") if store is not None else None
        if saved_poll is not None:
            try:
                self.poll_interval = max(10, min(5000, int(saved_poll["poll_interval_ms"]))) / 1000
            except (KeyError, TypeError, ValueError):
                pass
        self.sleep = sleep
        self.notify = notify or (lambda title, detail: None)
        self.client: Any = None
        self.section_cache: dict[str, tuple[str, dict[str, Any]]] = {}
        self.snapshots: dict[str, list[dict[str, Any]]] = {}
        self.last_business_read = 0.0
        self.last_success: float | None = None
        self.health_state = "disconnected"
        self.cached_context: dict[str, Any] | None = None
        self.redact = Redactor(lambda: self.client)
        self.activity = ActivityJournal(store, self.scope, self.redact, clock)
        self.writes = WriteJournal(store, clock) if store is not None else None

    # ----- scope and client ----------------------------------------------

    def scope(self) -> tuple[str, str] | None:
        account = self.account()
        if account is None or self.client is None or not self.client.batch:
            return None
        return account[0], self.client.batch.get("code", "")

    def connect(self) -> Any:
        try:
            self.client = self._client_factory()
        except SelectionAuthRequired:
            self.health_state = "reauthentication_required"
            raise
        self._business_read()
        return self.client

    def _business_read(self) -> None:
        self.last_business_read = self.clock()
        self.last_success = self.last_business_read
        self.health_state = "ready"

    def reset(self) -> None:
        """Forget everything loaded for the previous account or round."""
        self.client = None
        self.section_cache.clear()
        self.snapshots.clear()
        self.cached_context = None
        self.health_state = "disconnected"
        self.activity.loaded_scope = None

    # ----- context, categories and dictionaries --------------------------

    def context(self, params: dict[str, Any]) -> dict[str, Any]:
        client = self.connect()
        offered = {entry["type"]: entry["name"] for entry in client.categories()}
        self._business_read()
        can_select = str(client.batch.get("canSelect")) == "1"
        categories = []
        for code in CATEGORY_ORDER:
            if code not in CATEGORY_LABELS:
                continue
            listable = code in COURSE_ENDPOINT and code not in NOT_LISTABLE
            enabled = listable and code in offered
            reason = ("" if enabled else NOT_LISTABLE.get(code) or
                      ("Not offered in this round." if listable else "Not supported by this service."))
            categories.append({"id": code, "label": CATEGORY_LABELS[code], "server_label": text(offered.get(code)),
                               "enabled": enabled, "read_only": code in READ_ONLY, "reason": reason})
        account = self.account()
        context = {"account": account[1] if account else "", "term": text(client.batch.get("schoolTerm")),
                   "batch": text(client.batch.get("code")), "batch_name": text(client.batch.get("name")),
                   "can_select": can_select,
                   "closed_reason": "" if can_select else "This registration round is not open for changes.",
                   "fetched_at": now_iso(self.clock), "categories": categories,
                   "server_offset_seconds": round(float(getattr(client, "server_offset_seconds", 0.0)), 3)}
        self.cached_context = context
        return success(context)

    def options(self, params: dict[str, Any]) -> dict[str, Any]:
        category = params["category"]
        client = self.connect()
        if category and category not in COURSE_ENDPOINT:
            return failure("invalid_state", "error.catalog_category")
        dictionary = client.dictionary() if category else {}
        filters = []
        for name in FILTERS.get(category, {}):
            code = FILTER_DICTIONARY.get(name)
            choices = [{"value": text(item.get("code")), "label": text(item.get("name") or item.get("code"))}
                       for item in (dictionary.get(code) or []) if item.get("code")] if code else []
            filters.append({"name": name, "label": FILTER_LABELS.get(name, name), "choices": choices,
                            "free_text": not choices})
        return success({"category": category, "filters": filters,
                        "sorts": [{"value": key, "label": label} for key, label in SORTS.items()]})

    # ----- catalog ---------------------------------------------------------

    def _scope_categories(self, client, category: str) -> list[str]:
        offered = [entry["type"] for entry in client.categories()]
        if category:
            if category not in offered:
                raise LookupError(category)
            return [category]
        return [code for code in CATEGORY_ORDER if code in offered and code not in READ_ONLY
                and code not in NOT_LISTABLE]

    def _normalize(self, section: dict[str, Any], batch: str, fetched_at: str, server_excluded_conflicts: bool):
        capacity, selected = count_or_none(section.get("capacity")), count_or_none(section.get("selected"))
        full = flag_or_none(section.get("is_full"))
        if full is None and capacity is not None and selected is not None and capacity > 0:
            full = selected >= capacity  # Counts are only a fallback for a missing service flag.
        conflict = flag_or_none(section.get("is_conflict"))
        if conflict is None and server_excluded_conflicts:
            conflict = False  # The service already excluded conflicting sections.
        credits = number_or_none(section.get("credit"))
        category = section["category"]
        state = ("Full" if full else "Conflict" if conflict else
                 "Unknown availability" if full is None else "Available")
        code = text(section.get("course_number"))
        class_id = text(section.get("class_id"))
        return {
            "id": class_id, "course_id": code or class_id, "code": code, "course": text(section.get("course_name")),
            "section": text(section.get("class_index")), "category": CATEGORY_LABELS.get(category, category),
            "teacher": text(section.get("teacher")), "credits": credits, "meeting": text(section.get("place")),
            "capacity": capacity, "enrolled": selected, "conflict": bool(conflict),
            "category_id": category, "department": text(section.get("department")),
            "nature": text(section.get("nature")), "course_kind": text(section.get("course_kind")),
            "hours": number_or_none(section.get("hours")),
            "remaining": None if capacity is None or selected is None else max(0, capacity - selected),
            "full": full, "conflict_state": "yes" if conflict else "no" if conflict is False else "unknown",
            "availability": state, "need_book": flag_or_none(section.get("need_book")),
            "has_test": flag_or_none(section.get("has_test")), "chosen": flag_or_none(section.get("is_chosen")),
            "read_only": category in READ_ONLY, "fetched_at": fetched_at, "batch": batch,
            "unreadable_meeting": "; ".join(unreadable_parts(section.get("place"))),
        }

    def _scan(self, client, categories, keyword, filters, conflict, complete, *, skip_closed=False):
        """Read the scoped categories. A complete scan continues past empty filtered pages."""
        rows, seen = [], {}
        stats = {"fetched_pages": 0, "expected_courses": 0, "fetched_courses": 0, "duplicates": 0,
                 "closed_categories": []}
        fetched_at = now_iso(self.clock)
        batch = client.batch["code"]
        for category in categories:
            page, collected, total = 0, 0, None
            while page < MAX_PAGES:
                try:
                    raw, total = client.list_courses(category, keyword=keyword, filters=filters or None,
                                                     conflict=conflict, page=page,
                                                     page_size=self.server_page_size)
                except SelectionAuthRequired:
                    raise
                except SelectionCategoryClosed as error:
                    if page:
                        raise IncompleteRead(category, page, len(rows)) from error
                    if not skip_closed:
                        raise
                    stats["closed_categories"].append(category)
                    break
                except Exception as error:
                    raise IncompleteRead(category, page, len(rows)) from error
                stats["fetched_pages"] += 1
                collected += len(raw)
                for section in flatten_courses(category, raw):
                    class_id = text(section.get("class_id"))
                    if not class_id:
                        continue  # A malformed record never discards the rest of the page.
                    if class_id in seen:
                        stats["duplicates"] += 1
                        continue
                    row = self._normalize(section, batch, fetched_at, conflict == "1")
                    seen[class_id] = row
                    self.section_cache[class_id] = (batch, section)
                    rows.append(row)
                if not complete or not raw or collected >= total:
                    break
                page += 1
            stats["expected_courses"] += total or 0
            stats["fetched_courses"] += collected
        self._business_read()
        return rows, stats, fetched_at

    @staticmethod
    def _sort(rows, mode):
        if mode == "course":
            rows.sort(key=lambda row: (row["code"], row["section"]))
        elif mode == "teacher":
            rows.sort(key=lambda row: (row["teacher"], row["code"]))
        elif mode == "seats":
            rows.sort(key=lambda row: -1 if row["remaining"] is None else row["remaining"], reverse=True)
        elif mode == "credits":
            rows.sort(key=lambda row: (row["credits"] is None, row["credits"] or 0, row["code"]))

    def catalog(self, params: dict[str, Any]) -> dict[str, Any]:
        client = self.connect()
        category = params.get("category") or ""
        filters = {key: value for key, value in (params.get("filters") or {}).items() if value}
        sort = params.get("sort") or "default"
        try:
            categories = self._scope_categories(client, category)
        except LookupError:
            return failure("invalid_state", "error.catalog_category")
        if filters and (not category or set(filters) - FILTERS[category].keys()):
            return failure("invalid_state", "error.catalog_filter")
        if not categories:
            return paginate([], params, total=0, meta=self._meta(client, [], {}, now_iso(self.clock), True, 0, 0))
        local = (params["open_only"] or params["hide_conflicts"] or params["min_credits"] is not None
                 or params["max_credits"] is not None or not category or sort != "default")
        # Read the same catalog as the site's default query. The alternate
        # checkConflict value has no verified exclusion semantics; filter the
        # returned per-section isConflict flags locally across all pages.
        conflict = "2"
        key = json.dumps([self.scope(), categories, params["keyword"].strip(), filters, conflict], sort_keys=True)
        cursor = params.get("cursor")
        if local:
            if cursor is None or key not in self.snapshots:
                try:
                    rows, stats, fetched_at = self._scan(client, categories, params["keyword"], filters, conflict,
                                                         complete=True, skip_closed=not category)
                except SelectionCategoryClosed:
                    return failure("category_closed", "error.catalog_category_closed",
                                   {"category": CATEGORY_LABELS.get(category, category)})
                except IncompleteRead as error:
                    return failure("incomplete_read", "error.catalog_incomplete", {
                        "category": CATEGORY_LABELS.get(error.category, error.category), "page": error.page + 1},
                        retryable=True)
                self.snapshots[key] = (rows, stats, fetched_at)
            rows, stats, fetched_at = self.snapshots[key]
            unverified = sum(1 for row in rows if params["open_only"] and row["full"] is None)
            matched = [row for row in rows if self._keep(row, params)]
            self._sort(matched, sort)
            meta = self._meta(client, categories, stats, fetched_at, True, len(rows), unverified)
            return paginate(matched, params, total=len(matched), meta=meta)
        # Single category, no local predicate: use the service's own pages.
        if cursor is not None and not str(cursor).isdecimal():
            return failure("invalid_cursor", "error.invalid_cursor")
        page = int(cursor or 0)
        try:
            raw, total = client.list_courses(categories[0], keyword=params["keyword"], filters=filters or None,
                                             conflict=conflict, page=page, page_size=params["limit"])
        except SelectionAuthRequired:
            raise
        except SelectionCategoryClosed:
            if page == 0:
                return failure("category_closed", "error.catalog_category_closed",
                               {"category": CATEGORY_LABELS.get(categories[0], categories[0])})
            return failure("incomplete_read", "error.catalog_incomplete",
                           {"category": CATEGORY_LABELS.get(categories[0], categories[0]), "page": page + 1},
                           retryable=True)
        except Exception:
            return failure("incomplete_read", "error.catalog_incomplete",
                           {"category": CATEGORY_LABELS.get(categories[0], categories[0]), "page": page + 1},
                           retryable=True)
        fetched_at = now_iso(self.clock)
        rows = []
        for section in flatten_courses(categories[0], raw):
            if text(section.get("class_id")):
                self.section_cache[text(section["class_id"])] = (client.batch["code"], section)
                rows.append(self._normalize(section, client.batch["code"], fetched_at, False))
        self._business_read()
        more = (page + 1) * params["limit"] < total
        stats = {"fetched_pages": 1, "expected_courses": total, "fetched_courses": len(raw), "duplicates": 0}
        return success({"items": rows, "next_cursor": str(page + 1) if more else None, "total": None,
                        "meta": self._meta(client, categories, stats, fetched_at, not more, len(rows), 0)})

    @staticmethod
    def _keep(row, params) -> bool:
        if params["open_only"] and row["full"] is not False:
            return False  # Full, or availability could not be verified.
        if params["hide_conflicts"] and row["conflict_state"] != "no":
            return False
        credits = row["credits"]
        if params["min_credits"] is not None and (credits is None or credits < params["min_credits"]):
            return False
        if params["max_credits"] is not None and (credits is None or credits > params["max_credits"]):
            return False
        return True

    def _meta(self, client, categories, stats, fetched_at, complete, sections, unverified):
        account = self.account()
        closed = stats.get("closed_categories", [])
        return {"scope": [code for code in categories if code not in closed], "complete": complete,
                "closed_categories": [CATEGORY_LABELS.get(code, code) for code in closed],
                "fetched_at": fetched_at, "sections": sections,
                "unverified": unverified, "account": account[1] if account else "",
                "term": text(client.batch.get("schoolTerm")), "batch": text(client.batch.get("code")),
                **{name: stats.get(name, 0) for name in ("fetched_pages", "expected_courses",
                                                          "fetched_courses", "duplicates")}}

    def details(self, params: dict[str, Any]) -> dict[str, Any]:
        cached = self.section_cache.get(params["section_id"])
        client = self.connect()
        if cached is None or cached[0] != client.batch["code"]:
            return failure("not_found", "error.not_found")
        response = client.class_details(params["section_id"])
        if str(response.get("code")) != "1":
            return failure("provider_error", "error.provider", {"message": self.redact(response.get("msg"))})
        data = response.get("data") or {}
        return success({"section_id": params["section_id"],
                        "fields": [{"name": key, "value": self.redact(value)} for key, value in data.items()
                                   if not isinstance(value, (dict, list))]})

    # ----- search history and presets (S08) -------------------------------

    @staticmethod
    def canonical_query(params: dict[str, Any]) -> dict[str, Any]:
        keys = ("keyword", "category", "filters", "sort", "open_only", "hide_conflicts", "min_credits", "max_credits")
        query = {key: params.get(key) for key in keys}
        query["keyword"] = (query["keyword"] or "").strip()
        query["filters"] = {key: value for key, value in sorted((query["filters"] or {}).items()) if value}
        query["category"] = query["category"] or ""
        query["sort"] = query["sort"] or "default"
        return query

    def remember(self, params: dict[str, Any]) -> None:
        scope = self.scope()
        if scope is None or self.store is None:
            return
        query = self.canonical_query(params)
        key = json.dumps(query, sort_keys=True)
        entries = self.store.list(*scope, "search_history")
        for entry in entries:
            if entry["data"].get("canonical") == key:
                self.store.remove(*scope, "search_history", entry["key"])
        self.store.put(*scope, "search_history", uuid.uuid4().hex,
                       {"canonical": key, "query": query, "time": now_iso(self.clock)})
        for entry in self.store.list(*scope, "search_history")[HISTORY_CAP:]:
            self.store.remove(*scope, "search_history", entry["key"])

    def history(self, params):
        scope = self.scope_or_connect()
        rows = [{"id": entry["key"], "label": self._query_label(entry["data"]["query"]),
                 "query": entry["data"]["query"], "time": entry["data"]["time"]}
                for entry in self.store.list(*scope, "search_history")] if scope else []
        return paginate(rows, params, total=len(rows))

    def presets(self, params):
        scope = self.scope_or_connect()
        rows = sorted(({"id": entry["key"], "label": entry["data"]["name"], "query": entry["data"]["query"],
                        "time": entry["data"]["time"]} for entry in self.store.list(*scope, "saved_search")),
                      key=lambda row: row["label"].casefold()) if scope else []
        return paginate(rows, params, total=len(rows))

    def save_preset(self, params):
        scope = self.scope_or_connect()
        name = params["name"].strip()
        if not name:
            return failure("invalid_state", "error.missing_name")
        key = params.get("id") or uuid.uuid4().hex
        self.store.put(*scope, "saved_search", key, {"name": name, "query": self.canonical_query(params["query"]),
                                                      "time": now_iso(self.clock)})
        return success(receipt(key))

    def rename_preset(self, params):
        scope = self.scope_or_connect()
        record = self.store.get(*scope, "saved_search", params["id"])
        if record is None:
            return failure("not_found", "error.not_found")
        if not params["name"].strip():
            return failure("invalid_state", "error.missing_name")
        record["name"] = params["name"].strip()
        self.store.put(*scope, "saved_search", params["id"], record)
        return success(receipt(params["id"]))

    def delete_preset(self, params):
        scope = self.scope_or_connect()
        if self.store.get(*scope, "saved_search", params["id"]) is None:
            return failure("not_found", "error.not_found")
        self.store.remove(*scope, "saved_search", params["id"])
        return success(receipt(params["id"]))

    def scope_or_connect(self):
        if self.scope() is None:
            self.connect()
        return self.scope()

    @staticmethod
    def _query_label(query):
        parts = [query["keyword"] or "Any keyword",
                 CATEGORY_LABELS.get(query["category"], "All available categories")]
        if query.get("open_only"):
            parts.append("open seats")
        if query.get("hide_conflicts"):
            parts.append("no conflicts")
        return " · ".join(parts)

    # ----- executor, activity and writes ----------------------------------

    def set_poll_interval_ms(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or not 10 <= value <= 5000:
            raise ValueError("Choose a polling interval from 10 to 5000 ms.")
        if self.store is not None:
            self.store.put("application", "settings", "config", "executor", {"poll_interval_ms": value})
        self.poll_interval = value / 1000

    def executor(self, client, flow: str, listener=None) -> JournalingExecutor:
        journal = self.activity.event

        def progress(event):
            journal(event)
            if listener is not None:
                listener(event)
        base = SelectionExecutor(client, poll_interval=lambda: self.poll_interval, sleep=self.sleep, progress=progress)
        return JournalingExecutor(base, self.writes, self.scope, flow)

    def activity_rows(self, params):
        """Served without the provider lock so progress is visible during a write."""
        rows = self.activity.rows()
        keyword = params.get("keyword", "").strip().casefold()
        if keyword:
            rows = [row for row in rows if any(keyword in text(value).casefold() for value in row.values())]
        return paginate(rows, params, total=len(rows), meta={"running": self.activity.active()})

    def _section_for_write(self, client, section_id):
        cached = self.section_cache.get(section_id)
        if cached is None:
            return None, failure("not_found", "error.not_found")
        batch, section = cached
        if batch != client.batch.get("code"):
            return None, failure("invalid_state", "error.registration_round_changed")
        if str(client.batch.get("canSelect")) != "1":
            return None, failure("invalid_state", "error.registration_closed")
        if section["category"] in READ_ONLY:
            return None, failure("invalid_state", "error.registration_read_only")
        if flag_or_none(section.get("has_test")) and not section.get("test_class_id"):
            return None, failure("invalid_state", "error.registration_linked_lab")
        return section, None

    def submit(self, params, *, flow="manual"):
        client = self.connect()
        section, problem = self._section_for_write(client, params["section_id"])
        if problem:
            return problem
        run_id = self.activity.start(flow, [section["class_id"]])
        try:
            step = self.executor(client, flow).run([section])["steps"][0]
        except SelectionAuthRequired:
            self.activity.finish(run_id, "uncertain", "Authorization was lost during the write.")
            self.health_state = "reauthentication_required"
            raise
        self.activity.finish(run_id, step["result"], step.get("message") or "")
        return self._write_result(step, ("selected",), run_id)

    def _write_result(self, step, valid, run_id):
        result = step["result"]
        if result in valid:
            self.notify("Registration verified", f"Section {step['class_id']} was verified.")
            return success(receipt(step["class_id"], message_key="result.registration_verified",
                                   message_args={"section": step["class_id"], "run": run_id}))
        if result in ("uncertain", "timeout", "cancelled"):
            self.notify("Registration needs review", f"The result for {step['class_id']} is not confirmed.")
            return failure("uncertain_result", "error.registration_uncertain",
                           {"section": step["class_id"], "run": run_id})
        if result == "already_selected":
            return failure("already_enrolled", "error.already_enrolled")
        return failure("registration_result", "error.provider", {"message": self.redact(step.get("message") or result)})

    def test_enrollment(self, params):
        """One real (in fixture mode, mocked) enrollment for an exact queued section (S03)."""
        if not params.get("acknowledged") or params.get("confirm_section_id") != params["section_id"]:
            return failure("invalid_state", "error.test_confirmation")
        client = self.connect()
        scope = self.scope()
        queued = self.store.get(*scope, "rush", "campus-desk") if self.store is not None else None
        targets = {item["class_id"] for item in (queued or {}).get("candidates", [])}
        if self.store is not None:
            # Sections in the S13 preselection pool for this round are queued sections too.
            targets |= {entry["key"] for entry in self.store.list(scope[0], "~all-rounds", "pool")
                        if entry["data"].get("batch") == scope[1]}
        if params["section_id"] not in targets:
            return failure("invalid_state", "error.test_not_queued")
        section, problem = self._section_for_write(client, params["section_id"])
        if problem:
            return problem
        if params["section_id"] in client.selected_ids():
            return failure("already_enrolled", "error.already_enrolled")
        run_id = self.activity.start("test", [section["class_id"]])
        try:
            step = self.executor(client, "test").run([section])["steps"][0]
        except SelectionAuthRequired:
            self.activity.finish(run_id, "uncertain", "Authorization was lost during the test.")
            raise
        self.activity.finish(run_id, step["result"], step.get("message") or "")
        if self.store is not None:
            self.store.put(*scope, "operation", run_id, {"kind": "test_enrollment", "class_id": section["class_id"],
                                                         "result": step["result"], "time": self.clock()})
        return self._write_result(step, ("selected",), run_id)

    def check_connection(self, params):
        """Read-only queue check: processing state and selected results, no writes."""
        client = self.connect()
        state = client.student_status()
        client.selected_rows()
        self._business_read()
        if str(state.get("code")) in ("1", "-1"):
            return success(receipt(params.get("id"), message_key="result.queue_test"))
        return failure("invalid_state", "error.provider", {"message": self.redact(state.get("msg") or "Busy.")})

    def withdraw(self, params):
        client = self.connect()
        current = next((row for row in self.enrolled_rows(client) if row["id"] == params["id"]), None)
        if not current or not current["can_withdraw"]:
            return failure("withdrawal_blocked", "error.withdrawal_blocked")
        run_id = self.activity.start("withdrawal", [params["id"]])
        result = self.executor(client, "withdrawal").withdraw(params["id"])
        self.activity.finish(run_id, result["result"], result.get("message") or "")
        if result["result"] in ("withdrawn", "already_absent"):
            return success(receipt(params["id"], message_key="result.withdrawal_verified",
                                   message_args={"section": params["id"]}))
        if result["result"] == "uncertain":
            return failure("uncertain_result", "error.registration_uncertain", {"section": params["id"], "run": run_id})
        return failure("registration_result", "error.provider", {"message": self.redact(result.get("message"))})

    def reconcile(self) -> list[dict[str, Any]]:
        """Resolve writes left pending by a crash or an uncertain delivery, without replaying them."""
        if self.writes is None:
            return []
        client = self.connect()
        resolved = self.writes.reconcile(self.scope(), client.selected_ids())
        for record in resolved:
            run_id = self.activity.start("reconciliation", [record["class_id"]])
            self.activity.event({"phase": "verify", "class_id": record["class_id"],
                                 "selected": record["state"] == "verified_selected",
                                 "message": f"Recovered {record['flow']} write: {record['state'].replace('_', ' ')}"})
            self.activity.finish(run_id, None)
        return resolved

    # ----- results, history and preview ----------------------------------

    def enrolled_rows(self, client):
        rows = []
        for row in client.selected_rows():
            section_id = text(row.get("teachingClassID"))
            if not section_id:
                continue
            can = flag_or_none(row.get("canDelete"))
            rows.append({"id": section_id, "section_id": section_id, "code": text(row.get("courseNumber")),
                         "course": text(row.get("courseName")), "teacher": text(row.get("teacherName")),
                         "credits": number_or_none(row.get("credit")), "meeting": text(row.get("teachingPlace")),
                         "can_withdraw": bool(can), "round": text(row.get("electiveBatchCode") or client.batch.get("code")),
                         "rank": count_or_none(row.get("chooseVolunteer")),
                         "state": text(row.get("selectStatus")) or "Selected",
                         "withdraw_reason": "" if can else "The service does not allow withdrawing this section."})
        self._business_read()
        return rows

    def enrolled(self, params):
        return paginate(self.enrolled_rows(self.connect()), params, total=None)

    def withdrawals(self, params):
        client = self.connect()
        rows = []
        for index, row in enumerate(client.return_logs()):
            raw_time = text(row.get("deleteOperateTime")).strip()
            when = None
            for parse in (datetime.fromisoformat, lambda value: datetime.strptime(value, "%Y-%m-%d %H:%M:%S")):
                try:
                    stamp = parse(raw_time)
                    when = (stamp if stamp.tzinfo else stamp.replace(tzinfo=CAMPUS_TIMEZONE)).isoformat()
                    break
                except ValueError:
                    continue
            section = text(row.get("teachingClassID") or row.get("courseNumber")) or f"record-{index}"
            rows.append({"id": f"{section}-{index}", "section_id": section, "course": text(row.get("courseName")),
                         "requested_at": when or "1970-01-01T00:00:00+00:00",
                         "status": text(row.get("deleteOperateTypeName")),
                         "message": text(row.get("deleteOperatePersonName")),
                         "teacher": text(row.get("teacherName")), "operator": text(row.get("deleteOperatePersonName")),
                         "credits": number_or_none(row.get("credit")), "campus": text(row.get("campus")),
                         "time_known": when is not None, "original_time": raw_time})
        self._business_read()
        start, end = params.get("from_date"), params.get("to_date")
        kind = (params.get("operation") or "").strip().casefold()
        rows = [row for row in rows if (not start or (row["time_known"] and row["requested_at"][:10] >= start))
                and (not end or (row["time_known"] and row["requested_at"][:10] <= end))
                and (not kind or kind in row["status"].casefold())]
        keyword = params.get("keyword", "").strip().casefold()
        if keyword:
            rows = [row for row in rows if any(keyword in text(value).casefold() for value in row.values())]
        rows.sort(key=lambda row: (row["time_known"], row["requested_at"]), reverse=True)
        return paginate(rows, params, total=len(rows))

    def preview(self, params, plan_sections: dict[str, dict], extra_layers: dict[str, list[str]]):
        """Combine confirmed, plan, watch and queue layers for one week (S16)."""
        client = self.connect()
        layers = [("Confirmed", row["id"], row["course"], row["meeting"], row["teacher"], row["credits"])
                  for row in self.enrolled_rows(client)]
        shown = {entry[1] for entry in layers}
        for state, ids in (("Planned", list(plan_sections)), *extra_layers.items()):
            for section_id in ids:
                if section_id in shown:
                    continue  # A section appears once, in its first layer: confirmed, planned, watched, queued.
                shown.add(section_id)
                section = plan_sections.get(section_id) or (self.section_cache.get(section_id) or (None, None))[1]
                if section:
                    layers.append((state, section_id, text(section.get("course_name")), text(section.get("place")),
                                   text(section.get("teacher")), number_or_none(section.get("credit"))))
        segments = []
        for state, section_id, course, meeting, teacher, credits in layers:
            parsed = parse_meetings(meeting)
            for index, segment in enumerate(parsed):
                segments.append((state, section_id, course, teacher, segment, index))
        rows = []
        week = params["week"]
        for state, section_id, course, teacher, segment, index in segments:
            if week not in segment["weeks"]:
                continue
            clashes = sorted({other[1] for other in segments if other[1] != section_id
                              and week in other[4]["weeks"] and overlaps(segment, other[4])})
            rows.append({"id": f"{section_id}-{index}-{week}", "course": course, "day": segment["weekday"],
                         "start_period": segment["first_period"], "end_period": segment["last_period"],
                         "room": segment["room"] or segment["source"], "teacher": teacher, "state": state,
                         "conflicts_with": ", ".join(clashes), "source": segment["source"]})
        confirmed_credits = sum(entry[5] or 0 for entry in layers if entry[0] == "Confirmed")
        added = {entry[1]: entry[5] for entry in layers if entry[0] != "Confirmed"}
        unreadable = [{"section_id": entry[1], "course": entry[2], "text": entry[3]}
                      for entry in layers if entry[3] and not parse_meetings(entry[3])]
        return paginate(rows, params, total=len(rows), meta={
            "confirmed_credits": confirmed_credits,
            "added_credits": sum(value or 0 for value in added.values()),
            "unknown_credit_sections": sorted(key for key, value in added.items() if value is None),
            "unreadable": unreadable})

    # ----- session health (S17) -------------------------------------------

    def health(self, params):
        recent = self.clock() - self.last_business_read
        if self.health_state == "ready" and recent < RECENT_BUSINESS_READ and not params.get("force"):
            return success(self._health(deduplicated=True))
        try:
            client = self.connect()
            state = client.student_status()
        except SelectionAuthRequired:
            self.health_state = "reauthentication_required"
            return success(self._health(deduplicated=False))
        except Exception:
            self.health_state = "network_failure"
            return success(self._health(deduplicated=False))
        self.health_state = "ready" if str(state.get("code")) in ("1", "-1", "0") else "unavailable"
        if self.health_state == "ready":
            self._business_read()
        return success(self._health(deduplicated=False))

    def _health(self, deduplicated):
        return {"state": self.health_state, "deduplicated": deduplicated,
                "last_success": (datetime.fromtimestamp(self.last_success, timezone.utc).isoformat()
                                 if self.last_success else None)}

    # ----- preferences (S12) ----------------------------------------------

    def preference_warnings(self, rows: list[dict[str, Any]]) -> dict[str, str]:
        warnings: dict[str, list[str]] = {row["id"]: [] for row in rows}
        ranks: dict[int, list[str]] = {}
        courses: dict[str, list[str]] = {}
        for row in rows:
            ranks.setdefault(row["rank"], []).append(row["id"])
            section = (self.section_cache.get(row["section_id"]) or (None, {}))[1] or {}
            courses.setdefault(text(section.get("course_number")) or row["course"], []).append(row["id"])
        for rank, ids in ranks.items():
            if len(ids) > 1:
                for key in ids:
                    warnings[key].append(f"Rank {rank} is used more than once")
        for course, ids in courses.items():
            if len(ids) > 1:
                for key in ids:
                    warnings[key].append("Another section of this course is also ranked")
        meetings = {row["id"]: parse_meetings(text(((self.section_cache.get(row["section_id"]) or (None, {}))[1]
                                                    or {}).get("place"))) for row in rows}
        for row in rows:
            for other in rows:
                if other["id"] != row["id"] and any(overlaps(a, b) for a in meetings[row["id"]]
                                                    for b in meetings[other["id"]]):
                    warnings[row["id"]].append(f"Time conflict with {other['course']}")
                    break
        return {key: "; ".join(dict.fromkeys(values)) for key, values in warnings.items()}
