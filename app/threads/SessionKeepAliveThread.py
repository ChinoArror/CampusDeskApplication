from __future__ import annotations

from PyQt5.QtCore import QThread, QObject

from app.utils.account import Account
from app.utils.log import logger
from app.utils.session_manager import KeepAliveReport


class SessionKeepAliveThread(QThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, account: Account, parent: QObject | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.account = account
        self.report: KeepAliveReport | None = None

    def run(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            self.report = self.account.session_manager.keep_alive_logged_in_sessions(self.account.uuid)
        except Exception:
            logger.exception('\u540e\u53f0 Session \u4fdd\u6d3b\u7ebf\u7a0b\u6267\u884c\u5931\u8d25')
