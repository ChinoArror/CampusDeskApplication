from PyQt5.QtCore import Qt, pyqtSlot, pyqtSignal
from PyQt5.QtWidgets import QFrame, QVBoxLayout
from qfluentwidgets import BodyLabel, SubtitleLabel, PrimaryPushButton

from ..components.NoticeRuleCard import NoticeRuleCard, AddRuleCard
from notification import NotificationManager, Ruleset, get_source_name
from ..utils.cache import dataManager


class NoticeRuleInterface(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    editRuleSet = pyqtSignal(Ruleset, str)
    #
    quit = pyqtSignal()

    def __init__(self, manager: NotificationManager, source: str, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.setObjectName('NoticeRuleInterface')

        self.manager = manager
        self.source = source

        self.vBoxLayout = QVBoxLayout(self)
        self.cards = []

        #
        self.titleLabel = SubtitleLabel(get_source_name(source) + self.tr('\u7f51\u7ad9\u7684\u8fc7\u6ee4\u89c4\u5219'), self)
        self.titleLabel.setWordWrap(True)
        self.titleLabel.setContentsMargins(10, 15, 0, 0)
        self.vBoxLayout.addWidget(self.titleLabel, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addStretch()

        self.addRuleCard = AddRuleCard(self)
        self.addRuleCard.clicked.connect(self.onAddRuleSet)
        self.vBoxLayout.addWidget(self.addRuleCard)
        self.cardLayout = QVBoxLayout()
        if source in self.manager.ruleset:
            for one in self.manager.ruleset[source]:
                card = NoticeRuleCard(one, self)
                card.editRuleSet.connect(self.onEditRuleSet)
                card.deleteRuleSet.connect(self.onDeleteRuleSet)
                self.cards.append(card)
                self.cardLayout.addWidget(card)

        self.vBoxLayout.addLayout(self.cardLayout)
        self.vBoxLayout.addStretch()
        self.completeButton = PrimaryPushButton(self.tr('\u5b8c\u6210'), self)
        self.completeButton.clicked.connect(lambda: self.quit.emit())
        self.hintLabel = BodyLabel(self.tr('\u6ee1\u8db3\u4efb\u4f55\u4e00\u6761\u89c4\u5219\u7684\u901a\u77e5\u5c31\u4f1a\u663e\u793a'), self)
        self.vBoxLayout.addWidget(self.hintLabel, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addWidget(self.completeButton)
        self.vBoxLayout.addSpacing(20)

    @pyqtSlot()
    def onAddRuleSet(self):
        self.editRuleSet.emit(Ruleset(), self.source)

    @pyqtSlot(Ruleset)
    def onEditRuleSet(self, ruleset: Ruleset):
        self.editRuleSet.emit(ruleset, self.source)

    @pyqtSlot(Ruleset)
    def onEditFinish(self, ruleset: Ruleset):
        current_card_sets = [one.ruleset for one in self.cards]
        if ruleset in current_card_sets:
            #
            for one in self.cards:
                if one.ruleset == ruleset:
                    one.updateDisplay()
                    break
        else:
            #
            card = NoticeRuleCard(ruleset, self)
            card.editRuleSet.connect(self.onEditRuleSet)
            card.deleteRuleSet.connect(self.onDeleteRuleSet)
            self.cards.append(card)
            self.cardLayout.addWidget(card)
            self.manager.add_ruleset(self.source, ruleset)
        #
        dataManager.write_json("notification_config.json", self.manager.dump_config(), allow_overwrite=True)

    @pyqtSlot(Ruleset)
    def onDeleteRuleSet(self, ruleset: Ruleset):
        #
        self.manager.remove_ruleset(self.source, ruleset)
        #
        one = None
        for one in self.cards:
            if one.ruleset == ruleset:
                one.deleteLater()
                self.vBoxLayout.removeWidget(one)
                break
        if one is not None:
            self.cards.remove(one)
