# coding:utf-8
from PyQt5.QtCore import Qt, pyqtSignal, QMimeData, QPoint
from PyQt5.QtGui import QIcon, QDrag, QPainter, QPixmap
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from qfluentwidgets import IconWidget, ScrollArea, FluentIconBase, FlowLayout, FluentIcon, ToolButton
from ..utils.style_sheet import StyleSheet
from ..design.icons import DeskIcon


class LinkCard(QFrame):
    cardClicked = pyqtSignal()
    cardDeleted = pyqtSignal()

    def __init__(self, icon: str | FluentIconBase | QIcon, title, content, parent=None, card_id=None):
        super().__init__(parent=parent)
        self.card_id = card_id or title  #
        self.setFixedSize(248, 76)
        self.iconWidget = IconWidget(icon, self)
        self.titleLabel = QLabel(title, self)
        self.contentLabel = QLabel(content, self)
        self.contentLabel.setWordWrap(True)

        #
        self._edit_mode = False
        self._drag_start_position = QPoint()

        #
        self.deleteButton = ToolButton(DeskIcon("close", fallback=FluentIcon.CLOSE), self)
        self.deleteButton.setFixedSize(24, 24)
        self.deleteButton.clicked.connect(self.cardDeleted.emit)
        self.deleteButton.hide()

        self.__initWidget()

    def __initWidget(self):
        self.setCursor(Qt.PointingHandCursor)

        self.iconWidget.setFixedSize(22, 22)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 28, 8)
        row.setSpacing(12)
        row.addWidget(self.iconWidget, 0, Qt.AlignVCenter)
        labels = QVBoxLayout()
        labels.setSpacing(3)
        labels.addWidget(self.titleLabel)
        labels.addWidget(self.contentLabel)
        row.addLayout(labels, 1)

        self.titleLabel.setObjectName('titleLabel')
        self.contentLabel.setObjectName('contentLabel')

        #
        self.deleteButton.move(self.width() - 30, 6)

    def setEditMode(self, edit_mode: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._edit_mode = edit_mode
        if edit_mode:
            self.setCursor(Qt.OpenHandCursor)
            self.deleteButton.show()
        else:
            self.setCursor(Qt.PointingHandCursor)
            self.deleteButton.hide()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_position = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton):
            return

        if not self._edit_mode:
            return

        #
        drag = QDrag(self)
        mimeData = QMimeData()
        mimeData.setText(self.card_id)  #
        drag.setMimeData(mimeData)

        #
        pixmap = QPixmap(self.size())
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setOpacity(0.7)
        self.render(painter)
        painter.end()
        drag.setPixmap(pixmap)
        drag.setHotSpot(self._drag_start_position)

        #
        self.setCursor(Qt.ClosedHandCursor)
        drag.exec_(Qt.MoveAction)
        self.setCursor(Qt.OpenHandCursor if self._edit_mode else Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if not self._edit_mode:  #
            self.cardClicked.emit()


class LinkCardView(ScrollArea):
    """ Link card view """
    cardOrderChanged = pyqtSignal(list)  #
    cardDeleted = pyqtSignal(str)  #

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = QWidget(self)
        self.flowLayout = FlowLayout(self.view)

        self.flowLayout.setContentsMargins(0, 0, 0, 0)
        self.flowLayout.setSpacing(8)
        self.flowLayout.setAlignment(Qt.AlignLeft)
        self.setMinimumHeight(290)

        #
        self._edit_mode = False
        self._cards = []  #
        self._available_cards = {}  #

        #
        self.setAcceptDrops(True)
        self.view.setAcceptDrops(True)

        self.setWidget(self.view)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.view.setObjectName('view')
        StyleSheet.LINK_CARD.apply(self)

    def setAvailableCards(self, available_cards: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._available_cards = available_cards

    def addCard(self, card: LinkCard):
        """ add link card """
        self.flowLayout.addWidget(card)
        self._cards.append(card)
        card.cardDeleted.connect(lambda: self._onCardDeleted(card))
        #
        card.setEditMode(self._edit_mode)

    def removeCard(self, card: LinkCard):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if card in self._cards:
            self.flowLayout.removeWidget(card)
            self._cards.remove(card)
            self.flowLayout.update()
            card.deleteLater()

    def setEditMode(self, edit_mode: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._edit_mode = edit_mode
        for card in self._cards:
            card.setEditMode(edit_mode)

    def _onCardDeleted(self, card: LinkCard):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.removeCard(card)
        self.cardDeleted.emit(card.card_id)
        self._updateCardOrder()

    def getCardOrder(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return [card.card_id for card in self._cards]

    def setCardOrder(self, card_ids: list):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        for card in self._cards[:]:
            self.flowLayout.removeWidget(card)

        #
        new_cards = []
        for card_id in card_ids:
            for card in self._cards:
                if card.card_id == card_id:
                    self.flowLayout.addWidget(card)
                    new_cards.append(card)
                    break

        self._cards = new_cards

    def addCardById(self, card_id: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if card_id not in self._available_cards:
            return False

        #
        for card in self._cards:
            if card.card_id == card_id:
                return False

        card_def = self._available_cards[card_id]
        card = LinkCard(
            card_def['icon'],
            card_def['title'],
            card_def['content'],
            parent=self,
            card_id=card_id
        )

        #
        if 'callback' in card_def:
            card.cardClicked.connect(card_def['callback'])

        self.addCard(card)
        self._updateCardOrder()
        return True

    def _updateCardOrder(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        order = self.getCardOrder()
        self.cardOrderChanged.emit(order)

    def dragEnterEvent(self, event):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.mimeData().hasText() and self._edit_mode:
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if event.mimeData().hasText() and self._edit_mode:
            event.acceptProposedAction()

    def dropEvent(self, event):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self._edit_mode:
            return

        card_id = event.mimeData().text()
        drop_position = event.pos()

        #
        dragged_card = None
        for card in self._cards:
            if card.card_id == card_id:
                dragged_card = card
                break

        if not dragged_card:
            return

        #
        insert_index = self._calculateInsertIndex(drop_position)

        #
        self._rearrangeCards(dragged_card, insert_index)

        event.acceptProposedAction()
        self._updateCardOrder()

    def _calculateInsertIndex(self, drop_position):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        view_position = self.mapToGlobal(drop_position)
        view_position = self.view.mapFromGlobal(view_position)

        #
        min_distance = float('inf')
        insert_index = len(self._cards)

        for i, card in enumerate(self._cards):
            card_center = card.geometry().center()
            distance = (card_center - view_position).manhattanLength()

            if distance < min_distance:
                min_distance = distance
                #
                if view_position.x() < card_center.x():
                    insert_index = i
                else:
                    insert_index = i + 1

        return insert_index

    def _rearrangeCards(self, dragged_card, insert_index):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        current_index = self._cards.index(dragged_card)

        #
        if current_index == insert_index or (current_index == insert_index - 1):
            return

        #
        self.flowLayout.removeWidget(dragged_card)

        #
        self._cards.pop(current_index)

        #
        if current_index < insert_index:
            insert_index -= 1

        #
        self._cards.insert(insert_index, dragged_card)

        #
        self._rebuildLayout()

    def _rebuildLayout(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        for card in self._cards:
            self.flowLayout.removeWidget(card)

        #
        for card in self._cards:
            self.flowLayout.addWidget(card)
        self.flowLayout.update()

    def getAvailableCardsForAddition(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        current_ids = {card.card_id for card in self._cards}
        available = {}

        for card_id, card_def in self._available_cards.items():
            if card_id not in current_ids:
                available[card_id] = card_def

        return available
