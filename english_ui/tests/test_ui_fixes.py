"""UI-01 to UI-12, VPN-01 and the S13 canvas, driven through the real window offscreen."""

import enum
import gc
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QDate, QPoint, QPointF, QRect, Qt  # noqa: E402
from PyQt5.QtGui import QColor  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import (  # noqa: E402
    QAbstractScrollArea, QApplication, QComboBox, QLabel, QStatusBar, QToolButton, QWidget,
)

from app.selection.client import SelectionCategoryClosed  # noqa: E402
from desktop_ui import theme, views  # noqa: E402
from desktop_ui.chrome import ModalPanel, sync_sidebar_toggle  # noqa: E402
from desktop_ui.datetime_picker import DateTimeField, DateTimePanel  # noqa: E402
from desktop_ui.details import detail_tags, meeting_tags  # noqa: E402
from desktop_ui.notifications import NOTICE_WIDTH  # noqa: E402
from desktop_ui.shell_pages import SettingsPage  # noqa: E402
from desktop_ui.widgets import CheckBox, Switch  # noqa: E402
from test_ui_extensions import UICase as BaseUICase, settle, wait_for  # noqa: E402

CAMPUS = ZoneInfo("Asia/Shanghai")


class UICase(BaseUICase):
    """Deletes each window deterministically so no Qt object outlives its test."""

    def tearDown(self):
        page = self.window.pages.get("queue")
        if page is not None and hasattr(page, "live_timer"):
            page.live_timer.stop()
            page.save_timer.stop()
        super().tearDown()
        self.window.deleteLater()
        QTest.qWait(20)
        gc.collect()
        QTest.qWait(20)


class CatalogFilterTests(UICase):
    def catalog(self):
        self.window.show_route("catalog")
        settle(self.window)
        page = self.window.pages["catalog"]
        page.filters_button.setChecked(True)
        return page

    def assert_filters_fully_shown(self, catalog):
        panel = catalog.filter_panel
        widget = panel.parentWidget()
        while widget is not None:
            self.assertNotIsInstance(widget, QAbstractScrollArea, "the filters never sit in a scrolling area")
            widget = widget.parentWidget()
        self.assertGreaterEqual(panel.height(), panel.sizeHint().height(), "no filter row is clipped")
        fields = list(catalog.filter_inputs.values()) + list(catalog.option_inputs.values())
        for field in fields:
            widget = field.widget
            self.assertTrue(widget.isVisible(), field.name if hasattr(field, "name") else widget)
            top_left = widget.mapTo(panel, QPoint(0, 0))
            self.assertLessEqual(top_left.y() + widget.height(), panel.height(), "the field fits inside the panel")
        self.assertLessEqual(panel.geometry().bottom(), catalog.filter_footer.geometry().top(),
                             "the filters never overlap Apply")
        self.assertTrue(catalog.apply_button.isVisible() and catalog.reset_button.isVisible())
        self.assertGreater(catalog.table.height(), 60, "the results list keeps room below the filters")

    def test_ui01_filters_are_fully_shown_without_a_scroll_bar(self):
        catalog = self.catalog()
        settle(self.window)
        self.assertFalse(catalog.filter_panel.isAncestorOf(catalog.apply_button))
        self.assertTrue(catalog.filter_footer.isVisible())
        self.assert_filters_fully_shown(catalog)
        combo = catalog.filter_inputs["category"].input
        combo.setCurrentIndex(combo.findData("XGXK"))
        self.assertTrue(wait_for(lambda: catalog.option_inputs))
        settle(self.window)
        QTest.qWait(50)
        self.assert_filters_fully_shown(catalog)
        for size in ((760, 600), (740, 560)):
            self.window.resize(*size)
            settle(self.window)
            QTest.qWait(80)
            self.assertTrue(catalog.narrow)
            self.assert_filters_fully_shown(catalog)
            catalog._reselect("cs201-2")
            settle(self.window)
            QTest.qWait(50)
            self.assert_filters_fully_shown(catalog)
        # The longest category filter set (five dependent filters) at the smallest window size.
        combo.setCurrentIndex(combo.findData("FAWKC"))
        self.assertTrue(wait_for(lambda: len(catalog.option_inputs) == 5))
        settle(self.window)
        QTest.qWait(50)
        self.assert_filters_fully_shown(catalog)
        self.assertEqual(combo.toolTip(), combo.currentText())
        catalog.filters_button.setChecked(False)
        settle(self.window)
        self.assertTrue(catalog.detail.isVisible(), "the details return once the filters close")

    def test_ui02_draft_differs_from_applied_until_apply(self):
        catalog = self.catalog()
        sent = []
        original = self.router.__call__

        def record(request):
            if request["operation"] == "catalog.list":
                sent.append(dict(request["params"]))
            return original(request)

        self.window.gateway.transport = record
        combo = catalog.filter_inputs["category"].input
        self.assertTrue(wait_for(lambda: combo.findData("XGXK") > 0))
        before = {row["id"] for row in catalog.rows}
        combo.setCurrentIndex(combo.findData("XGXK"))
        self.assertTrue(catalog.has_pending_filters())
        self.assertIn("not applied", catalog.pending_label.text())
        self.assertEqual(catalog.apply_button.property("variant"), "primary")
        self.assertEqual({row["id"] for row in catalog.rows}, before, "rows still match the applied query")
        catalog.apply_filters()
        settle(self.window)
        self.assertEqual(sent[-1]["category"], "XGXK")
        self.assertTrue(catalog.rows)
        self.assertTrue(all(row["category_id"] == "XGXK" for row in catalog.rows))
        self.assertEqual(catalog.meta["scope"], ["XGXK"])
        self.assertFalse(catalog.has_pending_filters())
        self.assertEqual(catalog.pending_label.text(), "")
        # A late response from an older query is ignored.
        generation = catalog.generation
        catalog.generation += 1
        catalog.generation = generation
        catalog.reset_filters()
        settle(self.window)
        catalog.set_filters(open_only=True, hide_conflicts=True)
        settle(self.window)
        ids = {row["id"] for row in catalog.rows}
        self.assertIn("gen-43-1", ids, "a match from a later general-education page is kept")
        self.assertIn("pe120-1", ids, "a match from another category is kept")
        self.assertTrue(all(views.section_full(row) is False and not row["conflict"] for row in catalog.rows))

    def test_ui07_closed_category_is_one_quiet_message(self):
        catalog = self.catalog()
        client = self.router.client("acct-1")
        client.summary.append({"type": "FXKC", "typeName": "Minor program courses"})
        original = client.list_courses

        def list_courses(category, **options):
            if category == "FXKC":  # Replays the known closed minor-program response.
                raise SelectionCategoryClosed("Minor program courses are closed.")
            return original(category, **options)

        client.list_courses = list_courses
        before = len(self.window.notices.notices)
        catalog.set_filters(category="FXKC")
        settle(self.window)
        self.assertTrue(catalog.banner.isVisible())
        self.assertEqual(catalog.banner.tone(), "warn")
        self.assertFalse(catalog.banner.action.isVisible(), "a closed category offers no retry")
        self.assertEqual(len(self.window.notices.notices), before, "no duplicate toast")
        catalog.set_filters(category="")
        settle(self.window)
        self.assertFalse(catalog.banner.isVisible())
        self.assertTrue(catalog.rows, "all-category search still returns the other categories")

    def test_ui07_unexpected_read_failure_is_an_error_with_one_retry(self):
        catalog = self.catalog()
        before = len(self.window.notices.notices)
        self.router.client("acct-1").failing_pages.add(("TJKC", 0))
        catalog.set_filters(category="TJKC")
        settle(self.window)
        self.assertEqual(catalog.banner.tone(), "error")
        self.assertEqual(catalog.banner.action.text(), "Try again")
        self.assertEqual(len(self.window.notices.notices), before)
        self.router.client("acct-1").failing_pages.clear()
        catalog.banner.action.click()
        settle(self.window)
        self.assertFalse(catalog.banner.isVisible())


class ControlTests(UICase):
    def test_ui03_checkbox_ring_fits_at_the_left_edge(self):
        host = QWidget()
        box = CheckBox("Left edge", host)
        box.move(0, 0)
        box.resize(box.sizeHint())
        host.resize(200, 40)
        host.show()
        box.setFocus(Qt.TabFocusReason)
        QTest.qWait(30)
        self.assertGreaterEqual(CheckBox.INSET - 2.5 - 0.75, 0, "the whole ring is inside the widget")
        for checked in (False, True):
            box.setChecked(checked)
            image = box.grab().toImage()
            accent = QColor(theme.Color.ACCENT_DEEP)
            column = [QColor(image.pixel(0, y)) for y in range(image.height())]
            inner = [QColor(image.pixel(1, y)) for y in range(image.height())]
            self.assertTrue(any(abs(color.red() - accent.red()) + abs(color.green() - accent.green()) < 120
                                and color.alpha() > 0 for color in column + inner))
        QTest.keyClick(box, Qt.Key_Space)
        self.assertFalse(box.isChecked())
        host.close()
        host.deleteLater()

    def test_ui04_switch_has_no_state_words_and_stays_accessible(self):
        switch = Switch("Animations", "On", "Off")
        metrics = switch.fontMetrics()
        self.assertEqual(switch.sizeHint().width(),
                         Switch.TRACK_WIDTH + 6 + metrics.horizontalAdvance("Animations") + Switch.GAP)
        switch.show()
        switch.setFocus()
        QTest.keyClick(switch, Qt.Key_Space)
        self.assertTrue(switch.isChecked())
        self.assertTrue(switch.isCheckable())
        self.assertEqual(switch.text(), "Animations")
        switch.close()
        switch.deleteLater()

    def test_ui05_no_outer_focus_ring_on_content_views(self):
        sheet = QApplication.instance().styleSheet()
        self.assertNotIn(f"QTreeWidget:focus, QTableWidget:focus, QListWidget#picker:focus {{ border: 1px solid "
                         f"{theme.Color.ACCENT}", sheet)
        self.assertIn("QTreeView::item:selected:focus", sheet)
        self.window.show_route("catalog")
        settle(self.window)
        table = self.window.pages["catalog"].table
        table.setFocus()
        QTest.keyClick(table, Qt.Key_Down)
        self.assertTrue(table.currentItem() is not None)

    def test_ui08_nested_picker_has_no_shade_year_list_today_and_cancel(self):
        outer = ModalPanel(self.window, "Schedule run")
        outer.show()
        QTest.qWait(30)
        field = DateTimeField("2030-09-01T10:11:12+08:00", outer.card)
        outer.content.addWidget(field)
        panel = DateTimePanel(field, datetime(2030, 9, 1, 10, 11, 12, tzinfo=CAMPUS))
        panel.show()
        QTest.qWait(30)
        self.assertIsNone(panel.shade, "no second shade over the outer panel")
        calendar = panel.calendar
        self.assertIsNotNone(calendar.year_button)
        QTest.mouseClick(calendar.year_button, Qt.LeftButton)
        self.assertTrue(calendar.years.isVisible())
        item = next(calendar.years.item(index) for index in range(calendar.years.count())
                    if calendar.years.item(index).data(Qt.UserRole) == 2032)
        calendar.years._choose(item)
        self.assertEqual(calendar.yearShown(), 2032)
        self.assertEqual(calendar.selectedDate().year(), 2032)
        panel.select_today()
        today = datetime.now(CAMPUS)
        value = panel.value()
        self.assertEqual((value.year, value.month, value.day), (today.year, today.month, today.day))
        self.assertEqual((value.hour, value.minute, value.second), (10, 11, 12))
        self.assertEqual(value.utcoffset().total_seconds(), 8 * 3600)
        panel.reject()
        self.assertEqual(field.value(), "2030-09-01T10:11:12+08:00", "Cancel keeps the previous value")
        calendar.years.hide()
        panel.deleteLater()
        outer.reject()
        outer.deleteLater()
        QTest.qWait(20)

    def test_ui10_sidebar_toggle_states(self):
        holder = SimpleNamespace(appearance=SimpleNamespace(nav_labels=True), sidebar_toggle=QToolButton())
        sync_sidebar_toggle(holder)
        self.assertEqual(holder.sidebar_toggle.accessibleName(), "Collapse sidebar")
        self.assertIn("Ctrl+B", holder.sidebar_toggle.toolTip())
        expanded_icon = holder.sidebar_toggle.icon().cacheKey()
        holder.appearance.nav_labels = False
        sync_sidebar_toggle(holder)
        self.assertEqual(holder.sidebar_toggle.accessibleName(), "Expand sidebar")
        self.assertNotEqual(holder.sidebar_toggle.icon().cacheKey(), expanded_icon)

    def test_ui11_keep_alive_interval_sits_under_its_switch(self):
        class Interval(enum.Enum):
            FIVE = 5
            FIFTEEN = 15

        def setting(value):
            return SimpleNamespace(value=value)

        cfg = SimpleNamespace(keepSessionOnExit=setting(True), sessionKeepAliveEnabled=setting(True),
                              sessionKeepAliveInterval=setting(Interval.FIFTEEN), set=Mock())
        settings = self.window.settings
        store = SimpleNamespace(value=lambda *args, **kwargs: False, setValue=Mock())
        settings.add_session_settings(cfg, store, Mock(), Mock())
        layout = settings.preferences_layout
        widgets = [layout.itemAt(index).widget() for index in range(layout.count())]
        keep = next(index for index, widget in enumerate(widgets)
                    if isinstance(widget, Switch) and widget.text() == "Keep sessions active in the background")
        row = widgets[keep + 1]
        self.assertIn("Keep-alive interval", [label.text() for label in row.findChildren(QLabel)])
        self.assertIs(row.findChildren(QLabel)[0].buddy(), settings.keep_alive_interval)
        self.assertEqual(settings.keep_alive_interval.currentData(), Interval.FIFTEEN)
        explanation = next(widget for widget in widgets if isinstance(widget, QLabel) and
                           widget.text().startswith("Credentials are stored"))
        self.assertTrue(explanation.wordWrap())


class NotificationTests(UICase):
    def test_ui06_compact_notice_counts_down_continuously(self):
        notice = self.window.toast("Saved", "Short detail", "success", timeout_ms=6000)
        self.assertEqual(notice.width(), NOTICE_WIDTH)
        start = notice.progress.value()
        notice.advance(37)  # Not a multiple of any tick: the bar follows elapsed time exactly.
        self.assertEqual(notice.remaining_ms, 6000 - 37)
        self.assertEqual(notice.progress.value(), round((6000 - 37) / 6000 * notice.progress.maximum()))
        self.assertLess(notice.progress.value(), start)
        notice.dismiss()

    def test_ui06_verified_enrollment_title_course_and_secondary_withdraw(self):
        self.window.show_route("catalog")
        page = self.window.pages["catalog"]
        settle(self.window)
        page.set_filters(category="TJKC")
        settle(self.window)
        row = next(row for row in page.rows if row["id"] == "math101-b")
        action = next(item for item in page.spec["actions"] if item["id"] == "registration.submit")
        with patch.dict(views.DEFERRED_ACTIONS, {}, clear=True):
            page.send_action(action, {"section_id": "math101-b"}, row, "Submit enrollment")
            settle(self.window)
        notice = next(item for item in self.window.notices.notices if item.title.text() == "Enrollment confirmed")
        self.assertEqual(notice.detail.text(), "MATH-101 Calculus I · Section B")
        self.assertEqual([button.text() for button in notice.action_buttons], ["Withdraw…"])
        self.assertNotEqual(notice.action_buttons[0].property("variant"), "primary")


class DetailTests(unittest.TestCase):
    def test_ui09_tags_replace_key_value_dumps(self):
        tr = lambda key, default, **kwargs: default.format(**kwargs)  # noqa: E731
        row = {"id": "math101-a", "course_id": "MATH-101", "code": "MATH-101", "course": "Calculus I",
               "section": "A", "teacher": "Morgan Hale", "credits": 4.0, "category": "Program courses",
               "meeting": "1-16 weeks Mon 3-4 periods Room 301; 1-8 odd weeks Wed 5-6 periods Lab 2",
               "capacity": 40, "enrolled": 40, "batch": "SYN-R2", "category_id": "TJKC", "notes": None,
               "fetched_at": "2030-09-01T01:00:00+00:00"}
        texts = [text for text, _tone in detail_tags(tr, row, views.display, views.label_for)]
        self.assertEqual(texts[:5], ["MATH-101 · Section A", "Morgan Hale",
                                     "Monday · Periods 3–4 · Room 301 · Weeks 1–16",
                                     "Wednesday · Periods 5–6 · Lab 2 · Weeks 1–8 (odd)",
                                     "4 credits"])
        joined = " ".join(texts)
        for hidden in ("SYN-R2", "TJKC", "math101-a", "Not set", "Section ID", "Fetched"):
            self.assertNotIn(hidden, joined)
        self.assertEqual(meeting_tags("Arranged by the department"), ["Arranged by the department"])


class GroupCountTests(unittest.TestCase):
    def test_ui12_counts_plurals_precedence_and_flag_over_counts(self):
        open_flag_full_counts = {"full": False, "capacity": 80, "enrolled": 80, "conflict": False,
                                 "conflict_state": "no"}
        full = {"full": True, "capacity": 80, "enrolled": 79, "conflict": False, "conflict_state": "no"}
        unknown = {"full": None, "capacity": None, "enrolled": None, "conflict": False, "conflict_state": "unknown"}
        both = {"full": True, "capacity": 10, "enrolled": 10, "conflict": True, "conflict_state": "yes"}
        self.assertEqual(views.section_state(open_flag_full_counts), "available")
        self.assertTrue(views.flag_overrides_counts(open_flag_full_counts))
        self.assertEqual(views.group_summary(views.group_counts([open_flag_full_counts, full])),
                         "2 sections: 1 available, 1 full")
        self.assertEqual(views.group_summary(views.group_counts([unknown])), "1 section: 1 unknown")
        self.assertEqual(views.group_summary(views.group_counts([both, unknown])),
                         "2 sections: 1 full, 1 unknown", "full takes precedence over conflict")


class GroupViewTests(UICase):
    def test_ui12_group_row_spans_and_explains_the_flag(self):
        self.window.show_route("catalog")
        page = self.window.pages["catalog"]
        settle(self.window)
        page.set_filters(category="TJKC")
        settle(self.window)
        parents = [page.table.topLevelItem(index) for index in range(page.table.topLevelItemCount())]
        linear = next(item for item in parents if item.text(0).startswith("MA-210"))
        self.assertTrue(linear.isFirstColumnSpanned())
        self.assertIn("2 sections: 1 available, 1 full", linear.text(0))
        child = next(linear.child(index) for index in range(linear.childCount())
                     if linear.child(index).data(0, Qt.UserRole)["id"] == "ma210-1")
        self.assertEqual(child.text(5), "Available")
        self.assertIn("flag takes precedence", child.toolTip(4))
        self.assertTrue(all(item.childCount() for item in parents if not item.data(0, Qt.UserRole)),
                        "no empty groups")


class WindowFrameTests(UICase):
    def test_no_empty_status_bar_strip_at_the_bottom(self):
        self.assertEqual(self.window.findChildren(QStatusBar), [])
        for route in ("home", "catalog", "queue", "webvpn", "settings"):
            self.window.show_route(route)
            settle(self.window)
        self.assertEqual(self.window.findChildren(QStatusBar), [])

    def test_first_frame_fits_the_available_screen(self):
        from desktop_ui.window import place_on_screen

        class Screen:
            def __init__(self, rect):
                self.rect = rect

            def availableGeometry(self):
                return self.rect

        for rect in (QRect(0, 0, 1280, 680), QRect(1920, 0, 1706, 1018), QRect(0, 0, 3840, 2100)):
            with patch.object(QApplication, "screenAt", return_value=Screen(rect)):
                place_on_screen(self.window, 1280, 820)
            frame = self.window.frameGeometry()
            self.assertTrue(rect.contains(frame), (rect, frame))
            self.assertEqual(frame.center().x() // 4, rect.center().x() // 4)
            self.assertLessEqual(self.window.width(), 1280)


class LiveCompositionTests(UICase):
    """The owner entry point builds its window with `run_live.compose_window`; here it wraps the synthetic
    provider, so the live window is checked offline without signing in or contacting a service."""

    def setUp(self):
        super().setUp()
        import run_live
        from desktop_ui.appearance import Appearance

        self.window.close()
        self.window.deleteLater()
        self.router.active, self.router.week = "acct-1", 1
        self.window = run_live.compose_window(self.router, None, Appearance(animations=False),
                                              Path(self.folder.name) / "appearance.json", "home", Mock())
        self.window.show()
        settle(self.window)

    def test_live_window_has_the_new_pages_and_layout_fixes(self):
        from desktop_ui.webvpn_page import WebVpnPage
        from desktop_ui.workflow_editor import WorkflowPage

        window = self.window
        self.assertEqual(window.tr_text("app.local", ""), "Campus services", "the owner's wording is applied")
        screen = QApplication.primaryScreen().availableGeometry()
        self.assertTrue(screen.contains(window.frameGeometry()), "the first frame fits the screen")
        self.assertEqual(window.findChildren(QStatusBar), [])
        window.show_route("queue")
        settle(window)
        self.assertIsInstance(window.pages["queue"], WorkflowPage)
        window.show_route("webvpn")
        self.assertIsInstance(window.pages["webvpn"], WebVpnPage)
        window.resize(1280, 820)
        window.show_route("catalog")
        settle(window)
        catalog = window.pages["catalog"]
        catalog.filters_button.setChecked(True)
        settle(window)
        CatalogFilterTests.assert_filters_fully_shown(self, catalog)
        page = window.pages["queue"]
        page.live_timer.stop()
        page.save_timer.stop()


class WebVpnPageTests(UICase):
    def page(self):
        self.window.show_route("webvpn")
        return self.window.pages["webvpn"]

    def test_vpn01_generate_decode_copy_and_explicit_open(self):
        opener = Mock()
        self.window.link_opener = opener
        page = self.page()
        direct = "http://lib.example.test:8080/search?q=a%20b&next=https://other.example.test/p?x=1#top"
        page.direct.edit.setPlainText(direct)
        self.assertFalse(page.vpn.open.isEnabled())
        page.encode()
        settle(self.window)
        encoded = page.vpn.text()
        self.assertTrue(encoded.startswith("https://webvpn.campus.test/http-8080/"))
        self.assertTrue(encoded.endswith("/search?q=a%20b&next=https://other.example.test/p?x=1#top"))
        page.direct.edit.setPlainText("")
        page.decode()
        settle(self.window)
        self.assertEqual(page.direct.text(), direct)
        page.vpn.copy.click()
        self.assertEqual(QApplication.clipboard().text(), encoded)
        self.assertEqual(page.vpn.confirm.text(), "Copied")
        page.direct.copy.click()
        self.assertEqual(QApplication.clipboard().text(), direct)
        opener.assert_not_called()
        page.direct.open.click()
        opener.assert_called_once_with(direct)
        page.direct.edit.setPlainText(direct + "x")
        self.assertFalse(page.direct.open.isEnabled(), "an edited result must be converted again")
        self.assertFalse(any(direct in notice.detail.text() or direct in notice.title.text()
                             for notice in self.window.notices.notices))

    def test_vpn01_invalid_input_clears_stale_output(self):
        page = self.page()
        page.direct.edit.setPlainText("https://portal.example.test/a")
        page.encode()
        settle(self.window)
        self.assertTrue(page.vpn.text())
        page.direct.edit.setPlainText("ftp://files.example.test/")
        page.encode()
        settle(self.window)
        self.assertEqual(page.vpn.text(), "")
        self.assertEqual(page.banner.tone(), "error")
        self.assertIn("Only http and https", page.banner.message())
        page.vpn.edit.setPlainText("https://elsewhere.example.test/https/abc/")
        page.decode()
        settle(self.window)
        self.assertIn("not on the WebVPN gateway", page.banner.message())
        self.assertNotIn("elsewhere.example.test", page.banner.message())

    def test_vpn01_legacy_compatibility(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from auth import getOrdinaryUrl, getVPNUrl
        from webvpn import WebVpnCodec
        codec = WebVpnCodec.legacy()
        for url in ("https://portal.example.test/a/b?x=1&next=https://other.example.test/p?q=2#frag",
                    "http://lib.example.test:8080/search?q=a%20b", "https://plain.example.test/"):
            encoded = codec.encode(url)
            self.assertEqual(encoded, getVPNUrl(url))
            self.assertEqual(codec.decode(encoded), getOrdinaryUrl(encoded))
            self.assertEqual(codec.decode(encoded), url)


class CanvasTests(UICase):
    def open_editor(self):
        self.window.show_route("catalog")
        settle(self.window)
        for section in ("math101-a", "math101-b", "hist205-01"):
            self.window.gateway.call("pool.add", {"section_id": section}, active_account_id="acct-1")
        self.window.show_route("queue")
        page = self.window.pages["queue"]
        self.assertTrue(wait_for(lambda: page.graph is not None))
        settle(self.window)
        return page

    def flush(self, page):
        page.flush()
        settle(self.window)
        self.assertTrue(wait_for(lambda: not page.saving and not page.save_timer.isActive()))
        settle(self.window)

    def test_s13_example_is_built_on_the_canvas_and_survives_reopen(self):
        page = self.open_editor()
        self.assertEqual(page.pool_list.count(), 3)
        start = page.graph["nodes"][0]["id"]
        a = page.add_try("math101-a", QPointF(270, 0))
        h = page.add_try("hist205-01", QPointF(560, 0))
        page.connect_ports(start, "next", a)
        page.connect_ports(a, "verified", h)
        b = page.add_alternative(a, "math101-b")
        done = page.add_node("end", QPointF(850, 0), kind="completed")
        exhausted = page.add_node("end", QPointF(560, 330), kind="exhausted")
        page.connect_ports(h, "verified", done)
        page.connect_ports(b, "full", exhausted)
        when = datetime(2031, 1, 1, 9, 0, 0, tzinfo=CAMPUS).isoformat()
        page._set_soon(start, "start_at", when)
        self.flush(page)
        self.assertEqual([issue for issue in page.diagnostics if issue["level"] == "error"], [])
        self.assertTrue(page.arm_button.isEnabled())
        self.assertEqual(page.target_of(a, "full"), b)
        self.assertEqual(page.target_of(b, "verified"), h, "the alternative joins the same next step")
        self.assertTrue(any("Full → Try MATH-101 Calculus I / Section B" in line for line in page.preview))
        # Undo and redo a connection.
        page.connect_ports(a, "conflict", exhausted)
        page.undo()
        self.assertIsNone(page.target_of(a, "conflict"))
        page.redo()
        self.assertEqual(page.target_of(a, "conflict"), exhausted)
        # Keyboard: select a node and delete it, then undo.
        page.select_node(exhausted)
        QTest.keyClick(page.view, Qt.Key_Delete)
        self.assertIsNone(page.node(exhausted))
        page.undo()
        self.assertIsNotNone(page.node(exhausted))
        page.items[a].setPos(300, 20)
        page.nodes_moved()
        self.flush(page)
        stored = self.window.gateway.call("workflow.get", {"id": page.graph["id"]}, active_account_id="acct-1")
        node = next(item for item in stored["workflow"]["nodes"] if item["id"] == a)
        self.assertEqual((node["x"], node["y"]), (300, 20))
        self.assertEqual(len(stored["workflow"]["edges"]), 7)

    def test_s13_inspector_controls_survive_real_clicks_on_connected_nodes(self):
        """The retry switch on a connected Try node crashed the app when clicked (the inspector was rebuilt
        synchronously and deleted the switch inside its own mouse handler)."""
        page = self.open_editor()
        start = page.graph["nodes"][0]["id"]
        a = page.add_try("math101-a", QPointF(270, 0))
        b = page.add_try("math101-b", QPointF(560, 0))
        done = page.add_node("end", QPointF(850, 0), kind="completed")
        page.connect_ports(start, "next", a)
        page.connect_ports(a, "full", b)
        page.connect_ports(a, "verified", done)
        page.connect_ports(b, "verified", done)
        for node_id in (a, b, start):
            page.select_node(node_id)
            QTest.qWait(60)
            for _ in range(2):
                switch = page.node_scroll.widget().findChildren(Switch)[0]
                before = page.node(node_id).get("busy_retries", page.node(node_id).get("keep_awake"))
                QTest.mouseClick(switch, Qt.LeftButton, Qt.NoModifier, QPoint(12, switch.height() // 2))
                QTest.qWait(60)
                after = page.node(node_id).get("busy_retries", page.node(node_id).get("keep_awake"))
                self.assertNotEqual(before, after)
        page.select_node(a)
        QTest.qWait(60)
        combos = [combo for combo in page.node_scroll.widget().findChildren(QComboBox)
                  if combo.accessibleName() == "Conflict leads to"]
        combo = combos[0]
        combo.activated.emit(combo.findData(done))
        QTest.qWait(60)
        self.assertEqual(page.target_of(a, "conflict"), done)
        page.undo()
        QTest.qWait(60)
        self.assertIsNone(page.target_of(a, "conflict"))
        self.flush(page)

    def test_s13_blocking_checks_disable_arm(self):
        page = self.open_editor()
        page.add_node("try")
        self.flush(page)
        messages = [issue["message"] for issue in page.diagnostics if issue["level"] == "error"]
        self.assertTrue(any("exact teaching section" in message for message in messages))
        self.assertFalse(page.arm_button.isEnabled())
        self.assertGreater(page.issue_list.count(), 0)
        self.assertTrue(page.tabs.tabText(1).startswith("Plan ("))


if __name__ == "__main__":
    unittest.main()
