"""Shared student-service calendars use the English compact date picker."""

import unittest
from datetime import date

from PyQt5.QtCore import QDate, QLocale
from PyQt5.QtWidgets import QApplication

from desktop_ui.datetime_picker import ThemedCalendar
from desktop_ui.service_pages import date_edit, iso_date


class CompactDateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_service_factory_uses_english_themed_calendar(self):
        edit = date_edit(date(2026, 11, 11), "Booking date")
        try:
            self.assertIsInstance(edit.calendarWidget(), ThemedCalendar)
            self.assertEqual(edit.calendarWidget().locale().language(), QLocale.English)
            self.assertEqual(iso_date(edit), "2026-11-11")
            edit.setDate(QDate(2027, 2, 12))
            self.assertEqual(iso_date(edit), "2027-02-12")
        finally:
            edit.deleteLater()

    def test_popup_is_compact_and_has_today_and_year_selection(self):
        edit = date_edit(date(2026, 11, 11), "Booking date")
        try:
            self.assertTrue(hasattr(edit, "popup"), "the shared field owns a compact themed popup")
            self.assertLessEqual(edit.popup.sizeHint().width(), 330)
            self.assertLessEqual(edit.popup.sizeHint().height(), 300)
            self.assertEqual(edit.popup.today.text(), "Today")
            self.assertIsNotNone(edit.calendarWidget().years)
        finally:
            edit.deleteLater()
