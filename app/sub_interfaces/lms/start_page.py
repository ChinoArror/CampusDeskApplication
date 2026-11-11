from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QVBoxLayout
from qfluentwidgets import BodyLabel, PrimaryPushButton


class LMSStartPage(QFrame):
    #
    queryCoursesRequested = pyqtSignal()

    def __init__(self, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.setObjectName("startPage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.startFrame = QFrame(self)
        self.startFrameLayout = QVBoxLayout(self.startFrame)

        self.startLabel = BodyLabel(self.tr('\u8fd8\u6ca1\u6709\u8bfe\u7a0b\u4fe1\u606f'), self.startFrame)
        self.startButton = PrimaryPushButton(self.tr('\u67e5\u8be2\u6211\u7684\u8bfe\u7a0b'), self.startFrame)
        self.startButton.setFixedWidth(150)
        self.startButton.clicked.connect(self.queryCoursesRequested.emit)

        self.startFrameLayout.addWidget(self.startLabel, alignment=Qt.AlignHCenter)
        self.startFrameLayout.addWidget(self.startButton, alignment=Qt.AlignHCenter)

        layout.addStretch(1)
        layout.addWidget(self.startFrame, alignment=Qt.AlignVCenter | Qt.AlignHCenter)
        layout.addStretch(1)

    def setInteractionEnabled(self, enabled: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.startButton.setEnabled(enabled)

    def reset(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.setInteractionEnabled(True)
