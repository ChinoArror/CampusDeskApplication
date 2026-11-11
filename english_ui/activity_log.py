"""Unified, durable Execution activity across every Campus Desk feature (A01-A07).

One SQLite table holds operation records for all features: vacancy scans,
registration writes and workflow runs (bridged from the registration journal),
and every provider read or action (recorded by the provider wrapper). The
log has its own connection and lock, so it never waits on the provider or the
per-student executor lock, and readers are not blocked by a slow write.

Record identity is stable (`record_id`). A pending record may be updated by
its terminal event once; a terminal record is never overwritten, so the log
cannot flip an outcome after the fact. Messages are redacted before they are
stored: credentials, cookies, tokens, OTP values, signed links and long
digit runs never reach the database or an export.

Retention: the newest RETENTION_RECORDS per account within RETENTION_DAYS.
`earliest_retained_at` reports the oldest record still kept for the account.
"""

from __future__ import annotations

import base64
import json
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

RETENTION_DAYS = 90
RETENTION_RECORDS = 20000
DEFAULT_LIMIT = 50
MAX_LIMIT = 200

# Stable feature IDs with English labels and the operation types each one records (A02).
SOURCES: dict[str, dict[str, Any]] = {
    "watch": {"label": "Vacancy watch", "operations": ["scan", "add", "update", "remove", "status", "write"]},
    "workflow": {"label": "Registration workflow", "operations": ["run", "arm", "disarm", "stop", "save", "read"]},
    "enrollment": {"label": "Enrollment", "operations": ["submit", "test", "reconcile", "write"]},
    "withdrawal": {"label": "Withdrawal", "operations": ["withdraw"]},
    "queue": {"label": "Scheduled queue", "operations": ["run", "add", "remove", "configure"]},
    "catalog": {"label": "Course queries", "operations": ["read", "details", "history", "preset"]},
    "session": {"label": "Session", "operations": ["sign_in", "sign_out", "refresh", "keep_alive", "read"]},
    "profile": {"label": "Student profile", "operations": ["read", "photo"]},
    "wallet": {"label": "Campus card and wallet", "operations": ["read", "summary"]},
    "facilities": {"label": "Facilities", "operations": ["read", "reserve", "cancel", "orders"]},
    "library": {"label": "Library", "operations": ["read", "reserve", "swap", "check_in", "cancel", "leave",
                                                  "return", "campus"]},
    "rooms": {"label": "Room finder", "operations": ["read", "day", "export"]},
    "fitness": {"label": "Fitness", "operations": ["read"]},
    "notices": {"label": "Notices", "operations": ["read", "mark_read", "subscriptions", "open"]},
    "import_export": {"label": "Import and export", "operations": ["import", "export"]},
    "study": {"label": "Study records", "operations": ["read", "submit"]},
    "tools": {"label": "Tools", "operations": ["convert", "open"]},
}

# Provider operation -> (feature, operation type). Operations not listed fall back to their prefix.
OPERATION_FEATURES: dict[str, tuple[str, str]] = {
    "registration.submit": ("enrollment", "submit"), "queue.test_enrollment": ("enrollment", "test"),
    "registration.reconcile": ("enrollment", "reconcile"), "registration.withdraw": ("withdrawal", "withdraw"),
    "registration.export": ("import_export", "export"), "registration.import": ("import_export", "import"),
    "registration.context": ("catalog", "read"), "registration.options": ("catalog", "read"),
    "catalog.list": ("catalog", "read"), "catalog.details": ("catalog", "details"),
    "catalog.history": ("catalog", "history"), "enrolled.list": ("catalog", "read"),
    "withdrawals.list": ("catalog", "read"), "preview.list": ("catalog", "read"),
    "watchlist.list": ("watch", "status"), "watchlist.add": ("watch", "add"),
    "watchlist.update": ("watch", "update"), "watchlist.remove": ("watch", "remove"),
    "queue.list": ("queue", "read"), "queue.add": ("queue", "add"), "queue.remove": ("queue", "remove"),
    "queue.configure": ("queue", "configure"), "queue.test": ("queue", "read"),
    "workflow.arm": ("workflow", "arm"), "workflow.disarm": ("workflow", "disarm"),
    "workflow.stop": ("workflow", "stop"), "workflow.save": ("workflow", "save"),
    "workflow.start_late": ("workflow", "run"), "workflow.resume": ("workflow", "run"),
    "workflow.dry_run": ("workflow", "run"),
    "session.sign_in": ("session", "sign_in"), "session.sign_out": ("session", "sign_out"),
    "session.refresh": ("session", "refresh"),
    "profile.list": ("profile", "read"), "profile.get": ("profile", "read"), "profile.photo": ("profile", "photo"),
    "wallet.list": ("wallet", "read"), "wallet.summary": ("wallet", "summary"), "card.list": ("wallet", "summary"),
    "facilities.list": ("facilities", "read"), "facilities.venues": ("facilities", "read"),
    "facilities.slots": ("facilities", "read"), "facilities.book": ("facilities", "reserve"),
    "facilities.reserve": ("facilities", "reserve"), "facilities.cancel": ("facilities", "cancel"),
    "facilities.orders": ("facilities", "orders"), "facilities.order_cancel": ("facilities", "cancel"),
    "library.list": ("library", "read"), "library.campuses": ("library", "read"),
    "library.floors": ("library", "read"), "library.areas": ("library", "read"),
    "library.layout": ("library", "read"), "library.bookings": ("library", "read"),
    "library.reserve": ("library", "reserve"), "library.book": ("library", "reserve"),
    "library.swap": ("library", "swap"), "library.action": ("library", "check_in"),
    "library.cancel": ("library", "cancel"), "library.check_in": ("library", "check_in"),
    "library.switch_campus": ("library", "campus"),
    "rooms.list": ("rooms", "read"), "rooms.campuses": ("rooms", "read"), "rooms.buildings": ("rooms", "read"),
    "rooms.day": ("rooms", "day"), "rooms.export": ("rooms", "export"),
    "fitness.list": ("fitness", "read"), "fitness.years": ("fitness", "read"), "fitness.report": ("fitness", "read"),
    "notices.list": ("notices", "read"), "notices.sources": ("notices", "read"),
    "notices.mark_read": ("notices", "mark_read"), "notices.update_subscriptions": ("notices", "subscriptions"),
    "notices.detail": ("notices", "read"), "notices.open": ("notices", "open"),
    "webvpn.encode": ("tools", "convert"), "webvpn.decode": ("tools", "convert"),
}
# Reads of the log itself and high-frequency state polls are not top-level operations.
UNRECORDED = {"activity.list", "activity.records", "activity.detail", "activity.sources", "workflow.run_state",
              "watchlist.status", "registration.health", "registration.status", "pool.list", "workflow.list",
              "workflow.get", "workflow.validate", "lists.restore",
              # Image layers load as part of a map or profile read; they are not separate operations.
              "library.image", "profile.photo"}
STUDY_PREFIXES = ("weekly.", "attendance.", "grades.", "exams.", "checkins.", "learning.", "calendar.",
                  "evaluations.", "directory.", "links.", "favorites.", "plans.", "preferences.", "accounts.")

_SECRET_PATTERNS = (
    (re.compile(r"(?i)\b(authorization|cookie|set-cookie)\s*[:=]\s*[^\n;]+"), r"\1: [redacted]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [redacted]"),
    (re.compile(r"(?i)\b(token|access_token|refresh_token|ticket|session|sessionid|jsessionid|csrf_token|password|"
                r"passwd|pwd|otp|code|captcha|yzm|sign|signature)\s*[=:]\s*[^\s&;,]+"), r"\1=[redacted]"),
    (re.compile(r"https?://[^\s?#]+\?[^\s]+"), lambda match: match.group(0).split("?", 1)[0] + "?[redacted]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"\d{8,}"), "[redacted]"),
)


def redact(value: Any, secrets: Iterable[str] = ()) -> str:
    """Remove credentials, cookies, tokens, OTP values, signed link queries and long digit runs."""
    message = "" if value is None else str(value)
    for secret in secrets:
        if secret and len(str(secret)) >= 3:
            message = message.replace(str(secret), "[redacted]")
    for pattern, replacement in _SECRET_PATTERNS:
        message = pattern.sub(replacement, message)
    return message[:2000]


def iso(stamp: float | None) -> str | None:
    if stamp is None:
        return None
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat().replace("+00:00", "Z")


def parse_instant(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("instant without a time-zone offset")
    return parsed.timestamp()


def feature_for(operation: str) -> tuple[str, str] | None:
    if operation in UNRECORDED:
        return None
    if operation in OPERATION_FEATURES:
        return OPERATION_FEATURES[operation]
    if operation.startswith(STUDY_PREFIXES):
        return "study", "submit" if not operation.endswith(".list") else "read"
    prefix = operation.split(".", 1)[0]
    return (prefix, "read") if prefix in SOURCES else None


def describe(operation: str, params: dict[str, Any]) -> str:
    """A short human target for an operation, built only from non-secret request values."""
    get = params.get
    if operation in ("library.layout", "library.book", "library.swap"):
        return " ".join(part for part in (f"Area {get('area_code')}" if get("area_code") else "",
                                          f"seat {get('seat_id')}" if get("seat_id") else "") if part)
    if operation == "library.floor":
        return f"Floor {get('floor_code')}"
    if operation == "library.action":
        return f"Booking: {str(get('action') or '').replace('_', ' ')}"
    if operation in ("fitness.report",):
        return f"Year {get('year_num')}"
    if operation in ("rooms.day", "rooms.range"):
        buildings = ", ".join(get("building_codes") or [])
        periods = f" periods {get('start_period')}-{get('end_period')}" if get("start_period") else ""
        return f"{get('campus_code')} · {buildings} · {get('date')}{periods}"
    if operation in ("facilities.slots", "facilities.book"):
        count = len(get("selections") or [])
        return f"Venue {get('service_id')} · {get('date')}" + (f" · {count} slots" if count else "")
    if operation == "facilities.order_cancel":
        return f"Order {get('order_id')}"
    if operation in ("wallet.transactions", "wallet.list"):
        return f"{get('from_date') or 'default'} to {get('to_date') or 'today'}" + (
            f" · search “{get('keyword')}”" if get("keyword") else "")
    if operation == "catalog.list":
        return f"Category {get('category') or 'all'}" + (f" · “{get('keyword')}”" if get("keyword")
                                                         else "")
    for key in ("section_id", "id", "order_id", "service_id", "area_code", "year_num", "record_id"):
        if get(key):
            return str(get(key))
    labels = {"profile.get": "Student profile", "wallet.summary": "Campus card", "facilities.venues": "Venue directory",
              "facilities.orders": "My orders", "library.campuses": "Library floors", "library.bookings": "My booking",
              "rooms.campuses": "Room dictionaries", "fitness.years": "Academic years", "notices.sources": "Sources",
              "notices.feed": "Followed sources", "notices.update_subscriptions": "Subscriptions"}
    return labels.get(operation, operation.split(".", 1)[0].replace("_", " ").capitalize())


class CursorError(ValueError):
    pass


def encode_cursor(started: float, record_id: str) -> str:
    raw = json.dumps([round(started, 6), record_id]).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str) -> tuple[float, str]:
    try:
        started, record_id = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")))
        return float(started), str(record_id)
    except Exception as exc:  # noqa: BLE001 - every malformed token is the same client error.
        raise CursorError("malformed cursor") from exc


TERMINAL = {"Completed", "Failed", "Rejected", "No vacancy", "Vacancy found", "Skipped", "Cancelled", "Verified", "Unknown",
            "Needs review", "Not applied", "Finished"}


class ActivityLog:
    def __init__(self, path: str | Path | None = None, *, clock: Callable[[], float] = time.time,
                 retention_days: int = RETENTION_DAYS, retention_records: int = RETENTION_RECORDS):
        self.path = str(path) if path else ":memory:"
        self.clock = clock
        self.retention_days = retention_days
        self.retention_records = retention_records
        self.lock = threading.Lock()
        # In-memory logs keep one connection; file logs open one per call, so no handle outlives an operation.
        self.memory = sqlite3.connect(":memory:", check_same_thread=False) if self.path == ":memory:" else None
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS activity (
                record_id TEXT PRIMARY KEY, account_key TEXT, feature_id TEXT NOT NULL, operation TEXT NOT NULL,
                started REAL NOT NULL, finished REAL, status TEXT NOT NULL, terminal INTEGER NOT NULL,
                search TEXT NOT NULL, body TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS activity_order ON activity(account_key, started DESC, "
                       "record_id DESC)")

    class _Connection:
        def __init__(self, log):
            self.log = log
            self.connection = None

        def __enter__(self):
            self.connection = self.log.memory or sqlite3.connect(self.log.path, timeout=5)
            self.connection.execute("PRAGMA synchronous=NORMAL")
            return self.connection

        def __exit__(self, kind, value, traceback):
            if kind is None:
                self.connection.commit()
            else:
                self.connection.rollback()
            if self.log.memory is None:
                self.connection.close()

    def _db(self):
        return self._Connection(self)

    # ----- writing -------------------------------------------------------------

    def new_id(self, prefix: str = "op") -> str:
        return f"{prefix}-{uuid.uuid4().hex[:16]}"

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        """Store or complete a record. A terminal record is written once and never replaced."""
        return self.append_many([record])[0]

    def append_many(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Several records in one transaction (seeding, imports)."""
        rows = [self._row(record) for record in records]
        with self.lock, self._db() as db:
            for record, values in rows:
                existing = db.execute("SELECT terminal FROM activity WHERE record_id=?",
                                      (record["record_id"],)).fetchone()
                if existing is not None and existing[0]:
                    continue  # Deduplicated: the terminal outcome was already appended.
                db.execute("INSERT OR REPLACE INTO activity VALUES (?,?,?,?,?,?,?,?,?,?)", values)
        return [record for record, _values in rows]

    def _row(self, record: dict[str, Any]):
        record = self._normalize(record)
        terminal = 1 if record["status"] in TERMINAL else 0
        search = " ".join(str(record.get(key) or "") for key in (
            "feature_label", "operation", "target_label", "target_id", "status", "redacted_message",
            "business_code", "task_id", "run_id")).casefold()
        body = json.dumps(record, ensure_ascii=False, sort_keys=True)
        return record, (record["record_id"], record.get("account_key"), record["feature_id"], record["operation"],
                        record["_started"], record["_finished"], record["status"], terminal, search, body)

    def _normalize(self, record: dict[str, Any]) -> dict[str, Any]:
        record = dict(record)
        record.setdefault("record_id", self.new_id())
        started = record.pop("started", None)
        finished = record.pop("finished", None)
        started = started if started is not None else parse_instant(record.get("started_at")) or self.clock()
        if finished is None and record.get("finished_at"):
            finished = parse_instant(record["finished_at"])
        record["started_at"] = iso(started)
        record["finished_at"] = iso(finished)
        record["_started"], record["_finished"] = started, finished
        if record.get("duration_ms") is None and finished is not None:
            record["duration_ms"] = max(0, round((finished - started) * 1000))
        feature = record.get("feature_id") or "tools"
        record["feature_id"] = feature
        record["feature_label"] = SOURCES.get(feature, {"label": feature.replace("_", " ").capitalize()})["label"]
        record.setdefault("operation", "read")
        record.setdefault("status", "Completed")
        for key in ("run_id", "parent_id", "account_key", "term", "batch", "task_id", "target_id", "target_label",
                    "transport_status", "business_code", "retry_reason"):
            record.setdefault(key, None)
        record["redacted_message"] = redact(record.pop("message", record.get("redacted_message", "")))
        stages = []
        for stage in record.get("stages") or []:
            stage = dict(stage)
            stage["message"] = redact(stage.get("message"))
            stages.append(stage)
        record["stages"] = stages
        return record

    def prune(self, account_key: str | None) -> None:
        cutoff = self.clock() - self.retention_days * 86400
        with self.lock, self._db() as db:
            db.execute("DELETE FROM activity WHERE account_key IS ? AND started < ?", (account_key, cutoff))
            db.execute("""DELETE FROM activity WHERE account_key IS ? AND record_id NOT IN (
                SELECT record_id FROM activity WHERE account_key IS ? ORDER BY started DESC, record_id DESC
                LIMIT ?)""", (account_key, account_key, self.retention_records))

    # ----- reading -------------------------------------------------------------

    def query(self, account_key: str | None, *, features: Iterable[str] = (), from_at: Any = None,
              to_at: Any = None, keyword: str = "", cursor: str | None = None,
              limit: int = DEFAULT_LIMIT) -> dict[str, Any]:
        """Apply feature/time/keyword predicates across retained history, then page (A03, A04).

        `from_at` is inclusive and `to_at` exclusive. An empty feature list selects every feature.
        The cursor is an opaque (started, record_id) token, stable while new records arrive.
        """
        start, end = parse_instant(from_at), parse_instant(to_at)
        if start is not None and end is not None and end <= start:
            raise ValueError("reversed range")
        limit = max(1, min(MAX_LIMIT, int(limit or DEFAULT_LIMIT)))
        where, args = ["account_key IS ?"], [account_key]
        features = [feature for feature in features if feature]
        if features:
            where.append(f"feature_id IN ({','.join('?' * len(features))})")
            args += features
        if start is not None:
            where.append("started >= ?")
            args.append(start)
        if end is not None:
            where.append("started < ?")
            args.append(end)
        for word in (keyword or "").casefold().split():
            where.append("search LIKE ? ESCAPE '\\'")
            args.append("%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        matching_where, matching_args = list(where), list(args)
        if cursor:
            started, record_id = decode_cursor(cursor)
            where.append("(started < ? OR (started = ? AND record_id < ?))")
            args += [started, started, record_id]
        with self.lock, self._db() as db:
            rows = db.execute(
                f"SELECT body, started, record_id FROM activity WHERE {' AND '.join(where)} "
                f"ORDER BY started DESC, record_id DESC LIMIT ?", (*args, limit + 1)).fetchall()
            total = db.execute(f"SELECT COUNT(*) FROM activity WHERE {' AND '.join(matching_where)}",
                                    matching_args).fetchone()[0]
            earliest = db.execute("SELECT MIN(started) FROM activity WHERE account_key IS ?",
                                       (account_key,)).fetchone()[0]
        items = [self._public(json.loads(body)) for body, _started, _record_id in rows[:limit]]
        next_cursor = encode_cursor(rows[limit - 1][1], rows[limit - 1][2]) if len(rows) > limit else None
        return {"items": items, "next_cursor": next_cursor, "matching_total": total,
                "earliest_retained_at": iso(earliest), "retention_days": self.retention_days,
                "retention_records": self.retention_records}

    def detail(self, account_key: str | None, record_id: str) -> dict[str, Any] | None:
        with self.lock, self._db() as db:
            row = db.execute("SELECT body FROM activity WHERE record_id=? AND account_key IS ?",
                                  (record_id, account_key)).fetchone()
            if row is None:
                return None
            record = self._public(json.loads(row[0]))
            children = db.execute(
                "SELECT body FROM activity WHERE account_key IS ? AND body LIKE ? ORDER BY started",
                (account_key, f'%"parent_id": "{record_id}"%')).fetchall()
        record["children"] = [self._public(json.loads(body)) for (body,) in children]
        return record

    @staticmethod
    def _public(record: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in record.items() if not key.startswith("_")}

    def count(self, account_key: str | None = None) -> int:
        with self.lock, self._db() as db:
            return db.execute("SELECT COUNT(*) FROM activity WHERE account_key IS ?",
                                   (account_key,)).fetchone()[0]

    def close(self) -> None:
        if self.memory is not None:
            self.memory.close()


class OperationRecorder:
    """Wrap provider calls: one record per user-visible operation, never holding the provider lock."""

    def __init__(self, log: ActivityLog, account: Callable[[], str | None], clock: Callable[[], float] = time.time,
                 secrets: Callable[[], Iterable[str]] = lambda: ()):
        self.log = log
        self.account = account
        self.clock = clock
        self.secrets = secrets

    def __call__(self, operation: str, params: dict[str, Any], call: Callable[[], dict[str, Any]],
                 target: str | None = None) -> dict[str, Any]:
        feature = feature_for(operation)
        if feature is None:
            return call()
        started = self.clock()
        account = self.account()
        response: dict[str, Any] | None = None
        try:
            response = call()
            return response
        finally:
            finished = self.clock()
            ok = bool(response and response.get("ok"))
            error = (response or {}).get("error") or {}
            data = (response or {}).get("data") if ok else None
            message = "Completed" if ok else (
                (error.get("message_args") or {}).get("message") or error.get("code") or "No response")
            if ok and isinstance(data, dict):
                if isinstance(data.get("items"), list):
                    message = f"{len(data['items'])} records" + (
                        f" of {data['total']}" if isinstance(data.get("total"), int) else "")
                elif data.get("message_key"):
                    message = str(data.get("status") or "completed").capitalize()
            label = target or describe(operation, params)
            try:
                self.log.append({
                    "feature_id": feature[0], "operation": feature[1], "account_key": account,
                    "target_id": label or None, "target_label": label or operation,
                    "started": started, "finished": finished,
                    "status": "Completed" if ok else "Failed",
                    "transport_status": None if ok or error.get("code") not in ("unavailable",) else "unavailable",
                    "business_code": None if ok else error.get("code"), "message": redact(message, self.secrets()),
                    "provider_operation": operation,
                })
            except sqlite3.Error:
                pass  # Logging must never turn a completed operation into a failure.
