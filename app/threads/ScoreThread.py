from typing import Optional, List

import requests
from PyQt5.QtCore import pyqtSignal

from jwxt.schedule import Schedule
from jwxt.score import Score
from ..sessions.jwxt_session import JWXTSession
from ..threads.ProcessWidget import ProcessThread
from ..utils import accounts, logger, cfg, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError
from auth import ServerError


class ScoreThread(ProcessThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    #
    scores = pyqtSignal(list, bool)

    def __init__(self, term_number=None, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.term_number: Optional[List] = term_number
        self.util: Optional[Score] = None
        self.allow_qrcode_login = True
        #
        self.account = None

    @property
    def session(self) -> JWXTSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.account.session_manager.get_session("jwxt")

    def login(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u6559\u52a1\u7cfb\u7edf...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
            allow_qrcode_login=self.allow_qrcode_login,
        )
        if not self.can_run:
            return False

        #
        self.messageChanged.emit(self.tr('\u6b63\u5728\u8fdb\u5165\u6210\u7ee9\u9875\u9762...'))
        self.util = Score(self.session)
        self.setIndeterminate.emit(False)

        return True

    def run(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.can_run = True
        #
        self.account = accounts.current
        #
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return

        self.setIndeterminate.emit(False)
        self.progressChanged.emit(0)

        try:
            result = self.login()
            if not result:
                self.canceled.emit()
                return
            self.progressChanged.emit(66)
            self.messageChanged.emit('\u6b63\u5728\u83b7\u53d6\u6210\u7ee9...')
            if not self.can_run:
                return

            #
            if self.term_number == []:
                schedule = Schedule(self.session)
                self.term_number = [schedule.termString]

            result = self.util.grade(self.term_number, jwapp_format=True)
            #
            if cfg.useScoreReport.value:
                all_course_names = [one["courseName"] for one in result]
                self.messageChanged.emit('\u6b63\u5728\u901a\u8fc7\u6210\u7ee9\u5355\u83b7\u53d6\u66f4\u591a\u6210\u7ee9...')
                self.progressChanged.emit(80)
                if not self.can_run:
                    return
                try:
                    reported_result = self.util.reported_grade(student_id=self.account.username, term=self.term_number)
                except ValueError:
                    #
                    raise ServerError(103, self.tr('\u6210\u7ee9\u5355\u9875\u9762\u89e3\u6790\u5931\u8d25\uff0c\u65e0\u6cd5\u5728\u672a\u8bc4\u6559\u60c5\u51b5\u4e0b\u83b7\u5f97\u6210\u7ee9\u3002\u8bf7\u8003\u8651\u524d\u5f80 GitHub \u63d0\u4ea4 issue\u3002'))
                for course in reported_result:
                    if course["courseName"] not in all_course_names:
                        result.append(course)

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
            self.scores.emit(result, False)
            self.hasFinished.emit()
