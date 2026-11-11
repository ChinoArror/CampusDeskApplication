"""In-memory examples for every operation. No external I/O or credentials."""

from copy import deepcopy
from threading import RLock

from .gateway import failure, read_json, receipt, success


DEMO_TIME = "2030-10-18T12:00:00Z"


class FixtureTransport:
    def __init__(self):
        self.rows = read_json("fixtures.json")
        self.jobs = {}
        self.challenges = {}
        self.sequence = 100
        self.lock = RLock()

    def __call__(self, request):
        with self.lock:
            operation, params = request["operation"], request["params"]
            page, action = operation.split(".")
            if action == "list":
                return self._list(page, params)
            return self._action(operation, params)

    def _list(self, page, params):
        rows = list(self.rows[page])
        keyword = params["keyword"].strip().casefold()
        rows = [row for row in rows if not keyword or any(
            keyword in str(value).casefold() for value in row.values())]
        for field in ("term", "category", "subject", "source", "kind", "course", "location", "date"):
            value = params.get(field)
            if value:
                rows = [row for row in rows if str(value).casefold() in str(
                    row.get(field, row.get("starts_at", "2030 Autumn"))).casefold()]
        if page in ("weekly", "preview") and params["week"] not in (7, 8):
            rows = []
        if page == "preview":
            rows = [row for row in rows if row["state"] == "Confirmed"
                    or (row["state"] == "Planned" and params["plan_id"])
                    or (row["state"] in ("Queued", "Watching") and params.get("include_candidates"))]
        if params.get("period") is not None:
            rows = [row for row in rows if row["from_period"] <= params["period"] <= row["to_period"]]
        if params.get("end_period") is not None:
            rows = [row for row in rows if row["from_period"] <= params["end_period"] <= row["to_period"]]
        for key in ("min_credits", "max_credits"):
            if params.get(key) is not None:
                amount = params[key]
                rows = [row for row in rows if (row["credits"] >= amount if key == "min_credits"
                                                else row["credits"] <= amount)]
        if params.get("open_only"):
            rows = [row for row in rows if row["enrolled"] < row["capacity"]]
        if params.get("hide_conflicts"):
            rows = [row for row in rows if not row["conflict"]]
        for key in ("from_date", "to_date"):
            if params.get(key):
                rows = [row for row in rows if (
                    (row.get("occurred_at") or row.get("published_at"))[:10] >= params[key]
                    if key == "from_date" else
                    (row.get("occurred_at") or row.get("published_at"))[:10] <= params[key])]
        cursor = params["cursor"]
        if cursor is not None and not cursor.isdecimal():
            return failure("invalid_cursor", "error.invalid_cursor")
        start = int(cursor or 0)
        limit = params["limit"]
        return success({"items": deepcopy(rows[start:start + limit]),
                        "next_cursor": str(start + limit) if start + limit < len(rows) else None,
                        "total": len(rows)})

    def _new_id(self, prefix):
        self.sequence += 1
        return f"{prefix}-{self.sequence}"

    def _find(self, page, item_id):
        return next((row for row in self.rows[page] if row["id"] == item_id), None)

    def _append(self, page, **row):
        row["id"] = self._new_id(page)
        self.rows[page].append(row)
        return row

    def _action(self, operation, params):
        page, action = operation.split(".")
        item_id = params.get("id", params.get("account_id"))
        row_page = "accounts" if page == "session" else "enrolled" if operation == "registration.withdraw" else page
        row = self._find(row_page, item_id) if item_id else None
        if item_id and row is None and operation != "registration.withdraw":
            return failure("not_found", "error.not_found")
        if "section_id" in params and operation != "plans.remove_section":
            return self._section_action(operation, params)
        if page in ("favorites", "preferences", "queue", "watchlist") and action == "remove":
            self.rows[page].remove(row)
        elif operation == "plans.create":
            if not params["name"].strip():
                return failure("missing_name", "error.missing_name")
            row = self._append("plans", **params, section_ids=[])
        elif operation == "plans.remove_section":
            if params["section_id"] not in row["section_ids"]:
                return failure("not_found", "error.not_found")
            row["section_ids"].remove(params["section_id"])
        elif operation == "watchlist.update":
            row.update({key: value for key, value in params.items() if key != "id"})
            row["status"] = "Watching" if params["enabled"] else "Paused"
        elif operation == "queue.configure":
            row.update({key: value for key, value in params.items() if key != "id"})
            row["status"] = "Scheduled" if params["enabled"] else "Draft"
        elif operation == "queue.test":
            self._append("activity", section_id=row["section_id"], stage="Test", elapsed_ms=18,
                         status="Completed", message="Local contract check completed")
        elif operation == "registration.status":
            job_id = params["job_id"]
            if job_id not in self.jobs:
                return failure("not_found", "error.not_found")
            return success(receipt(self.jobs[job_id], job_id=job_id))
        elif operation == "registration.withdraw":
            row = self._find("enrolled", item_id)
            if not row or not row["can_withdraw"]:
                return failure("withdrawal_blocked", "error.withdrawal_blocked")
            self.rows["enrolled"].remove(row)
            self._append("withdrawals", section_id=row["section_id"], course=row["course"],
                         requested_at=DEMO_TIME, status="Completed", message="Demo withdrawal confirmed")
            section = self._find("catalog", row["section_id"])
            if section:
                section["enrolled"] = max(0, section["enrolled"] - 1)
        elif operation == "evaluations.submit":
            row["status"] = "Submitted"
        elif operation == "notices.mark_read":
            row["read"] = True
        elif page in ("facilities", "library"):
            required, target = {"reserve": ("Available", "Reserved"),
                                "cancel": ("Reserved", "Available"),
                                "check_in": ("Reserved", "Checked in")}[action]
            if row["status"] != required:
                return failure("invalid_state", "error.invalid_state")
            row["status"] = target
        elif operation == "learning.open":
            return success(receipt(item_id, link=f"demo:resource/{item_id}"))
        elif operation == "links.resolve":
            if not params["value"].startswith("demo:"):
                return failure("unsupported_link", "error.unsupported_link")
            return success(receipt(link=params["value"]))
        elif operation == "accounts.add":
            row = self._append("accounts", label=params["label"], active=False, status="Signed out", expires_at=None)
        elif operation == "accounts.activate":
            for account in self.rows["accounts"]:
                account["active"] = account is row
        elif operation == "accounts.remove":
            if row["active"]:
                return failure("invalid_state", "error.invalid_state")
            self.rows["accounts"].remove(row)
            self.challenges.pop(row["id"], None)
        elif page == "session":
            return self._session(action, row, params)
        else:
            return failure("not_implemented", "error.unknown_operation", {"operation": operation})
        return success(receipt(row["id"] if row else item_id))

    def _session(self, action, row, params):
        if action == "sign_in":
            challenge = self._new_id("challenge")
            self.challenges[row["id"]] = (challenge, "image_then_code")
            row["status"] = "Verification required"
            return success(receipt(row["id"], status="verification_required",
                                   message_key="result.image_challenge", challenge_id=challenge,
                                   challenge_kind="image_then_code"))
        if action == "send_code":
            if (self.challenges.get(row["id"]) != (params["challenge_id"], "image_then_code")
                    or params["image_answer"].strip().casefold() != "desk"):
                return failure("invalid_image", "error.invalid_image")
            self.challenges[row["id"]] = (params["challenge_id"], "code")
            return success(receipt(row["id"], status="verification_required", message_key="result.verification",
                                   challenge_id=params["challenge_id"], challenge_kind="code",
                                   masked_destination="Demo inbox"))
        if action == "verify":
            if (self.challenges.get(row["id"]) != (params["challenge_id"], "code")
                    or len(params["code"]) != 6 or not params["code"].isdigit()):
                return failure("invalid_code", "error.invalid_code")
            self.challenges.pop(row["id"], None)
            row.update(status="Connected", expires_at="2030-10-18T13:00:00Z")
        elif action == "refresh":
            if row["status"] != "Connected":
                return failure("disconnected", "error.disconnected")
            row["expires_at"] = "2030-10-18T14:00:00Z"
        elif action == "sign_out":
            self.challenges.pop(row["id"], None)
            row.update(status="Signed out", expires_at=None)
        return success(receipt(row["id"]))

    def _section_action(self, operation, params):
        section = self._find("catalog", params["section_id"])
        if section is None:
            return failure("not_found", "error.not_found")
        sid = section["id"]
        common = {"section_id": sid, "course": section["course"]}
        if operation == "favorites.add":
            existing = next((row for row in self.rows["favorites"] if row["section_id"] == sid), None)
            row = existing or self._append("favorites", **common, code=section["code"], teacher=section["teacher"])
        elif operation == "plans.add_section":
            row = self._find("plans", params["plan_id"])
            if row is None:
                return failure("not_found", "error.not_found")
            if sid not in row["section_ids"]:
                row["section_ids"].append(sid)
        elif operation == "preferences.save":
            row = self._append("preferences", **common, rank=params["rank"], status="Draft")
        elif operation == "watchlist.add":
            row = self._append("watchlist", **common, interval_seconds=params["interval_seconds"],
                               enabled=False, status="Paused", last_checked_at=None,
                               starts_at=params["starts_at"], ends_at=params["ends_at"],
                               keep_awake=params["keep_awake"])
        elif operation == "queue.add":
            row = self._append("queue", **common, priority=params["priority"],
                               enabled=False, status="Draft", starts_at=None, ends_at=None,
                               keep_awake=True, max_enrollments=1, credit_limit=None, stop_on_failure=False)
        elif operation == "registration.submit":
            if any(item["section_id"] == sid for item in self.rows["enrolled"]):
                return failure("already_enrolled", "error.already_enrolled")
            if section["enrolled"] >= section["capacity"] or section["conflict"]:
                self._append("activity", section_id=sid, stage="Rejected", elapsed_ms=34,
                             status="Rejected", message="Section is full or conflicts with the schedule")
                return failure("section_unavailable", "error.section_unavailable")
            row = self._append("enrolled", **common, **{key: section[key] for key in (
                "code", "teacher", "credits", "meeting")}, can_withdraw=True)
            section["enrolled"] += 1
            job_id = self._new_id("job")
            self.jobs[job_id] = row["id"]
            self._append("activity", section_id=sid, stage="Confirmed", elapsed_ms=34,
                         status="Completed", message="Demo enrollment recorded")
            return success(receipt(row["id"], job_id=job_id, status="accepted", message_key="result.accepted"))
        else:
            return failure("unknown_operation", "error.unknown_operation", {"operation": operation})
        return success(receipt(row["id"]))
