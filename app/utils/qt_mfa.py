from __future__ import annotations

import queue
import threading

from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot

from app.utils.mfa import MFAAction, MFAActionType, MFACancelledError, MFARequest
from auth.new_login import NewLogin


class QtMFAProvider(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    requestMFA = pyqtSignal(object)
    #
    sendResult = pyqtSignal(object, bool, str)

    def __init__(self, parent: QObject | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        #
        self._dialog_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._active_queue: queue.Queue[MFAAction] | None = None
        self._active_request: MFARequest | None = None

    def handle(self, context: NewLogin.MFAContext, request: MFARequest) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._dialog_lock:
            action_queue: queue.Queue[MFAAction] = queue.Queue()
            with self._state_lock:
                self._active_queue = action_queue
                self._active_request = request

            self.requestMFA.emit(request)
            try:
                while True:
                    action = action_queue.get()
                    if action.type == MFAActionType.CANCEL:
                        raise MFACancelledError('\u5df2\u53d6\u6d88\u5b89\u5168\u9a8c\u8bc1\u3002')

                    if action.type == MFAActionType.SEND_CODE:
                        self._send_code(context, request)
                        continue

                    if action.type == MFAActionType.VERIFY_CODE:
                        context.verify_phone_code(action.code)
                        return action.trust_agent
            finally:
                with self._state_lock:
                    if self._active_queue is action_queue:
                        self._active_queue = None
                        self._active_request = None

    def report_send_result(self, request: MFARequest, success: bool, message: str = "") -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.sendResult.emit(request, success, message)

    @pyqtSlot(object)
    def submit_action(self, action: MFAAction) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._state_lock:
            action_queue = self._active_queue
        if action_queue is not None:
            action_queue.put(action)

    def _send_code(self, context: NewLogin.MFAContext, request: MFARequest) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            context.send_verify_code()
        except Exception as exc:
            self.report_send_result(request, False, str(exc))
        else:
            self.report_send_result(request, True, "")
