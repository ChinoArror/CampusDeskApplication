from __future__ import annotations

from PyQt5.QtCore import Qt, QUrl, pyqtSlot
from PyQt5.QtGui import QDesktopServices, QColor
from PyQt5.QtWidgets import QFrame, QSizePolicy, QWidget
from qfluentwidgets import BodyLabel, MessageBoxBase, SubtitleLabel, LineEdit, \
    CaptionLabel, TextBrowser


class MessageBoxHtml(MessageBoxBase):
    def __init__(self, title: str, content: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.titleLabel = SubtitleLabel(title, self)
        self.contentLabel: TextBrowser = TextBrowser(self)
        self.contentLabel.setObjectName("contentLabel")
        self.contentLabel.setHtml(content)
        self.contentLabel.setReadOnly(True)
        self.contentLabel.setOpenExternalLinks(True)
        self.contentLabel.setFrameShape(QFrame.Shape.NoFrame)
        self.contentLabel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.contentLabel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.contentLabel.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._content_max_height = max(240, min(520, int((parent.height() if parent is not None else 720) * 0.62)))
        self.contentLabel.setMinimumWidth(520)
        self.contentLabel.setMaximumHeight(self._content_max_height)
        self.contentLabel.document().setTextWidth(500)

        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addWidget(self.contentLabel)

    def showEvent(self, event):
        super().showEvent(event)
        #
        #
        doc_height = int(self.contentLabel.document().size().height()) + 12
        self.contentLabel.setFixedHeight(min(self._content_max_height, max(96, doc_height)))

    @pyqtSlot(str)
    def open_url(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))


class MessageBoxUpdate(MessageBoxHtml):
    def __init__(self, title: str, content: str, can_download: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(title, content, parent)

        if can_download:
            self.yesButton.setText(self.tr('\u4e0b\u8f7d'))
        else:
            self.yesButton.setText(self.tr('\u524d\u5f80\u66f4\u65b0'))
        self.cancelButton.setText(self.tr('\u597d\u7684'))


class ConfirmBox(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, title: str, body: str, type_: str, hint: str = None, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.required_type = type_
        self.hint = hint

        self.titleLabel = SubtitleLabel(title, self)
        self.bodyLabel = BodyLabel(body, self)
        self.typeEdit = LineEdit()
        self.typeEdit.setPlaceholderText(hint)
        self.typeEdit.setClearButtonEnabled(True)

        self.failHint = CaptionLabel(self)
        self.failHint.setVisible(False)
        self.failHint.setTextColor(QColor(255, 0, 0), QColor(255, 0, 0))

        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addWidget(self.bodyLabel)
        self.viewLayout.addWidget(self.typeEdit)
        self.viewLayout.addWidget(self.failHint)

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

        #
        self.widget.setMinimumWidth(300)

        self.typeEdit.setFocus()

    @pyqtSlot()
    def _onYesButtonClicked(self):
        if self.typeEdit.text() != self.required_type:
            self.failHint.setText(self.hint)
            self.failHint.setVisible(True)
            self.typeEdit.setError(True)
            self.typeEdit.clear()
            self.typeEdit.setFocus()
        else:
            self.typeEdit.setError(False)
            self.accept()
            self.accepted.emit()

    def keyReleaseEvent(self, a0):
        if a0.key() == Qt.Key_Return:
            self.yesButton.click()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()
        else:
            super().keyReleaseEvent(a0)
