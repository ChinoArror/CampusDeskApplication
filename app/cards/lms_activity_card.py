from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout
from qfluentwidgets import CardWidget, IconWidget, BodyLabel, CaptionLabel, FluentIcon, CheckBox

from lms.models import ActivityType


class LMSActivityCard(CardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    checkedChanged = pyqtSignal(int, bool)  # activity_id, checked

    def __init__(self, activity: dict, parent=None):
        super().__init__(parent)

        self._activity = activity if isinstance(activity, dict) else {}
        self.activity_id = self._activity.get("id")
        self.activity_title = str(self._activity.get("title") or "-")
        self.activity_type = str(self._activity.get("type") or "")
        self._checked = False

        self.setFixedWidth(370)

        self.checkBox = CheckBox(self)
        self.checkBox.setFixedWidth(24)
        self.checkBox.setVisible(False)
        self.checkBox.stateChanged.connect(self._onCheckBoxChanged)

        self.iconWidget = IconWidget(self._iconForType(self.activity_type), self)
        self.iconWidget.setFixedSize(30, 30)

        self.titleLabel = BodyLabel(self.activity_title, self)
        self.titleLabel.setWordWrap(True)
        self.titleLabel.setToolTip(self.activity_title)

        self.metaLabel = CaptionLabel(self._metaText(), self)
        self.metaLabel.setTextColor("#606060", "#d2d2d2")

        self.hBoxLayout = QHBoxLayout(self)
        self.hBoxLayout.setContentsMargins(20, 14, 14, 14)
        self.hBoxLayout.setSpacing(8)
        self.hBoxLayout.addWidget(self.checkBox, 0, Qt.AlignVCenter)
        self.hBoxLayout.addWidget(self.iconWidget, 0, Qt.AlignVCenter)

        self.vBoxLayout = QVBoxLayout()
        self.vBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.vBoxLayout.setSpacing(4)
        self.vBoxLayout.addWidget(self.titleLabel)
        self.vBoxLayout.addWidget(self.metaLabel)
        self.vBoxLayout.addStretch(1)

        self.hBoxLayout.addLayout(self.vBoxLayout, stretch=1)

    def setSelectionMode(self, enabled: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        can_select = enabled and self.activity_type != ActivityType.LECTURE_LIVE.value
        self.checkBox.setVisible(can_select)
        if not can_select:
            self.setChecked(False)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool):
        self.checkBox.setChecked(checked)

    def _onCheckBoxChanged(self, state: int):
        self._checked = state == Qt.Checked
        if self.activity_id is not None:
            self.checkedChanged.emit(self.activity_id, self._checked)

    @staticmethod
    def _iconForType(activity_type: str):
        mapping = {
            ActivityType.HOMEWORK.value: FluentIcon.DICTIONARY,
            ActivityType.MATERIAL.value: FluentIcon.FOLDER,
            ActivityType.LESSON.value: FluentIcon.PLAY,
            ActivityType.LECTURE_LIVE.value: FluentIcon.RINGER,
        }
        return mapping.get(activity_type, FluentIcon.DOCUMENT)

    def _metaText(self) -> str:
        from app.sub_interfaces.lms.common import time_text
        if self.activity_type == ActivityType.HOMEWORK.value:
            start = time_text(self._activity.get("start_time"))
            end = time_text(self._activity.get("end_time"))
            if start != "-" and end != "-":
                return self.tr('\u65f6\u95f4\uff1a{} ~ {}').format(start, end)
            if end != "-":
                return self.tr('\u622a\u6b62\uff1a{}').format(end)
            if start != "-":
                return self.tr('\u5f00\u59cb\uff1a{}').format(start)
            return self.tr('\u65f6\u95f4\uff1a\u672a\u77e5')

        created = time_text(self._activity.get("created_at"))
        return self.tr('\u521b\u5efa\u65f6\u95f4\uff1a{}').format(created)
