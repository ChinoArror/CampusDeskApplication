from PyQt5.QtCore import Qt, pyqtSlot, pyqtSignal
from PyQt5.QtWidgets import QFrame, QVBoxLayout
from qfluentwidgets import SubtitleLabel, LineEdit, PrimaryPushButton, HyperlinkButton

from ..components.RuleLine import RuleLine
from notification import Ruleset, Filter


class RuleSetInterface(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    quit = pyqtSignal()
    #
    finishEdit = pyqtSignal(Ruleset)

    def __init__(self, ruleset=None, all_rulesets=None, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.setObjectName('RuleSetInterface')

        if ruleset is None:
            ruleset = Ruleset()
        self.ruleset = ruleset

        self.vBoxLayout = QVBoxLayout(self)
        self.titleLabel = SubtitleLabel(self.tr('\u7f16\u8f91\u89c4\u5219') if ruleset.filters else self.tr('\u6dfb\u52a0\u89c4\u5219'), self)
        self.vBoxLayout.addWidget(self.titleLabel, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addStretch()

        self.nameEdit = LineEdit(self)
        self.nameEdit.setPlaceholderText(self.tr('\u89c4\u5219\u540d\u79f0'))
        if ruleset.name:
            #
            self.nameEdit.setText(ruleset.name)
        else:
            if all_rulesets is not None:
                all_names = [one.name for one in all_rulesets]
                i = 1
                while True:
                    name = self.tr('\u89c4\u5219') + str(i)
                    if name not in all_names:
                        break
                    i += 1
                self.nameEdit.setText(name)
            else:
                #
                self.nameEdit.setText(self.tr('\u89c4\u5219') + str(1))

        self.nameEdit.setMinimumWidth(200)
        self.vBoxLayout.addWidget(self.nameEdit, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addStretch()

        self.filterLayout = QVBoxLayout()
        self.ruleLines = []
        for filter_ in ruleset.filters:
            #
            line = RuleLine(filter_, self)
            line.deleted.connect(self.onRuleLineDeleted)
            self.ruleLines.append(line)
            self.filterLayout.addWidget(line)

        self.vBoxLayout.addLayout(self.filterLayout)
        self.addButton = HyperlinkButton(self)
        self.addButton.setText(self.tr('\u6dfb\u52a0\u8fc7\u6ee4\u6761\u4ef6'))
        self.addButton.clicked.disconnect(self.addButton._onClicked)
        self.addButton.clicked.connect(self.onAddRuleLine)
        self.vBoxLayout.addWidget(self.addButton, alignment=Qt.AlignHCenter)

        self.vBoxLayout.addStretch()
        self.completeButton = PrimaryPushButton(self.tr('\u5b8c\u6210'), self)
        self.completeButton.clicked.connect(self.onCompleteButtonClicked)
        self.vBoxLayout.addWidget(self.completeButton)
        self.vBoxLayout.addSpacing(20)

    @pyqtSlot()
    def onAddRuleLine(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        line = RuleLine(filter_=None, parent=self)
        self.ruleLines.append(line)
        self.filterLayout.addWidget(line)
        #
        line.deleted.connect(self.onRuleLineDeleted)

    @pyqtSlot(object)
    def onRuleLineDeleted(self, filter_: RuleLine):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if filter_.filter is not None:
            self.ruleset.remove_filter(filter_.filter)
        #
        self.filterLayout.removeWidget(filter_)
        filter_.deleteLater()
        self.ruleLines.remove(filter_)

    @pyqtSlot()
    def onCompleteButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.nameEdit.text() and not self.ruleLines:
            #
            self.quit.emit()
            return

        self.ruleset.name = self.nameEdit.text()
        self.ruleset.filters = []
        for one in self.ruleLines:
            filter_ = one.get_representation()
            if filter_ is not None:
                self.ruleset.add_filter(filter_)
            else:
                #
                return
        self.quit.emit()
        self.finishEdit.emit(self.ruleset)
