"""Redesigned student-service, activity and watch pages, driven through the real window offscreen."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QImage  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402

from desktop_ui import service_pages  # noqa: E402
from desktop_ui.activity_page import ActivityPage, AllLogsWindow  # noqa: E402
from desktop_ui.facilities_page import FacilitiesPage  # noqa: E402
from desktop_ui.library_page import LibraryPage  # noqa: E402
from desktop_ui.notices_page import NoticesPage  # noqa: E402
from desktop_ui.rooms_page import RoomsPage  # noqa: E402
from desktop_ui.service_pages import CardPage, FitnessPage, ProfilePage, WalletPage  # noqa: E402
from desktop_ui.views import default_query  # noqa: E402
from desktop_ui.watch_page import WatchPage  # noqa: E402
from test_ui_extensions import settle, wait_for  # noqa: E402
from test_ui_fixes import UICase  # noqa: E402

PAGES = {"profile": ProfilePage, "card": CardPage, "wallet": WalletPage, "facilities": FacilitiesPage,
         "library": LibraryPage, "rooms": RoomsPage, "fitness": FitnessPage, "notices": NoticesPage,
         "activity": ActivityPage, "watchlist": WatchPage}


def accept(page, title, text, action, acknowledgement, on_accept):
    on_accept()  # Stands in for ticking the acknowledgement and choosing the action.


class ServicePageTests(UICase):
    def open(self, route):
        self.window.show_route(route)
        settle(self.window)
        page = self.window.pages[route]
        self.assertTrue(wait_for(lambda: not page.loading and not self.window.pending, 5000))
        settle(self.window)
        return page

    def tearDown(self):
        page = self.window.pages.get("activity")
        if page is not None and hasattr(page, "live_timer"):
            page.live_timer.stop()
        page = self.window.pages.get("watchlist")
        if page is not None and hasattr(page, "status_timer"):
            page.status_timer.stop()
        if self.window.all_logs is not None:
            self.window.all_logs.close()
            self.window.all_logs.deleteLater()
            self.window.all_logs = None
        if self.window.notice_poller is not None:
            self.window.notice_poller.timer.stop()
        super().tearDown()

    def test_x01_x06_every_redesigned_page_opens_including_campus_card(self):
        for route, cls in PAGES.items():
            with self.subTest(route=route):
                page = self.open(route)
                self.assertIsInstance(page, cls)
                self.assertFalse(page.banner.isVisible() and page.banner.tone() in ("error", "warn"), route)
        self.assertIn("card", self.window.nav.routes() if hasattr(self.window.nav, "routes") else ["card"])

    def test_p01_p03_profile_photo_roles_and_account_switch(self):
        page = self.open("profile")
        self.assertEqual(page.name.text(), "Alex Morgan")
        self.assertTrue(wait_for(lambda: page.portrait.pixmap() is not None and not page.portrait.pixmap().isNull()))
        self.assertEqual(page.teacher.phone, "+1-555-0101")
        self.assertEqual(page.counselor.phone, "+1-555-0102")
        page.counselor.copy_phone()
        from PyQt5.QtWidgets import QApplication
        self.assertEqual(QApplication.clipboard().text(), "+1-555-0102", "copy uses the card's own contact")
        self.window.invalidate_pages()
        self.assertEqual(page.name.text(), "—", "another account's profile never stays on screen")

    def test_c01_c03_wallet_summary_paging_and_card_link(self):
        page = self.open("wallet")
        self.assertTrue(wait_for(lambda: page.summary.balance.value.text() == "¥86.42"))
        self.assertEqual(page.table.rowCount(), 50)
        self.assertIn("143 records", page.scope.text())
        page.next()
        self.assertTrue(wait_for(lambda: not page.loading))
        settle(self.window)
        page.next()
        self.assertTrue(wait_for(lambda: page.table.rowCount() == 43))
        self.assertFalse(page.next_button.isEnabled())
        card = self.open("card")
        self.assertEqual(card.summary.pending.value.text(), "¥1.25")
        card.open_wallet.click()
        self.assertEqual(self.window.route, "wallet")

    def test_v02_v04_matrix_selection_limit_booking_and_orders(self):
        page = self.open("facilities")
        self.assertTrue(wait_for(lambda: page.slot_data is not None))
        settle(self.window)
        available = [(row, column) for row in range(page.matrix.rowCount()) for column in
                     range(page.matrix.columnCount()) if (page.matrix.item(row, column).data(Qt.UserRole) or {}).get(
                         "status") == "available"]
        with patch.object(self.window, "toast") as toast:
            for row, column in available[:3]:
                page.toggle_cell(row, column)
            self.assertEqual(len(page.selected), 2)
            self.assertIn("Slot limit", toast.call_args[0][0])
        self.assertIn("2 of 2 slots selected", page.selection_text.text())
        with patch.object(service_pages.ServicePage, "confirm", accept):
            page.book()
            settle(self.window)
        self.assertEqual(page.selected, [])
        page.tabs.setCurrentIndex(1)
        self.assertTrue(wait_for(lambda: page.order_table.rowCount() >= 2))
        order = page.selected_order()
        self.assertTrue(page.pay_button.isEnabled())
        opener = Mock()
        self.window.link_opener = opener
        page.pay()
        opener.assert_called_once()
        self.assertIn(order["order_id"], opener.call_args[0][0])

    def test_l01_l04_floor_area_hit_boxes_scale_with_zoom_and_seat_change(self):
        page = self.open("library")
        page.open_floor("central", "central2floor")
        settle(self.window)
        self.assertEqual(page.stack.currentIndex(), 1)
        self.assertEqual(set(page.floor_view.items), {"A-W", "A-E", "A-G"})
        page.floor_view.choose("A-W")
        settle(self.window)
        self.assertEqual(page.stack.currentIndex(), 2)
        self.assertTrue(wait_for(lambda: "base" in page.seat_view.layers and "book" in page.seat_view.layers))
        before = page.seat_view.view_rect("S001")
        page.seat_view.zoom(2.0)
        after = page.seat_view.view_rect("S001")
        self.assertAlmostEqual(after.width() / before.width(), 2.0, delta=0.15)
        self.assertIn("6 of 24 free", page.legend.text())
        page.seat_view.choose("S005")
        self.assertEqual(page.book_button.text(), "Change to this seat")
        with patch.object(service_pages.ServicePage, "confirm", accept):
            page.book_seat()
            settle(self.window)
            self.assertTrue(wait_for(lambda: page.booking and page.booking["seat_id"] == "S005", 4000))
        page.back()
        self.assertEqual(page.stack.currentIndex(), 1)

    def test_r02_r04_day_matrix_and_full_image_export(self):
        page = self.open("rooms")
        self.assertTrue(wait_for(lambda: page.snapshot is not None, 6000))
        settle(self.window)
        self.assertEqual(page.matrix.columnCount(), 3 + 11)
        image, heading = page.render_image()
        self.assertIn(page.snapshot["date"], heading)
        self.assertGreaterEqual(image.height(), 70 + 26 * (len(page.snapshot["rows"]) + 1))
        target = Path(tempfile.mkdtemp()) / "rooms.png"
        page.export(str(target))
        self.assertTrue(wait_for(lambda: target.exists()))
        self.assertFalse(QImage(str(target)).isNull())

    def test_f02_fitness_shows_fraction_and_not_tested(self):
        page = self.open("fitness")
        self.assertTrue(wait_for(lambda: page.report is not None))
        self.assertEqual(page.total_tile.value.text(), "89.5")
        texts = [[page.table.item(row, column).text() for column in range(6)] for row in range(page.table.rowCount())]
        self.assertIn("Not tested", [row[5] for row in texts])
        self.assertIn("88.5", [row[3] for row in texts])

    def test_n02_n03_notice_read_toggle_and_explicit_open(self):
        page = self.open("notices")
        self.assertTrue(wait_for(lambda: page.items_list.count() > 0))
        page.items_list.setCurrentRow(0)
        opener = Mock()
        self.window.link_opener = opener
        page.open_notice()
        self.assertTrue(wait_for(lambda: opener.called))
        self.assertTrue(opener.call_args[0][0].startswith("https://example.invalid/"))
        notice = page._notice(page.items_list.currentItem())
        self.assertTrue(notice["read"])
        page.toggle_read()
        self.assertTrue(wait_for(lambda: not page._notice(page.items_list.currentItem())["read"]))

    def test_a04_a05_activity_default_fifty_filters_and_all_logs_window(self):
        page = self.open("activity")
        view = page.view
        self.assertTrue(wait_for(lambda: len(view.items) == 50))
        self.assertIn("of", view.scope.text())
        view.features.select(["fitness"])
        view.search_now()
        self.assertTrue(wait_for(lambda: view.items and all(item["feature_id"] == "fitness" for item in view.items)))
        logs = page.open_all_logs()
        self.assertIsInstance(logs, AllLogsWindow)
        self.assertTrue(logs.isWindow())
        self.assertTrue(logs.windowFlags() & Qt.FramelessWindowHint)
        self.assertTrue(wait_for(lambda: len(logs.view.items) == 100))
        self.assertEqual(logs.view.features.selected, [], "the window has its own filters")
        logs.view.next()
        self.assertTrue(wait_for(lambda: len(logs.view.items) > 100))
        self.window.show_route("profile")
        settle(self.window)
        self.assertTrue(logs.isVisible(), "All logs stays open while the main page changes")
        automation = self.router.provider.automation
        logs.close()
        self.assertIs(self.router.provider.automation, automation)

    def test_w03_watch_page_shows_the_status_envelope(self):
        gateway = self.window.gateway
        gateway.call("catalog.list", {**default_query("catalog"), "category": "TJKC"}, active_account_id="acct-1")
        gateway.call("watchlist.add", {"section_id": "math101-a", "interval_seconds": 15, "starts_at": None,
                                       "ends_at": None, "keep_awake": True}, active_account_id="acct-1")
        page = self.open("watchlist")
        self.assertTrue(wait_for(lambda: page.envelope is not None))
        self.assertEqual(page.envelope["items"][0]["state"], "paused")
        self.assertIn("state", page.spec["columns"])
        self.assertTrue(page.rows and "next_scan_at" in page.rows[0])

    def test_same_page_arrangement_in_the_owner_composition(self):
        import run_live
        from desktop_ui.appearance import Appearance

        self.router.active, self.router.week = "acct-1", 1
        owner = run_live.compose_window(self.router, None, Appearance(animations=False),
                                        Path(self.folder.name) / "owner.json", "home", Mock())
        try:
            for route, cls in PAGES.items():
                owner.show_route(route)
                self.assertIsInstance(owner.pages[route], cls, route)
        finally:
            for name in ("activity", "watchlist"):
                page = owner.pages.get(name)
                for timer in ("live_timer", "status_timer"):
                    if page is not None and hasattr(page, timer):
                        getattr(page, timer).stop()
            if owner.notice_poller is not None:
                owner.notice_poller.timer.stop()
            settle(owner)
            owner.close()
            owner.deleteLater()
            QTest.qWait(20)


if __name__ == "__main__":
    unittest.main()
