import datetime

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from qfluentwidgets import MessageBoxBase, TitleLabel, CaptionLabel, EditableComboBox

from app.utils import accounts


class ChangeTermDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, parent=None):
        super().__init__(parent)

        self.title = TitleLabel(self.tr('\u4fee\u6539\u5b66\u671f'), self)
        self.hint = CaptionLabel(self.tr('\u8bf7\u9009\u62e9\u6216\u8f93\u5165\u5b66\u671f\u7f16\u53f7'), self)
        self.termBox = EditableComboBox(self)
        self.failHint = CaptionLabel(self)
        self.failHint.setVisible(False)
        self.failHint.setTextColor(QColor(255, 0, 0), QColor(255, 0, 0))

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.termBox)
        self.viewLayout.addWidget(self.failHint)

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

        self.term_number = None

        current_date = datetime.date.today()
        #
        if current_date.month >= 7:
            for year in range(current_date.year - 3, current_date.year):
                self.termBox.addItem(f"{year}-{year + 1}-1")
                self.termBox.addItem(f"{year}-{year + 1}-2")
                #
                if accounts.current.type == accounts.current.UNDERGRADUATE:
                    self.termBox.addItem(f"{year}-{year + 1}-3")
            self.termBox.addItem(f"{current_date.year}-{current_date.year + 1}-1")
            #
            if accounts.current.type == accounts.current.UNDERGRADUATE:
                if current_date.month < 8:
                    self.termBox.setCurrentIndex(8)
                else:
                    self.termBox.setCurrentIndex(9)
            else:
                self.termBox.setCurrentIndex(6)
        #
        else:
            for year in range(current_date.year - 4, current_date.year):
                self.termBox.addItem(f"{year}-{year + 1}-1")
                self.termBox.addItem(f"{year}-{year + 1}-2")
                #
                if accounts.current.type == accounts.current.UNDERGRADUATE:
                    self.termBox.addItem(f"{year}-{year + 1}-3")
            if accounts.current.type == accounts.current.UNDERGRADUATE:
                if current_date.month <= 1:
                    self.termBox.setCurrentIndex(9)
                else:
                    self.termBox.setCurrentIndex(10)
            else:
                self.termBox.setCurrentIndex(7)
        #
        self.max_term_number = self.termBox.items[-1].text

    def showError(self, text):
        #
        self.termBox.setError(True)
        self.failHint.setText(text)
        self.failHint.setVisible(True)

    def keyReleaseEvent(self, a0):
        super().keyReleaseEvent(a0)
        if a0.key() == Qt.Key_Return:
            self._onYesButtonClicked()
        elif a0.key() == Qt.Key_Escape:
            self.cancelButton.click()

    def _onYesButtonClicked(self):
        if not self.termBox.text():
            self.termBox.setError(True)
            return
        else:
            term_number = self.termBox.currentText()
            correct = True
            try:
                start, end, no = map(int, term_number.split("-"))
            except (ValueError, TypeError):
                correct = False
                self.showError(self.tr('\u5b66\u671f\u7f16\u53f7\u683c\u5f0f\u9519\u8bef\uff0c\u793a\u4f8b: 2020-2021-1'))
            else:
                if accounts.current.type == accounts.current.UNDERGRADUATE:
                    if no not in (1, 2, 3):
                        correct = False
                        self.showError(self.tr('\u5b66\u671f\u7f16\u53f7\u6700\u540e\u4e00\u4f4d\u5fc5\u987b\u4e3a 1\u30012 \u6216 3'))
                else:
                    if no not in (1, 2):
                        correct = False
                        self.showError(self.tr('\u5b66\u671f\u7f16\u53f7\u6700\u540e\u4e00\u4f4d\u5fc5\u987b\u4e3a 1 \u6216 2'))
                if start >= end:
                    correct = False
                    self.showError(self.tr('\u7ed3\u675f\u5e74\u4efd\u5fc5\u987b\u5927\u4e8e\u5f00\u59cb\u5e74\u4efd'))
                elif start < 2016 or term_number > self.max_term_number:
                    correct = False
                    self.showError(self.tr('\u5b66\u671f\u7f16\u53f7\u8d85\u51fa\u53ef\u67e5\u8be2\u8303\u56f4'))
            if not correct:
                return

            #
            self.term_number = term_number
            self.accept()
            self.accepted.emit()
