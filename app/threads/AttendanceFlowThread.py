import json
import time

import requests

from auth import ServerError
from ..sessions.attendance_session import AttendanceSession
from ..utils import Account, cfg, logger, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError
from attendance.attendance import Attendance
from .ProcessWidget import ProcessThread
from PyQt5.QtCore import QObject, pyqtSignal


class AttendanceFlowThread(ProcessThread):
    #
    flowRecord = pyqtSignal(dict)
    successMessage = pyqtSignal(str)

    def __init__(self, account: Account | None, size: int = 10, page: int = 1,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.account = account
        self.size = size
        self.page = page

    @property
    def session(self) -> AttendanceSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.account is None:
            raise ValueError(self.tr('\u8d26\u6237\u4fe1\u606f\u4e3a\u7a7a'))
        return self.account.session_manager.get_session("attendance")

    def login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.account is None:
            raise ValueError(self.tr('\u8d26\u6237\u4fe1\u606f\u4e3a\u7a7a'))

        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u68c0\u67e5\u8003\u52e4\u7cfb\u7edf\u767b\u5f55\u72b6\u6001...'))
        did_login = self.session.ensure_login(
            self.account.username,
            self.account.password,
            is_postgraduate=self.account.type == self.account.POSTGRADUATE,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        if did_login:
            self.messageChanged.emit(self.tr('\u767b\u5f55\u8003\u52e4\u7cfb\u7edf\u6210\u529f\u3002'))
        else:
            self.messageChanged.emit(self.tr('\u8003\u52e4\u7cfb\u7edf\u767b\u5f55\u72b6\u6001\u6709\u6548\u3002'))
        return did_login

    def search(self, session: AttendanceSession) -> dict[str, object]:
        if self.account is None:
            raise ValueError(self.tr('\u8d26\u6237\u4fe1\u606f\u4e3a\u7a7a'))

        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u67e5\u8be2\u8003\u52e4\u6d41\u6c34...'))
        lookup_wrapper = Attendance(session, is_postgraduate=self.account.type == self.account.POSTGRADUATE)
        while True:
            try:
                result = lookup_wrapper.getFlowRecordWithPage(self.page, self.size)
            except (ServerError, json.JSONDecodeError, requests.Timeout):
                if cfg.autoRetryAttendance.value:
                    self.messageChanged.emit(self.tr('\u67e5\u8be2\u8003\u52e4\u6d41\u6c34\u5931\u8d25\uff0c\u6b63\u5728\u91cd\u8bd5...'))
                    time.sleep(2)
                    continue
                else:
                    raise
            else:
                break
        return result

    def run(self) -> None:
        #
        self.can_run = True
        try:
            if self.account is None:
                raise ValueError(self.tr('\u8d26\u6237\u4fe1\u606f\u4e3a\u7a7a'))

            self.login()
            result = self.search(self.session)
            self.flowRecord.emit(result)
            self.successMessage.emit(self.tr('\u83b7\u5f97\u8003\u52e4\u6d41\u6c34\u6210\u529f\u3002'))
            self.hasFinished.emit()
        except QRCodeLoginCancelledError as e:
            logger.info('\u4e8c\u7ef4\u7801\u767b\u5f55\u5df2\u53d6\u6d88\uff1a%s', e)
            self.error.emit(self.tr('\u626b\u7801\u767b\u5f55\u5df2\u53d6\u6d88'), self.tr('\u5df2\u53d6\u6d88\u626b\u7801\u767b\u5f55\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
            self.canceled.emit()
        except QRCodeLoginUnavailableError as e:
            logger.error('\u4e8c\u7ef4\u7801\u767b\u5f55\u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
            self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), str(e))
            self.canceled.emit()
        except MFACancelledError as e:
            logger.info('MFA \u9a8c\u8bc1\u5df2\u53d6\u6d88\uff1a%s', e)
            self.error.emit(self.tr('\u5b89\u5168\u9a8c\u8bc1\u5df2\u53d6\u6d88'), self.tr('\u5df2\u53d6\u6d88\u5b89\u5168\u9a8c\u8bc1\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
            self.canceled.emit()
        except MFAUnavailableError as e:
            logger.error('MFA \u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
            self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), str(e))
            self.canceled.emit()
        except ServerError as e:
            logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
            if e.code == 102:
                self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), self.tr('\u9700\u8981\u8fdb\u884c\u4e24\u6b65\u9a8c\u8bc1\uff0c\u8bf7\u524d\u5f80\u8d26\u6237\u754c\u9762\uff0c\u9009\u62e9\u5bf9\u5e94\u8d26\u6237\u8fdb\u884c\u9a8c\u8bc1\u3002'))
                request_mfa(self.account)
            else:
                self.error.emit(self.tr('\u670d\u52a1\u5668\u9519\u8bef'), e.message)
            self.canceled.emit()
        except requests.ConnectionError:
            logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u65e0\u7f51\u7edc\u8fde\u63a5'), self.tr('\u8bf7\u68c0\u67e5\u7f51\u7edc\u8fde\u63a5\uff0c\u7136\u540e\u91cd\u8bd5\u3002'))
            self.canceled.emit()
        except requests.RequestException as e:
            logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u7f51\u7edc\u9519\u8bef'), str(e))
            self.canceled.emit()
        except Exception as e:
            logger.error('\u5176\u4ed6\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u5176\u4ed6\u9519\u8bef'), str(e))
            self.canceled.emit()
