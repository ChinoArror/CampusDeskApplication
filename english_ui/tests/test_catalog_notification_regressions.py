"""Regression evidence for conflict filtering and visible notification paints."""

import time
import unittest

from PyQt5.QtCore import QEvent, QObject
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QWidget

from desktop_ui.notifications import NotificationHost
from desktop_ui.theme import apply_theme
from test_registration import RouterCase


class CatalogConflictRegressions(RouterCase):
    def test_filters_do_not_depend_on_unverified_server_conflict_mode(self):
        client = self.client()
        original = client.list_courses
        calls = []

        def list_courses(category, **options):
            calls.append(options.get("conflict"))
            if options.get("conflict") == "1":
                return [], 0
            return original(category, **options)

        client.list_courses = list_courses
        for open_only, hide_conflicts in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(open_only=open_only, hide_conflicts=hide_conflicts):
                rows, data = self.ids(category="XGXK", open_only=open_only, hide_conflicts=hide_conflicts)
                self.assertIn("gen-43-1", rows)
                if open_only:
                    self.assertNotIn("gen-1-1", rows)
                if hide_conflicts:
                    self.assertNotIn("gen-1-2", rows)
                    self.assertTrue(data["meta"]["complete"])
        self.assertEqual(set(calls), {"2"})

    def test_unknown_conflict_flag_is_not_treated_as_verified_safe(self):
        client = self.client()
        section = client.catalog["XGXK"][-2]["tcList"][0]
        section.pop("isConflict", None)
        rows, _ = self.ids(category="XGXK", hide_conflicts=True)
        self.assertNotIn("gen-43-1", rows)


class PaintCounter(QObject):
    def __init__(self):
        super().__init__()
        self.times = []

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Paint:
            self.times.append(time.perf_counter())
        return False


class NotificationPaintRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def test_countdown_paints_intermediate_values_with_shadow_enabled(self):
        window = QWidget()
        window.resize(1000, 750)
        host = NotificationHost(window)
        window.show()
        notice = host.show_notice("Saved", "Synthetic notification", timeout_ms=6000)
        notice.timer.stop()
        QTest.qWait(60)
        counter = PaintCounter()
        notice.progress.installEventFilter(counter)
        try:
            for _ in range(40):
                notice._consume(16)
                QTest.qWait(18)
            self.assertEqual(notice.remaining_ms, 5360)
            self.assertGreaterEqual(len(counter.times), 30,
                                    "visible intermediate values must repaint rather than jump")
        finally:
            notice.progress.removeEventFilter(counter)
            window.close()
            window.deleteLater()
            QTest.qWait(20)
