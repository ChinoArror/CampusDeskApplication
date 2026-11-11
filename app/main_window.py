from __future__ import annotations

import platform
import threading
from collections.abc import Callable
from traceback import format_exception
from types import TracebackType
from typing import Type, Any, Dict
import sys

from PyQt5.QtCore import pyqtSignal, pyqtSlot, Qt, QSize, QTimer, QObject, QEvent
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication
from qfluentwidgets import MSFluentWindow, MessageBox, SplashScreen, ConfigItem
from PyQt5.QtWidgets import QShortcut
from PyQt5.QtGui import QKeySequence
from qfluentwidgets import FluentIcon as FIF
from qfluentwidgets import NavigationItemPosition, isDarkTheme

from .HomeInterface import HomeInterface
from .AccountInterface import AccountInterface
from .ScheduleInterface import ScheduleInterface
from .ScoreInterface import ScoreInterface
from .SettingInterface import SettingInterface
from .AttendanceInterface import AttendanceInterface
from .ToolBoxInterface import ToolBoxInterface
from .components.feature_navigation import Feature, FeatureNavigation
from .design.desktop import DesktopDesign
from .design.icons import DeskIcon
from .design.navigation import DeskNavigation
from .TrayInterface import TrayInterface
from .sessions.registry import registerSession
from .LibraryInterface import LibraryInterface
from .SchoolCourseInterface import SchoolCourseInterface
from .CourseSelectionInterface import CourseSelectionInterface
from .CampusCardInterface import CampusCardInterface
from .ProfileInterface import ProfileInterface
from .FitnessInterface import FitnessInterface
from .SchoolCalendarInterface import SchoolCalendarInterface
from .sub_interfaces import LoginInterface
from .sub_interfaces.QRCodeLoginDialog import QRCodeLoginDialog
from .sub_interfaces.VerifyCodeDialog import VerifyCodeDialog
from .sub_interfaces import AutoJudgeInterface
from .sub_interfaces.EmptyRoomInterface import EmptyRoomInterface
from app.LMSInterface import LMSInterface
from app.VenueInterface import VenueInterface
from .sub_interfaces.NoticeInterface import NoticeInterface
from .sub_interfaces.NoticeSettingInterface import NoticeSettingInterface
from .sub_interfaces.WebVPNConvertInterface import WebVPNConvertInterface
from .threads.SessionKeepAliveThread import SessionKeepAliveThread
from .utils import cfg, accounts, MyFluentIcon, logger, migrate_all, QtMFAProvider, MFAAction, \
    MFAActionType, MFARequest, QtQRCodeLoginProvider, QRCodeLoginAction, QRCodeLoginActionType, QRCodeLoginRequest
from .utils.config import TraySetting


def _log_uncaught_thread_exception(args) -> None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if args.exc_type is SystemExit:
        #
        return
    logger.error(
        '\u5b50\u7ebf\u7a0b %s \u53d1\u751f\u672a\u7ecf\u5904\u7406\u7684\u5f02\u5e38',
        getattr(args.thread, "name", "unknown"),
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )


class MacReopenFilter(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ApplicationActivate:
            if not self.main_window.isVisible():
                self.main_window.show()
                self.main_window.raise_()
                self.main_window.activateWindow()
        return False


class MainWindow(MSFluentWindow):
    #
    unhandledException = pyqtSignal(str)
    def __init__(self, parent=None):
        super().__init__(parent)
        original_navigation = self.navigationInterface
        self.navigationInterface = DeskNavigation(self)
        self.hBoxLayout.replaceWidget(original_navigation, self.navigationInterface)
        original_navigation.hide()
        original_navigation.deleteLater()
        self.hBoxLayout.setContentsMargins(0, 40, 0, 0)
        self.titleBar.setFixedHeight(40)
        self.stackedWidget.setProperty("deskWorkspace", True)
        self.stackedWidget.setAnimationEnabled(False)
        self.setMicaEffectEnabled(False)
        self.desktop_design = DesktopDesign(self)

        registerSession()
        if cfg.keepSessionOnExit.value:
            accounts.restore_all_session_state()
        else:
            accounts.clear_all_persisted_session_state()
        self.mfaProvider = QtMFAProvider(self)
        #
        self.mfaProvider.requestMFA.connect(self.show_mfa_dialog)
        #
        self.mfaProvider.sendResult.connect(self.on_mfa_send_result)
        self.qrcodeLoginProvider = QtQRCodeLoginProvider(self)
        self.qrcodeLoginProvider.requestQRCode.connect(self.show_qrcode_login_dialog)
        self.qrcodeLoginProvider.imageReady.connect(self.on_qrcode_image_ready)
        self.qrcodeLoginProvider.statusChanged.connect(self.on_qrcode_status_changed)
        self.qrcodeLoginProvider.finished.connect(self.on_qrcode_login_finished)
        #
        self._current_mfa_dialog: VerifyCodeDialog | None = None
        self._current_mfa_request: MFARequest | None = None
        self._current_qrcode_dialog: QRCodeLoginDialog | None = None
        self._current_qrcode_request: QRCodeLoginRequest | None = None
        #
        self._install_mfa_provider_for_accounts()
        accounts.accountAdded.connect(self._install_mfa_provider_for_accounts)
        QTimer.singleShot(1500, self._start_access_probe_for_current_account)

        self.light_icon = QIcon("assets/icons/toolbox_light.png")
        self.dark_icon = QIcon("assets/icons/toolbox_dark.png")

        self.on_theme_changed()
        self.initWindow()

        self.splashScreen = SplashScreen(QIcon("assets/icons/main_icon.ico"), self)
        self.splashScreen.setIconSize(QSize(102, 102))
        self.show()
        for _ in range(5):
            #
            QApplication.processEvents()

        self.initInterface()
        QApplication.processEvents()
        self.initNavigation()

        cfg.themeChanged.connect(self.on_theme_changed)
        cfg.themeColor.valueChanged.connect(lambda _: self._apply_desktop_theme())

        self.unhandledException.connect(self._showUnhandledExceptionDialog)
        sys.excepthook = self.catchExceptions
        threading.excepthook = _log_uncaught_thread_exception
        self.setting_badge = None

        if migrate_all():
            box = MessageBox('\u9700\u8981\u91cd\u542f',
                             '\u6570\u636e\u76ee\u5f55\u8fc1\u79fb\u5b8c\u6210\uff0c\u76ee\u524d\u7a0b\u5e8f\u65e0\u6cd5\u83b7\u53d6\u4efb\u4f55\u8d26\u6237\u6570\u636e\uff0c\u9700\u8981\u91cd\u542f\u7a0b\u5e8f\u624d\u80fd\u751f\u6548',
                             parent=self)
            box.yesButton.setText(self.tr('\u91cd\u542f'))
            box.cancelButton.setText(self.tr('\u5173\u95ed'))
            box.yesSignal.connect(lambda: sys.exit(0))
            box.exec()


        self.timers: Dict[ConfigItem, Callable[[], Any]] = {}

        #
        #
        self.addScheduledTask(cfg.noticeAutoSearch, self.notice_interface.onTimerSearch)
        self.addScheduledTask(cfg.scoreAutoSearch, self.score_interface.onTimerSearch)
        self.session_keep_alive_thread: SessionKeepAliveThread | None = None
        self.session_keep_alive_timer = QTimer(self)
        self.session_keep_alive_timer.timeout.connect(self._start_session_keep_alive)
        cfg.sessionKeepAliveEnabled.valueChanged.connect(lambda _: self._restart_session_keep_alive_timer())
        cfg.sessionKeepAliveInterval.valueChanged.connect(lambda _: self._restart_session_keep_alive_timer())
        self._restart_session_keep_alive_timer()

        accounts.currentAccountChanged.connect(self.on_avatar_update)
        accounts.currentAccountChanged.connect(self._start_access_probe_for_current_account)
        self.account_interface.avatarChanged.connect(self.on_avatar_update)
        self.on_avatar_update()

        #
        shortcut = QShortcut(QKeySequence("Ctrl+W"), self)
        shortcut.activated.connect(self.close)

        self.splashScreen.finish()

    def initWindow(self):
        self.setWindowTitle("MyToolbox")
        self.setMinimumSize(900, 671)

    def initInterface(self):
        self.home_interface = HomeInterface(self, self)
        self.login_interface = LoginInterface(self, mfa_provider=self.mfaProvider)
        self.attendance_interface = AttendanceInterface(self, self)
        self.account_interface = AccountInterface(accounts, self, self)
        self.setting_interface = SettingInterface(self, self)
        self.tool_box_interface = ToolBoxInterface(self, self)
        self.schedule_interface = ScheduleInterface(self)
        self.score_interface = ScoreInterface(self)
        self.judge_interface = AutoJudgeInterface(self)
        self.webvpn_convert_interface = WebVPNConvertInterface(self)
        self.notice_interface = NoticeInterface(self, self)
        self.setting_interface.noticeCard.test_button_clicked.connect(lambda: self.notice_interface.startBackgroundSearch(force_push=True))
        self.setting_interface.scoreCard.test_button_clicked.connect(lambda: self.score_interface.startBackgroundSearch(force_push=True))
        QApplication.processEvents()
        self.notice_setting_interface = NoticeSettingInterface(self.notice_interface.noticeManager, self.notice_interface, self)
        self.notice_setting_interface.quit.connect(self.notice_interface.onSettingQuit)
        QApplication.processEvents()
        self.empty_room_interface = EmptyRoomInterface(self)
        QApplication.processEvents()
        self.lms_interface = LMSInterface(self)
        QApplication.processEvents()
        self.venue_interface = VenueInterface(self)
        QApplication.processEvents()
        self.library_interface = LibraryInterface(self)
        self.school_course_interface = SchoolCourseInterface(self)
        self.course_selection_interface = CourseSelectionInterface(self)
        self.campus_card_interface = CampusCardInterface(self)
        self.profile_interface = ProfileInterface(self)
        self.fitness_interface = FitnessInterface(self)
        self.school_calendar_interface = SchoolCalendarInterface(self)
        QApplication.processEvents()

        self.tray_interface = TrayInterface(QIcon("assets/icons/main_icon.ico"))
        self.tray_interface.main_interface.connect(lambda: self.show())
        #
        self.tray_interface.schedule_interface.connect(lambda: self.switchTo(self.schedule_interface) or self.show())
        self.tray_interface.attendance_interface.connect(lambda: self.switchTo(self.attendance_interface) or self.show())
        self.tray_interface.score_interface.connect(lambda: self.switchTo(self.score_interface) or self.show())
        self.tray_interface.judge_interface.connect(lambda: self.switchTo(self.judge_interface) or self.show())
        self.tray_interface.notice_interface.connect(lambda: self.switchTo(self.notice_interface) or self.show())
        if cfg.traySetting.value == TraySetting.MINIMIZE:
            self.tray_interface.show()

    def _install_mfa_provider_for_accounts(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for account in accounts:
            account.session_manager.set_mfa_provider(self.mfaProvider)
            account.session_manager.set_qrcode_login_provider(self.qrcodeLoginProvider)

    def _start_access_probe_for_current_account(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if accounts.current is None:
            return
        accounts.current.session_manager.start_background_access_probe()

    @pyqtSlot(object)
    def show_mfa_dialog(self, request: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not isinstance(request, MFARequest):
            return

        dialog = VerifyCodeDialog(request, self)
        self._current_mfa_dialog = dialog
        self._current_mfa_request = request
        #
        dialog.sendSignal.connect(
            lambda: self.mfaProvider.submit_action(MFAAction(MFAActionType.SEND_CODE))
        )
        #
        dialog.codeSignal.connect(
            lambda code, trust: self.mfaProvider.submit_action(
                MFAAction(MFAActionType.VERIFY_CODE, code=code, trust_agent=trust)
            )
        )
        #
        dialog.cancelSignal.connect(
            lambda: self.mfaProvider.submit_action(MFAAction(MFAActionType.CANCEL))
        )
        dialog.exec()
        if self._current_mfa_dialog is dialog:
            self._current_mfa_dialog = None
            self._current_mfa_request = None

    @pyqtSlot(object, bool, str)
    def on_mfa_send_result(self, request: object, success: bool, message: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if request != self._current_mfa_request or self._current_mfa_dialog is None:
            return
        self._current_mfa_dialog.reportSendResult(success, message)

    @pyqtSlot(object)
    def show_qrcode_login_dialog(self, request: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not isinstance(request, QRCodeLoginRequest):
            return

        dialog = QRCodeLoginDialog(request, self)
        self._current_qrcode_dialog = dialog
        self._current_qrcode_request = request
        dialog.refreshSignal.connect(
            lambda: self.qrcodeLoginProvider.submit_action(QRCodeLoginAction(QRCodeLoginActionType.REFRESH))
        )
        dialog.cancelSignal.connect(
            lambda: self.qrcodeLoginProvider.submit_action(QRCodeLoginAction(QRCodeLoginActionType.CANCEL))
        )
        dialog.exec()
        if self._current_qrcode_dialog is dialog:
            self._current_qrcode_dialog = None
            self._current_qrcode_request = None

    @pyqtSlot(object, object)
    def on_qrcode_image_ready(self, request: object, image: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if request != self._current_qrcode_request or self._current_qrcode_dialog is None:
            return
        self._current_qrcode_dialog.reportImage(image)

    @pyqtSlot(object, str)
    def on_qrcode_status_changed(self, request: object, status: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if request != self._current_qrcode_request or self._current_qrcode_dialog is None:
            return
        self._current_qrcode_dialog.reportStatus(status)

    @pyqtSlot(object)
    def on_qrcode_login_finished(self, request: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if request != self._current_qrcode_request or self._current_qrcode_dialog is None:
            return
        self._current_qrcode_dialog.finish()

    def initNavigation(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.addSubInterface(self.home_interface, DeskIcon("home", fallback=FIF.HOME), self.tr('\u4e3b\u9875'))
        study = self.tr('\u5b66\u4e60\u6559\u52a1')
        campus = self.tr('\u6821\u56ed\u751f\u6d3b')
        tools = self.tr('\u8f85\u52a9\u5de5\u5177')
        features = (
            Feature("schedule", self.tr('\u8bfe\u8868'), self.tr('\u67e5\u770b\u4e2a\u4eba\u8bfe\u8868\u4e0e\u8bfe\u7a0b\u5b89\u6392'), study,
                    DeskIcon("schedule", fallback=FIF.CALENDAR), self.schedule_interface),
            Feature("attendance", self.tr('\u8003\u52e4'), self.tr('\u67e5\u770b\u8003\u52e4\u8bb0\u5f55\u4e0e\u7b7e\u5230\u60c5\u51b5'), study,
                    DeskIcon("attendance", fallback=MyFluentIcon.ATTENDANCE), self.attendance_interface),
            Feature("score", self.tr('\u6210\u7ee9'), self.tr('\u67e5\u8be2\u8bfe\u7a0b\u6210\u7ee9\u4e0e\u6210\u7ee9\u5355'), study,
                    DeskIcon("score", fallback=FIF.EDUCATION), self.score_interface),
            Feature("lms", self.tr('\u601d\u6e90\u5b66\u5802'), self.tr('\u67e5\u770b\u8bfe\u7a0b\u3001\u4f5c\u4e1a\u4e0e\u6559\u5b66\u8d44\u6599'), study,
                    DeskIcon("lms", fallback=FIF.DOCUMENT), self.lms_interface),
            Feature("school_course", self.tr('\u5168\u6821\u8bfe\u7a0b'), self.tr('\u68c0\u7d22\u5168\u6821\u5f00\u8bfe\u4fe1\u606f'), study,
                    DeskIcon("catalog", fallback=FIF.VIEW), self.school_course_interface),
            Feature("course_selection", self.tr('\u9009\u8bfe'), self.tr('\u67e5\u8be2\u8bfe\u7a0b\u3001\u5019\u8865\u4e0e\u62a2\u8bfe\u4efb\u52a1'), study,
                    DeskIcon("queue", fallback=FIF.LINK), self.course_selection_interface),
            Feature("judge", self.tr('\u4e00\u952e\u8bc4\u6559'), self.tr('\u5b8c\u6210\u6bcf\u5b66\u671f\u7684\u8bc4\u6559\u95ee\u5377'), study,
                    DeskIcon("check", fallback=FIF.BOOK_SHELF), self.judge_interface),
            Feature("profile", self.tr('\u5b66\u7c4d\u6863\u6848'), self.tr('\u8bc1\u4ef6\u7167\u3001\u4e66\u9662\u4e0e\u8f85\u5bfc\u5458'), study,
                    DeskIcon("profile", fallback=FIF.INFO), self.profile_interface),
            Feature("school_calendar", self.tr('\u6821\u5386'), self.tr('\u5b66\u671f\u8d77\u6b62\u4e0e\u8282\u5047\u65e5'), study,
                    DeskIcon("day", fallback=FIF.DATE_TIME), self.school_calendar_interface),
            Feature("campus_card", self.tr('\u6821\u56ed\u5361'), self.tr('\u67e5\u8be2\u6821\u56ed\u5361\u4fe1\u606f\u4e0e\u6d41\u6c34'), campus,
                    DeskIcon("card", fallback=FIF.FOLDER), self.campus_card_interface),
            Feature("venue", self.tr('\u4f53\u80b2\u573a\u9986'), self.tr('\u67e5\u8be2\u4e0e\u9884\u7ea6\u4f53\u80b2\u573a\u9986'), campus,
                    DeskIcon("venue", fallback=FIF.BASKETBALL), self.venue_interface),
            Feature("library", self.tr('\u56fe\u4e66\u9986'), self.tr('\u67e5\u8be2\u56fe\u4e66\u9986\u4fe1\u606f\u4e0e\u9884\u7ea6'), campus,
                    DeskIcon("library", fallback=FIF.BOOK_SHELF), self.library_interface),
            Feature("empty_room", self.tr('\u7a7a\u95f2\u6559\u5ba4'), self.tr('\u67e5\u8be2\u5f53\u524d\u7a7a\u95f2\u7684\u6559\u5ba4'), campus,
                    DeskIcon("room", fallback=FIF.LAYOUT), self.empty_room_interface),
            Feature("fitness", self.tr('\u4f53\u6d4b\u67e5\u8be2'), self.tr('\u67e5\u8be2\u4f53\u6d4b\u9879\u76ee\u5206\u4e0e\u603b\u8bc4'), campus,
                    DeskIcon("fitness", fallback=FIF.SPEED_HIGH), self.fitness_interface),
            Feature("notice", self.tr('\u901a\u77e5\u67e5\u8be2'), self.tr('\u5728\u4e00\u5904\u67e5\u8be2\u5b66\u6821\u7f51\u7ad9\u7684\u65b0\u901a\u77e5'), campus,
                    DeskIcon("bell", fallback=FIF.DICTIONARY), self.notice_interface),
            Feature("webvpn", self.tr('WebVPN \u7f51\u5740\u8f6c\u6362'), self.tr('\u8f6c\u6362\u4e3a\u53ef\u76f4\u63a5\u8bbf\u95ee\u7684\u7f51\u5740'), tools,
                    DeskIcon("web", fallback=FIF.GLOBE), self.webvpn_convert_interface, sidebarTitle=self.tr('\u7f51\u5740\u8f6c\u6362')),
        )
        self.featureNavigation = FeatureNavigation(self, self.tool_box_interface, features)
        self.addSubInterface(self.tool_box_interface, DeskIcon("toolbox", fallback=FIF.APPLICATION), self.tr('\u5de5\u5177\u7bb1'),
                             position=NavigationItemPosition.BOTTOM)
        self.account_item = self.addSubInterface(self.account_interface, DeskIcon("account", fallback=FIF.EDUCATION), self.tr('\u8d26\u6237'),
                                                 position=NavigationItemPosition.BOTTOM)
        self.settingButton = self.addSubInterface(self.setting_interface, DeskIcon("settings", fallback=FIF.SETTING), self.tr('\u8bbe\u7f6e'),
                                                  position=NavigationItemPosition.BOTTOM)
        #
        for interface in (self.login_interface, self.notice_setting_interface):
            interface.setProperty("isStackedTransparent", False)
            self.stackedWidget.addWidget(interface)

    def catchExceptions(self, ty: Type[BaseException], value: BaseException, _traceback: TracebackType):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        logger.error('\u672a\u7ecf\u5904\u7406\u7684\u5f02\u5e38', exc_info=(ty, value, _traceback))
        tracebackString = "".join(format_exception(ty, value, _traceback))
        if threading.current_thread() is threading.main_thread():
            self._showUnhandledExceptionDialog(tracebackString)
        else:
            #
            self.unhandledException.emit(tracebackString)
        return sys.__excepthook__(ty, value, _traceback)

    @pyqtSlot(str)
    def _showUnhandledExceptionDialog(self, tracebackString: str):
        box = MessageBox(
            self.tr('\u7a0b\u5e8f\u53d1\u751f\u672a\u7ecf\u5904\u7406\u7684\u5f02\u5e38'),
            content=tracebackString,
            parent=self,
        )
        box.contentLabel.setTextInteractionFlags(box.contentLabel.textInteractionFlags() | Qt.TextSelectableByMouse)
        box.yesButton.setText(self.tr('\u590d\u5236\u5230\u526a\u5207\u677f'))
        box.cancelButton.setText(self.tr('\u5173\u95ed'))
        box.yesSignal.connect(lambda: QApplication.clipboard().setText(tracebackString))
        box.setClosableOnMaskClicked(True)
        box.exec()

    def closeEvent(self, a0):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if getattr(self, "sparkle_relaunching", False):
            self.tray_interface.hide()
            a0.accept()
            return
        if cfg.traySetting.value == TraySetting.MINIMIZE:
            self.tray_interface.show()
            QApplication.setQuitOnLastWindowClosed(False)
            a0.ignore()
            self.hide()
        elif cfg.traySetting.value == TraySetting.QUIT:
            self.tray_interface.hide()
            QApplication.setQuitOnLastWindowClosed(True)
            a0.accept()
        else:
            box = MessageBox(self.tr('\u5173\u95ed\u7a97\u53e3'), self.tr('\u60a8\u60f3\u8981\u9000\u51fa\u7a0b\u5e8f\uff0c\u8fd8\u662f\u6700\u5c0f\u5316\u5230\u6258\u76d8\uff1f\n\u7a0d\u540e\u53ef\u4ee5\u5728\u8bbe\u7f6e-\u5173\u4e8e\u4e2d\u4fee\u6539\u60a8\u7684\u9009\u62e9'), parent=self)
            box.yesButton.setText(self.tr('\u6700\u5c0f\u5316\u5230\u6258\u76d8'))
            box.cancelButton.setText(self.tr('\u9000\u51fa'))
            if box.exec():
                cfg.traySetting.value = TraySetting.MINIMIZE
                self.tray_interface.show()
                QApplication.setQuitOnLastWindowClosed(False)
                a0.ignore()
                self.hide()
            else:
                cfg.traySetting.value = TraySetting.QUIT
                self.tray_interface.hide()
                QApplication.setQuitOnLastWindowClosed(True)
                a0.accept()

    def addScheduledTask(self, config: ConfigItem, callback: Callable[[], Any]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if config in self.timers:
            raise ValueError('\u8be5\u914d\u7f6e\u9879\u5df2\u7ecf\u88ab\u6dfb\u52a0\u8fc7\u5b9a\u65f6\u4efb\u52a1')

        timer = QTimer(self)
        timer.timeout.connect(lambda: callback() if config.value else None)
        self.timers[config] = callback
        #
        config.valueChanged.connect(lambda _:  timer.start(60 * 1000) if config.value else timer.stop())
        if config.value:
            timer.start(60 * 1000)

    def _session_keep_alive_interval_ms(self) -> int:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return int(cfg.sessionKeepAliveInterval.value.value) * 60 * 1000

    @pyqtSlot()
    def _restart_session_keep_alive_timer(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not cfg.sessionKeepAliveEnabled.value:
            self.session_keep_alive_timer.stop()
            return
        self.session_keep_alive_timer.start(self._session_keep_alive_interval_ms())

    @pyqtSlot()
    def _start_session_keep_alive(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not cfg.sessionKeepAliveEnabled.value:
            return
        if self.session_keep_alive_thread is not None:
            if self.session_keep_alive_thread.isRunning():
                return
            self.session_keep_alive_thread.deleteLater()
            self.session_keep_alive_thread = None
        if accounts.current is None:
            return

        thread = SessionKeepAliveThread(accounts.current, self)
        self.session_keep_alive_thread = thread
        thread.finished.connect(lambda current_thread=thread: self._on_session_keep_alive_finished(current_thread))
        thread.start()

    @pyqtSlot(object)
    def _on_session_keep_alive_finished(self, thread: SessionKeepAliveThread) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.session_keep_alive_thread is thread:
            self.session_keep_alive_thread = None
        thread.deleteLater()

    @pyqtSlot()
    def on_theme_changed(self):
        self._apply_desktop_theme()
        if platform.system() == "Darwin":
            if isDarkTheme():
                self.setWindowIcon(self.dark_icon)
            else:
                self.setWindowIcon(self.light_icon)
        else:
            self.setWindowIcon(QIcon("assets/icons/main_icon.ico"))

    @pyqtSlot()
    def on_avatar_update(self, _=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if cfg.showAvatarOnSideBar.value:
            if accounts.current is not None and accounts.current.avatar_exists():
                self.account_item.setIcon(QIcon(accounts.current.avatar_full_path))
            else:
                self.account_item.setIcon(QIcon("assets/icons/default_avatar.png"))
        else:
            self.account_item.setIcon(DeskIcon("account", fallback=FIF.EDUCATION))

    def _apply_desktop_theme(self):
        self.desktop_design.apply(cfg.themeColor.value)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if isinstance(self.navigationInterface, DeskNavigation):
            self.navigationInterface.fit_window(event.size().width())
