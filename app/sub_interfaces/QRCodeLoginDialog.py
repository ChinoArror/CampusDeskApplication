from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QLabel
from qfluentwidgets import BodyLabel, CaptionLabel, InfoBar, MessageBoxBase, PrimaryPushButton, TitleLabel

from app.utils.qrcode_login import QRCodeLoginRequest


class QRCodeLoginDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    refreshSignal = pyqtSignal()
    cancelSignal = pyqtSignal()

    def __init__(self, request: QRCodeLoginRequest, parent=None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self._finished = False

        self.title = TitleLabel(self.tr('\u4e8c\u7ef4\u7801\u767b\u5f55'), self)
        self.hint = CaptionLabel(
            self.tr('\u8bf7\u4f7f\u7528\u79fb\u52a8\u4ea4\u901a\u5927\u5b66 App \u626b\u7801\u767b\u5f55\u300c{0}\u300d\u3002').format(request.site_name),
            self,
        )
        self.imageLabel = QLabel(self)
        self.imageLabel.setFixedSize(240, 240)
        self.imageLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.imageLabel.setStyleSheet("QLabel { background: white; border-radius: 8px; }")

        self.statusLabel = BodyLabel(self.tr('\u6b63\u5728\u52a0\u8f7d\u4e8c\u7ef4\u7801...'), self)
        self.statusLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.refreshButton = PrimaryPushButton(self.tr('\u5237\u65b0\u4e8c\u7ef4\u7801'), self)

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.imageLabel, alignment=Qt.AlignmentFlag.AlignCenter)
        self.viewLayout.addWidget(self.statusLabel)
        self.viewLayout.addWidget(self.refreshButton)

        self.yesButton.hide()
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))
        self.refreshButton.clicked.connect(self.refreshSignal.emit)

    @pyqtSlot(object)
    def reportImage(self, image: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not isinstance(image, bytes):
            InfoBar.error(self.tr('\u4e8c\u7ef4\u7801\u9519\u8bef'), self.tr('\u4e8c\u7ef4\u7801\u56fe\u7247\u683c\u5f0f\u5f02\u5e38\u3002'), parent=self, duration=3000)
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(image):
            InfoBar.error(self.tr('\u4e8c\u7ef4\u7801\u9519\u8bef'), self.tr('\u65e0\u6cd5\u52a0\u8f7d\u4e8c\u7ef4\u7801\u56fe\u7247\u3002'), parent=self, duration=3000)
            return
        self.imageLabel.setPixmap(
            pixmap.scaled(
                self.imageLabel.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    @pyqtSlot(str)
    def reportStatus(self, status: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.statusLabel.setText(status)

    def finish(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._finished = True
        self.accept()

    def reject(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self._finished:
            self.cancelSignal.emit()
        super().reject()
