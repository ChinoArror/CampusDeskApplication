"""Execution activity: unified operation records with filters, details and an All logs window (A01-A07).

Both the page and the All logs window are views of `activity.records`:
feature, time-range and keyword predicates are applied by the provider over
the retained history before the page limit. The page shows the latest 50
matching records and refreshes while visible without losing the selection
or scroll position. All logs is a separate top-level frameless window with
its own filters and lazy paging; closing it does not affect any scheduler.
"""

from __future__ import annotations

from datetime import datetime, time as day_time, timedelta, timezone

from PyQt5.QtCore import QDate, QPoint, Qt, QTimer
from PyQt5.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMenu, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from .service_pages import FactGrid, ServicePage, cell, data_table, local_time, section, show
from .datetime_picker import CompactDateEdit
from .theme import Color, polish_controls
from .widgets import make_field, muted_label, styled_button

RANGES = (("Any time", None), ("Last hour", timedelta(hours=1)), ("Last 24 hours", timedelta(days=1)),
          ("Last 7 days", timedelta(days=7)), ("Last 30 days", timedelta(days=30)), ("Custom dates", "custom"))
STATUS_TONES = {"Completed": "positive", "Verified": "positive", "Vacancy found": "positive", "Failed": "negative",
                "Rejected": "negative", "Needs review": "caution", "Unknown": "caution", "Running": "caution",
                "Skipped": "muted", "No vacancy": "muted", "Cancelled": "muted"}
LIVE_MS = 3000


def elapsed(ms):
    if ms is None:
        return "—"
    return f"{ms} ms" if ms < 1000 else f"{ms / 1000:.1f} s"


class FeaturePicker(QToolButton):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setPopupMode(QToolButton.InstantPopup)
        self.setAccessibleName("Features")
        self.menu = QMenu(self)
        self.setMenu(self.menu)
        self.sources = []
        self.selected: list[str] = []
        self._sync()

    def set_sources(self, sources):
        self.sources = sources
        self.menu.clear()
        everything = self.menu.addAction("All features")
        everything.triggered.connect(self.clear_selection)
        self.menu.addSeparator()
        for source in sources:
            action = self.menu.addAction(source["label"])
            action.setCheckable(True)
            action.setChecked(source["id"] in self.selected)
            action.toggled.connect(lambda checked, key=source["id"]: self._toggle(key, checked))
        self._sync()

    def clear_selection(self):
        self.selected = []
        for action in self.menu.actions():
            action.blockSignals(True)
            action.setChecked(False)
            action.blockSignals(False)
        self._sync()
        self.view.search_now()

    def select(self, keys):
        self.selected = list(keys)
        self.set_sources(self.sources)

    def _toggle(self, key, checked):
        if checked and key not in self.selected:
            self.selected.append(key)
        elif not checked and key in self.selected:
            self.selected.remove(key)
        self._sync()
        self.view.search_now()

    def _sync(self):
        labels = {source["id"]: source["label"] for source in self.sources}
        if not self.selected:
            self.setText("All features")
        elif len(self.selected) == 1:
            self.setText(labels.get(self.selected[0], self.selected[0]))
        else:
            self.setText(f"{len(self.selected)} features")
        self.setToolTip("\n".join(labels.get(key, key) for key in self.selected) or "Every feature")


class ActivityView(QWidget):
    """Filters, results table and detail panel; `mode` is "page" (50 per page) or "all" (lazy history)."""

    def __init__(self, page, mode="page"):
        super().__init__()
        self.page = page
        self.window = page.window
        self.mode = mode
        self.generation = 0
        self.items = []
        self.cursor = None
        self.history = []
        self.next_cursor = None
        self.total = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.features = FeaturePicker(self)
        self.range = QComboBox()
        self.range.setAccessibleName("Time range")
        for label, value in RANGES:
            self.range.addItem(label, value)
        self.range.currentIndexChanged.connect(self._range_changed)
        today = QDate.currentDate()
        self.from_date = CompactDateEdit(today.addDays(-7))
        self.to_date = CompactDateEdit(today)
        for edit, name in ((self.from_date, "From date"), (self.to_date, "To date")):
            edit.setDisplayFormat("yyyy-MM-dd")
            edit.setAccessibleName(name)
            edit.setMinimumWidth(130)
            edit.setToolTip("Dates in this computer's time zone; the To date is included")
            edit.hide()
        self.search = make_field("Search target, status or message", "search")
        self.search.setAccessibleName("Search activity")
        self.search.returnPressed.connect(self.search_now)
        self.search_button = styled_button("Search", "search", "primary")
        self.search_button.clicked.connect(self.search_now)
        self.reset_button = styled_button("Reset", "reset", tooltip="Clear every filter")
        self.reset_button.clicked.connect(self.reset)
        for widget in (self.features, self.range, self.from_date, self.to_date):
            bar.addWidget(widget)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.search_button)
        bar.addWidget(self.reset_button)
        layout.addLayout(bar)
        self.scope = muted_label("")
        self.scope.setAccessibleName("Activity scope")
        layout.addWidget(self.scope)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.table = data_table(["Time", "Feature", "Operation", "Target", "Status", "Elapsed", "Result"], stretch=6)
        self.table.setAccessibleName("Activity records" if mode == "page" else "All retained activity")
        header = self.table.horizontalHeader()
        for column, width in ((1, 112), (2, 82), (3, 150)):
            header.setSectionResizeMode(column, header.Interactive)
            self.table.setColumnWidth(column, width)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # Long text elides; details show it in full.
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.split.addWidget(self.table)
        detail, detail_layout = section("Record details")
        self.detail_title = detail.findChild(QLabel)
        self.facts = FactGrid(2)
        detail_layout.addWidget(self.facts)
        stages_head = QLabel("Stages")
        stages_head.setObjectName("eyebrow")
        detail_layout.addWidget(stages_head)
        self.stages = data_table(["Stage", "Time", "Elapsed", "Code", "Message"], stretch=4)
        self.stages.setAccessibleName("Record stages")
        self.stages.setMinimumHeight(120)
        detail_layout.addWidget(self.stages, 1)
        self.split.addWidget(detail)
        self.split.setSizes([720, 300])
        layout.addWidget(self.split, 1)
        foot = QHBoxLayout()
        self.foot_note = muted_label("", wrap=True)
        foot.addWidget(self.foot_note, 1)
        self.previous_button = styled_button("Newer", "previous")
        self.previous_button.clicked.connect(self.previous)
        self.next_button = styled_button("Older" if mode == "page" else "Load more", "next")
        self.next_button.clicked.connect(self.next)
        foot.addWidget(self.previous_button)
        foot.addWidget(self.next_button)
        self.previous_button.setVisible(mode == "page")
        layout.addLayout(foot)
        self.detail_record = None
        self._sync_paging()

    # ----- filters ---------------------------------------------------------------

    def _range_changed(self):
        custom = self.range.currentData() == "custom"
        self.from_date.setVisible(custom)
        self.to_date.setVisible(custom)
        self.search_now()

    def query(self):
        value = self.range.currentData()
        start = end = None
        if value == "custom":
            first, last = self.from_date.date().toPyDate(), self.to_date.date().toPyDate()
            zone = datetime.now().astimezone().tzinfo
            start = datetime.combine(first, day_time.min, zone).astimezone(timezone.utc).isoformat()
            end = datetime.combine(last + timedelta(days=1), day_time.min, zone).astimezone(timezone.utc).isoformat()
        elif value is not None:
            start = (datetime.now(timezone.utc) - value).isoformat()
        return {"features": list(self.features.selected), "from_at": start, "to_at": end,
                "keyword": self.search.text().strip(),
                "limit": 50 if self.mode == "page" else 100}

    def reset(self):
        self.features.selected = []
        self.features.set_sources(self.features.sources)
        self.range.blockSignals(True)
        self.range.setCurrentIndex(0)
        self.range.blockSignals(False)
        self.from_date.hide()
        self.to_date.hide()
        self.search.clear()
        self.search_now()

    def load_sources(self):
        def done(data, error):
            if not error:
                self.features.set_sources(data["sources"])
        self.window.request("activity.sources", {}, done)

    # ----- loading ---------------------------------------------------------------

    def search_now(self):
        self.history, self.cursor = [], None
        self.fetch(None)

    def fetch(self, cursor, append=False, live=False):
        params = self.query()
        if params["from_at"] and params["to_at"] and params["to_at"] <= params["from_at"]:
            self.scope.setText("Choose a From date on or before the To date.")
            return
        params["cursor"] = cursor
        self.generation += 1
        generation = self.generation
        if not live:
            self.scope.setText("Loading activity…")

        def done(data, error):
            if generation != self.generation:
                return
            if error:
                self.scope.setText(self.window.error_text(error))
                if not append and not live:
                    self.items = []
                    self.render()
                return
            self.cursor = cursor if not append else self.cursor
            self.next_cursor = data["next_cursor"]
            self.total = data["matching_total"]
            self.items = (self.items + data["items"]) if append else data["items"]
            self.render(keep=live)
            earliest = data.get("earliest_retained_at")
            shown = len(self.items)
            if self.mode == "page":
                start = len(self.history) * 50
                text = (f"Records {start + 1}–{start + shown} of {self.total} matching" if shown else
                        "No matching records")
            else:
                text = f"{shown} of {self.total} matching records loaded"
            self.scope.setText(text + " · newest first")
            self.foot_note.setText(f"Earliest retained record: {local_time(earliest)} · records are kept for "
                                   f"{data['retention_days']} days, up to {data['retention_records']:,} per account"
                                   if earliest else "Nothing is retained for this account yet.")
            self._sync_paging()
        self.window.request("activity.records", params, done)

    def previous(self):
        if self.history:
            self.fetch(self.history.pop())

    def next(self):
        if self.next_cursor is None:
            return
        if self.mode == "all":
            self.fetch(self.next_cursor, append=True)
            return
        self.history.append(self.cursor)
        self.fetch(self.next_cursor)

    def _sync_paging(self):
        self.previous_button.setEnabled(bool(self.history))
        self.next_button.setEnabled(self.next_cursor is not None)

    def render(self, keep=False):
        selected = self.detail_record["record_id"] if self.detail_record else None
        scroll = self.table.verticalScrollBar().value()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.items))
        for row, item in enumerate(self.items):
            values = [cell(local_time(item.get("started_at"), True)), cell(item.get("feature_label") or ""),
                      cell((item.get("operation") or "").replace("_", " ").capitalize()),
                      cell(item.get("target_label") or "—", tooltip=item.get("target_label") or ""),
                      cell(item.get("status") or "", STATUS_TONES.get(item.get("status"), "")),
                      cell(elapsed(item.get("duration_ms")), "", Qt.AlignRight),
                      cell(item.get("redacted_message") or "", tooltip=item.get("redacted_message") or "")]
            for column, value in enumerate(values):
                self.table.setItem(row, column, value)
        self.table.blockSignals(False)
        if selected:
            for row, item in enumerate(self.items):
                if item["record_id"] == selected:
                    self.table.selectRow(row)
                    break
        if keep:
            self.table.verticalScrollBar().setValue(scroll)
        if not self.table.selectionModel().selectedRows():
            self.show_detail()

    def selected_item(self):
        rows = self.table.selectionModel().selectedRows()
        return self.items[rows[0].row()] if rows and rows[0].row() < len(self.items) else None

    def show_detail(self):
        item = self.selected_item()
        if item is None:
            self.detail_record = None
            self.detail_title.setText("Record details")
            self.facts.set_message("Select a record to see its stages, identifiers and full message.")
            self.stages.setRowCount(0)
            return
        if self.detail_record and self.detail_record["record_id"] == item["record_id"] and \
                self.detail_record.get("status") == item.get("status"):
            return
        self.detail_record = item

        def done(data, error):
            if error or self.detail_record is None or self.detail_record["record_id"] != item["record_id"]:
                return
            self.show_record(data["record"])
        self.window.request("activity.detail", {"record_id": item["record_id"]}, done)

    def show_record(self, record):
        self.detail_title.setText(f"{record.get('feature_label')}: {(record.get('operation') or '').replace('_', ' ')}")
        pairs = [
            ("Feature", record.get("feature_label")), ("Status", record.get("status")),
            ("Target", record.get("target_label")), ("Record ID", record.get("record_id")),
            ("Run ID", record.get("run_id")), ("Parent", record.get("parent_id")),
            ("Started", local_time(record.get("started_at"), True)),
            ("Finished", local_time(record.get("finished_at"), True)),
            ("Elapsed", elapsed(record.get("duration_ms"))), ("Task", record.get("task_id")),
            ("Round", record.get("batch")), ("Transport", record.get("transport_status")),
            ("Business code", record.get("business_code")), ("Retry or delay", record.get("retry_reason")),
            ("Message", record.get("redacted_message")),
            ("Child records", ", ".join(child["record_id"] for child in record.get("children") or []) or None)]
        # Fields that do not apply to this kind of record are left out rather than shown as missing.
        self.facts.set_pairs([(label, value) for label, value in pairs if value not in (None, "", "—")])
        stages = record.get("stages") or []
        self.stages.setRowCount(len(stages))
        for row, stage in enumerate(stages):
            values = [cell(stage.get("stage") or ""), cell(local_time(stage.get("at"), True) if stage.get("at")
                                                           else "—"),
                      cell(elapsed(stage.get("duration_ms") or stage.get("elapsed_ms"))),
                      cell(show(stage.get("code")) if stage.get("code") else "—"),
                      cell(stage.get("message") or "", tooltip=stage.get("message") or "")]
            for column, value in enumerate(values):
                self.stages.setItem(row, column, value)
        polish_controls(self)

    def clear(self):
        self.generation += 1
        self.items, self.history, self.cursor, self.next_cursor = [], [], None, None
        self.detail_record = None
        self.render()
        self.scope.setText("")
        self._sync_paging()

    def set_narrow(self, narrow):
        self.split.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)
        for column in (2, 5):
            self.table.setColumnHidden(column, narrow)


class ActivityPage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "activity", "Execution activity",
                         "Every operation across Campus Desk: vacancy scans (including full and failed scans), "
                         "enrollments, workflow runs, withdrawals, session activity and student-service reads and "
                         "bookings. Filters apply to the whole retained history.", eyebrow="Registration",
                         scroll=False)
        self.all_button = styled_button("All logs", "open_external", tooltip="Open the full retained history in its "
                                                                              "own window")
        self.all_button.clicked.connect(self.open_all_logs)
        self.actions.insertWidget(0, self.all_button)
        self.view = ActivityView(self, "page")
        self.body.addWidget(self.view, 1)
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(LIVE_MS)
        self.live_timer.timeout.connect(self._live)
        self.sources_loaded = False
        polish_controls(self)

    def load(self, force=False):
        if not self.sources_loaded:
            self.sources_loaded = True
            self.view.load_sources()
        self.view.fetch(self.view.cursor)
        self.loaded = True
        self.live_timer.start()

    def _live(self):
        """Refresh the newest page while it is on screen, keeping selection and scroll position."""
        if not self.isVisible() or self.view.history or self.window.route != "activity":
            return
        self.view.fetch(None, live=True)

    def clear(self):
        self.view.clear()
        self.sources_loaded = False

    def open_all_logs(self):
        window = getattr(self.window, "all_logs", None)
        if window is None:
            window = AllLogsWindow(self.window)
            self.window.all_logs = window
        window.show_window()
        return window

    def focus_search(self):
        self.view.search.setFocus()

    def set_narrow(self, narrow):
        self.view.set_narrow(narrow)


class AllLogsWindow(QWidget):
    """A separate, themed, frameless top-level window over the same activity records."""

    def __init__(self, workspace):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.workspace = workspace
        self.window = workspace
        self.setObjectName("allLogs")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("All logs — Campus Desk")
        self.resize(1080, 680)
        self.drag = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        title_bar = QWidget()
        title_bar.setObjectName("allLogsTitle")
        title_bar.setAttribute(Qt.WA_StyledBackground)
        title_bar.setFixedHeight(40)
        bar = QHBoxLayout(title_bar)
        bar.setContentsMargins(14, 0, 6, 0)
        title = QLabel("All logs")
        title.setObjectName("sectionTitle")
        bar.addWidget(title)
        bar.addWidget(muted_label("Retained Execution activity for the active account"), 1)
        self.close_button = styled_button("", "close", tooltip="Close All logs")
        self.close_button.setAccessibleName("Close All logs")
        self.close_button.clicked.connect(self.close)
        bar.addWidget(self.close_button)
        self.title_bar = title_bar
        outer.addWidget(title_bar)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 10, 16, 14)
        self.view = ActivityView(self, "all")
        layout.addWidget(self.view)
        outer.addWidget(content, 1)
        self.apply_theme()
        polish_controls(self)

    def apply_theme(self):
        self.setStyleSheet(f"QWidget#allLogs {{ background: {Color.WINDOW}; border: 1px solid {Color.BORDER_STRONG}; }}"
                           f"QWidget#allLogsTitle {{ background: {Color.RAIL}; border-bottom: 1px solid "
                           f"{Color.BORDER}; }}")

    def show_window(self):
        if not self.isVisible():
            geometry = self.workspace.frameGeometry()
            self.move(geometry.topLeft() + QPoint(40, 40))
            self.view.load_sources()
            self.view.search_now()
        self.show()
        self.raise_()
        self.activateWindow()

    def refresh_theme(self):
        self.apply_theme()
        self.view.render(keep=True)
        polish_controls(self)

    def mousePressEvent(self, event):  # noqa: N802 - the custom title bar moves the window
        if event.button() == Qt.LeftButton and event.pos().y() <= self.title_bar.height():
            self.drag = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self.drag)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.drag = None

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)
