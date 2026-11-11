import datetime
from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QHBoxLayout
from qfluentwidgets import MessageBoxBase, TitleLabel, CaptionLabel, LineEdit, TransparentToolButton, FluentIcon

from auth.util import generate_random_visitor_id


class ResetVisitorIdDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    visitorIdSignal = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.title = TitleLabel(self.tr('\u91cd\u7f6e\u767b\u5f55 ID'), self)
        self.hint = CaptionLabel(self.tr('\u91cd\u7f6e\u767b\u5f55\u65f6\u670d\u52a1\u5668\u7528\u4e8e\u6807\u8bc6\u4e0d\u540c\u5ba2\u6237\u7aef\u7684 ID\u3002\n\u91cd\u7f6e ID \u4f1a\u5bfc\u81f4\u767b\u5f55\u7cfb\u7edf\u5c06\u672c\u5e94\u7528\u8bc6\u522b\u4e3a\u4e00\u4e2a\u65b0\u7684\u5ba2\u6237\u7aef\uff0c\u53ef\u80fd\u9700\u8981\u518d\u6b21\u8fdb\u884c\u4e24\u6b65\u9a8c\u8bc1\u3002'), self)
        self.hint.setWordWrap(True)
        self.warningHint = CaptionLabel(self.tr('\u91cd\u7f6e\u540e\uff0c\u60a8\u5f53\u524d\u7684\u767b\u5f55 ID \u5c06\u6c38\u4e45\u5931\u6548\uff0c\u65e0\u6cd5\u6062\u590d\u3002'), self)
        self.warningHint.setTextColor(QColor(255, 0, 0), QColor(255, 0, 0))

        self.editLayout = QHBoxLayout()
        self.idEdit = LineEdit(self)
        self.idEdit.setPlaceholderText(self.tr('\u8f93\u5165\u6216\u968f\u673a\u751f\u6210\u4e00\u4e2a\u65b0 ID'))
        #
        self.idEdit.setMinimumWidth(300)
        self.randomButton = TransparentToolButton(FluentIcon.FINGERPRINT, self)

        self.failHint = CaptionLabel(self.tr('\u767b\u5f55 ID \u662f\u957f 32 \u4f4d\u7684 16 \u8fdb\u5236\u6570\uff0c\u5176\u4e2d a-e \u5b57\u6bcd\u5e94\u5f53\u5c0f\u5199\u3002'), self)
        self.failHint.setVisible(False)

        self.editLayout.addWidget(self.idEdit, stretch=1)
        self.editLayout.addWidget(self.randomButton)

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.warningHint)
        self.viewLayout.addLayout(self.editLayout)
        self.viewLayout.addWidget(self.failHint)

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)
        self.randomButton.clicked.connect(self._onRandomButtonClicked)

        #
        self.visitorId: Optional[str] = None

    def keyReleaseEvent(self, a0):
        super().keyReleaseEvent(a0)
        if a0.key() == Qt.Key_Return:
            self._onYesButtonClicked()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()

    def _onYesButtonClicked(self):
        #
        if not self.idEdit.text():
            self.idEdit.setFocus()
            self.idEdit.setError(True)
        else:
            text = self.idEdit.text()
            if len(text) != 32 or not all(c in "0123456789abcdef" for c in text):
                self.idEdit.setFocus()
                self.idEdit.setError(True)
                self.failHint.setVisible(True)
                return

            self.visitorId = self.idEdit.text()
            self.visitorIdSignal.emit(self.visitorId)
            self.accept()
            self.accepted.emit()

    @pyqtSlot()
    def _onRandomButtonClicked(self):
        #
        self.idEdit.setText(generate_random_visitor_id())
        self.idEdit.setError(False)
        self.failHint.setVisible(False)
