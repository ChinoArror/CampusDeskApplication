import requests
from PyQt5.QtCore import pyqtSignal

from auth import get_session
from notification import NotificationManager
from .ProcessWidget import ProcessThread
from ..utils import logger


class NoticeThread(ProcessThread):
    notices = pyqtSignal(list)

    def __init__(self, manager: NotificationManager, pages=1, session=None, parent=None):
        super().__init__(parent)
        self.notice_manager = manager
        if session is None:
            session = get_session()
        self.session = session
        self.pages = pages

    def run(self):
        self.can_run = True

        self.progressChanged.emit(0)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u53d6\u901a\u77e5...'))
        self.setIndeterminate.emit(True)
        try:
            notices = self.notice_manager.get_notifications(pages=self.pages)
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
            if not self.can_run:
                self.canceled.emit()
                return

            if self.notice_manager.last_errors:
                failed = list(self.notice_manager.last_errors.items())
                details = "\n".join(f"{source}: {error}" for source, error in failed[:3])
                if len(failed) > 3:
                    details += self.tr('\n\u53e6\u6709 {count} \u4e2a\u6765\u6e90\u5931\u8d25').format(count=len(failed) - 3)
                self.error.emit(self.tr('\u90e8\u5206\u6765\u6e90\u83b7\u53d6\u5931\u8d25'), details)
            self.notices.emit(notices)
            self.hasFinished.emit()
