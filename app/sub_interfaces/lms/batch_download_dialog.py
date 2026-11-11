from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QVBoxLayout, QHBoxLayout, QWidget, QFileDialog, QButtonGroup
from qfluentwidgets import MessageBoxBase, BodyLabel, StrongBodyLabel, RadioButton, \
    CheckBox, PushButton, PrimaryPushButton, FluentIcon, LineEdit

from lms.models import ActivityType


class LMSBatchDownloadDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(
        self,
        activity_type: str,
        selected_activities: list[dict],
        course_name: str,
        total_count: int = 0,
        parent=None,
    ):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.activity_type = activity_type
        self.selected_activities = [dict(a) for a in selected_activities if isinstance(a, dict)]
        self.course_name = course_name

        #
        self.layout_mode = "hierarchical"  #
        self.target_dir: Optional[str] = None
        self.download_uploads = True
        self.download_submissions = True
        self.download_marked = False

        self.setupUI(total_count)
        self._connectSignals()

    def setupUI(self, total_count: int):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.contentWidget = QWidget(self)
        self.content_layout = QVBoxLayout(self.contentWidget)
        self.content_layout.setAlignment(Qt.AlignTop)

        #
        self.summaryLabel = BodyLabel(
            self.tr('\u8bfe\u7a0b\uff1a{0}').format(self.course_name),
            self.contentWidget,
        )

        activity_count = len(self.selected_activities)
        self.countLabel = BodyLabel(
            self.tr('\u9009\u4e2d\u6d3b\u52a8 {0} \u4e2a\uff0c\u5171 {1} \u4e2a').format(activity_count, total_count),
            self.contentWidget,
        )

        #
        self.locationGroup = QButtonGroup(self.contentWidget)
        self.flatRadio = RadioButton(self.tr('\u7edf\u4e00\u5b58\u653e'), self.contentWidget)
        self.hierarchicalRadio = RadioButton(self.tr('\u6309\u6d3b\u52a8\u5b58\u653e'), self.contentWidget)
        self.hierarchicalRadio.setChecked(True)
        self.locationGroup.addButton(self.flatRadio)
        self.locationGroup.addButton(self.hierarchicalRadio)

        #
        self.dirLayout = QHBoxLayout()
        self.dirEdit = LineEdit(self.contentWidget)
        self.dirEdit.setPlaceholderText(self.tr('\u9009\u62e9\u76ee\u6807\u76ee\u5f55...'))
        self.dirEdit.setMinimumWidth(280)
        self.dirEdit.setReadOnly(True)
        self.dirButton = PushButton(FluentIcon.FOLDER, self.tr('\u6d4f\u89c8...'), self.contentWidget)
        self.dirLayout.addWidget(self.dirEdit, stretch=1)
        self.dirLayout.addWidget(self.dirButton)

        #
        is_homework = self.activity_type == ActivityType.HOMEWORK.value
        self.optionLabel = StrongBodyLabel(self.tr('\u4e0b\u8f7d\u5185\u5bb9'), self.contentWidget)
        self.uploadCheck = CheckBox(self.tr('\u4f5c\u4e1a\u9644\u4ef6'), self.contentWidget)
        self.submissionCheck = CheckBox(self.tr('\u63d0\u4ea4\u9644\u4ef6'), self.contentWidget)
        self.markedCheck = CheckBox(self.tr('\u6279\u9605\u9644\u4ef6'), self.contentWidget)
        self.uploadCheck.setChecked(True)
        self.submissionCheck.setChecked(True)
        self.optionLabel.setVisible(is_homework)
        self.uploadCheck.setVisible(is_homework)
        self.submissionCheck.setVisible(is_homework)
        self.markedCheck.setVisible(is_homework)

        #
        self.content_layout.addWidget(self.summaryLabel)
        self.content_layout.addWidget(self.countLabel)

        self.content_layout.addSpacing(12)
        self.content_layout.addWidget(StrongBodyLabel(self.tr('\u4e0b\u8f7d\u4f4d\u7f6e'), self.contentWidget))
        self.content_layout.addWidget(self.flatRadio)
        self.content_layout.addWidget(self.hierarchicalRadio)

        self.content_layout.addSpacing(8)
        self.content_layout.addLayout(self.dirLayout)

        if is_homework:
            self.content_layout.addSpacing(12)
            self.content_layout.addWidget(self.optionLabel)
            self.content_layout.addWidget(self.uploadCheck)
            self.content_layout.addWidget(self.submissionCheck)
            self.content_layout.addWidget(self.markedCheck)

        self.viewLayout.addWidget(self.contentWidget)
        self.viewLayout.setSpacing(0)
        self.viewLayout.setContentsMargins(12, 12, 12, 12)
        self.viewLayout.setSizeConstraint(QVBoxLayout.SetFixedSize)

        self.yesButton.setText(self.tr('\u5f00\u59cb\u4e0b\u8f7d'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))
        self.buttonGroup.setVisible(True)

    def _connectSignals(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.flatRadio.toggled.connect(
            lambda checked: self._onLocationChanged("flat" if checked else self.layout_mode)
        )
        self.hierarchicalRadio.toggled.connect(
            lambda checked: self._onLocationChanged("hierarchical" if checked else self.layout_mode)
        )
        self.dirButton.clicked.connect(self._onBrowseDir)
        self.uploadCheck.stateChanged.connect(self._onCheckChanged)
        self.submissionCheck.stateChanged.connect(self._onCheckChanged)
        self.markedCheck.stateChanged.connect(self._onCheckChanged)

    def validate(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.target_dir:
            self.dirEdit.setError(True)
            self.dirEdit.setFocus()
            return False
        return True

    def _onLocationChanged(self, mode: str):
        self.layout_mode = mode

    def _onBrowseDir(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        directory = QFileDialog.getExistingDirectory(
            self, self.tr('\u9009\u62e9\u4e0b\u8f7d\u76ee\u5f55'), self.dirEdit.text() or ""
        )
        if directory:
            self.target_dir = directory
            self.dirEdit.setText(directory)
            self.dirEdit.setError(False)

    def _onCheckChanged(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.download_uploads = self.uploadCheck.isChecked()
        self.download_submissions = self.submissionCheck.isChecked()
        self.download_marked = self.markedCheck.isChecked()
