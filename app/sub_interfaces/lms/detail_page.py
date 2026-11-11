from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QTableWidgetItem, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FlowLayout,
    FluentIcon,
    HeaderCardWidget,
    IconWidget,
    PushButton,
    SimpleCardWidget,
    TableWidget,
    TextBrowser,
    TitleLabel, PrimaryPushButton,
)

from lms.models import ActivityType
from .common import (
    ATTACHMENT_ACTION_BUTTON_WIDTH,
    ATTACHMENT_ACTION_COLUMN_WIDTH,
    PageStatus,
    activity_type_text,
    can_preview_as_image,
    create_loading_frame,
    create_retry_frame,
    create_section_title,
    format_live_room,
    format_replay_video_label,
    format_size,
    safe_text,
    set_html_label,
    time_text,
    update_table_height, apply_stretch_and_fixed_column_width,
    apply_stretch_on_first_column,
)

MetaItem = tuple[FluentIcon, str, str]


class DetailDescriptionBrowser(TextBrowser):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.setReadOnly(True)
        self.setOpenExternalLinks(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)

    def setDocumentContent(self, content: str, is_html: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if is_html:
            self.setHtml(content)
        else:
            self.setPlainText(content)
        self._refreshHeight()

    def resizeEvent(self, event) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().resizeEvent(event)
        self._refreshHeight()

    def _refreshHeight(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        viewport_width = self.viewport().width()
        if viewport_width > 0:
            self.document().setTextWidth(float(viewport_width))

        document_height = self.document().size().height()
        frame_height = self.frameWidth() * 2
        margin_height = self.contentsMargins().top() + self.contentsMargins().bottom()
        self.setFixedHeight(max(int(document_height + frame_height + margin_height + 8), 20))


class DetailMetaCard(SimpleCardWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, icon: FluentIcon, title: str, value: str, parent: Optional[QWidget] = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.setObjectName("detailMetaCard")
        self.setMinimumWidth(220)
        self.setMaximumWidth(360)
        self.setFixedHeight(60)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        self.iconWidget = IconWidget(icon, self)
        self.iconWidget.setFixedSize(18, 18)

        self.titleLabel = CaptionLabel(title, self)
        self.titleLabel.setTextColor("#606060", "#d2d2d2")

        self.valueLabel = BodyLabel(value, self)
        self.valueLabel.setWordWrap(True)

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        text_layout.addWidget(self.titleLabel)
        text_layout.addWidget(self.valueLabel)

        layout.addWidget(self.iconWidget, 0, Qt.AlignVCenter)
        layout.addLayout(text_layout, stretch=1)


class LMSDetailPage(QFrame):
    #
    retryRequested = pyqtSignal()
    #
    submissionRequested = pyqtSignal(dict)
    #
    downloadRequested = pyqtSignal(dict)
    #
    previewRequested = pyqtSignal(dict, list)
    #
    replayVideoViewRequested = pyqtSignal(dict)
    #
    relatedLessonRequested = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)
        self.setObjectName("detailPage")
        self._metaCards: list[QWidget] = []
        self._relatedLessonStartTime: Optional[str] = None

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 8, 12, 20)
        layout.setAlignment(Qt.AlignTop)

        self.detailTitleLabel = TitleLabel("-", self)
        self.detailTitleLabel.setWordWrap(True)
        self.detailTitleLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        self.detailMetaHost = QWidget(self)
        self.detailMetaLayout = FlowLayout(self.detailMetaHost, needAni=False)
        self.detailMetaLayout.setContentsMargins(0, 0, 0, 0)
        self.detailMetaLayout.setHorizontalSpacing(12)
        self.detailMetaLayout.setVerticalSpacing(12)

        self.openRelatedLessonButton = PrimaryPushButton(self.tr('\u6253\u5f00\u5bf9\u5e94\u56de\u653e'), self)
        self.openRelatedLessonButton.setVisible(False)
        self.openRelatedLessonButton.clicked.connect(self._onOpenRelatedLessonClicked)

        self.detailDescriptionCard = HeaderCardWidget(self.tr('\u6d3b\u52a8\u8bf4\u660e'), self)
        self.detailDescriptionCard.viewLayout.setContentsMargins(20, 15, 20, 15)
        self.detailDescriptionCard.viewLayout.setSpacing(0)

        self.detailDescriptionLabel = QLabel(self.detailDescriptionCard)
        self.detailDescriptionLabel.setWordWrap(True)
        self.detailDescriptionLabel.setOpenExternalLinks(True)
        self.detailDescriptionLabel.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.detailDescriptionLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.detailDescriptionCard.viewLayout.addWidget(self.detailDescriptionLabel)

        self.detailUploadsTitle = create_section_title(self, self.tr('\u6d3b\u52a8\u9644\u4ef6'))
        self.detailUploadsTitle.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.detailUploadsTitle.setVisible(False)
        self.detailUploadsTable = self._createUploadTable()

        self.detailSubmissionLabel = create_section_title(self, self.tr('\u6bcf\u6b21\u63d0\u4ea4'))
        self.detailSubmissionLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.detailSubmissionTable = TableWidget(self)
        self.detailSubmissionTable.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.detailSubmissionTable.setColumnCount(4)
        self.detailSubmissionTable.setHorizontalHeaderLabels([
            self.tr('\u5f97\u5206'), self.tr('\u63d0\u4ea4\u65f6\u95f4'), self.tr('\u66f4\u65b0\u65f6\u95f4'), self.tr('\u8be6\u60c5')
        ])
        apply_stretch_and_fixed_column_width(self.detailSubmissionTable)
        self.detailSubmissionTable.verticalHeader().setVisible(False)
        self.detailSubmissionTable.setEditTriggers(TableWidget.NoEditTriggers)
        self.detailSubmissionTable.setSelectionMode(TableWidget.SelectionMode.NoSelection)

        self.detailReplayLabel = create_section_title(self, self.tr('\u8bfe\u7a0b\u56de\u653e\u89c6\u9891'))
        self.detailReplayLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.detailReplayTable = TableWidget(self)
        self.detailReplayTable.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.detailReplayTable.setColumnCount(4)
        self.detailReplayTable.setHorizontalHeaderLabels([
            self.tr('\u89c6\u9891'), self.tr('\u6587\u4ef6\u5927\u5c0f'), self.tr('\u5728\u7ebf\u64ad\u653e'), self.tr('\u53e6\u5b58\u4e3a')
        ])
        apply_stretch_on_first_column(self.detailReplayTable)
        self.detailReplayTable.verticalHeader().setVisible(False)
        self.detailReplayTable.setEditTriggers(TableWidget.NoEditTriggers)
        self.detailReplayTable.setSelectionMode(TableWidget.SelectionMode.NoSelection)

        self.detailReplayWarning = CaptionLabel(self.tr('\u8b66\u544a\uff1a\u5728\u7ebf\u64ad\u653e\u89c6\u9891\u4f1a\u6d88\u8017\u5927\u91cf\u6d41\u91cf\uff0c\u8bf7\u786e\u4fdd\u4f60\u8fde\u63a5\u4e86 WLAN \u7f51\u7edc\u3002'), self)

        self.loadingFrame = create_loading_frame(self)
        self.loadingFrame.setVisible(False)

        self.failFrame, retry_button = create_retry_frame(self)
        self.failFrame.setVisible(False)
        retry_button.clicked.connect(self.retryRequested.emit)

        layout.addWidget(self.detailTitleLabel)
        layout.addWidget(self.detailMetaHost)
        layout.addWidget(self.openRelatedLessonButton, alignment=Qt.AlignLeft)
        layout.addWidget(self.detailDescriptionCard)
        layout.addSpacing(4)
        layout.addWidget(self.detailUploadsTitle)
        layout.addWidget(self.detailUploadsTable)
        layout.addWidget(self.detailSubmissionLabel)
        layout.addWidget(self.detailSubmissionTable)
        layout.addWidget(self.detailReplayLabel)
        layout.addWidget(self.detailReplayTable)
        layout.addSpacing(4)
        layout.addWidget(self.detailReplayWarning)
        layout.addWidget(self.loadingFrame)
        layout.addWidget(self.failFrame)

    def _createUploadTable(self) -> TableWidget:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        table = TableWidget(self)
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels([self.tr('\u540d\u79f0'), self.tr('\u5927\u5c0f'), self.tr('\u53e6\u5b58\u4e3a')])
        apply_stretch_on_first_column(table)
        table.verticalHeader().setVisible(False)
        table.setWordWrap(True)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        table.setEditTriggers(TableWidget.NoEditTriggers)
        table.setSelectionMode(TableWidget.SelectionMode.NoSelection)
        return table

    def setPageStatus(self, status: PageStatus) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if status == PageStatus.LOADING:
            self.detailTitleLabel.clear()
            self.loadingFrame.setVisible(True)
            for one in self._normalWidgets():
                one.setVisible(False)
            self.failFrame.setVisible(False)
            return
        if status == PageStatus.ERROR:
            self.loadingFrame.setVisible(False)
            for one in self._normalWidgets():
                one.setVisible(False)
            self.failFrame.setVisible(True)
            return

        self.loadingFrame.setVisible(False)
        for one in self._normalWidgets():
            one.setVisible(True)
        self.detailMetaHost.setVisible(bool(self._metaCards))
        self.openRelatedLessonButton.setVisible(self._relatedLessonStartTime is not None)
        self.detailDescriptionCard.setVisible(bool(self.detailDescriptionLabel.text().strip()))
        self.failFrame.setVisible(False)

    def _normalWidgets(self) -> list[QWidget]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return [
            self.detailMetaHost,
            self.openRelatedLessonButton,
            self.detailDescriptionCard,
            self.detailUploadsTitle,
            self.detailUploadsTable,
            self.detailSubmissionLabel,
            self.detailSubmissionTable,
            self.detailReplayLabel,
            self.detailReplayTable,
            self.detailReplayWarning
        ]

    def setDetail(self, detail: dict, course_name: str, activity_name: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        _ = course_name
        self.detailTitleLabel.setText(activity_name)

        self._setMetaItems(self._buildDetailMetaItems(detail))
        self._setRelatedLessonButton(detail)
        self._setDescriptionContent(self._extractRichText(detail))

        uploads = detail.get("uploads", []) if isinstance(detail.get("uploads"), list) else []
        upload_count = self._populateUploadTable(self.detailUploadsTable, uploads)
        self.detailUploadsTitle.setVisible(upload_count > 0)
        self.detailUploadsTable.setVisible(upload_count > 0)

        submission_rows: list[dict] = []
        submission_list = detail.get("submission_list", {})
        if isinstance(submission_list, dict):
            maybe_rows = submission_list.get("list")
            if isinstance(maybe_rows, list):
                submission_rows = [one for one in maybe_rows if isinstance(one, dict)]
        self._setSubmissionRows(submission_rows)

        replay_rows = detail.get("replay_videos", []) if isinstance(detail.get("replay_videos"), list) else []
        if str(detail.get("type") or "") == ActivityType.LESSON.value:
            replay_rows = [
                one for one in replay_rows
                if isinstance(one, dict) and str(one.get("label") or "") in {"ENCODER", "INSTRUCTOR"}
            ]
        else:
            replay_rows = []
        self._setReplayRows(replay_rows)

    def reset(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.detailTitleLabel.setText("-")
        self._setMetaItems([(FluentIcon.INFO, self.tr('\u63d0\u793a'), self.tr('\u8bf7\u9009\u62e9\u4e00\u4e2a\u6d3b\u52a8\u67e5\u770b\u8be6\u60c5'))])
        self._relatedLessonStartTime = None
        self.openRelatedLessonButton.setVisible(False)
        self._setDescriptionContent(None)
        self.detailUploadsTitle.setVisible(False)
        self._populateUploadTable(self.detailUploadsTable, [])
        self._setSubmissionRows([])
        self._setReplayRows([])
        self.setPageStatus(PageStatus.NORMAL)

    def _setSubmissionRows(self, submissions: list[dict]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        rows = [one for one in submissions if isinstance(one, dict)]
        self.detailSubmissionTable.setRowCount(len(rows))
        for row, sub in enumerate(rows):
            self.detailSubmissionTable.setItem(row, 0, QTableWidgetItem(safe_text(sub.get("score"))))
            self.detailSubmissionTable.setItem(row, 1, QTableWidgetItem(time_text(sub.get("submitted_at"))))
            self.detailSubmissionTable.setItem(row, 2, QTableWidgetItem(time_text(sub.get("updated_at"))))

            detail_btn = PushButton(self.tr('\u67e5\u770b\u8be6\u60c5'), self.detailSubmissionTable)
            detail_btn.clicked.connect(lambda _=False, one=sub: self.submissionRequested.emit(one))
            self.detailSubmissionTable.setCellWidget(row, 3, detail_btn)

        visible = len(rows) > 0
        self.detailSubmissionLabel.setVisible(visible)
        self.detailSubmissionTable.setVisible(visible)
        self.detailSubmissionTable.resizeRowsToContents()
        update_table_height(self.detailSubmissionTable, min_rows=0, min_height=38)

    def _setReplayRows(self, replay_videos: list[dict]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        rows = [one for one in replay_videos if isinstance(one, dict)]
        self.detailReplayTable.setRowCount(len(rows))
        for row, video in enumerate(rows):
            text = format_replay_video_label(video.get("label"))
            self.detailReplayTable.setItem(row, 0, QTableWidgetItem(text))
            self.detailReplayTable.setItem(row, 1, QTableWidgetItem(format_size(video.get("size"))))

            view_btn = PushButton(self.tr('\u5728\u7ebf\u64ad\u653e'), self.detailReplayTable)
            view_btn.clicked.connect(lambda _=False, one=video: self.replayVideoViewRequested.emit(one))
            self.detailReplayTable.setCellWidget(row, 2, view_btn)

            save_btn = PushButton(self.tr('\u53e6\u5b58\u4e3a'), self.detailReplayTable)
            save_btn.clicked.connect(lambda _=False, one=video: self.downloadRequested.emit(one))
            self.detailReplayTable.setCellWidget(row, 3, save_btn)

        visible = len(rows) > 0
        self.detailReplayLabel.setVisible(visible)
        self.detailReplayTable.setVisible(visible)
        self.detailReplayTable.resizeRowsToContents()
        self.detailReplayWarning.setVisible(visible)
        update_table_height(self.detailReplayTable, min_rows=0, min_height=38)

    def _populateUploadTable(self, table: TableWidget, uploads: list[dict]) -> int:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        rows = [one for one in uploads if isinstance(one, dict)]
        table.setRowCount(len(rows))
        table.setColumnWidth(2, ATTACHMENT_ACTION_COLUMN_WIDTH)
        for row, upload in enumerate(rows):
            table.setItem(row, 0, QTableWidgetItem(safe_text(upload.get("name"))))
            table.setItem(row, 1, QTableWidgetItem(format_size(upload.get("size"))))

            actions = QWidget(table)
            action_layout = QHBoxLayout(actions)
            action_layout.setContentsMargins(4, 0, 4, 0)
            action_layout.setSpacing(8)

            if can_preview_as_image(upload):
                preview_btn = PushButton(self.tr('\u9884\u89c8'), actions)
                preview_btn.setFixedWidth(ATTACHMENT_ACTION_BUTTON_WIDTH)
                preview_btn.clicked.connect(lambda checked=False, one=upload, all_rows=rows: self.previewRequested.emit(one, all_rows))
                action_layout.addWidget(preview_btn)
            else:
                spacer = QWidget(actions)
                spacer.setFixedWidth(ATTACHMENT_ACTION_BUTTON_WIDTH)
                action_layout.addWidget(spacer)

            save_btn = PushButton(self.tr('\u53e6\u5b58\u4e3a'), actions)
            save_btn.setFixedWidth(ATTACHMENT_ACTION_BUTTON_WIDTH)
            save_btn.clicked.connect(lambda checked=False, one=upload: self.downloadRequested.emit(one))
            action_layout.addWidget(save_btn)
            action_layout.addStretch(1)
            table.setCellWidget(row, 2, actions)

        table.resizeRowsToContents()
        update_table_height(table, min_rows=0, min_height=38)
        return len(rows)

    def _setMetaItems(self, items: list[MetaItem]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._clearMetaItems()
        for icon, title, value in items:
            card = DetailMetaCard(icon, title, value, self.detailMetaHost)
            self.detailMetaLayout.addWidget(card)
            self._metaCards.append(card)
        self.detailMetaHost.setVisible(bool(items))
        self.detailMetaHost.adjustSize()

    def _setRelatedLessonButton(self, detail: dict) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        lesson_start_time = detail.get("external_live_start_time") or detail.get("start_time")
        is_lecture_live = str(detail.get("type") or "") == ActivityType.LECTURE_LIVE.value
        if is_lecture_live and isinstance(lesson_start_time, str) and lesson_start_time:
            self._relatedLessonStartTime = lesson_start_time
            self.openRelatedLessonButton.setVisible(True)
            return

        self._relatedLessonStartTime = None
        self.openRelatedLessonButton.setVisible(False)

    def _clearMetaItems(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for card in self._metaCards:
            self.detailMetaLayout.removeWidget(card)
            card.deleteLater()
        self._metaCards.clear()

    def _setDescriptionContent(self, rich_text: Optional[str]) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        text = safe_text(rich_text)
        if text == "-":
            self.detailDescriptionLabel.clear()
            self.detailDescriptionLabel.setStyleSheet("")
            self.detailDescriptionCard.setVisible(False)
            return

        has_content = set_html_label(self.detailDescriptionLabel, text)
        self.detailDescriptionCard.setVisible(has_content)

    def _extractRichText(self, detail: dict) -> Optional[str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        type_name = str(detail.get("type") or "")
        if type_name in {ActivityType.HOMEWORK.value, ActivityType.MATERIAL.value}:
            text = safe_text(detail.get("description"))
            return None if text == "-" else text
        return None

    def _buildDetailMetaItems(self, detail: dict) -> list[MetaItem]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        type_name = str(detail.get("type") or "")
        items: list[MetaItem] = []

        if type_name == ActivityType.HOMEWORK.value:
            time_item = self._buildTimeMetaItem(detail.get("start_time"), detail.get("end_time"))
            if time_item is not None:
                items.append((FluentIcon.DATE_TIME, *time_item))

            submit_by_group = detail.get("submit_by_group")
            if isinstance(submit_by_group, bool):
                items.append((
                    FluentIcon.PEOPLE,
                    self.tr('\u63d0\u4ea4\u65b9\u5f0f'),
                    self.tr('\u5c0f\u7ec4') if submit_by_group else self.tr('\u4e2a\u4eba'),
                ))

            self._appendMetaItem(items, FluentIcon.SPEED_HIGH, self.tr('\u6700\u9ad8\u5206'), detail.get("highest_score"))
            self._appendMetaItem(items, FluentIcon.SPEED_OFF, self.tr('\u6700\u4f4e\u5206'), detail.get("lowest_score"))
            self._appendMetaItem(items, FluentIcon.PIE_SINGLE, self.tr('\u5e73\u5747\u5206'), detail.get("average_score"))
            self._appendMetaItem(items, FluentIcon.PEOPLE, self.tr('\u5df2\u6279\u9605\u4eba\u6570'), detail.get("has_score_count"))
            return items

        if type_name == ActivityType.LESSON.value:
            created_text = self._normalizedMetaText(detail.get("created_at"), is_time=True)
            if created_text is not None:
                items.append((FluentIcon.HISTORY, self.tr('\u521b\u5efa\u65f6\u95f4'), created_text))
            return items

        if type_name == ActivityType.MATERIAL.value:
            time_item = self._buildTimeMetaItem(detail.get("start_time"), detail.get("end_time"))
            if time_item is not None:
                items.append((FluentIcon.DATE_TIME, *time_item))
            return items

        if type_name == ActivityType.LECTURE_LIVE.value:
            time_item = self._buildTimeMetaItem(detail.get("start_time"), detail.get("end_time"))
            if time_item is not None:
                items.append((FluentIcon.DATE_TIME, *time_item))

            live_room = format_live_room(detail.get("live_room"))
            if live_room != "-":
                items.append((FluentIcon.VIDEO, self.tr('\u76f4\u64ad\u95f4'), live_room))
            return items

        type_text = activity_type_text(detail.get("type"))
        if type_text != "-":
            items.append((FluentIcon.TAG, self.tr('\u7c7b\u578b'), type_text))

        time_item = self._buildTimeMetaItem(detail.get("start_time"), detail.get("end_time"))
        if time_item is not None:
            items.append((FluentIcon.DATE_TIME, *time_item))
        return items

    def _appendMetaItem(self, items: list[MetaItem], icon: FluentIcon, title: str, value: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        text = self._normalizedMetaText(value)
        if text is not None:
            items.append((icon, title, text))

    def _normalizedMetaText(self, value: object, is_time: bool = False) -> Optional[str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        text = time_text(value) if is_time else safe_text(value)
        return None if text == "-" else text

    def _buildTimeMetaItem(self, start_value: object, end_value: object) -> Optional[tuple[str, str]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        start_text = time_text(start_value)
        end_text = time_text(end_value)

        if start_text != "-" and end_text != "-":
            return self.tr('\u65f6\u95f4'), self.tr("{} ~ {}").format(start_text, end_text)
        if end_text != "-":
            return self.tr('\u622a\u6b62'), end_text
        if start_text != "-":
            return self.tr('\u5f00\u59cb'), start_text
        return None

    def _onOpenRelatedLessonClicked(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if isinstance(self._relatedLessonStartTime, str) and self._relatedLessonStartTime:
            self.relatedLessonRequested.emit(self._relatedLessonStartTime)
