"""Per-account local course-selection preferences and operation history."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any

KINDS = {"favorite", "plan", "plan_list", "saved_search", "search_history", "watch", "rush", "volunteer_draft",
         "operation", "config", "run", "journal", "pool", "workflow", "workflow_run"}
PORTABLE_KINDS = {"favorite", "plan", "plan_list", "saved_search", "watch", "rush", "volunteer_draft"}


class SelectionStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS entries (account TEXT NOT NULL, batch TEXT NOT NULL, "
                       "kind TEXT NOT NULL, item_key TEXT NOT NULL, payload TEXT NOT NULL, "
                       "updated REAL NOT NULL, PRIMARY KEY(account,batch,kind,item_key))")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def put(self, account: str, batch: str, kind: str, key: str, data: dict[str, Any]) -> None:
        if kind not in KINDS:
            raise ValueError("Unknown record kind")
        with self.lock, closing(self._connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO entries VALUES (?,?,?,?,?,?)",
                       (account, batch, kind, key, json.dumps(data, ensure_ascii=False), time.time()))

    def get(self, account: str, batch: str, kind: str, key: str) -> dict[str, Any] | None:
        with self.lock, closing(self._connect()) as db, db:
            row = db.execute("SELECT payload FROM entries WHERE account=? AND batch=? AND kind=? AND item_key=?",
                             (account, batch, kind, key)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, account: str, batch: str, kind: str) -> list[dict[str, Any]]:
        with self.lock, closing(self._connect()) as db, db:
            rows = db.execute("SELECT item_key,payload,updated FROM entries WHERE account=? AND batch=? AND kind=? "
                              "ORDER BY updated DESC", (account, batch, kind)).fetchall()
        return [{"key": key, "data": json.loads(payload), "updated": updated}
                for key, payload, updated in rows]

    def remove(self, account: str, batch: str, kind: str, key: str) -> None:
        with self.lock, closing(self._connect()) as db, db:
            db.execute("DELETE FROM entries WHERE account=? AND batch=? AND kind=? AND item_key=?",
                       (account, batch, kind, key))

    def export_bundle(self, account: str, batch: str) -> dict[str, Any]:
        def portable(kind, data):
            data = dict(data)
            if kind in {"watch", "rush"}:
                for key in ("result", "last_result", "error", "last_scan_at"):
                    data.pop(key, None)
                data.update(enabled=False, status="exported_needs_review")
            return data
        return {"version": 1, "batch": batch,
                "entries": [{"kind": kind, "key": item["key"],
                             "data": portable(kind, item["data"])}
                            for kind in sorted(PORTABLE_KINDS)
                            for item in self.list(account, batch, kind)]}

    def import_bundle(self, account: str, batch: str, bundle: dict[str, Any]) -> int:
        if not isinstance(bundle, dict) or bundle.get("version") != 1 or bundle.get("batch") != batch:
            raise ValueError('\u8ba1\u5212\u6587\u4ef6\u7248\u672c\u6216\u9009\u8bfe\u6279\u6b21\u4e0d\u5339\u914d')
        entries = bundle.get("entries")
        if not isinstance(entries, list) or len(entries) > 10000:
            raise ValueError('\u8ba1\u5212\u6587\u4ef6\u5185\u5bb9\u65e0\u6548')
        prepared = []
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("kind") not in PORTABLE_KINDS or not isinstance(entry.get("key"), str) or not isinstance(entry.get("data"), dict):
                raise ValueError('\u8ba1\u5212\u6587\u4ef6\u5305\u542b\u65e0\u6548\u8bb0\u5f55')
            data = dict(entry["data"])
            if entry["kind"] in {"watch", "rush"}:
                data.update(enabled=False, status="imported_needs_review")
            prepared.append((entry["kind"], entry["key"], data))
        for kind, key, data in prepared:
            self.put(account, batch, kind, key, data)
        return len(prepared)

