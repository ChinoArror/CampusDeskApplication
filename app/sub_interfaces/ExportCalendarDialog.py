import os.path

from PyQt5.QtCore import pyqtSlot, QStandardPaths
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QFileDialog
from qfluentwidgets import MessageBoxBase, TitleLabel, CaptionLabel, PushButton, LineEdit, CheckBox, ToolTipFilter, ToolTipPosition


class ExportCalendarDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, parent=None):
        super().__init__(parent)

        self.result_path = None
        self.ignore_holiday = True
        self.set_alarm = True

        self.title = TitleLabel(self.tr('\u5bfc\u51fa\u8bfe\u7a0b\u8868'), self)
        self.hint = CaptionLabel(self.tr('\u5bfc\u51fa\u8bfe\u7a0b\u8868\u4e3a ics \u65e5\u5386\u6587\u4ef6'), self)

        self.fileFrame = QFrame(self)
        self.fileLayout = QHBoxLayout()

        self.fileEdit = LineEdit(self)
        self.fileEdit.setPlaceholderText(self.tr('\u9009\u62e9\u5bfc\u51fa\u4f4d\u7f6e'))
        self.fileButton = PushButton(self.tr('\u6d4f\u89c8...'), self)
        self.fileButton.clicked.connect(self._onChooseFileButtonClicked)
        self.fileLayout.addWidget(self.fileEdit)
        self.fileLayout.addWidget(self.fileButton)
        self.fileFrame.setLayout(self.fileLayout)

        self.skipCheck = CheckBox(self.tr('\u5ffd\u7565\u8282\u5047\u65e5\u7684\u8bfe\u7a0b'), self)
        self.skipCheck.setChecked(True)
        self.skipCheck.setToolTip(self.tr('\u7531\u4e8e Ehall \u8bfe\u8868\u9519\u8bef\uff0c\u6cd5\u5b9a\u8282\u5047\u65e5\u53ef\u80fd\u4f1a\u9519\u8bef\u7684\u5b58\u5728\u8bfe\u7a0b\uff0c\u52fe\u9009\u6b64\u9879\u5c06\u5ffd\u7565\u8fd9\u4e9b\u8bfe\u7a0b'))
        self.skipCheck.setToolTipDuration(10000)
        self.skipCheck.installEventFilter(ToolTipFilter(self.skipCheck, showDelay=1000, position=ToolTipPosition.TOP))

        self.alarmCheck = CheckBox(self.tr('\u8bbe\u7f6e\u63d0\u9192\u4e8b\u9879'), self)
        self.alarmCheck.setChecked(True)
        self.alarmCheck.setToolTip(self.tr('\u5728\u8bfe\u7a0b\u5f00\u59cb\u524d 15 \u5206\u949f\u63d0\u9192\uff0c\u8003\u8bd5\u5f00\u59cb\u524d 30 \u5206\u949f\u63d0\u9192'))
        self.alarmCheck.setToolTipDuration(10000)
        self.alarmCheck.installEventFilter(ToolTipFilter(self.alarmCheck, showDelay=1000, position=ToolTipPosition.TOP))

        self.hintLabel = CaptionLabel(self.tr('\u65e5\u5386\u5305\u542b\u672c\u5b66\u671f\u6240\u6709\u8bfe\u7a0b\uff0c\u4f46\u4e0d\u5305\u542b\u8003\u52e4\u72b6\u6001\n\u65e5\u5386\u4e0d\u5305\u542b\u8c03\u4f11\u65e5\u7684\u8bfe\u7a0b'), self)

        self.viewLayout.addWidget(self.title)
        self.viewLayout.addWidget(self.hint)
        self.viewLayout.addWidget(self.fileFrame)
        self.viewLayout.addWidget(self.skipCheck)
        self.viewLayout.addWidget(self.alarmCheck)
        self.viewLayout.addWidget(self.hintLabel)

        self.yesButton.setText(self.tr('\u786e\u5b9a'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onYesButtonClicked)

    @pyqtSlot()
    def _onYesButtonClicked(self):
        file_path = self.fileEdit.text()
        if not os.path.exists(os.path.dirname(file_path)) or os.path.isdir(file_path):
            self.fileEdit.setError(True)
            self.fileEdit.setFocus()
            return

        self.result_path = file_path
        self.ignore_holiday = self.skipCheck.isChecked()
        self.set_alarm = self.alarmCheck.isChecked()
        self.accept()

    @pyqtSlot()
    def _onChooseFileButtonClicked(self):
        file_path, _ = QFileDialog.getSaveFileName(self, self.tr('\u5bfc\u51fa\u4e3a ics'), filter=self.tr('iCalendar (*.ics);;\u6240\u6709\u6587\u4ef6 (*)'),
                                                   directory=QStandardPaths.writableLocation(QStandardPaths.DesktopLocation))
        if file_path:
            self.fileEdit.setText(file_path)
