"""Drive the real window offscreen against the fixture provider."""

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtCore import QEvent, QObject  # noqa: E402
from PyQt5.QtWidgets import QApplication, QDialog, QLineEdit, QWidget  # noqa: E402

from desktop_ui import icons, views  # noqa: E402
from desktop_ui.appearance import ACCENT_PRESETS, Appearance, contrast_ratio, derive_palette, load_appearance  # noqa: E402
from desktop_ui.fixtures import FixtureTransport  # noqa: E402
from desktop_ui.gateway import PAGES, Gateway  # noqa: E402
from desktop_ui.i18n import Translator  # noqa: E402
from desktop_ui.motion import Motion  # noqa: E402
from desktop_ui.theme import Color, Metrics  # noqa: E402
from desktop_ui.window import RAIL_ICONS, REGISTRATION, Workspace  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
QUIET = Appearance(animations=False)


class RecordingTransport(FixtureTransport):
    """Fixture provider that records operations and can fail or stall on request."""

    def __init__(self):
        super().__init__()
        self.operations = []
        self.failing = set()
        self.gate = threading.Event()
        self.gate.set()

    def __call__(self, request):
        self.operations.append(request["operation"])
        if request["operation"] in self.failing:
            raise RuntimeError("simulated outage")
        if request["params"].get("keyword") == "slow":
            self.gate.wait(5)
        return super().__call__(request)


def settle(window, timeout_ms=4000):
    for _ in range(timeout_ms // 10):
        QTest.qWait(10)
        if not window.pending:
            QTest.qWait(20)
            if not window.pending:
                return
    raise AssertionError("A fixture request did not finish")


def wait_for(condition, timeout_ms=6000):
    for _ in range(timeout_ms // 20):
        if condition():
            return True
        QTest.qWait(20)
    return condition()


def notice(window):
    """The newest lower-right notice (U01 moved action outcomes out of the page banner)."""
    visible = window.notices.visible_notices()
    return visible[-1] if visible else None


def action(page, action_id):
    return next(spec for spec in page.spec["actions"] if spec["id"] == action_id)


class WorkspaceCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.tr = Translator.from_file("en", ROOT / "locale.en.json")

    def setUp(self):
        self.transport = RecordingTransport()
        self.window = Workspace(Gateway(self.transport), self.tr, QUIET)
        self.window.show()
        settle(self.window)

    def tearDown(self):
        self.transport.gate.set()
        settle(self.window)
        self.window.close()

    def open(self, key):
        self.window.show_route(key)
        settle(self.window)
        return self.window.pages[key]

    def select(self, page, row_id):
        page._reselect(row_id)
        row = page.selected()
        self.assertEqual(row["id"], row_id)
        return row


class NavigationTest(WorkspaceCase):
    def test_construction_does_not_show_unparented_launchers(self):
        shown = []

        class TopLevelMonitor(QObject):
            def eventFilter(self, widget, event):
                if event.type() == QEvent.Show and isinstance(widget, QWidget) and widget.isWindow():
                    shown.append(widget.objectName())
                return False

        monitor = TopLevelMonitor()
        self.app.installEventFilter(monitor)
        try:
            workspace = Workspace(Gateway(FixtureTransport()), self.tr, QUIET, initial_route="accounts")
            settle(workspace)
            self.assertEqual(shown, [])
            workspace.close()
        finally:
            self.app.removeEventFilter(monitor)

    def test_account_dialog_shades_the_workspace_and_restores_it_on_close(self):
        page = self.open("accounts")
        dialog = page.build_dialog(action(page, "session.sign_in"), page.rows[0])
        dialog.show()
        QTest.qWait(20)
        self.assertIs(dialog.shade.parentWidget(), self.window)
        dialog.reject()
        self.assertIsNone(dialog.shade)
        dialog.deleteLater()

    def test_every_route_loads_rows_at_both_sizes(self):
        for size in ((1280, 820), (760, 600)):
            self.window.resize(*size)
            for key in PAGES:
                with self.subTest(size=size, page=key):
                    page = self.open(key)
                    self.assertTrue(page.rows)
                    self.assertTrue(page.banner.isHidden())
                    self.assertEqual(self.window.nav.active_key(), key)
        self.assertEqual(self.window.pages["catalog"].narrow, True)

    def test_groups_open_for_the_active_route_and_registration_alias(self):
        nav = self.window.nav
        self.open("queue")
        self.assertTrue(nav.is_expanded("Registration"))
        self.assertFalse(nav.is_expanded("Study"))
        self.open("grades")
        self.assertTrue(nav.is_expanded("Study"))
        self.window.show_route("registration")
        settle(self.window)
        self.assertEqual(self.window.route, "queue")
        self.assertEqual(len(REGISTRATION), 10)
        nav.expand(None)
        self.assertTrue(nav.pill_on_group("Registration"))

    def test_overview_counts_and_workspace_search(self):
        home = self.window.home
        self.assertEqual(home.tiles["enrolled"].value.text(), "1")
        self.assertEqual(home.tiles["notices"].value.text(), "1")
        self.assertIn("Demo profile", home.session_title.full_text())
        home.search.setText("queue")
        visible = [entry.text() for _label, _grid, entries in home.groups for entry in entries if not entry.isHidden()]
        self.assertEqual(visible, ["Registration queue"])
        home.search.setText("nothing like this")
        self.assertFalse(home.empty.isHidden())
        home.search.setText("queue")
        home._open_first()
        settle(self.window)
        self.assertEqual(self.window.route, "queue")


class ListStateTest(WorkspaceCase):
    def test_filters_narrow_rows_and_hide_empty_course_groups(self):
        catalog = self.open("catalog")
        self.assertEqual(catalog.table.topLevelItemCount(), 2)
        catalog.set_filters(open_only=True, hide_conflicts=True)
        settle(self.window)
        self.assertEqual([row["id"] for row in catalog.rows], ["sec-1", "sec-3"])
        self.assertEqual(catalog.table.topLevelItem(0).childCount(), 1)
        self.assertIn("2", catalog.filters_button.text())
        catalog.search.setText("statistics")
        catalog.refresh()
        settle(self.window)
        self.assertEqual(catalog.table.topLevelItemCount(), 1)
        catalog.search.setText("no such course")
        catalog.refresh()
        settle(self.window)
        self.assertEqual(catalog.rows, [])
        self.assertIn("No matching records", catalog.overlay.message())
        catalog.reset_filters()
        settle(self.window)
        self.assertEqual(len(catalog.rows), 3)

    def test_failed_list_shows_retryable_error_then_recovers(self):
        self.transport.failing.add("grades.list")
        self.window.show_route("grades")
        settle(self.window)
        page = self.window.pages["grades"]
        self.assertEqual(page.banner.tone(), "error")
        self.assertIn("unavailable", page.banner.message())
        self.assertFalse(page.overlay.isHidden())
        self.transport.failing.clear()
        page.banner.action.click()
        settle(self.window)
        self.assertTrue(page.banner.isHidden())
        self.assertEqual(len(page.rows), 2)

    def test_stale_response_is_discarded(self):
        catalog = self.open("catalog")
        self.transport.gate.clear()
        catalog.search.setText("slow")
        catalog.refresh()
        catalog.search.setText("statistics")
        catalog.refresh()
        self.assertTrue(wait_for(lambda: [row["id"] for row in catalog.rows] == ["sec-3"]))
        self.transport.gate.set()
        settle(self.window)
        self.assertEqual([row["id"] for row in catalog.rows], ["sec-3"])
        self.assertFalse(catalog.loading)

    def test_account_switch_drops_loaded_rows_and_late_results(self):
        catalog = self.open("catalog")
        self.transport.gate.clear()
        catalog.search.setText("slow")
        catalog.refresh()
        self.window.invalidate_pages()
        self.transport.gate.set()
        settle(self.window)
        self.assertEqual(catalog.rows, [])

    def test_schedule_grid_and_compact_agenda(self):
        weekly = self.open("weekly")
        self.assertEqual(len(weekly.grid.blocks()), 3)
        weekly.grid.select_index(0)
        self.assertEqual(weekly.selected()["course"], "Design Methods")
        weekly.week.setValue(9)
        settle(self.window)
        self.assertEqual(weekly.rows, [])
        weekly.week.setValue(7)
        settle(self.window)
        self.window.resize(760, 600)
        QTest.qWait(30)
        self.assertTrue(weekly.narrow)
        self.assertEqual(weekly.table.rowCount(), 3)
        preview = self.open("preview")
        preview.set_filters(plan_id="plan-1")
        settle(self.window)
        self.assertEqual(sorted(row["state"] for row in preview.rows), ["Confirmed", "Planned"])


class ActionTest(WorkspaceCase):
    def test_action_needs_confirmation_and_cancel_sends_nothing(self):
        catalog = self.open("catalog")
        self.select(catalog, "sec-1")
        seen = []
        original = views.ActionDialog.exec_
        views.ActionDialog.exec_ = lambda dialog: seen.append(dialog.windowTitle()) or QDialog.Rejected
        try:
            before = len(self.transport.operations)
            catalog.run_action(action(catalog, "favorites.add"))
            settle(self.window)
        finally:
            views.ActionDialog.exec_ = original
        self.assertEqual(seen, ["Add to favorites"])
        self.assertEqual(self.transport.operations[before:], [])

    def test_confirmed_action_reports_success_and_updates_lists(self):
        catalog = self.open("catalog")
        self.select(catalog, "sec-3")
        original = views.ActionDialog.exec_
        views.ActionDialog.exec_ = lambda dialog: QDialog.Accepted
        try:
            catalog.run_action(action(catalog, "favorites.add"))
            settle(self.window)
        finally:
            views.ActionDialog.exec_ = original
        self.assertEqual(notice(self.window).tone, "success")
        self.assertIn("Add to favorites", notice(self.window).title.text())
        self.assertEqual(len(self.open("favorites").rows), 2)

    def test_rejected_submission_shows_reason_and_changes_nothing(self):
        catalog = self.open("catalog")
        row = self.select(catalog, "sec-2")
        dialog = catalog.build_dialog(action(catalog, "registration.submit"), row)
        self.assertIn("likely to be rejected", " ".join(label.text() for label in dialog.findChildren(type(dialog.error))))
        dialog.deleteLater()
        catalog.send_action(action(catalog, "registration.submit"), {"section_id": "sec-2"}, row,
                            "Submit enrollment").fire()
        settle(self.window)
        self.assertEqual(notice(self.window).tone, "error")
        self.assertIn("full or conflicts", notice(self.window).text_detail)
        self.assertEqual(len(self.open("enrolled").rows), 1)

    def test_accepted_submission_is_checked_separately_before_completion(self):
        catalog = self.open("catalog")
        row = self.select(catalog, "sec-3")
        catalog.send_action(action(catalog, "registration.submit"), {"section_id": "sec-3"}, row,
                            "Submit enrollment").fire()
        self.assertTrue(wait_for(lambda: notice(self.window) and "accepted" in notice(self.window).title.text()))
        self.assertTrue(notice(self.window).pending)
        self.assertNotIn("registration.status", self.transport.operations)
        self.assertTrue(wait_for(lambda: notice(self.window).tone == "success" and not notice(self.window).pending))
        self.assertIn("job-", notice(self.window).title.text())
        self.assertEqual(self.transport.operations.count("registration.submit"), 1)
        self.assertGreaterEqual(self.transport.operations.count("registration.status"), 1)
        self.assertEqual(len(self.open("enrolled").rows), 2)

    def test_multistep_verification_is_guided(self):
        accounts = self.open("accounts")
        row = self.select(accounts, "acct-1")
        buttons = {spec["id"]: entry for entry, spec in accounts.action_buttons}
        self.assertFalse(buttons["session.send_code"].isEnabled())
        accounts.send_action(action(accounts, "session.sign_in"),
                             {"account_id": "acct-1", "login": "demo", "secret": "example"}, row, "Sign in")
        settle(self.window)
        self.assertEqual(accounts.banner.action.text(), "Send verification code")
        self.select(accounts, "acct-1")
        self.assertTrue(buttons["session.send_code"].isEnabled())
        self.assertFalse(buttons["session.verify"].isEnabled())
        challenge = accounts.challenge["acct-1"]["challenge_id"]
        dialog = accounts.build_dialog(action(accounts, "session.send_code"), accounts.selected())
        self.assertEqual(dialog.fields["challenge_id"].value(), challenge)
        self.assertTrue(dialog.fields["challenge_id"].input.isReadOnly())
        self.assertEqual(dialog.fields["image_answer"].input.echoMode(), QLineEdit.Password)
        dialog.deleteLater()
        accounts.send_action(action(accounts, "session.send_code"),
                             {"account_id": "acct-1", "challenge_id": challenge, "image_answer": "wrong"},
                             accounts.selected(), "Send verification code")
        settle(self.window)
        self.assertEqual(notice(self.window).tone, "error")
        accounts.send_action(action(accounts, "session.send_code"),
                             {"account_id": "acct-1", "challenge_id": challenge, "image_answer": "DESK"},
                             accounts.selected(), "Send verification code")
        settle(self.window)
        self.assertEqual(accounts.banner.action.text(), "Verify code")
        self.select(accounts, "acct-1")
        self.assertTrue(buttons["session.verify"].isEnabled())
        accounts.send_action(action(accounts, "session.verify"),
                             {"account_id": "acct-1", "challenge_id": challenge, "code": "123456"},
                             accounts.selected(), "Verify code")
        settle(self.window)
        self.assertEqual(self.select(accounts, "acct-1")["status"], "Connected")
        self.assertEqual(accounts.challenge, {})
        self.assertFalse(buttons["session.verify"].isEnabled())

    def test_dialog_validates_required_text_and_offers_plans_by_name(self):
        plans = self.open("plans")
        dialog = plans.build_dialog(action(plans, "plans.create"), None)
        dialog.accept()
        self.assertFalse(dialog.error.isHidden())
        self.assertNotEqual(dialog.result(), QDialog.Accepted)
        dialog.fields["name"].input.setText("Priority")
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.Accepted)
        self.assertEqual(dialog.values()["name"], "Priority")
        dialog.deleteLater()
        catalog = self.open("catalog")
        row = self.select(catalog, "sec-3")
        captured = {}
        original = views.ActionDialog.exec_
        views.ActionDialog.exec_ = lambda dialog: captured.update(dialog.values()) or QDialog.Accepted
        try:
            catalog.run_action(action(catalog, "plans.add_section"))
            settle(self.window)
            settle(self.window)
        finally:
            views.ActionDialog.exec_ = original
        self.assertEqual(captured, {"plan_id": "plan-1"})
        self.assertIn("sec-3", self.open("plans").rows[0]["section_ids"])

    def test_destructive_action_is_guarded_and_disabled_when_not_allowed(self):
        self.transport.rows["enrolled"][0]["can_withdraw"] = False
        enrolled = self.open("enrolled")
        row = self.select(enrolled, "enr-1")
        entry = next(entry for entry, spec in enrolled.action_buttons if spec["id"] == "registration.withdraw")
        self.assertFalse(entry.isEnabled())
        self.assertIn("cannot be withdrawn", entry.toolTip())
        self.assertEqual(entry.property("variant"), "danger")
        dialog = enrolled.build_dialog(action(enrolled, "registration.withdraw"), row)
        self.assertEqual(dialog.confirm.property("variant"), "danger")
        self.assertFalse(dialog.confirm.isDefault())
        dialog.deleteLater()


class AppearanceTest(WorkspaceCase):
    def tearDown(self):
        self.window.set_appearance(QUIET)
        super().tearDown()

    def test_settings_apply_live_and_every_page_opens_dark_icon_only(self):
        light_surface = Color.SURFACE
        self.window.show_route("settings")
        settings = self.window.settings
        settings.mode_buttons["dark"].click()
        settings.swatches[ACCENT_PRESETS["Plum"]].click()
        self.window.toggle_sidebar()
        self.assertEqual(self.window.appearance,
                         Appearance(mode="dark", accent=ACCENT_PRESETS["Plum"], nav_labels=False, animations=False))
        self.assertNotEqual(Color.SURFACE, light_surface)
        self.assertEqual(self.window.rail.width(), RAIL_ICONS)
        for key in PAGES:
            with self.subTest(page=key):
                self.assertTrue(self.open(key).rows)
        settings.default_button.click()
        self.assertEqual(self.window.appearance, Appearance())
        self.assertTrue(Motion.enabled)

    def test_density_text_size_and_persistence(self):
        self.window.set_appearance(Appearance(density="spacious", corners="round", text_size=15, animations=False))
        self.assertEqual((Metrics.ROW_HEIGHT, Metrics.RADIUS, Metrics.FONT_SIZE), (38, 9, 15))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "appearance.json"
            window = Workspace(Gateway(FixtureTransport()), self.tr, appearance_path=path)
            window.set_appearance(Appearance(mode="dark", animations=False))
            settle(window)
            window.close()
            self.assertEqual(load_appearance(path).mode, "dark")

    def test_accents_keep_contrast_and_icons_resolve(self):
        for mode in ("light", "dark"):
            for accent in (*ACCENT_PRESETS.values(), "#ffe680", "#101010"):
                palette = derive_palette(Appearance(mode=mode, accent=accent))
                with self.subTest(mode=mode, accent=accent):
                    self.assertGreaterEqual(contrast_ratio(palette["ON_ACCENT"], palette["ACCENT"]), 4.5)
                    self.assertGreaterEqual(contrast_ratio(palette["TEXT"], palette["NAV_SELECT"]), 7)
        if icons.available():
            for key in {**icons.NAMES, **icons.LUCIDE}:
                with self.subTest(icon=key):
                    self.assertFalse(icons.make_icon(key).isNull())
            for spec in PAGES.values():
                for name in (spec["icon"], *(item["icon"] for item in spec["actions"])):
                    self.assertIn(name, {**icons.NAMES, **icons.LUCIDE})


class StableInterfaceTest(unittest.TestCase):
    def test_locale_keeps_every_baseline_key_and_covers_new_text(self):
        locale = json.loads((ROOT / "locale.en.json").read_text(encoding="utf-8"))
        baseline = json.loads((Path(__file__).with_name("baseline_locale_keys.json")).read_text(encoding="utf-8"))
        self.assertEqual([key for key in baseline if key not in locale], [])
        for key in ("confirm.registration.submit", "status.working", "result.job_completed", "settings.appearance"):
            self.assertIn(key, locale)

    def test_values_are_formatted_for_reading_without_changing_data(self):
        tr = Translator()
        self.assertEqual(views.display(tr, "2030-10-18T12:00:00Z", "starts_at"), "2030-10-18 12:00 UTC")
        self.assertEqual(views.display(tr, None), "Not set")
        self.assertEqual(views.display(tr, -6.5, "amount"), "-6.50")
        self.assertEqual(views.display(tr, 3.3, "points"), "3.3")
        self.assertEqual(views.display(tr, ["sec-1", "sec-2"]), "sec-1, sec-2")
        self.assertEqual(views.tone_for("status", "Completed")[0], "ok")
        self.assertEqual(views.tone_for("conflict", True)[0], "conflict")
        self.assertIsNone(views.tone_for("course", "Design"))

    def test_presentation_code_never_names_the_fixture_provider(self):
        for path in (ROOT / "desktop_ui").glob("*.py"):
            if path.name != "fixtures.py":
                self.assertNotIn("fixtures", path.read_text(encoding="utf-8").replace("wire_fixtures", ""), path.name)


if __name__ == "__main__":
    unittest.main()
