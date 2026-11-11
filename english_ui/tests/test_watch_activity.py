"""Vacancy watch (W01-W07) and unified Execution activity (A01-A07), offline with fake time.

The scheduler is the production `SelectionScheduler` over the synthetic
selection service, with its progress wired to `LiveProvider.report_selection`
exactly as the app does, so every assertion on stored records goes through
the real bridge into the activity log.
"""

import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from activity_log import ActivityLog, CursorError, OperationRecorder, redact  # noqa: E402
from app.selection.client import SelectionAuthRequired  # noqa: E402
from app.selection.scheduler import SelectionScheduler, vacancy_state  # noqa: E402
from app.selection.store import SelectionStore  # noqa: E402
from automation import SerializedScheduler  # noqa: E402
from desktop_ui.gateway import Gateway, ServiceError  # noqa: E402
from desktop_ui.views import default_query  # noqa: E402
from registration_contract import register_registration_extension  # noqa: E402
from registration_fixture import FixtureRegistrationRouter, RecordingPower  # noqa: E402
from student_fixture import seed_activity  # noqa: E402

register_registration_extension()
BATCH = "SYN-R2"
T0 = datetime(2030, 9, 1, 1, 0, tzinfo=timezone.utc).timestamp()
FULL = {"class_id": "math101-a", "category": "TJKC", "course_number": "MATH-101", "course_name": "Calculus I",
        "credit": "4"}
OPEN = dict(FULL, class_id="math101-b")


class Clock:
    def __init__(self, now=T0):
        self.now = now

    def __call__(self):
        return self.now


class WatchCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = SelectionStore(Path(self.folder.name) / "selection.sqlite")
        self.power = RecordingPower()
        self.router = FixtureRegistrationRouter(store=self.store, power=self.power)
        self.router._ensure("acct-1")
        self.provider = self.router.provider
        self.provider.registration.poll_interval = 0
        self.provider.registration.connect()
        self.client = self.provider.registration.client
        self.account = self.provider.account.uuid
        self.clock = Clock()

    def tearDown(self):
        if self.provider.automation:
            self.provider.automation.stop()
        self.folder.cleanup()

    def scheduler(self, cls=SelectionScheduler, **options):
        args = (self.store, self.account, BATCH, self.client, self.provider._executor(self.client))
        if cls is SerializedScheduler:
            args = (options.pop("lock"),) + args
        return cls(*args, progress=self.provider.report_selection, power=self.power, clock=self.clock, **options)

    def watch(self, target=FULL, key=None, interval=15, **task):
        key = key or target["class_id"]
        data = {"targets": [dict(target)], "enabled": True, "interval_seconds": interval, "start_at": None,
                "end_at": None, "prevent_sleep": True, "status": "armed", **task}
        self.store.put(self.account, BATCH, "watch", key, data)
        return key

    def run_for(self, scheduler, seconds, step=0.5):
        start = self.clock.now
        while self.clock.now < start + seconds:
            scheduler.tick()
            self.clock.now += step

    def scans(self, status=None):
        records = self.provider.activity_log.query(self.account, features=["watch"], limit=200)["items"]
        # Only the scheduler's own records; the fixture account also carries 123 seeded sample records.
        records = [record for record in records if record["record_id"].startswith("scan-")]
        return [record for record in records if status is None or record["status"] == status]

    def task(self, key):
        return self.store.get(self.account, BATCH, "watch", key)


class WatchTests(WatchCase):
    def test_w01_180_seconds_at_15_seconds_records_twelve_full_scans(self):
        """Immediate first scan; scans at t=0,15,...,165 (12 before t=180). t=180 itself is excluded."""
        key = self.watch()
        scheduler = self.scheduler()
        self.run_for(scheduler, 180)
        scans = sorted(self.scans(), key=lambda record: record["started_at"])
        self.assertEqual(len(scans), 12)
        offsets = [round(datetime.fromisoformat(record["started_at"].replace("Z", "+00:00")).timestamp() - T0)
                   for record in scans]
        self.assertEqual(offsets, list(range(0, 180, 15)))
        self.assertTrue(all(record["status"] == "No vacancy" for record in scans))
        self.assertTrue(all("40 of 40 seats taken" in record["redacted_message"] for record in scans))
        task = self.task(key)
        self.assertEqual(task["observed_interval_seconds"], 15.0)
        self.assertEqual(task["last_success_at"], T0 + 165)
        self.assertEqual(task["next_scan_at"], T0 + 180)
        self.assertEqual((task["current_capacity"], task["current_enrolled"], task["state"]), (40, 40, "full"))
        # Each scan also left the full read in the record's stage for later inspection (A06).
        self.assertEqual(scans[0]["stages"][0]["capacity"], 40)

    def test_w02_failed_read_moves_last_attempt_but_not_last_success(self):
        key = self.watch()
        scheduler = self.scheduler()
        scheduler.tick()
        first_success = self.task(key)["last_success_at"]
        self.client.failing_pages.add(("TJKC", 0))
        self.clock.now += 15
        scheduler.tick()
        task = self.task(key)
        self.assertEqual(task["last_attempt_at"], T0 + 15)
        self.assertEqual(task["last_success_at"], first_success, "success changes only after a valid read")
        self.assertEqual(task["state"], "retry")
        self.assertIn("Synthetic page read failed", task["last_error"])
        self.assertEqual([record["status"] for record in sorted(self.scans(), key=lambda r: r["started_at"])],
                         ["No vacancy", "Failed"])

    def test_w03_status_envelope_fields_and_states(self):
        key = self.watch()
        scheduler = self.scheduler()
        self.run_for(scheduler, 16)
        automation = self.provider.automation
        automation.scheduler = scheduler
        scheduler.alive = lambda: True
        envelope = automation.watch_status((self.account, BATCH), now=self.clock.now)
        item = envelope["items"][0]
        self.assertEqual(item["task_id"], key)
        self.assertEqual(item["state"], "full")
        self.assertTrue(item["scheduler_alive"])
        self.assertEqual(item["configured_interval_seconds"], 15)
        self.assertEqual(item["observed_interval_seconds"], 15.0)
        self.assertEqual((item["current_capacity"], item["current_enrolled"]), (40, 40))
        for name in ("last_attempt_at", "last_success_at", "next_scan_at", "heartbeat_at"):
            self.assertIsNotNone(datetime.fromisoformat(item[name]).tzinfo, name)
        self.assertEqual(datetime.fromisoformat(item["next_scan_at"]).timestamp(), T0 + 30)
        # Without a scheduler the same rule reads as stopped, with a reason (W02).
        automation.scheduler = None
        stopped = automation.watch_status((self.account, BATCH), now=self.clock.now)["items"][0]
        self.assertEqual(stopped["state"], "stopped")
        self.assertIn("not running", stopped["blocked_reason"])
        # Through the Gateway the envelope validates against the contract and needs no network bootstrap.
        data = Gateway(self.router).call("watchlist.status", {}, active_account_id="acct-1")
        self.assertEqual(data["items"][0]["task_id"], key)

    def test_w04_dead_scheduler_is_restarted_and_reconciles_before_writing(self):
        self.watch(interval=3600)
        automation = self.provider.automation
        scope = (self.account, BATCH)
        automation._start(self.client, scope)
        first = automation.scheduler
        self.assertTrue(first.alive())
        first.stop_event.set()
        first.thread.join(timeout=5)
        self.assertEqual(automation.watch_status(scope)["items"][0]["state"], "stalled")
        # A pending write left by the dead thread must be reconciled, never replayed.
        op = self.provider.registration.writes.begin(scope, "add", "math101-b", "watch")
        automation._start(self.client, scope)
        self.assertIsNot(automation.scheduler, first)
        self.assertTrue(automation.scheduler.alive())
        self.assertEqual(automation.restarts, 1)
        record = self.store.get(self.account, BATCH, "journal", op)
        self.assertEqual(record["state"], "verified_not_applied")
        statuses = self.provider.activity_log.query(self.account, features=["watch"], keyword="stopped")["items"]
        self.assertTrue(any(item["operation"] == "status" for item in statuses))
        automation.stop()

    def test_w04_pending_write_blocks_a_vacancy_write(self):
        key = self.watch(OPEN)
        scheduler = self.scheduler()
        scheduler.write_guard = lambda: "A previous enrollment write is still being reconciled."
        scheduler.tick()
        self.assertEqual(self.task(key)["state"], "blocked")
        self.assertNotIn("math101-b", self.client.selected_ids(), "no write was sent")

    def test_w05_auth_loss_backoff_and_visible_reason(self):
        key = self.watch()

        def expired(*_args, **_kwargs):
            raise SelectionAuthRequired("signed out")
        self.client.list_courses = expired

        def reconnect():
            raise RuntimeError("network down")
        scheduler = self.scheduler(refresh_client=reconnect)
        scheduler.tick()
        task = self.task(key)
        self.assertEqual(task["state"], "auth_required")
        self.assertEqual(self.scans("Failed")[0]["redacted_message"], "Authorization required")
        self.assertGreater(scheduler.retry_after, self.clock.now)
        automation = self.provider.automation
        automation.scheduler = scheduler
        scheduler.alive = lambda: True
        item = automation.watch_status((self.account, BATCH), now=self.clock.now)["items"][0]
        self.assertEqual(item["state"], "backoff")
        self.assertIn("Reconnect failed", item["blocked_reason"])
        self.assertGreaterEqual(datetime.fromisoformat(item["next_scan_at"]).timestamp(), scheduler.retry_after)

    def test_w05_provider_lock_wait_delays_the_scan_and_says_why(self):
        self.watch()
        lock = threading.RLock()
        scheduler = self.scheduler(SerializedScheduler, lock=lock)
        scheduler.tick()
        self.clock.now += 15
        holder = threading.Thread(target=lambda: (lock.acquire(), time.sleep(0.4), lock.release()))
        holder.start()
        time.sleep(0.1)
        scheduler.tick()  # The lock is held: no scan, but the delay is remembered.
        self.assertIsNotNone(scheduler.lock_wait_since)
        holder.join()
        self.clock.now += 1
        scheduler.tick()
        latest = sorted(self.scans(), key=lambda record: record["started_at"])[-1]
        self.assertIn("provider lock", latest["redacted_message"])
        self.assertEqual(latest["retry_reason"], "provider lock held by another operation")

    def test_w05_round_change_pauses_every_rule(self):
        key = self.watch(OPEN)
        self.client.expected_batch = "SYN-OTHER"
        scheduler = self.scheduler()
        scheduler.tick()
        task = self.task(key)
        self.assertFalse(task["enabled"])
        self.assertEqual(task["state"], "paused")
        self.assertIn("round", task["blocked_reason"].casefold())

    def test_w06_fullness_normalization(self):
        cases = [({"isFull": "1"}, "full"), ({"isFull": 1}, "full"), ({"isFull": True}, "full"),
                 ({"isFull": "0", "classCapacity": "40", "numberOfSelected": "31"}, "open"),
                 ({"isFull": 0}, "open"), ({"isFull": False}, "open"),
                 ({"isFull": "0", "classCapacity": "40", "numberOfSelected": "40"}, "full"),
                 ({"classCapacity": "40", "numberOfSelected": "12"}, "open"),
                 ({"classCapacity": "40", "numberOfSelected": "40"}, "full"),
                 ({}, "unknown"), ({"isFull": "maybe"}, "unknown"), ({"classCapacity": "", "numberOfSelected": "3"},
                                                                    "unknown"),
                 ({"isFull": 2}, "unknown")]
        for section, expected in cases:
            with self.subTest(section=section):
                self.assertEqual(vacancy_state(section), expected)

    def test_w06_lost_vacancy_race_keeps_watching(self):
        key = self.watch(OPEN)
        self.client.section_outcomes["math101-b"] = ("reject", "The class is full")
        scheduler = self.scheduler()
        scheduler.tick()
        task = self.task(key)
        self.assertTrue(task["enabled"], "a lost race is not a terminal outcome")
        self.assertEqual(task["state"], "full")
        self.assertIn("taken before enrollment", task["last_error"])
        self.assertEqual(self.scans()[0]["status"], "Vacancy found")
        writes = self.provider.activity_log.query(self.account, features=["watch"], limit=200)["items"]
        write = next(item for item in writes if item["operation"] == "write" and item["record_id"].startswith("run-"))
        self.assertEqual(write["status"], "Rejected")
        self.assertEqual(self.client.writes, [("submit", "math101-b")], "one write, then watching resumes")

    def test_w06_vacancy_enrolls_once_and_verifies_exact_section(self):
        key = self.watch(OPEN)
        self.client.section_outcomes.clear()
        scheduler = self.scheduler()
        self.run_for(scheduler, 30)
        task = self.task(key)
        self.assertEqual((task["status"], task["state"], task["enabled"]), ("selected", "verified", False))
        self.assertIn("math101-b", self.client.selected_ids())
        self.assertEqual([write for write in self.client.writes if write[0] == "submit"], [("submit", "math101-b")])

    def test_w07_expiry_disables_the_rule_and_releases_keep_awake(self):
        key = self.watch(end_at=datetime.fromtimestamp(T0 + 20, timezone.utc).isoformat())
        scheduler = self.scheduler()
        scheduler.update_power()
        self.assertTrue(self.power.active, "an active rule holds keep-awake")
        self.run_for(scheduler, 25)
        scheduler.update_power()
        task = self.task(key)
        self.assertEqual((task["enabled"], task["state"]), (False, "expired"))
        self.assertFalse(self.power.active, "keep-awake is released after expiry")
        self.assertEqual(len(self.scans()), 2)


class ActivityLogTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "activity.sqlite"
        self.clock = Clock(datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc).timestamp())
        self.log = ActivityLog(self.path, clock=self.clock)
        seed_activity(self.log, "acct")

    def tearDown(self):
        self.folder.cleanup()

    def test_a04_default_fifty_with_stable_paging_over_123_records(self):
        first = self.log.query("acct")
        self.assertEqual((len(first["items"]), first["matching_total"]), (50, 123))
        seen, cursor, pages = [], None, 0
        while True:
            page = self.log.query("acct", cursor=cursor)
            if pages == 1:
                # A record arriving while paging must not shift or repeat older pages.
                self.log.append({"feature_id": "library", "account_key": "acct", "status": "Completed",
                                 "started": self.clock.now + 60})
            seen += [item["record_id"] for item in page["items"]]
            pages += 1
            cursor = page["next_cursor"]
            if cursor is None:
                break
        self.assertEqual(pages, 3)
        self.assertEqual(len(seen), 123)
        self.assertEqual(len(set(seen)), 123)
        stamps = [(item["started_at"], item["record_id"]) for item in self.log.query("acct", limit=200)["items"]]
        self.assertEqual(stamps, sorted(stamps, reverse=True))
        self.assertIsNotNone(first["earliest_retained_at"])

    def test_a03_predicates_apply_before_the_limit(self):
        fitness = self.log.query("acct", features=["fitness"], limit=5)
        self.assertEqual(fitness["matching_total"], 20)
        self.assertTrue(all(item["feature_id"] == "fitness" for item in fitness["items"]))
        both = self.log.query("acct", features=["fitness", "rooms"])
        self.assertEqual(both["matching_total"], 40)
        failed = self.log.query("acct", keyword="failed")
        self.assertEqual(failed["matching_total"], 11)
        everything = self.log.query("acct", limit=200)["items"]
        middle = sorted(everything, key=lambda item: item["started_at"])[60]["started_at"]
        newer = self.log.query("acct", from_at=middle)
        older = self.log.query("acct", to_at=middle)
        self.assertEqual(newer["matching_total"] + older["matching_total"], 123, "from inclusive, to exclusive")
        with self.assertRaises(ValueError):
            self.log.query("acct", from_at=middle, to_at=middle)
        with self.assertRaises(CursorError):
            self.log.query("acct", cursor="not-a-cursor")

    def test_a07_redaction_terminal_once_reopen_and_retention(self):
        stored = self.log.append({"record_id": "r1", "feature_id": "session", "account_key": "acct",
                                  "status": "Running", "message": "token=abc123 password: hunter2 cookie: SID=zz "
                                  "https://portal.example.test/x?ticket=ST-1 code=482913 id 2026123456789"})
        for secret in ("abc123", "hunter2", "SID=zz", "ST-1", "482913", "2026123456789"):
            self.assertNotIn(secret, stored["redacted_message"])
        self.assertEqual(self.log.query("acct", keyword="hunter2")["matching_total"], 0)
        self.log.append({"record_id": "r1", "feature_id": "session", "account_key": "acct", "status": "Completed"})
        self.log.append({"record_id": "r1", "feature_id": "session", "account_key": "acct", "status": "Failed"})
        self.assertEqual(self.log.detail("acct", "r1")["status"], "Completed", "a terminal outcome is written once")
        reopened = ActivityLog(self.path, clock=self.clock)
        self.assertEqual(reopened.count("acct"), 124)
        self.assertIsNone(reopened.detail("other", "r1"), "account scope applies to details")
        small = ActivityLog(None, clock=self.clock, retention_days=1, retention_records=5)
        for index in range(8):
            small.append({"feature_id": "rooms", "account_key": "a", "status": "Completed",
                          "started": self.clock.now - index * 3600})
        small.append({"feature_id": "rooms", "account_key": "a", "status": "Completed",
                      "started": self.clock.now - 3 * 86400})
        small.prune("a")
        self.assertEqual(small.count("a"), 5)

    def test_a06_parent_child_links_and_stages(self):
        self.log.append({"record_id": "run-1", "feature_id": "workflow", "operation": "run", "account_key": "acct",
                         "status": "Completed", "stages": [{"stage": "Submit", "message": "sent"}]})
        self.log.append({"record_id": "poll-1", "parent_id": "run-1", "feature_id": "workflow",
                         "operation": "read", "account_key": "acct", "status": "Completed"})
        detail = self.log.detail("acct", "run-1")
        self.assertEqual([child["record_id"] for child in detail["children"]], ["poll-1"])
        self.assertEqual(detail["stages"][0]["stage"], "Submit")

    def test_recorder_records_operations_outside_the_call_and_skips_polls(self):
        log = ActivityLog(None, clock=self.clock)
        recorder = OperationRecorder(log, lambda: "acct", clock=self.clock, secrets=lambda: ["s3cret"])
        recorder("library.layout", {"area_code": "A-W"}, lambda: {"ok": True, "data": {"seats": []}})
        recorder("facilities.book", {"service_id": 101, "date": "2026-11-12", "selections": [{}]},
                 lambda: {"ok": False, "error": {"code": "provider_error", "message_args": {
                     "message": "rejected for s3cret"}}})
        recorder("workflow.run_state", {"id": "x"}, lambda: {"ok": True, "data": {}})
        items = log.query("acct")["items"]
        self.assertEqual(len(items), 2)
        failed = next(item for item in items if item["status"] == "Failed")
        self.assertEqual(failed["feature_label"], "Facilities")
        self.assertNotIn("s3cret", failed["redacted_message"])
        self.assertEqual(next(item for item in items if item["status"] == "Completed")["target_label"], "Area A-W")


class ActivityProviderTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.router = FixtureRegistrationRouter(store=SelectionStore(Path(self.folder.name) / "s.sqlite"),
                                                power=RecordingPower())
        self.gateway = Gateway(self.router)

    def tearDown(self):
        if self.router.provider.automation:
            self.router.provider.automation.stop()
        self.folder.cleanup()

    def call(self, operation, params, account="acct-1"):
        return self.gateway.call(operation, params, active_account_id=account)

    def test_a02_sources_cover_features_and_reads_are_recorded_with_labels(self):
        sources = {item["id"] for item in self.call("activity.sources", {})["sources"]}
        for feature in ("watch", "workflow", "enrollment", "withdrawal", "session", "profile", "wallet", "facilities",
                        "library", "rooms", "fitness", "notices", "import_export", "catalog"):
            self.assertIn(feature, sources)
        self.call("fitness.report", {"year_num": "Y26"})
        self.call("rooms.campuses", {})
        latest = self.call("activity.records", {"limit": 2})["items"]
        self.assertEqual([item["feature_label"] for item in latest], ["Room finder", "Fitness"])
        self.assertEqual(latest[1]["target_label"], "Year Y26")
        detail = self.call("activity.detail", {"record_id": latest[1]["record_id"]})["record"]
        self.assertEqual(detail["provider_operation"], "fitness.report")

    def test_a01_manual_enrollment_run_has_stages_and_verification(self):
        self.call("catalog.list", {**default_query("catalog"), "category": "TJKC"})
        self.call("registration.submit", {"section_id": "ma210-1"})
        run = self.call("activity.records", {"features": ["enrollment"]})["items"][0]
        self.assertEqual(run["status"], "Completed")
        stages = [stage["stage"] for stage in self.call("activity.detail", {"record_id": run["record_id"]})[
            "record"]["stages"]]
        self.assertIn("Exact verification", stages)

    def test_a05_account_scope_and_invalid_inputs(self):
        self.call("profile.get", {})
        mine = self.call("activity.records", {})["matching_total"]
        self.assertGreater(mine, 123)
        self.assertEqual(self.call("activity.records", {}, account="acct-2")["matching_total"], 0,
                         "another account never sees this account's records")
        with self.assertRaises(ServiceError) as error:
            self.call("activity.records", {"cursor": "%%%"})
        self.assertEqual(error.exception.code, "invalid_cursor")
        with self.assertRaises(ServiceError) as error:
            self.call("activity.records", {"from_at": "2026-11-11T00:00:00Z", "to_at": "2026-11-10T00:00:00Z"})
        self.assertEqual(error.exception.code, "invalid_state")

    def test_a07_logs_stay_readable_while_the_provider_lock_is_held(self):
        provider = self.router.provider
        self.call("profile.get", {})
        provider.lock.acquire()
        try:
            started = time.perf_counter()
            result = []
            reader = threading.Thread(target=lambda: result.append(self.call("activity.records", {"limit": 5})))
            reader.start()
            reader.join(timeout=3)
            self.assertTrue(result, "the read did not wait for the provider lock")
            self.assertLess(time.perf_counter() - started, 2)
        finally:
            provider.lock.release()


if __name__ == "__main__":
    unittest.main()
