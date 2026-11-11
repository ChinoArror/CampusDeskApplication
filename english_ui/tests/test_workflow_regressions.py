"""Regression checks for workflow inspector lifetimes and execution-client ownership."""

import copy
import json
import os
import sys
import time
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import sip
from PyQt5.QtCore import QCoreApplication, QEvent
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest

from app.selection import workflow as wf
from app.selection.client import SelectionAuthRequired
from desktop_ui.workflow_editor import WorkflowPage
from desktop_ui.views import default_query
from test_workflow import WorkflowCase, BASE, BATCH
from test_ui_extensions import UICase as BaseUICase, settle


class InspectorRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = SimpleNamespace(
            tr_text=lambda key, fallback, **values: fallback.format(**values),
            request=Mock(), notify=Mock(), error_text=str,
        )
        self.page = WorkflowPage(self.window)
        self.page.graph = wf.new_workflow("Fresh workflow", "fixture", "2030-2031-1", BATCH)
        self.page.current_id = self.page.graph["id"]
        self.page.selected_id = self.page.graph["nodes"][0]["id"]
        self.page._rebuild()

    def tearDown(self):
        self.page.live_timer.stop()
        self.page.save_timer.stop()
        self.page.close()
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_late_validation_after_inspector_replaced_does_not_use_deleted_layout(self):
        notes = self.page.issue_notes
        self.page.selected_id = "removed-node"
        self.page._render_inspector()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertTrue(sip.isdeleted(notes), "the prior inspector really has been destroyed")
        self.page._validated({"diagnostics": [], "preview": []}, None, self.page.generation)
        self.assertIsNone(self.page.issue_notes)
        self.page.selected_id = self.page.graph["nodes"][0]["id"]
        self.page._render_inspector()
        self.page._validated({"diagnostics": [{"node": self.page.selected_id, "level": "error",
                                               "message": "Choose the start date"}], "preview": []},
                             None, self.page.generation)
        self.assertEqual(self.page.issue_notes.count(), 1)
        self.assertIn("Choose the start date", self.page.issue_notes.itemAt(0).widget().text())

    def test_unchanged_armed_polls_preserve_inspector_controls(self):
        self.page.state = "armed"
        self.page.run_source = "run"
        response = {"state": "armed", "run": {"state": "armed", "nodes": {}, "edges": []}}
        self.page._polled(copy.deepcopy(response), None, self.page.generation)
        content = self.page.node_scroll.widget()
        for _ in range(5):
            self.page._polled(copy.deepcopy(response), None, self.page.generation)
            self.assertIs(self.page.node_scroll.widget(), content)


class TokenClient:
    """Two client objects share a service that rotates a single business token."""

    def __init__(self, client, current, token):
        self.client, self.current, self.token = client, current, token

    def __getattr__(self, name):
        return getattr(self.client, name)

    def bootstrap(self):
        result = self.client.bootstrap()
        self.current[0] = self.token
        return result

    def _check(self):
        if self.current[0] != self.token:
            raise SelectionAuthRequired("The other client rotated this token")

    def selected_ids(self):
        self._check()
        return self.client.selected_ids()

    def student_status(self):
        self._check()
        return self.client.student_status()

    def submit(self, section):
        self._check()
        return self.client.submit(section)


class WorkflowClientRegressionTests(WorkflowCase):
    def test_new_workflow_uses_the_client_bootstrapped_for_this_run(self):
        workflow_id = self.example(name="Fresh token-isolation regression")
        self.arm(workflow_id)
        current_token = ["catalog-token"]
        stale = TokenClient(self.client, current_token, "catalog-token")
        scheduled = TokenClient(self.client, current_token, "scheduler-token")
        self.router.provider.registration.client = stale
        self.clock.now = BASE.timestamp()
        self.service.tick(self.clock.now, BATCH, scheduled)
        run = self.run_state(workflow_id)
        self.assertEqual(run["state"], "completed", run["reason"])
        self.assertEqual(self.submitted(), ["math101-a", "math101-b", "hist205-01"])
        self.assertEqual(run["nodes"]["b"]["state"], "verified")
        self.assertEqual(run["nodes"]["h"]["state"], "verified")


class WorkflowEditorFlowTests(BaseUICase):
    def test_new_canvas_workflow_runs_the_fallback_and_verifies_each_section(self):
        service = self.router.provider.workflows
        clock = Mock(return_value=(BASE - timedelta(hours=1)).timestamp())
        service.clock = service.runner.clock = clock
        self.window.gateway.call("catalog.list", {**default_query("catalog"), "category": "TJKC"},
                                 active_account_id="acct-1")
        for section in ("math101-a", "math101-b", "hist205-01"):
            self.window.gateway.call("pool.add", {"section_id": section}, active_account_id="acct-1")
        self.window.show_route("queue")
        settle(self.window)
        page = self.window.pages["queue"]
        with patch.object(page, "_ask", return_value=(True, "New canvas regression")):
            page.new_button.click()
        settle(self.window)
        self.assertEqual(page.graph["name"], "New canvas regression")
        start = page.graph["nodes"][0]["id"]
        page.update_node(start, start_at=BASE.isoformat(),
                         deadline=(BASE + timedelta(minutes=30)).isoformat())
        first = page.add_try("math101-a", QPointF(300, 80))
        fallback = page.add_try("math101-b", QPointF(300, 360))
        next_course = page.add_try("hist205-01", QPointF(610, 80))
        done = page.add_node("end", QPointF(920, 80), kind="completed")
        for source, port, target in ((start, "next", first), (first, "verified", next_course),
                                     (first, "full", fallback), (fallback, "verified", next_course),
                                     (next_course, "verified", done)):
            page.connect_ports(source, port, target)
        page.flush()
        settle(self.window)
        self.assertFalse([issue for issue in page.diagnostics if issue["level"] == "error"])
        with patch.object(page, "_ask", return_value=True):
            page.arm_button.click()
        settle(self.window)
        self.assertEqual(page.state, "armed")
        self.router.provider.automation.scheduler.stop()
        running_since = time.perf_counter()
        clock.side_effect = lambda: BASE.timestamp() + time.perf_counter() - running_since
        service.tick(clock(), BATCH, self.client())
        page.poll_run()
        settle(self.window)
        self.assertEqual(page.run["state"], "completed", page.run.get("reason"))
        self.assertEqual(page.run["path"][1:], [first, fallback, next_course, done])
        self.assertEqual(page.run["nodes"][first]["outcome"], "full")
        self.assertEqual(page.run["nodes"][fallback]["state"], "verified")
        self.assertEqual(page.run["nodes"][next_course]["state"], "verified")
        self.assertEqual([section for operation, section in self.client().writes if operation == "submit"],
                         ["math101-a", "math101-b", "hist205-01"])
        self.assertEqual(self.client().max_in_flight, 1)
        page.tabs.setCurrentIndex(2)
        page.view.fit()
        evidence = os.environ.get("CAMPUS_WORKFLOW_EVIDENCE")
        if evidence:
            path = Path(evidence)
            path.parent.mkdir(parents=True, exist_ok=True)
            self.window.resize(1600, 1000)
            for notice in list(self.window.notices.visible_notices()):
                notice.dismiss()
            settle(self.window)
            page.view.fit()
            QTest.qWait(50)
            self.assertTrue(self.window.grab().save(str(path)))
            path.with_suffix(".json").write_text(json.dumps({
                "source": "Synthetic provider, new graph created through the editor",
                "run": page.run, "writes": self.client().writes,
                "max_in_flight": self.client().max_in_flight,
            }, indent=2), encoding="utf-8")
        page.live_timer.stop()
        page.save_timer.stop()
