"""Course Desk rail with the existing toolbox route and pin behavior."""

from PyQt5.QtCore import QRect, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget
from qfluentwidgets import NavigationBar, NavigationBarPushButton, NavigationItemPosition, SegmentedWidget
from qfluentwidgets.common.icon import drawIcon

from .theme import Color, Metrics


class DeskNavigationButton(NavigationBarPushButton):
    def __init__(self, icon, text, selectable, selectedIcon=None, parent=None):
        super().__init__(icon, text, selectable, selectedIcon, parent)
        self.compact = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(text)
        self.setToolTip(text)

    def fit_rail(self, width, compact):
        self.compact = compact
        self.setFixedSize(width, Metrics.ROW_HEIGHT)
        self.update()

    def setSelected(self, selected):
        self.isSelected = selected
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.isSelected or self.isEnter or self.hasFocus():
            painter.setBrush(QColor(Color.SELECT if self.isSelected else Color.HOVER))
            painter.setPen(QPen(QColor(Color.ACCENT), 1) if self.hasFocus() else Qt.NoPen)
            painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), Metrics.RADIUS, Metrics.RADIUS)
        x = (self.width() - 18) // 2 if self.compact else 11
        drawIcon(self._icon, painter, QRect(x, (self.height() - 18) // 2, 18, 18))
        if not self.compact:
            painter.setPen(QColor(Color.TEXT if self.isSelected else Color.MUTED))
            font = self.font()
            font.setPixelSize(Metrics.FONT_SIZE)
            painter.setFont(font)
            label = painter.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width() - 45)
            painter.drawText(self.rect().adjusted(37, 0, -8, 0), Qt.AlignLeft | Qt.AlignVCenter, label)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.click()
            return
        super().keyPressEvent(event)


class DeskNavigation(NavigationBar):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("deskRail")
        self.vBoxLayout.setContentsMargins(0, 8, 0, 10)
        self.scrollArea.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.fit_window(parent.width())

    def insertItem(self, index, routeKey, icon, text, onClick=None, selectable=True,
                   selectedIcon=None, position=NavigationItemPosition.TOP):
        if routeKey in self.items:
            return None
        button = DeskNavigationButton(icon, text, selectable, selectedIcon, self)
        self.insertWidget(index, routeKey, button, onClick, position)
        return button

    def insertWidget(self, index, routeKey, widget, onClick=None, position=NavigationItemPosition.TOP):
        super().insertWidget(index, routeKey, widget, onClick, position)
        if isinstance(widget, DeskNavigationButton):
            widget.fit_rail(self.width() - 16, self.width() < 100)

    def fit_window(self, window_width):
        compact = window_width < 1080
        self.setFixedWidth(60 if compact else 168)
        for button in self.buttons():
            if isinstance(button, DeskNavigationButton):
                button.fit_rail(self.width() - 16, compact)


class DeskTabs(SegmentedWidget):
    """Move the tinted selection as a whole, like the reference workspace."""

    def paintEvent(self, event):
        QWidget.paintEvent(self, event)
        item = self.currentItem()
        if item is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(Color.SELECT))
        selected = item.geometry().adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(selected, Metrics.RADIUS, Metrics.RADIUS)
