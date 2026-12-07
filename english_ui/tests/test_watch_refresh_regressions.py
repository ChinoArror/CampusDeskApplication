"""Watch refresh reads and fresh scan tokens."""
from unittest.mock import Mock
from test_watch_activity import WatchCase, BATCH, T0
from test_ui_extensions import UICase

class WatchRefreshTests(WatchCase):
    def test_explicit_reenable_resumes_an_auth_paused_scheduler(self):
        self.watch()
        scheduler = self.scheduler()
        scheduler.alive = Mock(return_value=True)
        scheduler.retry_after = float("inf")
        scheduler.blocked_reason = "Authorization required"
        scheduler.next_scan["math101-a"] = T0 + 120
        self.provider.automation.scheduler = scheduler
        self.provider.automation._start(self.client, (self.account, BATCH))
        self.assertEqual(scheduler.retry_after, 0)
        self.assertIsNone(scheduler.blocked_reason)
        self.assertFalse(scheduler.next_scan)

    def test_watch_list_does_not_bootstrap_a_second_client(self):
        self.watch()
        self.provider.selection = Mock(side_effect=AssertionError("unexpected token refresh"))
        params = {"keyword": "", "cursor": None, "limit": 40}
        for _ in range(3):
            result = self.provider.automation.call("watchlist.list", params)
            self.assertTrue(result["ok"])
        self.provider.selection.assert_not_called()

    def test_capacity_scan_refreshes_a_stale_business_token(self):
        self.watch()
        scheduler = self.scheduler()
        original_bootstrap = self.client.bootstrap
        original_list = self.client.list_courses
        state = {"valid": False}
        def bootstrap():
            state["valid"] = True
            return original_bootstrap()
        def list_courses(*args, **kwargs):
            if not state["valid"]:
                from app.selection.client import SelectionAuthRequired
                raise SelectionAuthRequired("synthetic stale token")
            return original_list(*args, **kwargs)
        self.client.bootstrap = bootstrap
        self.client.list_courses = list_courses
        scheduler.tick(now=T0)
        record = self.store.list(self.account, BATCH, "watch")[0]["data"]
        self.assertEqual(record["state"], "full")
        self.assertEqual(record["last_success_at"], T0)

class WatchPageRefreshTests(UICase):
    def test_generic_live_refresh_does_not_refetch_the_watch_table(self):
        page = self.open("watchlist")
        page.fetch = Mock()
        page._live_refresh(page.generation)
        page.fetch.assert_not_called()
        page.status_timer.stop()
