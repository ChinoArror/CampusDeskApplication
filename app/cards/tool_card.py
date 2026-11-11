from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
from qfluentwidgets import CardWidget, FluentIcon, FluentIconBase, IconWidget, ToggleToolButton
from ..utils import StyleSheet
from ..design.icons import DeskIcon
from ..design.theme import Color, Metrics


class ToolCard(CardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    cardClicked = pyqtSignal()
    pinClicked = pyqtSignal()

    def __init__(self, icon: FluentIconBase, title: str, content: str,
                 parent: QWidget | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        #
        self.setBorderRadius(8)
        self.setClickEnabled(True)
        self.setFixedSize(240, 76)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(title)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 10, 12)
        layout.setSpacing(8)
        self.iconWidget = IconWidget(icon, self)
        self.iconWidget.setFixedSize(22, 22)
        layout.addWidget(self.iconWidget)
        textLayout = QVBoxLayout()
        textLayout.setSpacing(4)
        self.titleLabel = QLabel(title, self)
        self.titleLabel.setObjectName("titleLabel")
        self.titleLabel.setWordWrap(True)
        self.contentLabel = QLabel(content, self)
        self.contentLabel.setObjectName("contentLabel")
        self.contentLabel.setWordWrap(True)
        textLayout.addWidget(self.titleLabel)
        textLayout.addWidget(self.contentLabel)
        layout.addLayout(textLayout, 1)
        self.pinButton = ToggleToolButton(DeskIcon("pin", fallback=FluentIcon.PIN), self)
        self.pinButton.setFixedSize(32, 32)
        self.pinButton.setAccessibleName(f"\u56fa\u5b9a{title}\u5230\u4fa7\u680f")
        self.pinButton.clicked.connect(self.pinClicked)
        layout.addWidget(self.pinButton, 0, Qt.AlignTop)
        StyleSheet.TOOL_CARD.apply(self)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(Color.HOVER if self.underMouse() else Color.SURFACE))
        painter.setPen(QPen(QColor(Color.ACCENT if self.hasFocus() else Color.BORDER)))
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), Metrics.RADIUS, Metrics.RADIUS)

    def setPinned(self, pinned: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.pinButton.setChecked(pinned)
        self.pinButton.setToolTip(self.tr('\u53d6\u6d88\u56fa\u5b9a') if pinned else self.tr('\u56fa\u5b9a\u5230\u4fa7\u680f'))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.cardClicked.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.cardClicked.emit()
        else:
            super().keyPressEvent(event)
