from PyQt5.QtWidgets import QTableWidgetItem
from qfluentwidgets import ComboBox, LineEdit, PrimaryPushButton

from jwxt.school_course import CAMPUS_OPTIONS, ELECTIVE_OPTIONS, SchoolCourseQuery
from .components.CampusPage import CampusPage


class SchoolCourseInterface(CampusPage):
    def __init__(self, parent=None):
        super().__init__("schoolCourseInterface", '\u5168\u6821\u8bfe\u7a0b', '\u6309\u8bfe\u540d\u3001\u5b66\u9662\u3001\u6821\u533a\u68c0\u7d22\u5f00\u8bfe', parent)
        self._terms_loaded = False
        self.departments = []

        self.termBox = ComboBox(self.view)
        self.termBox.setMinimumWidth(200)
        self.campusBox = ComboBox(self.view)
        for code, name in CAMPUS_OPTIONS.items():
            self.campusBox.addItem(name, userData=code)
        self.electiveBox = ComboBox(self.view)
        for code, name in ELECTIVE_OPTIONS.items():
            self.electiveBox.addItem(name, userData=code)
        self.deptBox = ComboBox(self.view)
        self.deptBox.setMinimumWidth(180)
        self.deptBox.addItem(self.tr('\u5168\u90e8\u5355\u4f4d'), userData="")
        self.add_toolbar(
            self.labeled(self.tr('\u5b66\u671f'), self.termBox),
            self.labeled(self.tr('\u6821\u533a'), self.campusBox, width=40),
            self.labeled(self.tr('\u9009\u4fee'), self.electiveBox, width=40),
            self.labeled(self.tr('\u5f00\u8bfe\u5355\u4f4d'), self.deptBox, width=64),
        )

        self.nameEdit = LineEdit(self.view)
        self.nameEdit.setPlaceholderText(self.tr('\u8bfe\u7a0b\u540d\uff0c\u53ef\u7559\u7a7a'))
        self.nameEdit.setMinimumWidth(220)
        self.nameEdit.returnPressed.connect(self.query)
        self.queryButton = PrimaryPushButton(self.tr('\u67e5\u8be2'), self.view)
        self.queryButton.setFixedWidth(96)
        self.queryButton.clicked.connect(self.query)
        self.add_toolbar(self.labeled(self.tr('\u8bfe\u540d'), self.nameEdit, width=40), self.queryButton)

        self.table = self.make_table([
            self.tr('\u8bfe\u7a0b'), self.tr('\u6559\u5e08'), self.tr('\u5f00\u8bfe\u5355\u4f4d'), self.tr('\u5b66\u5206'),
            self.tr('\u6821\u533a'), self.tr('\u5bb9\u91cf'), self.tr('\u65f6\u95f4\u5730\u70b9'),
        ])
        self.vBoxLayout.addWidget(self.table, 1)

    def on_account_changed(self):
        self._terms_loaded = False
        self.departments = []
        self.termBox.clear()
        self.deptBox.clear()
        self.deptBox.addItem(self.tr('\u5168\u90e8\u5355\u4f4d'), userData="")
        self.table.setRowCount(0)

    def showEvent(self, event):
        super().showEvent(event)
        if self._terms_loaded:
            return
        self._terms_loaded = True
        self.load_terms()

    def load_terms(self):
        if not self.require_account():
            self._terms_loaded = False
            return

        def worker(session):
            util = SchoolCourseQuery(session)
            return util.term_list(), util.current_term(), util.departments()

        self.start_job("jwxt", self.tr('\u6b63\u5728\u767b\u5f55\u6559\u52a1\u7cfb\u7edf...'), worker, self._on_terms)

    def _on_terms(self, payload):
        terms, current, departments = payload
        self.termBox.clear()
        current_index = 0
        for index, (code, name) in enumerate(terms):
            self.termBox.addItem(name or code, userData=code)
            if code == current:
                current_index = index
        if terms:
            self.termBox.setCurrentIndex(current_index)
        self.departments = departments
        self.deptBox.clear()
        self.deptBox.addItem(self.tr('\u5168\u90e8\u5355\u4f4d'), userData="")
        for code, name in departments:
            self.deptBox.addItem(name, userData=code)
        self.success(self.tr('\u52a0\u8f7d\u6210\u529f'), self.tr('\u5df2\u66f4\u65b0\u5b66\u671f\u4e0e\u5f00\u8bfe\u5355\u4f4d'))

    def query(self):
        if not self.require_account():
            return
        term = self.termBox.currentData()
        if not term:
            self.warn(self.tr('\u672a\u9009\u62e9\u5b66\u671f'), self.tr('\u5b66\u671f\u5217\u8868\u8fd8\u6ca1\u52a0\u8f7d\u5b8c\uff0c\u8bf7\u7a0d\u540e\u518d\u67e5'))
            return

        def worker(session):
            return SchoolCourseQuery(session).query(
                term=term,
                course_name=self.nameEdit.text().strip(),
                department=self.deptBox.currentData() or "",
                campus=self.campusBox.currentData() or "",
                elective=self.electiveBox.currentData() or "",
                page_size=50,
            )

        self.start_job("jwxt", self.tr('\u6b63\u5728\u67e5\u8be2\u8bfe\u7a0b...'), worker, self._on_result)

    def _on_result(self, payload):
        total, courses = payload
        self.table.setRowCount(len(courses))
        for row, course in enumerate(courses):
            title = course.course_name
            if course.course_code:
                title = f"{course.course_name}\uff08{course.course_code}\uff09"
            self.table.setItem(row, 0, QTableWidgetItem(title))
            self.table.setItem(row, 1, QTableWidgetItem(course.teachers))
            self.table.setItem(row, 2, QTableWidgetItem(course.department))
            self.table.setItem(row, 3, QTableWidgetItem(course.credit))
            self.table.setItem(row, 4, QTableWidgetItem(course.campus))
            self.table.setItem(row, 5, QTableWidgetItem(f"{course.selected}/{course.capacity}"))
            self.table.setItem(row, 6, QTableWidgetItem(course.time_place))
        self.table.resizeRowsToContents()
        self.success(self.tr('\u67e5\u8be2\u6210\u529f'), self.tr('\u5171 {total} \u95e8\uff0c\u672c\u9875 {count} \u95e8').format(total=total, count=len(courses)))
