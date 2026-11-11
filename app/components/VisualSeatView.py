"Legacy implementation reference. See SOURCE_GUIDE.md."

from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (QGraphicsPixmapItem, QGraphicsRectItem,
                             QGraphicsScene, QGraphicsView,
                             QGraphicsBlurEffect)

#
_ZOOM_MIN, _ZOOM_MAX = 0.02, 50.0
_ZOOM_STEP = 1.2


class SeatItem(QGraphicsRectItem):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    #
    _STATUS_KEY = {0: "book", 1: "inside", 3: "leave", -1: "blanket"}

    def __init__(self, seat_id: str, x: float, y: float,
                 w: float, h: float, clickable: bool,
                 status: int = 2,
                 images: dict[str, QPixmap] | None = None, parent=None):
        super().__init__(QRectF(x, y, w, h), parent)
        self.seat_id = seat_id
        self.status = status
        self.clickable = clickable
        self._images = images or {}
        self._hovered = False
        self.setPen(QPen(Qt.NoPen))  #
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.PointingHandCursor if self.clickable else Qt.ArrowCursor)
        self.setToolTip(seat_id)

    def paint(self, painter, option, widget=None):
        key = self._STATUS_KEY.get(self.status, "base")
        pixmap = self._images.get(key)
        if pixmap is not None:
            clipped = QRectF(self.rect()).intersected(QRectF(pixmap.rect()))
            if not clipped.isEmpty():
                painter.drawPixmap(clipped, pixmap, clipped)
        if self._hovered and self.clickable:
            pen = QPen(QColor(255, 0, 0), 3)
            pen.setCosmetic(True)  #
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.rect())

    def hoverEnterEvent(self, event):
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.status == -2:
                #
                self.scene().backRequested.emit()  # type: ignore[attr-defined]
            elif self.clickable:
                self.scene().seatClicked.emit(self.seat_id)  # type: ignore[attr-defined]
        super().mousePressEvent(event)


class _SeatScene(QGraphicsScene):
    seatClicked = pyqtSignal(str)
    backRequested = pyqtSignal()


class VisualSeatView(QGraphicsView):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    seatClicked = pyqtSignal(str)   #
    backRequested = pyqtSignal()    #

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = _SeatScene(self)
        self.setScene(self._scene)
        self._scene.seatClicked.connect(self.seatClicked)
        self._scene.backRequested.connect(self.backRequested)
        self._items: dict[str, SeatItem] = {}
        self._pixmap_item: QGraphicsPixmapItem | None = None

        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setRenderHints(QPainter.RenderHint.Antialiasing
                            | QPainter.RenderHint.SmoothPixmapTransform)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setProperty("deskCanvas", True)
        self._base_scale = 1.0

    #

    def set_plan(self, images: dict[str, bytes | None] | None,
                 positions: dict[str, tuple[float, ...]],
                 status: dict[str, int] | None = None,
                 all_clickable: bool = False) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._scene.clear()
        self._items = {}
        self._pixmap_item = None

        pixmaps: dict[str, QPixmap] = {}
        for key, data in (images or {}).items():
            if not data:
                continue
            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                pixmaps[key] = pixmap
        base = pixmaps.get("base")
        if base is not None:
            self._pixmap_item = self._scene.addPixmap(base)
            self._pixmap_item.setZValue(-100)

        status = status or {}
        for key, rect in positions.items():
            code = status.get(key, 2)
            is_back = key == "cancel" or code == -2
            if is_back:
                code = -2  #
            clickable = is_back or all_clickable or code == 2
            item = SeatItem(key, rect[0], rect[1], rect[2], rect[3],
                            clickable, status=code, images=pixmaps)
            if is_back:
                self._items["__back__"] = item
            else:
                self._items[key] = item
            self._scene.addItem(item)

        rect = self._scene.itemsBoundingRect()
        self._scene.setSceneRect(rect)
        #
        self._auto_fit = True
        self._maybe_fit()

    def _maybe_fit(self):
        #
        if (getattr(self, "_auto_fit", False) and self.isVisible()
                and self.viewport().width() > 50):
            self._auto_fit = False
            self.reset_view()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._maybe_fit()

    #

    def current_scale(self) -> float:
        return self.transform().m11()
    def reset_view(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        rect = self._scene.itemsBoundingRect()
        if not rect.isEmpty():
            self.fitInView(rect, Qt.KeepAspectRatio)
            self._base_scale = self.current_scale()

    def wheelEvent(self, event):
        factor = _ZOOM_STEP if event.angleDelta().y() > 0 else 1 / _ZOOM_STEP
        new_scale = self.current_scale() * factor
        if _ZOOM_MIN <= new_scale <= _ZOOM_MAX:
            self.scale(factor, factor)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        #
        self.reset_view()
        event.accept()

    def highlight(self, seat_id: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        item = self._items.get(seat_id)
        if item is None:
            return
        self.centerOn(item)
        item._hovered = True
        item.update()
