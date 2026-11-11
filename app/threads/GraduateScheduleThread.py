#
import requests
from PyQt5.QtCore import pyqtSignal

from auth import GMIS_LOGIN_URL, ServerError
from auth.new_login import NewLogin
from gmis.schedule import GraduateSchedule
from ..sessions.gmis_session import GMISSession
from ..threads.ProcessWidget import ProcessThread
from ..utils import accounts, logger, cfg, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError


class GraduateScheduleThread(ProcessThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    #
    schedule = pyqtSignal(dict)

    def __init__(self, term_number=None, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.util = None
        self.term_number = term_number
        #
        self.account = None

    @property
    def session(self) -> GMISSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.account.session_manager.get_session("gmis")

    def login(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u7814\u7a76\u751f\u7ba1\u7406\u4fe1\u606f\u7cfb\u7edf...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        if not self.can_run:
            return False

        #
        self.util = GraduateSchedule(self.session)
        self.setIndeterminate.emit(False)

        return True

    def run(self):
        #
        self.can_run = True
        #
        self.account = accounts.current
        #
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return
        if self.account.type != self.account.POSTGRADUATE:
            self.error.emit(self.tr('\u8d26\u6237\u7c7b\u578b\u9519\u8bef'), self.tr('\u5f53\u524d\u8d26\u6237\u4e0d\u662f\u7814\u7a76\u751f\u8d26\u6237\uff0c\u8bf7\u5207\u6362\u5230\u7814\u7a76\u751f\u8d26\u6237\u540e\u91cd\u8bd5\u3002'))
            self.canceled.emit()
            return

        try:
            result = self.login()
            if not result:
                self.canceled.emit()
                return

            self.progressChanged.emit(66)
            self.messageChanged.emit('\u6b63\u5728\u83b7\u53d6\u8bfe\u8868\u4fe1\u606f...')
            result = self.util.getSchedule(timestamp=self.term_number)

            self.progressChanged.emit(88)
            self.messageChanged.emit('\u6b63\u5728\u83b7\u53d6\u5b66\u671f\u5f00\u59cb\u65f6\u95f4...')

            date_map = self.util.getStartOfTermMap()
            term_string = self.util.getCurrentTerm()
            start_date = date_map.get(self.term_number or term_string, None)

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
                "lessons": result,
                "term_number": self.term_number if self.term_number is not None else term_string,
                "start_date": start_date
            })
            self.hasFinished.emit()
