from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPainter, QPixmap
from PyQt5.QtWidgets import QGraphicsPixmapItem, QGraphicsScene, QGraphicsView
from qfluentwidgets import BodyLabel, ComboBox

from auth import get_session
from jwxt.calendar import SchoolCalendar
from .components.CampusPage import CampusPage

#
_ZOOM_MIN, _ZOOM_MAX = 0.02, 50.0
_ZOOM_STEP = 1.2


class _CalendarImageView(QGraphicsView):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._auto_fit = False

        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setRenderHints(QPainter.RenderHint.Antialiasing
                            | QPainter.RenderHint.SmoothPixmapTransform)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setProperty("deskCanvas", True)

    def set_image(self, pixmap: QPixmap):
        self._scene.clear()
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(self._scene.itemsBoundingRect())
        #
        self._auto_fit = True
        self._maybe_fit()

    def clear_image(self):
        self._scene.clear()
        self._pixmap_item = None
        self._auto_fit = False

    def _maybe_fit(self):
        if self._auto_fit and self.isVisible() and self.viewport().width() > 50:
            self._auto_fit = False
            self.reset_view()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._maybe_fit()

    def reset_view(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        rect = self._scene.itemsBoundingRect()
        if not rect.isEmpty():
            self.fitInView(rect, Qt.KeepAspectRatio)

    def wheelEvent(self, event):
        factor = _ZOOM_STEP if event.angleDelta().y() > 0 else 1 / _ZOOM_STEP
        new_scale = self.transform().m11() * factor
        if _ZOOM_MIN <= new_scale <= _ZOOM_MAX:
            self.scale(factor, factor)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        #
        self.reset_view()
        event.accept()


class SchoolCalendarInterface(CampusPage):
    def __init__(self, parent=None):
        super().__init__("schoolCalendarInterface", '\u6821\u5386', '\u6559\u52a1\u5904\u53d1\u5e03\u7684\u5404\u5b66\u5e74\u6821\u5386\u56fe\u7247', parent)
        self.images = []
        self._auto_loaded = False

        self.yearBox = ComboBox(self.view)
        self.yearBox.setMinimumWidth(220)
        self.yearBox.currentIndexChanged.connect(self._show_image)
        self.add_toolbar(self.labeled(self.tr('\u5b66\u5e74'), self.yearBox))

        self.summary = BodyLabel(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u52a0\u8f7d\u6821\u5386\u3002'), self.view)
        self.summary.setWordWrap(True)
        self.vBoxLayout.addWidget(self.summary)

        self.imageView = _CalendarImageView(self.view)
        self.vBoxLayout.addWidget(self.imageView, 1)

    def on_account_changed(self):
        self._auto_loaded = False
        self.images = []
        self.yearBox.blockSignals(True)
        self.yearBox.clear()
        self.yearBox.blockSignals(False)
        self.imageView.clear_image()
        self.summary.setText(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u52a0\u8f7d\u6821\u5386\u3002'))

    def showEvent(self, event):
        super().showEvent(event)
        if self._auto_loaded:
            return
        self._auto_loaded = True
        self.load_calendar()

    def load_calendar(self):
        #
        self.start_job(
            "",
            self.tr('\u6b63\u5728\u52a0\u8f7d\u6821\u5386...'),
            lambda _session: SchoolCalendar(get_session()).get_calendar_images(),
            self._on_images,
            need_login=False,
        )

    def _on_images(self, images):
        self.images = list(images)
        self.yearBox.blockSignals(True)
        self.yearBox.clear()
        for image in self.images:
            self.yearBox.addItem(image.label)
        self.yearBox.blockSignals(False)
        self.imageView.clear_image()
        if not self.images:
            #
            self.summary.setText(self.tr('\u6559\u52a1\u5904\u6821\u5386\u9875\u9762\u6ca1\u6709\u627e\u5230\u6821\u5386\u56fe\u7247\u3002'))
            self.warn(self.tr('\u6ca1\u6709\u6821\u5386\u6570\u636e'), self.tr('\u6559\u52a1\u5904\u6821\u5386\u9875\u9762\u6ca1\u6709\u627e\u5230\u6821\u5386\u56fe\u7247'))
            return
        self._show_image(0)

    def _show_image(self, index: int):
        if index < 0 or index >= len(self.images):
            return
        image = self.images[index]
        self.summary.setText(self.tr('\u6b63\u5728\u52a0\u8f7d {label} \u7684\u6821\u5386\u56fe\u7247...').format(label=image.label))
        self.start_job(
            "",
            self.tr('\u6b63\u5728\u4e0b\u8f7d\u6821\u5386\u56fe\u7247...'),
            lambda _session: self._download_pixmap(image.url),
            lambda pixmap: self._on_pixmap(image, pixmap),
            need_login=False,
        )

    @staticmethod
    def _download_pixmap(url: str) -> QPixmap:
        response = get_session().get(url, timeout=30)
        response.raise_for_status()
        pixmap = QPixmap()
        pixmap.loadFromData(response.content)
        return pixmap

    def _on_pixmap(self, image, pixmap: QPixmap):
        if pixmap is None or pixmap.isNull():
            self.summary.setText(self.tr('{label} \u7684\u6821\u5386\u56fe\u7247\u65e0\u6cd5\u663e\u793a\u3002').format(label=image.label))
            self.warn(self.tr('\u56fe\u7247\u65e0\u6cd5\u663e\u793a'), self.tr('\u4e0b\u8f7d\u5230\u7684\u6821\u5386\u56fe\u7247\u65e0\u6cd5\u89e3\u6790'))
            return
        self.imageView.set_image(pixmap)
        self.summary.setText(
            self.tr('{label}\uff1a{width}\xd7{height}\uff0c\u6eda\u8f6e\u7f29\u653e\u3001\u6309\u4f4f\u62d6\u52a8\u5e73\u79fb\u3001\u53cc\u51fb\u8fd8\u539f\u3002').format(
                label=image.label, width=pixmap.width(), height=pixmap.height(),
            )
        )
        self.success(self.tr('\u67e5\u8be2\u6210\u529f'), self.tr('\u5df2\u52a0\u8f7d\u6821\u5386\u56fe\u7247'))
