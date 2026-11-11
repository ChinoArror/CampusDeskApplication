"""U01-U04 and the live activity view, driven through the real window offscreen."""

import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QDate, Qt  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication, QComboBox, QDateEdit, QDialog, QLabel  # noqa: E402

from app.selection.scheduler import SelectionScheduler  # noqa: E402
from app.selection.store import SelectionStore  # noqa: E402
from desktop_ui import theme, views  # noqa: E402
from desktop_ui.appearance import ACCENT_PRESETS, Appearance, load_appearance  # noqa: E402
from desktop_ui.datetime_picker import DateTimeField, DateTimePanel, ThemedCalendar  # noqa: E402
from desktop_ui.gateway import Gateway  # noqa: E402
from desktop_ui.i18n import Translator  # noqa: E402
from desktop_ui.window import Workspace  # noqa: E402
from registration_contract import register_registration_extension  # noqa: E402
from registration_fixture import FixtureRegistrationRouter, RecordingPower  # noqa: E402

register_registration_extension()
ROOT = Path(__file__).resolve().parents[1]
QUIET = Appearance(animations=False)
SCOPE = ("fixture-acct-1", "SYN-R2")


def settle(window, timeout_ms=6000):
    for _ in range(timeout_ms // 10):
        QTest.qWait(10)
        if not window.pending:
            QTest.qWait(30)
            if not window.pending:
                return
    raise AssertionError("A request did not finish")


def wait_for(condition, timeout_ms=6000):
    for _ in range(timeout_ms // 20):
        if condition():
            return True
        QTest.qWait(20)
    return condition()


def spec(page, action_id):
    return next(item for item in page.spec["actions"] if item["id"] == action_id)


class UICase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tr = Translator.from_file("en", ROOT / "locale.en.json")

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = SelectionStore(Path(self.folder.name) / "selection.sqlite")
        self.router = FixtureRegistrationRouter(store=self.store, power=RecordingPower())
        self.router.provider.registration.poll_interval = 0
        self.window = Workspace(Gateway(self.router), self.tr, QUIET, active_account_id="acct-1",
                                appearance_path=Path(self.folder.name) / "appearance.json")
        self.window.resize(1280, 820)
        self.window.show()
        settle(self.window)

    def tearDown(self):
        settle(self.window)
        self.window.close()
        if self.router.provider.automation:
            self.router.provider.automation.stop()
        self.folder.cleanup()

    def client(self):
        return self.router.client("acct-1")

    def open(self, key):
        self.window.show_route(key)
        settle(self.window)
        return self.window.pages[key]

    def notices(self):
        return self.window.notices.visible_notices()

    def accept_dialogs(self, values=None):
        original = views.ActionDialog.exec_

        def accept(dialog):
            for name, value in (values or {}).items():
                field = dialog.fields[name]
                if isinstance(field.input, QComboBox):
                    field.input.setCurrentIndex(field.input.findData(value))
                elif field.kind == "bool":
                    field.input.setChecked(value)
            dialog.accept()
            return dialog.result()
        return patch.object(views.ActionDialog, "exec_", accept), original


class NotificationTest(UICase):
    """U01."""

    def test_local_removal_notice_undo_countdown_pause_and_keyboard(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="TJKC")
        settle(self.window)
        catalog._reselect("ma210-1")
        catalog.send_action(spec(catalog, "favorites.add"), {"section_id": "ma210-1"}, catalog.selected(), "Add")
        settle(self.window)
        favorites = self.open("favorites")
        self.assertEqual([row["id"] for row in favorites.rows], ["ma210-1"])
        favorites._reselect("ma210-1")
        before = len(self.notices())
        favorites.send_action(spec(favorites, "favorites.remove"), {"id": "ma210-1"}, favorites.selected(), "Remove")
        settle(self.window)
        self.assertEqual(favorites.rows, [])
        notice = self.notices()[-1]
        self.assertEqual(len(self.notices()), before + 1, "one notice per outcome")
        self.assertEqual(notice.tone, "success")
        self.assertFalse(notice.progress.isHidden(), "a timed notice shows its countdown")
        undo = next(button for button in notice.action_buttons if button.text() == "Undo")
        remaining = notice.remaining_ms
        notice.hovered = True
        notice.advance(1000)
        self.assertEqual(notice.remaining_ms, remaining, "hovering pauses expiry")
        notice.hovered = False
        notice.advance(1000)
        self.assertLess(notice.remaining_ms, remaining)
        undo.click()
        settle(self.window)
        self.assertEqual([row["id"] for row in favorites.rows], ["ma210-1"], "the exact record is restored")
        self.assertEqual(notice.title.text(), "Restored")
        notice.setFocus()
        QTest.keyClick(notice, Qt.Key_Escape)
        self.assertTrue(notice.closed, "Esc dismisses a focused notice")

    def test_long_details_and_server_error_notice(self):
        notice = self.window.toast("Synthetic failure", "x " * 200, "error")
        self.assertFalse(notice.details_button.isHidden())
        notice.details_button.click()
        self.assertFalse(notice.full_detail.isHidden())
        self.assertEqual(notice.full_detail.text().count("x"), 200)
        self.window.set_appearance(Appearance(mode="dark", animations=False))
        self.assertTrue(notice.isVisible(), "notices survive a theme change")

    def test_deferred_enrollment_cancel_and_deadline_race(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="TJKC")
        settle(self.window)
        catalog._reselect("ma210-1")
        row = catalog.selected()
        deferred = catalog.send_action(spec(catalog, "registration.submit"), {"section_id": "ma210-1"}, row, "Submit")
        notice = deferred.notice
        self.assertTrue(notice.pending)
        cancel = next(button for button in notice.action_buttons if button.text() == "Cancel")
        cancel.click()
        self.assertFalse(deferred.fire(), "a cancelled request can never be dispatched afterwards")
        settle(self.window)
        self.assertEqual(self.client().writes, [], "cancelled before dispatch: zero provider writes")
        self.assertIn("not sent", notice.text_detail)
        race = catalog.send_action(spec(catalog, "registration.submit"), {"section_id": "ma210-1"}, row, "Submit")
        self.assertTrue(race.fire())
        self.assertFalse(race.cancel(), "at the deadline dispatch wins and cancel reports it")
        settle(self.window)
        self.assertEqual(self.client().writes, [("submit", "ma210-1")])
        final = race.notice
        self.assertTrue(wait_for(lambda: final.tone == "success" and not final.pending))
        labels = [button.text() for button in final.action_buttons]
        self.assertNotIn("Undo", labels, "a sent enrollment never offers Undo")
        self.assertIn("Withdraw…", labels, "compensation is a separate, confirmed withdrawal")

    def test_account_change_cancels_deferred_work_and_uncertain_has_no_undo(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="TJKC")
        settle(self.window)
        catalog._reselect("ma210-1")
        deferred = catalog.send_action(spec(catalog, "registration.submit"), {"section_id": "ma210-1"},
                                       catalog.selected(), "Submit")
        self.window.invalidate_pages()
        self.assertEqual(deferred.state, "cancelled")
        self.assertIn("account changed", deferred.notice.text_detail)
        self.client().submit_outcome = "timeout_after"
        self.window.active_account_id = "acct-1"
        catalog.set_filters(category="TJKC")
        settle(self.window)
        catalog._reselect("ma210-1")
        catalog.send_action(spec(catalog, "registration.submit"), {"section_id": "ma210-1"},
                            catalog.selected(), "Submit").fire()
        settle(self.window)
        notice = catalog.last_notice
        self.assertEqual(notice.tone, "warn")
        labels = [button.text() for button in notice.action_buttons]
        self.assertEqual(labels, ["Open activity"], "an uncertain write offers no Undo or Withdraw")

    def test_compensating_withdrawal_checks_permission_and_target(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="TJKC")
        settle(self.window)
        seen = []
        original = views.ActionDialog.exec_
        views.ActionDialog.exec_ = lambda dialog: seen.append((dialog.windowTitle(), dialog.confirm.property("variant"))) or QDialog.Accepted
        try:
            self.client().selected["ar150-1"]["canDelete"] = "0"
            catalog._offer_withdrawal("ar150-1")
            settle(self.window)
            self.assertEqual(seen, [], "no withdrawal dialog when the service forbids it")
            self.assertIn("not available", self.notices()[-1].title.text())
            self.client().selected["ar150-1"]["canDelete"] = "1"
            catalog._offer_withdrawal("ar150-1")
            settle(self.window)
        finally:
            views.ActionDialog.exec_ = original
        self.assertEqual(seen, [("Withdraw the section you just enrolled in", "danger")])
        self.assertEqual(self.client().writes, [("delete", "ar150-1")])
        self.assertNotIn("ar150-1", self.client().selected)


class PickerAndSelectorTest(UICase):
    """U02."""

    def test_date_time_field_round_trips_exact_seconds_in_campus_time(self):
        field = DateTimeField("2030-11-12T15:00:07+08:00")
        self.assertEqual(field.value(), "2030-11-12T15:00:07+08:00")
        self.assertEqual(field.edit.displayFormat(), "yyyy-MM-dd HH:mm:ss")
        self.assertTrue(any("Asia/Shanghai" in label.text() for label in field.findChildren(QLabel)))
        utc = DateTimeField("2030-11-12T07:00:07+00:00")
        self.assertEqual(utc.value(), "2030-11-12T15:00:07+08:00", "shown and stored in campus time")
        panel = DateTimePanel(field, field.campus_value())
        panel.calendar.setSelectedDate(QDate(2030, 12, 1))
        panel.second.setValue(59)
        panel.reject()
        self.assertEqual(field.value(), "2030-11-12T15:00:07+08:00", "Cancel keeps the old value")
        self.assertEqual(panel.value().isoformat(), "2030-12-01T15:00:59+08:00")
        field.set_value(panel.value())
        self.assertEqual(field.value(), "2030-12-01T15:00:59+08:00")
        panel.deleteLater()

    def test_watch_schedule_saved_from_dialog_matches_scheduler(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="FANKC")
        settle(self.window)
        catalog._reselect("ec301-1")
        catalog.send_action(spec(catalog, "watchlist.add"), {"section_id": "ec301-1", "interval_seconds": 15,
                            "starts_at": None, "ends_at": None, "keep_awake": True}, catalog.selected(), "Watch")
        settle(self.window)
        watch = self.open("watchlist")
        watch._reselect("ec301-1")
        dialog = watch.build_dialog(spec(watch, "watchlist.update"), watch.selected())
        start = dialog.fields["starts_at"]
        start.enabled.setChecked(True)
        start.input.set_value(datetime(2031, 3, 1, 15, 0, 7, tzinfo=ZoneInfo("Asia/Shanghai")))
        end = dialog.fields["ends_at"]
        end.enabled.setChecked(True)
        end.input.set_value(datetime(2031, 3, 1, 14, 0, 0, tzinfo=ZoneInfo("Asia/Shanghai")))
        dialog.accept()
        self.assertNotEqual(dialog.result(), QDialog.Accepted)
        self.assertFalse(end.error.isHidden(), "an invalid end shows a field-level explanation")
        end.enabled.setChecked(False)
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        values = dialog.values()
        dialog.deleteLater()
        self.assertEqual(values["starts_at"], "2031-03-01T15:00:07+08:00")
        self.assertIsNone(values["ends_at"], "the optional end stays empty")
        watch.send_action(spec(watch, "watchlist.update"), {"id": "ec301-1", **values}, watch.selected(), "Edit")
        settle(self.window)
        stored = self.store.get(*SCOPE, "watch", "ec301-1")
        self.assertEqual(stored["start_at"], "2031-03-01T15:00:07+08:00")
        self.assertEqual(SelectionScheduler._timestamp(stored["start_at"]),
                         datetime(2031, 3, 1, 7, 0, 7, tzinfo=ZoneInfo("UTC")).timestamp())

    def test_date_fields_use_the_themed_calendar(self):
        history = self.open("withdrawals")
        dates = [field.input for field in history.filter_inputs.values() if isinstance(field.input, QDateEdit)]
        self.assertEqual(len(dates), 2)
        self.assertTrue(all(isinstance(edit.calendarWidget(), ThemedCalendar) for edit in dates))
        calendar = dates[0].calendarWidget()
        calendar.setSelectedDate(QDate(2030, 9, 10))
        QTest.keyClick(calendar.findChild(type(calendar.children()[0]).__mro__[0], "qt_calendar_calendarview")
                       or calendar, Qt.Key_Right)
        self.assertIn(theme.Color.ACCENT, calendar.styleSheet())

    def test_category_selector_dictionaries_and_dependent_reset(self):
        catalog = self.open("catalog")
        combo = catalog.filter_inputs["category"].input
        self.assertTrue(wait_for(lambda: combo.count() > 5))
        self.assertEqual((combo.itemText(0), combo.itemData(0)), ("All available categories", ""))
        model = combo.model()
        disabled = [combo.itemData(index) for index in range(combo.count()) if not model.item(index).isEnabled()]
        self.assertEqual(set(disabled), {"SYKC", "FXKC"})
        self.assertIn("Not offered", combo.itemText(combo.findData("FXKC")))
        combo.setCurrentIndex(combo.findData("TJKC"))
        self.assertTrue(wait_for(lambda: "nature" in catalog.option_inputs))
        nature = catalog.option_inputs["nature"].input
        self.assertEqual([nature.itemText(index) for index in range(nature.count())], ["Any", "Required", "Elective"])
        nature.setCurrentIndex(nature.findData("02"))
        catalog.apply_filters()
        settle(self.window)
        self.assertEqual({row["id"] for row in catalog.rows}, set(), "TJKC has no elective courses")
        combo.setCurrentIndex(combo.findData("XGXK"))
        self.assertTrue(wait_for(lambda: "general_kind" in catalog.option_inputs))
        self.assertNotIn("nature", catalog.option_inputs, "stale dependent choices are cleared")
        # UI-02: a draft category does not change the applied query until Apply.
        self.assertEqual(catalog.params["filters"], {"nature": "02"})
        self.assertEqual(catalog.params["category"], "TJKC")
        self.assertTrue(catalog.has_pending_filters())
        catalog.apply_filters()
        settle(self.window)
        self.assertEqual((catalog.params["category"], catalog.params["filters"]), ("XGXK", {}))
        self.assertFalse(catalog.has_pending_filters())


class CatalogViewTest(UICase):
    """U03 in the page, S06 freshness and stale responses, S02 live activity."""

    def test_u03_page_shows_matches_and_scan_status(self):
        catalog = self.open("catalog")
        catalog.set_filters(open_only=True, hide_conflicts=True)
        settle(self.window)
        self.assertEqual({row["id"] for row in catalog.rows},
                         {"cs201-2", "ma210-1", "ar150-1", "gen-43-1", "pe120-1", "math101-b", "hist205-01"})
        self.assertIn("2 with unknown availability", catalog.context_line.full_text())
        self.assertIn("All 6 pages read across 6 categories", catalog.context_line.full_text())
        flat = [catalog.table.topLevelItem(index) for index in range(catalog.table.topLevelItemCount())]
        general = next(item for item in flat if "GEN-143" in item.text(0))
        self.assertEqual(general.childCount(), 0, "general education is one row per section")
        self.assertEqual(general.data(0, Qt.UserRole)["id"], "gen-43-1")
        catalog.set_filters(category="XGXK", open_only=True, hide_conflicts=False)
        settle(self.window)
        self.client().failing_pages.add(("XGXK", 0))
        catalog.refresh()
        settle(self.window)
        self.assertEqual(catalog.banner.tone(), "error", "an incomplete read is an error, not an empty list")
        self.assertIn("could not be read completely", catalog.banner.message())

    def test_stale_catalog_response_is_ignored(self):
        catalog = self.open("catalog")
        self.client().list_delays["TJKC"] = 0.6
        catalog.set_filters(category="TJKC")
        catalog.set_filters(category="TYKC")
        settle(self.window)
        self.assertEqual([row["id"] for row in catalog.rows], ["pe120-1"], "the latest query wins")
        self.assertFalse(catalog.loading)

    def test_activity_tree_updates_while_a_write_runs(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="TJKC")
        settle(self.window)
        self.client().submit_delay = 0.8
        catalog._reselect("ma210-1")
        catalog.send_action(spec(catalog, "registration.submit"), {"section_id": "ma210-1"},
                            catalog.selected(), "Submit").fire()
        self.window.show_route("activity")
        activity = self.window.pages["activity"]
        view = activity.view

        def first(status):
            records = [item for item in view.items if item["feature_id"] == "enrollment"]
            return bool(records) and records[0]["status"] == status

        # The unified log shows the write while it runs (refreshed without the provider lock), then its outcome.
        self.assertTrue(wait_for(lambda: first("Running"), 3000))
        settle(self.window, 8000)
        self.assertTrue(wait_for(lambda: first("Completed"), 6000))
        row = next(index for index, item in enumerate(view.items) if item["feature_id"] == "enrollment")
        view.table.selectRow(row)
        self.assertTrue(wait_for(lambda: view.stages.rowCount() > 0, 3000))
        stages = [view.stages.item(index, 0).text() for index in range(view.stages.rowCount())]
        self.assertIn("Exact verification", stages)


class AppearanceSpeedTest(UICase):
    """U04."""

    def test_sidebar_toggle_is_synchronous_and_needs_no_theme_work(self):
        width = self.window.rail.width()
        with patch("desktop_ui.window.apply_theme") as apply:
            self.window.toggle_sidebar()
            self.assertNotEqual(self.window.rail.width(), width, "width changes before the next event loop turn")
            self.window.toggle_sidebar()
        apply.assert_not_called()
        self.assertEqual(self.window.rail.width(), width)

    def test_theme_change_has_no_overlay_keeps_state_and_saves_final_value(self):
        catalog = self.open("catalog")
        catalog.set_filters(category="TJKC")
        settle(self.window)
        catalog._reselect("ma210-2")
        fetches = len(self.client().calls)
        for mode in ("dark", "light", "dark"):
            self.window.set_appearance(Appearance(mode=mode, accent=ACCENT_PRESETS["Plum"], animations=False))
            overlays = [label for label in self.window.findChildren(QLabel) if label.graphicsEffect() is not None]
            self.assertEqual(overlays, [], "no snapshot of the old theme covers the window")
        self.assertEqual(theme.current_appearance().mode, "dark")
        self.assertEqual(catalog.selected()["id"], "ma210-2", "selection kept")
        self.assertEqual(len(self.client().calls), fetches, "no service request for an appearance change")
        self.assertIsNone(load_appearance(self.window.appearance_path).mode if self.window.appearance_path.exists()
                          else None, "rapid changes are coalesced before saving")
        self.assertTrue(wait_for(lambda: self.window.appearance_path.exists(), 2000))
        self.assertEqual(load_appearance(self.window.appearance_path).mode, "dark")
        self.assertEqual(load_appearance(self.window.appearance_path).accent, ACCENT_PRESETS["Plum"])
        hidden = self.open("favorites")
        self.assertNotIn("favorites", self.window.theme_dirty, "hidden pages are recolored when shown")
        self.assertTrue(hidden.isVisible())

    def test_reduced_motion_is_respected(self):
        from desktop_ui.motion import Motion
        self.window.set_appearance(Appearance(animations=False))
        self.assertFalse(Motion.enabled)
        self.window.set_appearance(Appearance(animations=True))
        self.assertTrue(Motion.enabled)


if __name__ == "__main__":
    unittest.main()
