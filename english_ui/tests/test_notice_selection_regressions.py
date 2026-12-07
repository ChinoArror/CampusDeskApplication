"""Source selection is independent of background notice subscriptions."""

from PyQt5.QtCore import Qt

from test_ui_fixes import UICase
from test_ui_extensions import settle


class NoticeSelectionRegressions(UICase):
    def tearDown(self):
        if self.window.notice_poller:
            self.window.notice_poller.timer.stop()
        super().tearDown()

    def test_clicking_unfollowed_source_loads_its_notices_without_checkboxes(self):
        page = self.open("notices")
        library = next(page.source_list.item(i) for i in range(page.source_list.count())
                       if page.source_list.item(i).data(Qt.UserRole) == "library")
        self.assertFalse(library.flags() & Qt.ItemIsUserCheckable)
        page.source_list.setCurrentItem(library)
        settle(self.window)
        self.assertTrue(page.items)
        self.assertEqual({item["source_id"] for item in page.items}, {"library"})
        self.assertTrue(page.detail_title.text().startswith("Library"))
        sources = self.window.gateway.call("notices.sources", {}, active_account_id="acct-1")["sources"]
        self.assertFalse(next(item for item in sources if item["id"] == "library")["enabled"])

    def test_selected_source_browsing_ignores_background_subscription_rules(self):
        self.window.gateway.call("notices.update_subscriptions", {
            "enabled": [], "rules": {"library": ["never matches a title"]},
            "poll_minutes": 30, "desktop": False,
        }, active_account_id="acct-1")
        page = self.open("notices")
        page.source_list.setCurrentRow(1)
        settle(self.window)
        self.assertEqual(len(page.items), 3)
        self.assertEqual({item["source_id"] for item in page.items}, {"library"})

    def test_late_source_response_cannot_replace_new_selection(self):
        page = self.open("notices")
        pending = []
        self.window.request = lambda operation, params, callback: pending.append((params, callback))
        page.source_list.setCurrentRow(1)
        page.source_list.setCurrentRow(2)
        self.assertEqual([request[0]["source_ids"] for request in pending], [["library"], ["careers"]])
        pending[1][1]({"items": [], "errors": [], "unread": 0}, None)
        pending[0][1]({"items": [{"id": "stale"}], "errors": [], "unread": 1}, None)
        self.assertEqual(page.items, [])
        self.assertEqual(page.source_list.currentItem().data(Qt.UserRole), "careers")
