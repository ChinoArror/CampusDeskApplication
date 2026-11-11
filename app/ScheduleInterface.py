import datetime
import os.path
import pytz

from icalendar import Calendar, Alarm

from PyQt5.QtCore import pyqtSlot, QPoint
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QAbstractItemView, QFrame, QHBoxLayout, QHeaderView
from icalendar.cal import Event
from qfluentwidgets import ScrollArea, TableWidget, ComboBox, \
    PushButton, InfoBarPosition, InfoBar, MessageBox, PrimaryPushButton, TransparentPushButton, RoundMenu, Action, \
    StateToolTip
from qfluentwidgets import FluentIcon as FIF

from .components.ScheduleTable import ScheduleTableWidget
from .sub_interfaces.ChangeTermDialog import ChangeTermDialog
from .sub_interfaces.ExportCalendarDialog import ExportCalendarDialog
from .sub_interfaces.LessonConflictDialog import LessonConflictDialog
from .sub_interfaces.LessonDetailDialog import LessonDetailDialog
from .sub_interfaces.TermStartTimeDialog import TermStartTimeDialog
from .threads.ExamScheduleThread import ExamScheduleThread
from .threads.GraduateScheduleThread import GraduateScheduleThread
from .threads.HolidayThread import HolidayThread
from .threads.ProcessWidget import ProcessWidget
from .threads.ScheduleAttendanceMonitorThread import ScheduleAttendanceMonitorThread
from .threads.ScheduleAttendanceThread import ScheduleAttendanceThread
from .threads.ScheduleThread import ScheduleThread
from .utils import StyleSheet, accounts
from .utils.cache import cacheManager
from .utils.migrate_data import account_data_directory
from attendance.attendance import AttendanceWaterRecord, AttendanceFlow, WaterType, FlowRecordType
from schedule import getAttendanceEndTime, getAttendanceStartTime, getClassStartTime, getClassEndTime
from schedule.schedule_database import CourseInstance, CourseStatus, Exam
from schedule.schedule_service import ScheduleService
from schedule.xjtu_time import isSummerTime


class ScheduleInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, parent=None):
        super().__init__(parent)

        self.view = QWidget(self)
        self.setObjectName("ScheduleInterface")

        self.view.setObjectName("view")

        self._onlyNotice = None
        self.DAYS = [
            self.tr('\u5468\u4e00'),
            self.tr('\u5468\u4e8c'),
            self.tr('\u5468\u4e09'),
            self.tr('\u5468\u56db'),
            self.tr('\u5468\u4e94'),
            self.tr('\u5468\u516d'),
            self.tr('\u5468\u65e5')
        ]

        self.schedule_service = ScheduleService(os.path.join(account_data_directory(accounts.current), "schedule.db")) \
            if accounts.current else None

        accounts.currentAccountChanged.connect(self.onCurrentAccountChanged)

        self.vBoxLayout = QVBoxLayout(self.view)
        self.schedule_thread = ScheduleThread()
        self.schedule_thread.schedule.connect(self.onReceiveSchedule)
        self.schedule_thread.exam.connect(self.onReceiveExam)
        self.schedule_attendance_thread = ScheduleAttendanceThread()
        self.schedule_exam_thread = ExamScheduleThread()
        self.process_widget_ehall = ProcessWidget(self.schedule_thread,
                                                  stoppable=True)
        self.process_widget_ehall.setVisible(False)
        self.schedule_thread.error.connect(self.onThreadError)
        self.schedule_thread.finished.connect(self.unlock)

        self.graduate_schedule_thread = GraduateScheduleThread()
        self.graduate_schedule_thread.schedule.connect(self.onReceiveSchedule)
        self.process_widget_graduate_schedule = ProcessWidget(self.graduate_schedule_thread, stoppable=True)
        self.process_widget_graduate_schedule.setVisible(False)
        self.graduate_schedule_thread.error.connect(self.onThreadError)
        self.graduate_schedule_thread.finished.connect(self.unlock)

        self.process_widget_attendance = ProcessWidget(
            self.schedule_attendance_thread, stoppable=True, backward_animation=False)
        self.process_widget_attendance.setVisible(False)
        self.schedule_attendance_thread.result.connect(
            self.onReceiveAttendance)
        self.schedule_attendance_thread.error.connect(self.onThreadError)
        self.schedule_attendance_thread.finished.connect(self.unlock)

        self.process_widget_exam = ProcessWidget(self.schedule_exam_thread, stoppable=True)
        self.process_widget_exam.setVisible(False)
        self.schedule_exam_thread.error.connect(self.onThreadError)
        self.schedule_exam_thread.finished.connect(self.unlock)
        self.schedule_exam_thread.exam.connect(self.onReceiveExam)

        #
        self.schedule_attendance_monitor_thread = ScheduleAttendanceMonitorThread(
            self.schedule_attendance_thread, self.process_widget_attendance)
        self.process_widget_attendance.connectMonitorThread(
            self.schedule_attendance_monitor_thread)
        self.schedule_attendance_monitor_thread.result.connect(
            self.onReceiveAttendance)

        self.holiday_thread = HolidayThread()
        self.holiday_thread.result.connect(self.onReceiveHoliday)
        self.holiday_thread.error.connect(self.onHolidayError)

        self.commandFrame = QFrame(self)
        self.frameLayout = QHBoxLayout(self.commandFrame)

        self.termButton = TransparentPushButton(self)
        self.termButton.setMaximumWidth(150)
        self.termButton.clicked.connect(self.onChangeTermClicked)

        self.getTableButton = PushButton(self.tr('\u83b7\u53d6\u8bfe\u8868'), parent=self)
        self.getTablePrimaryButton = PrimaryPushButton(self.tr('\u83b7\u53d6\u8bfe\u8868'),
                                                       parent=self)
        self.getTablePrimaryButton.clicked.connect(self.onGetTableClicked)
        self.getTableButton.clicked.connect(self.onGetTableClicked)

        self.getWeekAttendanceButton = PushButton(self.tr('\u83b7\u53d6\u672c\u5468\u8003\u52e4'),
                                                  parent=self)
        self.getWeekAttendanceButton.clicked.connect(
            self.onGetWeekAttendanceClicked)
        self.getWeekAttendancePrimaryButton = PrimaryPushButton(
            self.tr('\u83b7\u53d6\u672c\u5468\u8003\u52e4'), parent=self)
        self.getWeekAttendancePrimaryButton.clicked.connect(
            self.onGetWeekAttendanceClicked)

        #
        self.moreButton = TransparentPushButton('\u66f4\u591a...', parent=self)
        self.moreButton.setFixedWidth(100)
        self.moreButton.clicked.connect(lambda: self.createMoreMenu(
            self.moreButton.mapToGlobal(QPoint(0, self.moreButton.height()))))

        self.lastWeekButton = PushButton('<', parent=self)
        self.lastWeekButton.setFixedWidth(45)
        self.weekComboBox = ComboBox(self)
        self.weekComboBox.addItems([str(i) for i in range(1, self.getWeekLength() + 1)])
        self.weekComboBox.currentIndexChanged.connect(self.onWeekChanged)
        self.weekComboBox.setMaximumWidth(70)
        self.nextWeekButton = PushButton('>', parent=self)
        self.nextWeekButton.setFixedWidth(45)
        self.nextWeekButton.clicked.connect(self.onNextWeekClicked)
        self.lastWeekButton.clicked.connect(self.onLastWeekClicked)

        self.frameLayout.addWidget(self.termButton)
        self.frameLayout.addWidget(self.getTableButton)
        self.frameLayout.addWidget(self.getTablePrimaryButton)
        self.frameLayout.addWidget(self.lastWeekButton)
        self.frameLayout.addWidget(self.weekComboBox)
        self.frameLayout.addWidget(self.nextWeekButton)
        self.frameLayout.addWidget(self.getWeekAttendanceButton)
        self.frameLayout.addWidget(self.getWeekAttendancePrimaryButton)
        self.frameLayout.addWidget(self.moreButton)

        #
        self.moreMenu = RoundMenu(parent=self)
        #
        self.getExamAction = Action(FIF.BOOK_SHELF, self.tr('\u83b7\u53d6\u8003\u8bd5\u4fe1\u606f'))
        self.moreMenu.addAction(self.getExamAction)
        self.getExamAction.triggered.connect(self.onGetExamClicked)
        #
        self.changeTermAction = Action(FIF.EDIT, self.tr('\u4fee\u6539\u5b66\u671f...'))
        self.moreMenu.addAction(self.changeTermAction)
        self.changeTermAction.triggered.connect(self.onChangeTermClicked)
        #
        self.exportAction = Action(FIF.SHARE, self.tr('\u5bfc\u51fa ics...'))
        self.moreMenu.addAction(self.exportAction)
        self.exportAction.triggered.connect(self.onExportClicked)
        #
        self.changeTermStartAction = Action(FIF.DATE_TIME, self.tr('\u4fee\u6539\u5b66\u671f\u5f00\u59cb\u65e5\u671f...'))
        self.moreMenu.addAction(self.changeTermStartAction)
        self.changeTermStartAction.triggered.connect(self.onChangeTermStartClicked)
        #
        self.clearAction = Action(FIF.CLOSE, self.tr('\u6e05\u7a7a\u8bfe\u7a0b...'))
        self.moreMenu.addAction(self.clearAction)
        self.clearAction.triggered.connect(self.onClearClicked)

        self.stateToolTip = None
        self._export_path = None

        self.table_widget = TableWidget(self)
        self.table_widget.setColumnCount(7)
        self.table_widget.setHorizontalHeaderLabels(self.DAYS)
        self.table_widget.setRowCount(13)
        self.table_widget.setVerticalHeaderLabels([
            self.tr('\u4e00'),
            self.tr('\u4e8c'),
            self.tr('\u4e09'),
            self.tr('\u56db'),
            self.tr('\u5348\u4f11'),
            self.tr('\u4e94'),
            self.tr('\u516d'),
            self.tr('\u4e03'),
            self.tr('\u516b'),
            self.tr('\u665a\u4f11'),
            self.tr('\u4e5d'),
            self.tr('\u5341'),
            self.tr('\u5341\u4e00')
        ])
        self.table_widget.setSpan(4, 0, 1, 7)
        self.table_widget.setSpan(9, 0, 1, 7)
        self.table_widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_widget.setSelectionMode(QAbstractItemView.NoSelection)
        for day in range(7):
            self.table_widget.setSpan(0, day, 2, 1)
            self.table_widget.setSpan(2, day, 2, 1)
            self.table_widget.setSpan(5, day, 2, 1)
            self.table_widget.setSpan(7, day, 2, 1)
            self.table_widget.setSpan(10, day, 2, 1)
        self.table_widget.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)
        self.table_widget.horizontalHeader().setMinimumSectionSize(50)

        #
        self.table_widget.entered.disconnect()
        self.table_widget.leaveEvent = lambda _: None

        self.table_widget.cellClicked.connect(self.onCellClicked)

        self.detailDialog = None

        self.vBoxLayout.addWidget(self.commandFrame)
        self.vBoxLayout.addWidget(self.process_widget_ehall)
        self.vBoxLayout.addWidget(self.process_widget_attendance)
        self.vBoxLayout.addWidget(self.process_widget_exam)
        self.vBoxLayout.addWidget(self.process_widget_graduate_schedule)
        self.vBoxLayout.addWidget(self.table_widget)

        #
        if accounts.current is not None:
            if self.schedule_service.getStartOfTerm() is not None:
                self.loadSchedule()
                self.setTablePrimary(False)
                self.setAttendancePrimary(True)
                #
                self.schedule_exam_thread.term_number = self.schedule_service.getCurrentTerm()
            else:
                #
                self.getExamAction.setEnabled(False)
                self.changeTermStartAction.setEnabled(False)
                term = self.schedule_service.getCurrentTerm()
                if term is not None:
                    self.termButton.setText(
                        self.schedule_service.getCurrentTerm())
                    self.schedule_exam_thread.term_number = term

                self.setTablePrimary(True)
                self.setAttendancePrimary(False)
            #
            if accounts.current.type == accounts.current.POSTGRADUATE:
                self.getExamAction.setEnabled(False)
        else:
            self.termButton.setText(self.tr('\u672a\u767b\u5f55'))
            self.setTablePrimary(False)
            self.setAttendancePrimary(False)

        StyleSheet.SCHEDULE_INTERFACE.apply(self)

        self.setWidget(self.view)
        self.setWidgetResizable(True)

    def setTablePrimary(self, primary: bool):
        self.getTablePrimaryButton.setVisible(primary)
        self.getTableButton.setVisible(not primary)

    def setAttendancePrimary(self, primary: bool):
        self.getWeekAttendancePrimaryButton.setVisible(primary)
        self.getWeekAttendanceButton.setVisible(not primary)

    def setTableEnabled(self, enabled: bool):
        self.getTableButton.setEnabled(enabled)
        self.getTablePrimaryButton.setEnabled(enabled)

    def setAttendanceEnabled(self, enabled: bool):
        self.getWeekAttendanceButton.setEnabled(enabled)
        self.getWeekAttendancePrimaryButton.setEnabled(enabled)

    def createMoreMenu(self, position):
        self.moreMenu.exec(position, ani=True)

    @property
    def week(self):
        return self.weekComboBox.currentIndex() + 1

    def getWeekLength(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        if self.schedule_service is None:
            return 22
        term = self.schedule_service.getCurrentTerm()
        if term is None:
            return 22
        #
        if term.endswith("-3"):
            return 8
        return 22

    def getCurrentWeek(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        start = self.schedule_service.getStartOfTerm()
        current = datetime.date.today()
        if start is None or start > current or (current -
                                                start).days // 7 >= self.getWeekLength():
            return 1
        return min((current - start).days // 7 + 1, self.getWeekLength())

    @pyqtSlot(int)
    def onWeekChanged(self, week: int):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.schedule_service is not None:
            self.loadSchedule(week + 1)
        else:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)

    @pyqtSlot()
    def onNextWeekClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        current = self.weekComboBox.currentIndex()
        if current < self.getWeekLength() + 1:
            self.weekComboBox.setCurrentIndex(current + 1)

    @pyqtSlot()
    def onLastWeekClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        current = self.weekComboBox.currentIndex()
        if current > 0:
            self.weekComboBox.setCurrentIndex(current - 1)

    @pyqtSlot(CourseInstance)
    def onLessonDetailClicked(self, course):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return
        start = self.schedule_service.getStartOfTerm()
        if start is None:
            self.error("", self.tr('\u8bf7\u5148\u83b7\u53d6\u8bfe\u8868'), parent=self)
            return
        #
        course = CourseInstance.get_by_id(course.id)
        self.detailDialog = LessonDetailDialog(course, start, self, self)
        self.detailDialog.rejected.connect(self.onCourseInfoFinished)
        self.detailDialog.exec()

    @pyqtSlot(Exam)
    def onExamDetailClicked(self, exam):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return
        start = self.schedule_service.getStartOfTerm()
        if start is None:
            self.error("", self.tr('\u8bf7\u5148\u83b7\u53d6\u8bfe\u8868'), parent=self)
            return
        #
        exam = Exam.get_by_id(exam.id)
        self.detailDialog = LessonDetailDialog(exam, start, self, self)
        self.detailDialog.rejected.connect(self.onCourseInfoFinished)
        self.detailDialog.exec()

    @pyqtSlot(int, int)
    def onCellClicked(self, row, column):
        if self.schedule_service is None:
            return

        cell_widget = self.table_widget.cellWidget(row, column)
        #
        if row == 4 or row == 9 or row == 12:
            return
        if cell_widget is not None:
            return
        else:
            if row < 4:
                #
                if row % 2 == 0:
                    start_time = row + 1
                else:
                    start_time = row
            elif row < 9:
                if row % 2 == 1:
                    start_time = row
                else:
                    start_time = row - 1
            else:
                #
                start_time = 9
            start_date = self.schedule_service.getStartOfTerm()
            self.detailDialog = LessonDetailDialog(self.week, column + 1,
                                                   start_time, start_time + 1,
                                                   start_date, self, self)
            self.detailDialog.rejected.connect(self.onCourseInfoFinished)
            self.detailDialog.exec()

    @pyqtSlot()
    def onCourseInfoFinished(self):
        if self.detailDialog.modified:
            #
            #
            if self.weekComboBox.currentIndex() != self.getWeekLength() - 1:
                self.weekComboBox.setCurrentIndex(
                    self.weekComboBox.currentIndex() + 1)
                self.weekComboBox.setCurrentIndex(
                    self.weekComboBox.currentIndex() - 1)
            else:
                #
                self.weekComboBox.setCurrentIndex(
                    self.weekComboBox.currentIndex() - 1)
                self.weekComboBox.setCurrentIndex(
                    self.weekComboBox.currentIndex() + 1)

    def getSameCourseInOtherWeek(self, course):
        if self.schedule_service is None:
            return None
        else:
            return self.schedule_service.getSameCourseInOtherWeek(course)

    @pyqtSlot()
    def lock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.getTableButton.setEnabled(False)
        self.getWeekAttendanceButton.setEnabled(False)
        self.getTablePrimaryButton.setEnabled(False)
        self.getWeekAttendancePrimaryButton.setEnabled(False)
        self.lastWeekButton.setEnabled(False)
        self.nextWeekButton.setEnabled(False)
        self.weekComboBox.setEnabled(False)

        self.getExamAction.setEnabled(False)
        self.changeTermAction.setEnabled(False)
        self.exportAction.setEnabled(False)
        self.clearAction.setEnabled(False)

    @pyqtSlot()
    def unlock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.getTableButton.setEnabled(True)
        self.getWeekAttendanceButton.setEnabled(True)
        self.getTablePrimaryButton.setEnabled(True)
        self.getWeekAttendancePrimaryButton.setEnabled(True)
        if self.week > 1:
            self.lastWeekButton.setEnabled(True)
        if self.week < self.getWeekLength():
            self.nextWeekButton.setEnabled(True)
        self.weekComboBox.setEnabled(True)
        self.process_widget_attendance.setVisible(False)
        self.process_widget_ehall.setVisible(False)

        self.getExamAction.setEnabled(True)
        self.changeTermAction.setEnabled(True)
        self.exportAction.setEnabled(True)
        self.clearAction.setEnabled(True)

    def success(self,
                title,
                msg,
                duration=2000,
                position=InfoBarPosition.TOP_RIGHT,
                parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.success(title,
                                               msg,
                                               duration=duration,
                                               position=position,
                                               parent=parent)
        else:
            self._onlyNotice = InfoBar.success(
                title,
                msg,
                duration=-1,
                position=InfoBarPosition.TOP_RIGHT,
                parent=parent,
                isClosable=True)

    def error(self,
              title,
              msg,
              duration=2000,
              position=InfoBarPosition.TOP_RIGHT,
              parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.error(title,
                                             msg,
                                             duration=duration,
                                             position=position,
                                             parent=parent)
        else:
            self._onlyNotice = InfoBar.error(
                title,
                msg,
                duration=-1,
                position=InfoBarPosition.TOP_RIGHT,
                parent=parent,
                isClosable=True)

    def warning(self,
                title,
                msg,
                duration=2000,
                position=InfoBarPosition.TOP_RIGHT,
                parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.warning(title,
                                               msg,
                                               duration=duration,
                                               position=position,
                                               parent=parent)
        else:
            self._onlyNotice = InfoBar.warning(
                title,
                msg,
                duration=-1,
                position=InfoBarPosition.TOP_RIGHT,
                parent=parent,
                isClosable=True)

    @pyqtSlot(str)
    def onThreadSuccess(self, msg):
        self.success(self.tr('\u6210\u529f'),
                     msg,
                     duration=2000,
                     position=InfoBarPosition.TOP_RIGHT,
                     parent=self)

    @pyqtSlot(str, str)
    def onThreadError(self, title, msg):
        self.error(title,
                   msg,
                   duration=3000,
                   position=InfoBarPosition.TOP_RIGHT,
                   parent=self)

    def loadSchedule(self, week=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if week is None:
            week = self.getCurrentWeek()
        #
        if self.weekComboBox.currentIndex() != week - 1:
            self.weekComboBox.setCurrentIndex(week - 1)

        self.termButton.setText(self.schedule_service.getCurrentTerm())

        #
        if week == 1:
            self.lastWeekButton.setEnabled(False)
        else:
            self.lastWeekButton.setEnabled(True)
        if week == self.getWeekLength():
            self.nextWeekButton.setEnabled(False)
        else:
            self.nextWeekButton.setEnabled(True)

        #
        self.table_widget.setHorizontalHeaderLabels(self.DAYS)

        #
        start_date = self.schedule_service.getStartOfTerm()
        if start_date is not None:
            self.table_widget.setHorizontalHeaderLabels([
                (start_date +
                 datetime.timedelta(days=(week - 1) * 7 + i)).strftime("%m.%d")
                + "\t" + self.DAYS[i] for i in range(7)
            ])
            today = datetime.date.today()
            if start_date + datetime.timedelta(days=(
                    week - 1) * 7) <= today < start_date + datetime.timedelta(
                        days=week * 7):
                item = self.table_widget.horizontalHeaderItem(today.weekday())
                item.setText('\u4eca\u5929\t' + item.text())

        schedule = self.schedule_service.getCourseInWeek(week)

        for i in range(13):
            for j in range(7):
                widget = self.table_widget.cellWidget(i, j)
                if widget is not None:
                    widget.clicked.disconnect()
                self.table_widget.removeCellWidget(i, j)

        self.table_widget.clearSpans()
        for course in schedule:
            widget = ScheduleTableWidget(course)
            widget.clicked.connect(self.onLessonDetailClicked)
            #
            if course.start_time <= 4:
                self.table_widget.setCellWidget(course.start_time - 1,
                                                course.day_of_week - 1, widget)
                self.table_widget.setSpan(
                    course.start_time - 1, course.day_of_week - 1,
                    course.end_time - course.start_time + 1, 1)
            #
            elif course.start_time <= 8:
                self.table_widget.setCellWidget(course.start_time,
                                                course.day_of_week - 1, widget)
                self.table_widget.setSpan(
                    course.start_time, course.day_of_week - 1,
                    course.end_time - course.start_time + 1, 1)
            #
            else:
                self.table_widget.setCellWidget(course.start_time + 1,
                                                course.day_of_week - 1, widget)
                self.table_widget.setSpan(
                    course.start_time + 1, course.day_of_week - 1,
                    course.end_time - course.start_time + 1, 1)

        exams = self.schedule_service.getExamInWeek(week)

        for exam in exams:
            widget = ScheduleTableWidget(exam)
            widget.clicked.connect(self.onExamDetailClicked)
            #
            if exam.start_time <= 4:
                self.table_widget.setCellWidget(exam.start_time - 1,
                                                exam.day_of_week - 1, widget)
                self.table_widget.setSpan(
                    exam.start_time - 1, exam.day_of_week - 1,
                    exam.end_time - exam.start_time + 1, 1)
            #
            elif exam.start_time <= 8:
                self.table_widget.setCellWidget(exam.start_time,
                                                exam.day_of_week - 1, widget)
                self.table_widget.setSpan(
                    exam.start_time, exam.day_of_week - 1,
                    exam.end_time - exam.start_time + 1, 1)
            #
            else:
                self.table_widget.setCellWidget(exam.start_time + 1,
                                                exam.day_of_week - 1, widget)
                self.table_widget.setSpan(
                    exam.start_time + 1, exam.day_of_week - 1,
                    exam.end_time - exam.start_time + 1, 1)

        if schedule or exams:
            self.table_widget.adjustSize()

        #
        if self.schedule_service.getCourseInTerm():
            self.setTablePrimary(False)
            self.setAttendancePrimary(True)
        else:
            self.setTablePrimary(True)
            self.setAttendancePrimary(False)

    @pyqtSlot()
    def onGetTableClicked(self):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return

        term_number = self.schedule_service.getCurrentTerm()
        self.schedule_thread.term_number = term_number
        self.graduate_schedule_thread.term_number = term_number
        if not self.schedule_service.getCourseInTerm(term_number):
            self.lock()
            if accounts.current.type == accounts.current.UNDERGRADUATE:
                self.process_widget_ehall.setVisible(True)
                self.schedule_thread.start()
            else:
                self.process_widget_graduate_schedule.setVisible(True)
                self.graduate_schedule_thread.start()
        else:
            w = MessageBox(self.tr('\u83b7\u53d6\u8bfe\u8868'),
                           self.tr('\u83b7\u53d6\u8bfe\u8868\u540e\uff0c\u6240\u6709\u975e\u624b\u52a8\u6dfb\u52a0\u7684\u8bfe\u7a0b\u53ca\u5176\u8003\u52e4\u72b6\u6001\u5c06\u4f1a\u6e05\u7a7a\uff0c\u662f\u5426\u7ee7\u7eed\uff1f'), self)
            w.yesButton.setText(self.tr('\u786e\u5b9a'))
            w.cancelButton.setText(self.tr('\u53d6\u6d88'))
            if w.exec():
                self.lock()
                if accounts.current.type == accounts.current.UNDERGRADUATE:
                    self.process_widget_ehall.setVisible(True)
                    self.schedule_thread.start()
                else:
                    self.process_widget_graduate_schedule.setVisible(True)
                    self.graduate_schedule_thread.start()

    @pyqtSlot()
    def onGetWeekAttendanceClicked(self):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return

        start = self.schedule_service.getStartOfTerm()
        if start is None:
            self.error("", self.tr('\u8bf7\u5148\u83b7\u53d6\u8bfe\u8868'), parent=self)
            return

        start_date = start + datetime.timedelta(days=(self.week - 1) * 7)
        if start_date > datetime.date.today():
            self.error("", self.tr('\u65e0\u6cd5\u83b7\u53d6\u672a\u6765\u7684\u8003\u52e4\u8bb0\u5f55'), parent=self)
            return
        end_date = start + datetime.timedelta(days=self.week * 7 - 1)
        if end_date > datetime.date.today():
            end_date = datetime.date.today()

        self.schedule_attendance_thread.start_date = start_date
        self.schedule_attendance_thread.end_date = end_date
        self.lock()
        self.process_widget_attendance.setVisible(True)
        self.schedule_attendance_thread.start()
        self.schedule_attendance_monitor_thread.start()

    @pyqtSlot()
    def onGetExamClicked(self):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return
        if not self.schedule_service.getCurrentTerm():
            self.error(self.tr('\u672a\u83b7\u53d6\u8bfe\u8868'), self.tr('\u8bf7\u5148\u83b7\u53d6\u8bfe\u8868'), parent=self)
            return
        if self.schedule_service.getStartOfTerm() is None:
            self.error(self.tr('\u672a\u8bbe\u7f6e\u5b66\u671f\u5f00\u59cb\u65e5\u671f'),
                       self.tr('\u8003\u8bd5\u9700\u8981\u6309\u5b66\u671f\u5f00\u59cb\u65e5\u671f\u6362\u7b97\u5230\u8bfe\u8868\u5468\u6b21\uff0c\u8bf7\u5148\u83b7\u53d6\u8bfe\u8868\u6216\u8bbe\u7f6e\u5b66\u671f\u5f00\u59cb\u65e5\u671f'),
                       parent=self)
            return

        self.process_widget_exam.setVisible(True)
        self.lock()
        self.schedule_exam_thread.start()

    @pyqtSlot()
    def onChangeTermClicked(self):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return

        w = ChangeTermDialog(self)
        if w.exec():
            self.schedule_service.setCurrentTerm(w.term_number)
            self.schedule_exam_thread.term_number = w.term_number

            #
            if self.schedule_service.getStartOfTerm() is not None:
                self.getExamAction.setEnabled(True)
                self.changeTermStartAction.setEnabled(True)
            else:
                self.getExamAction.setEnabled(False)
                self.changeTermStartAction.setEnabled(False)

            #
            self.weekComboBox.clear()
            self.weekComboBox.addItems([str(i) for i in range(1, self.getWeekLength() + 1)])
            self.loadSchedule()

    @pyqtSlot()
    def onChangeTermStartClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return

        date = self.schedule_service.getStartOfTerm()
        if date is None:
            date = self.guessTermStartDate(self.schedule_service.getCurrentTerm())
            print(date)
        w = TermStartTimeDialog(date, self)
        if w.exec():
            self.schedule_service.setTermInfo(self.schedule_service.getCurrentTerm(), w.date.isoformat())
            self.loadSchedule()

    @staticmethod
    def guessTermStartDate(term_number):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        def get_nearest_monday(date: datetime.date):
            "Legacy implementation reference. See SOURCE_GUIDE.md."
            last_monday = date
            last_delta = 0
            while last_monday.weekday() != 0:
                last_monday -= datetime.timedelta(days=1)
                last_delta += 1
            next_monday = date
            next_delta = 0
            while next_monday.weekday() != 0:
                next_monday += datetime.timedelta(days=1)
                next_delta += 1
            return last_monday if last_delta <= next_delta else next_monday

        start_year, end_year, semester = term_number.split("-")
        start_year = int(start_year)
        end_year = int(end_year)
        semester = int(semester)
        if semester == 1:
            #
            date = datetime.date(start_year, 9, 1)
            #
            while date.weekday() != 0:
                date += datetime.timedelta(days=1)
            return date
        elif semester == 2:
            #
            date = datetime.date(end_year, 3, 1)
            return get_nearest_monday(date)
        elif semester == 3:
            #
            date = datetime.date(year=end_year, month=7, day=1)
            return get_nearest_monday(date)
        else:
            #
            return datetime.date(year=start_year, month=1, day=1)

    @pyqtSlot()
    def onClearClicked(self):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return

        w = MessageBox(self.tr('\u6e05\u7a7a\u8bfe\u7a0b'), self.tr('\u662f\u5426\u6e05\u7a7a\u672c\u5b66\u671f\u6240\u6709\u7684\u8bfe\u7a0b\u53ca\u5176\u8003\u52e4\u8bb0\u5f55\uff1f'), self)
        w.yesButton.setText(self.tr('\u786e\u5b9a'))
        w.cancelButton.setText(self.tr('\u53d6\u6d88'))
        if w.exec():
            self.schedule_service.clearAllCourses()
            self.setTablePrimary(True)
            self.setAttendancePrimary(False)
            self.loadSchedule()

    @pyqtSlot()
    def onExportClicked(self):
        if self.schedule_service is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            return

        w = ExportCalendarDialog(self)
        if w.exec():
            if os.path.exists(os.path.dirname(
                    w.result_path)) and not os.path.isdir(w.result_path):
                self.exportICS(w.result_path, w.ignore_holiday, w.set_alarm)
            else:
                self.error("", self.tr('\u5bfc\u51fa\u4f4d\u7f6e\u4e0d\u5b58\u5728'), parent=self)

    def exportICS(self, path, ignore_holiday=True, set_alarm=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._export_path = path
        if ignore_holiday:
            ignore_data = cacheManager.read_expire_json(
                "ignore_holiday.json", 7)
            if ignore_data is not None:
                for i in range(len(ignore_data)):
                    ignore_data[i] = datetime.datetime.strptime(
                        ignore_data[i], "%Y-%m-%d").date()
            else:
                self.stateToolTip = StateToolTip(self.tr('\u6b63\u5728\u83b7\u53d6\u8282\u5047\u65e5\u4fe1\u606f...'),
                                                 self.tr('\u8bf7\u7a0d\u7b49...'), self)
                self.stateToolTip.move(self.stateToolTip.getSuitablePos())
                self.stateToolTip.show()
                self.holiday_thread.start()
                return

        else:
            ignore_data = []

        self.export(path, ignore_data, set_alarm)

    @pyqtSlot(str, str)
    def onHolidayError(self, title, msg):
        if self.stateToolTip is not None:
            self.stateToolTip.setState(False)
            self.stateToolTip.setContent(msg)
            self.stateToolTip = None

    @pyqtSlot(list)
    def onReceiveHoliday(self, data: list):
        if self.stateToolTip is not None:
            self.stateToolTip.setState(True)
            self.stateToolTip.setContent(self.tr('\u83b7\u53d6\u8282\u5047\u65e5\u6210\u529f'))
            self.stateToolTip = None

        write_data = []
        for one_date in data:
            write_data.append(one_date.strftime("%Y-%m-%d"))
        cacheManager.write_expire_json("ignore_holiday.json", write_data, True)
        self.export(self._export_path, data)

    def export(self, path, ignore_holidays: list[datetime.date], set_alarm: bool = True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        LOCAL_TIMEZONE = pytz.timezone("Asia/Shanghai")  #
        term_start = self.schedule_service.getStartOfTerm()
        if term_start is None:
            raise ValueError('\u5b66\u671f\u5f00\u59cb\u65f6\u95f4\u4e3a\u7a7a')

        cal = Calendar()

        for course in self.schedule_service.getCourseInTerm():

            term_start_time = datetime.datetime(term_start.year,
                                                term_start.month,
                                                term_start.day)
            date = term_start_time + datetime.timedelta(
                days=(course.week_number - 1) * 7 + course.day_of_week - 1)

            e = Event()
            name = course.name if course.name else ""
            location = course.location if course.location else ""
            e.add("summary", name)
            e.add("description", f"{name} {location}")
            #
            if location:
                e.add('location', location)

            if date.date() in ignore_holidays:
                continue

            begin_time = getClassStartTime(course.start_time,
                                           isSummerTime(date))
            end_time = getClassEndTime(course.end_time, isSummerTime(date))

            e.add(
                "dtstart",
                LOCAL_TIMEZONE.localize(
                    date.replace(hour=begin_time.hour,
                                 minute=begin_time.minute)))
            e.add(
                "dtend",
                LOCAL_TIMEZONE.localize(
                    date.replace(hour=end_time.hour,
                                 minute=end_time.minute)))

            if set_alarm:
                alarm = Alarm()
                alarm.add("action", "display")
                alarm.add("description", self.tr('\u4e0a\u8bfe\u63d0\u9192'))
                alarm.add("trigger", datetime.timedelta(minutes=-15))
                e.add_component(alarm)

            cal.add_component(e)

        for exam in self.schedule_service.getExamInTerm():
            term_start_time = datetime.datetime(term_start.year,
                                                term_start.month,
                                                term_start.day)
            date = term_start_time + datetime.timedelta(
                days=(exam.week_number - 1) * 7 + exam.day_of_week - 1)

            e = Event()
            e.add("summary", exam.name)
            e.add("description", self.tr('\u5ea7\u4f4d\u53f7:') + exam.seat_number)
            e.add('location', exam.location)

            begin_time = exam.start_exact_time
            end_time = exam.end_exact_time

            e.add(
                "dtstart",
                LOCAL_TIMEZONE.localize(
                    date.replace(hour=begin_time.hour,
                                 minute=begin_time.minute)))
            e.add(
                "dtend",
                LOCAL_TIMEZONE.localize(
                    date.replace(hour=end_time.hour,
                                 minute=end_time.minute)))

            if set_alarm:
                alarm = Alarm()
                alarm.add("action", "display")
                alarm.add("description", self.tr('\u8003\u8bd5\u63d0\u9192'))
                alarm.add("trigger", datetime.timedelta(minutes=-30))
                e.add_component(alarm)

            cal.add_component(e)
        with open(path, "wb") as f:
            f.write(cal.to_ical())

        self.success(self.tr('\u6210\u529f'), self.tr('\u5bfc\u51fa\u65e5\u5386\u6210\u529f'), parent=self)

    def checkCourse(self, course1, course2):
        return course1.day_of_week == course2.day_of_week and course1.start_time == course2.start_time and course1.end_time == course2.end_time\
               and course1.name == course2.name

    @pyqtSlot(dict)
    def onReceiveSchedule(self, schedule: dict):
        #
        if schedule["start_date"] is None:
            #
            w = TermStartTimeDialog(self.guessTermStartDate(schedule["term_number"]), self)
            if w.exec():
                schedule["start_date"] = w.date.isoformat()
            else:
                w = MessageBox(self.tr('\u83b7\u53d6\u8bfe\u8868\u5931\u8d25'),
                               self.tr('\u7531\u4e8e\u65e0\u6cd5\u83b7\u5f97\u6b64\u5b66\u671f\u7684\u5f00\u59cb\u65f6\u95f4\uff0c\u56e0\u6b64\u672a\u80fd\u6dfb\u52a0\u8bfe\u8868'), parent=self)
                w.yesButton.setText(self.tr('\u786e\u8ba4'))
                w.cancelButton.hide()
                w.exec()
                return

        self.schedule_service.setTermInfo(schedule["term_number"],
                                          schedule["start_date"], True)
        self.schedule_service.clearNonManualCourses()

        conflicts = []
        new_courses = []
        if self.sender() == self.schedule_thread:
            for lesson in schedule["lessons"]:
                new_courses.append(
                    self.schedule_service.getCourseGroupFromJson(lesson,
                                                                 manual=False))
        else:
            for lesson in schedule["lessons"]:
                new_courses.append(
                    self.schedule_service.getGraduateCourseGroupFromJson(
                        lesson, schedule["term_number"], manual=False))

        for one_course in new_courses:
            old_course = self.schedule_service.getCourseGroupInCertainTime(
                one_course.day_of_week, one_course.start_time,
                one_course.end_time, one_course.term_number)
            if old_course:
                old_course = list(old_course)[0]
                if isinstance(old_course.week_numbers, int):
                    old_course.week_numbers = [old_course.week_numbers]
                else:
                    old_course.week_numbers = old_course.week_numbers.split(
                        ",")
                    old_course.week_numbers = [
                        int(i) for i in old_course.week_numbers
                    ]

                for week in old_course.week_numbers[:]:
                    if week not in one_course.week_numbers:
                        old_course.week_numbers.remove(week)

                if old_course.week_numbers:
                    #
                    conflicts.append((one_course, old_course))

        if conflicts:
            conflict_dialog = LessonConflictDialog(conflicts, self)
            if conflict_dialog.exec():
                for index, one_result in enumerate(conflict_dialog.selection):
                    if one_result:
                        #
                        self.schedule_service.deleteCourseFromGroup(
                            conflicts[index][1])
                    else:
                        new_course = None
                        for course in new_courses:
                            if self.checkCourse(course, conflicts[index][0]):
                                new_course = course
                                break
                        for one_week in conflicts[index][1].week_numbers:
                            new_course.week_numbers.remove(one_week)
                for course in new_courses:
                    if not course.week_numbers:
                        continue
                    course.manual = 0
                    self.schedule_service.addCourseFromGroup(
                        course, merge_with_existing=True)

                self.setTablePrimary(False)
                self.setAttendancePrimary(True)
                self.loadSchedule()
            else:
                #
                #
                self.loadSchedule()
                return

        else:
            #
            if self.sender() == self.schedule_thread:
                for lesson in schedule["lessons"]:
                    self.schedule_service.addCourseFromJson(
                        lesson, merge_with_existing=True, manual=False)
            else:
                for lesson in schedule["lessons"]:
                    self.schedule_service.addGraduateCourseFromJson(
                        lesson, schedule["term_number"],
                        merge_with_existing=True, manual=False)

        self.setTablePrimary(False)
        self.setAttendancePrimary(True)
        self.loadSchedule()

    @pyqtSlot(dict)
    def onReceiveExam(self, exam: dict):
        skipped = self.schedule_service.addExamFromJson(exam)
        if skipped:
            self.warning(self.tr('\u90e8\u5206\u8003\u8bd5\u672a\u5bfc\u5165'),
                         self.tr('{count} \u573a\u8003\u8bd5\u56e0\u7f3a\u5c11\u5b66\u671f\u5f00\u59cb\u65e5\u671f\u672a\u5bfc\u5165\uff0c\u8bf7\u5148\u83b7\u53d6\u8bfe\u8868\u6216\u8bbe\u7f6e\u5b66\u671f\u5f00\u59cb\u65e5\u671f').format(count=skipped),
                         parent=self)
        self.loadSchedule()

    @pyqtSlot(list, list)
    def onReceiveAttendance(self, records: list[AttendanceWaterRecord],
                            water_page: list[AttendanceFlow]):
        updated = []
        for record in records:
            try:
                lesson = self.schedule_service.selectCourse(
                    CourseInstance.week_number == record.week,
                    CourseInstance.day_of_week == record.date.weekday() + 1,
                    CourseInstance.start_time == record.start_time,
                    CourseInstance.end_time == record.end_time,
                    CourseInstance.term_number == record.term_string)[0]
            except IndexError:
                continue
            if record.status == WaterType.NORMAL:
                lesson.status = CourseStatus.NORMAL.value
            elif record.status == WaterType.LATE:
                lesson.status = CourseStatus.LATE.value
            elif record.status == WaterType.ABSENCE:
                lesson.status = CourseStatus.ABSENT.value
            elif record.status == WaterType.LEAVE:
                lesson.status = CourseStatus.LEAVE.value
            lesson.save()
            updated.append(lesson)

        start_of_term = self.schedule_service.getStartOfTerm()
        for page in water_page:
            #
            if page.type_ == FlowRecordType.VALID and start_of_term is not None:
                water_time = datetime.datetime.strptime(
                    page.water_time, "%Y-%m-%d %H:%M:%S")
                date = water_time.date()
                week = (date - start_of_term).days // 7 + 1
                lessons = self.schedule_service.selectCourse(
                    CourseInstance.week_number == week,
                    CourseInstance.day_of_week == date.weekday() + 1,
                    CourseInstance.location == page.place)
                for lesson in lessons:
                    #
                    if lesson.status != CourseStatus.UNKNOWN.value:
                        continue
                    #
                    if getAttendanceStartTime(
                            lesson.start_time, isSummerTime(date)
                    ) <= water_time.time() <= getAttendanceEndTime(
                            lesson.start_time, isSummerTime(date)):
                        lesson.status = CourseStatus.CHECKED.value
                        lesson.save()
                        updated.append(lesson)

        for i in range(7):
            for j in range(13):
                widget: ScheduleTableWidget = self.table_widget.cellWidget(
                    j, i)
                if widget is not None:
                    for lesson in updated:
                        if lesson.get_id() == widget.course.get_id():
                            widget.setCourseStatus(lesson.status, save=False)

        self.success(self.tr('\u6210\u529f'), self.tr('\u83b7\u53d6\u8003\u52e4\u8bb0\u5f55\u6210\u529f'), parent=self)

    @pyqtSlot()
    def onCurrentAccountChanged(self):
        if accounts.current is None:
            self.schedule_service = None
            self.table_widget.clear()
            self.setTablePrimary(False)
            self.setAttendancePrimary(False)
        else:
            #
            self.schedule_service = ScheduleService(
                os.path.join(account_data_directory(accounts.current),
                             "schedule.db"))
            if self.schedule_service.getStartOfTerm() is not None:
                self.setTablePrimary(False)
                self.setAttendancePrimary(True)
            else:
                self.setTablePrimary(True)
                self.setAttendancePrimary(False)
            self.loadSchedule()
            #
            if accounts.current.type == accounts.current.POSTGRADUATE:
                self.getExamAction.setEnabled(False)
            else:
                self.getExamAction.setEnabled(True)
