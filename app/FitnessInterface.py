from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QTableWidgetItem
from qfluentwidgets import BodyLabel, ComboBox, PrimaryPushButton

from fitness import Fitness
from .components.CampusPage import CampusPage
from .utils import accounts


class FitnessInterface(CampusPage):
    def __init__(self, parent=None):
        super().__init__("fitnessInterface", '\u4f53\u6d4b\u67e5\u8be2', '\u67e5\u8be2\u4f53\u6d4b\u9879\u76ee\u5206\u4e0e\u603b\u8bc4', parent)
        self.years = []
        self._auto_loaded = False

        self.yearBox = ComboBox(self.view)
        self.yearBox.setMinimumWidth(200)
        self.yearBox.currentIndexChanged.connect(self._on_year_changed)
        self.queryButton = PrimaryPushButton(self.tr('\u67e5\u8be2\u6210\u7ee9'), self.view)
        self.queryButton.setFixedWidth(110)
        self.queryButton.clicked.connect(self.query_score)
        self.add_toolbar(self.labeled(self.tr('\u5b66\u5e74'), self.yearBox), self.queryButton)

        self.summary = BodyLabel(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u52a0\u8f7d\u4f53\u6d4b\u5b66\u5e74\u3002'), self.view)
        self.vBoxLayout.addWidget(self.summary)
        self.table = self.make_table([self.tr('\u9879\u76ee'), self.tr('\u6210\u7ee9'), self.tr('\u7b49\u7ea7')])
        self.vBoxLayout.addWidget(self.table, 1)

    def on_account_changed(self):
        self._auto_loaded = False
        self.years = []
        self.yearBox.clear()
        self.summary.setText(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u52a0\u8f7d\u4f53\u6d4b\u5b66\u5e74\u3002'))
        self.table.setRowCount(0)

    def showEvent(self, event):
        super().showEvent(event)
        if self._auto_loaded or accounts.current is None:
            return
        self._auto_loaded = True
        self.load_years()

    def load_years(self):
        if not self.require_account():
            self._auto_loaded = False
            return
        self.start_job("fitness", self.tr('\u6b63\u5728\u767b\u5f55\u4f53\u6d4b\u7cfb\u7edf...'), lambda session: Fitness(session).get_years(), self._on_years)
        thread = self.thread
        thread.canceled.connect(lambda: self._on_years_failed(thread))

    def _on_years_failed(self, thread):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if thread is self.thread:
            self._auto_loaded = False

    def _on_years(self, years):
        self.years = years
        self.yearBox.blockSignals(True)
        self.yearBox.clear()
        for year in years:
            self.yearBox.addItem(year.name, userData=year.year_num)
            if year.checked:
                self.yearBox.setCurrentIndex(self.yearBox.count() - 1)
        self.yearBox.blockSignals(False)
        self.success(self.tr('\u67e5\u8be2\u6210\u529f'), self.tr('\u5df2\u52a0\u8f7d\u4f53\u6d4b\u5b66\u5e74'))
        if self.yearBox.currentData():
            self.query_score()

    def _on_year_changed(self, _index):
        if self.yearBox.currentData() and self._auto_loaded:
            self.query_score()

    def query_score(self):
        if not self.require_account():
            return
        year_num = self.yearBox.currentData()
        if not year_num:
            self.warn(self.tr('\u672a\u9009\u62e9\u5b66\u5e74'), self.tr('\u5b66\u5e74\u8fd8\u6ca1\u52a0\u8f7d\u5b8c\uff0c\u8bf7\u7a0d\u540e\u518d\u67e5'))
            return
        self.start_job("fitness", self.tr('\u6b63\u5728\u67e5\u8be2\u4f53\u6d4b\u6210\u7ee9...'), lambda session: Fitness(session).get_score(year_num), self._on_score)

    def _on_score(self, score):
        self.summary.setText(
            self.tr('{name}  {sno}  \u603b\u5206 {total}  \u7b49\u7ea7 {grade}').format(
                name=score.student_name, sno=score.student_num, total=score.total_score, grade=score.total_grade,
            )
        )
        self.table.setRowCount(len(score.items))
        for row, item in enumerate(score.items):
            self.table.setItem(row, 0, QTableWidgetItem(item.name))
            self.table.setItem(row, 1, QTableWidgetItem(item.score))
            grade_item = QTableWidgetItem(item.grade)
            color = QColor(item.style_class)
            if color.isValid():
                grade_item.setForeground(color)
            self.table.setItem(row, 2, grade_item)
        self.success(self.tr('\u67e5\u8be2\u6210\u529f'), self.tr('\u5df2\u66f4\u65b0\u4f53\u6d4b\u6210\u7ee9'))
