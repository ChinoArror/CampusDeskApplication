from typing import List

from PyQt5.QtWidgets import QHeaderView, QTableWidgetItem
from qfluentwidgets import HeaderCardWidget, TableWidget

from schedule.schedule_database import CourseInstance


class PureLessonCard(HeaderCardWidget):
    def __init__(self, course: CourseInstance, week_numbers: List = None, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.weekdays_dict = {
            1: self.tr('\u661f\u671f\u4e00'),
            2: self.tr('\u661f\u671f\u4e8c'),
            3: self.tr('\u661f\u671f\u4e09'),
            4: self.tr('\u661f\u671f\u56db'),
            5: self.tr('\u661f\u671f\u4e94'),
            6: self.tr('\u661f\u671f\u516d'),
            7: self.tr('\u661f\u671f\u65e5'),
        }
        self.course = course
        self.week_numbers = week_numbers

        self.table = TableWidget(self)
        self.table.setColumnCount(2)
        self.table.setRowCount(4)
        self.table.horizontalHeader().setVisible(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(TableWidget.NoEditTriggers)
        self.table.setWordWrap(False)

        self.loadFromCourse(self.course, self.week_numbers)
        self.viewLayout.addWidget(self.table)

    def loadFromCourse(self, course=None, week_numbers=None):
        if course is None:
            course = self.course
        if week_numbers is None:
            week_numbers = self.week_numbers

        self.setTitle(course.name)
        self.table.setItem(0, 0, QTableWidgetItem(self.tr('\u65f6\u95f4')))
        self.table.setItem(0, 1, QTableWidgetItem(f"{self.weekdays_dict[course.day_of_week]} {course.start_time} - {course.end_time} {self.tr('\u8282')}"))
        self.table.setItem(1, 0, QTableWidgetItem(self.tr('\u6559\u5e08')))
        self.table.setItem(1, 1, QTableWidgetItem(course.teacher))
        self.table.setItem(2, 0, QTableWidgetItem(self.tr('\u5730\u70b9')))
        self.table.setItem(2, 1, QTableWidgetItem(course.location))
        self.table.setItem(3, 0, QTableWidgetItem(self.tr('\u4e0a\u8bfe\u5468')))
        if week_numbers is not None:
            self.table.setItem(3, 1, QTableWidgetItem(",".join(map(str, week_numbers))))
        else:
            self.table.setItem(3, 1, QTableWidgetItem(course.week_number))
