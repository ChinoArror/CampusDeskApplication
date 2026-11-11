from PyQt5.QtCore import pyqtSignal, Qt, QUrl, pyqtSlot
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QSizePolicy
from qfluentwidgets import CardWidget, BodyLabel, CaptionLabel, CheckBox, PushButton, PrimaryPushButton

from notification.source import get_source_name, get_source_url, normalize_source_id, source_registry


class NoticeSourceCard(CardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    #
    checkChanged = pyqtSignal(bool, str)
    #
    setRuleClicked = pyqtSignal(str)

    def __init__(self, source: str, checked=False, parent=None):
        super().__init__(parent)

        self.source = normalize_source_id(source)
        self.descriptor = source_registry.get(self.source)
        self.available = self.descriptor is not None and self.descriptor.verified

        self.titleLabel = BodyLabel(get_source_name(self.source), self)
        detail = get_source_url(self.source)
        if self.descriptor is None:
            detail = self.tr('\u672a\u77e5\u6765\u6e90\uff1a\u914d\u7f6e\u5df2\u4fdd\u7559\uff0c\u53ef\u53d6\u6d88\u8ba2\u9605')
        elif self.descriptor.status == "empty":
            detail = f"{detail}  \u00b7  {self.tr('\u680f\u76ee\u5f53\u524d\u4e3a\u7a7a\uff0c\u6682\u4e0d\u53ef\u8ba2\u9605')}"
        elif not self.descriptor.verified:
            detail = f"{detail}  \u00b7  {self.tr('\u5f85\u6838\u9a8c\uff0c\u6682\u4e0d\u53ef\u8ba2\u9605')}"
        self.contentLabel = CaptionLabel(detail, self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()

        self.setFixedHeight(104)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.titleLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.contentLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.titleLabel.setToolTip(self.titleLabel.text())
        self.contentLabel.setToolTip(detail)
        self.contentLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout.setContentsMargins(20, 11, 20, 11)
        self.hBoxLayout.setSpacing(15)

        self.checkBox = CheckBox(self)
        self.checkBox.setChecked(checked)
        # A stale unavailable subscription may still be unchecked by the user.
        self.checkBox.setEnabled(self.available or checked)
        self.checkBox.clicked.connect(self.onCheckboxClicked)
        self.hBoxLayout.addWidget(self.checkBox)

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)

        self.browseButton = PushButton(self.tr('\u524d\u5f80'), self)
        self.browseButton.setEnabled(bool(get_source_url(self.source)))
        self.browseButton.clicked.connect(self.onBrowseButtonClicked)
        self.addRuleButton = PrimaryPushButton(self.tr('\u8bbe\u7f6e\u8fc7\u6ee4\u89c4\u5219'), self)
        self.addRuleButton.clicked.connect(lambda: self.setRuleClicked.emit(self.source))

        self.actionLayout = QHBoxLayout()
        self.actionLayout.setContentsMargins(0, 4, 0, 0)
        self.actionLayout.setSpacing(8)
        self.actionLayout.addStretch(1)
        self.actionLayout.addWidget(self.browseButton)
        self.actionLayout.addWidget(self.addRuleButton)
        self.vBoxLayout.addLayout(self.actionLayout)
        self.hBoxLayout.addLayout(self.vBoxLayout, stretch=1)

        self.changeRulesetButtonState()

    @pyqtSlot()
    def onBrowseButtonClicked(self):
        QDesktopServices.openUrl(QUrl(get_source_url(self.source)))

    def mousePressEvent(self, event):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.button() == Qt.LeftButton and self.checkBox.isEnabled():
            self.checkBox.setChecked(not self.checkBox.isChecked())
            self.checkBox.clicked.emit()
        super().mousePressEvent(event)

    def changeRulesetButtonState(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.addRuleButton.setEnabled(self.available and self.checkBox.isChecked())

    @pyqtSlot()
    def onCheckboxClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.changeRulesetButtonState()
        self.checkChanged.emit(self.checkBox.isChecked(), self.source)
