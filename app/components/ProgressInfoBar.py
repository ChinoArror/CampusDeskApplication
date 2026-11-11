import time
from enum import Enum

from PyQt5 import sip
from PyQt5.QtCore import pyqtSignal, Qt, QPropertyAnimation, QSize, QEvent, pyqtSlot, QThread, QTimer
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QFrame, QLabel, QHBoxLayout, QGraphicsOpacityEffect, QVBoxLayout, QWidget
from qfluentwidgets import InfoBarManager, InfoBarPosition, InfoBarIcon, TransparentToolButton, FluentStyleSheet, \
    TextWrap, isDarkTheme, ProgressBar
from qfluentwidgets.components.widgets.info_bar import InfoIconWidget
from qfluentwidgets import FluentIcon as FIF

from app.utils import logger


def _disconnect_thread_receivers(receivers: list) -> None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    for signal, receiver in list(receivers):
        try:
            signal.disconnect(receiver)
        except (TypeError, RuntimeError):
            pass
    receivers.clear()


class ProgressInfoBar(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    closedSignal = pyqtSignal()
    #
    canceled = pyqtSignal()
    #
    finished = pyqtSignal()

    def __init__(self, title: str, content: str, isClosable=True, position=InfoBarPosition.TOP_RIGHT,
                 parent=None):
        """
        Parameters
        ----------

        title: str
            the title of info bar

        content: str
            the content of info bar

        isClosable: bool
            whether to show the close button

        parent: QWidget
            parent widget
        """
        super().__init__(parent=parent)
        self.title = title
        self.content = content
        self.orient = Qt.Horizontal
        self.icon = InfoBarIcon.INFORMATION
        self.isClosable = isClosable
        self.position = position

        self.thread_ = None
        self._thread_receivers = []  #
        #
        #
        #
        receivers = self._thread_receivers
        self.destroyed.connect(lambda: _disconnect_thread_receivers(receivers))
        self._closed = False
        self.thread_dead_time = 5
        self.dead_time_start = 0
        self.stopped = False
        self._saw_end = False  #

        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.checkProcess)

        self.titleLabel = QLabel(self)
        self.contentLabel = QLabel(self)
        self.closeButton = TransparentToolButton(FIF.CLOSE, self)
        self.iconWidget = InfoIconWidget(self.icon)

        self.vBoxLayout = QVBoxLayout(self)
        self.hBoxLayout = QHBoxLayout()
        self.textLayout = QHBoxLayout()
        self.widgetLayout = QHBoxLayout()

        self.opacityEffect = QGraphicsOpacityEffect(self)
        self.opacityAni = QPropertyAnimation(
            self.opacityEffect, b'opacity', self)

        self.lightBackgroundColor = QColor(230, 230, 236)
        self.darkBackgroundColor = QColor(32, 32, 32)

        self.__initWidget()

        self.progressBar = ProgressBar(self, True)
        self.progressBar.setFixedWidth(self.width())
        self.addWidget(self.progressBar, stretch=1)

    def connectToThread(self, thread: "ProgressBarThread", disconnect_last=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if disconnect_last and self.thread_ is not None:
            for signal, receiver in self._thread_receivers:
                signal.disconnect(receiver)
            self._thread_receivers.clear()
            self.closedSignal.disconnect(self.thread_.onStopSignal)

        self._bindThreadSignal(thread.progressChanged, thread, self.onProgressChange)
        self._bindThreadSignal(thread.progressPaused, thread, self.onProgressPause)
        self._bindThreadSignal(thread.hasFinished, thread, self.onProcessFinish)
        self._bindThreadSignal(thread.titleChanged, thread, self.onTitleChange)
        self._bindThreadSignal(thread.messageChanged, thread, self.onMessageChange)
        self._bindThreadSignal(thread.maximumChanged, thread, self.onMaximumChange)
        self._bindThreadSignal(thread.deadTime, thread, self.onSetDeadTime)
        self._bindThreadSignal(thread.started, thread, self.onThreadStart)
        self._bindThreadSignal(thread.canceled, thread, self.onStopped)
        self._bindThreadSignal(thread.finished, thread, self.onThreadExited)  # QThread.finished

        self.closedSignal.connect(thread.onStopSignal)

        self.dead_time_start = 0
        self.stopped = False
        self._saw_end = False
        self.thread_dead_time = 5
        self._closed = False  #
        self.thread_ = thread

    def _bindThreadSignal(self, signal, thread: "ProgressBarThread", handler):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        def receiver(*args):
            #
            if self._closed or sip.isdeleted(self) or thread is not self.thread_:
                return
            handler(*args)

        signal.connect(receiver)
        self._thread_receivers.append((signal, receiver))

    def __initWidget(self):
        self.opacityEffect.setOpacity(1)
        self.setGraphicsEffect(self.opacityEffect)

        self.closeButton.setFixedSize(36, 36)
        self.closeButton.setIconSize(QSize(12, 12))
        self.closeButton.setCursor(Qt.PointingHandCursor)
        self.closeButton.setVisible(self.isClosable)

        self.__setQss()
        self.__initLayout()

        self.closeButton.clicked.connect(self.onCloseButtonClicked)

    def __initLayout(self):
        self.hBoxLayout.setContentsMargins(6, 6, 6, 0)
        self.hBoxLayout.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        self.textLayout.setSizeConstraint(QHBoxLayout.SetMinimumSize)
        self.textLayout.setAlignment(Qt.AlignTop)
        self.textLayout.setContentsMargins(1, 8, 0, 8)

        self.hBoxLayout.setSpacing(0)
        self.textLayout.setSpacing(5)

        # add icon to layout
        self.hBoxLayout.addWidget(self.iconWidget, 0, Qt.AlignTop | Qt.AlignLeft)

        # add title to layout
        self.textLayout.addWidget(self.titleLabel, 1, Qt.AlignTop)
        self.titleLabel.setVisible(bool(self.title))

        # add content label to layout
        if self.orient == Qt.Horizontal:
            self.textLayout.addSpacing(7)

        self.textLayout.addWidget(self.contentLabel, 1, Qt.AlignTop)
        self.contentLabel.setVisible(bool(self.content))
        self.hBoxLayout.addLayout(self.textLayout)

        # add widget layout
        if self.orient == Qt.Horizontal:
            self.hBoxLayout.addLayout(self.widgetLayout)
            self.widgetLayout.setSpacing(10)
        else:
            self.textLayout.addLayout(self.widgetLayout)

        # add close button to layout
        self.hBoxLayout.addSpacing(12)
        self.hBoxLayout.addWidget(self.closeButton, 0, Qt.AlignTop | Qt.AlignLeft)

        self.vBoxLayout.setSpacing(0)
        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)

        self.vBoxLayout.addLayout(self.hBoxLayout)
        self._adjustText()

    def __setQss(self):
        self.titleLabel.setObjectName('titleLabel')
        self.contentLabel.setObjectName('contentLabel')
        if isinstance(self.icon, Enum):
            self.setProperty('type', self.icon.value)

        FluentStyleSheet.INFO_BAR.apply(self)

    def __fadeOut(self):
        """ fade out """
        self.opacityAni.setDuration(200)
        self.opacityAni.setStartValue(1)
        self.opacityAni.setEndValue(0)
        self.opacityAni.finished.connect(self.close)
        self.opacityAni.start()

    def _adjustText(self):
        w = 900 if not self.parent() else (self.parent().width() - 50)

        # adjust title
        chars = max(min(w / 10, 120), 30)
        self.titleLabel.setText(TextWrap.wrap(self.title, int(chars), False)[0])

        # adjust content
        chars = max(min(w / 9, 120), 30)
        self.contentLabel.setText(TextWrap.wrap(self.content, int(chars), False)[0])
        self.adjustSize()

    def addWidget(self, widget: QWidget, stretch=0):
        """ add widget to info bar """
        self.vBoxLayout.addWidget(widget, stretch, Qt.AlignHCenter)

    def setCustomBackgroundColor(self, light, dark):
        """ set the custom background color

        Parameters
        ----------
        light, dark: str | Qt.GlobalColor | QColor
            background color in light/dark theme mode
        """
        self.lightBackgroundColor = QColor(light)
        self.darkBackgroundColor = QColor(dark)
        self.update()

    def eventFilter(self, obj, e: QEvent):
        if obj is self.parent():
            if e.type() in [QEvent.Resize, QEvent.WindowStateChange]:
                self._adjustText()
                self.progressBar.setFixedWidth(self.width())

        return super().eventFilter(obj, e)

    def _detachFromInfoBarManager(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.position != InfoBarPosition.NONE:
            manager = InfoBarManager.make(self.position)
            try:
                manager.remove(self)
            except RuntimeError:
                pass

        if self.parent():
            try:
                self.parent().removeEventFilter(self)
            except RuntimeError:
                pass

    def closeEvent(self, e) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.timer.stop()
        self._closed = True
        self._detachFromInfoBarManager()
        self.closedSignal.emit()  #
        _disconnect_thread_receivers(self._thread_receivers)
        self.deleteLater()
        e.ignore()

    def showEvent(self, e):
        self._adjustText()
        super().showEvent(e)

        if self.position != InfoBarPosition.NONE:
            manager = InfoBarManager.make(self.position)
            manager.add(self)

        if self.parent():
            self.parent().installEventFilter(self)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.lightBackgroundColor is None:
            return

        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)

        if isDarkTheme():
            painter.setBrush(self.darkBackgroundColor)
        else:
            painter.setBrush(self.lightBackgroundColor)

        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(rect, 6, 6)

    @pyqtSlot()
    def onThreadStart(self):
        self.stopped = False
        self._saw_end = False
        self.timer.start()

    @pyqtSlot()
    def onThreadExited(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        sender = self.sender()
        if sender is not None and sender is not self.thread_:
            return  #
        #
        #
        if self._saw_end:
            return
        logger.warning('%s \u7ebf\u7a0b\u672a\u53d1\u9001\u7ed3\u675f\u4fe1\u53f7\u5373\u9000\u51fa', type(self.thread_).__name__)
        self.onStopped()

    @pyqtSlot(int)
    def onProgressChange(self, progress: int):
        self.progressBar.setValue(progress)

    @pyqtSlot(bool)
    def onProgressPause(self, paused: bool):
        self.progressBar.setPaused(paused)

    @pyqtSlot()
    def onCloseButtonClicked(self):
        self.closeButton.setEnabled(False)
        if self.thread_ is not None:
            self.contentLabel.setText(self.tr('\u6b63\u5728\u505c\u6b62...'))
            if not self.stopped:
                self.dead_time_start = time.time()
                self.closedSignal.emit()
            self.stopped = True
        else:
            self.close()

    @pyqtSlot()
    def onProcessFinish(self):
        self._saw_end = True
        self.timer.stop()
        self.finished.emit()
        self.close()

    @pyqtSlot()
    def onStopped(self):
        self._saw_end = True
        self.timer.stop()
        self.canceled.emit()
        self.close()

    @pyqtSlot(str)
    def onTitleChange(self, text: str):
        self.titleLabel.setText(text)

    @pyqtSlot(str)
    def onMessageChange(self, text: str):
        self.contentLabel.setText(text)

    @pyqtSlot(int)
    def onMaximumChange(self, value: int):
        self.progressBar.setMaximum(value)

    @pyqtSlot(float)
    def onSetDeadTime(self, value: float):
        self.thread_dead_time = value

    @pyqtSlot()
    def checkProcess(self):
        if self.thread_ is None:
            self.timer.stop()
            return
        if not self.thread_.isRunning():
            self.timer.stop()
            #
            return
        #
        if self.stopped and time.time() - self.dead_time_start > self.thread_dead_time:
            logger.warning(f"{str(self.thread_)} \u7ebf\u7a0b\u5f3a\u5236\u9000\u51fa")
            self.thread_.terminate()
            self.thread_.wait()
            self.onStopped()
            self.timer.stop()


class ProgressBarThread(QThread):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.can_run = True

    progressChanged = pyqtSignal(int)
    titleChanged = pyqtSignal(str)
    messageChanged = pyqtSignal(str)
    progressPaused = pyqtSignal(bool)
    canceled = pyqtSignal()
    hasFinished = pyqtSignal()
    error = pyqtSignal(str, str)
    deadTime = pyqtSignal(float)
    maximumChanged = pyqtSignal(int)

    @pyqtSlot()
    def onStopSignal(self):
        self.can_run = False



























