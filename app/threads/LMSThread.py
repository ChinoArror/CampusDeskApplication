from enum import Enum

import requests
from PyQt5.QtCore import pyqtSignal

from auth import ServerError
from lms import LMSUtil
from .ProcessWidget import ProcessThread
from ..utils import accounts, logger, request_mfa
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError


class LMSAction(Enum):
    LOAD_COURSES = "load_courses"
    LOAD_ACTIVITIES = "load_activities"
    LOAD_ACTIVITY_DETAIL = "load_activity_detail"


class LMSThread(ProcessThread):
    coursesLoaded = pyqtSignal(dict, list)
    activitiesLoaded = pyqtSignal(int, list)
    activityDetailLoaded = pyqtSignal(int, dict)

    def __init__(self, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.util: LMSUtil | None = None
        self.action = LMSAction.LOAD_COURSES
        self.course_id: int | None = None
        self.activity_id: int | None = None
        #
        self.account = None

    @property
    def session(self):
        return self.account.session_manager.get_session("lms")

    def login(self):
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u601d\u6e90\u5b66\u5802...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        if not self.can_run:
            return False

        self.util = LMSUtil(self.session)
        self.setIndeterminate.emit(False)
        return True

    def _ensure_util(self) -> bool:
        return self.login()

    def run(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.can_run = True
        #
        self.account = accounts.current
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return

        self.progressChanged.emit(0)
        self.setIndeterminate.emit(False)

        try:
            if not self._ensure_util():
                self.canceled.emit()
                return
            if self.util is None:
                raise RuntimeError("LMS util is not initialized")

            if self.action == LMSAction.LOAD_COURSES:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u52a0\u8f7d\u8bfe\u7a0b\u5217\u8868...'))
                self.progressChanged.emit(40)
                user_info = self.util.get_user_info()
                if not self.can_run:
                    self.canceled.emit()
                    return

                self.progressChanged.emit(70)
                courses = self.util.get_my_courses()
                self.progressChanged.emit(100)
                self.coursesLoaded.emit(user_info, courses)

            elif self.action == LMSAction.LOAD_ACTIVITIES:
                if self.course_id is None:
                    raise ValueError(self.tr('\u8bfe\u7a0b ID \u4e0d\u80fd\u4e3a\u7a7a'))
                self.messageChanged.emit(self.tr('\u6b63\u5728\u52a0\u8f7d\u8bfe\u7a0b\u6d3b\u52a8...'))
                self.progressChanged.emit(40)
                activities = self.util.get_course_activities(self.course_id)
                self.progressChanged.emit(100)
                self.activitiesLoaded.emit(self.course_id, activities)

            elif self.action == LMSAction.LOAD_ACTIVITY_DETAIL:
                if self.activity_id is None:
                    raise ValueError(self.tr('\u6d3b\u52a8 ID \u4e0d\u80fd\u4e3a\u7a7a'))
                self.messageChanged.emit(self.tr('\u6b63\u5728\u52a0\u8f7d\u6d3b\u52a8\u8be6\u60c5...'))
                self.progressChanged.emit(40)
                detail = self.util.get_activity_detail(self.activity_id)
                self.progressChanged.emit(100)
                self.activityDetailLoaded.emit(self.activity_id, detail)

            else:
                raise ValueError(self.tr('\u672a\u77e5\u7684 LMS \u64cd\u4f5c'))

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
            self.hasFinished.emit()
