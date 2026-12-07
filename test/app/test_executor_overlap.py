"""Offline checks for overlapping status reads and single enrollment writes."""

import json
import threading
import unittest
from types import SimpleNamespace

from app.selection.client import SelectionClient, SelectionAuthRequired
from app.selection.executor import SelectionExecutor


class DelayedClient:
    number = "synthetic-overlap-student"

    def __init__(self, *, reject=False, stale_code="1", auth_error=False):
        self.poll_seen = threading.Event()
        self.release = threading.Event()
        self.finished = threading.Event()
        self.reject = reject
        self.stale_code = stale_code
        self.auth_error = auth_error
        self.writes = []
        self.selected = set()
        self.verifications = []
        self.pending = None

    def selected_ids(self):
        self.verifications.append(self.finished.is_set())
        return self.selected.copy()

    def submit(self, item):
        if self.writes and not self.reject and not self.auth_error and not self.selected:
            raise AssertionError("Next write started without exact-section verification")
        self.writes.append(item["class_id"])
        if not self.poll_seen.wait(1):
            raise RuntimeError("Status was serialized behind submission")
        if not self.release.wait(2):
            raise RuntimeError("Test did not release the write")
        self.pending = item["class_id"]
        self.finished.set()
        return {"code": "2" if self.reject else "1", "msg": "Capacity reached" if self.reject else "Accepted"}

    def student_status(self):
        if not self.finished.is_set():
            self.poll_seen.set()
            return {"code": self.stale_code, "msg": "Previous operation status"}
        if self.auth_error:
            raise SelectionAuthRequired("Session expired")
        self.selected.add(self.pending)
        return {"code": "1", "msg": "Finished"}


class ExecutorOverlapTests(unittest.TestCase):
    def run_delayed(self, client, *, cancel=False):
        events = []
        executor = SelectionExecutor(client, poll_interval=lambda: 0, progress=events.append)
        result = {}
        thread = threading.Thread(target=lambda: result.update(executor.run([
            {"class_id": "section-a"}, {"class_id": "section-b"}])))
        thread.start()
        self.assertTrue(client.poll_seen.wait(1), "Must poll before submit acknowledgement")
        self.assertTrue(thread.is_alive())
        if cancel:
            executor.cancel.set()
            thread.join(.02)
            self.assertTrue(thread.is_alive(), "Cancellation must not release an in-flight writer")
        client.release.set()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        return result, events

    def test_overlap_ignores_early_shared_success_and_verifies_exact_section(self):
        client = DelayedClient()
        result, events = self.run_delayed(client)
        self.assertEqual([step["result"] for step in result["steps"]], ["selected", "selected"])
        self.assertTrue(any(event.get("during_submit") for event in events))
        early = [event for event in events if event.get("during_submit")]
        self.assertTrue(all(event.get("attributed") is False for event in early))
        self.assertEqual(client.verifications[:2], [False, True])

    def test_stale_failure_is_not_attributed_to_accepted_course(self):
        result, _ = self.run_delayed(DelayedClient(stale_code="-1"))
        self.assertEqual(result["steps"][0]["result"], "selected")

    def test_rejected_write_preserves_response_message(self):
        result, _ = self.run_delayed(DelayedClient(reject=True))
        self.assertEqual(result["steps"][0]["result"], "rejected")
        self.assertEqual(result["steps"][0]["message"], "Capacity reached")

    def test_cancel_waits_for_pending_write_and_does_not_send_next(self):
        client = DelayedClient()
        result, _ = self.run_delayed(client, cancel=True)
        self.assertEqual(client.writes, ["section-a"])
        self.assertTrue(client.finished.is_set())
        self.assertEqual(result["steps"][0]["result"], "cancelled")

    def test_post_ack_auth_loss_is_uncertain_and_stops_next_write(self):
        client = DelayedClient(auth_error=True)
        result, _ = self.run_delayed(client)
        self.assertEqual(result["steps"][0]["result"], "uncertain")
        self.assertEqual(client.writes, ["section-a"])

    def test_cancel_does_not_release_student_lock_to_another_executor(self):
        client = DelayedClient(reject=True)
        first = SelectionExecutor(client, poll_interval=0)
        second = SelectionExecutor(client, poll_interval=0)
        results = []
        one = threading.Thread(target=lambda: results.append(first.run([{"class_id": "section-a"}])))
        two = threading.Thread(target=lambda: results.append(second.run([{"class_id": "section-b"}])))
        one.start()
        self.assertTrue(client.poll_seen.wait(1))
        first.cancel.set()
        two.start()
        two.join(.02)
        self.assertTrue(two.is_alive())
        self.assertEqual(client.writes, ["section-a"])
        client.release.set()
        one.join(2)
        two.join(2)
        self.assertFalse(one.is_alive())
        self.assertFalse(two.is_alive())
        self.assertEqual(client.writes, ["section-a", "section-b"])

    def test_status_transport_can_overlap_write_lock(self):
        seen = threading.Event()

        class Response:
            status_code = 200
            content = json.dumps({"code": "1"}).encode()

            def raise_for_status(self):
                pass

        class Session:
            backend = SimpleNamespace(login_lock=threading.RLock())

            def request(self, method, url, **kwargs):
                if url.endswith("studentstatus.do"):
                    seen.set()
                else:
                    if not seen.wait(1):
                        raise RuntimeError("Read blocked behind write lock")
                return Response()

        client = SelectionClient(Session())
        client.token = "synthetic-token"
        error = []

        def write():
            try:
                client._json("POST", "/elective/volunteer.do")
            except Exception as exc:
                error.append(exc)

        worker = threading.Thread(target=write)
        worker.start()
        client.student_status()
        worker.join(2)
        self.assertFalse(error)
        self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main()
