"""Notification symbols align with the first title line at every tone."""
import unittest
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtTest import QTest
from desktop_ui.notifications import NotificationHost
from desktop_ui.theme import apply_theme

class NoticeAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def test_symbols_align_with_first_line_with_and_without_details(self):
        window = QWidget()
        window.resize(900, 700)
        host = NotificationHost(window)
        window.show()
        try:
            for tone in ("success", "error", "warn", "info", "pending"):
                for detail in ("", "A longer response message with enough text to wrap onto another line."):
                    with self.subTest(tone=tone, detail=bool(detail)):
                        notice = host.show_notice("Refresh session completed\nAdditional status information", detail, tone, timeout_ms=0)
                        QTest.qWait(20)
                        first_line_center = (notice.title.y() + notice.title.contentsRect().top()
                                             + notice.title.fontMetrics().height() / 2)
                        self.assertLessEqual(abs(notice.icon.geometry().center().y() + .5 - first_line_center), 1.5)
                        self.assertLessEqual(abs(notice.close_button.geometry().center().y() + .5 - first_line_center), 1.5)
                        if detail:
                            self.assertGreater(notice.detail.y(), notice.title.geometry().bottom())
                            self.assertEqual(notice.detail.x(), notice.title.x())
                        notice.dismiss()
                        QTest.qWait(5)
        finally:
            window.close()
            window.deleteLater()
            QTest.qWait(20)
