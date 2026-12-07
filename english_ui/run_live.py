"""Launch the English workspace with MyToolbox's campus services."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from PyQt5.QtCore import QSettings, QStandardPaths, Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QApplication, QDialogButtonBox, QLabel, QLineEdit, QMenu, QSystemTrayIcon

from desktop_ui.appearance import load_appearance
from desktop_ui.chrome import ModalPanel
from desktop_ui.gateway import Gateway, PAGES
from desktop_ui.i18n import Translator
from desktop_ui.views import default_query
from desktop_ui.window import Workspace, place_on_screen
from live_pages import register_live_pages
from registration_contract import register_registration_extension
from student_contract import register_student_extension


def account_vault(window, provider):
    from app.utils import cfg

    manager = provider.account_manager
    locked = manager.encrypted and manager.key is None
    title = "Unlock saved accounts" if locked else "Protect saved accounts"
    panel = ModalPanel(window, title)
    panel.setMinimumWidth(400)
    panel.content.addWidget(QLabel("Enter the password for the MyToolbox vault." if locked else
                                   "Set a password for your saved accounts.", wordWrap=True))
    password = QLineEdit(panel)
    password.setEchoMode(QLineEdit.Password)
    password.setPlaceholderText("Vault password")
    panel.content.addWidget(password)
    error_label = QLabel()
    panel.content.addWidget(error_label)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=panel)
    panel.content.addWidget(buttons)
    buttons.rejected.connect(panel.reject)
    if manager.encrypted and not locked:
        remove = buttons.addButton("Remove vault password", QDialogButtonBox.ActionRole)
        remove.clicked.connect(lambda: finish(remove_password=True))

    def finish(remove_password=False):
        key = password.text().encode("utf-8")
        if not key and not remove_password:
            error_label.setText("Enter a vault password.")
            return
        try:
            if locked:
                if cfg.useKeyring.value:
                    manager.extend_from_keyring(key)
                else:
                    manager.extend_from(key=key)
                manager.key = key
                provider.load_profiles()
                window.active_account_id = provider.active
                window.invalidate_pages()
                window.show_route("accounts")
            else:
                original = manager.encrypted, manager.key
                manager.encrypted, manager.key = not remove_password, None if remove_password else key
                try:
                    provider.save_profiles()
                except Exception:
                    manager.encrypted, manager.key = original
                    raise
        except Exception:
            error_label.setText("Could not unlock or update the vault. Check the password and storage settings.")
            return
        panel.accept()
    buttons.accepted.connect(finish)
    panel.exec_()
    panel.deleteLater()


def verify_reads(window, directory):
    """Exercise read-only page requests through the active account's gateway."""
    directory.mkdir(parents=True, exist_ok=True)
    results = {}
    routes = iter(("weekly", "attendance", "catalog", "enrolled", "withdrawals", "rooms", "queue", "exams", "checkins"))
    generation = window.account_generation

    def advance():
        if generation != window.account_generation:
            return
        route = next(routes, None)
        if route is None:
            window.show_route("weekly")
            return
        params = default_query(route)
        if "week" in params:
            params["week"] = window.current_week()

        def finished(data, error):
            results[route] = ({"error": error.code} if error else
                              {"records": len(data["items"]), "has_more": bool(data["next_cursor"])})
            (directory / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
            QTimer.singleShot(0, advance)

        window.request(route + ".list", params, finished)

    advance()


LIVE_MESSAGES = {
    "app.local": "Campus services",
    "action.accounts.add": "Add profile",
    "nav.accounts": "Accounts",
    "home.description": "View your schedule, attendance, registration, and campus services.",
    "field.secret": "Password",
    "confirm.session.sign_in": "Sign in to your campus account. Credentials are saved using the original MyToolbox storage settings.",
    "error.disconnected": "Sign in under Accounts and session to load campus data.",
    "error.cancelled": "Verification canceled.",
    "error.provider": "{message}",
    "error.provider_shape": "The campus service returned data in an unexpected format.",
    "error.unsupported_link": "Enter a supported campus service link.",
    "error.room_period": "Choose periods from 1 to 11 with the end period at or after the start.",
    "field.period": "Start period",
    "field.end_period": "End period",
    "error.graduate_grade_term": "Leave the term blank to view graduate grades.",
    "error.graduate_exams": "The graduate system does not publish exam schedules through this service.",
    "error.library_live_only": "Library seat availability is available for today.",
    "error.library_already_booked": "Cancel your current booking before reserving another seat.",
    "error.vault_locked": 'Open Settings \u2192 Account vault to unlock your saved accounts.',
    "error.profile_login_mismatch": "Use the login for this saved profile, or choose Add profile for a different account.",
    "error.task_dates": "Choose a start time and an end time after it.",
    "error.task_future": "Choose a start time in the future before enabling the queue.",
    "error.queue_armed": "Pause the queue before changing its courses.",
    "error.venue_slot": "This slot is no longer available. Refresh and choose an available slot.",
    "error.venue_order": "Select a reservation that can be canceled.",
    "error.venue_captcha": "Venue verification failed. Refresh and try again.",
    "error.no_learning_resource": "This activity did not return an accessible file link.",
    "result.queue_test": "The selection service responded and your enrolled list is readable.",
    "confirm.queue.configure": "Schedule the entire queue in priority order. Sections of the same course are alternatives.",
}


def compose_window(provider, prompts, appearance, appearance_path, initial_route, link_opener):
    """Build the owner's workspace window around a provider.

    The owner entry point and the offline composition test share this function, so the live window gets the
    same pages (the workflow editor, Tools > WebVPN), the same layout fixes and the same screen placement
    as the offline workspace. Nothing here signs in or contacts a service.
    """
    tr = Translator.from_file("en", Path(__file__).with_name("locale.en.json"))
    tr.messages.update(LIVE_MESSAGES)
    window = Workspace(Gateway(provider), tr, appearance, active_account_id=provider.active,
                       appearance_path=appearance_path, initial_route=initial_route, link_opener=link_opener)
    if prompts is not None:
        prompts.window = window
    window.current_week = lambda: provider.week
    place_on_screen(window)
    return window


def main():
    register_live_pages()
    register_registration_extension()
    register_student_extension()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", default="accounts", choices=("home", "registration", "settings", "webvpn", *PAGES))
    parser.add_argument("--postgraduate", action="store_true")
    parser.add_argument("--verify-after-sign-in", type=Path, metavar="OUTPUT_DIRECTORY")
    parser.add_argument("--owner-live", action="store_true", help="Enable the real account owner's live session")
    args = parser.parse_args()
    if (not args.owner_live or os.environ.get("CAMPUS_DESK_OWNER_LIVE") != "1"
            or os.environ.get("CAMPUS_DESK_OFFLINE_ROOT")):
        parser.error("Live mode is reserved for the account owner. Use run.py and check.py for offline development.")
    root = Path(sys.executable).resolve().parent if "__compiled__" in globals() else Path(__file__).resolve().parents[1]
    directory = args.verify_after_sign_in.resolve() if args.verify_after_sign_in else None
    sys.path.insert(0, str(root))
    os.chdir(root)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    with contextlib.redirect_stdout(None):
        from app.sessions.registry import registerSession
        from app.utils import SingleApplication, accounts, cfg
        from app.utils.config import TraySetting
        from live import LiveProvider
        from prompts import LoginPrompts

    app = SingleApplication([sys.argv[0]], "CampusDesk_SingleInstance_Lock")
    if app.is_already_running:
        return 0
    app.setApplicationName("MyToolbox English")

    registerSession()
    prompts = LoginPrompts()
    provider = LiveProvider(prompts, postgraduate=args.postgraduate, account_manager=accounts,
                            settings=QSettings("MyToolbox", "CampusDesk"))
    appearance_path = Path(QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)) / "appearance.json"
    window = compose_window(provider, prompts, load_appearance(appearance_path), appearance_path, args.page,
                            lambda url: QDesktopServices.openUrl(QUrl(url)))

    def session_changed(operation, result):
        if operation in ("session.sign_in", "session.refresh"):
            window.active_account_id = result["id"]
            window.invalidate_pages()
            if directory:
                QTimer.singleShot(0, lambda: verify_reads(window, directory))
        elif operation == "session.sign_out":
            window.invalidate_pages()

    window.session_changed = session_changed
    app.activation_window = window
    keep_alive_timer = QTimer(window)
    keep_alive_timer.timeout.connect(lambda: window.background(provider.keep_alive, lambda *_: None))

    def configure_keep_alive(*_):
        keep_alive_timer.stop()
        if cfg.sessionKeepAliveEnabled.value:
            keep_alive_timer.start(cfg.sessionKeepAliveInterval.value.value * 60_000)

    def check_session():
        def checked(connected, failed):
            if connected and not failed:
                window.notify("Campus session is ready.")
                if directory:
                    verify_reads(window, directory)
            else:
                window.notify("Sign in under Accounts to connect.")
        window.background(provider.prepare_current_term, checked)

    tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    if tray_available:
        tray = QSystemTrayIcon(window.windowIcon(), window)
        window.windowIconChanged.connect(tray.setIcon)
        tray.setToolTip("Campus Desk")
        tray_menu = QMenu(window)
        tray_menu.addAction("Open Campus Desk", app.activate_window)
        for route in ("weekly", "attendance", "grades", "notices"):
            def open_page(_checked=False, key=route):
                app.activate_window()
                window.show_route(key)
            tray_menu.addAction(window.title_for(route), open_page)
        tray_menu.addSeparator()
        tray_menu.addAction("Quit", app.quit)
        tray.setContextMenu(tray_menu)
        tray.activated.connect(lambda reason: app.activate_window() if reason == QSystemTrayIcon.Trigger else None)
        window.close_to_tray = lambda: tray.isVisible()
        cfg.traySetting.valueChanged.connect(lambda mode: tray.setVisible(mode == TraySetting.MINIMIZE))
        tray.setVisible(cfg.traySetting.value == TraySetting.MINIMIZE)

    def forward_notices():
        """Actionable registration outcomes become system notices (S19); in-app notices otherwise."""
        while provider.desktop_notices:
            title, detail = provider.desktop_notices.pop(0)
            if tray_available and tray.isVisible():
                tray.showMessage(title, detail, QSystemTrayIcon.Information, 8000)
            else:
                window.toast(title, detail, "info")
    notice_timer = QTimer(window)
    notice_timer.timeout.connect(forward_notices)
    notice_timer.start(2000)

    window.settings.add_session_settings(cfg, provider.settings, lambda: account_vault(window, provider), check_session,
                                         tray_available=tray_available)
    cfg.sessionKeepAliveEnabled.valueChanged.connect(configure_keep_alive)
    cfg.sessionKeepAliveInterval.valueChanged.connect(configure_keep_alive)
    cfg.keepSessionOnExit.valueChanged.connect(lambda _: window.background(provider.save_sessions, lambda *_: None))
    configure_keep_alive()
    activity_timer = QTimer(window)
    last_activity = None

    def refresh_activity():
        nonlocal last_activity
        if window.route == "activity":
            view = window.current_page()
            rows = provider.local.get("activity.list", [])
            latest = rows[0]["id"] if rows else None
            if latest != last_activity and view.cursor is None and not view.loading and not view.action_running:
                last_activity = latest
                view.refresh()

    activity_timer.timeout.connect(refresh_activity)
    activity_timer.start(2_000)
    app.aboutToQuit.connect(provider.automation.stop)
    app.aboutToQuit.connect(provider.save_sessions)
    window.show()
    if accounts.encrypted and accounts.key is None:
        QTimer.singleShot(0, lambda: account_vault(window, provider))
    elif provider.account is not None:
        QTimer.singleShot(0, check_session)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
