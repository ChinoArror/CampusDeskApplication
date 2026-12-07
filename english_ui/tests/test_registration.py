"""Registration checkpoints S01-S19 and U03 against the synthetic selection service.

Every test uses `SyntheticSelectionClient`, which has the production client's
interface and wire keys, and a temporary SQLite store. No network is used.
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.selection.client import SelectionCategoryClosed, SelectionClient  # noqa: E402
from app.selection.meetings import overlaps, parse_meetings, unreadable_parts  # noqa: E402
from app.selection.rules import run_groups  # noqa: E402
from app.selection.scheduler import SelectionScheduler  # noqa: E402
from app.selection.store import SelectionStore  # noqa: E402
from desktop_ui.gateway import CONTRACT, PAGES, Gateway, ServiceError  # noqa: E402
from desktop_ui.views import default_query  # noqa: E402
from registration import HISTORY_CAP, RegistrationService  # noqa: E402
from registration_contract import register_registration_extension  # noqa: E402
from registration_fixture import FixtureRegistrationRouter, RecordingPower, SyntheticSelectionClient  # noqa: E402

register_registration_extension()
# math101-b and hist205-01 belong to the S13 example courses.
U03_MATCHES = {"cs201-2", "ma210-1", "ar150-1", "gen-43-1", "pe120-1", "math101-b", "hist205-01"}


def catalog_query(**overrides):
    return {**default_query("catalog"), "category": "", **overrides}


class RouterCase(unittest.TestCase):
    """A fixture router with its own store, per test."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = SelectionStore(Path(self.folder.name) / "selection.sqlite")
        self.power = RecordingPower()
        self.router = FixtureRegistrationRouter(store=self.store, power=self.power)
        self.service = self.router.provider.registration
        self.service.poll_interval = 0
        self.gateway = Gateway(self.router)
        self.account = "acct-1"

    def tearDown(self):
        if self.router.provider.automation:
            self.router.provider.automation.stop()
        self.folder.cleanup()

    def call(self, operation, params, account=None):
        return self.gateway.call(operation, params, active_account_id=account or self.account)

    def client(self, account=None):
        return self.router.client(account or self.account)

    def ids(self, **query):
        rows, cursor = [], None
        while True:
            data = self.call("catalog.list", catalog_query(cursor=cursor, **query))
            rows += [row["id"] for row in data["items"]]
            cursor = data["next_cursor"]
            if cursor is None:
                return rows, data


class CatalogScanTest(RouterCase):
    """U03, S06, S07 and S09."""

    def test_u03_all_categories_with_both_availability_filters(self):
        self.service.server_page_size = 10  # Several server pages per category, some with no local match.
        rows, data = self.ids(open_only=True, hide_conflicts=True)
        self.assertEqual(set(rows), U03_MATCHES)
        self.assertEqual(len(rows), len(set(rows)), "a section listed in two categories appears once")
        meta = data["meta"]
        self.assertTrue(meta["complete"])
        self.assertEqual(meta["scope"], ["TJKC", "FANKC", "FAWKC", "XGXK", "CXKC", "TYKC"])
        self.assertGreaterEqual(meta["fetched_pages"], 9)
        self.assertEqual(meta["duplicates"], 1)
        self.assertEqual(meta["unverified"], 2, "unknown availability is counted, not treated as open")
        self.assertEqual(data["total"], 7)
        listed = {name for name, detail in self.client().calls if name == "list_courses"}
        self.assertEqual(listed, {"list_courses"})
        categories = {detail[0] for name, detail in self.client().calls if name == "list_courses"}
        self.assertNotIn("QXKC", categories, "read-only university listings are not enrollment results")

    def test_closed_minor_program_preserves_other_categories(self):
        client = self.client()
        client.summary.append({"type": "FXKC", "typeName": "Minor program courses"})
        original = client.list_courses

        def list_courses(category, **options):
            if category == "FXKC":
                raise SelectionCategoryClosed("Minor program courses are closed.")
            return original(category, **options)

        client.list_courses = Mock(side_effect=list_courses)
        rows, data = self.ids(open_only=True, hide_conflicts=True)
        self.assertEqual(set(rows), U03_MATCHES)
        self.assertTrue(data["meta"]["complete"])
        self.assertEqual(data["meta"]["closed_categories"], ["Minor program courses"])
        self.assertNotIn("FXKC", data["meta"]["scope"])
        self.assertEqual([call.kwargs["page"] for call in client.list_courses.call_args_list
                          if call.args[0] == "FXKC"], [0])

        for filters in ({}, {"open_only": True}):
            with self.subTest(filters=filters), self.assertRaises(ServiceError) as raised:
                self.call("catalog.list", catalog_query(category="FXKC", **filters))
            self.assertEqual(raised.exception.code, "category_closed")
            self.assertFalse(raised.exception.retryable)

    def test_each_filter_alone_and_flag_precedence(self):
        open_rows, _ = self.ids(open_only=True)
        self.assertIn("ma210-1", open_rows, "an explicit not-full flag wins over full counts")
        self.assertNotIn("ma210-2", open_rows, "an explicit full flag wins over spare counts")
        self.assertNotIn("ph110-1", open_rows, "unknown counts are never treated as open")
        self.assertIn("cs201-3", open_rows, "Open seats only keeps conflicting open sections")
        no_conflicts, _ = self.ids(hide_conflicts=True)
        self.assertNotIn("cs201-3", no_conflicts)
        self.assertIn("cs201-1", no_conflicts, "Hide conflicts keeps full, conflict-free sections")

    def test_page_failure_is_an_error_not_an_empty_result(self):
        self.client().failing_pages.add(("XGXK", 0))
        with self.assertRaises(ServiceError) as raised:
            self.call("catalog.list", catalog_query(open_only=True, hide_conflicts=True))
        self.assertEqual(raised.exception.code, "incomplete_read")
        self.assertTrue(raised.exception.retryable)

    def test_single_category_server_pages_and_unknown_numbers(self):
        data = self.call("catalog.list", catalog_query(category="TJKC"))
        self.assertIsNone(data["total"], "a course-group count is never shown as a section total")
        lab = next(row for row in data["items"] if row["id"] == "ph110-1")
        self.assertIsNone(lab["capacity"])
        self.assertIsNone(lab["enrolled"])
        self.assertIsNone(lab["remaining"])
        self.assertEqual(lab["availability"], "Unknown availability")
        self.assertEqual(lab["unreadable_meeting"], "Arranged by the department")
        full = next(row for row in data["items"] if row["id"] == "cs201-1")
        self.assertEqual((full["remaining"], full["full"]), (0, True))
        self.assertTrue(next(row for row in data["items"] if row["id"] == "cs201-2")["has_test"])

    def test_s06_context_categories_and_reasons(self):
        context = self.call("registration.context", {})
        categories = {item["id"]: item for item in context["categories"]}
        self.assertEqual((context["term"], context["batch"], context["can_select"]), ("2030-2031-1", "SYN-R2", True))
        self.assertFalse(categories["FXKC"]["enabled"])
        self.assertEqual(categories["FXKC"]["reason"], "Not offered in this round.")
        self.assertFalse(categories["SYKC"]["enabled"])
        self.assertTrue(categories["QXKC"]["read_only"])
        self.assertTrue(context["fetched_at"])
        self.client().can_select = "0"
        closed = self.call("registration.context", {})
        self.assertFalse(closed["can_select"])
        self.assertIn("not open", closed["closed_reason"])
        with self.assertRaises(ServiceError):
            self.call("catalog.list", catalog_query(category="FXKC"))

    def test_s07_dictionaries_filters_sort_and_credit_range_across_pages(self):
        options = self.call("registration.options", {"category": "TJKC"})
        nature = next(item for item in options["filters"] if item["name"] == "nature")
        self.assertEqual([choice["label"] for choice in nature["choices"]], ["Required", "Elective"])
        general = self.call("registration.options", {"category": "XGXK"})
        self.assertEqual({item["name"] for item in general["filters"]}, {"general_kind", "section"})
        required, _ = self.ids(category="TJKC", filters={"nature": "01"})
        self.assertEqual(set(required), {"cs201-1", "cs201-2", "cs201-3", "ma210-1", "ma210-2", "ph110-1", "math101-a", "math101-b", "hist205-01"})
        with self.assertRaises(ServiceError):
            self.call("catalog.list", catalog_query(category="XGXK", filters={"nature": "01"}))
        self.service.server_page_size = 2
        ranged, data = self.ids(category="XGXK", min_credits=1.5, max_credits=1.5)
        self.assertEqual(ranged, ["gen-44-1"])
        self.assertGreaterEqual(data["meta"]["fetched_pages"], 3, "continues through empty filtered pages")
        seats, _ = self.ids(category="TJKC", sort="seats")
        self.assertEqual(seats[0], "cs201-3")
        self.assertEqual(seats[-1], "ph110-1", "unknown seats sort last")

    def test_s09_details_on_demand_for_the_exact_section(self):
        self.call("catalog.list", catalog_query(category="TJKC"))
        details = self.call("catalog.details", {"section_id": "cs201-2"})
        fields = {item["name"]: item["value"] for item in details["fields"]}
        self.assertEqual(fields["teachingClassID"], "cs201-2")
        self.assertEqual(fields["hasTest"], "1")
        with self.assertRaises(ServiceError):
            self.call("catalog.details", {"section_id": "unknown-section"})


class HistoryAndPresetTest(RouterCase):
    """S08."""

    def test_history_dedupes_caps_and_presets_survive_restart(self):
        for _ in range(3):
            self.call("catalog.list", catalog_query(keyword="data", open_only=True))
        history = self.call("catalog.history", default_query("favorites"))["items"]
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["query"]["keyword"], "data")
        for index in range(HISTORY_CAP + 5):
            self.service.remember(catalog_query(keyword=f"k{index}"))
        self.assertEqual(self.call("catalog.history", default_query("favorites"))["total"], HISTORY_CAP)
        saved = self.call("catalog.save_preset", {"name": "Open data", "query": catalog_query(keyword="data")})
        self.call("catalog.rename_preset", {"id": saved["id"], "name": "Open data courses"})
        restarted = Gateway(FixtureRegistrationRouter(store=self.store, power=RecordingPower()))
        presets = restarted.call("catalog.presets", default_query("favorites"), active_account_id=self.account)["items"]
        self.assertEqual([item["label"] for item in presets], ["Open data courses"])
        self.assertNotIn("token", json.dumps(presets))
        other = self.call("catalog.presets", default_query("favorites"), account="acct-2")["items"]
        self.assertEqual(other, [], "presets are isolated by account")
        self.call("catalog.delete_preset", {"id": saved["id"]})
        self.assertEqual(self.call("catalog.presets", default_query("favorites"))["items"], [])


class ExecutionTest(RouterCase):
    """S02, S03, S15, S18."""

    def load(self, category=""):
        self.call("catalog.list", catalog_query(category=category))

    def test_s02_progress_is_readable_during_a_slow_write_and_persists(self):
        self.load()
        client = self.client()
        client.number = "S-20300001234"
        client.submit_delay = 0.6
        client.status_delay = 0.15
        result = {}
        worker = threading.Thread(target=lambda: result.update(
            value=self.call("registration.submit", {"section_id": "ma210-1"})))
        worker.start()
        seen = []
        deadline = time.time() + 5
        while worker.is_alive() and time.time() < deadline:
            data = self.call("activity.list", default_query("activity"))
            if data["items"]:
                seen.append(([row["stage"] for row in data["items"]], data["meta"]["running"]))
            time.sleep(0.05)
        worker.join()
        self.assertTrue(any(running and "Submit started" in stages for stages, running in seen),
                        "submit progress was visible before the write completed")
        self.assertTrue(any(running and "Status poll" in stages for stages, running in seen))
        rows = self.call("activity.list", default_query("activity"))["items"]
        run = [row for row in rows if row["run_id"] == rows[0]["run_id"]]
        stages = [row["stage"] for row in run]
        self.assertEqual(stages[0], "Submit started")
        self.assertLess(stages.index("Status poll"), stages.index("Submit"),
                        "status polling overlaps the slow submission")
        self.assertLess(stages.index("Submit"), stages.index("Exact verification"),
                        "exact verification follows submission acknowledgement")
        self.assertIn("Exact verification", [row["stage"] for row in run])
        self.assertTrue(all(row["completed"] == 1 and row["total"] == 1 for row in run))
        self.assertGreaterEqual(next(row for row in run if row["stage"] == "Submit")["stage_ms"], 500)
        self.assertEqual(run[0]["run_state"], "Completed")
        restarted = RegistrationService(lambda: client, self.store, lambda: ("fixture-acct-1", "Demo"))
        restarted.client = client
        stored = restarted.activity.rows()
        self.assertIn(rows[0]["run_id"], {row["run_id"] for row in stored}, "history reopens after restart")

    def test_s02_messages_are_redacted(self):
        self.load()
        client = self.client()
        client.number = "S-20300001234"
        client.submit_outcome = "reject"
        client.reject_message = "Student S-20300001234 cannot select class 2030123456789"
        with self.assertRaises(ServiceError) as raised:
            self.call("registration.submit", {"section_id": "ma210-1"})
        self.assertNotIn("20300001234", raised.exception.message_args["message"])
        rows = self.call("activity.list", default_query("activity"))["items"]
        self.assertFalse(any("20300001234" in row["message"] or "2030123456789" in row["message"] for row in rows))

    def test_s03_check_is_read_only_and_test_enrollment_writes_once(self):
        self.load()
        client = self.client()
        self.call("queue.add", {"section_id": "ma210-1", "priority": 1})
        self.call("queue.add", {"section_id": "cs201-3", "priority": 2})
        self.call("queue.add", {"section_id": "cs201-2", "priority": 3})
        self.call("queue.test", {"id": "ma210-1"})
        self.assertEqual(client.writes, [], "the connection check never writes")
        test = {"section_id": "ma210-1", "confirm_section_id": "ma210-1"}
        with self.assertRaises(ServiceError) as raised:
            self.call("queue.test_enrollment", {"section_id": "cs201-2", "confirm_section_id": "cs201-2",
                                                "acknowledged": True})
        self.assertEqual(raised.exception.message_key, "error.registration_linked_lab")
        for acknowledged, confirm in ((False, "ma210-1"), (True, "cs201-3")):
            with self.assertRaises(ServiceError):
                self.call("queue.test_enrollment", dict(test, acknowledged=acknowledged, confirm_section_id=confirm))
        with self.assertRaises(ServiceError):
            self.call("queue.test_enrollment", {"section_id": "pe120-1", "confirm_section_id": "pe120-1",
                                                "acknowledged": True})
        self.assertEqual(client.writes, [], "cancelled or invalid targets send nothing")
        result = self.call("queue.test_enrollment", dict(test, acknowledged=True))
        self.assertEqual(result["message_key"], "result.registration_verified")
        self.assertEqual(client.writes, [("submit", "ma210-1")], "exactly one mocked write")
        self.assertIn("ma210-1", client.selected)
        self.assertGreaterEqual(sum(name == "student_status" for name, _ in client.calls), 1)
        self.assertNotIn("delete", [kind for kind, _ in client.writes])
        with self.assertRaises(ServiceError) as raised:
            self.call("queue.test_enrollment", dict(test, acknowledged=True))
        self.assertEqual(raised.exception.code, "already_enrolled")
        client.can_select = "0"
        with self.assertRaises(ServiceError):
            self.call("queue.test_enrollment", {"section_id": "cs201-3", "confirm_section_id": "cs201-3",
                                                "acknowledged": True})
        self.assertEqual(len(client.writes), 1)

    def test_s15_withdrawal_denial_confirmation_and_linked_history(self):
        client = self.client()
        client.selected["ar150-1"]["canDelete"] = "0"
        with self.assertRaises(ServiceError) as raised:
            self.call("registration.withdraw", {"id": "ar150-1"})
        self.assertEqual(raised.exception.code, "withdrawal_blocked")
        self.assertEqual(client.writes, [])
        client.selected["ar150-1"]["canDelete"] = "1"
        self.call("registration.withdraw", {"id": "ar150-1"})
        self.assertNotIn("ar150-1", client.selected, "absence verified after the mocked withdrawal")
        history = self.call("withdrawals.list", dict(default_query("withdrawals")))["items"]
        self.assertEqual(history[0]["section_id"], "ar150-1")
        self.assertEqual(history[0]["teacher"], "Rowan Ellis")
        dated = self.call("withdrawals.list", dict(default_query("withdrawals"), from_date="2030-09-05"))["items"]
        self.assertEqual([row["section_id"] for row in dated], ["ar150-1"])
        typed = self.call("withdrawals.list", dict(default_query("withdrawals"), operation="nothing"))["items"]
        self.assertEqual(typed, [])

    def test_s18_one_write_in_flight_across_flows(self):
        self.load()
        client = self.client()
        client.submit_delay = 0.2
        self.call("queue.add", {"section_id": "ma210-1", "priority": 1})
        errors = []

        def run(operation, params):
            try:
                self.call(operation, params)
            except ServiceError as error:
                errors.append(error.code)
        threads = [threading.Thread(target=run, args=args) for args in (
            ("registration.submit", {"section_id": "cs201-3"}),
            ("queue.test_enrollment", {"section_id": "ma210-1", "confirm_section_id": "ma210-1",
                                       "acknowledged": True}),
            ("registration.submit", {"section_id": "ar150-1"}),
        )]
        scheduler_executor = self.service.executor(client, "scheduled")
        threads.append(threading.Thread(target=lambda: run_groups(
            scheduler_executor, [{"targets": [dict(self.service.section_cache["gen-43-1"][1])]}])))
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(client.max_in_flight, 1)
        journal = [entry["data"] for entry in self.store.list("fixture-acct-1", "SYN-R2", "journal")]
        self.assertTrue({record["flow"] for record in journal} >= {"manual", "test", "scheduled"})
        self.assertTrue(all(record["state"] != "pending" for record in journal))

    def test_s18_uncertain_writes_are_reconciled_without_replay(self):
        self.load()
        client = self.client()
        client.submit_outcome = "timeout_after"
        with self.assertRaises(ServiceError) as raised:
            self.call("registration.submit", {"section_id": "cs201-3"})
        self.assertEqual(raised.exception.code, "uncertain_result")
        client.submit_outcome = "timeout_before"
        with self.assertRaises(ServiceError):
            self.call("registration.submit", {"section_id": "ma210-1"})
        client.student_status()
        client.student_status()  # The accepted-before-timeout request completes on the service.
        resolved = {record["class_id"]: record["state"] for record in self.call("registration.reconcile", {})["resolved"]}
        self.assertEqual(resolved, {"cs201-3": "verified_selected", "ma210-1": "verified_not_applied"})
        self.assertEqual([kind for kind, _ in client.writes], ["submit", "submit"], "nothing was resubmitted")
        self.assertEqual(self.call("registration.reconcile", {})["resolved"], [])

    def test_s18_interrupted_write_is_recovered_after_restart(self):
        self.load()
        scope = ("fixture-acct-1", "SYN-R2")
        self.service.writes.begin(scope, "add", "ar150-1", "watch")  # A crash left this pending.
        restarted = FixtureRegistrationRouter(store=self.store, power=RecordingPower())
        restarted.clients = self.router.clients
        result = Gateway(restarted).call("registration.reconcile", {}, active_account_id=self.account)
        self.assertEqual([(item["class_id"], item["state"]) for item in result["resolved"]],
                         [("ar150-1", "verified_selected")])
        self.assertEqual(self.client().writes, [])


class TaskTest(RouterCase):
    """S01, S04, S10, S11, S12, S13, S16, S17, S19."""

    def setUp(self):
        super().setUp()
        self.call("catalog.list", catalog_query())
        self.scope = ("fixture-acct-1", "SYN-R2")

    def scheduler(self, clock, **options):
        executor = self.service.executor(self.client(), "scheduled")
        return SelectionScheduler(self.store, *self.scope, self.client(), executor,
                                  progress=self.service.activity.event, power=self.power,
                                  clock=lambda: clock[0], **options)

    def test_s01_interval_range_persistence_and_fake_clock(self):
        self.call("watchlist.add", {"section_id": "ec301-1", "interval_seconds": 15, "starts_at": None,
                                    "ends_at": None, "keep_awake": True})
        for value in (1, 15, 3600):
            self.call("watchlist.update", {"id": "ec301-1", "interval_seconds": value, "enabled": False,
                                           "starts_at": None, "ends_at": None, "keep_awake": True})
            self.assertEqual(self.store.get(*self.scope, "watch", "ec301-1")["interval_seconds"], value)
        for value in (0, 3601):
            with self.assertRaises(ServiceError):
                self.call("watchlist.update", {"id": "ec301-1", "interval_seconds": value, "enabled": False,
                                               "starts_at": None, "ends_at": None, "keep_awake": True})
        task = self.store.get(*self.scope, "watch", "ec301-1")
        task.update(enabled=True, interval_seconds=40, status="armed")
        self.store.put(*self.scope, "watch", "ec301-1", task)
        clock = [1_000_000.0]
        scheduler = self.scheduler(clock, query_gap=0)
        scans = []
        for step in range(0, 125, 5):
            clock[0] = 1_000_000.0 + step
            scheduler.tick(now=clock[0])
            stored = self.store.get(*self.scope, "watch", "ec301-1")
            if stored.get("last_scan_at") not in scans:
                scans.append(stored["last_scan_at"])
        self.assertEqual([scan - 1_000_000.0 for scan in scans], [0, 40, 80, 120])
        row = self.call("watchlist.list", default_query("watchlist"))["items"][0]
        self.assertEqual(row["observed_interval_seconds"], 40)
        self.assertTrue(row["last_checked_at"].startswith("1970-01-12"))

    def test_s04_keep_awake_only_for_active_work(self):
        self.call("watchlist.add", {"section_id": "ec301-1", "interval_seconds": 15, "starts_at": None,
                                    "ends_at": None, "keep_awake": True})
        self.call("queue.add", {"section_id": "cs201-2", "priority": 1})
        self.assertTrue(self.store.get(*self.scope, "watch", "ec301-1")["prevent_sleep"], "new watch defaults on")
        self.assertTrue(self.call("queue.list", default_query("queue"))["items"][0]["keep_awake"],
                        "new queue defaults on")
        clock = [2_000_000.0]
        scheduler = self.scheduler(clock)

        def watch(**changes):
            task = self.store.get(*self.scope, "watch", "ec301-1")
            task.update(changes)
            self.store.put(*self.scope, "watch", "ec301-1", task)
            return scheduler.eligible_for_keep_awake(now=clock[0])
        self.assertFalse(watch(enabled=False, status="paused"), "paused")
        self.assertFalse(watch(enabled=True, status="armed", start_at=clock[0] + 600), "future")
        self.assertTrue(watch(start_at=clock[0] - 1, end_at=None), "active")
        self.assertFalse(watch(prevent_sleep=False), "switch off")
        self.assertFalse(watch(prevent_sleep=True, status="waiting_auth"), "lost session")
        self.assertFalse(watch(status="needs_review"), "failed")
        self.assertFalse(watch(status="selected"), "completed")
        self.assertFalse(watch(status="armed", end_at=clock[0] - 1), "expired")
        watch(end_at=None)
        scheduler.update_power()
        self.assertTrue(self.power.active)
        scheduler.retry_after = float("inf")
        scheduler.update_power()
        self.assertFalse(self.power.active, "auth pause releases")
        scheduler.retry_after = 0
        scheduler.update_power()
        scheduler.stop()
        self.assertEqual(self.power.calls, [True, False, True, False], "quit releases")
        self.call("watchlist.update", {"id": "ec301-1", "interval_seconds": 15, "enabled": False,
                                       "starts_at": None, "ends_at": None, "keep_awake": False})
        self.assertFalse(self.store.get(*self.scope, "watch", "ec301-1")["prevent_sleep"], "off value persists")

    def test_s11_ordered_alternatives_dedupe_rate_limit_race_and_wake(self):
        client = self.client()
        self.call("watchlist.add", {"section_id": "cs201-1", "interval_seconds": 1, "starts_at": None,
                                    "ends_at": None, "keep_awake": True})
        self.call("watchlist.add", {"section_id": "cs201-2", "interval_seconds": 1, "starts_at": None,
                                    "ends_at": None, "keep_awake": True})
        self.call("watchlist.add", {"section_id": "ma210-2", "interval_seconds": 1, "starts_at": None,
                                    "ends_at": None, "keep_awake": True})
        group = self.store.get(*self.scope, "watch", "cs201-1")
        self.assertEqual([item["class_id"] for item in group["targets"]], ["cs201-1", "cs201-2"],
                         "a second section of a watched course becomes its ordered alternative")
        for key in ("cs201-1", "ma210-2"):
            task = self.store.get(*self.scope, "watch", key)
            task.update(enabled=True, status="armed")
            self.store.put(*self.scope, "watch", key, task)
        clock = [3_000_000.0]
        scheduler = self.scheduler(clock, query_gap=5)
        client.calls.clear()
        client.submit_outcome = "reject"  # A vacancy race: the seat is gone when the write arrives.
        scheduler.tick(now=clock[0])
        queries = [detail for name, detail in client.calls if name == "list_courses"]
        self.assertEqual(len(queries), 1, "one query per tick; the second task waits for the rate limit")
        self.assertTrue(self.store.get(*self.scope, "watch", "cs201-1")["enabled"], "a lost race keeps watching")
        self.assertEqual(client.writes, [("submit", "cs201-2")], "the open alternative was offered in order")
        clock[0] += 5
        client.calls.clear()
        scheduler.tick(now=clock[0])
        self.assertEqual(len([1 for name, _ in client.calls if name == "list_courses"]), 1)
        events = []
        scheduler.progress = events.append
        clock[0] += 600
        scheduler.tick(now=clock[0])
        self.assertIn("resumed_after_gap", [event["phase"] for event in events])

    def test_s12_preference_checks_ordering_export_and_disabled_remote(self):
        for section, rank in (("cs201-2", 1), ("cs201-3", 1), ("ma210-1", 2)):
            self.call("preferences.save", {"section_id": section, "rank": rank})
        rows = {row["id"]: row for row in self.call("preferences.list", default_query("preferences"))["items"]}
        self.assertIn("Rank 1 is used more than once", rows["cs201-2"]["warnings"])
        self.assertIn("Another section of this course", rows["cs201-3"]["warnings"])
        self.call("preferences.update", {"id": "cs201-3", "rank": 3})
        ordered = [row["id"] for row in self.call("preferences.list", default_query("preferences"))["items"]]
        self.assertEqual(ordered, ["cs201-2", "ma210-1", "cs201-3"])
        bundle = self.call("registration.export", {})
        text = json.dumps(bundle)
        for secret in ("synthetic-token", "S-0000", "password", "cookie"):
            self.assertNotIn(secret, text)
        self.assertEqual(len(bundle["lists"]["preferences.list"]), 3)
        self.assertEqual([item["id"] for item in PAGES["preferences"]["disabled_actions"]],
                         ["preferences.submit_remote", "preferences.exchange_remote"])
        self.assertNotIn("preferences.submit_remote", CONTRACT["operations"])
        self.assertTrue(all(row["status"] == "Draft" for row in rows.values()))

    def test_s16_preview_layers_odd_weeks_overlap_credits_and_unparseable(self):
        plan = self.call("plans.create", {"name": "Spring", "target_credits": 10, "notes": ""})["id"]
        for section in ("cs201-3", "ec301-1", "ph110-1", "pe120-1"):
            self.call("plans.add_section", {"plan_id": plan, "section_id": section})
        self.call("queue.add", {"section_id": "gen-43-1", "priority": 1})
        week5 = self.call("preview.list", dict(default_query("preview"), week=5, plan_id=plan, include_candidates=True))
        week6 = self.call("preview.list", dict(default_query("preview"), week=6, plan_id=plan))
        states = {row["course"]: row["state"] for row in week5["items"]}
        self.assertEqual(states["Design foundations"], "Confirmed")
        self.assertEqual(states["Econometrics"], "Planned")
        self.assertEqual(states["Ethics of measurement"], "Queued")
        self.assertIn("Econometrics", {row["course"] for row in week5["items"]}, "odd week shows the odd-week class")
        self.assertNotIn("Econometrics", {row["course"] for row in week6["items"]}, "even week hides it")
        self.assertEqual(week5["meta"]["confirmed_credits"], 2)
        self.assertEqual(week5["meta"]["added_credits"], 3 + 3 + 1 + 1 + 2)
        self.assertEqual([item["section_id"] for item in week5["meta"]["unreadable"]], ["ph110-1"])
        clash = self.call("preview.list", dict(default_query("preview"), week=9, plan_id=plan))
        self.assertTrue(all(not row["conflicts_with"] for row in clash["items"]), "no false overlap")
        self.call("plans.add_section", {"plan_id": plan, "section_id": "ar150-1"})
        segments = parse_meetings("1-16 weeks Thu 5-6 periods Studio 2")
        other = parse_meetings("1-16 weeks Thu 6-7 periods Room 3")
        self.assertTrue(overlaps(segments[0], other[0]))
        self.assertFalse(overlaps(segments[0], parse_meetings("1-16 weeks Fri 5-6 periods")[0]))

    def test_s17_health_dedupe_force_and_auth_loss(self):
        first = self.call("registration.health", {})
        self.assertTrue(first["deduplicated"], "a recent business read is reused")
        before = sum(name == "student_status" for name, _ in self.client().calls)
        forced = self.call("registration.health", {"force": True})
        self.assertEqual((forced["state"], forced["deduplicated"]), ("ready", False))
        self.assertEqual(sum(name == "student_status" for name, _ in self.client().calls), before + 1)
        self.client().authorized = False
        lost = self.call("registration.health", {"force": True})
        self.assertEqual(lost["state"], "reauthentication_required")
        with self.assertRaises(ServiceError) as raised:
            self.call("catalog.list", catalog_query(category="TJKC"))
        self.assertEqual(raised.exception.code, "reauthentication")

    def test_s10_plans_copy_to_paused_queue_and_reject_stale_round(self):
        plan = self.call("plans.create", {"name": "Main", "target_credits": 6, "notes": "core"})["id"]
        self.call("plans.add_section", {"plan_id": plan, "section_id": "cs201-2"})
        self.call("plans.add_section", {"plan_id": plan, "section_id": "ma210-1"})
        self.call("plans.copy_to_queue", {"id": plan})
        queue = self.call("queue.list", default_query("queue"))["items"]
        self.assertEqual([row["id"] for row in queue], ["cs201-2", "ma210-1"])
        self.assertFalse(any(row["enabled"] for row in queue), "copies never arm tasks")
        self.router.provider.section_cache["ma210-1"] = ("OLD-ROUND", self.router.provider.section_cache["ma210-1"][1])
        with self.assertRaises(ServiceError) as raised:
            self.call("plans.copy_to_queue", {"id": plan})
        self.assertEqual(raised.exception.code, "invalid_state")
        self.assertEqual(self.call("plans.list", default_query("plans"), account="acct-2")["items"], [],
                         "plans are isolated by account")

    def test_s19_export_import_paused_isolation_and_rejection(self):
        self.call("favorites.add", {"section_id": "cs201-2"})
        self.call("watchlist.add", {"section_id": "ec301-1", "interval_seconds": 30, "starts_at": None,
                                    "ends_at": None, "keep_awake": True})
        self.call("watchlist.update", {"id": "ec301-1", "interval_seconds": 30, "enabled": True,
                                       "starts_at": None, "ends_at": None, "keep_awake": True})
        bundle = self.call("registration.export", {})
        self.assertEqual((bundle["format"], bundle["version"], bundle["batch"]), ("campus-desk-registration", 2, "SYN-R2"))
        self.router.provider.automation.stop()
        self.call("catalog.list", catalog_query(), account="acct-2")
        self.call("registration.import", {"bundle": bundle}, account="acct-2")
        imported = self.store.get("fixture-acct-2", "SYN-R2", "watch", "ec301-1")
        self.assertFalse(imported["enabled"])
        self.assertEqual(imported["status"], "imported_needs_review")
        favorites = self.call("favorites.list", default_query("favorites"), account="acct-2")["items"]
        self.assertEqual([row["id"] for row in favorites], ["cs201-2"])
        for bad in ({"version": 9}, dict(bundle, batch="OTHER-ROUND")):
            with self.assertRaises(ServiceError):
                self.call("registration.import", {"bundle": bad}, account="acct-2")
        legacy = self.store.get("fixture-acct-1", "workspace", "config", "lists")
        self.assertIsNone(legacy, "no account-wide list was written by the new workflow")

    def test_s13_queue_groups_order_window_and_missed_start(self):
        self.call("queue.add", {"section_id": "cs201-2", "priority": 2})
        self.call("queue.add", {"section_id": "cs201-1", "priority": 1})
        self.call("queue.add", {"section_id": "ma210-1", "priority": 3})
        start = "2099-12-01T15:00:07+08:00"
        self.call("queue.configure", {"id": "cs201-1", "starts_at": start, "enabled": True, "ends_at": None,
                                      "keep_awake": True, "max_enrollments": 2, "credit_limit": None,
                                      "stop_on_failure": False})
        task = self.store.get(*self.scope, "rush", "campus-desk")
        self.assertEqual([[item["class_id"] for item in group["targets"]] for group in task["groups"]],
                         [["cs201-1", "cs201-2"], ["ma210-1"]], "same-course alternatives in priority order")
        expected = datetime.fromisoformat(start).timestamp()
        self.assertEqual(SelectionScheduler._timestamp(task["start_at"]), expected, "exact second kept")
        self.assertEqual(datetime.fromtimestamp(expected, ZoneInfo("Asia/Shanghai")).strftime("%H:%M:%S"), "15:00:07")
        clock = [expected + 30]
        scheduler = self.scheduler(clock)
        scheduler.tick(now=clock[0])
        task = self.store.get(*self.scope, "rush", "campus-desk")
        self.assertEqual((task["status"], task["enabled"]), ("missed", False), "a late start never writes")
        self.assertEqual(self.client().writes, [])


class MeetingAndResultsTest(unittest.TestCase):
    """S14 and the structured meeting model."""

    def test_native_meetings_with_parity_lists_and_rooms(self):
        text = ('1-8\u5468 \u661f\u671f\u4e8c 3-4\u8282 East 101; '
                '2-16\u53cc\u5468 \u661f\u671f\u4e94 1-2\u8282 Lab 2; '
                '1,3,5-7\u5468 \u661f\u671f\u4e00 5-6\u8282')
        segments = parse_meetings(text)
        self.assertEqual([segment["weekday"] for segment in segments], [2, 5, 1])
        self.assertEqual(segments[1]["weeks"], list(range(2, 17, 2)))
        self.assertEqual(segments[2]["weeks"], [1, 3, 5, 6, 7])
        self.assertEqual(segments[0]["room"], "East 101")
        self.assertEqual(unreadable_parts("Arranged; 1-16 weeks Mon 1-2 periods"), ["Arranged"])

    def test_s14_results_merge_three_shapes_and_dedupe_exact_section(self):
        client = SelectionClient(Mock())
        client.token, client.number, client.batch = "t", "n", {"code": "B"}
        responses = {
            "/elective/courseResult.do": {"code": "1", "dataList": [{"courseNumber": "A", "tcList": [
                {"teachingClassID": "x1", "teacherName": "One"}, {"teachingClassID": "x2"}]}]},
            "/elective/volunteerResult.do": {"code": "1", "dataList": [
                {"teachingClassID": "x2", "chooseVolunteer": "2", "courseNumber": "A"}]},
            "/elective/publicCourseResult.do": {"code": "1", "dataList": [{"teachingClassID": "x3"}]},
        }
        client._json = lambda method, path, **kwargs: responses[path]
        rows = client.selected_rows()
        self.assertEqual(sorted(row["teachingClassID"] for row in rows), ["x1", "x2", "x3"])
        service = RegistrationService(lambda: client, None, lambda: ("a", "A"))
        service.client = client
        enriched = {row["id"]: row for row in service.enrolled_rows(client)}
        self.assertEqual(enriched["x2"]["rank"], 2)
        self.assertEqual(enriched["x1"]["state"], "Selected")
        self.assertFalse(enriched["x3"]["can_withdraw"])
        self.assertTrue(enriched["x3"]["withdraw_reason"])


class NumberHandlingTest(unittest.TestCase):
    def test_genuine_zero_is_kept_and_missing_is_unknown(self):
        service = RegistrationService(lambda: None, None, lambda: ("a", "A"))
        base = {"category": "TJKC", "class_id": "z1", "course_number": "Z", "credit": "0", "hours": "",
                "capacity": "0", "selected": "0", "is_full": None, "is_conflict": "0", "place": ""}
        zero = service._normalize(base, "B", "t", False)
        self.assertEqual((zero["capacity"], zero["enrolled"], zero["credits"], zero["remaining"]), (0, 0, 0.0, 0))
        self.assertIsNone(zero["hours"], "an empty number is unknown")
        self.assertIsNone(zero["full"], "zero capacity without a flag does not prove a section is full")
        broken = service._normalize(dict(base, capacity="n/a", selected=None, is_full="1"), "B", "t", False)
        self.assertEqual((broken["capacity"], broken["enrolled"], broken["full"]), (None, None, True))


class S05ReadinessTest(unittest.TestCase):
    def test_readiness_only_after_a_valid_business_read(self):
        client = SyntheticSelectionClient()
        client.authorized = False
        service = RegistrationService(lambda: (client.bootstrap(), client)[1], None, lambda: ("a", "A"))
        with self.assertRaises(Exception):
            service.context({})
        self.assertEqual(service.health_state, "reauthentication_required")
        client.authorized = True
        service.context({})
        self.assertEqual(service.health_state, "ready")
        self.assertIsNotNone(service.last_success)


if __name__ == "__main__":
    unittest.main()
