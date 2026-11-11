"""Navigation, appearance, and background provider calls."""

from dataclasses import replace
from pathlib import Path

from PyQt5.QtCore import QLocale, QObject, QRunnable, QThreadPool, QTimer, Qt, pyqtSignal
from PyQt5 import sip
from PyQt5.QtGui import QCursor, QKeySequence
from PyQt5.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QShortcut, QStackedWidget, QVBoxLayout, QWidget,
)

from . import icons
from .appearance import Appearance, load_appearance, save_appearance
from .chrome import ModalPanel, WorkspaceWindow, campus_mark, configure_title_bar, refresh_title_bar, \
    sync_sidebar_toggle
from .gateway import CONTRACT, PAGES, ServiceError
from .i18n import Translator
from .motion import Motion, crossfade
from .notifications import DeferredDispatch, NotificationHost
from .shell_pages import GROUP_ICONS, SECTIONS, HomePage, SettingsPage
from .theme import apply_theme, polish_controls
from .views import WorkspacePage
from .webvpn_page import WebVpnPage
from .workflow_editor import WorkflowPage
from .activity_page import ActivityPage
from .facilities_page import FacilitiesPage
from .library_page import LibraryPage
from .notices_page import NoticePoller, NoticesPage
from .rooms_page import RoomsPage
from .service_pages import CardPage, FitnessPage, ProfilePage, WalletPage
from .watch_page import WatchPage

# Redesigned pages and the operation each one needs from the provider (student-services-1.0).
SERVICE_PAGES = {"profile": (ProfilePage, "profile.get"), "wallet": (WalletPage, "wallet.transactions"),
                 "card": (CardPage, "wallet.summary"), "facilities": (FacilitiesPage, "facilities.venues"),
                 "library": (LibraryPage, "library.campuses"), "rooms": (RoomsPage, "rooms.day"),
                 "fitness": (FitnessPage, "fitness.report"), "notices": (NoticesPage, "notices.feed"),
                 "activity": (ActivityPage, "activity.records"), "watchlist": (WatchPage, "watchlist.status")}
from .widgets import NavList, refresh_field_icons


REGISTRATION = [key for key, spec in PAGES.items() if spec["group"] == "Registration"]
SHELL_ICONS = {"home": "home", "settings": "settings", "webvpn": "webvpn"}
# Routes that are not contract list pages: key -> (group, page factory).
TOOL_ROUTES = {"webvpn": "Tools"}
RAIL_WIDE, RAIL_COMPACT, RAIL_ICONS = 212, 188, 60
COMPACT_WIDTH = 900
POLL_LIMIT = 5
POLL_INTERVAL_MS = 600
SAVE_DELAY_MS = 300
RECOLOR_DELAY_MS = 30  # Lets the restyled frame reach the screen before rows are recolored.


class Delivery(QObject):
    finished = pyqtSignal(object, object)


class RequestJob(QRunnable):
    def __init__(self, gateway, operation, params, locale, account, delivery):
        super().__init__()
        self.gateway = gateway
        self.operation = operation
        self.params = params
        self.locale = locale
        self.account = account
        self.delivery = delivery

    def run(self):
        try:
            result = self.gateway.call(self.operation, self.params, locale=self.locale,
                                       active_account_id=self.account)
        except ServiceError as error:
            self.delivery.finished.emit(None, error)
        else:
            self.delivery.finished.emit(result, None)
        finally:
            self.params = {}


class BackgroundJob(QRunnable):
    def __init__(self, task, delivery):
        super().__init__()
        self.task = task
        self.delivery = delivery

    def run(self):
        try:
            result = self.task()
        except Exception:
            self.delivery.finished.emit(None, True)
        else:
            self.delivery.finished.emit(result, False)


def place_on_screen(window, width=1280, height=820, margin=24):
    """Fit the window inside the available area of the screen under the cursor and center it there.

    Both launchers use this, so the first frame never extends past the screen edge or the taskbar,
    whatever the display scaling.
    """
    app = QApplication.instance()
    screen = app.screenAt(QCursor.pos()) or app.primaryScreen()
    if screen is None:
        window.resize(width, height)
        return
    area = screen.availableGeometry()
    room_width, room_height = max(area.width() - 2 * margin, 320), max(area.height() - 2 * margin, 240)
    window.setMinimumSize(min(window.minimumWidth(), room_width), min(window.minimumHeight(), room_height))
    # A native frame (when present) is added outside the client size; keep it on screen as well.
    frame_width = max(window.frameGeometry().width() - window.width(), 0)
    frame_height = max(window.frameGeometry().height() - window.height(), 0)
    window.resize(min(width, room_width - frame_width), min(height, room_height - frame_height))
    outer = window.frameGeometry().size()
    window.move(area.x() + max((area.width() - outer.width()) // 2, 0),
                area.y() + max((area.height() - outer.height()) // 2, 0))


class Workspace(WorkspaceWindow):
    """Presentation shell around an injected Gateway.

    `appearance_path` is optional. When given, appearance preferences are
    loaded from and saved to that local file; without it nothing is written.
    """

    def __init__(self, gateway, translator=None, appearance=None, link_opener=None, active_account_id=None,
                 appearance_path=None, initial_route="home"):
        super().__init__()
        self.gateway = gateway
        self.tr_text = translator or Translator()
        QLocale.setDefault(QLocale(self.tr_text.locale))
        self.appearance_path = Path(appearance_path) if appearance_path else None
        self.appearance = appearance or load_appearance(self.appearance_path)
        self.link_opener = link_opener
        self.active_account_id = active_account_id
        self.account_generation = 0
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.pending = set()
        self.deferred: list[DeferredDispatch] = []
        self.theme_dirty: set[str] = set()
        self.pages = {}
        self.registration_key = "catalog"
        self.route = ""
        self.compact = None
        tr = self.tr_text
        self.setWindowTitle(tr("app.name", "Campus Desk"))
        self.resize(1280, 820)
        self.setMinimumSize(740, 560)
        Motion.enabled = self.appearance.animations
        apply_theme(QApplication.instance(), self.appearance)

        root = QWidget()
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.rail = QFrame()
        self.rail.setObjectName("rail")
        rail_layout = QVBoxLayout(self.rail)
        rail_layout.setContentsMargins(0, 14, 0, 10)
        rail_layout.setSpacing(10)
        self.brand = QLabel(tr("app.name", "Campus Desk"))
        self.brand.setObjectName("brand")
        rail_layout.addWidget(self.brand)
        self.nav = NavList()
        self.nav.setAccessibleName(tr("navigation.main", "Workspace navigation"))
        self.nav.route_selected.connect(self.show_route)
        rail_layout.addWidget(self.nav, 1)
        self.footer_nav = NavList()
        self.footer_nav.setAccessibleName("Account and settings navigation")
        self.footer_nav.route_selected.connect(self.show_route)
        rail_layout.addWidget(self.footer_nav)
        shell.addWidget(self.rail)
        self.stack = QStackedWidget()
        surface = QFrame(root)
        surface.setObjectName("workspaceSurface")
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(2, 2, 0, 0)
        surface_layout.addWidget(self.stack)
        shell.addWidget(surface, 1)
        configure_title_bar(self, shell)
        # No status bar: page messages appear as notices, so an empty bar would only add a strip at the bottom.
        self.notices = NotificationHost(root)
        self.all_logs = None
        self.notice_poller = None
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self._save_appearance)
        self._fill_navigation()
        self.home = HomePage(self)
        self.settings = SettingsPage(self)
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.settings)
        QShortcut(QKeySequence("F5"), self, self._refresh_current)
        QShortcut(QKeySequence("Ctrl+F"), self, self._focus_search)
        QShortcut(QKeySequence("Ctrl+K"), self, self._find_workspace)
        QShortcut(QKeySequence("Ctrl+B"), self, self.toggle_sidebar)
        self._fit_rail()
        self.show_route(initial_route)
        if "notices.feed" in CONTRACT["operations"] and self.offers_services():
            self.notice_poller = NoticePoller(self)  # Background notice checks at the chosen interval (N02).
            self.notice_poller.start()

    def toggle_sidebar(self):
        """Collapse or expand the rail on the next paint; no theme work is involved (U04)."""
        self.appearance = replace(self.appearance, nav_labels=not self.appearance.nav_labels)
        self._fit_rail(force=True)
        sync_sidebar_toggle(self)
        self.settings.sync()
        self._schedule_save()

    def title_menus(self):
        view = QMenu(self)
        view.addAction("Toggle sidebar", self.toggle_sidebar)
        view.addAction("Refresh current page", self._refresh_current)
        view.addAction("Appearance settings", lambda: self.show_route("settings"))
        view.addSeparator()
        view.addAction("Quit Campus Desk", QApplication.instance().quit)
        help_menu = QMenu(self)
        help_menu.addAction("Keyboard shortcuts", self.show_help)
        return (("View", view), ("Help", help_menu))

    def show_help(self):
        panel = ModalPanel(self, "Keyboard shortcuts")
        panel.content.addWidget(QLabel("Ctrl+B   Toggle sidebar\nCtrl+K   Find a workspace\n"
                                       "Ctrl+F   Search the current page\nF5         Refresh"))
        panel.exec_()
        panel.deleteLater()

    # ----- navigation -----------------------------------------------------

    def _fill_navigation(self):
        self.nav.add_route("home", self.title_for("home"), SHELL_ICONS["home"])
        for group in SECTIONS:
            self.nav.add_group(group, self.tr_text("group." + group, group), GROUP_ICONS[group])
            for key, spec in PAGES.items():
                if spec["group"] == group and key != "accounts":
                    self.nav.add_route(key, self.tr_text("nav." + key, self.title_for(key)), spec["icon"], group)
            for key, route_group in TOOL_ROUTES.items():
                if route_group == group:
                    self.nav.add_route(key, self.tr_text("nav." + key, self.title_for(key)), SHELL_ICONS[key], group)
        self.footer_nav.add_route("accounts", self.tr_text("nav.accounts", "Accounts"), PAGES["accounts"]["icon"])
        self.footer_nav.add_route("settings", self.title_for("settings"), SHELL_ICONS["settings"])

    def title_for(self, key):
        defaults = {"home": "Overview", "registration": "Registration", "settings": "Settings", "webvpn": "WebVPN"}
        default = PAGES[key]["title"] if key in PAGES else defaults[key]
        return self.tr_text("page." + key, default)

    def show_route(self, key):
        """Open a page by key. "registration" opens the last registration page used."""
        if key == "registration":
            key = self.registration_key
        if key in REGISTRATION:
            self.registration_key = key
        if key in ("home", "settings"):
            page = getattr(self, key)
        elif key in TOOL_ROUTES:
            if key not in self.pages:
                self.pages[key] = WebVpnPage(self)
                self.stack.addWidget(self.pages[key])
            page = self.pages[key]
        elif key in PAGES:
            if key not in self.pages:
                # S13: the registration queue is edited as a workflow graph when the provider offers it.
                editor = key == "queue" and "workflow.list" in CONTRACT["operations"] and self.offers_workflows()
                service = SERVICE_PAGES.get(key)
                if editor:
                    self.pages[key] = WorkflowPage(self, key)
                elif service and service[1] in CONTRACT["operations"] and self.offers_services(key):
                    self.pages[key] = service[0](self) if key != "watchlist" else service[0](self, key)
                else:
                    self.pages[key] = WorkspacePage(self, key)
                self.stack.addWidget(self.pages[key])
            page = self.pages[key]
        else:
            return
        previous, self.route = self.route, key
        self.nav.set_active(key)
        self.footer_nav.set_active(key)

        def change():
            if key in self.theme_dirty:
                # Pages hidden during an appearance change are recolored when they are shown.
                self.theme_dirty.discard(key)
                page.refresh_theme()
            self.stack.setCurrentWidget(page)
            if key != "settings":
                page.refresh()
            else:
                page.sync()

        if previous and previous != key:
            crossfade(self.stack, change, Motion.FAST)
        else:
            change()

    def offers_services(self, key=None):
        """True when the provider implements the shared student-service, activity and watch-status operations."""
        transport = self.gateway.transport
        provider = getattr(transport, "provider", transport)
        if getattr(provider, "services", None) is None:
            return False
        return key != "watchlist" or getattr(provider, "automation", None) is not None

    def notice_settings_changed(self):
        if self.notice_poller is not None:
            self.notice_poller.reset()

    def offers_workflows(self):
        """True when the provider behind the gateway implements the S13 workflow operations."""
        transport = self.gateway.transport
        provider = getattr(transport, "provider", transport)
        return getattr(provider, "workflows", None) is not None

    def current_page(self):
        return self.stack.currentWidget()

    def _refresh_current(self):
        if self.route != "settings":
            self.current_page().refresh()

    def _focus_search(self):
        if self.route == "settings":
            self._find_workspace()
        else:
            self.current_page().focus_search()

    def _find_workspace(self):
        self.show_route("home")
        self.home.focus_search()

    def invalidate_pages(self):
        """Drop everything loaded for the previous account; late results are ignored."""
        self.account_generation += 1
        self.cancel_deferred(self.tr_text("notice.cancelled_account", "Cancelled because the account changed."))
        for key, page in self.pages.items():
            if key != "accounts":
                page.generation += 1
                page.action_running = False
                page.loading = False
                page.loaded = False
                page.total = None
                page.render([])
                page.status.setText("")
                page.banner.clear()
        self.home.generation += 1
        if self.all_logs is not None:
            self.all_logs.view.clear()  # Another account's history never stays on screen.
            if self.all_logs.isVisible():
                self.all_logs.view.search_now()
        if self.notice_poller is not None:
            self.notice_poller.reset()

    # ----- provider calls -------------------------------------------------

    def request(self, operation, params, callback):
        delivery = Delivery(self)
        self.pending.add(delivery)
        account_generation = self.account_generation

        def finish(data, error):
            self.pending.discard(delivery)
            delivery.deleteLater()
            if account_generation == self.account_generation:
                callback(data, error)

        delivery.finished.connect(finish, Qt.QueuedConnection)
        job = RequestJob(self.gateway, operation, params, self.tr_text.locale,
                         self.active_account_id, delivery)
        self.pool.start(job)

    def background(self, task, callback):
        delivery = Delivery(self)
        self.pending.add(delivery)

        def finish(result, error):
            self.pending.discard(delivery)
            delivery.deleteLater()
            callback(result, error)

        delivery.finished.connect(finish, Qt.QueuedConnection)
        self.pool.start(BackgroundJob(task, delivery))

    def track_registration(self, job_id, attempt=1, page=None):
        """Poll an accepted job. The mutation is never resubmitted and polling is bounded."""
        tr = self.tr_text
        generation = self.account_generation

        def poll():
            if generation == self.account_generation:
                self.request("registration.status", {"job_id": job_id}, update)

        def report(message, tone):
            # One notice per outcome: the page updates its pending notice in place.
            if page is not None:
                page.job_finished(message, tone)
            else:
                self.notify(message, tone)

        def update(result, error):
            if error:
                report(tr("result.job_failed", "Request {job_id} could not be confirmed. {reason}",
                          job_id=job_id, reason=self.error_text(error)), "error")
            elif result["status"] == "accepted" and attempt < POLL_LIMIT:
                self.track_registration(job_id, attempt + 1, page)
            elif result["status"] == "accepted":
                report(tr("result.job_pending", "Request {job_id} is still being processed. "
                          "Open Execution activity to check its result.", job_id=job_id), "warn")
            else:
                report(tr("result.job_completed", "Request {job_id} finished: {message}", job_id=job_id,
                          message=self.receipt_text(result)), "success")
        QTimer.singleShot(POLL_INTERVAL_MS, poll)

    def notify(self, message, tone="info"):
        """A short lower-right notice; repeated identical messages are coalesced."""
        return self.toast(message, tone=tone, key="message:" + message)

    def toast(self, title, detail="", tone="info", timeout_ms=None, actions=(), key=None, pending=False):
        return self.notices.show_notice(title, detail, tone, timeout_ms, actions, key, pending)

    def defer(self, delay_ms, dispatch):
        """Schedule a sensitive request with a Cancel window; account changes cancel it."""
        deferred = DeferredDispatch(delay_ms, dispatch, self)
        deferred.generation = self.account_generation
        self.deferred.append(deferred)
        deferred.changed.connect(lambda _state, item=deferred: self.deferred.remove(item)
                                 if item in self.deferred else None)
        return deferred

    def cancel_deferred(self, reason):
        for deferred in list(self.deferred):
            if deferred.cancel() and getattr(deferred, "notice", None) is not None:
                notice = deferred.notice
                if not notice.closed:
                    notice.set_content(title=notice.title.text(), detail=reason, tone="warn", actions=[],
                                       pending=False)

    def present_link(self, link):
        if self.link_opener:
            self.link_opener(link)
        else:
            self.notify(self.tr_text("result.link", "Resolved link: {link}", link=link))

    def error_text(self, error):
        defaults = {
            "error.contract": "The provider returned or received invalid data ({field}).",
            "error.unavailable": "The service is unavailable. Try again.",
            "error.unknown_operation": "Unknown operation: {operation}.",
            "error.not_configured": "The provider has no handler for {operation}.",
            "error.not_found": "The selected record could not be found.",
            "error.invalid_cursor": "This page expired. Refresh the list.",
            "error.invalid_state": "The record is not in the required state.",
            "error.section_unavailable": "This section is full or conflicts with another course.",
            "error.already_enrolled": "You are already enrolled in this section.",
            "error.withdrawal_blocked": "This section cannot be withdrawn.",
            "error.invalid_code": "Enter the current challenge ID and a six-digit demo code.",
            "error.invalid_image": "The image answer did not match. The demo answer is DESK.",
            "error.missing_name": "Enter a plan name.",
            "error.unsupported_link": "This provider accepts demo links only.",
            "error.disconnected": "Sign in before refreshing the session.",
            "error.provider": "{message}",
            "error.catalog_incomplete": "Page {page} of {category} could not be read completely, so these results "
                                        "are incomplete. Try again.",
            "error.catalog_category": "This category is not offered in the current round.",
            "error.catalog_category_closed": "{category} is closed in the current round.",
            "error.catalog_filter": "Choose one category before using its course filters.",
            "error.registration_auth": "The registration service needs you to sign in again.",
            "error.registration_round_changed": "The registration round changed. Refresh the catalog and choose "
                                                "the section again.",
            "error.registration_closed": "This registration round is not open for changes.",
            "error.registration_read_only": "University timetable entries are read-only in this round.",
            "error.registration_linked_lab": "Choose the linked lab section before enrolling in this course.",
            "error.registration_uncertain": "The result for section {section} is not confirmed yet. It is checked "
                                            "against your enrolled list before anything is retried.",
            "error.test_confirmation": "Choose the exact section and confirm the warning to run a test enrollment.",
            "error.test_not_queued": "Test enrollment only accepts a section from the preselection pool or the "
                                     "registration queue.",
            "error.undo_not_needed": "The record is already back in the list.",
            "error.plan_stale": "{count} sections in this plan belong to another round. Choose them again in the "
                                "current round.",
            "error.import_rejected": "The file is not a supported plan export for this round.",
            "error.task_dates": "Choose a start time and an end time after it.",
            "error.task_future": "Choose a start time in the future before enabling the queue.",
            "error.queue_armed": "Pause the queue before changing its courses.",
            "error.cancelled": "Verification cancelled.",
            "error.workflow_armed": "This workflow is armed or running. Disarm it before changing it.",
            "error.workflow_revision": "This workflow changed elsewhere. Reload it and try again.",
            "error.workflow_shape": "The workflow graph is not in a supported format.",
            "error.workflow_invalid": "{message} Fix {count} blocking check(s) before arming.",
            "error.workflow_account": "This workflow belongs to another account.",
            "error.workflow_rematch": "Found {count} matching sections in the current round. Exactly one is needed; "
                                      "add the right section to the pool first.",
            "error.workflow_not_missed": "This run did not miss its start.",
            "error.workflow_not_paused": "This run is not paused.",
            "error.webvpn": "{message}",
            "error.provider_shape": "The service returned data in an unexpected format.",
            # student-services-1.0
            "error.acknowledge_required": "Confirm the action before it is sent.",
            "error.activity_range": "Choose a start time before the end time.",
            "error.wallet_range": "Choose a From date on or before the To date.",
            "error.venue_slot": "One of the selected slots is no longer available. Refresh and choose again.",
            "error.venue_limit": "This venue allows up to {limit} slots per booking.",
            "error.venue_order": "This order cannot be cancelled in its current state.",
            "error.venue_captcha": "The venue's verification step failed three times. Try again shortly.",
            "error.venue_uncertain": "The booking result is not confirmed ({detail}). Check My orders before trying "
                                     "again.",
            "error.venue_not_applied": "The booking did not appear in My orders, so it was not made ({detail}).",
            "error.library_change_seat": "You already have a booking. Use Change to this seat instead.",
            "error.library_no_booking": "There is no current booking to change.",
            "error.library_swap_failed": "The seat change did not take effect; you still have seat {kept}. {message}",
            "error.library_action_unavailable": "Your booking no longer offers this action. It has been refreshed.",
            "error.rooms_building": "Choose at least one building.",
            "error.rooms_snapshot": "Search again before exporting; the earlier result is no longer available.",
            "error.room_period": "Choose periods from 1 to 11 with the last at or after the first.",
            "error.notice_missing": "This notice is no longer in the list. Refresh the notices.",
        }
        return self.tr_text(error.message_key, defaults.get(error.message_key,
                            self.tr_text("error.generic", "The action could not be completed.")), **error.message_args)

    def receipt_text(self, result):
        defaults = {"result.completed": "Action completed.", "result.accepted": "Request accepted. Checking its status...",
                    "result.image_challenge": "Choose Send verification code. The demo image answer is DESK.",
                    "result.verification": "Verification required. Use Verify code for the selected profile.",
                    "result.registration_verified": "Section {section} is verified in your enrolled list.",
                    "result.withdrawal_verified": "Section {section} is verified as withdrawn.",
                    "result.copied_to_queue": "{count} sections copied to the queue. The queue stays paused.",
                    "result.imported_paused": "{count} records imported. Imported tasks are paused for review.",
                    "result.queue_test": "Connection check passed. Nothing was sent.",
                    "result.pool_added": "{section} was added to the preselection pool. Nothing was sent.",
                    "result.pool_duplicate": "{section} is already in the preselection pool.",
                    "result.workflow_created": "Created {name}.",
                    "result.workflow_saved": "Saved revision {revision}.",
                    "result.workflow_armed": "{name} is armed. It runs at its start time.",
                    "result.workflow_disarmed": "Disarmed. Nothing further is sent.",
                    "result.workflow_stopping": "Stopping. No new requests are sent; a request already sent is "
                                                "still verified.",
                    "result.workflow_late_start": "Late start approved. The run starts now.",
                    "result.workflow_resumed": "Resumed. Run state: {state}.",
                    "result.workflow_rematched": "Matched the section in the current round.",
                    "result.venue_booked": "{count} slot(s) booked, ¥{amount}. Pay from My orders or the Pay "
                                           "button.",
                    "result.venue_reconciled": "Order {order} was found in My orders after an unclear response.",
                    "result.venue_cancelled": "Order {order} is cancelled, confirmed in the order list.",
                    "result.library_booked": "Seat {seat} is booked, confirmed in My booking.",
                    "result.library_swapped": "Your booking is now seat {seat}, confirmed in My booking.",
                    "result.library_action": "Done: {action}. Booking status: {state}.",
                    "result.notices_saved": "Notice subscriptions saved.",
                    "result.notice_opened": "Opening the original notice."}
        key = result["message_key"]
        return self.tr_text(key, defaults.get(key, self.tr_text("result.completed", "Action completed.")),
                            **result["message_args"])

    def action_description(self, action):
        """One sentence that says what an action will do, shown before it is confirmed."""
        defaults = {
            "confirm.favorites.add": "Save this section to your favorites.",
            "confirm.favorites.remove": "Remove this section from your favorites.",
            "confirm.plans.add_section": "Add this section to one of your plans.",
            "confirm.plans.create": "Create a new plan. You can add sections to it from the catalog.",
            "confirm.plans.remove_section": "Remove one section from this plan.",
            "confirm.preferences.save": "Save this section as a ranked preference. Rank 1 is the first choice.",
            "confirm.preferences.remove": "Remove this ranked preference.",
            "confirm.watchlist.add": "Create a vacancy watch rule for this section. New rules start paused.",
            "confirm.watchlist.update": "Change when and how often this rule checks for a vacancy.",
            "confirm.watchlist.remove": "Remove this watch rule.",
            "confirm.queue.add": "Add this section to the registration queue as a draft candidate.",
            "confirm.queue.configure": "Set the run window and limits for this candidate. "
                                       "Scheduled work is carried out by the provider, not by this window.",
            "confirm.queue.test": "Check that the registration service responds and your enrolled list is readable. "
                                  "Nothing is sent.",
            "confirm.queue.test_enrollment": "Send one enrollment request for the exact queued section through the "
                                             "same submit, status and verification steps as normal enrollment.",
            "confirm.preferences.update": "Change the rank of this local draft preference.",
            "confirm.plans.copy_to_queue": "Copy this plan's sections into the registration queue. The queue stays "
                                           "paused until you schedule and enable it.",
            "confirm.queue.remove": "Remove this candidate from the registration queue.",
            "confirm.registration.submit": "Send an enrollment request for this one section. "
                                           "The request is checked separately before it is shown as complete.",
            "confirm.registration.withdraw": "Withdraw from this section. This cannot be undone here.",
            "confirm.evaluations.submit": "Submit your evaluation for this course.",
            "confirm.facilities.reserve": "Reserve this slot.",
            "confirm.facilities.cancel": "Cancel this reservation.",
            "confirm.library.reserve": "Reserve this seat.",
            "confirm.library.cancel": "Cancel this reservation.",
            "confirm.library.check_in": "Check in to this reserved seat.",
            "confirm.notices.mark_read": "Mark this notice as read.",
            "confirm.links.resolve": "Resolve a link through the provider. The link is opened only by the host.",
            "confirm.accounts.add": "Add a profile. It starts signed out.",
            "confirm.accounts.activate": "Make this the active profile. Open lists are reloaded for it.",
            "confirm.accounts.remove": "Remove this profile from this workspace.",
            "confirm.session.sign_in": "Sign in to this profile. The passphrase is sent once and is not stored.",
            "confirm.session.send_code": "Answer the image challenge to have a verification code sent.",
            "confirm.session.verify": "Enter the verification code to finish signing in.",
            "confirm.session.sign_out": "Sign this profile out.",
        }
        key = "confirm." + action["id"]
        return self.tr_text(key, defaults.get(key, self.tr_text("confirm.generic", "Confirm this action.")))

    # ----- appearance -----------------------------------------------------

    def set_appearance(self, appearance):
        """Apply new appearance preferences immediately and save the last value shortly after.

        No snapshot overlay is drawn over the old theme. The visible page is
        recolored at once; hidden pages are recolored when next shown. Data is
        never re-fetched for an appearance change, and rapid changes coalesce
        into one save of the final value (U04).
        """
        if appearance == self.appearance:
            return
        previous, self.appearance = self.appearance, appearance
        Motion.enabled = appearance.animations
        if (previous.mode, previous.accent, previous.density, previous.corners, previous.text_size) != (
                appearance.mode, appearance.accent, appearance.density, appearance.corners, appearance.text_size):
            metrics = (previous.density, previous.text_size, previous.corners) != (
                appearance.density, appearance.text_size, appearance.corners)
            self._apply_appearance(metrics)
        elif previous.nav_labels != appearance.nav_labels:
            self._fit_rail(force=True)
        self._schedule_save()

    def _schedule_save(self):
        self.save_timer.start(SAVE_DELAY_MS)

    def _save_appearance(self):
        save_appearance(self.appearance_path, self.appearance)

    def _apply_appearance(self, metrics=True):
        apply_theme(QApplication.instance(), self.appearance)
        refresh_title_bar(self)
        if metrics:
            polish_controls(self)
        icons.refresh_icons()
        refresh_field_icons(self)
        self._fit_rail(force=True)
        self.notices.refresh_theme()
        if self.all_logs is not None:
            self.all_logs.refresh_theme()
        visible = self.current_page()
        for key, view in (*self.pages.items(), ("home", self.home), ("settings", self.settings)):
            if view is visible:
                # The new stylesheet paints first; row colors follow on the next event-loop turn.
                QTimer.singleShot(RECOLOR_DELAY_MS, view.refresh_theme)
            elif key == "settings":
                view.refresh_theme()
            else:
                self.theme_dirty.add(key)

    def _fit_rail(self, force=False):
        compact = self.width() < COMPACT_WIDTH
        if compact == self.compact and not force:
            return
        self.compact = compact
        labels = self.appearance.nav_labels
        tr = self.tr_text
        self.rail.setFixedWidth((RAIL_COMPACT if compact else RAIL_WIDE) if labels else RAIL_ICONS)
        name = tr("app.name", "Campus Desk")
        self.setWindowIcon(campus_mark())
        self.brand.setText(name if labels else "")
        if not labels:
            self.brand.setPixmap(self.windowIcon().pixmap(25, 25))
        self.brand.setToolTip("" if labels else name)
        self.brand.setAlignment((Qt.AlignLeft if labels else Qt.AlignHCenter) | Qt.AlignVCenter)
        self.brand.setContentsMargins(16 if labels else 0, 0, 8 if labels else 0, 0)
        for navigation in (self.nav, self.footer_nav):
            navigation.set_compact(compact)
            navigation.set_icons_only(not labels)
        self.footer_nav.setFixedHeight(2 * self.footer_nav.row_height())
        sync_sidebar_toggle(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "titleBar"):
            self.titleBar.resize(self.width(), self.titleBar.height())
        if hasattr(self, "nav"):
            self._fit_rail()

    def closeEvent(self, event):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self._save_appearance()
        if getattr(self, "close_to_tray", lambda: False)():
            event.ignore()
            self.hide()
        else:
            self.cancel_deferred(self.tr_text("notice.cancelled_quit", "Cancelled because Campus Desk closed."))
            if self.all_logs is not None and not sip.isdeleted(self.all_logs):
                self.all_logs.close()
            super().closeEvent(event)
