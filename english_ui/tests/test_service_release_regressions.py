"""Offline regressions for production service startup and distribution resources."""

from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from app.sessions.campus_card_session import CampusCardSession
from live import LiveProvider
from notification.source import SourceRegistry


class ServiceReleaseRegressionTest(TestCase):
    def test_card_exchange_has_a_default_client_authorization(self):
        self.assertTrue(CampusCardSession.TOKEN_BASIC_AUTH.startswith("Basic "))

    def card(self):
        session = CampusCardSession()
        session.post = Mock(return_value=SimpleNamespace(json=lambda: {"access_token": "synthetic-access-token"}))
        session._load_user_profile = Mock()
        return session

    def test_card_uses_ticket_in_cas_redirect_history_before_requesting_another(self):
        session = self.card()
        redirect = SimpleNamespace(url="https://login.xjtu.edu.cn/cas/login", headers={
            "Location": "https://ncard.xjtu.edu.cn/#/login?ticket=synthetic-ticket"})
        response = SimpleNamespace(url="https://ncard.xjtu.edu.cn/#/home", headers={}, history=[redirect])
        session._remember_login_response(response)
        session.get = Mock(side_effect=AssertionError("A fresh CAS ticket is unnecessary"))
        self.assertTrue(session._complete_login())
        self.assertEqual(session.post.call_args.kwargs["data"]["username"], "synthetic-ticket")
        self.assertEqual(session._pending_card_urls, [])

    def test_card_ticket_must_belong_to_the_exact_card_host(self):
        session = self.card()
        self.assertFalse(session._try_ticket("https://ncard.xjtu.edu.cn.example.org/?ticket=synthetic-ticket"))
        session.post.assert_not_called()

    def test_card_fresh_redirect_history_is_also_inspected(self):
        session = self.card()
        response = SimpleNamespace(url="https://ncard.xjtu.edu.cn/#/home", headers={}, history=[
            SimpleNamespace(url="https://ncard.xjtu.edu.cn/?ticket=synthetic-ticket", headers={})])
        session.get = Mock(return_value=response)
        self.assertTrue(session._complete_login())
        self.assertEqual(session.get.call_count, 1)

    def test_default_profile_label_does_not_reuse_real_name(self):
        provider = LiveProvider(None)
        account = SimpleNamespace(uuid="synthetic-profile", nickname="Sample Legal Name", session_manager=Mock())
        provider.account_manager = [account]
        with patch.object(provider, "_switch"):
            class Manager(list):
                current = None
            provider.account_manager = Manager([account])
            provider.load_profiles()
        self.assertEqual(provider.profiles[account.uuid]["label"], "DefultUser")
        self.assertEqual(account.nickname, "Sample Legal Name", "Account data is not overwritten")

    def test_notification_registry_is_included_in_build(self):
        root = Path(__file__).resolve().parents[2]
        self.assertIn("notification/sources.json=notification/sources.json", (root / "build_windows.ps1").read_text())
        self.assertGreater(len(SourceRegistry.load_bundled().sources(include_unverified=False)), 0)

    def test_facilities_error_includes_booking_service_hours(self):
        from desktop_ui.facilities_page import FacilitiesPage
        from PyQt5.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        window = Mock()
        window.error_text.return_value = "Outside booking time"
        page = FacilitiesPage(window)
        self.assertIn("08:40-21:40", page.error_text(Mock()))
        self.assertIn("UTC+08:00", page.error_text(Mock()))
        self.assertIn("Outside booking time", page.error_text(Mock()))
        page.deleteLater()
