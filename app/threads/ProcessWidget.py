import sys
import time

from PyQt5.QtWidgets import QFrame, QHBoxLayout
from PyQt5.QtCore import QThread, pyqtSignal, pyqtSlot, QTimer, Qt
from qfluentwidgets import ProgressBar, VBoxLayout, BodyLabel, PrimaryPushButton, IndeterminateProgressBar, \
    MessageBoxBase

from ..utils import logger


class ProcessWidget(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    stop = pyqtSignal()
    #
    canceled = pyqtSignal()
    #
    finished = pyqtSignal()

    def __init__(self, thread: "ProcessThread", parent=None, stoppable=False, hide_on_end=True, backward_animation=True):
        super().__init__(parent)
        #
        self.backward_animation = backward_animation
        self._speed = 0
        self.thread_ = thread
        self.hide_on_end = hide_on_end
        #
        self.vBoxLayout = VBoxLayout(self)
        self.messageFrame = QFrame(self)
        self.hBoxLayout = QHBoxLayout(self.messageFrame)
        self.vBoxLayout.addWidget(self.messageFrame)
        self.stoppable = stoppable

        self.label = BodyLabel(self)
        self.hBoxLayout.addWidget(self.label)
        self.stopButton = PrimaryPushButton(self.tr('\u53d6\u6d88'), self)
        self.hBoxLayout.addWidget(self.stopButton)
        #
        self.stopped = False
        #
        self._saw_end = False
        #
        self.isIndeterminate = True
        if not stoppable:
            self.stopButton.setVisible(False)
            self.stopButton.setEnabled(False)

        self.progressBar = ProgressBar(self)
        self.indeterminateProgressBar = IndeterminateProgressBar(self)
        self.vBoxLayout.addWidget(self.progressBar)
        self.vBoxLayout.addWidget(self.indeterminateProgressBar)
        self.indeterminateProgressBar.setVisible(False)

        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.checkProcess)

        #
        #
        #
        self.thread_dead_time = 5
        #
        self.dead_time_start = 0

        #
        self.stop.connect(self.thread_.onStopSignal)
        thread.progressChanged.connect(self.onSetProgress)
        thread.messageChanged.connect(self.onSetMessage)
        self.stopButton.clicked.connect(self.onCancelButtonClicked)

        self.thread_.hasFinished.connect(self.onFinished)
        self.thread_.canceled.connect(self.onStopped)
        self.thread_.finished.connect(self.onThreadExited) # QThread.finished
        self.thread_.started.connect(self.onThreadStart)
        self.thread_.setIndeterminate.connect(self.onSetIndeterminate)
        self.thread_.deadTime.connect(self.onSetDeadTime)

    def connectMonitorThread(self, thread: "ProcessThread"):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        thread.progressChanged.connect(self.onSetProgress)
        thread.messageChanged.connect(self.onSetMessage)
        thread.setIndeterminate.connect(self.onSetIndeterminate)
        thread.deadTime.connect(self.onSetDeadTime)

    def disconnectMonitorThread(self, thread: "ProcessThread"):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        thread.progressChanged.disconnect(self.onSetProgress)
        thread.messageChanged.disconnect(self.onSetMessage)
        thread.setIndeterminate.disconnect(self.onSetIndeterminate)
        thread.deadTime.disconnect(self.onSetDeadTime)

    @pyqtSlot(bool)
    def onSetIndeterminate(self, value: bool):
        if value:
            self.indeterminateProgressBar.setVisible(True)
            self.progressBar.setVisible(False)
        else:
            self.progressBar.setVisible(True)
            self.indeterminateProgressBar.setVisible(False)

        self.isIndeterminate = value

    @pyqtSlot(float)
    def onSetDeadTime(self, value: float):
        self.thread_dead_time = value

    @pyqtSlot()
    def onFinished(self):
        self._saw_end = True
        if self.hide_on_end:
            self.onHide()
        self.finished.emit()

    @pyqtSlot()
    def onThreadStart(self):
        self.stopped = False
        self._saw_end = False #
        self.timer.start()

    @pyqtSlot()
    def onThreadExited(self):
        self.timer.stop()
        if self._saw_end:
            return
        logger.warning('%s \u7ebf\u7a0b\u672a\u53d1\u9001\u7ed3\u675f\u4fe1\u53f7\u5373\u9000\u51fa', type(self.thread_).__name__)
        self.onStopped()

    @pyqtSlot()
    def onStopped(self):
        self._saw_end = True
        if self.hide_on_end:
            self.onHide()
        if self.stoppable:
            self.stopButton.setEnabled(True)
        self.canceled.emit()

    @pyqtSlot()
    def onHide(self):
        self.setVisible(False)

    @pyqtSlot()
    def onCancelButtonClicked(self):
        self.stopButton.setEnabled(False)
        self.label.setText(self.tr('\u5b50\u7ebf\u7a0b\u6b63\u5728\u9000\u51fa'))
        if not self.stopped:
            self.dead_time_start = time.time()
            self.stop.emit()
            #
            #
            #
            self._speed = self.progressBar.value() / self.thread_dead_time if not self.isIndeterminate else 0
        self.stopped = True

    @pyqtSlot()
    def checkProcess(self):
        if not self.thread_.isRunning():
            #
            self.timer.stop()
            return
        #
        if self.stopped:
            if self.thread_.isRunning() and time.time() - self.dead_time_start > self.thread_dead_time:
                logger.warning(f"{str(self.thread_)} \u7ebf\u7a0b\u5f3a\u5236\u9000\u51fa")
                self.thread_.terminate()
                self.thread_.wait()
                self.onStopped()
                self.timer.stop()
            #
            elif not self.isIndeterminate and self.backward_animation:
                new_value = self.progressBar.value() - self._speed / 2
                self.progressBar.setValue(int(new_value))

    @pyqtSlot(int)
    def onSetProgress(self, value: int):
        self.progressBar.setValue(value)

    @pyqtSlot(str)
    def onSetMessage(self, message: str):
        self.label.setText(message)


class ProcessThread(QThread):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.can_run = True

    progressChanged = pyqtSignal(int)
    messageChanged = pyqtSignal(str)
    canceled = pyqtSignal()
    hasFinished = pyqtSignal()
    setIndeterminate = pyqtSignal(bool)
    error = pyqtSignal(str, str)
    deadTime = pyqtSignal(float)

    @pyqtSlot()
    def onStopSignal(self):
        self.can_run = False


class ProcessDialog(MessageBoxBase):
    def __init__(self, thread: "ProcessThread", parent=None, stoppable=False):
        super().__init__(parent)
        widget = ProcessWidget(thread, self, stoppable, False)
        self.viewLayout.addWidget(widget)
        self.buttonGroup.setVisible(False)

        thread.hasFinished.connect(self.onThreadFinished)
        thread.canceled.connect(self.onThreadCanceled)
        thread.finished.connect(self.onThreadFinished)
        #
        widget.canceled.connect(self.onThreadCanceled)

    @pyqtSlot()
    def onThreadCanceled(self):
        self.reject()
        self.rejected.emit()

    @pyqtSlot()
    def onThreadFinished(self):
        self.accept()
        self.accepted.emit()






























