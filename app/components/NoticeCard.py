from PyQt5.QtCore import Qt, pyqtSlot, QPoint, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QSizePolicy
from qfluentwidgets import CardWidget, BodyLabel, CaptionLabel, TransparentToolButton, FluentIcon, RoundMenu, Action

from notification import Notification, get_source_name


class NoticeCard(CardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    noticeChanged = pyqtSignal(Notification)
    noticeClicked = pyqtSignal(Notification)

    def __init__(self, notice: Notification, parent=None):
        super().__init__(parent)

        #
        self.notice = notice

        self.titleLabel = BodyLabel(notice.title, self)
        details = get_source_name(notice.source) + "    " + notice.date.isoformat()
        if notice.tags:
            details += '    \xb7    ' + ' \xb7 '.join(sorted(str(one) for one in notice.tags))
        self.contentLabel = CaptionLabel(details, self)

        self.hBoxLayout = QHBoxLayout(self)
        self.vBoxLayout = QVBoxLayout()

        self.setFixedHeight(73)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.titleLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.contentLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.titleLabel.setToolTip(notice.title)
        self.contentLabel.setToolTip(details)
        self.contentLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout.setContentsMargins(20, 11, 20, 11)
        self.hBoxLayout.setSpacing(15)

        self.tagLabels = []

        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.addWidget(self.titleLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.contentLabel, 0, Qt.AlignVCenter)
        self.vBoxLayout.setAlignment(Qt.AlignVCenter)
        self.hBoxLayout.addLayout(self.vBoxLayout, stretch=1)

        self.hBoxLayout.addSpacing(10)

        self.moreButton = TransparentToolButton(FluentIcon.MORE, self)
        self.hBoxLayout.addWidget(self.moreButton, 0, Qt.AlignRight)

        self.changeReadStatusAction = Action(FluentIcon.CHECKBOX, "", self)
        self.changeReadStatusAction.triggered.connect(self.onChangeReadStatusAction)
        self.updateChangeReadStatusAction()

        self.menu = RoundMenu(parent=self)
        self.menu.addAction(self.changeReadStatusAction)

        self.moreButton.setFixedSize(32, 32)
        self.moreButton.clicked.connect(self.onMoreButtonClicked)

    def mousePressEvent(self, event):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.button() == Qt.LeftButton:
            self.noticeClicked.emit(self.notice)
        super().mousePressEvent(event)

    def onChangeReadStatusAction(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.notice.is_read = not self.notice.is_read
        self.noticeChanged.emit(self.notice)
        self.updateChangeReadStatusAction()

    def updateChangeReadStatusAction(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.notice.is_read:
            self.changeReadStatusAction.setText('\u6807\u4e3a\u672a\u8bfb')
            self.changeReadStatusAction.setIcon(FluentIcon.FLAG)
            self.titleLabel.setTextColor()
        else:
            self.changeReadStatusAction.setText('\u6807\u4e3a\u5df2\u8bfb')
            self.changeReadStatusAction.setIcon(FluentIcon.ACCEPT)
            self.titleLabel.setTextColor(QColor(70, 73, 156), QColor(142, 141, 200))

    @pyqtSlot()
    def onMoreButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        x = (self.moreButton.width() - self.menu.width()) // 2 + 10
        pos = self.moreButton.mapToGlobal(QPoint(x, self.moreButton.height()))
        self.menu.exec(pos)
