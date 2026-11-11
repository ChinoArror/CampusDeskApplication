"""Synthetic registration service with the production client's interface.

`SyntheticSelectionClient` mirrors `app.selection.client.SelectionClient`:
the same method names, the same raw wire keys (dataList, tcList,
teachingClassID, isFull, isConflict, ...), and the same response codes. It
holds only invented records, never contacts a network, and records every
write so tests can count them.

The catalog is shaped to reproduce the reported false-empty case (U03): the
category the old code fell back to has no open, conflict-free section in its
first pages, while matching sections exist on a later page and in other
categories. It also contains a section listed in two categories, a section
whose full flag disagrees with its counts, and sections with unknown counts.
"""

from __future__ import annotations

import copy
import threading
import time
from typing import Any, Callable

from app.selection.client import COURSE_ENDPOINT, FILTERS, SelectionAuthRequired

TERM = "2030-2031-1"
BATCH = "SYN-R2"
CAMPUS = "1"

# The summary lists the categories offered in this synthetic round. FXKC is
# deliberately absent so the UI has a category that is not offered.
SUMMARY = [
    {"type": "TJKC", "typeName": "Recommended courses"},
    {"type": "FANKC", "typeName": "Program courses, other years"},
    {"type": "FAWKC", "typeName": "Courses outside the program"},
    {"type": "XGXK", "typeName": "General education"},
    {"type": "CXKC", "typeName": "Retake courses"},
    {"type": "TYKC", "typeName": "Physical education"},
    {"type": "QXKC", "typeName": "University timetable"},
]

DICTIONARY = {
    "KCXZ": [{"code": "01", "name": "Required"}, {"code": "02", "name": "Elective"}],
    "KCLB": [{"code": "L1", "name": "Lecture"}, {"code": "L2", "name": "Seminar"}, {"code": "L3", "name": "Studio"}],
    "XGXKLB": [{"code": "G1", "name": "Humanities"}, {"code": "G2", "name": "Science and society"},
               {"code": "G3", "name": "Arts"}],
    "KCBK": [{"code": "B1", "name": "Block A"}, {"code": "B2", "name": "Block B"}],
    "CXCKLX": [{"code": "R1", "name": "Full retake"}, {"code": "R2", "name": "Exam only"}],
    "XFLB": [{"code": "C1", "name": "Standard credit"}, {"code": "C2", "name": "Practical credit"}],
}


def _section(class_id, index, teacher, place, capacity, selected, *, full=None, conflict=None, chosen="0",
             need_book="0", has_test="0", department="School of Synthetic Studies"):
    row = {"teachingClassID": class_id, "courseIndex": index, "teacherName": teacher, "teachingPlace": place,
           "classCapacity": capacity, "numberOfSelected": selected, "isChoose": chosen,
           "needBook": need_book, "hasTest": has_test, "departmentName": department}
    if full is not None:
        row["isFull"] = full
    if conflict is not None:
        row["isConflict"] = conflict
    return row


def _course(number, name, credit, hours, nature, kind, sections, *, nature_code="02", kind_code="L1",
            general="", block=""):
    return {"courseNumber": number, "courseName": name, "credit": credit, "hours": hours,
            "courseNatureName": nature, "courseTypeName": kind, "_nature": nature_code, "_kind": kind_code,
            "_general": general, "_block": block, "tcList": sections}


def _general_education():
    """Forty-four general education courses.

    The first 42 have no open, conflict-free section, so a 40-course first
    page contains no match. Course 43 matches; course 44 has unknown counts.
    """
    rows = []
    for number in range(1, 43):
        rows.append(_course(f"GEN-{100 + number}", f"General studies {number}", "2", "32", "Elective",
                            "Lecture", [_section(f"gen-{number}-1", "01", "Morgan Hale",
                                                 f"1-16 weeks Tue {number % 10 + 1}-{number % 10 + 2} periods Hall {number}",
                                                 "40", "40", full="1", conflict="0"),
                                        _section(f"gen-{number}-2", "02", "Avery Lin",
                                                 f"1-16 weeks Wed 3-4 periods Hall {number}",
                                                 "40", "12", full="0", conflict="1")],
                            general="G1", block="B1"))
    rows.append(_course("GEN-143", "Ethics of measurement", "2", "32", "Elective", "Seminar",
                        [_section("gen-43-1", "01", "Jordan Pike", "1-16 weeks Thu 7-8 periods Hall 9",
                                  "40", "18", full="0", conflict="0")], kind_code="L2", general="G2", block="B2"))
    rows.append(_course("GEN-144", "Visual culture", "1.5", "24", "Elective", "Studio",
                        [_section("gen-44-1", "01", "Riley Ward", "2-16 even weeks Fri 1-2 periods Studio 4",
                                  "", "", conflict="0")], kind_code="L3", general="G3", block="B2"))
    return rows


CATALOG = {
    "TJKC": [
        _course("CS-201", "Data structures", "3", "48", "Required", "Lecture",
                [_section("cs201-1", "01", "Quinn Rhodes", "1-16 weeks Mon 1-2 periods; 1-16 weeks Wed 1-2 periods Lab A",
                          "60", "60", full="1", conflict="0"),
                 _section("cs201-2", "02", "Sasha Kim", "1-16 weeks Mon 5-6 periods Lab B", "60", "44",
                          full="0", conflict="0", has_test="1"),
                 _section("cs201-3", "03", "Taylor Moss", "1-8 weeks Tue 3-4 periods Lab C", "60", "21",
                          full="0", conflict="1")], nature_code="01"),
        _course("MA-210", "Linear algebra", "4", "64", "Required", "Lecture",
                [_section("ma210-1", "01", "Drew Patel", "1-16 weeks Tue 1-2 periods Room 101", "80", "80",
                          full="0", conflict="0"),
                 _section("ma210-2", "02", "Casey Ford", "1-16 weeks Thu 1-2 periods Room 102", "80", "79",
                          full="1", conflict="0")], nature_code="01"),
        _course("PH-110", "Physics laboratory", "1", "16", "Required", "Studio",
                [_section("ph110-1", "01", "Emery Lane", "Arranged by the department", None, None)],
                nature_code="01", kind_code="L3"),
    ],
    "FANKC": [
        _course("MA-210", "Linear algebra", "4", "64", "Required", "Lecture",
                [_section("ma210-1", "01", "Drew Patel", "1-16 weeks Tue 1-2 periods Room 101", "80", "80",
                          full="0", conflict="0")], nature_code="01"),
        _course("EC-301", "Econometrics", "3", "48", "Elective", "Seminar",
                [_section("ec301-1", "01", "Blake Young", "1-16 odd weeks Fri 3-4 periods Room 210", "35", "35",
                          full="1", conflict="0")], kind_code="L2"),
    ],
    "FAWKC": [
        _course("AR-150", "Design foundations", "2", "32", "Elective", "Studio",
                [_section("ar150-1", "01", "Rowan Ellis", "1-16 weeks Thu 5-6 periods Studio 2", "25", "10",
                          full="0", conflict="0")], kind_code="L3"),
    ],
    "XGXK": _general_education(),
    "CXKC": [],
    "TYKC": [
        _course("PE-120", "Swimming", "1", "32", "Required", "Studio",
                [_section("pe120-1", "01", "Kai Brooks", "1-16 weeks Wed 9-10 periods Pool", "30", "12",
                          full="0", conflict="0")], nature_code="01", kind_code="L3"),
    ],
    "QXKC": [
        _course("HI-400", "Archive methods", "2", "32", "Elective", "Seminar",
                [_section("hi400-1", "01", "Logan Price", "1-16 weeks Mon 7-8 periods Room 400", "20", "4")],
                kind_code="L2"),
    ],
}


# The S13 example workflow: two alternative sections of one course, then the next course.
# Section A is observed full and the synthetic service rejects it as full by default.
CATALOG["TJKC"] += [
    _course("MATH-101", "Calculus I", "4", "64", "Required", "Lecture",
            [_section("math101-a", "A", "Morgan Hale", "1-16 weeks Mon 3-4 periods Room 301", "40", "40",
                      full="1", conflict="0"),
             _section("math101-b", "B", "Jordan Reyes", "1-16 weeks Wed 3-4 periods Room 302", "40", "31",
                      full="0", conflict="0")], nature_code="01"),
    _course("HIST-205", "Modern world history", "2", "32", "Required", "Seminar",
            [_section("hist205-01", "01", "Avery Quinn", "1-16 weeks Thu 7-8 periods Room 205", "30", "18",
                      full="0", conflict="0")], nature_code="01", kind_code="L2"),
]
FULL_MESSAGE = "This section is full."


class SyntheticSelectionClient:
    """Offline stand-in for `SelectionClient` with injectable delays and outcomes."""

    def __init__(self, *, account="synthetic-account", sleep: Callable[[float], None] = time.sleep):
        self.session = None
        self.account = account
        self.number = "S-0000"
        self.token = ""
        self.student: dict[str, Any] = {}
        self.batch: dict[str, Any] = {}
        self.expected_batch: str | None = None
        self.server_offset_seconds = 0.0
        self.sleep = sleep
        self.catalog = copy.deepcopy(CATALOG)
        self.summary = list(SUMMARY)
        self.selected: dict[str, dict[str, Any]] = {
            "ar150-1": {"courseNumber": "AR-150", "courseName": "Design foundations", "credit": "2",
                        "teachingClassID": "ar150-1", "teacherName": "Rowan Ellis",
                        "teachingPlace": "1-16 weeks Thu 5-6 periods Studio 2", "canDelete": "1",
                        "chooseVolunteer": "1", "electiveBatchCode": BATCH, "selectStatus": "Selected"},
        }
        self.logs = [{"teachingClassID": "old-1", "courseNumber": "HI-101", "courseName": "World history",
                      "teacherName": "Parker Stone", "deleteOperateTime": "2030-09-03 10:15:00",
                      "deleteOperateTypeName": "Student withdrawal", "deleteOperatePersonName": "Self",
                      "credit": "2", "campus": CAMPUS}]
        self.lock = threading.Lock()
        self.calls: list[tuple[str, Any]] = []
        self.writes: list[tuple[str, str]] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self.pending: str | None = None
        self.polls_before_done = 1
        self._polls = 0
        # Injection points: callables or values consulted by each method.
        self.authorized = True
        self.can_select = "1"
        self.submit_delay = 0.0
        self.status_delay = 0.0
        self.submit_outcome = "accept"  # accept, reject, timeout_before, timeout_after, busy, closed
        self.reject_message = "This section is full."
        # Per-section outcomes override submit_outcome: class_id -> outcome or (outcome, message),
        # or a list of those consumed one per attempt.
        self.section_outcomes: dict[str, Any] = {"math101-a": ("reject", FULL_MESSAGE)}
        self.failing_pages: set[tuple[str, int]] = set()
        self.list_delays: dict[str, float] = {}

    # ----- bootstrap ------------------------------------------------------

    def _log(self, name, detail=None):
        with self.lock:
            self.calls.append((name, detail))

    def _require(self):
        if not self.authorized:
            raise SelectionAuthRequired("Synthetic business session expired")

    def bootstrap(self) -> dict[str, Any]:
        self._log("bootstrap")
        self._require()
        self.token = "synthetic-token"
        self.student = {"campus": CAMPUS, "electiveBatchList": [
            {"code": BATCH, "name": "Round 2", "schoolTerm": TERM, "canSelect": self.can_select}]}
        batches = self.student["electiveBatchList"]
        self.batch = next((item for item in batches if item["code"] == self.expected_batch), None) or batches[0]
        if self.expected_batch and self.batch["code"] != self.expected_batch:
            raise RuntimeError("The registration round changed")
        return {"term": TERM, "batch": self.batch["code"], "can_select": self.batch["canSelect"] == "1"}

    def categories(self) -> list[dict[str, str]]:
        self._log("categories")
        self._require()
        return [{"type": item["type"], "name": item["typeName"]} for item in self.summary
                if item["type"] in COURSE_ENDPOINT]

    def dictionary(self) -> dict[str, list[dict[str, str]]]:
        self._log("dictionary")
        self._require()
        return copy.deepcopy(DICTIONARY)

    # ----- reads ----------------------------------------------------------

    def _matches(self, course, category, keyword, filters):
        text = keyword.strip().casefold()
        if text and not any(text in str(value).casefold() for value in (
                course["courseNumber"], course["courseName"],
                *(section["teacherName"] for section in course["tcList"]))):
            return False
        wanted = {"nature": course["_nature"], "course_kind": course["_kind"],
                  "general_kind": course["_general"], "section": course["_block"]}
        return all(wanted.get(name, value) == value for name, value in (filters or {}).items())

    def list_courses(self, category: str, *, keyword: str = "", filters: dict[str, str] | None = None,
                     conflict: str = "2", page: int = 0, page_size: int = 50,
                     order: str = "") -> tuple[list[dict[str, Any]], int]:
        self._log("list_courses", (category, page, conflict))
        self._require()
        if category not in COURSE_ENDPOINT:
            raise ValueError("Unknown course category")
        if set(filters or {}) - FILTERS[category].keys():
            raise ValueError("Unknown filter for category")
        delay = self.list_delays.get(category, 0)
        if delay:
            self.sleep(delay)
        if (category, page) in self.failing_pages:
            raise RuntimeError("Synthetic page read failed")
        courses = [course for course in self.catalog.get(category, [])
                   if self._matches(course, category, keyword, filters)]
        if conflict == "1" and category != "QXKC":
            # Server-side exclusion: drop conflicting sections, then empty courses.
            courses = [dict(course, tcList=[section for section in course["tcList"]
                                            if section.get("isConflict") != "1"]) for course in courses]
            courses = [course for course in courses if course["tcList"]]
        start = page * page_size
        rows = []
        for course in courses[start:start + page_size]:
            row = {key: value for key, value in course.items() if not key.startswith("_")}
            row["tcList"] = [dict(section, isChoose="1" if section["teachingClassID"] in self.selected
                                  else section.get("isChoose", "0")) for section in course["tcList"]]
            rows.append(row)
        return copy.deepcopy(rows), len(courses)

    def all_courses(self, category: str, **kwargs) -> list[dict[str, Any]]:
        results = []
        for page in range(1000):
            rows, total = self.list_courses(category, page=page, **kwargs)
            results.extend(rows)
            if not rows or len(results) >= total:
                return results
        raise RuntimeError("Too many pages")

    def class_details(self, class_id: str) -> dict[str, Any]:
        self._log("class_details", class_id)
        self._require()
        for courses in self.catalog.values():
            for course in courses:
                for section in course["tcList"]:
                    if section["teachingClassID"] == class_id:
                        return {"code": "1", "data": {"teachingClassID": class_id,
                                                      "courseName": course["courseName"],
                                                      "teachingPlace": section["teachingPlace"],
                                                      "needBook": section["needBook"],
                                                      "hasTest": section["hasTest"]}}
        return {"code": "0", "msg": "Teaching section not found"}

    def selected_rows(self) -> list[dict[str, Any]]:
        self._log("selected_rows")
        self._require()
        with self.lock:
            return [dict(row) for row in self.selected.values()]

    def selected_ids(self) -> set[str]:
        return {row["teachingClassID"] for row in self.selected_rows()}

    def return_logs(self) -> list[dict[str, Any]]:
        self._log("return_logs")
        self._require()
        with self.lock:
            return [dict(row) for row in self.logs]

    def student_status(self) -> dict[str, Any]:
        self._log("student_status")
        self._require()
        if self.status_delay:
            self.sleep(self.status_delay)
        with self.lock:
            if self.pending is None:
                return {"code": "1", "msg": None}
            self._polls += 1
            if self._polls <= self.polls_before_done:
                return {"code": "0", "msg": "Processing"}
            pending, self.pending = self.pending, None
            kind, class_id = pending
            if kind == "add":
                self.selected[class_id] = self._selected_row(class_id)
            else:
                removed = self.selected.pop(class_id, None)
                if removed:
                    self.logs.insert(0, {"teachingClassID": class_id, "courseNumber": removed["courseNumber"],
                                         "courseName": removed["courseName"],
                                         "teacherName": removed["teacherName"],
                                         "deleteOperateTime": "2030-09-10 09:00:00",
                                         "deleteOperateTypeName": "Student withdrawal",
                                         "deleteOperatePersonName": "Self", "credit": removed["credit"]})
            return {"code": "1", "msg": None}

    def _selected_row(self, class_id):
        for courses in self.catalog.values():
            for course in courses:
                for section in course["tcList"]:
                    if section["teachingClassID"] == class_id:
                        section["numberOfSelected"] = str(int(section["numberOfSelected"] or 0) + 1)
                        return {"courseNumber": course["courseNumber"], "courseName": course["courseName"],
                                "credit": course["credit"], "teachingClassID": class_id,
                                "teacherName": section["teacherName"], "teachingPlace": section["teachingPlace"],
                                "canDelete": "1", "chooseVolunteer": "1", "electiveBatchCode": BATCH,
                                "selectStatus": "Selected"}
        raise KeyError(class_id)

    # ----- writes ---------------------------------------------------------

    def _enter(self, kind, class_id):
        with self.lock:
            self.writes.append((kind, class_id))
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)

    def _leave(self):
        with self.lock:
            self.in_flight -= 1

    def submit(self, item: dict[str, Any]) -> dict[str, Any]:
        category, class_id = item.get("category"), item.get("class_id")
        if category not in COURSE_ENDPOINT or category == "QXKC" or not class_id:
            raise ValueError("A current-round teaching section is required")
        self._require()
        self._enter("submit", class_id)
        try:
            if self.submit_delay:
                self.sleep(self.submit_delay)
            outcome, message = self.submit_outcome, self.reject_message
            planned = self.section_outcomes.get(class_id)
            if isinstance(planned, list):
                planned = planned.pop(0) if planned else None
            if planned is not None:
                outcome, message = planned if isinstance(planned, tuple) else (planned, message)
            if outcome == "timeout_before":
                raise TimeoutError("Synthetic timeout before the request reached the service")
            if outcome == "closed":
                return {"code": "0", "msg": "The registration round is closed."}
            if outcome == "busy":
                return {"code": "0", "msg": "Your previous request is still being processed."}
            if outcome == "reject":
                return {"code": "0", "msg": message}
            with self.lock:
                self.pending = ("add", class_id)
                self._polls = 0
            if outcome == "timeout_after":
                raise TimeoutError("Synthetic timeout after the request was accepted")
            return {"code": "1", "msg": "Request received"}
        finally:
            self._leave()

    def delete(self, class_id: str) -> dict[str, Any]:
        self._require()
        self._enter("delete", class_id)
        try:
            with self.lock:
                self.pending = ("delete", class_id)
                self._polls = 0
            return {"code": "1", "msg": "Withdrawal received"}
        finally:
            self._leave()


class RecordingPower:
    """Power adapter that records keep-awake requests instead of calling Windows."""

    def __init__(self):
        self.active = False
        self.calls: list[bool] = []

    def set_active(self, active: bool) -> None:
        if active != self.active:
            self.calls.append(active)
            self.active = active


REGISTRATION_PREFIXES = ("catalog.", "pool.", "workflow.", "webvpn.", "favorites.", "plans.", "preferences.", "watchlist.", "queue.", "enrolled.",
                         "withdrawals.", "preview.", "activity.", "registration.", "lists.")


class FixtureRegistrationRouter:
    """Offline transport: registration through the live adapter, everything else from fixtures.

    Registration operations run the production `LiveProvider` registration
    path, `RegistrationService`, `SelectionAutomation`, the scheduler and the
    executor, with `SyntheticSelectionClient` in place of the network client.
    Each fixture profile gets its own synthetic student, so account switches
    exercise isolation. All other operations use the generic fixture provider.
    """

    def __init__(self, fixtures=None, store=None, power=None, client_factory=None, service_clients=None):
        from pathlib import Path
        import os
        import tempfile

        from activity_log import ActivityLog
        from app.selection.store import SelectionStore
        from desktop_ui.fixtures import FixtureTransport
        from live import LiveProvider
        from student_contract import NEW_OPERATIONS, register_student_extension
        from student_fixture import SyntheticServiceClients, live_page_rows, seed_activity
        from student_services import PreferenceFile

        register_student_extension()
        self.student_operations = set(NEW_OPERATIONS)

        self.fixtures = fixtures or FixtureTransport()
        if store is None:
            root = os.environ.get("CAMPUS_DESK_OFFLINE_ROOT") or tempfile.mkdtemp(prefix="campus-desk-fixture-")
            store = SelectionStore(Path(root) / "fixture-registration.sqlite")
        root = Path(getattr(store, "path", None) or tempfile.mkdtemp(prefix="campus-desk-fixture-")).parent
        self.store = store
        # Live-only pages (Campus card, Exams, Check-ins) get synthetic rows in the generic fixtures (X06).
        for page, rows in live_page_rows().items():
            self.fixtures.rows.setdefault(page, rows)
        self.services = service_clients or SyntheticServiceClients()
        self.activity_log = ActivityLog(root / "fixture-activity.sqlite")
        if self.activity_log.count("fixture-acct-1") == 0:
            seed_activity(self.activity_log, "fixture-acct-1")
        self.power = power or RecordingPower()
        self.client_factory = client_factory or (lambda key: SyntheticSelectionClient(account=key))
        self.clients: dict[str, SyntheticSelectionClient] = {}
        from webvpn import WebVpnCodec

        # The legacy conversion with a synthetic gateway host, so offline evidence shows no real gateway.
        self.provider = LiveProvider(None, selection_store=store, power=self.power,
                                     webvpn=WebVpnCodec.legacy("webvpn.campus.test"),
                                     activity_log=self.activity_log, service_clients=self.services,
                                     preferences=PreferenceFile(root / "fixture-services.json"))
        self.provider.selection = self._client
        self.lock = threading.Lock()

    def client(self, account_id=None) -> SyntheticSelectionClient:
        key = account_id or self.provider.active
        if key not in self.clients:
            self.clients[key] = self.client_factory(key)
        return self.clients[key]

    def _client(self):
        client = self.client()
        client.bootstrap()
        return client

    def _ensure(self, account_id):
        from types import SimpleNamespace

        key = account_id or "fixture"
        provider = self.provider
        if key not in provider.profiles:
            provider.profiles[key] = {"label": "Demo profile", "account": SimpleNamespace(
                uuid="fixture-" + key, type=None, nickname="Demo profile", session_manager=None)}
        provider.profiles.pop("campus", None)
        if provider.active != key or provider.account is None:
            provider._switch(key)
        return key

    def __call__(self, request):
        operation = request["operation"]
        if operation not in self.student_operations and not operation.startswith(REGISTRATION_PREFIXES):
            return self.fixtures(request)
        if request["operation"].startswith("webvpn."):
            return self.provider(request)  # Pure conversion: no profile or account involved.
        with self.lock:
            key = self._ensure(request["context"].get("active_account_id"))
        routed = dict(request, context=dict(request["context"], active_account_id=key))
        return self.provider(routed)
