"""S13 registration workflow acceptance checks against the synthetic selection service.

The fixture catalog contains the prompt's example: MATH-101 sections A and B
(A is full and the synthetic service rejects it as full) and HIST-205 section
01. Scheduling tests drive `WorkflowService.tick` with a fake clock; the
in-app scheduler calls the same hook from its own loop.
"""

import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.selection import workflow as wf  # noqa: E402
from app.selection.store import SelectionStore  # noqa: E402
from app.selection.workflow_runner import classify  # noqa: E402
from desktop_ui.gateway import Gateway, ServiceError  # noqa: E402
from desktop_ui.views import default_query  # noqa: E402
from registration_contract import register_registration_extension  # noqa: E402
from registration_fixture import FixtureRegistrationRouter, RecordingPower  # noqa: E402

register_registration_extension()
CAMPUS = ZoneInfo("Asia/Shanghai")
BASE = datetime(2030, 9, 1, 9, 0, 0, tzinfo=CAMPUS)  # 01:00:00 UTC
BATCH = "SYN-R2"


class FakeClock:
    def __init__(self, stamp):
        self.now = stamp.timestamp()

    def __call__(self):
        return self.now


class WorkflowCase(unittest.TestCase):
    account = "acct-1"

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = SelectionStore(Path(self.folder.name) / "selection.sqlite")
        self.make_router()

    def make_router(self):
        if getattr(self, "router", None) is not None and self.router.provider.automation:
            self.router.provider.automation.stop()
        self.power = RecordingPower()
        self.router = FixtureRegistrationRouter(store=self.store, power=self.power)
        self.router.provider.registration.poll_interval = 0
        self.gateway = Gateway(self.router)
        self.service = self.router.provider.workflows
        self.clock = FakeClock(BASE - timedelta(hours=1))
        self.service.clock = self.service.runner.clock = self.clock
        self.service.runner.sleep = lambda _seconds: None

    def tearDown(self):
        if self.router.provider.automation:
            self.router.provider.automation.stop()
        self.folder.cleanup()

    def call(self, operation, params, account=None):
        return self.gateway.call(operation, params, active_account_id=account or self.account)

    @property
    def client(self):
        return self.router.client(self.account)

    def load_catalog(self, account=None):
        self.call("catalog.list", {**default_query("catalog"), "category": "TJKC"}, account)

    def pool(self, *sections, account=None):
        self.load_catalog(account)
        for section in sections:
            self.call("pool.add", {"section_id": section}, account)
        rows = self.call("pool.list", {"keyword": "", "cursor": None, "limit": 100}, account)["items"]
        return {row["id"]: row for row in rows}

    def example(self, *, start=BASE, deadline_minutes=30, name="Example"):
        """The prompt's example graph, built with the same graph operations the canvas uses."""
        rows = self.pool("math101-a", "math101-b", "hist205-01")
        workflow_id = self.call("workflow.create", {"name": name})["id"]
        graph = self.call("workflow.get", {"id": workflow_id})["workflow"]
        begin = graph["nodes"][0]
        begin.update(start_at=start.isoformat(), deadline=(start + timedelta(minutes=deadline_minutes)).isoformat())
        graph["nodes"] += [
            {"id": "a", "type": "try", "section": rows["math101-a"]["section_data"], "x": 270, "y": 0},
            {"id": "b", "type": "try", "section": rows["math101-b"]["section_data"], "x": 270, "y": 330},
            {"id": "h", "type": "try", "section": rows["hist205-01"]["section_data"], "x": 560, "y": 0},
            {"id": "done", "type": "end", "kind": "completed", "x": 850, "y": 0},
            {"id": "exhausted", "type": "end", "kind": "exhausted", "x": 560, "y": 330},
            {"id": "review", "type": "end", "kind": "review", "label": "Review schedule", "x": 560, "y": 500},
        ]
        for source, port, target in ((begin["id"], "next", "a"), ("a", "verified", "h"), ("a", "full", "b"),
                                     ("a", "conflict", "review"), ("b", "verified", "h"), ("b", "full", "exhausted"),
                                     ("h", "verified", "done")):
            graph = wf.connect(graph, source, port, target)
        self.save(workflow_id, graph)
        return workflow_id

    def save(self, workflow_id, graph):
        current = self.call("workflow.get", {"id": workflow_id})["workflow"]
        self.call("workflow.save", {"id": workflow_id, "revision": current["revision"],
                                    "graph": {"id": workflow_id, "nodes": graph["nodes"], "edges": graph["edges"]}})
        return self.call("workflow.get", {"id": workflow_id})

    def arm(self, workflow_id):
        revision = self.call("workflow.get", {"id": workflow_id})["workflow"]["revision"]
        return self.call("workflow.arm", {"id": workflow_id, "revision": revision})

    def tick(self, at):
        self.clock.now = at.timestamp() if isinstance(at, datetime) else at
        self.service.tick(self.clock.now, BATCH, self.client)

    def run_state(self, workflow_id):
        return self.call("workflow.run_state", {"id": workflow_id})["run"]

    def submitted(self):
        return [class_id for kind, class_id in self.client.writes if kind == "submit"]


class PoolTests(WorkflowCase):
    def test_pool_before_open_is_local_and_deduplicated(self):
        self.client.can_select = "0"
        rows = self.pool("math101-a", "math101-a", "hist205-01")
        self.assertEqual(set(rows), {"math101-a", "hist205-01"})
        self.assertEqual(self.client.writes, [])
        row = rows["math101-a"]
        self.assertEqual((row["code"], row["section"], row["teacher"]), ("MATH-101", "A", "Morgan Hale"))
        self.assertEqual(row["batch"], BATCH)
        self.assertTrue(row["state"].startswith("Full"))
        self.assertIn("40 of 40", row["seats"])
        self.assertTrue(row["observed_at"])

    def test_pool_is_per_account(self):
        self.pool("math101-a")
        other = self.pool(account="acct-2")
        self.assertEqual(other, {})

    def test_round_change_marks_entries_and_blocks_arming(self):
        workflow_id = self.example()
        self.client.batch = dict(self.client.batch)
        for entry in self.store.list(f"fixture-{self.account}", "~all-rounds", "pool"):
            entry["data"]["batch"] = "OLD-ROUND"
            self.store.put(f"fixture-{self.account}", "~all-rounds", "pool", entry["key"], entry["data"])
        rows = self.call("pool.list", {"keyword": "", "cursor": None, "limit": 100})["items"]
        self.assertTrue(all(row["state"] == "Other round" and not row["usable"] for row in rows))
        graph = self.call("workflow.get", {"id": workflow_id})["workflow"]
        for node in graph["nodes"]:
            if node["type"] == "try":
                node["section"]["batch"] = "OLD-ROUND"
        document = self.save(workflow_id, graph)
        self.assertTrue(any("saved in round OLD-ROUND" in issue["message"] for issue in document["diagnostics"]))
        with self.assertRaises(ServiceError) as raised:
            self.arm(workflow_id)
        self.assertEqual(raised.exception.message_key, "error.workflow_invalid")


class EditorDataTests(WorkflowCase):
    def test_two_workflows_create_rename_switch_save_and_reopen(self):
        first = self.example(name="Morning")
        second = self.call("workflow.create", {"name": "Fallback plan"})["id"]
        self.call("workflow.rename", {"id": second, "name": "Evening"})
        graph = self.call("workflow.get", {"id": first})["workflow"]
        graph["nodes"][1]["x"] = 333
        self.save(first, graph)
        self.make_router()  # Restart: a new provider over the same store.
        names = {row["name"]: row for row in self.call("workflow.list", {})["items"]}
        self.assertEqual(set(names), {"Morning", "Evening"})
        reopened = self.call("workflow.get", {"id": first})["workflow"]
        self.assertEqual(reopened["nodes"][1]["x"], 333)
        self.assertEqual(len(reopened["edges"]), 7)
        self.assertEqual(reopened["account"], f"fixture-{self.account}")
        self.assertEqual((reopened["term"], reopened["batch"]), ("2030-2031-1", BATCH))
        self.assertGreaterEqual(reopened["revision"], 3)

    def test_existing_queue_migrates_to_unarmed_workflow(self):
        self.load_catalog()
        account = f"fixture-{self.account}"
        candidates = [{"class_id": "math101-b", "category": "TJKC", "course_number": "MATH-101",
                       "course_name": "Calculus I", "credit": "4", "priority": 2},
                      {"class_id": "math101-a", "category": "TJKC", "course_number": "MATH-101",
                       "course_name": "Calculus I", "credit": "4", "priority": 1},
                      {"class_id": "hist205-01", "category": "TJKC", "course_number": "HIST-205",
                       "course_name": "Modern world history", "credit": "2", "priority": 3}]
        self.store.put(account, BATCH, "rush", "campus-desk", {
            "enabled": True, "candidates": candidates, "start_at": BASE.isoformat(), "end_at": None,
            "prevent_sleep": True, "status": "armed", "policy": {}})
        rows = self.call("workflow.list", {})["items"]
        migrated = [row for row in rows if row["migrated"]]
        self.assertEqual(len(migrated), 1)
        self.assertEqual(migrated[0]["state_id"], "draft")
        graph = self.call("workflow.get", {"id": migrated[0]["id"]})["workflow"]
        order = [node["section"]["class_id"] for node in sorted(
            (node for node in graph["nodes"] if node["type"] == "try"), key=lambda node: (node["x"], node["y"]))]
        self.assertEqual(order, ["math101-a", "math101-b", "hist205-01"])
        self.assertEqual(len(self.call("workflow.list", {})["items"]), 1)  # Migrated once only.

    def test_validation_catches_ports_branches_sections_and_cycles(self):
        workflow_id = self.example()
        graph = self.call("workflow.get", {"id": workflow_id})["workflow"]
        broken = dict(graph, edges=graph["edges"] + [{"id": "bad", "source": "done", "source_port": "next",
                                                      "target": "a", "target_port": "in"}])
        messages = [issue["message"] for issue in wf.validate(broken)]
        self.assertTrue(any("has no output named next" in message for message in messages))
        missing = wf.disconnect(graph, "h", "verified")
        self.assertTrue(any(issue["node"] == "h" and issue["port"] == "verified"
                            for issue in wf.blocking(wf.validate(missing))))
        empty = dict(graph, nodes=[dict(node, section=None) if node["id"] == "b" else node
                                   for node in graph["nodes"]])
        self.assertTrue(any(issue["node"] == "b" and "exact teaching section" in issue["message"]
                            for issue in wf.blocking(wf.validate(empty))))
        cycle = wf.connect(graph, "b", "conflict", "a")
        self.assertTrue(any("loop" in issue["message"] for issue in wf.validate(cycle)))
        with self.assertRaises(wf.WorkflowError):
            wf.connect(graph, "a", "verified", "a")
        self.save(workflow_id, cycle)
        with self.assertRaises(ServiceError):
            self.arm(workflow_id)

    def test_plan_is_deterministic_and_readable(self):
        workflow_id = self.example()
        graph = self.call("workflow.get", {"id": workflow_id})["workflow"]
        first, second = wf.compile_plan(graph), wf.compile_plan(graph)
        self.assertEqual(first, second)
        self.assertEqual(first["start_at"], "2030-09-01T01:00:00+00:00")
        lines = wf.preview(first, ZoneInfo("Asia/Tokyo"))
        self.assertEqual(lines[0], "Starts 2030-09-01 09:00:00 Asia/Shanghai (2030-09-01 10:00:00 on this device)")
        self.assertIn("Normal order: Try MATH-101 Calculus I / Section A → Try HIST-205 Modern world history / "
                      "Section 01 → End: completed", lines)
        self.assertTrue(any("Full → Try MATH-101 Calculus I / Section B" in line for line in lines))


class SchedulingTests(WorkflowCase):
    def test_campus_time_second_precision_on_a_device_in_another_zone(self):
        os.environ["TZ"] = "America/New_York"
        if hasattr(time, "tzset"):
            time.tzset()
        try:
            workflow_id = self.example(start=BASE.replace(second=7))
            self.arm(workflow_id)  # Armed an hour early, before the round opens.
            self.tick(BASE.replace(second=6))
            self.assertEqual(self.run_state(workflow_id)["state"], "armed")
            self.assertEqual(self.submitted(), [])
            self.tick(BASE.replace(second=7))
            self.assertEqual(self.run_state(workflow_id)["state"], "completed")
        finally:
            os.environ.pop("TZ", None)
            if hasattr(time, "tzset"):
                time.tzset()

    def test_closed_round_waits_and_deadline_expires(self):
        workflow_id = self.example(deadline_minutes=1)
        self.arm(workflow_id)
        self.client.can_select = "0"
        self.tick(BASE + timedelta(seconds=1))
        self.assertEqual(self.run_state(workflow_id)["state"], "waiting")
        self.tick(BASE + timedelta(minutes=2))
        self.assertEqual(self.run_state(workflow_id)["state"], "expired")
        self.assertEqual(self.submitted(), [])

    def test_changed_round_pauses(self):
        workflow_id = self.example()
        self.arm(workflow_id)
        self.client.batch = dict(self.client.batch, code="SYN-R3")
        original = self.client.bootstrap
        self.client.bootstrap = lambda: (original(), self.client.batch.update(code="SYN-R3"))[0]
        self.tick(BASE + timedelta(seconds=1))
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "paused")
        self.assertIn("round changed", run["reason"])
        self.assertEqual(self.submitted(), [])

    def test_missed_start_requires_a_late_start_decision(self):
        workflow_id = self.example()
        self.arm(workflow_id)
        self.tick(BASE + timedelta(minutes=5))
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "missed")
        self.assertIn("missed by 300 seconds", run["reason"])
        self.assertEqual(self.submitted(), [])
        self.call("workflow.start_late", {"id": workflow_id})
        self.tick(BASE + timedelta(minutes=5, seconds=1))
        self.assertEqual(self.run_state(workflow_id)["state"], "completed")

    def test_keep_awake_lead_window_and_release(self):
        workflow_id = self.example()
        self.arm(workflow_id)
        self.assertFalse(self.service.keep_awake((BASE - timedelta(minutes=20)).timestamp(), BATCH))
        self.assertTrue(self.service.keep_awake((BASE - timedelta(minutes=5)).timestamp(), BATCH))
        self.call("workflow.disarm", {"id": workflow_id})
        self.assertFalse(self.service.keep_awake((BASE - timedelta(minutes=5)).timestamp(), BATCH))
        self.arm(workflow_id)
        self.tick(BASE)
        self.assertEqual(self.run_state(workflow_id)["state"], "completed")
        self.assertFalse(self.service.keep_awake(BASE.timestamp() + 5, BATCH))
        scheduler = self.router.provider.automation.scheduler
        scheduler.stop()
        self.assertFalse(self.power.active)

    def test_scheduler_hook_requests_keep_awake_inside_the_window(self):
        workflow_id = self.example()
        self.arm(workflow_id)
        scheduler = self.router.provider.automation.scheduler
        scheduler.stop()
        scheduler.stop_event.clear()
        self.assertTrue(scheduler.eligible_for_keep_awake((BASE - timedelta(minutes=1)).timestamp()))
        self.call("workflow.disarm", {"id": workflow_id})
        self.assertFalse(scheduler.eligible_for_keep_awake((BASE - timedelta(minutes=1)).timestamp()))


class ExecutionTests(WorkflowCase):
    def run_example(self, **outcomes):
        self.client.section_outcomes.clear()
        self.client.section_outcomes.update(outcomes)
        workflow_id = self.example()
        self.arm(workflow_id)
        self.tick(BASE)
        return workflow_id, self.run_state(workflow_id)

    def test_full_first_section_takes_the_fallback_and_verifies_the_exact_id(self):
        workflow_id, run = self.run_example(**{"math101-a": ("reject", "This section is full.")})
        self.assertEqual(run["state"], "completed")
        self.assertEqual(run["path"][1:], ["a", "b", "h", "done"])
        self.assertEqual(run["nodes"]["a"]["outcome"], "full")
        self.assertEqual(run["nodes"]["b"]["state"], "verified")
        self.assertIn("math101-b", self.client.selected_ids())
        self.assertNotIn("math101-a", self.client.selected_ids())
        self.assertEqual(self.submitted(), ["math101-a", "math101-b", "hist205-01"])
        self.assertEqual(self.client.max_in_flight, 1)
        for node in ("b", "h"):
            timings = run["nodes"][node]
            self.assertIsNotNone(timings["submit_ms"])
            self.assertIsNotNone(timings["poll_ms"])
            self.assertIsNotNone(timings["verify_ms"])
            self.assertIsNotNone(timings["total_ms"])
        self.assertIn(["a", "full", "b"], run["edges"])
        activity = self.call("activity.list", {"keyword": "", "cursor": None, "limit": 100})["items"]
        self.assertTrue(any(row["section_id"] == "math101-b" and row["stage"] == "Exact verification"
                            for row in activity))

    def test_verified_first_section_skips_the_alternative(self):
        _workflow_id, run = self.run_example()
        self.assertEqual(run["path"][1:], ["a", "h", "done"])
        self.assertEqual(run["nodes"]["b"]["state"], "skipped")
        self.assertEqual(self.submitted(), ["math101-a", "hist205-01"])

    def test_conflict_follows_its_configured_edge(self):
        _workflow_id, run = self.run_example(**{"math101-a": ("reject", "Time conflict with another course.")})
        self.assertEqual(run["state"], "review")
        self.assertEqual(run["path"][-1], "review")
        self.assertEqual(self.submitted(), ["math101-a"])

    def test_unconnected_credit_rejection_pauses_for_review(self):
        _workflow_id, run = self.run_example(**{"math101-a": ("reject", "Credit limit reached.")})
        self.assertEqual(run["state"], "paused")
        self.assertEqual(run["nodes"]["a"]["outcome"], "credit")
        self.assertEqual(self.submitted(), ["math101-a"])

    def test_busy_waits_reconciles_and_retries_once(self):
        _workflow_id, run = self.run_example(**{"math101-a": ["busy", "accept"]})
        self.assertEqual(run["state"], "completed")
        self.assertEqual(run["path"][1:], ["a", "h", "done"])
        self.assertEqual(self.submitted(), ["math101-a", "math101-a", "hist205-01"])
        self.assertEqual(self.client.max_in_flight, 1)

    def test_uncertain_result_pauses_and_records_without_later_writes(self):
        workflow_id, run = self.run_example(**{"math101-a": "timeout_after"})
        self.assertEqual(run["state"], "paused")
        self.assertEqual(run["nodes"]["a"]["state"], "uncertain")
        self.assertTrue(run["nodes"]["a"]["op_id"] is None or run["nodes"]["a"]["op_id"])
        self.assertEqual(self.submitted(), ["math101-a"])
        # Resume reconciles first: the accepted request is verified, not resent.
        self.client.student_status()
        self.client.student_status()
        self.call("workflow.resume", {"id": workflow_id})
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "completed")
        self.assertEqual(self.submitted(), ["math101-a", "hist205-01"])

    def test_session_loss_pauses(self):
        self.client.section_outcomes.clear()
        workflow_id = self.example()
        self.arm(workflow_id)
        original = self.client.submit

        def expire(item):
            self.client.authorized = False
            return original(item)

        self.client.submit = expire
        original_bootstrap = self.client.bootstrap
        self.client.bootstrap = lambda: (setattr(self.client, "authorized", True), original_bootstrap())[1]
        self.tick(BASE)
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "paused")
        self.assertIn("Authorization", run["reason"])
        self.assertEqual(self.client.writes, [])

    def test_stop_blocks_new_submissions_but_verifies_the_one_in_flight(self):
        self.client.section_outcomes.clear()
        workflow_id = self.example()
        self.arm(workflow_id)
        self.client.submit_delay = 0.3
        self.client.sleep = time.sleep
        worker = threading.Thread(target=self.tick, args=(BASE,))
        worker.start()
        for _ in range(200):
            if self.client.in_flight:
                break
            time.sleep(0.01)
        live = self.run_state(workflow_id)  # Served without the provider lock while the request is running.
        self.assertEqual(live["active"], "a")
        self.assertEqual(live["nodes"]["a"]["state"], "submitted")
        self.call("workflow.stop", {"id": workflow_id})
        worker.join(5)
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "canceled")
        self.assertEqual(run["nodes"]["a"]["state"], "verified")
        self.assertEqual(run["nodes"]["h"]["state"], "canceled")
        self.assertEqual(self.submitted(), ["math101-a"])

    def test_restart_recovers_without_resending(self):
        self.client.section_outcomes.clear()
        workflow_id = self.example()
        self.arm(workflow_id)
        # Simulate a crash right after the request for A was accepted.
        run = self.service.runner.get(self.call("workflow.get", {"id": workflow_id})["workflow"]["run_id"])
        run.update(state="running", active=run["plan"]["order"][1])
        run["nodes"]["a"]["state"] = "submitted"
        self.service.runner.save(run)
        graph = self.store.get(f"fixture-{self.account}", "~all-rounds", "workflow", workflow_id)
        graph["state"] = "running"
        self.store.put(f"fixture-{self.account}", "~all-rounds", "workflow", workflow_id, graph)
        self.client.pending = ("add", "math101-a")
        self.client.polls_before_done = 0
        clients = self.router.clients
        self.make_router()
        self.router.clients.update(clients)
        self.load_catalog()
        self.tick(BASE + timedelta(seconds=2))
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "paused")
        self.assertEqual(run["nodes"]["a"]["state"], "verified")
        self.assertEqual(self.client.writes, [])
        self.call("workflow.resume", {"id": workflow_id})
        self.assertEqual(self.run_state(workflow_id)["state"], "completed")
        self.assertEqual(self.submitted(), ["hist205-01"])

    def test_test_enrollment_accepts_a_pool_section(self):
        self.client.section_outcomes.clear()
        self.pool("math101-b")
        result = self.call("queue.test_enrollment", {"section_id": "math101-b", "confirm_section_id": "math101-b",
                                                     "acknowledged": True})
        self.assertEqual(result["message_key"], "result.registration_verified")
        self.assertEqual(self.submitted(), ["math101-b"])

    def test_dry_run_never_writes(self):
        workflow_id = self.example()
        observed = self.call("workflow.dry_run", {"id": workflow_id})["run"]
        self.assertEqual(observed["path"][1:], ["a", "b", "h", "done"])  # A was last observed full.
        confirmed = self.call("workflow.dry_run", {"id": workflow_id, "simulate": {"a": "verified"}})["run"]
        self.assertEqual(confirmed["path"][1:], ["a", "h", "done"])
        self.assertEqual(self.client.writes, [])
        self.assertTrue(observed["dry_run"])

    def test_classifier_uses_native_constants_and_fixture_phrases(self):
        self.assertEqual(classify("\u8bfe\u5bb9\u91cf\u5df2\u6ee1"), "full")
        self.assertEqual(classify("\u65f6\u95f4\u51b2\u7a81"), "conflict")
        self.assertEqual(classify("\u5b66\u5206\u8d85\u9650"), "credit")
        self.assertEqual(classify("\u4e0a\u6b21\u63d0\u4ea4\u7684\u9009\u8bfe\u8fd8\u6ca1\u6709\u5904\u7406\u5b8c"),
                         "busy")
        self.assertEqual(classify("Something else"), "rejected")


class ExampleUtcTests(unittest.TestCase):
    def test_campus_input_is_stored_as_a_utc_instant(self):
        self.assertEqual(wf.utc_iso("2030-09-01T09:00:07"), "2030-09-01T01:00:07+00:00")
        self.assertEqual(wf.utc_iso("2030-09-01T09:00:07+08:00"),
                         datetime(2030, 9, 1, 1, 0, 7, tzinfo=timezone.utc).isoformat())


if __name__ == "__main__":
    unittest.main()
