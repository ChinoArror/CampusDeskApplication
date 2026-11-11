from PyQt5.QtWidgets import (QHBoxLayout, QFrame,
                             QFileDialog, QGraphicsView, QGraphicsScene,
                             QGraphicsPixmapItem, QGraphicsRectItem, QSlider)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPixmap, QBrush, QColor, QPen, QPainter
from qfluentwidgets import MessageBoxBase, PushButton, BodyLabel, TitleLabel, FluentIcon


class MovablePixmapItem(QGraphicsPixmapItem):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, pixmap, crop_frame=None):
        super().__init__(pixmap)
        self.crop_frame = crop_frame
        self.setFlag(QGraphicsPixmapItem.ItemIsSelectable)
        self.setFlag(QGraphicsPixmapItem.ItemIsMovable)
        self.setFlag(QGraphicsPixmapItem.ItemSendsGeometryChanges)

    def set_crop_frame(self, crop_frame):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.crop_frame = crop_frame

    def itemChange(self, change, value):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if change == QGraphicsPixmapItem.ItemPositionChange and self.crop_frame:
            #
            crop_rect = self.crop_frame.rect()
            crop_left = crop_rect.x()
            crop_top = crop_rect.y()
            crop_right = crop_rect.x() + crop_rect.width()
            crop_bottom = crop_rect.y() + crop_rect.height()

            #
            pixmap_rect = self.boundingRect()
            new_pos = value

            #
            img_left = new_pos.x()
            img_top = new_pos.y()
            img_right = new_pos.x() + pixmap_rect.width()
            img_bottom = new_pos.y() + pixmap_rect.height()

            #
            #
            if img_left > crop_left:
                new_pos.setX(crop_left)
            #
            elif img_right < crop_right:
                new_pos.setX(crop_right - pixmap_rect.width())

            #
            if img_top > crop_top:
                new_pos.setY(crop_top)
            #
            elif img_bottom < crop_bottom:
                new_pos.setY(crop_bottom - pixmap_rect.height())

            return new_pos

        return super().itemChange(change, value)


class CropGraphicsView(QGraphicsView):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    scaleChanged = pyqtSignal(float)  #

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        self.pixmap_item = None
        self.crop_frame = None
        self.original_pixmap = None
        self.current_scale = 1.0
        self.min_scale = 0.5
        self.max_scale = 3.0

        #
        self.setDragMode(QGraphicsView.NoDrag)
        self.setRenderHint(QPainter.Antialiasing)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        #
        self.setFixedSize(300, 300)
        self.setStyleSheet("""
            QGraphicsView {
                background-color: #fafafa;
                border: 2px solid #d0d0d0;
                border-radius: 8px;
            }
        """)

        #
        self.create_crop_frame()

    def create_crop_frame(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        crop_size = 250
        x = (300 - crop_size) / 2
        y = (300 - crop_size) / 2

        #
        self.crop_frame = QGraphicsRectItem(x, y, crop_size, crop_size)
        self.crop_frame.setPen(QPen(QColor("#0078d4"), 3))
        self.crop_frame.setBrush(QBrush(Qt.transparent))

        #
        self.crop_frame.setFlag(QGraphicsRectItem.ItemIsMovable, False)
        self.crop_frame.setFlag(QGraphicsRectItem.ItemIsSelectable, False)

        #
        self.scene.setSceneRect(0, 0, 300, 300)

    def set_image(self, pixmap):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        if self.pixmap_item:
            self.scene.removeItem(self.pixmap_item)

        self.original_pixmap = pixmap
        if pixmap.isNull():
            return

        #
        crop_size = 250
        min_scale_x = crop_size / pixmap.width()
        min_scale_y = crop_size / pixmap.height()
        self.min_scale = max(min_scale_x, min_scale_y)
        self.current_scale = self.min_scale

        #
        scaled_pixmap = pixmap.scaled(
            int(pixmap.width() * self.current_scale),
            int(pixmap.height() * self.current_scale),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        #
        self.pixmap_item = MovablePixmapItem(scaled_pixmap, self.crop_frame)

        #
        self.center_image()

        self.scene.addItem(self.pixmap_item)

        #
        if self.crop_frame not in self.scene.items():
            self.scene.addItem(self.crop_frame)
        self.crop_frame.setZValue(1000)  #

    def center_image(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.pixmap_item:
            pixmap_rect = self.pixmap_item.boundingRect()
            scene_rect = self.scene.sceneRect()

            #
            x = (scene_rect.width() - pixmap_rect.width()) / 2
            y = (scene_rect.height() - pixmap_rect.height()) / 2

            self.pixmap_item.setPos(x, y)

    def set_scale(self, scale_factor):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.original_pixmap or not self.pixmap_item:
            return

        if abs(self.current_scale - scale_factor) < 0.01:
            return

        #
        scale_factor = max(self.min_scale, min(self.max_scale, scale_factor))
        self.current_scale = scale_factor

        #
        old_center = self.pixmap_item.boundingRect().center()
        old_scene_center = self.pixmap_item.mapToScene(old_center)

        #
        scaled_pixmap = self.original_pixmap.scaled(
            int(self.original_pixmap.width() * scale_factor),
            int(self.original_pixmap.height() * scale_factor),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        #
        self.pixmap_item.setPixmap(scaled_pixmap)

        #
        new_center = self.pixmap_item.boundingRect().center()
        offset = old_scene_center - self.pixmap_item.mapToScene(new_center)
        self.pixmap_item.setPos(self.pixmap_item.pos() + offset)

    def get_cropped_pixmap(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.pixmap_item or not self.original_pixmap or not self.crop_frame:
            return QPixmap()

        #
        crop_rect = self.crop_frame.rect()
        crop_scene_rect = self.crop_frame.mapRectToScene(crop_rect)

        #
        pixmap_scene_rect = self.pixmap_item.mapRectToScene(self.pixmap_item.boundingRect())

        #
        relative_x = crop_scene_rect.x() - pixmap_scene_rect.x()
        relative_y = crop_scene_rect.y() - pixmap_scene_rect.y()

        #
        orig_x = int(relative_x / self.current_scale)
        orig_y = int(relative_y / self.current_scale)
        orig_size = int(crop_rect.width() / self.current_scale)

        #
        orig_x = max(0, min(orig_x, self.original_pixmap.width() - orig_size))
        orig_y = max(0, min(orig_y, self.original_pixmap.height() - orig_size))
        orig_size = min(orig_size, min(self.original_pixmap.width() - orig_x, self.original_pixmap.height() - orig_y))

        #
        cropped = self.original_pixmap.copy(orig_x, orig_y, orig_size, orig_size)

        #
        return cropped.scaled(128, 128, Qt.KeepAspectRatio, Qt.SmoothTransformation)

    def wheelEvent(self, event):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.pixmap_item:
            #
            scale_factor = 1.1 if event.angleDelta().y() > 0 else 0.9
            new_scale = self.current_scale * scale_factor
            self.set_scale(new_scale)
            self.scaleChanged.emit(self.current_scale)


class AvatarDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    avatarSelected = pyqtSignal(QPixmap)  #

    def __init__(self, initial_pixmap=None, parent=None):
        super().__init__(parent)
        self.setObjectName("AvatarDialog")

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        #
        self._init_ui()

        if initial_pixmap is not None:
            self._load_image(initial_pixmap)

        #
        self.yesButton.clicked.connect(self._on_confirm)

    def _init_ui(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        self.viewLayout.setSpacing(20)
        self.viewLayout.setContentsMargins(24, 24, 24, 24)

        #
        title_label = TitleLabel(self.tr('\u9009\u62e9\u5934\u50cf'), self)
        title_label.setAlignment(Qt.AlignCenter)
        self.viewLayout.addWidget(title_label)

        #
        #
        # desc_label.setAlignment(Qt.AlignCenter)
        # desc_label.setStyleSheet("color: #606060;")
        # self.viewLayout.addWidget(desc_label)

        #
        self.select_button = PushButton(self.tr('\u9009\u62e9\u56fe\u7247'), self)
        self.select_button.setIcon(FluentIcon.PHOTO)
        self.select_button.clicked.connect(self._select_image)
        self.viewLayout.addWidget(self.select_button)

        #
        self.crop_view = CropGraphicsView()
        self.viewLayout.addWidget(self.crop_view, alignment=Qt.AlignCenter)

        #
        scale_container = QFrame()
        scale_layout = QHBoxLayout(scale_container)
        scale_layout.setContentsMargins(50, 10, 50, 10)

        scale_label = BodyLabel(self.tr('\u7f29\u653e:'), self)
        scale_layout.addWidget(scale_label)

        self.scale_slider = QSlider(Qt.Horizontal)
        self.scale_slider.setMinimum(50)  #
        self.scale_slider.setMaximum(300)  #
        self.scale_slider.setValue(100)  #
        self.scale_slider.setEnabled(False)
        self.scale_slider.valueChanged.connect(self._on_scale_changed)
        scale_layout.addWidget(self.scale_slider)

        self.crop_view.scaleChanged.connect(self._update_scale_slider)

        self.viewLayout.addWidget(scale_container)

        #
        self.yesButton.setEnabled(False)

    def _select_image(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr('\u9009\u62e9\u5934\u50cf\u56fe\u7247'),
            "",
            self.tr('\u56fe\u7247\u6587\u4ef6 (*.png *.jpg *.jpeg *.bmp *.gif);;\u6240\u6709\u6587\u4ef6 (*)')
        )

        if file_path:
            self._load_image(file_path)

    def _load_image(self, file_path):
        pixmap = QPixmap(file_path)
        if not pixmap.isNull():
            self.crop_view.set_image(pixmap)

            #
            min_scale_percent = int(self.crop_view.min_scale * 100)
            self.scale_slider.setMinimum(min_scale_percent)
            self.scale_slider.setValue(min_scale_percent)
            self.scale_slider.setEnabled(True)

            self.yesButton.setEnabled(True)

    def _on_scale_changed(self, value):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        scale_factor = value / 100.0
        self.crop_view.set_scale(scale_factor)

    def _update_scale_slider(self, scale):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.crop_view.min_scale <= scale <= self.crop_view.max_scale:
            scale_percent = int(scale * 100)
            self.scale_slider.setValue(scale_percent)
        else:
            #
            self.scale_slider.setValue(100)

    def _on_confirm(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cropped_pixmap = self.crop_view.get_cropped_pixmap()
        if not cropped_pixmap.isNull():
            try:
                self.avatarSelected.emit(cropped_pixmap)
            except AttributeError:
                pass  #
            self.accept()

    def get_avatar_pixmap(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.crop_view.get_cropped_pixmap()

    def get_origin_pixmap(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.crop_view.original_pixmap
















