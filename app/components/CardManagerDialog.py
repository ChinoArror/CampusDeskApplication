# coding:utf-8
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QVBoxLayout, QHBoxLayout, QWidget
from qfluentwidgets import ScrollArea, CheckBox, StrongBodyLabel, BodyLabel, MessageBox

from app.utils import StyleSheet


class CardManagerDialog(MessageBox):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    cardsSelected = pyqtSignal(list)  #

    def __init__(self, available_cards: dict, parent=None):
        super().__init__('\u6dfb\u52a0\u529f\u80fd\u5361\u7247', '\u9009\u62e9\u8981\u6dfb\u52a0\u5230\u4e3b\u754c\u9762\u7684\u529f\u80fd\u5361\u7247', parent)
        self.available_cards = available_cards
        self.selected_cards = []

        self.setupUI()

    def setupUI(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        self.scrollArea = ScrollArea(self)
        self.scrollWidget = QWidget()
        self.scrollLayout = QVBoxLayout(self.scrollWidget)

        self.scrollArea.setObjectName("NoticeSettingInterface")
        self.scrollWidget.setObjectName("view")

        StyleSheet.NOTICE_SETTING_INTERFACE.apply(self.scrollArea)
        StyleSheet.NOTICE_SETTING_INTERFACE.apply(self.scrollWidget)

        self.checkboxes = {}

        #
        for card_id, card_def in self.available_cards.items():
            checkbox_widget = self.createCardCheckbox(card_id, card_def)
            self.scrollLayout.addWidget(checkbox_widget)

        self.scrollArea.setWidget(self.scrollWidget)
        self.scrollArea.setWidgetResizable(True)
        self.scrollArea.setFixedSize(400, 300)  #

        #
        self.textLayout.addWidget(self.scrollArea)

        #
        self.yesButton.setText('\u6dfb\u52a0\u9009\u4e2d\u5361\u7247')
        self.cancelButton.setText('\u53d6\u6d88')

        #
        self.yesButton.clicked.connect(self.onConfirmed)

    def createCardCheckbox(self, card_id: str, card_def: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(10, 5, 10, 5)

        #
        checkbox = CheckBox()
        checkbox.stateChanged.connect(lambda state: self.onCheckboxChanged(card_id, state))

        widget.mouseReleaseEvent = lambda event: checkbox.setChecked(not checkbox.isChecked())
        self.checkboxes[card_id] = checkbox

        #
        info_layout = QVBoxLayout()
        title_label = StrongBodyLabel(card_def['title'])
        content_label = BodyLabel(card_def['content'])

        info_layout.addWidget(title_label)
        info_layout.addWidget(content_label)

        layout.addWidget(checkbox)
        layout.addLayout(info_layout, 1)

        widget.setFixedHeight(75)

        return widget

    def onCheckboxChanged(self, card_id: str, state: int):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if state == Qt.Checked:
            if card_id not in self.selected_cards:
                self.selected_cards.append(card_id)
        else:
            if card_id in self.selected_cards:
                self.selected_cards.remove(card_id)

    def onConfirmed(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.selected_cards:
            self.cardsSelected.emit(self.selected_cards)
        self.accept()
