from __future__ import annotations

import queue
import threading
import time

from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot
import requests

from app.utils.qrcode_login import (
    QRCodeLoginAction,
    QRCodeLoginActionType,
    QRCodeLoginCancelledError,
    QRCodeLoginProvider,
    QRCodeLoginRequest,
    QRCodeLoginResult,
)
from auth.new_qrcode_login import QRCodeLoginMixin, QRCodeLoginStatus


class QtQRCodeLoginProvider(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    requestQRCode = pyqtSignal(object)
    imageReady = pyqtSignal(object, object)
    statusChanged = pyqtSignal(object, str)
    finished = pyqtSignal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self._dialog_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._active_queue: queue.Queue[QRCodeLoginAction] | None = None
        self._active_request: QRCodeLoginRequest | None = None

    def handle(self, login_util: QRCodeLoginMixin, request: QRCodeLoginRequest) -> QRCodeLoginResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._dialog_lock:
            action_queue: queue.Queue[QRCodeLoginAction] = queue.Queue()
            with self._state_lock:
                self._active_queue = action_queue
                self._active_request = request

            self.requestQRCode.emit(request)
            polling_enabled = False
            completed = False
            try:
                self._refresh_qrcode(login_util, request)
                polling_enabled = True
                while True:
                    action = self._take_action(action_queue)
                    if action is not None:
                        if action.type == QRCodeLoginActionType.CANCEL:
                            raise QRCodeLoginCancelledError('\u5df2\u53d6\u6d88\u4e8c\u7ef4\u7801\u767b\u5f55\u3002')
                        if action.type == QRCodeLoginActionType.REFRESH:
                            self._refresh_qrcode(login_util, request)
                            polling_enabled = True

                    if polling_enabled:
                        try:
                            result = login_util.poll_qrcode_status()
                        except requests.Timeout:
                            self.statusChanged.emit(request, '\u4e8c\u7ef4\u7801\u72b6\u6001\u68c0\u67e5\u8d85\u65f6\uff0c\u6b63\u5728\u91cd\u8bd5\u3002')
                            self._sleep_or_handle_cancel(action_queue)
                            continue
                        except requests.RequestException:
                            self.statusChanged.emit(request, '\u4e8c\u7ef4\u7801\u72b6\u6001\u68c0\u67e5\u5931\u8d25\uff0c\u8bf7\u5237\u65b0\u4e8c\u7ef4\u7801\u3002')
                            polling_enabled = False
                            self._sleep_or_handle_cancel(action_queue)
                            continue
                        self.statusChanged.emit(request, result.message)
                        if result.status == QRCodeLoginStatus.AUTHORIZED:
                            completed = True
                            self.finished.emit(request)
                            return QRCodeLoginResult(result.user_id, result.state_key)
                        if result.status in (
                                QRCodeLoginStatus.CANCELLED,
                                QRCodeLoginStatus.EXPIRED,
                                QRCodeLoginStatus.ERROR):
                            polling_enabled = False

                    self._sleep_or_handle_cancel(action_queue)
            finally:
                if not completed:
                    self.finished.emit(request)
                with self._state_lock:
                    if self._active_queue is action_queue:
                        self._active_queue = None
                        self._active_request = None

    @pyqtSlot(object)
    def submit_action(self, action: QRCodeLoginAction) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._state_lock:
            action_queue = self._active_queue
        if action_queue is not None:
            action_queue.put(action)

    def _refresh_qrcode(self, login_util: QRCodeLoginMixin, request: QRCodeLoginRequest) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        image = login_util.get_qrcode_image()
        self.imageReady.emit(request, image)
        self.statusChanged.emit(request, '\u8bf7\u4f7f\u7528\u79fb\u52a8\u4ea4\u901a\u5927\u5b66 App \u626b\u7801\u767b\u5f55\u3002')

    def _take_action(self, action_queue: queue.Queue[QRCodeLoginAction]) -> QRCodeLoginAction | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            return action_queue.get_nowait()
        except queue.Empty:
            return None

    def _sleep_or_handle_cancel(self, action_queue: queue.Queue[QRCodeLoginAction]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        deadline = time.time() + 2.0
        while time.time() < deadline:
            action = self._take_action(action_queue)
            if action is not None:
                action_queue.put(action)
                return
            time.sleep(0.1)
