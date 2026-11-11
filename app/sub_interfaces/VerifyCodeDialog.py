from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot, QTimer
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QHBoxLayout
from qfluentwidgets import MessageBoxBase, TitleLabel, CaptionLabel, LineEdit, PrimaryPushButton, \
    BodyLabel, InfoBar, CheckBox

from app.utils.mfa import MFARequest


class VerifyCodeDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    codeSignal = pyqtSignal(str, bool)
    #
    sendSignal = pyqtSignal()
    #
    cancelSignal = pyqtSignal()

    def __init__(self, request: MFARequest, parent=None):
        super().__init__(parent)

        self.title = TitleLabel(self.tr('\u9700\u8981\u5b89\u5168\u9a8c\u8bc1'), self)
        self.hint = CaptionLabel(
            self.tr('\u5b66\u6821\u7edf\u4e00\u8ba4\u8bc1\u8981\u6c42\u5b8c\u6210\u4e24\u6b65\u9a8c\u8bc1\u540e\u7ee7\u7eed\u8bbf\u95ee\u300c{0}\u300d\u3002').format(request.site_name),
            self,
        )

        self.sendLayout = QHBoxLayout()
        self.phoneNumberDisplay = BodyLabel(request.phone_number, self)

        self.sendButton = PrimaryPushButton(self.tr('\u53d1\u9001\u9a8c\u8bc1\u7801'), self)
        self.sendLayout.addWidget(self.phoneNumberDisplay, stretch=1)
        self.sendLayout.addWidget(self.sendButton)

        self.codeEdit = LineEdit(self)
        self.codeEdit.setPlaceholderText(self.tr('\u8bf7\u8f93\u5165\u9a8c\u8bc1\u7801'))

        self.warningHint = CaptionLabel(self.tr('\u9a8c\u8bc1\u7801\u5e94\u5f53\u662f 6 \u4f4d\u7684\u6570\u5b57'), self)
        self.warningHint.setTextColor(QColor(255, 0, 0), QColor(255, 0, 0))
        self.warningHint.setVisible(False)

        self.trustCheckBox = CheckBox(self.tr('\u767b\u5f55\u6210\u529f\u540e\uff0c\u8bbe\u4e3a\u53ef\u4fe1\u5ba2\u6237\u7aef'), self)
        self.trustCheckBox.setChecked(True)

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addLayout(self.sendLayout)
        self.viewLayout.addWidget(self.codeEdit)
        self.viewLayout.addWidget(self.warningHint)
        self.viewLayout.addWidget(self.trustCheckBox)

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

        self.sendButton.clicked.connect(self._onSendButtonClicked)
        #
        self.resendTimer = QTimer(self)
        self.resendTimer.setInterval(1000)
        self.resendTimer.timeout.connect(self.__onResendTimer)
        self._countDown = 0

        #
        self.code: Optional[str] = None
        self.trust: bool = True

    def keyReleaseEvent(self, a0):
        super().keyReleaseEvent(a0)
        if a0.key() == Qt.Key_Return:
            self._onYesButtonClicked()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()

    def _onYesButtonClicked(self):
        #
        data = self.codeEdit.text()
        if not data:
            self.codeEdit.setError(True)
            self.codeEdit.setFocus()
            return
        elif len(data) != 6 or not data.isdigit():
            self.codeEdit.setError(True)
            self.codeEdit.setFocus()
            self.warningHint.setVisible(True)
            return

        self.code = data
        self.trust = self.trustCheckBox.isChecked()
        self.codeSignal.emit(self.code, self.trustCheckBox.isChecked())
        self.accept()
        self.accepted.emit()

    @pyqtSlot()
    def _onSendButtonClicked(self):
        self.sendSignal.emit()
        self.sendButton.setEnabled(False)
        self.yesButton.setEnabled(False)
        self._countDown = 60
        self.resendTimer.start()

    @pyqtSlot()
    def __onResendTimer(self):
        self._countDown -= 1
        if self._countDown < 0:
            self.resendTimer.stop()
            self.sendButton.setText(self.tr('\u53d1\u9001\u9a8c\u8bc1\u7801'))
            self.sendButton.setEnabled(True)
        else:
            self.sendButton.setText(self.tr('\u91cd\u65b0\u53d1\u9001\uff08{0}\uff09').format(self._countDown))

    def reportSendResult(self, success: bool, msg: str = ""):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.yesButton.setEnabled(True)
        if success:
            self.warningHint.setVisible(False)
        else:
            if msg:
                InfoBar.error(self.tr('\u53d1\u9001\u5931\u8d25'), msg, parent=self, duration=3000)
            self.resendTimer.stop()
            self.sendButton.setText(self.tr('\u53d1\u9001\u9a8c\u8bc1\u7801'))
            self.sendButton.setEnabled(True)

    def reject(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.cancelSignal.emit()
        super().reject()
