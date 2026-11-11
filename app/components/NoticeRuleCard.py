from PyQt5.QtCore import pyqtSignal, Qt, pyqtSlot
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QGraphicsOpacityEffect, QSizePolicy
from qfluentwidgets import CardWidget, BodyLabel, CaptionLabel, PushButton, TransparentToolButton, PrimaryPushButton, \
    FlyoutViewBase, Flyout
from qfluentwidgets import FluentIcon as FIF

from notification import Ruleset


class DeleteFlyoutView(FlyoutViewBase):
    #
    confirmed = pyqtSignal()
    #
    def __init__(self, parent=None):
        super().__init__(parent)
        self.vBoxLayout = QVBoxLayout(self)
        self.label = BodyLabel(self.tr('\u786e\u5b9a\u5220\u9664\u6b64\u89c4\u5219\u5417\uff1f'), self)
        self.confirmButton = PrimaryPushButton(self.tr('\u5220\u9664'), self)
        self.cancelButton = PushButton(self.tr('\u53d6\u6d88'), self)

        self.vBoxLayout.setSpacing(12)
        self.vBoxLayout.setContentsMargins(20, 16, 20, 16)
        self.vBoxLayout.addWidget(self.label)

        self.hBoxLayout = QHBoxLayout()
        self.hBoxLayout.setSpacing(12)
        self.hBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.hBoxLayout.addWidget(self.confirmButton)
        self.hBoxLayout.addWidget(self.cancelButton)
        self.vBoxLayout.addLayout(self.hBoxLayout)

        self.confirmButton.clicked.connect(self.onConfirmed)
        self.cancelButton.clicked.connect(lambda: self.parent().close())

    @pyqtSlot()
    def onConfirmed(self):
        self.confirmed.emit()


class AddRuleCard(CardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.titleLabel = BodyLabel(self.tr('\u6dfb\u52a0\u89c4\u5219'), self)
        self.contentLabel = CaptionLabel(self.tr('\u70b9\u51fb\u6b64\u5361\u7247\uff0c\u6dfb\u52a0\u65b0\u7684\u901a\u77e5\u8fc7\u6ee4\u89c4\u5219'), self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()

        self.setFixedHeight(73)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.titleLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.contentLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.contentLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout.setContentsMargins(20, 11, 20, 11)
        self.hBoxLayout.setSpacing(15)

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.setAlignment(Qt.AlignVCenter)
        self.hBoxLayout.addLayout(self.vBoxLayout, stretch=1)

    def mousePressEvent(self, e):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)


class NoticeRuleCard(CardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    editRuleSet = pyqtSignal(Ruleset)
    #
    deleteRuleSet = pyqtSignal(Ruleset)

    def __init__(self, ruleset: Ruleset, parent=None):
        super().__init__(parent)

        self.ruleset = ruleset

        self.titleLabel = BodyLabel(ruleset.name if ruleset.name is not None else "", self)
        self.contentLabel = CaptionLabel(ruleset.stringify(), self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()

        self.setFixedHeight(104)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.titleLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.contentLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.titleLabel.setToolTip(self.titleLabel.text())
        self.contentLabel.setToolTip(self.contentLabel.text())
        self.contentLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout.setContentsMargins(20, 11, 20, 11)
        self.hBoxLayout.setSpacing(15)

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.setAlignment(Qt.AlignVCenter)
        self.hBoxLayout.addLayout(self.vBoxLayout, stretch=1)

        self.editButton = PrimaryPushButton(self.tr('\u7f16\u8f91'), self)
        self.editButton.clicked.connect(self.onEditButtonClicked)
        self.enableButton = PushButton(self.tr('\u7981\u7528') if self.ruleset.enable else self.tr('\u542f\u7528'), self)
        self.enableButton.clicked.connect(self.onEnableButtonClicked)
        self.deleteButton = TransparentToolButton(FIF.DELETE, self)
        self.deleteButton.clicked.connect(self.onDeleteButtonClicked)

        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self.opacity_effect.setOpacity(1.0)  #
        if not self.ruleset.enable:
            self.opacity_effect.setOpacity(0.5)

        self.actionLayout = QHBoxLayout()
        self.actionLayout.setContentsMargins(0, 4, 0, 0)
        self.actionLayout.setSpacing(8)
        self.actionLayout.addStretch(1)
        self.actionLayout.addWidget(self.editButton)
        self.actionLayout.addWidget(self.enableButton)
        self.actionLayout.addWidget(self.deleteButton)
        self.vBoxLayout.addLayout(self.actionLayout)

    def updateDisplay(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.titleLabel.setText(self.ruleset.name if self.ruleset.name is not None else "")
        self.contentLabel.setText(self.ruleset.stringify())
        self.enableButton.setText(self.tr('\u7981\u7528') if self.ruleset.enable else self.tr('\u542f\u7528'))
        self.opacity_effect.setOpacity(1.0 if self.ruleset.enable else 0.5)

    @pyqtSlot()
    def onEnableButtonClicked(self):
        self.ruleset.enable = not self.ruleset.enable
        self.enableButton.setText(self.tr('\u7981\u7528') if self.ruleset.enable else self.tr('\u542f\u7528'))
        self.opacity_effect.setOpacity(1.0 if self.ruleset.enable else 0.5)

    @pyqtSlot()
    def onEditButtonClicked(self):
        #
        self.editRuleSet.emit(self.ruleset)

    @pyqtSlot()
    def onDeleteButtonClicked(self):
        view = DeleteFlyoutView(self)
        view.confirmed.connect(self.onDeleteConfirmed)
        Flyout.make(view=view, target=self.deleteButton, parent=self)

    @pyqtSlot()
    def onDeleteConfirmed(self):
        self.deleteRuleSet.emit(self.ruleset)
