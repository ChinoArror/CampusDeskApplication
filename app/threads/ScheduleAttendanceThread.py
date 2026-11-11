import datetime
import json
import time

import requests
from PyQt5.QtCore import pyqtSignal

from attendance import Attendance
from auth import ServerError
from .ProcessWidget import ProcessThread
from ..sessions.attendance_session import AttendanceSession
from ..utils import accounts, logger, cfg, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError


class ScheduleAttendanceThread(ProcessThread):
    #
    result = pyqtSignal(list, list)
    #
    water_page_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.util = None
        self.start_date = None
        self.end_date = None
        #
        self.water_page = []
        #
        self.records = []
        #
        self.account = None

    @property
    def session(self) -> AttendanceSession:
        return self.account.session_manager.get_session("attendance")

    def login(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u8003\u52e4\u7cfb\u7edf...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            is_postgraduate=self.account.type == self.account.POSTGRADUATE,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        self.messageChanged.emit(self.tr('\u767b\u5f55\u8003\u52e4\u7cfb\u7edf\u6210\u529f\u3002'))

    def run(self):
        #
        self.can_run = True
        #
        self.water_page = []
        self.records = []
        #
        self.account = accounts.current
        #
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return
        if self.start_date is None or self.end_date is None:
            self.error.emit(self.tr('\u672a\u9009\u62e9\u65e5\u671f'), self.tr('\u8bf7\u5148\u9009\u62e9\u65e5\u671f'))
            self.canceled.emit()
            return

        try:
            #
            if self.session.has_login and self.session.validate_login():
                #
                self.util = Attendance(self.session, is_postgraduate=self.account.type == self.account.POSTGRADUATE)
            else:
                self.login()
                self.util = Attendance(self.session, is_postgraduate=self.account.type == self.account.POSTGRADUATE)
                if not self.can_run:
                    self.canceled.emit()
                    return

            #
            self.setIndeterminate.emit(False)
            self.progressChanged.emit(33)
            self.messageChanged.emit(self.tr('\u6b63\u5728\u67e5\u8be2\u8003\u52e4\u6d41\u6c34...'))
            today = datetime.date.today()
            while True:
                try:
                    if self.start_date <= today <= self.end_date:
                        water_page = self.util.getFlowRecordWithPage(1, 50)["data"]
                    else:
                        water_page = self.util.getFlowRecordByTime(self.start_date.strftime("%Y-%m-%d"), self.end_date.strftime("%Y-%m-%d"))
                except (ServerError, requests.Timeout, json.JSONDecodeError):
                    if cfg.autoRetryAttendance.value:
                        self.error.emit("", self.tr('\u67e5\u8be2\u8003\u52e4\u6d41\u6c34\u5931\u8d25\uff0c\u6b63\u5728\u91cd\u8bd5...'))
                        logger.exception('\u67e5\u8be2\u8003\u52e4\u6d41\u6c34\u5931\u8d25\uff0c\u6b63\u5728\u91cd\u8bd5...')
                        time.sleep(2)
                        continue
                    else:
                        raise
                else:
                    break

            self.water_page = water_page
            self.water_page_finished.emit()

            if not self.can_run:
                self.result.emit([], water_page)
                self.hasFinished.emit()
                return

            self.progressChanged.emit(66)
            self.messageChanged.emit(self.tr('\u6b63\u5728\u67e5\u8be2\u8003\u52e4\u4fe1\u606f...'))
            self.records = self.util.attendanceDetailByTime(
                self.start_date.strftime("%Y-%m-%d"),
                self.end_date.strftime("%Y-%m-%d"), 1, 50)
            self.progressChanged.emit(100)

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
        else:
            self.result.emit(self.records, water_page)
            self.hasFinished.emit()
