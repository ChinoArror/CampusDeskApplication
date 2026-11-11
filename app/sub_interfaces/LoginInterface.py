from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QPixmap, QImage
from PyQt5.QtWidgets import QVBoxLayout, QWidget, QFrame, QHBoxLayout, QDialog
from qfluentwidgets import TitleLabel, ScrollArea, LineEdit, PasswordLineEdit, PrimaryPushButton, PushButton, \
    ImageLabel, InfoBar, InfoBarPosition, StateToolTip, isDarkTheme, Theme, MessageBox

from auth.new_login import NewLogin
from ..threads.LoginThreads import LoginThread
from ..utils import StyleSheet, cfg, accounts
from ..utils.mfa import MFAProvider


class LoginInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    #
    loginSuccess = pyqtSignal(str, str, object, str)
    loginFail = pyqtSignal()
    cancel = pyqtSignal()

    def __init__(self, parent=None, mfa_provider: MFAProvider | None = None):
        super().__init__(parent)

        self.setObjectName("LoginInterface")
        self.view = QWidget(self)
        self.view.setObjectName("scrollWidget")

        self.vBoxLayout = QVBoxLayout(self.view)
        self.vBoxLayout.setAlignment(Qt.AlignHCenter)

        self.setWidget(self.view)
        self.setWidgetResizable(True)

        #
        self.titleLabel = TitleLabel(self.tr('\u767b\u5f55'), self.view)
        self.vBoxLayout.addWidget(self.titleLabel, alignment=Qt.AlignHCenter)

        #
        self.namePwdFrame = QFrame(self.view)
        self.namePwdFrame.setObjectName("NamePwdFrame")
        self.vBoxLayout.addWidget(self.namePwdFrame)
        self.namePwdFrame.setContentsMargins(0, 0, 0, 30)
        vBoxLayout = QVBoxLayout(self.namePwdFrame)
        vBoxLayout.setAlignment(Qt.AlignHCenter)
        #
        self.userNameEdit = LineEdit(self.namePwdFrame)
        self.userNameEdit.setPlaceholderText(self.tr('\u5b66\u53f7/\u624b\u673a\u53f7/\u90ae\u7bb1'))
        vBoxLayout.addWidget(self.userNameEdit)

        #
        self.passwordEdit = PasswordLineEdit(self.namePwdFrame)
        self.passwordEdit.setPlaceholderText(self.tr('\u5bc6\u7801'))
        vBoxLayout.addWidget(self.passwordEdit)

        #
        self.captchaFrame = QFrame(self.view)
        self.captchaFrame.setObjectName("CaptchaFrame")
        self.vBoxLayout.addWidget(self.captchaFrame)
        hBoxLayout = QHBoxLayout(self.captchaFrame)
        hBoxLayout.setAlignment(Qt.AlignHCenter)
        self.captchaEdit = LineEdit(self.captchaFrame)
        self.captchaEdit.setPlaceholderText(self.tr('\u9a8c\u8bc1\u7801'))
        hBoxLayout.addWidget(self.captchaEdit)
        self.captchaLabel = ImageLabel(self.captchaFrame)
        hBoxLayout.addWidget(self.captchaLabel)
        #
        self.captchaFrame.setVisible(False)

        #
        self.loginButton = PrimaryPushButton(self.tr('\u767b\u5f55'), self)
        self.vBoxLayout.addWidget(self.loginButton)
        self.cancelButton = PushButton(self.tr('\u53d6\u6d88'), self)
        self.vBoxLayout.addWidget(self.cancelButton)

        #
        self.stateToolTip = None
        #
        #
        #
        self.showRepeatHint = False

        #
        StyleSheet.LOGIN_INTERFACE.apply(self)

        #
        self._captcha_required = False
        self.mfa_provider = mfa_provider
        self.__thread = LoginThread(LoginThread.LoginChoice.GET_SHOW_CAPTCHA, "", "", mfa_provider=self.mfa_provider,
                                    parent=self)
        #
        self.__username = ""
        self.__password = ""
        self.__captcha = ""

        #
        self.loginButton.clicked.connect(self.on_loginButton_clicked)
        self.cancelButton.clicked.connect(self.on_cancelButton_clicked)
        self.captchaLabel.clicked.connect(self.on_refresh_captcha_clicked)
        self.loginSuccess.connect(self.on_login_success)

        self.__thread.needChooseAccount.connect(self.__on_choose_account)
        self.__thread.loginSuccess.connect(self.__on_login_success)
        self.__thread.loginFailed.connect(self.__on_login_fail)
        self.__thread.captchaCode.connect(self.__on_receive_captcha_code)
        self.__thread.studentInfo.connect(self.__on_getID_success)

    def _show_captcha(self, refresh=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.captchaFrame.setVisible(True)
        if refresh:
            self.on_refresh_captcha_clicked()
        self._captcha_required = True

    def _hide_captcha(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.captchaFrame.setVisible(False)
        self.captchaEdit.clear()
        self._captcha_required = False

    def resetLogin(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.__thread.login = None

    def _lock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.loginButton.setDisabled(True)
        self.stateToolTip = StateToolTip('\u767b\u5f55\u4e2d', '\u8bf7\u7a0d\u7b49...', self)
        self.stateToolTip.move(self.stateToolTip.getSuitablePos())
        self.stateToolTip.show()

    def _unlock(self, success=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.loginButton.setDisabled(False)
        if success:
            self.stateToolTip.setContent('\u767b\u5f55\u6210\u529f')
            self.stateToolTip.setState(True)
        else:
            self.stateToolTip.hide()

    @pyqtSlot()
    def on_loginButton_clicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.userNameEdit.text() == "" or self.passwordEdit.text() == "":
            InfoBar.warning(title='\u7528\u6237\u540d\u6216\u5bc6\u7801\u672a\u586b\u5199', content="", orient=Qt.Horizontal, isClosable=False,
                            position=InfoBarPosition.TOP_RIGHT, duration=3000, parent=self)
            return
        if self.captchaEdit.text() == "" and self._captcha_required:
            InfoBar.warning(title='\u9a8c\u8bc1\u7801\u672a\u586b\u5199', content="", orient=Qt.Horizontal, isClosable=False,
                            position=InfoBarPosition.TOP_RIGHT, duration=3000, parent=self)
            return
        #
        #
        self._lock()
        self.__username = self.userNameEdit.text()
        self.__password = self.passwordEdit.text()
        self.__captcha = self.captchaEdit.text()

        #
        #
        #
        #
        #
        #
        #
        #
        if self._captcha_required:
            self.__on_isShowCaptcha_finished(True)
        else:
            self.__thread.username = self.__username
            self.__thread.choice = LoginThread.LoginChoice.GET_SHOW_CAPTCHA
            self.__thread.isShowCaptcha.connect(self.__on_isShowCaptcha_finished)
            self.__thread.start()

    def keyReleaseEvent(self, a0):
        if a0.key() == Qt.Key_Escape:
            self.on_cancelButton_clicked()
        if a0.key() == Qt.Key_Return:
            self.on_loginButton_clicked()

    @staticmethod
    def checkForSameId(id_: str):
        for account in accounts:
            if account.username == id_:
                return True
        return False

    @pyqtSlot()
    def on_cancelButton_clicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.cancel.emit()

    @pyqtSlot()
    def on_refresh_captcha_clicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.userNameEdit.text():
            return
        self.__thread.username = self.userNameEdit.text()
        self.__thread.choice = LoginThread.LoginChoice.GET_CAPTCHA_CODE
        self.__thread.start()

    @pyqtSlot(bytes)
    def __on_receive_captcha_code(self, code: bytes):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.captchaLabel.setPixmap(QPixmap.fromImage(QImage.fromData(code)))
        self.captchaLabel.setScaledContents(True)
        self.captchaLabel.setFixedSize(100, 30)
        self.captchaLabel.setToolTip('\u70b9\u51fb\u5237\u65b0\u9a8c\u8bc1\u7801')

    @pyqtSlot()
    def __on_choose_account(self):
        w = MessageBox(self.tr('\u9009\u62e9\u8d26\u6237'), self.tr('\u4f60\u7684\u8d26\u53f7\u4e0b\u540c\u65f6\u5b58\u5728\u672c\u79d1\u751f\u8d26\u53f7\u4e0e\u7814\u7a76\u751f\u8d26\u53f7\u3002\u4f60\u60f3\u767b\u5f55\u54ea\u4e00\u4e2a\u8d26\u53f7\uff1f'), self)
        w.yesButton.setText(self.tr('\u7814\u7a76\u751f'))
        w.cancelButton.setText(self.tr('\u672c\u79d1\u751f'))
        if w.exec():
            self.__thread.accountType = NewLogin.POSTGRADUATE
        else:
            self.__thread.accountType = NewLogin.UNDERGRADUATE

        self.__thread.choice = LoginThread.LoginChoice.FINISH_LOGIN
        self.__thread.start()

    @pyqtSlot()
    def __on_login_success(self):
        self.__thread.choice = self.__thread.LoginChoice.GET_STUDENT_ID
        self.__thread.start()

    @pyqtSlot(str, object, str)
    def __on_getID_success(self, id_: str, type_: object, name: str):
        if self.checkForSameId(id_) and self.showRepeatHint:
            w = MessageBox(self.tr('\u8d26\u6237\u5df2\u7ecf\u5b58\u5728'), self.tr('\u5982\u679c\u540c\u65f6\u767b\u5f55\u591a\u4e2a\u76f8\u540c\u7684\u8d26\u6237\u5e76\u9891\u7e41\u5207\u6362\uff0c\u5219\u8bbf\u95ee\u53ea\u5141\u8bb8\u5355\u5904\u767b\u5f55\u7684\u7f51\u7ad9\u65f6\u53ef\u80fd\u9047\u5230\u95ee\u9898\u3002\n\u662f\u5426\u4ecd\u8981\u7ee7\u7eed\uff1f'), self)
            w.yesButton.setText(self.tr('\u7ee7\u7eed'))
            w.cancelButton.setText(self.tr('\u53d6\u6d88'))
            if w.exec():
                self.loginSuccess.emit(id_, self.__password, type_, name)
                self._unlock(True)
            else:
                self._unlock(False)
        else:
            self.loginSuccess.emit(id_, self.__password, type_, name)
            self._unlock(True)
        #
        #
        self.resetLogin()

    @pyqtSlot(bool)
    def __on_double_check_isShowCaptcha(self, show: bool):
        self.__thread.isShowCaptcha.disconnect(self.__on_double_check_isShowCaptcha)
        if show:
            self._show_captcha(refresh=True)
        else:
            self._hide_captcha()
        self._unlock(False)

    @pyqtSlot(bool, str)
    def __on_login_fail(self, is_recoverable: bool, msg: str):
        InfoBar.error('\u767b\u5f55\u5931\u8d25', msg,
                      orient=Qt.Horizontal, isClosable=False,
                      position=InfoBarPosition.TOP_RIGHT, duration=3000,
                      parent=self)
        if is_recoverable:
            self.__thread.username = self.__username
            self.__thread.choice = LoginThread.LoginChoice.GET_SHOW_CAPTCHA
            self.__thread.isShowCaptcha.connect(self.__on_double_check_isShowCaptcha)
            self.__thread.start()
        else:
            #
            self.resetLogin()
            self._unlock(False)

    @pyqtSlot(bool)
    def __on_isShowCaptcha_finished(self, show: bool):
        try:
            self.__thread.isShowCaptcha.disconnect(self.__on_isShowCaptcha_finished)
        except TypeError:
            pass
        #
        if show and not self._captcha_required:
            self._show_captcha(refresh=True)
            self._captcha_required = True
            InfoBar.info('\u8bf7\u8f93\u5165\u9a8c\u8bc1\u7801', "", orient=Qt.Horizontal, isClosable=True,
                         position=InfoBarPosition.TOP_RIGHT, duration=3000, parent=self)
            self._unlock(False)
            return
        if not show:
            self._hide_captcha()
        #
        self.__thread.username = self.__username
        self.__thread.password = self.__password
        self.__thread.choice = LoginThread.LoginChoice.LOGIN
        if self._captcha_required:
            self.__thread.captcha = self.__captcha
        self.__thread.start()

    @pyqtSlot(str, str)
    def on_login_success(self, username: str, password: str):
        self.userNameEdit.clear()
        self.passwordEdit.clear()
        self.captchaEdit.clear()

    def clearEdits(self):
        self.userNameEdit.clear()
        self.passwordEdit.clear()
        self.captchaEdit.clear()


class LoginDialog(QDialog):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    loginSuccess = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)

        c = 0 if isDarkTheme() else 255
        self.setStyleSheet(f'background:rgba({c}, {c}, {c}, 0.6)')

        self.login_interface = LoginInterface(self)
        self.login_interface.setFixedSize(500, 400)
        self.viewLayout = QVBoxLayout(self)
        self.viewLayout.addWidget(self.login_interface)

        self.login_interface.cancel.connect(self._on_cancelButton_clicked)
        self.login_interface.loginSuccess.connect(self._on_loginSuccess)

        self.window().installEventFilter(self)

    def _on_cancelButton_clicked(self):
        self.reject()
        self.rejected.emit()

    @pyqtSlot(str, str)
    def _on_loginSuccess(self, username, password):
        self.accept()
        self.accepted.emit()
        self.loginSuccess.emit(username, password)
