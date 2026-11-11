"Legacy implementation reference. See SOURCE_GUIDE.md."

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol, cast

import objc
from Foundation import NSBundle, NSError, NSObject, NSUnderlyingErrorKey, NSUserDefaults
from PyQt5.QtCore import QObject, QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import QApplication

from .log import logger


def _format_sparkle_error(error: NSError) -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    details = []
    seen = set()
    for depth in range(8):
        if id(error) in seen:
            details.append("underlying error chain contains a cycle")
            break
        seen.add(id(error))
        user_info = dict(error.userInfo() or {})
        underlying = user_info.pop(NSUnderlyingErrorKey, None)
        details.append(
            f"error[{depth}]: domain={error.domain()!r}, code={error.code()}, "
            f"description={error.localizedDescription()!r}, "
            f"failure_reason={error.localizedFailureReason()!r}, "
            f"recovery_suggestion={error.localizedRecoverySuggestion()!r}, "
            f"user_info={user_info!r}"
        )
        if underlying is None:
            break
        if not isinstance(underlying, NSError):
            details.append(f"underlying error: {underlying!r}")
            break
        error = underlying
    else:
        details.append("underlying error chain truncated after 8 errors")
    return "\n".join(details)


class NativeUpdater(Protocol):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def canCheckForUpdates(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...

    def automaticallyChecksForUpdates(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...

    def setAutomaticallyChecksForUpdates_(self, enabled: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...

    def checkForUpdatesInBackground(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...


class NativeController(Protocol):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def updater(self) -> NativeUpdater:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...

    def startUpdater(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...

    def checkForUpdates_(self, sender: object | None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        ...


class XJTUSparkleDelegate(NSObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    @objc.python_method
    def configure(self, owner: MacOSUpdater) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.owner = owner

    @objc.signature(b"v@:@")
    def updaterWillRelaunchApplication_(self, updater: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.owner.prepare_to_relaunch()

    @objc.signature(b"v@:@@")
    def updater_didAbortWithError_(self, updater: object, error: NSError) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            logger.info("Sparkle update cycle stopped:\n%s", _format_sparkle_error(error))
        except Exception:
            #
            logger.info("Sparkle update cycle stopped: %s (error details unavailable)", error, exc_info=True)
        finally:
            self.owner.cancel_relaunch()


class MacOSUpdater(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    stateChanged = pyqtSignal(bool, bool)

    def __init__(self, before_relaunch: Callable[[], None], cancel_relaunch: Callable[[], None], parent: QObject) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self._assert_main_thread()
        self._before_relaunch = before_relaunch
        self._cancel_relaunch = cancel_relaunch
        bundle = NSBundle.mainBundle()
        framework = Path(str(bundle.bundlePath())) / "Contents/Frameworks/Sparkle.framework"
        objc.loadBundle("Sparkle", {}, bundle_path=str(framework))
        self._delegate = XJTUSparkleDelegate.alloc().init()
        self._delegate.configure(self)
        controller_class = objc.lookUpClass("SPUStandardUpdaterController")
        self._controller = cast(NativeController, controller_class.alloc().initWithStartingUpdater_updaterDelegate_userDriverDelegate_(
            False, self._delegate, None,
        ))
        self._updater = self._controller.updater()
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._refresh_state)
        self._last_state: tuple[bool, bool] | None = None

    @staticmethod
    def _assert_main_thread() -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        app = QApplication.instance()
        if app is None or QThread.currentThread() != app.thread():
            raise RuntimeError("Sparkle must be used on the GUI main thread")

    def start(self, previous_auto_check: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._assert_main_thread()
        defaults = NSUserDefaults.standardUserDefaults()
        if not defaults.boolForKey_("XJTUSparklePreferencesMigrated"):
            self._updater.setAutomaticallyChecksForUpdates_(previous_auto_check)
            defaults.setBool_forKey_(True, "XJTUSparklePreferencesMigrated")
        self._controller.startUpdater()
        if self._updater.automaticallyChecksForUpdates():
            self._updater.checkForUpdatesInBackground()
        self._timer.start()
        self._refresh_state()

    def check_for_updates(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._assert_main_thread()
        if self._updater.canCheckForUpdates():
            self._controller.checkForUpdates_(None)
            self._refresh_state()

    def set_automatic_checks(self, enabled: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._assert_main_thread()
        self._updater.setAutomaticallyChecksForUpdates_(enabled)
        self._refresh_state()

    def _refresh_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        state = (bool(self._updater.canCheckForUpdates()), bool(self._updater.automaticallyChecksForUpdates()))
        if state != self._last_state:
            self._last_state = state
            self.stateChanged.emit(*state)

    def prepare_to_relaunch(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._before_relaunch()

    def cancel_relaunch(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._cancel_relaunch()
