from typing import List

from PyQt5.QtCore import pyqtSlot, Qt, pyqtSignal
from PyQt5.QtWidgets import QStackedWidget, QWidget, QVBoxLayout
from qfluentwidgets import ScrollArea, BreadcrumbBar

from app.sub_interfaces.NoticeChoiceInterface import NoticeChoiceInterface
from app.sub_interfaces.NoticeRuleInterface import NoticeRuleInterface
from app.sub_interfaces.RuleSetInterface import RuleSetInterface
from app.utils import StyleSheet
from notification import NotificationManager, Ruleset


class NoticeSettingInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    quit = pyqtSignal()

    def __init__(self, manager: NotificationManager, notice_interface, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.manager = manager
        self.notice_interface = notice_interface

        self.setObjectName("noticeSettingInterface")

        self.view = QWidget(self)
        self.view.setObjectName("view")
        self.vBoxLayout = QVBoxLayout(self.view)
        #
        self.breadcrumbBar = BreadcrumbBar(self)
        self.stackedWidget = QStackedWidget(self)
        self.breadcrumbBar.setSpacing(20)
        self.breadcrumbBar.currentItemChanged.connect(self.switchInterface)

        #
        self.children_: List[QWidget] = []

        self.vBoxLayout.setContentsMargins(15, 20, 15, 20)
        self.vBoxLayout.addWidget(self.breadcrumbBar)
        self.vBoxLayout.addWidget(self.stackedWidget, stretch=1)

        self.choiceInterface = None
        self.ruleInterface = None
        self.ruleSetInterface = None

        self.init_finished = False
        self.initWidgets()

        StyleSheet.NOTICE_SETTING_INTERFACE.apply(self)
        self.setWidget(self.view)
        self.setWidgetResizable(True)

    def addInterface(self, widget, text: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not widget.objectName():
            raise ValueError("Widget must have an object name.")

        self.stackedWidget.addWidget(widget)
        self.children_.append(widget)
        self.breadcrumbBar.addItem(widget.objectName(), text)

    def initWidgets(self):
        self.init_finished = False
        for one in self.children_:
            self.stackedWidget.removeWidget(one)

        self.children_ = []
        self.breadcrumbBar.clear()

        self.breadcrumbBar.addItem(self.notice_interface.objectName(), self.tr('\u901a\u77e5\u67e5\u8be2'))
        #
        self.choiceInterface = NoticeChoiceInterface(self.manager, self.notice_interface.main_window, self)
        self.choiceInterface.quit.connect(self.onQuit)
        self.choiceInterface.setRuleClicked.connect(self.onModifyRuleClicked)
        self.ruleInterface = None
        self.ruleSetInterface = None
        self.addInterface(self.choiceInterface, self.tr('\u8bbe\u7f6e\u67e5\u8be2\u7f51\u7ad9'))
        self.init_finished = True

    def showEvent(self, a0):
        self.initWidgets()

    @pyqtSlot()
    def onCompleted(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if len(self.breadcrumbBar.items) > 1:
            self.breadcrumbBar.setCurrentIndex(len(self.breadcrumbBar.items) - 2)
            self.children_.pop()
            if len(self.children_) > 0:
                self.switchInterface(self.children_[-1].objectName())

    @pyqtSlot(str)
    def onModifyRuleClicked(self, source):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.ruleInterface is not None:
            try:
                self.stackedWidget.removeWidget(self.ruleInterface)
                self.children_.remove(self.ruleInterface)
            except ValueError:
                pass

        self.ruleInterface = NoticeRuleInterface(self.manager, source, self)
        self.ruleInterface.editRuleSet.connect(self.onRuleSetClicked)
        self.ruleInterface.quit.connect(self.onCompleted)
        self.addInterface(self.ruleInterface, self.tr('\u8bbe\u7f6e\u8fc7\u6ee4\u89c4\u5219'))
        self.switchInterface(self.ruleInterface.objectName())

    @pyqtSlot(Ruleset, str)
    def onRuleSetClicked(self, ruleset, source):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.ruleSetInterface is not None:
            try:
                self.stackedWidget.removeWidget(self.ruleSetInterface)
                self.children_.remove(self.ruleSetInterface)
            except ValueError:
                pass

        if not ruleset.filters:
            ruleset = None
        if source in self.manager.ruleset:
            all_ruleset = self.manager.ruleset[source]
        else:
            all_ruleset = None
        self.ruleSetInterface = RuleSetInterface(ruleset, all_ruleset, self)
        self.ruleSetInterface.quit.connect(self.onCompleted)
        if self.ruleInterface is not None:
            self.ruleSetInterface.finishEdit.connect(self.ruleInterface.onEditFinish)
        self.addInterface(self.ruleSetInterface, self.tr('\u7f16\u8f91\u89c4\u5219'))
        self.switchInterface(self.ruleSetInterface.objectName())

    @pyqtSlot()
    def onQuit(self):
        self.quit.emit()
        self.notice_interface.main_window.switchTo(self.notice_interface)

    @pyqtSlot(str)
    def switchInterface(self, objectName):
        #
        if objectName == self.notice_interface.objectName():
            #
            #
            #
            if self.init_finished:
                self.quit.emit()
                self.notice_interface.main_window.switchTo(self.notice_interface)
            return

        for one in self.children_:
            if one.objectName() == objectName:
                self.stackedWidget.setCurrentWidget(one)
                break
        else:
            raise ValueError(f"Object name {objectName} not found.")
