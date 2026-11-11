from __future__ import annotations

from enum import Enum

from requests import HTTPError

from app.utils import logger, cfg
from auth import ServerError
from PyQt5.QtCore import QThread, pyqtSignal

from auth.new_login import NewLogin, LoginState
from app.utils.mfa import MFACancelledError, MFAProvider, MFARequest, MFAUnavailableError
from ywtb import YWTBLogin
from ywtb.util import YWTBUtil


class LoginChoice(Enum):
    GET_SHOW_CAPTCHA = 0,
    GET_CAPTCHA_CODE = 1,
    LOGIN = 2,
    GET_STUDENT_ID = 3
    FINISH_LOGIN = 4


class LoginThread(QThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    isShowCaptcha = pyqtSignal(bool)
    captchaCode = pyqtSignal(bytes)
    #
    #
    studentInfo = pyqtSignal(str, object, str)
    #
    loginFailed = pyqtSignal(bool, str)
    #
    loginSuccess = pyqtSignal()
    #
    needChooseAccount = pyqtSignal()
    LoginChoice = LoginChoice

    def __init__(
            self,
            choice: LoginChoice,
            username: str,
            password: str,
            captcha: str | None = None,
            mfa_provider: MFAProvider | None = None,
            parent=None):
        super().__init__(parent)
        self.choice = choice
        self.username = username
        self.password = password
        self.captcha = captcha
        #
        self.login = None
        #
        self.accountType = None
        #
        self.mfa_provider = mfa_provider
        #
        self.trustAgent = True

    def run(self):
        try:
            self.login = self.login or YWTBLogin(visitor_id=str(cfg.loginId.value))
            if self.choice == LoginChoice.GET_SHOW_CAPTCHA:
                result = self.login.isShowJCaptchaCode()
                self.isShowCaptcha.emit(result)

            elif self.choice == LoginChoice.GET_CAPTCHA_CODE:
                code = self.login.getJCaptchaCode()
                self.captchaCode.emit(code)

            elif self.choice == LoginChoice.LOGIN:
                try:
                    #
                    status, info = self.login.login(self.username, self.password, self.captcha or "", trust_agent=self.trustAgent)
                    self._handle_login_status(status, info)
                except (MFACancelledError, MFAUnavailableError) as e:
                    logger.info('MFA \u9a8c\u8bc1\u672a\u5b8c\u6210\uff1a%s', e)
                    self.loginFailed.emit(False, str(e))
                except ServerError as e:
                    logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
                    self.loginFailed.emit(True, e.message)

            elif self.choice == LoginChoice.FINISH_LOGIN:
                try:
                    if self.accountType is None:
                        raise ValueError('\u5fc5\u987b\u9009\u62e9\u8d26\u6237\u7c7b\u578b')
                    status, info = self.login.login(account_type=self.accountType, trust_agent=self.trustAgent)
                    self._handle_login_status(status, info)
                except (MFACancelledError, MFAUnavailableError) as e:
                    logger.info('MFA \u9a8c\u8bc1\u672a\u5b8c\u6210\uff1a%s', e)
                    self.loginFailed.emit(False, str(e))
                except ServerError as e:
                    logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
                    self.loginFailed.emit(False, e.message)
            elif self.choice == LoginChoice.GET_STUDENT_ID:
                try:
                    ywtb_util = YWTBUtil(self.login.session)
                    result = ywtb_util.getUserInfo()
                except HTTPError as e:
                    logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
                    self.loginFailed.emit(False, str(e))
                except Exception as e:
                    logger.error('\u5176\u4ed6\u9519\u8bef', exc_info=True)
                    self.loginFailed.emit(False, str(e))
                else:
                    if result["attributes"]["identityTypeCode"] == "S01":
                        account_type = NewLogin.AccountType.UNDERGRADUATE
                    elif result["attributes"]["identityTypeCode"] == "S02":
                        account_type = NewLogin.AccountType.POSTGRADUATE
                    else:
                        raise ServerError(-1, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u672a\u77e5\u7684\u8eab\u4efd\u7c7b\u578b\u4ee3\u7801\uff1a' + result["attributes"]["identityTypeCode"])
                    self.studentInfo.emit(result["username"], account_type, result["attributes"]["userName"])
            else:
                raise ValueError("Invalid choice")
        except ServerError as e:
            logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
            self.loginFailed.emit(True, e.message)
        except Exception as e:
            logger.error('\u5176\u4ed6\u9519\u8bef', exc_info=True)
            self.loginFailed.emit(False, str(e))

    def _handle_login_status(self, status: LoginState, info: NewLogin.MFAContext | object | None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        while True:
            if status == LoginState.SUCCESS:
                self.loginSuccess.emit()
                return

            if status == LoginState.REQUIRE_ACCOUNT_CHOICE:
                self.needChooseAccount.emit()
                return

            if status == LoginState.REQUIRE_MFA:
                if not isinstance(info, NewLogin.MFAContext):
                    raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u65e0\u6cd5\u8bc6\u522b\u7684 MFA \u4e0a\u4e0b\u6587\u3002')
                if self.mfa_provider is None:
                    raise MFAUnavailableError('\u767b\u5f55\u9700\u8981 MFA \u9a8c\u8bc1\uff0c\u4f46\u5f53\u524d\u6ca1\u6709\u53ef\u7528\u7684 MFA \u4ea4\u4e92\u63d0\u4f9b\u8005\u3002')
                phone_number = info.get_phone_number()
                request = MFARequest(
                    #
                    account_uuid="login-draft",
                    #
                    account_name=self.username,
                    site_key="account-login",
                    site_name='\u7edf\u4e00\u8eab\u4efd\u8ba4\u8bc1',
                    phone_number=phone_number,
                )
                self.trustAgent = self.mfa_provider.handle(info, request)
                status, info = self.login.login(trust_agent=self.trustAgent)
                continue

            if status == LoginState.FAIL:
                logger.error('\u767b\u5f55\u9519\u8bef: \n%s', info)
                self.loginFailed.emit(True, str(info))
                return

            raise ValueError('\u672a\u77e5\u7684\u767b\u5f55\u72b6\u6001')
