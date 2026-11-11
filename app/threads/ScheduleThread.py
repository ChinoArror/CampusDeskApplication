import requests
from PyQt5.QtCore import pyqtSignal

from auth import ServerError
from .ProcessWidget import ProcessThread
from ..sessions.attendance_session import AttendanceSession
from ..sessions.jwxt_session import JWXTSession
from ..sessions.js_session import JsSession
from ..utils import logger, accounts, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError
from attendance import Attendance
from jwxt.schedule import Schedule


class ScheduleThread(ProcessThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    schedule = pyqtSignal(dict)
    exam = pyqtSignal(dict)

    def __init__(self, term_number=None, parent=None):
        super().__init__(parent)
        self.term_number = term_number
        self._attendance = None
        #
        self.account = None

    @property
    def attendance_session(self) -> AttendanceSession:
        return self.account.session_manager.get_session("attendance")

    @property
    def jwxt_session(self) -> JWXTSession:
        return self.account.session_manager.get_session("jwxt")

    @property
    def js_session(self) -> JsSession:
        return self.account.session_manager.get_session("js")

    def login_attendance(self) -> bool:
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u8003\u52e4\u7cfb\u7edf...'))
        self.attendance_session.ensure_login(
            self.account.username, self.account.password,
            is_postgraduate=self.account.type == self.account.POSTGRADUATE,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        if not self.can_run:
            return False
        self._attendance = Attendance(
            self.attendance_session,
            is_postgraduate=self.account.type == self.account.POSTGRADUATE,
        )
        self.setIndeterminate.emit(False)
        return True

    def login_jwxt(self):
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u6559\u52a1\u7cfb\u7edf...'))
        self.jwxt_session.ensure_login(
            self.account.username, self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        if not self.can_run:
            return False
        self._jwxt_schedule = Schedule(self.jwxt_session)
        self.setIndeterminate.emit(False)
        return True

    def try_attendance(self, term_name: str) -> list | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            self.messageChanged.emit('\u6b63\u5728\u901a\u8fc7\u8003\u52e4\u7cfb\u7edf\u83b7\u53d6\u8bfe\u8868...')
            return self._attendance.getScheduleLessons(term_name=term_name)
        except Exception as e:
            logger.warning('\u8003\u52e4\u7cfb\u7edf\u8bfe\u8868\u83b7\u53d6\u5931\u8d25: %s', e)
            return None

    def try_js(self, term_name: str) -> list | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            self.messageChanged.emit('\u6b63\u5728\u901a\u8fc7\u6559\u5b66\u670d\u52a1\u5e73\u53f0\u83b7\u53d6\u8bfe\u8868...')
            self.js_session.ensure_login(
                self.account.username,
                self.account.password,
                account=self.account,
                mfa_provider=self.account.session_manager.mfa_provider,
            )
            return self.js_session.get_schedule_lessons(term_name)
        except (MFACancelledError, QRCodeLoginCancelledError,
                MFAUnavailableError, QRCodeLoginUnavailableError):
            raise
        except Exception as e:
            logger.warning('js \u8bfe\u8868\u83b7\u53d6\u5931\u8d25: %s', e)
            return None

    def run(self):
        self.can_run = True
        #
        self.account = accounts.current
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return

        try:
            #
            term_name = self.term_number
            self.progressChanged.emit(25)

            #
            attendance_ok = self.login_attendance()
            lessons = None
            term_info = None
            if attendance_ok:
                lessons = self.try_attendance(term_name)
                if lessons is not None:
                    term_info = self._attendance.getNearTerm()

            #
            if lessons is None:
                lessons = self.try_js(term_name)

            if lessons is None:
                raise ServerError(500, self.tr('\u65e0\u6cd5\u83b7\u53d6\u8bfe\u8868\uff1a\u6240\u6709\u6570\u636e\u6e90\u5747\u5931\u8d25'))

            start_date = term_info["startDate"] if term_info else None
            term_number = term_name or (term_info["name"] if term_info else "")

            self.progressChanged.emit(66)

            #
            self.messageChanged.emit('\u6b63\u5728\u83b7\u53d6\u8003\u8bd5\u65f6\u95f4...')
            exam = {}
            exam_term = ""
            try:
                if self.login_jwxt():
                    exam = self._jwxt_schedule.getExamSchedule(timestamp=self.term_number)
                    exam_term = self.term_number or self._jwxt_schedule.termString
            except Exception as e:
                logger.warning('\u83b7\u53d6\u8003\u8bd5\u4fe1\u606f\u5931\u8d25\uff0c\u8df3\u8fc7\u8003\u8bd5\u67e5\u8be2\uff1a%s', e)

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
            self.schedule.emit({
                "lessons": lessons,
                "term_number": term_number,
                "start_date": start_date,
            })
            self.exam.emit({
                "exams": exam,
                "term_number": exam_term,
            })
            self.hasFinished.emit()
