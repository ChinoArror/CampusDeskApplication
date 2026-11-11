import datetime
from typing import Optional, Union

from PyQt5.QtCore import QTime, pyqtSlot, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QWidget, QHBoxLayout
from qfluentwidgets import ExpandGroupSettingCard, BodyLabel, SwitchButton, IndicatorPosition, TimePicker, \
    FluentIconBase, PushButton, ConfigItem, MessageBox

from app.utils import cfg
from app.utils.config import TraySetting


class ScheduledNoticeCard(ExpandGroupSettingCard):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    #
    enable_changed = pyqtSignal(bool)
    #
    #
    time_changed = pyqtSignal(datetime.time)
    #
    #
    test_button_clicked = pyqtSignal()

    def __init__(self, icon: Union[str, QIcon, FluentIconBase], title: str, content: str, enable_config_item: ConfigItem,
                 time_config_item: ConfigItem, *,
                 time_setting_content: Optional[str]=None,
                 enable_test_button: bool=True,
                 dialog_parent: Optional[QWidget] = None, parent: Optional[QWidget] = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(icon=icon, title=title, content=content, parent=parent)

        self.dialogParent = dialog_parent
        self.enableLabel = BodyLabel(title, self)
        self.enableButton = SwitchButton(self.tr('\u5173'), self, IndicatorPosition.RIGHT)
        self.enableButton.setOnText(self.tr('\u5f00'))

        self.timeLabel = BodyLabel(time_setting_content or self.tr('\u67e5\u8be2\u65f6\u95f4'), self)
        self.timePicker = TimePicker(parent=self)
        self.timePicker.setTime(QTime(time_config_item.value.hour, time_config_item.value.minute))

        self.testLabel = BodyLabel(self.tr('\u7acb\u523b\u5c1d\u8bd5\u63a8\u9001\u901a\u77e5'), self)
        self.testButton = PushButton(self.tr('\u7acb\u523b\u63a8\u9001'), self)

        self.time_config_item = time_config_item
        self.enable_config_item = enable_config_item

        if not enable_config_item.value:
            self.enableButton.setChecked(False)
            self.timePicker.setEnabled(False)
            self.testButton.setEnabled(False)
        else:
            self.enableButton.setChecked(True)
            self.timePicker.setEnabled(True)
            self.testButton.setEnabled(True)

        #
        self.enableButton.checkedChanged.connect(self.onEnableButtonClicked)
        self.testButton.clicked.connect(lambda: self.test_button_clicked.emit())
        self.timePicker.timeChanged.connect(self.onTimeChanged)

        self.add(self.enableLabel, self.enableButton)
        self.add(self.timeLabel, self.timePicker)

        if enable_test_button:
            self.add(self.testLabel, self.testButton)

    @pyqtSlot()
    def onEnableButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.enableButton.isChecked():
            if cfg.traySetting.value != TraySetting.MINIMIZE:
                box = MessageBox(self.tr('\u5f00\u542f\u5b9a\u671f\u67e5\u8be2'), self.tr('\u7a0b\u5e8f\u9700\u8981\u5728\u540e\u53f0\u8fd0\u884c\u4ee5\u5b9e\u73b0\u5b9a\u65f6\u67e5\u8be2\u3002\n\u662f\u5426\u5141\u8bb8\u7a0b\u5e8f\u5e38\u9a7b\u6258\u76d8\uff1f'),
                                 parent=self.dialogParent)
                box.yesButton.setText(self.tr('\u786e\u5b9a'))
                box.cancelButton.setText(self.tr('\u53d6\u6d88'))
                if box.exec():
                    cfg.traySetting.value = TraySetting.MINIMIZE
                    self.timePicker.setEnabled(True)
                    self.enable_config_item.value = True
                    self.testButton.setEnabled(True)
                else:
                    self.enableButton.setChecked(False)
                    self.timePicker.setEnabled(False)
                    cfg.noticeAutoSearch.value = False
                    self.testButton.setEnabled(False)
            else:
                self.timePicker.setEnabled(True)
                self.enable_config_item.value = True
                self.testButton.setEnabled(True)
            #
            self.enable_changed.emit(True)
        else:
            self.timePicker.setEnabled(False)
            self.enable_config_item.value = False
            self.testButton.setEnabled(False)
            #
            self.enable_changed.emit(False)

    @pyqtSlot(QTime)
    def onTimeChanged(self, time: QTime):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.time_config_item.value = datetime.time(hour=time.hour(), minute=time.minute())
        #
        self.time_changed.emit(self.time_config_item.value)

    def add(self, label, widget):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        w = QWidget()

        layout = QHBoxLayout(w)

        layout.addWidget(label)
        layout.addStretch(1)
        layout.addWidget(widget)

        #
        self.addGroupWidget(w)
