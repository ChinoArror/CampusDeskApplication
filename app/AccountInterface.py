from PyQt5.QtCore import Qt, QPoint, pyqtSlot, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel
from qfluentwidgets import ScrollArea, TitleLabel, VBoxLayout, StrongBodyLabel, BodyLabel, SubtitleLabel, LineEdit, \
    CardWidget, IconWidget, CaptionLabel, PushButton, TransparentToolButton, FluentIcon, RoundMenu, Action, MessageBox, \
    MessageBoxBase, InfoBar, isDarkTheme, PrimaryPushButton

from auth.new_login import NewLogin
from .sub_interfaces.AvatarDialog import AvatarDialog
from .sub_interfaces.EncryptDialog import DecryptFrame
from .utils import StyleSheet, cfg, AccountDataManager
from .utils.account import Account, AccountManager


class BadgeLabel(QLabel):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, account_type: Account.AccountType, parent=None):
        super().__init__(parent)
        self.account_type = account_type
        self._setup_ui()
        #
        cfg.themeChanged.connect(self._update_style)

    def _setup_ui(self):
        #
        if self.account_type == Account.UNDERGRADUATE:
            self.setText('\u672c\u79d1\u751f')
        elif self.account_type == Account.POSTGRADUATE:
            self.setText('\u7814\u7a76\u751f')

        #
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(16)
        self.setMinimumWidth(50)

        #
        self._update_style()

    def _update_style(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if isDarkTheme():
            #
            if self.account_type == Account.UNDERGRADUATE:
                #
                background_color = "#1e3a8a"  #
                text_color = "#93c5fd"        #
                border_color = "#3b82f6"      #
            else:
                #
                background_color = "#581c87"  #
                text_color = "#c4b5fd"        #
                border_color = "#8b5cf6"      #
        else:
            #
            if self.account_type == Account.UNDERGRADUATE:
                #
                background_color = "#dbeafe"  #
                text_color = "#1e40af"        #
                border_color = "#3b82f6"      #
            else:
                #
                background_color = "#ede9fe"  #
                text_color = "#6d28d9"        #
                border_color = "#8b5cf6"      #

        self.setStyleSheet(f"""
            QLabel {{
                background-color: {background_color};
                color: {text_color};
                border: 1px solid {border_color};
                border-radius: 8px;
                padding: 2px 8px;
                font-size: 11px;
                font-weight: 500;
            }}
        """)

    def updateTheme(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._update_style()


class AddAccountCard(CardWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.iconWidget = IconWidget(FluentIcon.ADD, self)
        self.titleLabel = BodyLabel(self.tr('\u6dfb\u52a0\u8d26\u6237\u2026'), self)
        self.contentLabel = CaptionLabel(self.tr('\u70b9\u51fb\u6dfb\u52a0\u4e00\u4e2a\u65b0\u7684\u8d26\u6237'), self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()

        self.setFixedHeight(73)
        self.iconWidget.setFixedSize(48, 48)
        self.contentLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout.setContentsMargins(20, 11, 11, 11)
        self.hBoxLayout.setSpacing(15)
        self.hBoxLayout.addWidget(self.iconWidget)

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.setAlignment(Qt.AlignVCenter)
        self.hBoxLayout.addLayout(self.vBoxLayout)


class AccountCard(CardWidget):
    accountChanged = pyqtSignal()
    accountDeleted = pyqtSignal(Account)
    accountCurrentChanged = pyqtSignal(Account)
    #
    avatarChanged = pyqtSignal(Account)

    default_icon = None

    def __init__(self, account: Account, title, content, type, main_window, parent=None):
        super().__init__(parent)
        self.account = account
        #
        self.main_window = main_window
        self.parent_ = parent

        if account.avatar_exists():
            icon = QIcon(account.avatar_full_path)
            if icon.isNull():
                if self.__class__.default_icon is None:
                    self.__class__.default_icon = QIcon("assets/icons/default_avatar.png")
                icon = self.__class__.default_icon
        else:
            if self.__class__.default_icon is None:
                self.__class__.default_icon = QIcon("assets/icons/default_avatar.png")
            icon = self.__class__.default_icon

        self.iconWidget = IconWidget(icon)
        self.iconWidget.mouseReleaseEvent = lambda a0: self._onEditAccountAvatarClicked()
        self.titleLabel = BodyLabel(title, self)
        self.contentLabel = CaptionLabel(content, self)
        self.contentLabel.setMinimumWidth(70)
        #
        self.badgeLabel = BadgeLabel(type, self)
        #
        self.verifyButton = PrimaryPushButton(self.tr('\u9a8c\u8bc1\u8d26\u6237'), self)
        self.verifyButton.setVisible(False)
        self.openButton = PushButton(self.tr('\u5207\u6362'), self)
        self.moreButton = TransparentToolButton(FluentIcon.MORE, self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()
        #
        self.contentHBoxLayout = QHBoxLayout()

        self.setFixedHeight(73)
        self.iconWidget.setFixedSize(48, 48)
        self.contentLabel.setTextColor("#606060", "#d2d2d2")
        self.openButton.setFixedWidth(120)

        self.hBoxLayout.setContentsMargins(20, 11, 11, 11)
        self.hBoxLayout.setSpacing(15)
        self.hBoxLayout.addWidget(self.iconWidget)

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)

        #
        self.contentHBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.contentHBoxLayout.setSpacing(8)
        self.contentHBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)
        self.contentHBoxLayout.addWidget(self.badgeLabel, 0, Qt.AlignVCenter)
        self.contentHBoxLayout.addStretch(1)  #

        self.vBoxLayout.addLayout(self.contentHBoxLayout)
        self.vBoxLayout.setAlignment(Qt.AlignVCenter)
        self.hBoxLayout.addLayout(self.vBoxLayout)

        self.hBoxLayout.addStretch(1)
        self.hBoxLayout.addWidget(self.verifyButton, 0, Qt.AlignRight)
        self.hBoxLayout.addWidget(self.openButton, 0, Qt.AlignRight)
        self.hBoxLayout.addWidget(self.moreButton, 0, Qt.AlignRight)

        self.editAction = Action(FluentIcon.EDIT, self.tr('\u7f16\u8f91\u540d\u79f0'), self)
        self.editAvatarAction = Action(FluentIcon.PEOPLE, self.tr('\u4fee\u6539\u5934\u50cf'), self)
        self.deleteAvatarAction = Action(FluentIcon.DELETE, self.tr('\u79fb\u9664\u5934\u50cf'), self)
        self.deleteAvatarAction.setEnabled(account.avatar_exists())
        self.editPasswordAction = Action(FluentIcon.LABEL, self.tr('\u4fee\u6539\u5bc6\u7801'), self)
        self.deleteAction = Action(FluentIcon.DELETE, self.tr('\u5220\u9664'), self)

        self.editAction.triggered.connect(self._onEditAccountNameClicked)
        self.editAvatarAction.triggered.connect(self._onEditAccountAvatarClicked)
        self.deleteAvatarAction.triggered.connect(self._onRemoveAvatarClicked)
        self.editPasswordAction.triggered.connect(self._onEditAccountPasswordClicked)
        self.deleteAction.triggered.connect(self._onDeleteAccountClicked)

        self.menu = RoundMenu(parent=self)
        self.menu.addAction(self.editAction)
        self.menu.addAction(self.editAvatarAction)
        self.menu.addAction(self.deleteAvatarAction)
        self.menu.addAction(self.editPasswordAction)
        self.menu.addAction(self.deleteAction)

        self.moreButton.setFixedSize(32, 32)
        self.moreButton.clicked.connect(self.onMoreButtonClicked)
        self.openButton.clicked.connect(self.onOpenButtonClicked)
        self.verifyButton.clicked.connect(self._onVerifyButtonClicked)

        account.MFASignal.connect(self._onShowVerifyButton)

        self.deleted = False

    def setCurrent(self, is_current: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.deleted:
            if is_current:
                self.openButton.setEnabled(False)
                self.openButton.setText(self.tr('\u5f53\u524d\u8d26\u6237'))
            else:
                self.openButton.setEnabled(True)
                self.openButton.setText(self.tr('\u5207\u6362'))

    def onOpenButtonClicked(self):
        self.accountCurrentChanged.emit(self.account)

    def onMoreButtonClicked(self):
        x = (self.moreButton.width() - self.menu.width()) // 2 + 10
        pos = self.moreButton.mapToGlobal(QPoint(x, self.moreButton.height()))
        self.menu.exec(pos)

    def _onEditAccountNameClicked(self):
        dialog = EditAccountNameBox(self.parent().parent().parent().parent())
        if dialog.exec():
            self.account.nickname = dialog.nameEdit.text()
            self.titleLabel.setText(self.account.nickname)
            self.accountChanged.emit()

    def _onEditAccountAvatarClicked(self):
        if self.account.avatar_exists():
            dialog = AvatarDialog(self.account.origin_avatar_full_path, parent=self.parent().parent().parent().parent())
        else:
            dialog = AvatarDialog(parent=self.parent().parent().parent().parent())
        if dialog.exec():
            avatar_pixmap = dialog.get_avatar_pixmap()
            origin_pixmap = dialog.get_origin_pixmap()
            if avatar_pixmap and origin_pixmap:
                path = self.account.avatar_full_path
                avatar_pixmap.save(path, "PNG")
                origin_path = self.account.origin_avatar_full_path
                origin_pixmap.save(origin_path, "PNG")
                self.iconWidget.setIcon(QIcon(path))
                self.accountChanged.emit()

            self.avatarChanged.emit(self.account)
            self.deleteAvatarAction.setEnabled(self.account.avatar_exists())

    def _onRemoveAvatarClicked(self):
        self.account.remove_avatar()
        if self.__class__.default_icon is None:
            self.__class__.default_icon = QIcon("assets/icons/default_avatar.png")
        self.iconWidget.setIcon(self.__class__.default_icon)
        self.deleteAvatarAction.setEnabled(self.account.avatar_exists())
        self.accountChanged.emit()
        self.avatarChanged.emit(self.account)

    def _onEditAccountPasswordClicked(self):
        self.main_window.switchTo(self.main_window.login_interface)
        #
        self.main_window.login_interface.showRepeatHint = False
        self.main_window.login_interface.userNameEdit.setText(self.account.username)
        self.main_window.login_interface.loginSuccess.connect(self._onLoginFinish)
        self.main_window.login_interface.passwordEdit.setFocus()

    def _onDeleteAccountClicked(self):
        box = MessageBox(self.tr('\u5220\u9664\u8d26\u6237'), self.tr('\u786e\u5b9a\u8981\u5220\u9664\u6b64\u8d26\u6237\u5417\uff1f\n\u8d26\u6237\u76f8\u5173\u7684\u7f13\u5b58\u6570\u636e\u4f1a\u88ab\u4e00\u540c\u5220\u9664\uff0c\u65e0\u6cd5\u6062\u590d\u3002'),
                         self.parent().parent().parent().parent())
        box.yesButton.setText(self.tr('\u5220\u9664'))
        box.cancelButton.setText(self.tr('\u53d6\u6d88'))
        if box.exec():
            self.accountDeleted.emit(self.account)

    @pyqtSlot(str, str)
    def _onLoginFinish(self, username, password):
        self.account.username = username
        self.account.password = password
        self.account.session_manager.clear_all_session_state(self.account, include_persisted=True)
        self.titleLabel.setText(self.account.nickname)
        self.main_window.switchTo(self.main_window.account_interface)
        self.accountChanged.emit()
        self.main_window.login_interface.loginSuccess.disconnect()
        self.main_window.login_interface.clearEdits()
        #
        self._onShowVerifyButton(False)

    @pyqtSlot(bool)
    def _onShowVerifyButton(self, show: bool):
        self.verifyButton.setVisible(show)

    @pyqtSlot()
    def _onVerifyButtonClicked(self):
        self._onEditAccountPasswordClicked()

    def deleteLater(self):
        self.accountChanged.disconnect()
        self.accountDeleted.disconnect()
        self.accountCurrentChanged.disconnect()
        self.deleted = True
        super().deleteLater()


class EditAccountNameBox(MessageBoxBase):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.titleLabel = SubtitleLabel(self.tr('\u8bbe\u7f6e\u8d26\u6237\u540d\u79f0'), self)
        self.bodyLabel = BodyLabel(self.tr('\u4e3a\u8d26\u6237\u8bbe\u7f6e\u4e00\u4e2a\u540d\u79f0\uff0c\u7528\u4e8e\u672c\u5730\u663e\u793a'), self)
        self.nameEdit = LineEdit()
        self.nameEdit.setPlaceholderText(self.tr('\u8d26\u6237\u540d\u79f0'))
        self.nameEdit.setClearButtonEnabled(True)

        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addWidget(self.bodyLabel)
        self.viewLayout.addWidget(self.nameEdit)
        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        #
        self.widget.setMinimumWidth(300)

        self.nameEdit.setFocus()

    def keyReleaseEvent(self, a0):
        if a0.key() == Qt.Key_Return:
            self.yesButton.click()
        else:
            super().keyReleaseEvent(a0)


class AccountInterface(ScrollArea):
    #
    avatarChanged = pyqtSignal(Account)

    def __init__(self, accounts: AccountManager, main_window, parent=None):
        super().__init__(parent)
        self.setObjectName("AccountInterface")
        self.main_window = main_window

        self.main_window.login_interface.cancel.connect(self._onLoginCancel)

        self.view = QWidget(self)
        self.vBoxLayout = VBoxLayout(self.view)
        self.vBoxLayout.setSpacing(5)
        self.vBoxLayout.setContentsMargins(10, 15, 10, 30)
        self.view.setObjectName("scrollWidget")

        self.titleLabel = TitleLabel(self.tr('\u5207\u6362\u8d26\u6237'), self.view)
        self.titleLabel.setContentsMargins(10, 15, 0, 0)
        self.titleLabel.setObjectName("titleLabel")
        self.vBoxLayout.addWidget(self.titleLabel)

        self.minorLabel = StrongBodyLabel(self.tr('\u9009\u62e9\u8981\u5207\u6362\u7684\u8d26\u6237\u6216\u6dfb\u52a0\u4e00\u4e2a\u65b0\u8d26\u6237'), self.view)
        self.minorLabel.setContentsMargins(15, 5, 0, 0)
        self.vBoxLayout.addWidget(self.minorLabel)
        self.vBoxLayout.addSpacing(10)

        self.decryptFrame = DecryptFrame(self, self)
        self.decryptFrame.setMaximumWidth(300)

        self.vBoxLayout.addWidget(self.decryptFrame, alignment=Qt.AlignHCenter)
        if accounts.encrypted:
            self.decryptFrame.setVisible(True)
        else:
            self.decryptFrame.setVisible(False)

        self.accountArea = QFrame(self.view)
        self.accountArea.setObjectName("accountArea")
        self.accountAreaLayout = VBoxLayout(self.accountArea)

        self.accountAreaLayout.setSpacing(6)
        self.accountAreaLayout.setContentsMargins(30, 60, 30, 30)
        self.accountAreaLayout.setAlignment(Qt.AlignTop)

        self.vBoxLayout.addWidget(self.accountArea, stretch=1)

        self.addAccountWidget = AddAccountCard(self.accountArea)
        self.accountAreaLayout.addWidget(self.addAccountWidget)
        self.addAccountWidget.clicked.connect(self._onAddAccountClicked)

        self.accounts = accounts
        if accounts.encrypted:
            self.accountClickable = False
        else:
            self.accountClickable = True

        accounts.accountDecrypted.connect(self._onAccountDecrypted)
        accounts.accountCleared.connect(self._onAccountCleared)

        self.account_widgets = {}
        for account in self.accounts:
            self._add_account_widget(account, is_current=account == self.accounts.current)

        if accounts.empty():
            self.minorLabel.setText('\u4f60\u8fd8\u6ca1\u6709\u4efb\u4f55\u8d26\u6237\u3002\u70b9\u51fb\u4e0b\u65b9\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237')

        self.setWidget(self.view)
        self.setWidgetResizable(True)

        StyleSheet.ACCOUNT_INTERFACE.apply(self)

    @pyqtSlot()
    def _onAccountCleared(self):
        self.decryptFrame.setVisible(False)
        self.accountClickable = True
        for one in self.account_widgets.values():
            self.accountAreaLayout.removeWidget(one)
            one.deleteLater()
        self.account_widgets.clear()

    @pyqtSlot()
    def _onAccountDecrypted(self):
        self.decryptFrame.setVisible(False)
        self.accountClickable = True
        for account in self.accounts:
            self._add_account_widget(account, is_current=account == self.accounts.current)

    def _onAccountChanged(self):
        #
        if len(self.accounts) == 0:
            self.accounts.setEncrypted(False, use_keyring=cfg.useKeyring.value)

        if cfg.useKeyring.value:
            self.accounts.save_to_keyring()
        else:
            self.accounts.save_suitable()

    @pyqtSlot(Account)
    def _onAccountDeleted(self, account: Account):
        account.session_manager.clear_all_session_state(account, include_persisted=True)
        if account == self.accounts.current:
            self.accounts.current = self.accounts[0]
            self.accounts.remove(account)
            if len(self.accounts) > 0:
                self._onCurrentAccountChanged(self.accounts[0])
        else:
            self.accounts.remove(account)

        AccountDataManager(account).remove_all()
        self.accountAreaLayout.removeWidget(self.account_widgets[account])
        self.account_widgets[account].deleteLater()
        self._onAccountChanged()

    @pyqtSlot(Account)
    def _onAvatarChanged(self, account: Account):
        self.avatarChanged.emit(account)

    def _onAddAccountClicked(self):
        if not self.accountClickable:
            InfoBar.error(self.tr('\u65e0\u6cd5\u6dfb\u52a0\u8d26\u6237'), self.tr('\u8bf7\u5148\u89e3\u5bc6\u8d26\u6237'), duration=2000, parent=self)
            return
        if not cfg.hasReadLoginTip.value:
            if not self.show_first_time_tip():
                return
        self.main_window.login_interface.loginSuccess.connect(self._onLoginFinish)
        self.main_window.login_interface.showRepeatHint = True
        self.main_window.login_interface.clearEdits()
        self.main_window.login_interface.resetLogin()
        self.main_window.switchTo(self.main_window.login_interface)
        self.main_window.login_interface.userNameEdit.setFocus()

    def _onLoginCancel(self):
        self.main_window.switchTo(self)
        self.main_window.login_interface.clearEdits()
        self.main_window.login_interface.loginSuccess.disconnect()

    def add_account(self, account: Account):
        self.accounts.append(account)
        self._add_account_widget(account)
        if len(self.accounts) == 1:
            self.accounts.current = account
            self._onCurrentAccountChanged(account)

        if cfg.useKeyring.value:
            self.accounts.save_to_keyring()
        else:
            self.accounts.save_suitable()

    def _add_account_widget(self, account: Account, is_current=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        widget = AccountCard(account, account.nickname, account.username, account.type, self.main_window, self.accountArea)
        widget.accountChanged.connect(self._onAccountChanged)
        widget.accountDeleted.connect(self._onAccountDeleted)
        widget.accountCurrentChanged.connect(self._onCurrentAccountChanged)
        widget.avatarChanged.connect(self._onAvatarChanged)
        self.account_widgets[account] = widget
        self.accountAreaLayout.addWidget(widget)
        widget.setCurrent(is_current)

    @pyqtSlot(Account)
    def _onCurrentAccountChanged(self, account: Account):
        self.accounts.current = account
        for a, w in self.account_widgets.items():
            w.setCurrent(a == account)
        self._onAccountChanged()

    @pyqtSlot(str, str, object, str)
    def _onLoginFinish(self, username, password, type_, real_name):
        #
        if type_ == NewLogin.UNDERGRADUATE:
            type_ = Account.UNDERGRADUATE
        elif type_ == NewLogin.POSTGRADUATE:
            type_ = Account.POSTGRADUATE

        account = Account(username, password, real_name, type=type_)
        self.add_account(account)
        self.main_window.switchTo(self)
        self.main_window.login_interface.clearEdits()
        self.main_window.login_interface.loginSuccess.disconnect()

    def show_first_time_tip(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        w = MessageBox(self.tr('\u767b\u5f55\u8bf4\u660e'), self.tr('\u6b64\u7a0b\u5e8f\u7531\u4ea4\u5927\u5b66\u751f\u4e2a\u4eba\u5f00\u53d1\u3002\n\u672c\u7a0b\u5e8f\u4ec5\u4f1a\u5728\u672c\u5730\u5b58\u50a8\u7528\u6237\u540d\u548c\u5bc6\u7801\u4fe1\u606f\uff0c\u5e76\u4e14\u4ec5\u5728\u4e0e\u897f\u5b89\u4ea4\u901a'
                                                    '\u5927\u5b66\u670d\u52a1\u5668\u901a\u4fe1\u65f6\u4f7f\u7528\u8fd9\u4e9b\u4fe1\u606f\u3002\n\u7ee7\u7eed\u4f7f\u7528\u5373\u4ee3\u8868\u60a8\u5df2\u77e5\u6653\u5e76\u540c\u610f\u6b64\u884c\u4e3a\u3002'),
                       self)
        w.yesButton.setText(self.tr('\u540c\u610f'))
        w.cancelButton.setText(self.tr('\u4e0d\u540c\u610f'))
        if w.exec():
            cfg.hasReadLoginTip.value = True
            return True
        else:
            return False
