from datetime import datetime

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QActionGroup, QFrame, QHBoxLayout, QVBoxLayout, QWidget, QSizePolicy
from qfluentwidgets import Action, BodyLabel, CheckableMenu, FlowLayout, FluentIcon, MenuIndicatorType, Pivot, \
    TransparentDropDownPushButton, PushButton, PrimaryPushButton, StrongBodyLabel

from lms.models import ActivityType
from app.cards.lms_activity_card import LMSActivityCard
from .common import PageStatus, create_loading_frame, create_retry_frame


class LMSActivityPage(QFrame):
    #
    activitySelected = pyqtSignal(int, str)
    #
    activityTypeChanged = pyqtSignal(str)
    #
    retryRequested = pyqtSignal()
    #
    batchDownloadRequested = pyqtSignal(list)

    def __init__(self, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.setObjectName("activityPage")
        self.activity_type_filter = ActivityType.HOMEWORK.value
        self._activities: list[dict] = []
        self._filtered_activities: list[dict] = []
        self._activity_cards: list[QWidget] = []
        self._selection_mode = False
        self._selected_activity_ids: set[int] = set()

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignTop)

        #
        self.topBar = QFrame(self)
        self.topBarLayout = QHBoxLayout(self.topBar)
        self.topBarLayout.setContentsMargins(0, 0, 0, 0)
        self.topBarLayout.setSpacing(12)

        self.activityTypePivot = Pivot(self)
        self.activityTypePivot.addItem(ActivityType.HOMEWORK.value, self.tr('\u4f5c\u4e1a'), onClick=lambda: self._onActivityTypeChanged(ActivityType.HOMEWORK.value))
        self.activityTypePivot.addItem(ActivityType.MATERIAL.value, self.tr('\u8d44\u6599'), onClick=lambda: self._onActivityTypeChanged(ActivityType.MATERIAL.value))
        self.activityTypePivot.addItem(ActivityType.LESSON.value, self.tr('\u8bfe\u7a0b\u56de\u653e'), onClick=lambda: self._onActivityTypeChanged(ActivityType.LESSON.value))
        self.activityTypePivot.addItem(ActivityType.LECTURE_LIVE.value, self.tr('\u76f4\u64ad'), onClick=lambda: self._onActivityTypeChanged(ActivityType.LECTURE_LIVE.value))
        self.activityTypePivot.setCurrentItem(self.activity_type_filter)

        self.sortButton = TransparentDropDownPushButton(FluentIcon.SYNC, self.tr('\u6392\u5e8f\u65b9\u5f0f'), self.topBar)
        self.sortButton.setFixedHeight(34)
        self.sortButton.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.sortButton.setVisible(False)

        self.lessonSortGroup = QActionGroup(self)
        self.lessonTimeAscAction = Action(FluentIcon.UP, self.tr('\u65f6\u95f4 \u524d\u2192\u540e'), self, checkable=True)
        self.lessonTimeDescAction = Action(FluentIcon.DOWN, self.tr('\u65f6\u95f4 \u540e\u2192\u524d'), self, checkable=True)
        self.lessonSortGroup.addAction(self.lessonTimeAscAction)
        self.lessonSortGroup.addAction(self.lessonTimeDescAction)
        self.lessonTimeDescAction.setChecked(True)

        self.lessonTimeAscAction.triggered.connect(self._onSortChanged)
        self.lessonTimeDescAction.triggered.connect(self._onSortChanged)

        self.sortMenu = CheckableMenu(parent=self, indicatorType=MenuIndicatorType.RADIO)
        self.sortMenu.addActions([self.lessonTimeAscAction, self.lessonTimeDescAction])
        self.sortButton.setMenu(self.sortMenu)

        #
        self.selectButton = PushButton(self.tr('\u9009\u62e9'), self.topBar)
        self.selectButton.setFixedWidth(80)
        self.selectButton.clicked.connect(self._enterSelectionMode)

        self.cancelSelectButton = PushButton(self.tr('\u53d6\u6d88\u9009\u62e9'), self.topBar)
        self.cancelSelectButton.setFixedWidth(80)
        self.cancelSelectButton.setVisible(False)
        self.cancelSelectButton.clicked.connect(self._exitSelectionMode)

        self.topBarLayout.addWidget(self.activityTypePivot, stretch=1)
        self.topBarLayout.addWidget(self.selectButton)
        self.topBarLayout.addWidget(self.cancelSelectButton)

        #
        self.selectionBar = QFrame(self)
        self.selectionBar.setVisible(False)
        self.selectionBarLayout = QHBoxLayout(self.selectionBar)
        self.selectionBarLayout.setContentsMargins(0, 6, 0, 6)
        self.selectionBarLayout.setSpacing(12)

        self.selectAllCheck = PushButton(self.tr('\u5168\u9009'), self.selectionBar)
        self.selectAllCheck.setFixedWidth(80)
        self.selectAllCheck.clicked.connect(self._onSelectAllClicked)

        self.batchDownloadButton = PrimaryPushButton(self.tr('\u6279\u91cf\u4e0b\u8f7d'), self.selectionBar)
        self.batchDownloadButton.setEnabled(False)
        self.batchDownloadButton.clicked.connect(self._onBatchDownloadClicked)

        self.selectionInfoLabel = StrongBodyLabel("", self.selectionBar)
        self.selectionInfoLabel.setVisible(False)

        self.selectionBarLayout.addWidget(self.selectAllCheck)
        self.selectionBarLayout.addWidget(self.batchDownloadButton)
        self.selectionBarLayout.addStretch(1)
        self.selectionBarLayout.addWidget(self.selectionInfoLabel)

        #
        self.cardHost = QWidget(self)
        self.flowLayout = FlowLayout(self.cardHost, needAni=False)
        self.flowLayout.setContentsMargins(0, 0, 0, 0)
        self.flowLayout.setVerticalSpacing(16)
        self.flowLayout.setHorizontalSpacing(16)

        self.loadingFrame = create_loading_frame(self)
        self.loadingFrame.setVisible(False)

        self.failFrame, retry_button = create_retry_frame(self)
        self.failFrame.setVisible(False)
        retry_button.clicked.connect(self.retryRequested.emit)

        #
        layout.addWidget(self.topBar)
        layout.addWidget(self.selectionBar)
        layout.addWidget(self.sortButton, alignment=Qt.AlignHCenter)
        layout.addWidget(self.cardHost)
        layout.addWidget(self.loadingFrame)
        layout.addWidget(self.failFrame)

    def setPageStatus(self, status: PageStatus):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if status == PageStatus.LOADING:
            self.loadingFrame.setVisible(True)
            self.cardHost.setVisible(False)
            self.failFrame.setVisible(False)
            return
        if status == PageStatus.ERROR:
            self.loadingFrame.setVisible(False)
            self.cardHost.setVisible(False)
            self.failFrame.setVisible(True)
            return

        self.loadingFrame.setVisible(False)
        self.cardHost.setVisible(True)
        self.failFrame.setVisible(False)

    def setActivities(self, activities: list[dict]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._activities = activities if isinstance(activities, list) else []
        self.filterActivities(self.activity_type_filter)

    def upsertActivities(self, activities: list[dict]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        updates = [one for one in activities if isinstance(one, dict)]
        if not updates:
            return

        index_by_id: dict[int, int] = {}
        for index, activity in enumerate(self._activities):
            activity_id = activity.get("id") if isinstance(activity, dict) else None
            if isinstance(activity_id, int):
                index_by_id[activity_id] = index

        changed = False
        for activity in updates:
            activity_id = activity.get("id")
            if not isinstance(activity_id, int):
                continue
            old_index = index_by_id.get(activity_id)
            if old_index is None:
                self._activities.append(activity)
                index_by_id[activity_id] = len(self._activities) - 1
            else:
                self._activities[old_index] = activity
            changed = True

        if not changed:
            return

        self.filterActivities(self.activity_type_filter)

    def getActivitiesSnapshot(self) -> list[dict]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return [one for one in self._activities if isinstance(one, dict)]

    def getSelectedActivities(self) -> list[dict]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return [
            one for one in self._filtered_activities
            if isinstance(one, dict) and one.get("id") in self._selected_activity_ids
        ]

    def filterActivities(self, key: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        filtered = [one for one in self._activities if str(one.get("type") or "") == key]
        self._filtered_activities = self._sortActivities(filtered, key)
        self._updateSortButtonVisibility(key)
        self._rebuildActivityCards()

    def setCurrentActivityType(self, key: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.activity_type_filter = key
        self.activityTypePivot.setCurrentItem(key)
        self.filterActivities(key)

    def clearData(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._exitSelectionMode()
        self._activities = []
        self._filtered_activities = []
        self._clearActivityCards()
        self._updateSortButtonVisibility(self.activity_type_filter)

    def reset(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.activity_type_filter = ActivityType.HOMEWORK.value
        self.activityTypePivot.setCurrentItem(self.activity_type_filter)
        self.lessonTimeDescAction.setChecked(True)
        self.clearData()
        self.setPageStatus(PageStatus.NORMAL)

    def setInteractionEnabled(self, enabled: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.cardHost.setEnabled(enabled)

    def _enterSelectionMode(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._selection_mode = True
        self.selectButton.setVisible(False)
        self.cancelSelectButton.setVisible(True)
        self.selectionBar.setVisible(True)
        self.sortButton.setVisible(False)
        #
        for card in self._activity_cards:
            if isinstance(card, LMSActivityCard):
                card.setSelectionMode(True)
        self._updateSelectionUI()

    def _exitSelectionMode(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._selection_mode = False
        self._selected_activity_ids.clear()
        self.selectButton.setVisible(True)
        self.cancelSelectButton.setVisible(False)
        self.selectionBar.setVisible(False)
        self.batchDownloadButton.setEnabled(False)
        self.selectionInfoLabel.setVisible(False)
        self._updateSortButtonVisibility(self.activity_type_filter)
        #
        for card in self._activity_cards:
            if isinstance(card, LMSActivityCard):
                card.setSelectionMode(False)

    def _updateSelectionUI(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        count = len(self._selected_activity_ids)
        total = len([c for c in self._activity_cards if isinstance(c, LMSActivityCard) and c.activity_id is not None])

        self.batchDownloadButton.setEnabled(count > 0)
        if count > 0:
            self.selectionInfoLabel.setText(self.tr('\u5df2\u9009\u62e9 {0} / {1} \u4e2a\u6d3b\u52a8').format(count, total))
            self.selectionInfoLabel.setVisible(True)
        else:
            self.selectionInfoLabel.setText(self.tr('\u5171 {0} \u4e2a\u6d3b\u52a8').format(total))
            self.selectionInfoLabel.setVisible(True)

        #
        all_selected = count == total if total > 0 else False
        self.selectAllCheck.setText(self.tr('\u53d6\u6d88\u5168\u9009') if all_selected else self.tr('\u5168\u9009'))

    def _onSelectAllClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        total = len([c for c in self._activity_cards if isinstance(c, LMSActivityCard) and c.activity_id is not None])
        all_selected = len(self._selected_activity_ids) == total if total > 0 else False

        if all_selected:
            #
            self._selected_activity_ids.clear()
            for card in self._activity_cards:
                if isinstance(card, LMSActivityCard):
                    card.setChecked(False)
        else:
            #
            self._selected_activity_ids = {
                card.activity_id for card in self._activity_cards
                if isinstance(card, LMSActivityCard) and card.activity_id is not None
            }
            for card in self._activity_cards:
                if isinstance(card, LMSActivityCard):
                    card.setChecked(True)

        self._updateSelectionUI()

    def _onCardCheckedChanged(self, activity_id: int, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if checked:
            self._selected_activity_ids.add(activity_id)
        else:
            self._selected_activity_ids.discard(activity_id)
        self._updateSelectionUI()

    def _onActivityClicked(self, activity: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._selection_mode:
            #
            activity_id = activity.get("id") if isinstance(activity, dict) else None
            for card in self._activity_cards:
                if isinstance(card, LMSActivityCard) and card.activity_id == activity_id:
                    card.setChecked(not card.isChecked())
                    return
            return

        if not isinstance(activity, dict):
            return
        activity_id = activity.get("id")
        if not isinstance(activity_id, int):
            return
        self.activitySelected.emit(activity_id, str(activity.get("title") or "-"))

    def _onBatchDownloadClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        selected = self.getSelectedActivities()
        if not selected:
            return
        self.batchDownloadRequested.emit(selected)

    def _onActivityTypeChanged(self, key: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._exitSelectionMode()
        self.activity_type_filter = key
        self.filterActivities(key)
        self.activityTypeChanged.emit(key)

    def _onSortChanged(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.filterActivities(self.activity_type_filter)

    def _updateSortButtonVisibility(self, key: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._selection_mode:
            self.sortButton.setVisible(False)
        else:
            self.sortButton.setVisible(key == ActivityType.LESSON.value)

    def _sortActivities(self, activities: list[dict], key: str) -> list[dict]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if key != ActivityType.LESSON.value:
            return list(activities)

        valid_items: list[tuple[datetime, dict]] = []
        invalid_items: list[dict] = []
        for activity in activities:
            sort_time = self._activitySortTime(activity)
            if sort_time is None:
                invalid_items.append(activity)
                continue
            valid_items.append((sort_time, activity))

        valid_items.sort(key=lambda item: item[0], reverse=self.lessonTimeDescAction.isChecked())
        return [activity for _, activity in valid_items] + invalid_items

    @staticmethod
    def _activitySortTime(activity: dict) -> datetime | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for value in (activity.get("start_time"), activity.get("created_at"), activity.get("updated_at")):
            if not isinstance(value, str) or not value:
                continue
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                continue
        return None

    def _clearActivityCards(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for card in self._activity_cards:
            self.flowLayout.removeWidget(card)
            card.deleteLater()
        self._activity_cards.clear()

    def _rebuildActivityCards(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._clearActivityCards()

        #
        if not self._filtered_activities:
            label = BodyLabel(self.tr('\u5f53\u524d\u5206\u7c7b\u4e0b\u6682\u65e0\u5185\u5bb9'), self.cardHost)
            self.flowLayout.addWidget(label)
            self._activity_cards.append(label)
            return

        for activity in self._filtered_activities:
            card = LMSActivityCard(activity, self.cardHost)
            card.checkedChanged.connect(self._onCardCheckedChanged)
            card.clicked.connect(lambda _=False, one=activity: self._onActivityClicked(one))

            #
            if self._selection_mode:
                card.setSelectionMode(True)
                if isinstance(activity, dict) and activity.get("id") in self._selected_activity_ids:
                    card.setChecked(True)

            self.flowLayout.addWidget(card)
            self._activity_cards.append(card)

        self.cardHost.adjustSize()
