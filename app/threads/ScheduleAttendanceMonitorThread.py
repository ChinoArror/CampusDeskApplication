#
#
#
#
#
#
#
import time

from PyQt5.QtCore import pyqtSignal, pyqtSlot

from app.threads.ScheduleAttendanceThread import ScheduleAttendanceThread
from app.threads.ProcessWidget import ProcessThread, ProcessWidget


class ScheduleAttendanceMonitorThread(ProcessThread):
    #
    result = pyqtSignal(list, list)

    def __init__(self, thread: ScheduleAttendanceThread, widget: ProcessWidget, parent=None, hint_time=3.5):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.monitor_thread = thread
        #
        self.water_page_finished = False
        #
        self.start_time = None
        #
        self.monitor_succeeded = False
        #
        self.hint_time = hint_time

        #
        self.monitor_thread.water_page_finished.connect(self.onWaterPageFinished)
        self.monitor_thread.hasFinished.connect(self.onMonitorThreadSuccess)
        widget.canceled.connect(self.onMonitorThreadFinished)

    def run(self):
        self.can_run = True
        self.water_page_finished = False
        self.start_time = None
        self.monitor_succeeded = False

        while self.can_run:
            if self.water_page_finished and self.start_time is not None:
                if time.time() - self.start_time > self.hint_time:
                    self.messageChanged.emit(self.tr('\u67e5\u8be2\u65f6\u95f4\u6709\u70b9\u957f...\u60a8\u53ef\u4ee5\u70b9\u51fb\u53d6\u6d88\uff0c\u53ea\u67e5\u8be2\u662f\u5426\u5df2\u6253\u5361'))
                    #
                    self.deadTime.emit(2)

            time.sleep(0.5)

    @pyqtSlot()
    def onWaterPageFinished(self):
        self.water_page_finished = True
        self.start_time = time.time()

    @pyqtSlot()
    def onMonitorThreadSuccess(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.can_run = False
        self.monitor_succeeded = True

    @pyqtSlot()
    def onMonitorThreadFinished(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.monitor_succeeded:
            #
            if self.monitor_thread.records or self.monitor_thread.water_page:
                self.result.emit(self.monitor_thread.records, self.monitor_thread.water_page)
        self.can_run = False
