from PyQt5.QtCore import Qt, pyqtSlot
from qfluentwidgets import BodyLabel, ScrollArea, TitleLabel, FluentIcon as FIF, TogglePushButton, PushButton, InfoBar, InfoBarPosition
from PyQt5.QtWidgets import QVBoxLayout, QWidget, QHBoxLayout
from .utils import accounts, StyleSheet, cfg
from .cards.link_card import LinkCardView
from .sub_interfaces.EncryptDialog import DecryptFrame
from .components.CardManagerDialog import CardManagerDialog
from .design.icons import DeskIcon


def validate_card_ids(card_ids) -> tuple[str, ...]:
    """Validate the explicit IDs used by the card registry."""

    ids = tuple(card_ids)
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate home card id")
    return ids


class HomeFrame(QWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    default_layout = ["schedule", "attendance", "score", "judge", "lms", "empty_room", "course_selection"]

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setObjectName("WelcomeFrame")
        self.vBoxLayout = QVBoxLayout(self)
        self.vBoxLayout.setContentsMargins(24, 16, 24, 24)

        self._onlyNotice = None

        #
        self.title = TitleLabel(self.tr("MyToolbox"), self)
        self.vBoxLayout.addWidget(self.title, alignment=Qt.AlignTop)
        subtitle = BodyLabel(self.tr('\u4ece\u5feb\u6377\u5165\u53e3\u6253\u5f00\u5e38\u7528\u7684\u5b66\u4e60\u548c\u6821\u56ed\u5de5\u5177\u3002'), self)
        subtitle.setProperty("role", "muted")
        self.vBoxLayout.addWidget(subtitle)

        #
        self.controlLayout = QHBoxLayout()
        self.controlLayout.setContentsMargins(0, 6, 0, 2)

        #
        self.editButton = TogglePushButton(self.tr('\u7f16\u8f91'), self)
        self.editButton.setIcon(DeskIcon("edit", fallback=FIF.EDIT))
        self.editButton.toggled.connect(self.onEditModeToggled)

        #
        self.addButton = PushButton(self.tr('\u6dfb\u52a0\u529f\u80fd'), self)
        self.addButton.setIcon(DeskIcon("add", fallback=FIF.ADD))
        self.addButton.clicked.connect(self.onAddCardClicked)
        self.addButton.hide()  #

        #
        self.resetButton = PushButton(self.tr('\u91cd\u7f6e\u5e03\u5c40'), self)
        self.resetButton.setIcon(DeskIcon("reset", fallback=FIF.SYNC))
        self.resetButton.clicked.connect(self.onResetLayoutClicked)
        self.resetButton.hide()  #

        self.controlLayout.addWidget(self.editButton)
        self.controlLayout.addStretch()
        self.controlLayout.addWidget(self.addButton)
        self.controlLayout.addStretch()
        self.controlLayout.addWidget(self.resetButton)

        #
        self.decrypt_frame = DecryptFrame(self, self)
        self.decrypt_frame.setMaximumWidth(300)
        if accounts.encrypted:
            self.decrypt_frame.setVisible(True)
        else:
            self.decrypt_frame.setVisible(False)
        self.vBoxLayout.addWidget(self.decrypt_frame, alignment=Qt.AlignHCenter)
        accounts.accountDecrypted.connect(self.onAccountDecrypted)
        accounts.accountCleared.connect(self.onAccountDecrypted)

        self.vBoxLayout.addLayout(self.controlLayout)

        #
        self.linkCardView = LinkCardView(self)
        self.setupCards()
        self.loadDefaultCards()

        #
        self.linkCardView.cardOrderChanged.connect(self.onCardOrderChanged)
        self.linkCardView.cardDeleted.connect(self.onCardDeleted)

        self.vBoxLayout.addWidget(self.linkCardView, alignment=Qt.AlignTop)
        self.vBoxLayout.addStretch(1)
        self.vBoxLayout.setSpacing(8)

    def success(self, title, msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.success(title, msg, duration=duration, position=position, parent=parent)
        else:
            self._onlyNotice = InfoBar.success(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent, isClosable=True)

    def warning(self, title, msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.warning(title, msg, duration=duration, position=position, parent=parent)
        else:
            self._onlyNotice = InfoBar.warning(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent, isClosable=True)

    def info(self, title, msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.info(title, msg, duration=duration, position=position, parent=parent)
        else:
            self._onlyNotice = InfoBar.info(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent, isClosable=True)

    def setupCards(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        available_cards = {
            'account': {
                'icon': DeskIcon("account", fallback=FIF.PEOPLE),
                'title': self.tr('\u5f00\u59cb\u4f7f\u7528'),
                'content': self.tr('\u6dfb\u52a0\u4f60\u7684\u7b2c\u4e00\u4e2a\u8d26\u6237'),
                'callback': lambda: self.main_window.switchTo(self.main_window.account_interface)
            },
            'schedule': {
                'icon': DeskIcon("schedule", fallback=FIF.CALENDAR),
                'title': self.tr('\u8bfe\u7a0b\u8868'),
                'content': self.tr('\u67e5\u770b\u4f60\u7684\u6bcf\u5468\u8bfe\u8868'),
                'callback': lambda: self.main_window.switchTo(self.main_window.schedule_interface),
            },
            'attendance': {
                'icon': DeskIcon("attendance", fallback=FIF.CALENDAR),
                'title': self.tr('\u8003\u52e4'),
                'content': self.tr('\u67e5\u770b\u4f60\u7684\u8003\u52e4\u4fe1\u606f'),
                'callback': lambda: self.main_window.switchTo(self.main_window.attendance_interface),
            },
            'score': {
                'icon': DeskIcon("score", fallback=FIF.EDUCATION),
                'title': self.tr('\u6210\u7ee9'),
                'content': self.tr('\u67e5\u770b\u4f60\u5404\u5b66\u671f\u7684\u6210\u7ee9'),
                'callback': lambda: self.main_window.switchTo(self.main_window.score_interface),
            },
            'judge': {
                'icon': DeskIcon("check", fallback=FIF.BOOK_SHELF),
                'title': self.tr('\u8bc4\u6559'),
                'content': self.tr('\u5feb\u901f\u5b8c\u6210\u672c\u5b66\u671f\u8bc4\u6559'),
                'callback': lambda: self.main_window.switchTo(self.main_window.judge_interface),
            },
            'notice': {
                'icon': DeskIcon("bell", fallback=FIF.DICTIONARY),
                'title': self.tr('\u901a\u77e5'),
                'content': self.tr('\u67e5\u770b\u5b66\u6821\u7f51\u7ad9\u7684\u65b0\u901a\u77e5'),
                'callback': lambda: self.main_window.switchTo(self.main_window.notice_interface),
            },
            'empty_room': {
                'icon': DeskIcon("room", fallback=FIF.LAYOUT),
                'title': self.tr('\u7a7a\u95f2\u6559\u5ba4'),
                'content': self.tr('\u67e5\u8be2\u5f53\u524d\u7a7a\u95f2\u7684\u6559\u5ba4'),
                'callback': lambda: self.main_window.switchTo(self.main_window.empty_room_interface),
            },
            "lms" : {
                'icon': DeskIcon("lms", fallback=FIF.DOCUMENT),
                'title': self.tr('\u601d\u6e90\u5b66\u5802'),
                'content': self.tr('\u67e5\u770b\u4f5c\u4e1a\u3001\u8bfe\u4ef6\u4e0e\u8bfe\u7a0b\u56de\u653e'),
                'callback': lambda: self.main_window.switchTo(self.main_window.lms_interface),
            },
            "library": {
                'icon': DeskIcon("library", fallback=FIF.BOOK_SHELF),
                'title': self.tr('\u56fe\u4e66\u9986'),
                'content': self.tr('\u7a7a\u5ea7\u3001\u9884\u7ea6\u3001\u6362\u5ea7\u4e0e\u7b7e\u5230'),
                'callback': lambda: self.main_window.switchTo(self.main_window.library_interface),
            },
            "school_course": {
                'icon': DeskIcon("catalog", fallback=FIF.VIEW),
                'title': self.tr('\u5168\u6821\u8bfe\u7a0b'),
                'content': self.tr('\u68c0\u7d22\u5168\u6821\u5f00\u8bfe\u4fe1\u606f'),
                'callback': lambda: self.main_window.switchTo(self.main_window.school_course_interface),
            },
            "course_selection": {
                'icon': DeskIcon("queue", fallback=FIF.LINK),
                'title': self.tr('\u9009\u8bfe'),
                'content': self.tr('\u67e5\u8be2\u6559\u5b66\u73ed\u3001\u9009\u8bfe\u6e05\u5355\u4e0e\u4efb\u52a1'),
                'callback': lambda: self.main_window.switchTo(self.main_window.course_selection_interface),
            },
            "campus_card": {
                'icon': DeskIcon("card", fallback=FIF.FOLDER),
                'title': self.tr('\u6821\u56ed\u5361'),
                'content': self.tr('\u67e5\u8be2\u4f59\u989d\u4e0e\u6d88\u8d39\u6d41\u6c34'),
                'callback': lambda: self.main_window.switchTo(self.main_window.campus_card_interface),
            },
            "profile": {
                'icon': DeskIcon("profile", fallback=FIF.INFO),
                'title': self.tr('\u5b66\u7c4d\u6863\u6848'),
                'content': self.tr('\u8bc1\u4ef6\u7167\u3001\u4e66\u9662\u4e0e\u8f85\u5bfc\u5458'),
                'callback': lambda: self.main_window.switchTo(self.main_window.profile_interface),
            },
            "fitness": {
                'icon': DeskIcon("fitness", fallback=FIF.SPEED_HIGH),
                'title': self.tr('\u4f53\u6d4b\u67e5\u8be2'),
                'content': self.tr('\u67e5\u8be2\u4f53\u6d4b\u9879\u76ee\u5206\u4e0e\u603b\u8bc4'),
                'callback': lambda: self.main_window.switchTo(self.main_window.fitness_interface),
            },
            "school_calendar": {
                'icon': DeskIcon("day", fallback=FIF.DATE_TIME),
                'title': self.tr('\u6821\u5386'),
                'content': self.tr('\u5b66\u671f\u8d77\u6b62\u4e0e\u8282\u5047\u65e5'),
                'callback': lambda: self.main_window.switchTo(self.main_window.school_calendar_interface),
            }
        }

        validate_card_ids(available_cards.keys())
        self.linkCardView.setAvailableCards(available_cards)

    def loadDefaultCards(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        saved_layout = cfg.get(cfg.cardLayout)

        if saved_layout:
            #
            for card_id in saved_layout:
                self.linkCardView.addCardById(card_id)
        else:
            #
            default_cards = self.default_layout[:]

            #
            if accounts.empty():
                default_cards.insert(0, 'account')

            for card_id in default_cards:
                self.linkCardView.addCardById(card_id)

    @pyqtSlot(bool)
    def onEditModeToggled(self, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.linkCardView.setEditMode(checked)

        #
        self.addButton.setVisible(checked)
        self.resetButton.setVisible(checked)

        if checked:
            self.editButton.setText(self.tr('\u5b8c\u6210\u7f16\u8f91'))
            self.info(
                self.tr('\u7f16\u8f91\u6a21\u5f0f'),
                self.tr('\u73b0\u5728\u53ef\u4ee5\u62d6\u62fd\u5361\u7247\u91cd\u65b0\u6392\u5e8f\uff0c\u6216\u70b9\u51fb\u5220\u9664\u6309\u94ae\u79fb\u9664\u5361\u7247'),
                duration=3000,
                position=InfoBarPosition.TOP,
                parent=self
            )
        else:
            self.editButton.setText(self.tr('\u7f16\u8f91'))
            self.success(
                self.tr('\u4fdd\u5b58\u6210\u529f'),
                self.tr('\u5e03\u5c40\u66f4\u6539\u5df2\u4fdd\u5b58'),
                duration=2000,
                position=InfoBarPosition.TOP,
                parent=self
            )
            #
            self.saveCardSettings()

    @pyqtSlot()
    def onAddCardClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        available_cards = self.linkCardView.getAvailableCardsForAddition()

        if not available_cards:
            self.warning(
                self.tr('\u65e0\u53ef\u6dfb\u52a0\u5361\u7247'),
                self.tr('\u6240\u6709\u529f\u80fd\u5361\u7247\u90fd\u5df2\u6dfb\u52a0\u5230\u4e3b\u754c\u9762'),
                duration=2000,
                position=InfoBarPosition.TOP,
                parent=self
            )
            return

        #
        dialog = CardManagerDialog(available_cards, self)
        dialog.cardsSelected.connect(self.onCardsSelected)
        dialog.exec()

    @pyqtSlot()
    def onResetLayoutClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        cards_to_remove = self.linkCardView._cards[:]
        for card in cards_to_remove:
            self.linkCardView.removeCard(card)

        #
        default_cards = self.default_layout[:]
        if accounts.empty():
            default_cards.insert(0, 'account')  #

        for card_id in default_cards:
            self.linkCardView.addCardById(card_id)

        self.success(
            self.tr('\u91cd\u7f6e\u6210\u529f'),
            self.tr('\u5e03\u5c40\u5df2\u91cd\u7f6e\u4e3a\u9ed8\u8ba4\u8bbe\u7f6e'),
            duration=2000,
            position=InfoBarPosition.TOP,
            parent=self
        )

    @pyqtSlot(list)
    def onCardsSelected(self, card_ids: list):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        added_count = 0
        for card_id in card_ids:
            if self.linkCardView.addCardById(card_id):
                added_count += 1

        if added_count > 0:
            self.success(
                self.tr('\u6dfb\u52a0\u6210\u529f'),
                f"{self.tr('\u5df2\u6dfb\u52a0')} {added_count} {self.tr('\u4e2a\u529f\u80fd\u5361\u7247')}",
                duration=2000,
                position=InfoBarPosition.TOP,
                parent=self
            )

    @pyqtSlot(list)
    def onCardOrderChanged(self, order: list):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        self.saveCardSettings()

    @pyqtSlot(str)
    def onCardDeleted(self, card_id: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.info(
            self.tr('\u5361\u7247\u5df2\u79fb\u9664'),
            self.tr("\u53ef\u901a\u8fc7'\u6dfb\u52a0\u529f\u80fd'\u6309\u94ae\u91cd\u65b0\u6dfb\u52a0"),
            duration=2000,
            position=InfoBarPosition.TOP,
            parent=self
        )

    def saveCardSettings(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        order = self.linkCardView.getCardOrder()
        no_account_default_layout = ['account'] + self.default_layout
        if order == self.default_layout or order == no_account_default_layout:
            #
            cfg.set(cfg.cardLayout, [])
        else:
            cfg.set(cfg.cardLayout, order)

    @pyqtSlot()
    def onAccountDecrypted(self):
        self.decrypt_frame.setVisible(False)


class HomeInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, main_window, parent=None):
        super().__init__(parent)

        self.setObjectName("HomeInterface")
        self.view = HomeFrame(main_window, self)

        self.view.setObjectName("view")

        StyleSheet.HOME_INTERFACE.apply(self)

        self.setWidget(self.view)
        self.setWidgetResizable(True)
