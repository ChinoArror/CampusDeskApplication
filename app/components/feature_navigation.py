from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from PyQt5.QtCore import QEvent, QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QCursor, QKeyEvent, QMouseEvent, QShowEvent
from PyQt5.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel, Flyout, FlyoutViewBase, FluentIcon, FluentIconBase, MSFluentWindow,
    NavigationItemPosition, PushButton, ScrollArea,
    ToggleToolButton, themeColor,
)

from ..utils.config import cfg
from ..design.icons import DeskIcon
from ..design.navigation import DeskNavigationButton

if TYPE_CHECKING:
    from ..ToolBoxInterface import ToolBoxInterface


@dataclass(frozen=True)
class Feature:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    key: str
    title: str
    description: str
    category: str
    icon: FluentIconBase
    page: QWidget
    sidebarTitle: str | None = None


class DraggableNavigationButton(DeskNavigationButton):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    dragMoved = pyqtSignal(str, QPoint)
    dragFinished = pyqtSignal(str, QPoint)
    dragCancelled = pyqtSignal()

    def __init__(self, feature: Feature, parent: QWidget) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(feature.icon, feature.sidebarTitle or feature.title, True, parent=parent)
        self.key = feature.key
        self._press: QPoint | None = None
        self._dragging = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(feature.title)
        self.setToolTip(f"{feature.title}\uff08\u62d6\u52a8\u8c03\u6574\u987a\u5e8f\uff09")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.button() == Qt.LeftButton:
            self._press = event.globalPos()
            self._dragging = False
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._press is not None and event.buttons() & Qt.LeftButton:
            if (event.globalPos() - self._press).manhattanLength() >= QApplication.startDragDistance():
                self._dragging = True
            if self._dragging:
                self.dragMoved.emit(self.key, event.globalPos())
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        pressed = self._press is not None
        self._press = None
        self.isPressed = False
        self.update()
        if self._dragging:
            self._dragging = False
            self.dragFinished.emit(self.key, event.globalPos())
        elif pressed and event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.key() == Qt.Key_Escape and self._press is not None:
            self.cancelDrag()
            self.dragCancelled.emit()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.click()
        else:
            super().keyPressEvent(event)

    def cancelDrag(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._press = None
        self._dragging = False
        self.isPressed = False
        self.update()


class FeatureRow(QWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, feature: Feature, parent: QWidget) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.openButton = PushButton(feature.icon, feature.title, self)
        self.openButton.setMinimumHeight(36)
        self.pinButton = ToggleToolButton(DeskIcon("pin", fallback=FluentIcon.PIN), self)
        self.pinButton.setAccessibleName(f"\u56fa\u5b9a{feature.title}\u5230\u4fa7\u680f")
        layout.addWidget(self.openButton, 1)
        layout.addWidget(self.pinButton)

    def setPinned(self, pinned: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.pinButton.setChecked(pinned)
        self.pinButton.setToolTip('\u53d6\u6d88\u56fa\u5b9a' if pinned else '\u56fa\u5b9a\u5230\u4fa7\u680f')


class FeatureFlyout(Flyout):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, view: FlyoutViewBase, parent: QWidget) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(view, parent, isDeleteOnClose=False)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

    def showEvent(self, event: QShowEvent) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        QWidget.showEvent(self, event)


class FeatureNavigation(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, window: MSFluentWindow, toolbox: ToolBoxInterface,
                 features: tuple[Feature, ...]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(window)
        self.window = window
        self.toolbox = toolbox
        self.features = {feature.key: feature for feature in features}
        self.pinned = list(dict.fromkeys(
            key for key in cfg.sidebarPinnedFeatures.value if key in self.features
        ))
        self.buttons: dict[str, DraggableNavigationButton] = {}
        self.rows: dict[str, FeatureRow] = {}
        self._dragKey: str | None = None
        self._dragPoint = QPoint()
        self._dropIndex = 0
        self._morePersistent = False
        nav = window.navigationInterface
        for feature in features:
            feature.page.setProperty("isStackedTransparent", False)
            window.stackedWidget.addWidget(feature.page)
            button = DraggableNavigationButton(feature, nav)
            nav.addWidget(feature.page.objectName(), button, partial(self.openFeature, feature.key),
                          NavigationItemPosition.SCROLL)
            button.dragMoved.connect(self._dragMoved)
            button.dragFinished.connect(self._dragFinished)
            button.dragCancelled.connect(self._cancelDrag)
            self.buttons[feature.key] = button

        self.moreButton = nav.addItem("featureMore", DeskIcon("more", fallback=FluentIcon.MORE), '\u66f4\u591a',
                                      self._toggleMore, position=NavigationItemPosition.BOTTOM)
        #
        gap = max(0, self.moreButton.height() - nav.vBoxLayout.spacing())
        nav.vBoxLayout.insertSpacing(nav.vBoxLayout.indexOf(nav.scrollArea) + 1, gap)
        self.moreButton.setFocusPolicy(Qt.StrongFocus)
        self.moreButton.setAccessibleName('\u66f4\u591a\u529f\u80fd')
        self._hoverTimer = QTimer(self)
        self._hoverTimer.setSingleShot(True)
        self._hoverTimer.setInterval(250)
        self._hoverTimer.timeout.connect(self.showMore)
        self._leaveTimer = QTimer(self)
        self._leaveTimer.setSingleShot(True)
        self._leaveTimer.setInterval(300)
        self._leaveTimer.timeout.connect(self._closeIfOutside)
        self._pointerTimer = QTimer(self)
        self._pointerTimer.setInterval(50)
        self._pointerTimer.timeout.connect(self._trackHoverPosition)
        self._dragTimer = QTimer(self)
        self._dragTimer.setInterval(60)
        self._dragTimer.timeout.connect(self._scrollDuringDrag)
        self._indicator = QFrame(nav.scrollArea.viewport())
        self._indicator.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._indicator.hide()
        self._buildPopup(features)
        toolbox.setFeatures(features)
        toolbox.featureOpened.connect(self.openFeature)
        toolbox.pinToggled.connect(self.togglePinned)
        window.stackedWidget.currentChanged.connect(self.refreshSelection)
        QApplication.instance().installEventFilter(self)
        self._applyPinned()

    def _buildPopup(self, features: tuple[Feature, ...]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        view = FlyoutViewBase(self.window)
        layout = QVBoxLayout(view)
        layout.setContentsMargins(12, 12, 12, 12)
        self.menuScroll = ScrollArea(view)
        self.menuScroll.setWidgetResizable(True)
        self.menuScroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.menuScroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        content = QWidget()
        contentLayout = QVBoxLayout(content)
        contentLayout.setContentsMargins(0, 0, 8, 0)
        previous = ""
        for feature in features:
            if feature.category != previous:
                contentLayout.addWidget(BodyLabel(feature.category, content))
                previous = feature.category
            row = FeatureRow(feature, content)
            row.openButton.clicked.connect(partial(self.openFeature, feature.key))
            row.pinButton.clicked.connect(partial(self.togglePinned, feature.key))
            contentLayout.addWidget(row)
            self.rows[feature.key] = row
        contentLayout.addStretch()
        self.menuScroll.setWidget(content)
        content.setAutoFillBackground(False)
        self.menuScroll.viewport().setAutoFillBackground(False)
        layout.addWidget(self.menuScroll)
        view.setFixedWidth(300)
        self.popup = FeatureFlyout(view, self.window)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.popup.isVisible():
            if isinstance(event, QMouseEvent) and event.type() == QEvent.MouseButtonPress:
                if not self._containsMoreOrPopup(event.globalPos()):
                    self.popup.hide()
            elif isinstance(event, QKeyEvent) and event.type() == QEvent.KeyPress:
                if event.key() == Qt.Key_Escape:
                    self.popup.hide()
                    self.moreButton.setFocus(Qt.OtherFocusReason)
                    return True
            elif event.type() == QEvent.ApplicationDeactivate:
                self.popup.hide()
        if watched is self.moreButton:
            if event.type() == QEvent.Enter:
                self._leaveTimer.stop()
                if not self.popup.isVisible() and self._dragKey is None:
                    self._hoverTimer.start()
            elif event.type() == QEvent.Leave:
                self._hoverTimer.stop()
                self._leaveTimer.start()
            elif isinstance(event, QKeyEvent) and event.type() == QEvent.KeyPress:
                if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                    self._toggleMore()
                    return True
        elif watched is self.popup:
            if event.type() == QEvent.Hide:
                self._morePersistent = False
                self._leaveTimer.stop()
                self._pointerTimer.stop()
            elif event.type() == QEvent.Enter:
                self._leaveTimer.stop()
            elif event.type() == QEvent.Leave:
                self._leaveTimer.start()
        elif watched is self.window and event.type() in (QEvent.Move, QEvent.Resize, QEvent.Hide):
            self._hoverTimer.stop()
            self.popup.hide()
            self._cancelDrag()
        elif watched is self.window and event.type() == QEvent.WindowDeactivate:
            self._hoverTimer.stop()
            self._cancelDrag()
        return super().eventFilter(watched, event)

    def _toggleMore(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._hoverTimer.stop()
        self._leaveTimer.stop()
        self.refreshSelection()
        if self._dragKey is not None:
            return
        if self.popup.isVisible() and self._morePersistent:
            self.popup.hide()
        else:
            self.showMore()
            self._morePersistent = self.popup.isVisible()
            self._pointerTimer.stop()

    def showMore(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._hoverTimer.stop()
        self._leaveTimer.stop()
        self.refreshSelection()
        if self.popup.isVisible() or self._dragKey is not None:
            return
        screen = self.moreButton.screen().availableGeometry()
        height = min(540, self.window.height() - 70, screen.height() - 40)
        self.menuScroll.setFixedHeight(max(120, height - 52))
        self.popup.adjustSize()
        anchor = self.moreButton.mapToGlobal(QPoint(self.moreButton.width(), 0))
        x = min(anchor.x() + 2, screen.right() - self.popup.width() + 1)
        y = max(screen.top(), min(anchor.y(), screen.bottom() - self.popup.height() + 1))
        self.popup.move(max(screen.left(), x), y)
        self.popup.show()
        self._pointerTimer.start()
        self.refreshSelection()

    def _containsMoreOrPopup(self, point: QPoint) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.moreButton.rect().contains(self.moreButton.mapFromGlobal(point)) or (
            self.popup.isVisible() and self.popup.rect().contains(self.popup.mapFromGlobal(point))
        )

    def _trackHoverPosition(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._morePersistent or not self.popup.isVisible():
            return
        if self._containsMoreOrPopup(QCursor.pos()):
            self._leaveTimer.stop()
        elif not self._leaveTimer.isActive():
            self._leaveTimer.start()

    def _closeIfOutside(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._morePersistent:
            return
        if not self._containsMoreOrPopup(QCursor.pos()):
            self.popup.hide()

    def openFeature(self, key: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._hoverTimer.stop()
        self.popup.hide()
        self.window.switchTo(self.features[key].page)
        self.refreshSelection()

    def togglePinned(self, key: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if key in self.pinned:
            self.pinned.remove(key)
        else:
            self.pinned.append(key)
        self._applyPinned()
        cfg.set(cfg.sidebarPinnedFeatures, list(self.pinned))

    def _applyPinned(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        layout = self.window.navigationInterface.scrollLayout
        for key, button in self.buttons.items():
            layout.removeWidget(button)
            button.hide()
            self.rows[key].setPinned(key in self.pinned)
        for key in self.pinned:
            layout.addWidget(self.buttons[key], 0, Qt.AlignTop | Qt.AlignHCenter)
            self.buttons[key].show()
        self.toolbox.setPinnedFeatures(set(self.pinned))
        self.refreshSelection()

    def refreshSelection(self, index: int = -1) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        page = self.window.stackedWidget.currentWidget()
        if page is None:
            return
        currentKey = next((key for key, feature in self.features.items() if feature.page is page), None)
        route = "featureMore" if currentKey is not None and currentKey not in self.pinned else page.objectName()
        self.window.navigationInterface.setCurrentItem(route)
        for key, row in self.rows.items():
            title = self.features[key].title
            row.openButton.setText(f"{title} \u00b7 \u5f53\u524d" if key == currentKey else title)

    def _dragMoved(self, key: str, point: QPoint) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._hoverTimer.stop()
        self._leaveTimer.stop()
        self.popup.hide()
        self._dragKey = key
        self._dragPoint = point
        self._dragTimer.start()
        nav = self.window.navigationInterface
        viewport = nav.scrollArea.viewport()
        local = viewport.mapFromGlobal(point)
        if not viewport.rect().contains(local):
            self._indicator.hide()
            return
        others = [candidate for candidate in self.pinned if candidate != key]
        self._dropIndex = len(others)
        y = 2
        for index, candidate in enumerate(others):
            button = self.buttons[candidate]
            top = button.mapTo(viewport, QPoint()).y()
            if local.y() < top + button.height() // 2:
                self._dropIndex = index
                y = top - 2
                break
            y = top + button.height() + 2
        self._indicator.setStyleSheet(f"background: {themeColor().name()}; border-radius: 1px;")
        self._indicator.setGeometry(6, min(max(0, y), viewport.height() - 3), viewport.width() - 12, 3)
        self._indicator.show()
        self._indicator.raise_()

    def _scrollDuringDrag(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._dragKey is None:
            return
        area = self.window.navigationInterface.scrollArea
        point = area.viewport().mapFromGlobal(self._dragPoint)
        if not 0 <= point.x() <= area.viewport().width():
            return
        step = -16 if point.y() < 24 else 16 if point.y() > area.viewport().height() - 24 else 0
        if step:
            bar = area.verticalScrollBar()
            bar.setValue(bar.value() + step)
            self._dragMoved(self._dragKey, self._dragPoint)

    def _dragFinished(self, key: str, point: QPoint) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._dragMoved(key, point)
        if self._indicator.isVisible():
            order = [candidate for candidate in self.pinned if candidate != key]
            order.insert(self._dropIndex, key)
            self.pinned = order
            self._applyPinned()
            cfg.set(cfg.sidebarPinnedFeatures, list(self.pinned))
        self._cancelDrag()

    def _cancelDrag(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for button in self.buttons.values():
            button.cancelDrag()
        self._dragKey = None
        self._indicator.hide()
        self._dragTimer.stop()
