import keyring.errors
from PyQt5.QtCore import pyqtSlot, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QFrame, QHBoxLayout

from ..utils import accounts, cfg
from qfluentwidgets import MessageBoxBase, TitleLabel, CaptionLabel, PasswordLineEdit, BodyLabel, PrimaryPushButton


class EncryptDialog(MessageBoxBase):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.title = TitleLabel(self.tr('\u52a0\u5bc6\u8d26\u6237'), self)
        self.hint = CaptionLabel(self.tr('\u6211\u4eec\u91c7\u7528 AES-ECB \u7b97\u6cd5\u5bf9\u8d26\u6237\u52a0\u5bc6\uff0c\u6709\u6548\u4fdd\u8bc1\u5176\u5b89\u5168\u6027\n'
                                         '\u8bf7\u6ce8\u610f\uff0c\u5982\u679c\u4f60\u5fd8\u8bb0\u4e86\u5bc6\u7801\uff0c\u5c06\u65e0\u6cd5\u6062\u590d\u8d26\u6237\u4fe1\u606f\n'
                                         '\u52a0\u5bc6\u540e\uff0c\u6bcf\u6b21\u6253\u5f00\u5e94\u7528\u7a0b\u5e8f\u90fd\u9700\u8981\u8f93\u5165\u5bc6\u7801\u3002'), self)
        self.passwordEdit = PasswordLineEdit(self)
        self.passwordEdit.setPlaceholderText(self.tr('\u8f93\u5165\u52a0\u5bc6\u5bc6\u7801'))

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.passwordEdit)

        self.yesButton.setText(self.tr('\u52a0\u5bc6'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

    def keyReleaseEvent(self, a0):
        super().keyReleaseEvent(a0)
        if a0.key() == Qt.Key_Return:
            self._onYesButtonClicked()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()

    @pyqtSlot()
    def _onYesButtonClicked(self):
        if not self.passwordEdit.text():
            return
        else:
            accounts.setEncrypted(True, self.passwordEdit.text().encode(), use_keyring=cfg.useKeyring.value)
            self.accept()
            self.accepted.emit()


class DecryptDialog(MessageBoxBase):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.title = TitleLabel(self.tr('\u89e3\u5bc6\u8d26\u6237'), self)
        self.hint = CaptionLabel(self.tr('\u8bf7\u8f93\u5165\u89e3\u5bc6\u8d26\u6237\u6240\u9700\u7684\u5bc6\u7801'), self)
        self.passwordEdit = PasswordLineEdit(self)
        self.passwordEdit.setPlaceholderText(self.tr('\u8f93\u5165\u5bc6\u7801'))
        self.failHint = CaptionLabel(self)
        self.failHint.setVisible(False)
        self.failHint.setTextColor(QColor(255, 0, 0), QColor(255, 0, 0))
        #
        self.failCount = 0
        self.setMinimumWidth(300)

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.passwordEdit)
        self.viewLayout.addWidget(self.failHint)

        self.yesButton.setText(self.tr('\u89e3\u5bc6'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

    def showError(self, text):
        self.failHint.setText(text)
        self.failHint.setVisible(True)

    def keyReleaseEvent(self, a0):
        super().keyReleaseEvent(a0)
        if a0.key() == Qt.Key_Return:
            self._onYesButtonClicked()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()

    @pyqtSlot()
    def _onYesButtonClicked(self):
        if not self.passwordEdit.text():
            self.showError(self.tr('\u5bc6\u7801\u4e0d\u80fd\u4e3a\u7a7a'))
            return

        try:
            accounts.extend_from(key=self.passwordEdit.text().encode())
        except ValueError:
            self.failCount += 1
            if self.failCount >= 3:
                self.showError(self.tr('\u5bc6\u7801\u9519\u8bef\u3002\u5982\u679c\u4f60\u5fd8\u8bb0\u4e86\u5bc6\u7801\uff0c\u53ef\u4ee5\u901a\u8fc7\u8bbe\u7f6e-\u6e05\u9664\u8d26\u6237\u4fe1\u606f\u6e05\u7a7a\u8d26\u6237\u5e76\u64a4\u9500\u52a0\u5bc6\u3002'))
            else:
                self.showError(self.tr('\u5bc6\u7801\u9519\u8bef'))
        except FileNotFoundError:
            #
            try:
                accounts.extend_from_keyring(key=self.passwordEdit.text().encode())
            except ValueError:
                self.failCount += 1
                if self.failCount >= 3:
                    self.showError(self.tr('\u5bc6\u7801\u9519\u8bef\u3002\u5982\u679c\u4f60\u5fd8\u8bb0\u4e86\u5bc6\u7801\uff0c\u53ef\u4ee5\u901a\u8fc7\u8bbe\u7f6e-\u6e05\u9664\u8d26\u6237\u4fe1\u606f\u6e05\u7a7a\u8d26\u6237\u5e76\u64a4\u9500\u52a0\u5bc6\u3002'))
                else:
                    self.showError(self.tr('\u5bc6\u7801\u9519\u8bef'))
            except keyring.errors.KeyringError:
                self.showError(self.tr('\u65e0\u6cd5\u8bbf\u95ee\u7cfb\u7edf\u94a5\u5319\u4e32\uff0c\u8bf7\u7ed9\u4e88\u6388\u6743\u3002'))
            else:
                accounts.key = self.passwordEdit.text().encode()
                self.failCount = 0
                self.accept()
                self.accepted.emit()
        else:
            accounts.key = self.passwordEdit.text().encode()
            self.failCount = 0
            self.accept()
            self.accepted.emit()


class DecryptFrame(QFrame):
    def __init__(self, window_parent, parent=None):
        super().__init__(parent)
        self.window_parent = window_parent

        self.hBoxLayout = QHBoxLayout(self)
        self.label = BodyLabel(self.tr('\u8d26\u6237\u5df2\u7ecf\u52a0\u5bc6'), self)
        self.button = PrimaryPushButton(self.tr('\u70b9\u51fb\u89e3\u5bc6'), self)
        self.button.clicked.connect(self.onButtonClicked)

        self.hBoxLayout.addWidget(self.label)
        self.hBoxLayout.addSpacing(20)
        self.hBoxLayout.addWidget(self.button)

    def setVisible(self, visible):
        super().setVisible(visible)
        self.label.setVisible(visible)
        self.button.setVisible(visible)

    @pyqtSlot()
    def onButtonClicked(self):
        w = DecryptDialog(self.window_parent)
        w.exec()
