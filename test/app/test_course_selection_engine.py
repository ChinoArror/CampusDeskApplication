import tempfile
import unittest
from pathlib import Path

from app.selection.client import build_query_setting, filter_by_credit
from app.selection.executor import SelectionExecutor
from app.selection.store import SelectionStore
from app.selection.rules import run_groups
from app.selection.power import SleepInhibitor
from app.selection.scheduler import SelectionScheduler
from app.selection.client import SelectionAuthRequired
from app.selection.meetings import parse_meetings


class SelectionCoreTest(unittest.TestCase):
    def test_query_setting_and_full_credit_filter(self):
        query = build_query_setting(
            student_code="s", batch_code="b", campus="1", category="FAWKC",
            keyword='\u8ba1\u7b97\u673a', filters={"nature": "01", "department": "X"}, page=2,
        )
        self.assertIn("KCXZ:01", query["querySetting"])
        self.assertIn("ZXYX:X", query["querySetting"])
        self.assertIn('"pageNumber":"2"', query["querySetting"])
        rows = [{"credit": "1.5"}, {"credit": "2"}, {"credit": "3"}]
        self.assertEqual(filter_by_credit(rows, 2, 2), [rows[1]])

    def test_store_separates_batches_and_accounts(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SelectionStore(Path(directory) / "selection.db")
            store.put("a", "batch1", "favorite", "class1", {"name": "A"})
            self.assertEqual(store.get("a", "batch1", "favorite", "class1"), {"name": "A"})
            self.assertEqual(store.list("a", "batch2", "favorite"), [])
            self.assertEqual(store.list("b", "batch1", "favorite"), [])

    def test_portable_plan_bundle_disables_automatic_tasks(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SelectionStore(Path(directory) / "selection.db")
            store.put("a", "batch", "plan", "course", {"course_name": '\u8bfe\u7a0b\u7532'})
            store.put("a", "batch", "rush", "task", {"enabled": True, "status": "running",
                       "error": "private runtime message", "groups": []})
            store.put("a", "batch", "operation", "log", {"message": "not portable"})
            bundle = store.export_bundle("a", "batch")
            self.assertNotIn("operation", {entry["kind"] for entry in bundle["entries"]})
            self.assertNotIn("private runtime message", str(bundle))
            self.assertEqual(store.import_bundle("b", "batch", bundle), 2)
            self.assertFalse(store.get("b", "batch", "rush", "task")["enabled"])
            with self.assertRaises(ValueError):
                store.import_bundle("b", "other-batch", bundle)

    def test_executor_waits_for_exact_class_before_next(self):
        class FakeClient:
            def __init__(self):
                self.selected = set()
                self.pending = None
                self.status_calls = 0

            def submit(self, item):
                self.pending = item["class_id"]
                self.status_calls = 0
                return {"code": "1", "msg": '\u6dfb\u52a0\u9009\u8bfe\u5fd7\u613f\u6210\u529f'}

            def student_status(self):
                self.status_calls += 1
                if self.status_calls == 1:
                    return {"code": "0", "msg": "query..."}
                self.selected.add(self.pending)
                return {"code": "1", "msg": None}

            def selected_ids(self):
                return self.selected.copy()

        client = FakeClient()
        events = []
        executor = SelectionExecutor(client, poll_interval=0, sleep=lambda _: None, progress=events.append)
        result = executor.run([{"class_id": "A"}, {"class_id": "B"}])
        self.assertEqual([step["result"] for step in result["steps"]], ["selected", "selected"])
        self.assertEqual(client.selected, {"A", "B"})
        self.assertTrue(all("elapsed_ms" in event for event in events))

    def test_verify_network_error_after_submit_is_uncertain_and_stops_queue(self):
        class Client:
            number = "s"
            def __init__(self):
                self.reads = 0
                self.submits = []
            def selected_ids(self):
                self.reads += 1
                if self.reads > 1:
                    raise RuntimeError('\u6838\u9a8c\u8fde\u63a5\u4e2d\u65ad')
                return set()
            def submit(self, item):
                self.submits.append(item["class_id"])
                return {"code": "1", "msg": '\u5df2\u63a5\u6536'}
            def student_status(self):
                return {"code": "1", "msg": '\u5904\u7406\u5b8c\u6210'}
        client = Client()
        executor = SelectionExecutor(client, sleep=lambda _: None)
        result = run_groups(executor, [{"targets": [{"class_id": "A"}]},
                                       {"targets": [{"class_id": "B"}]}])
        self.assertEqual(client.submits, ["A"])
        self.assertEqual(result[0]["attempts"][0]["result"], "uncertain")

    def test_fallback_group_tries_second_teacher_after_full(self):
        class FakeExecutor:
            def __init__(self):
                self.calls = []

            def run(self, items):
                self.calls.append(items[0]["class_id"])
                return {"steps": [{"class_id": items[0]["class_id"],
                                    "result": "rejected" if len(self.calls) == 1 else "selected",
                                    "message": '\u8bfe\u5bb9\u91cf\u5df2\u6ee1' if len(self.calls) == 1 else ""}]}

        executor = FakeExecutor()
        output = run_groups(executor, [{"targets": [{"class_id": "A1"}, {"class_id": "A2"}]}])
        self.assertEqual(executor.calls, ["A1", "A2"])
        self.assertEqual(output[0]["selected_class_id"], "A2")

    def test_sleep_inhibition_released_after_error(self):
        calls = []
        with self.assertRaises(ValueError):
            with SleepInhibitor(enabled=True, apply=calls.append):
                raise ValueError("stop")
        self.assertEqual(calls, [True, False])

    def test_watch_uses_custom_interval_and_stops_after_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SelectionStore(Path(directory) / "selection.db")
            store.put("a", "b", "watch", "w", {"enabled": True, "interval_seconds": 7,
                     "targets": [{"category": "FAWKC", "course_number": "A", "class_id": "C"}]})

            class Client:
                def __init__(self):
                    self.calls = 0
                    self.batch = {"canSelect": "1"}

                def bootstrap(self):
                    return {}

                def list_courses(self, category, *, keyword):
                    self.calls += 1
                    return [{"courseNumber": "A", "tcList": [{"teachingClassID": "C", "isFull": "0"}]}], 1

            class Executor:
                def run(self, items):
                    return {"steps": [{"class_id": items[0]["class_id"], "result": "selected"}]}

            client = Client()
            scheduler = SelectionScheduler(store, "a", "b", client, Executor())
            scheduler.tick(now=100)
            scheduler.tick(now=103)
            self.assertEqual(client.calls, 1)
            self.assertFalse(store.get("a", "b", "watch", "w")["enabled"])

    def test_withdraw_uses_exact_class_verification(self):
        class Client:
            number = "s"
            def __init__(self):
                self.calls = 0
                self.reads = 0
            def delete(self, class_id):
                return {"code": "1", "msg": '\u5220\u9664\u9009\u8bfe\u5fd7\u613f\u6210\u529f'}
            def student_status(self):
                self.calls += 1
                return {"code": "1", "msg": None}
            def selected_ids(self):
                self.reads += 1
                return {"C"} if self.reads == 1 else set()
        result = SelectionExecutor(Client(), poll_interval=0, sleep=lambda _: None).withdraw("C")
        self.assertEqual(result["result"], "withdrawn")
        self.assertTrue(any(step["phase"] == "verify" for step in result["stages"]))

    def test_auth_rejection_before_acceptance_can_pause_rush(self):
        class Client:
            number = "s"
            def selected_ids(self):
                return set()
            def submit(self, _):
                raise SelectionAuthRequired("expired")
        executor = SelectionExecutor(Client())
        with self.assertRaises(SelectionAuthRequired):
            run_groups(executor, [{"targets": [{"class_id": "C"}]}])

    def test_background_session_check_retries_with_backoff(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SelectionStore(Path(directory) / "selection.db")
            class Client:
                def student_status(self):
                    raise SelectionAuthRequired("kicked")
            refreshes = []
            def refresh():
                refreshes.append(True)
                raise RuntimeError("MFA needed")
            scheduler = SelectionScheduler(store, "a", "b", Client(), None,
                                           refresh_client=refresh,
                                           health_enabled=lambda: True)
            scheduler.tick(now=100)
            scheduler.tick(now=101)
            self.assertEqual(len(refreshes), 1)
            self.assertGreaterEqual(scheduler.retry_after, 115)

    def test_busy_retry_waits_for_student_status(self):
        class FakeClient:
            def __init__(self):
                self.polls = 0
            def student_status(self):
                self.polls += 1
                return {"code": "0" if self.polls == 1 else "1"}
            def selected_ids(self):
                return set()
        class FakeExecutor:
            def __init__(self):
                self.client = FakeClient()
                self.calls = 0
            def run(self, items):
                self.calls += 1
                return {"steps": [{"class_id": "C", "result": "rejected" if self.calls == 1 else "selected",
                                   "message": '\u4e0a\u6b21\u63d0\u4ea4\u7684\u9009\u8bfe\u8fd8\u6ca1\u6709\u5904\u7406\u5b8c\uff0c\u8bf7\u7a0d\u5019' if self.calls == 1 else ""}]}
        executor = FakeExecutor()
        run_groups(executor, [{"targets": [{"class_id": "C"}]}], sleep=lambda _: None)
        self.assertEqual(executor.calls, 2)
        self.assertGreaterEqual(executor.client.polls, 2)

    def test_busy_retry_uncertain_stops_before_next_target(self):
        class Client:
            def student_status(self):
                return {"code": "1"}
            def selected_ids(self):
                return set()
        class Executor:
            client = Client()
            def __init__(self):
                self.calls = []
            def run(self, items):
                self.calls.append(items[0]["class_id"])
                if len(self.calls) == 1:
                    step = {"result": "rejected", "message": '\u4e0a\u6b21\u63d0\u4ea4\u7684\u9009\u8bfe\u8fd8\u6ca1\u6709\u5904\u7406\u5b8c'}
                else:
                    step = {"result": "uncertain", "message": '\u7f51\u7edc\u8d85\u65f6'}
                return {"steps": [{"class_id": items[0]["class_id"], **step}]}
        executor = Executor()
        groups = [{"targets": [{"class_id": "A"}, {"class_id": "A2"}]},
                  {"targets": [{"class_id": "B"}]}]
        result = run_groups(executor, groups, sleep=lambda _: None)
        self.assertEqual(executor.calls, ["A", "A"])
        self.assertEqual(result[0]["attempts"][-1]["result"], "uncertain")

    def test_crashed_running_rush_requires_review_even_after_start_window(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SelectionStore(Path(directory) / "selection.db")
            store.put("a", "b", "rush", "r", {"enabled": True, "status": "running",
                     "start_at": 100, "groups": [{"targets": [{"class_id": "C"}]}]})
            scheduler = SelectionScheduler(store, "a", "b", None, None)
            scheduler.tick(now=200)
            self.assertEqual(store.get("a", "b", "rush", "r")["status"], "needs_review")

    def test_rules_stop_after_configured_success_count(self):
        class FakeExecutor:
            def __init__(self):
                self.calls = []
            def run(self, items):
                self.calls.append(items[0]["class_id"])
                return {"steps": [{"result": "selected", "class_id": self.calls[-1]}]}
        executor = FakeExecutor()
        result = run_groups(executor, [{"targets": [{"class_id": "A"}]},
                                       {"targets": [{"class_id": "B"}]}], policy={"max_success": 1})
        self.assertEqual(executor.calls, ["A"])
        self.assertEqual(len(result), 1)

    def test_rules_respect_total_credit_cap_before_next_group(self):
        class Client:
            def selected_rows(self):
                return [{"credit": "8"}]
        class Executor:
            client = Client()
            def run(self, _):
                raise AssertionError("credit cap should stop before submission")
        events = []
        result = run_groups(Executor(), [{"targets": [{"class_id": "A"}]}],
                            policy={"max_total_credits": 8}, progress=events.append)
        self.assertEqual(result, [])
        self.assertEqual(events[0]["phase"], "credit_limit_reached")

    def test_meeting_parser_keeps_week_and_period_ranges(self):
        meetings = parse_meetings('9-16\u5468 \u661f\u671f\u4e8c 7-8\u8282 \u4e1c2-402\uff1b10-12\u5468 \u661f\u671f\u4e94 9-10\u8282 \u4e3b\u697c')
        self.assertEqual([(x["first_week"], x["last_week"], x["weekday"], x["first_period"], x["last_period"])
                          for x in meetings], [(9, 16, 2, 7, 8), (10, 12, 5, 9, 10)])

    def test_missed_rush_start_does_not_submit_after_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SelectionStore(Path(directory) / "selection.db")
            store.put("a", "b", "rush", "r", {"enabled": True, "status": "draft",
                     "start_at": 100, "groups": [{"targets": [{"class_id": "C"}]}]})
            class Executor:
                def run(self, _):
                    raise AssertionError("must not submit")
            scheduler = SelectionScheduler(store, "a", "b", None, Executor())
            scheduler.tick(now=200)
            task = store.get("a", "b", "rush", "r")
            self.assertFalse(task["enabled"])
            self.assertEqual(task["status"], "missed")




