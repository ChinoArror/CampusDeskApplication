import datetime
from typing import Optional

from PyQt5.QtCore import Qt, QDate, pyqtSignal
from PyQt5.QtGui import QColor
from qfluentwidgets import MessageBoxBase, TitleLabel, CaptionLabel, FastCalendarPicker


class TermStartTimeDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    dateSignal = pyqtSignal(datetime.date)

    def __init__(self, initial_date: datetime.date = None, parent=None):
        super().__init__(parent)

        self.title = TitleLabel(self.tr('\u8bbe\u7f6e\u5b66\u671f\u5f00\u59cb\u65f6\u95f4'), self)
        self.hint = CaptionLabel(self.tr('\u8bf7\u8bbe\u7f6e\u5f53\u524d\u5b66\u671f\u7684\u5f00\u59cb\u65f6\u95f4\uff08\u7b2c\u4e00\u5468\u5468\u4e00\u7684\u65e5\u671f\uff09'), self)
        self.warningHint = CaptionLabel(self.tr('\u8bf7\u6ce8\u610f\uff1a\u9519\u8bef\u7684\u5b66\u671f\u5f00\u59cb\u65f6\u95f4\u53ef\u80fd\u5bfc\u81f4\u8003\u52e4\u67e5\u8be2\u51fa\u9519'), self)
        self.warningHint.setTextColor(QColor(255, 0, 0), QColor(255, 0, 0))

        self.calendar = FastCalendarPicker()
        self.calendar.setText(self.tr('\u9009\u62e9\u65e5\u671f'))
        if initial_date is not None:
            self.calendar.setDate(QDate(initial_date.year, initial_date.month, initial_date.day))

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.warningHint)
        self.viewLayout.addWidget(self.calendar)

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

        #
        self.date: Optional[datetime.date] = None

    def keyReleaseEvent(self, a0):
        super().keyReleaseEvent(a0)
        if a0.key() == Qt.Key_Return:
            self._onYesButtonClicked()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()

    def _onYesButtonClicked(self):
        #
        self.date = self.calendar.getDate().toPyDate()
        self.dateSignal.emit(self.date)
        self.accept()
        self.accepted.emit()
