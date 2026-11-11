"""Generic views driven by operation contracts and translated labels."""

import base64
import json
from pathlib import Path

from PyQt5.QtCore import QDate, Qt, QTimer
from PyQt5.QtGui import QColor, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog,
    QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QHeaderView, QHBoxLayout, QLabel, QLineEdit,
    QMenu, QPushButton, QSizePolicy, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .chrome import ModalPanel
from .datetime_picker import DateTimeField, ThemedCalendar
from .details import FlowLayout, detail_tags, plural, tag_label
from .gateway import CONTRACT, PAGES
from .icons import ICON_SIZE, bind_icon, make_icon
from .motion import fade_in_window, reveal
from .schedule import ScheduleGrid
from .theme import Color, Metrics, polish_controls
from .widgets import Banner, CheckBox, ElidedLabel, EmptyOverlay, Switch, make_field, muted_label


DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SCHEDULE_PAGES = ("weekly", "preview")
STATUS_FIELDS = ("status", "state")
# Boolean columns and whether True is the favorable value.
FLAG_FIELDS = {"available": True, "active": True, "enabled": True, "read": True, "can_withdraw": True,
               "conflict": False}
TITLE_FIELDS = ("course", "title", "name", "label", "description", "event", "room", "activity", "stage")
WIDE_FIELDS = ("summary", "message", "notes", "value")
MONEY_FIELDS = ("amount", "balance")
POSITIVE = {"available", "connected", "completed", "present", "active", "submitted", "confirmed", "checked in",
            "watching", "scheduled", "reserved"}
CAUTION = {"pending", "draft", "paused", "excused", "open", "verification required", "planned", "accepted"}
NEGATIVE = {"rejected", "full", "failed", "absent"}
DANGER_ACTIONS = {
    "favorites.remove", "plans.remove_section", "preferences.remove", "watchlist.remove", "queue.remove",
    "registration.withdraw", "facilities.cancel", "library.cancel", "accounts.remove", "session.sign_out",
    "queue.test_enrollment",
}
# Removing a local record can be undone against the exact stored record (U01).
UNDOABLE = {"favorites.remove": "favorites", "preferences.remove": "preferences"}
# A manual enrollment may wait a few seconds for Cancel; scheduled writes are never delayed.
DEFERRED_ACTIONS = {"registration.submit": 5000}
TONE_ROLE = Qt.UserRole + 5
LIVE_REFRESH_MS = 500
# Internal bookkeeping fields shown elsewhere (context line, status column) or not useful to people.
HIDDEN_DETAIL_FIELDS = {"category_id", "conflict_state", "batch", "fetched_at", "availability", "full",
                        "run_id", "run_kind", "run_state", "total_ms", "completed", "total", "time_known"}
# Shown only when they say something (true, or a non-empty text).
OPTIONAL_DETAIL_FIELDS = {"chosen", "read_only", "unreadable_meeting", "withdraw_reason", "need_book", "warnings",
                          "conflicts_with", "original_time"}
FLAT_CATEGORIES = {"XGXK"}  # General education is listed one row per section.


def section_full(row):
    """The explicit full flag when present (extension 1.1); counts are the 1.0 fallback."""
    if "full" in row:
        return row["full"]
    if row.get("enrolled") is None or row.get("capacity") is None:
        return None
    return row["enrolled"] >= row["capacity"]


def section_state(row):
    """One state per section, in precedence order: full, conflict, unknown, available."""
    full = section_full(row)
    if full:
        return "full"
    if row.get("conflict") or row.get("conflict_state") == "yes":
        return "conflict"
    if full is None:
        return "unknown"
    return "available"


def group_counts(rows):
    counts = {"sections": len(rows), "available": 0, "full": 0, "conflict": 0, "unknown": 0}
    for row in rows:
        counts[section_state(row)] += 1
    return counts


def group_summary(counts):
    """'3 sections: 1 available, 1 full, 1 conflicting'; zero counts are left out (UI-12)."""
    parts = [f"{counts['available']} available" if counts["available"] else "",
             f"{counts['full']} full" if counts["full"] else "",
             f"{counts['conflict']} conflicting" if counts["conflict"] else "",
             f"{counts['unknown']} unknown" if counts["unknown"] else ""]
    return plural(counts["sections"], "section") + ": " + ", ".join(part for part in parts if part)


def flag_overrides_counts(row):
    return (row.get("full") is False and row.get("capacity") is not None and row.get("enrolled") is not None
            and row["enrolled"] >= row["capacity"])


def seats_text(tr, row):
    """Occupied/capacity; a missing count is shown as unknown, never as zero."""
    unknown = tr("value.unknown", "?")
    enrolled = unknown if row.get("enrolled") is None else row["enrolled"]
    capacity = unknown if row.get("capacity") is None else row["capacity"]
    return f"{enrolled}/{capacity}"
# Actions that only read or open something need no confirmation step.
DIRECT_ACTIONS = {"learning.open", "session.refresh"}
VERIFICATION_STEPS = {"image_then_code": "session.send_code", "code": "session.verify"}
ACTION_ORDER = {
    "catalog": ["registration.submit", "plans.add_section", "queue.add", "favorites.add", "preferences.save",
                "watchlist.add"],
    "accounts": ["session.sign_in", "accounts.activate", "session.refresh", "session.sign_out",
                 "session.send_code", "session.verify", "accounts.remove"],
}
OPTIONAL_TEXT = {"notes", "comment"}


def label_for(tr, name):
    labels = {
        "id": "ID", "plan_id": "Plan ID", "account_id": "Account ID", "section_id": "Section ID",
        "elapsed_ms": "Elapsed (ms)", "starts_at": "Starts at", "ends_at": "Ends at",
        "stage_ms": "Stage (ms)", "observed_interval_seconds": "Observed interval (s)",
        "confirm_section_id": "Exact section", "acknowledged": "I understand this sends one enrollment",
        "secret": "Passphrase", "code": "Code", "open_only": "Open seats only",
        "hide_conflicts": "Hide conflicts", "interval_seconds": "Interval (seconds)",
        "include_candidates": "Show queued and watched courses",
    }
    return tr("field." + name, labels.get(name, name.replace("_", " ").capitalize()))


def button(tr, key, english, icon="", primary=False, variant=""):
    widget = QPushButton(tr(key, english))
    variant = "primary" if primary else variant
    if variant:
        widget.setProperty("variant", variant)
    if icon:
        bind_icon(widget, icon)
    return widget


def display(tr, value, name=""):
    """Format one contract value for people; the data itself is never changed."""
    if value is None:
        return tr("value.empty", "Not set")
    if isinstance(value, bool):
        return tr("value.yes", "Yes") if value else tr("value.no", "No")
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or tr("value.none", "None")
    if isinstance(value, float) or (name in MONEY_FIELDS and isinstance(value, int)):
        return f"{value:.2f}" if name in MONEY_FIELDS else f"{value:g}"
    if isinstance(value, str) and name.endswith("_at") and len(value) >= 16 and value[10:11] == "T":
        zone = " UTC" if value.endswith(("Z", "+00:00")) else ""
        return f"{value[:10]} {value[11:16]}{zone}"
    return str(value)


def tone_for(name, value):
    """Return (icon key, icon tone, color token) for a status-like value, or None."""
    if name in FLAG_FIELDS and isinstance(value, bool):
        if name == "conflict":
            return ("conflict", "conflict", "CONFLICT") if value else ("skip", "muted", "MUTED")
        return ("ok", "available", "AVAILABLE") if value else ("skip", "muted", "MUTED")
    if name in STATUS_FIELDS and isinstance(value, str):
        word = value.casefold()
        if word in POSITIVE:
            return ("ok", "available", "AVAILABLE")
        if word in CAUTION:
            return ("pending", "conflict", "CONFLICT")
        if word in NEGATIVE:
            return ("fail", "full", "FULL")
        return ("skip", "muted", "TEXT")
    return None


def default_query(key):
    """A first-page list request with every filter of the page at its default."""
    filters = {name: (7 if name == "week" else False if kind == "bool" else None if kind.endswith("?") else "")
               for name, kind in PAGES[key]["fields"]}
    return {**filters, "keyword": "", "cursor": None, "limit": 40}


def section_name(row):
    """Human-readable course and section, e.g. "MATH-101 Calculus I · Section B"."""
    head = " ".join(str(part) for part in (row.get("code"), row.get("course")) if part) or record_name(row)
    return f"{head} \u00b7 Section {row['section']}" if row.get("section") else head


def record_name(row):
    return next((str(row[key]) for key in TITLE_FIELDS if row.get(key)), str(row.get("id", "")))


class Field:
    """One typed input for a filter or an action parameter."""

    def __init__(self, tr, name, kind, initial=None, choices=None, read_only=False, inline=False):
        self.name = name
        self.kind = kind.rstrip("?")
        self.optional = kind.endswith("?")
        self.inline = inline
        self.label = label_for(tr, name)
        self.input = self._input(tr, name, initial, choices, read_only)
        self.input.setAccessibleName(self.label)
        self.widget = self.input
        self.enabled = None
        if self.optional:
            self.widget = QWidget()
            line = QHBoxLayout(self.widget)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            self.enabled = CheckBox(self.label if inline else tr("field.set", "Set a value"))
            self.enabled.setChecked(initial is not None)
            self.input.setEnabled(self.enabled.isChecked())
            self.enabled.toggled.connect(self.input.setEnabled)
            line.addWidget(self.enabled)
            line.addWidget(self.input, 1)

    def _input(self, tr, name, initial, choices, read_only):
        if choices is not None or self.kind == "choice":
            choices = choices or []
            widget = QComboBox()
            for value, text in choices:
                widget.addItem(text, value)
            widget.setCurrentIndex(max(0, widget.findData(initial)))
        elif self.kind == "int":
            widget = QSpinBox()
            upper = {"week": 53, "rating": 5, "interval_seconds": 3600, "period": 11, "end_period": 11}
            widget.setRange(1, upper.get(name, 9999))
            widget.setValue(initial if initial is not None else (7 if name == "week" else 1))
        elif self.kind == "num":
            widget = QDoubleSpinBox()
            widget.setRange(0, 9999)
            widget.setDecimals(1)
            widget.setValue(initial or 0)
        elif self.kind == "bool":
            widget = (CheckBox(self.label) if self.inline else
                      Switch("", tr("value.on", "On"), tr("value.off", "Off")))
            widget.setChecked(bool(initial))
        elif self.kind == "date":
            widget = QDateEdit(QDate.fromString(initial, Qt.ISODate) if initial else QDate.currentDate())
            widget.setDisplayFormat("yyyy-MM-dd")
            widget.setCalendarPopup(True)
            widget.setCalendarWidget(ThemedCalendar())
        elif self.kind == "dt":
            widget = DateTimeField(initial)
        else:
            widget = make_field(self.label if self.inline else "")
            widget.setText(initial or "")
            widget.setReadOnly(read_only)
            if self.kind == "secret":
                widget.setEchoMode(QLineEdit.Password)
        return widget

    @property
    def is_text(self):
        return isinstance(self.input, QLineEdit)

    def value(self):
        if self.optional and not self.enabled.isChecked():
            return None
        if isinstance(self.input, QComboBox):
            return self.input.currentData()
        if self.kind in ("int", "num"):
            return self.input.value()
        if self.kind == "bool":
            return self.input.isChecked()
        if self.kind == "date":
            return self.input.date().toString(Qt.ISODate)
        if self.kind == "dt":
            return self.input.value()
        return self.input.text().strip() if self.kind != "secret" else self.input.text()


class ActionDialog(ModalPanel):
    """Confirm one action: what it affects, what it does, and any parameters."""

    def __init__(self, parent, action, title, summary, description, defaults, choices=None, danger=False):
        super().__init__(parent, title)
        tr = parent.tr_text
        self.tr_text = tr
        self.setWindowTitle(title)
        self.setMinimumWidth(456)
        layout = self.content
        if summary:
            target = QLabel(summary)
            target.setObjectName("sectionTitle")
            target.setWordWrap(True)
            layout.addWidget(target)
        if defaults.get("_facts"):
            layout.addWidget(muted_label(defaults["_facts"], wrap=True))
        layout.addWidget(QLabel(description, wordWrap=True))
        if defaults.get("_warning"):
            warning = Banner(parent=self.card)
            layout.addWidget(warning)
            warning.show_message(defaults["_warning"], "warn", dismissible=False)

        form = QFormLayout()
        form.setVerticalSpacing(10)
        form.setContentsMargins(0, 6, 0, 0)
        if defaults.get("_challenge_image"):
            image = QPixmap()
            try:
                valid = image.loadFromData(base64.b64decode(defaults["_challenge_image"], validate=True), "PNG")
            except (ValueError, TypeError):
                valid = False
            if valid:
                picture = QLabel()
                picture.setAccessibleName(tr("challenge.image", "Verification image"))
                picture.setPixmap(image.scaled(240, 100, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                form.addRow(picture)
        if defaults.get("_masked_destination"):
            form.addRow(tr("challenge.sent_to", "Code sent to"), QLabel(defaults["_masked_destination"]))
        self.fields = {}
        operation = CONTRACT["operations"].get(action["id"], {})
        properties = operation.get("request", {}).get("properties", {})
        for name, kind in action["fields"]:
            field = Field(tr, name, kind, defaults.get(name), (choices or {}).get(name),
                          read_only=name == "challenge_id")
            field.required = (field.is_text and name not in OPTIONAL_TEXT
                              and properties.get(name, {}).get("minLength", 1) >= 1)
            self.fields[name] = field
            form.addRow(field.label, field.widget)
            field.error = QLabel()
            field.error.setProperty("role", "error")
            field.error.setWordWrap(True)
            field.error.hide()
            form.addRow("", field.error)
        if self.fields:
            layout.addLayout(form)
        self.error = QLabel()
        self.error.setProperty("role", "error")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        layout.addStretch(1)

        buttons = QDialogButtonBox()
        self.confirm = buttons.addButton(title, QDialogButtonBox.AcceptRole)
        self.confirm.setProperty("variant", "danger" if danger else "primary")
        if action.get("icon"):
            bind_icon(self.confirm, action["icon"])
        cancel = buttons.addButton(tr("action.cancel", "Cancel"), QDialogButtonBox.RejectRole)
        (cancel if danger else self.confirm).setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        polish_controls(self)
        first = next((field.input for field in self.fields.values()
                      if not (field.is_text and field.input.isReadOnly())), None)
        (first or (cancel if danger else self.confirm)).setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        if not event.spontaneous():
            fade_in_window(self)

    def accept(self):
        tr = self.tr_text
        for field in self.fields.values():
            field.error.hide()
        for field in self.fields.values():
            if field.required and not field.input.text().strip():
                self.error.setText(tr("error.required", "Enter a value for {field}.", field=field.label))
                self.error.show()
                field.input.setFocus()
                return
        start, end = self.fields.get("starts_at"), self.fields.get("ends_at")
        if start and end and start.value() and end.value() and end.value() <= start.value():
            end.error.setText(tr("error.task_dates_field", "Choose an end time after the start time."))
            end.error.show()
            (end.input.edit if isinstance(end.input, DateTimeField) else end.input).setFocus()
            return
        choice = self.fields.get("confirm_section_id")
        if choice and not choice.value():
            choice.error.setText(tr("error.test_choose", "Choose the exact section to test."))
            choice.error.show()
            choice.input.setFocus()
            return
        acknowledged = self.fields.get("acknowledged")
        if acknowledged and not acknowledged.value():
            acknowledged.error.setText(tr("error.test_acknowledge", "Confirm that this sends one enrollment request."))
            acknowledged.error.show()
            acknowledged.input.setFocus()
            return
        super().accept()

    def values(self):
        return {name: field.value() for name, field in self.fields.items()}


class DetailBand(QFrame):
    """Selected-record summary with the actions that apply to it."""

    def __init__(self, tr):
        super().__init__()
        self.setObjectName("band")
        self.tr_text = tr
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)
        self.title = ElidedLabel()
        self.title.setObjectName("detailTitle")
        layout.addWidget(self.title)
        self.facts = QWidget()
        self.facts.setAccessibleName(tr("detail.tags", "Details"))
        self.tag_flow = FlowLayout(self.facts, 6)
        self.tag_texts = []
        layout.addWidget(self.facts)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        self.actions.setContentsMargins(0, 6, 0, 0)
        layout.addLayout(self.actions)

    def show_hint(self, text, has_actions):
        self.title.setText(text)
        self._set_hint(True)
        self.set_tags([])
        self.facts.setVisible(False)
        self.setVisible(True)
        self._sync(has_actions)

    def show_record(self, title, tags, has_actions):
        """A title and compact wrapping tags; `tags` are (text, tone) pairs (UI-09)."""
        self.title.setText(title)
        self.title.setToolTip(title)
        self._set_hint(False)
        self.set_tags(tags)
        self.facts.setVisible(bool(tags))
        self._sync(has_actions)

    def set_tags(self, tags):
        while self.tag_flow.count():
            item = self.tag_flow.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        colors = {"": (Color.TEXT, Color.BORDER_STRONG), "muted": (Color.MUTED, Color.BORDER),
                  "positive": (Color.AVAILABLE, Color.AVAILABLE), "caution": (Color.CONFLICT, Color.CONFLICT)}
        self.tag_texts = [text for text, _tone in tags]
        for text, tone in tags:
            self.tag_flow.addWidget(tag_label(text, tone, colors))
        self.facts.updateGeometry()

    def text(self):
        """Plain summary text (title and tags) for tests and accessibility."""
        return " \u00b7 ".join([self.title.text(), *self.tag_texts])

    def _set_hint(self, hint):
        # A hint is quiet body text; a record title is a heading.
        self.hint_only = hint
        self.title.setObjectName("detailHint" if hint else "detailTitle")
        self.title.style().unpolish(self.title)
        self.title.style().polish(self.title)

    def _sync(self, has_actions):
        self.actions.setContentsMargins(0, 6 if has_actions else 0, 0, 0)


class WorkspacePage(QWidget):
    def __init__(self, window, key):
        super().__init__()
        self.window = window
        self.tr_text = window.tr_text
        tr = self.tr_text
        self.key = key
        self.spec = PAGES[key]
        self.is_schedule = key in SCHEDULE_PAGES
        self.params = self._default_params()
        self.next_cursor = None
        self.cursor = None
        self.cursor_history = []
        self.generation = 0
        self.loading = False
        self.loaded = False
        self.failed = False
        self.action_running = False
        self.challenge = {}
        self.rows = []
        self._agenda = []
        self.total = None
        self.meta = {}
        self.expanded_groups = set()
        self.narrow = False
        # Provider-driven catalog selectors need the registration extension (1.1).
        self.dynamic_catalog = key == "catalog" and dict(self.spec["fields"]).get("category") == "choice"
        self.title_field = next((name for name in TITLE_FIELDS if name in self.spec["columns"]),
                                self.spec["columns"][0])

        body = QVBoxLayout(self)
        body.setContentsMargins(24, 14, 24, 14)
        body.setSpacing(10)
        self._build_header(body)
        self.banner = Banner(tr("action.dismiss", "Dismiss"))
        body.addWidget(self.banner)
        self._build_toolbar(body)
        self._build_filters(body)
        self._build_content(body)
        self._build_footer(body)
        polish_controls(self)
        self.update_actions()
        self._update_pagination()

    # ----- construction ---------------------------------------------------

    def _default_params(self):
        current_week = getattr(self.window, "current_week", lambda: 7)()
        return {name: (current_week if name == "week" else False if kind == "bool" else
                       None if kind.endswith("?") else "") for name, kind in self.spec["fields"]}

    def _build_header(self, body):
        tr = self.tr_text
        head = QHBoxLayout()
        head.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.group_label = muted_label(tr("group." + self.spec["group"], self.spec["group"]))
        self.group_label.setObjectName("eyebrow")
        titles.addWidget(self.group_label)
        title_line = QHBoxLayout()
        title_line.setSpacing(10)
        self.title_label = QLabel(tr(f"page.{self.key}", self.spec["title"]))
        self.title_label.setObjectName("pageTitle")
        title_line.addWidget(self.title_label)
        self.status = ElidedLabel()
        self.status.setProperty("role", "muted")
        if self.key != "accounts":
            title_line.addWidget(self.status, 1)
        titles.addLayout(title_line)
        if self.key == "accounts":
            titles.addWidget(self.status)
        head.addLayout(titles, 1)
        self.page_actions = []
        for action in self.spec["actions"]:
            if not action["selected"]:
                entry = button(tr, "action." + action["id"], action["label"], action["icon"])
                entry.clicked.connect(lambda _, spec=action: self.run_action(spec))
                head.addWidget(entry, 0, Qt.AlignBottom)
                self.page_actions.append((entry, action))
        self.disabled_buttons = []
        for spec in self.spec.get("disabled_actions", []):
            entry = button(tr, "action." + spec["id"], spec["label"], spec["icon"])
            entry.setEnabled(False)
            entry.setToolTip(tr("reason." + spec["id"], spec["reason"]))
            entry.setAccessibleDescription(entry.toolTip())
            head.addWidget(entry, 0, Qt.AlignBottom)
            self.disabled_buttons.append(entry)
        if self.key == "plans":
            self.export_button = button(tr, "action.plans_export", "Export…", "open")
            self.export_button.setToolTip(tr("hint.plans_export", "Save plans, favorites and tasks without secrets"))
            self.export_button.clicked.connect(lambda: self.export_plans())
            self.import_button = button(tr, "action.plans_import", "Import…", "add")
            self.import_button.setToolTip(tr("hint.plans_import", "Imported tasks are paused"))
            self.import_button.clicked.connect(lambda: self.import_plans())
            head.addWidget(self.export_button, 0, Qt.AlignBottom)
            head.addWidget(self.import_button, 0, Qt.AlignBottom)
        self.refresh_button = button(tr, "action.refresh", "Refresh", "refresh")
        self.refresh_button.setToolTip(tr("hint.refresh", "Reload this list (F5)"))
        self.refresh_button.clicked.connect(self.refresh)
        head.addWidget(self.refresh_button, 0, Qt.AlignBottom)
        body.addLayout(head)
        if self.spec.get("disabled_actions"):
            reason = muted_label(tr("reason." + self.spec["disabled_actions"][0]["id"],
                                    self.spec["disabled_actions"][0]["reason"]), wrap=True)
            body.addWidget(reason)

    def _build_toolbar(self, body):
        tr = self.tr_text
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search = make_field(tr("search.hint", "Search current records"), "search")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(tr("search.hint", "Search current records"))
        self.search.setToolTip(tr("hint.search", "Type a keyword and press Enter (Ctrl+F)"))
        self.search.returnPressed.connect(self.refresh)
        toolbar.addWidget(self.search, 1)
        self.search_button = button(tr, "action.search", "Search", "search", True)
        self.search_button.clicked.connect(self.refresh)
        toolbar.addWidget(self.search_button)
        self.week = None
        if self.is_schedule:
            self.week_previous = button(tr, "action.week_previous", "Earlier week", "previous")
            self.week_next = button(tr, "action.week_next", "Later week", "next")
            self.week = QSpinBox()
            self.week.setRange(1, 53)
            self.week.setValue(self.params["week"])
            self.week.setPrefix(label_for(tr, "week") + " ")
            self.week.setAccessibleName(label_for(tr, "week"))
            self.week.setMinimumWidth(96)
            self.week.valueChanged.connect(self._week_changed)
            for control, step in ((self.week_previous, -1), (self.week_next, 1)):
                control.setToolTip(control.text())
                control.setAccessibleName(control.text())
                control.setText("")
                control.clicked.connect(lambda _, delta=step: self.week.setValue(self.week.value() + delta))
            toolbar.addWidget(self.week_previous)
            toolbar.addWidget(self.week)
            toolbar.addWidget(self.week_next)
        if self.dynamic_catalog:
            self.recent_button = button(tr, "action.catalog_recent", "Recent", "recent")
            self.recent_menu = QMenu(self.recent_button)
            self.recent_menu.aboutToShow.connect(self._fill_recent)
            self.recent_button.setMenu(self.recent_menu)
            self.presets_button = button(tr, "action.catalog_presets", "Presets", "presets")
            self.presets_menu = QMenu(self.presets_button)
            self.presets_menu.aboutToShow.connect(self._fill_presets)
            self.presets_button.setMenu(self.presets_menu)
            toolbar.addWidget(self.recent_button)
            toolbar.addWidget(self.presets_button)
        self.filter_fields = [(name, kind) for name, kind in self.spec["fields"] if name != "week"]
        self.filters_button = None
        if self.filter_fields:
            self.filters_button = button(tr, "action.filters", "Filters", "filters")
            self.filters_button.setCheckable(True)
            self.filters_button.toggled.connect(self._toggle_filters)
            toolbar.addWidget(self.filters_button)
        body.addLayout(toolbar)

    def _build_filters(self, body):
        tr = self.tr_text
        self.filter_panel = QFrame()
        self.filter_panel.setObjectName("band")
        self.filter_grid = QGridLayout(self.filter_panel)
        self.filter_grid.setContentsMargins(14, 10, 14, 10)
        self.filter_grid.setHorizontalSpacing(12)
        self.filter_grid.setVerticalSpacing(8)
        self.filter_inputs = {}
        for name, kind in self.filter_fields:
            field = Field(tr, name, kind, self.params.get(name), inline=True)
            if field.is_text:
                field.input.returnPressed.connect(self.apply_filters)
                field.input.setClearButtonEnabled(True)
            self.filter_inputs[name] = field
        self.filter_buttons = QWidget()
        line = QHBoxLayout(self.filter_buttons)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.apply_button = button(tr, "action.apply", "Apply", "check")
        self.apply_button.clicked.connect(self.apply_filters)
        self.reset_button = button(tr, "action.reset_filters", "Reset", "reset")
        self.reset_button.clicked.connect(self.reset_filters)
        line.addWidget(self.apply_button)
        line.addWidget(self.reset_button)
        self.option_inputs = {}
        self.sort_input = None
        if self.dynamic_catalog:
            self.catalog_context = None
            self.options_generation = 0
            category = self.filter_inputs["category"].input
            category.setMinimumWidth(240)
            category.addItem(tr("catalog.all_categories", "All available categories"), "")
            category.currentIndexChanged.connect(self._category_changed)
            self.sort_input = QComboBox()
            self.sort_input.setAccessibleName(tr("field.sort", "Sort"))
            self.sort_input.addItem(tr("catalog.sort.default", "Service order"), "default")
            self.sort_widget = QWidget()
            sort_line = QHBoxLayout(self.sort_widget)
            sort_line.setContentsMargins(0, 0, 0, 0)
            sort_line.addWidget(QLabel(tr("field.sort", "Sort")))
            sort_line.addWidget(self.sort_input, 1)
            self.option_panel = QWidget()
            self.option_grid = QGridLayout(self.option_panel)
            self.option_grid.setContentsMargins(0, 0, 0, 0)
            self.option_grid.setHorizontalSpacing(12)
            self.option_hint = muted_label(tr("catalog.filters_hint",
                                              "Choose one category to use its course filters."))
            self.option_grid.addWidget(self.option_hint, 0, 0, 1, 4)
            self.context_line = ElidedLabel()
            self.context_line.setProperty("role", "muted")
            body.addWidget(self.context_line)
        # The whole panel is laid out at its full height with no scroll bar; the results list below takes the
        # remaining space and scrolls instead.
        self.filter_panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.filter_panel.hide()
        body.addWidget(self.filter_panel)
        # Apply and Reset sit in their own row below the filters so they stay visible at any window size (UI-01).
        self.filter_footer = QWidget()
        footer = QHBoxLayout(self.filter_footer)
        footer.setContentsMargins(14, 2, 14, 4)
        footer.setSpacing(8)
        self.pending_label = muted_label("")
        self.pending_label.setAccessibleName(tr("catalog.pending_name", "Filter state"))
        footer.addWidget(self.pending_label, 1)
        footer.addWidget(self.filter_buttons)
        self.filter_footer.hide()
        body.addWidget(self.filter_footer)
        for field in self.filter_inputs.values():
            self._watch(field)
        if self.sort_input is not None:
            self.sort_input.currentIndexChanged.connect(self._sync_pending)
        self._layout_filters()

    def _layout_filters(self):
        widgets = [field.widget for field in self.filter_inputs.values()]
        if self.sort_input is not None:
            widgets.append(self.sort_widget)
        for widget in widgets:
            self.filter_grid.removeWidget(widget)
        per_row = (2 if self.dynamic_catalog else 3) if self.narrow else 6
        for column in range(8):
            self.filter_grid.setColumnStretch(column, 0)
        offset = 0
        if self.dynamic_catalog:
            # The category selector spans the panel so long category names never cover other filters. In a
            # compact window Sort shares its row, which saves a whole row of height (UI-01).
            category = widgets.pop(0)
            if self.narrow and self.sort_input is not None:
                widgets.remove(self.sort_widget)
                self.filter_grid.addWidget(category, 0, 0, 1, per_row - 1)
                self.filter_grid.addWidget(self.sort_widget, 0, per_row - 1)
            else:
                self.filter_grid.addWidget(category, 0, 0, 1, per_row)
            offset = per_row
        for index, widget in enumerate(widgets, offset):
            self.filter_grid.addWidget(widget, index // per_row, index % per_row)
        self.filter_grid.setColumnStretch(per_row, 1)
        if self.sort_input is not None:
            self.filter_grid.removeWidget(self.option_panel)
            self.filter_grid.addWidget(self.option_panel, (len(widgets) + offset - 1) // per_row + 1, 0, 1, per_row)
            self._layout_options()

    def _layout_options(self):
        """Category filters: three per row, two in a compact window, so the panel never needs a scroll bar."""
        columns = 2 if self.narrow else 3
        fields = list(self.option_inputs.values())
        for field in fields:
            self.option_grid.removeWidget(field.widget)
        for index, field in enumerate(fields):
            self.option_grid.addWidget(field.widget, index // columns, index % columns)
        for column in range(4):
            self.option_grid.setColumnStretch(column, 1 if column < columns else 0)

    def _build_content(self, body):
        tr = self.tr_text
        self.content = QStackedWidget()
        if self.key == "catalog" or self.spec.get("group_by"):
            self.table = QTreeWidget()
            self.table.setUniformRowHeights(True)
            self.table.setIndentation(18)
            self.table.setAllColumnsShowFocus(True)
            self.table.header().setSectionsMovable(False)
            self.table.header().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        else:
            self.table = QTableWidget()
            self.table.verticalHeader().hide()
            self.table.verticalHeader().setMinimumSectionSize(20)
            self.table.verticalHeader().setDefaultSectionSize(Metrics.ROW_HEIGHT)
            self.table.setShowGrid(False)
            self.table.setWordWrap(False)
            self.table.setTabKeyNavigation(False)
            self.table.horizontalHeader().setHighlightSections(False)
            self.table.horizontalHeader().setSectionsClickable(False)
            self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.setIconSize(ICON_SIZE)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded if self.key == "catalog" else Qt.ScrollBarAlwaysOff)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAccessibleName(self.title_label.text())
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.overlay = EmptyOverlay(self.table)
        self.content.addWidget(self.table)
        self.grid = None
        if self.is_schedule:
            self.grid = ScheduleGrid(self.title_label.text())
            self.grid.row_selected.connect(lambda _row: self.update_actions())
            self.content.addWidget(self.grid)
            self.legend = muted_label(tr(
                "schedule.legend", "Solid block: confirmed. Dashed, hatched blocks: planned, queued or watched. Arrow keys move between blocks."))
            self.legend.setWordWrap(True)
            body.addWidget(self.legend)
            self.legend.setVisible(self.key == "preview")
        body.addWidget(self.content, 1)

    def _build_footer(self, body):
        tr = self.tr_text
        self.detail = DetailBand(tr)
        self.selection = self.detail.title
        ordered = [action for action in self.spec["actions"] if action["selected"]]
        order = ACTION_ORDER.get(self.key)
        if order:
            ordered.sort(key=lambda action: order.index(action["id"]) if action["id"] in order else len(order))
        else:
            ordered.sort(key=lambda action: action["id"] in DANGER_ACTIONS)
        self.action_buttons = []
        self.menu_items = []
        self.more_button = button(tr, "action.menu", "Actions", "more")
        self.more_button.setAccessibleName(tr("action.menu_name", "More actions"))
        self.action_menu = QMenu(self.more_button)
        self.more_button.setMenu(self.action_menu)
        for index, action in enumerate(ordered):
            danger = action["id"] in DANGER_ACTIONS
            variant = "danger" if danger else "primary" if index == 0 else ""
            entry = button(tr, "action." + action["id"], action["label"], action["icon"], variant=variant)
            entry.clicked.connect(lambda _, spec=action: self.run_action(spec))
            self.action_buttons.append((entry, action))
            item = self.action_menu.addAction(make_icon(action["icon"], "danger" if danger else "text"),
                                              tr("action." + action["id"], action["label"]))
            item.triggered.connect(lambda _, spec=action: self.run_action(spec))
            self.menu_items.append((item, action))
        safe = [entry for entry, action in self.action_buttons if action["id"] not in DANGER_ACTIONS]
        risky = [entry for entry, action in self.action_buttons if action["id"] in DANGER_ACTIONS]
        for entry in safe:
            self.detail.actions.addWidget(entry)
        self.detail.actions.addWidget(self.more_button)
        self.detail.actions.addStretch(1)
        for entry in risky:
            self.detail.actions.addWidget(entry)
        body.addWidget(self.detail)

        pager = QHBoxLayout()
        pager.setSpacing(8)
        self.page_label = muted_label()
        pager.addWidget(self.page_label, 1)
        self.previous_button = button(tr, "action.previous", "Previous", "previous")
        self.previous_button.clicked.connect(self.previous)
        self.next_button = button(tr, "action.next", "Next", "next")
        self.next_button.clicked.connect(self.next)
        pager.addWidget(self.previous_button)
        pager.addWidget(self.next_button)
        self.pager = QWidget()
        self.pager.setLayout(pager)
        pager.setContentsMargins(0, 0, 0, 0)
        self.pager.hide()
        body.addWidget(self.pager)
        self._layout_actions()

    def _layout_actions(self):
        """Show as many actions as fit; the rest stay reachable in the More menu."""
        limit = 2 if self.narrow else 4
        shown = 0
        overflow = False
        for (entry, action), (item, _action) in zip(self.action_buttons, self.menu_items):
            inline = shown < limit
            entry.setVisible(inline)
            item.setVisible(not inline)
            shown += inline
            overflow |= not inline
        self.more_button.setVisible(overflow)

    # ----- filters and paging --------------------------------------------

    def _toggle_filters(self, shown):
        if shown:
            reveal(self.filter_panel)
            self.filter_footer.show()
            self._sync_pending()
        else:
            self.filter_panel.hide()
            self.filter_footer.hide()
        self._fit_body()

    def _fit_body(self):
        """Keep every filter row on screen in a short window (UI-01).

        A compact window uses tighter page spacing. While the filters are open there, the details band gives
        way when it only holds the selection hint, or when the window is too short for both.
        """
        detail = getattr(self, "detail", None)
        if detail is None:
            return
        body = self.layout()
        wanted = getattr(self, "detail_wanted", True)
        if body is None:
            detail.setVisible(wanted)
            return
        narrow = bool(self.narrow)
        body.setContentsMargins(*((16, 10, 16, 10) if narrow else (24, 14, 24, 14)))
        body.setSpacing(6 if narrow else 10)
        filters = getattr(self, "filter_panel", None)
        crowded = narrow and filters is not None and not filters.isHidden()
        if wanted and crowded:
            if getattr(detail, "hint_only", False):
                wanted = False
            else:
                detail.setVisible(True)
                body.invalidate()
                # Wrapping detail tags make the page height depend on its width.
                need = (body.minimumHeightForWidth(self.width()) if body.hasHeightForWidth()
                        else body.minimumSize().height())
                wanted = need <= self.height()
        detail.setVisible(wanted)

    # ----- draft and applied filters (UI-02) -------------------------------

    def _watch(self, field):
        """Re-check pending edits whenever a filter control changes."""
        widget = field.input
        for signal in ("currentIndexChanged", "toggled", "textChanged", "valueChanged", "dateChanged", "changed"):
            if hasattr(widget, signal):
                getattr(widget, signal).connect(self._sync_pending)
                break
        if field.enabled is not None:
            field.enabled.toggled.connect(self._sync_pending)

    def draft_query(self):
        """What the filter controls currently say, which may differ from the applied query."""
        draft = {name: field.value() for name, field in self.filter_inputs.items()}
        if self.dynamic_catalog:
            draft["filters"] = {name: value for name, value in self._option_values().items() if value}
            draft["sort"] = ((self.sort_input.currentData() or "default") if self.sort_input.count()
                             else (self.params.get("sort") or "default"))
        return draft

    def applied_query(self):
        """The query the visible rows, count, pages and summary were loaded with."""
        applied = {name: self.params.get(name) for name in self.filter_inputs}
        if self.dynamic_catalog:
            applied["filters"] = dict(self.params.get("filters") or {})
            applied["sort"] = self.params.get("sort") or "default"
        return applied

    def has_pending_filters(self):
        if not self.filter_inputs:
            return False
        draft, applied = self.draft_query(), self.applied_query()
        if self.dynamic_catalog and draft["category"] != applied["category"]:
            draft["filters"] = applied["filters"]  # Dependent filters reload with the category.
        return draft != applied

    def _sync_pending(self, *_args):
        if not hasattr(self, "pending_label"):
            return
        pending = self.has_pending_filters()
        tr = self.tr_text
        self.pending_label.setText(tr("catalog.pending", "Changes not applied yet. Choose Apply.") if pending else "")
        self.apply_button.setProperty("variant", "primary" if pending else "")
        self.apply_button.style().unpolish(self.apply_button)
        self.apply_button.style().polish(self.apply_button)
        bind_icon(self.apply_button, "check")

    def _active_filters(self):
        defaults = self._default_params()
        count = sum(1 for name, _kind in self.filter_fields if self.params.get(name) != defaults[name])
        return count + len(self.params.get("filters") or {}) + ((self.params.get("sort") or "default") != "default")

    def _sync_filter_button(self):
        if self.filters_button:
            count = self._active_filters()
            self.filters_button.setText(self.tr_text("action.filters_active", "Filters ({count})", count=count)
                                        if count else self.tr_text("action.filters", "Filters"))

    def apply_filters(self):
        for name, field in self.filter_inputs.items():
            self.params[name] = field.value()
        if self.dynamic_catalog:
            self.params["filters"] = {name: value for name, value in self._option_values().items() if value}
            self.params["sort"] = self.sort_input.currentData() or "default"
        self.refresh()

    def reset_filters(self):
        defaults = self._default_params()
        if self.dynamic_catalog:
            self.filter_inputs["category"].input.setCurrentIndex(0)
            self.sort_input.setCurrentIndex(0)
            for field in self.option_inputs.values():
                field.input.setCurrentIndex(0) if isinstance(field.input, QComboBox) else field.input.clear()
            self.params.pop("filters", None)
            self.params.pop("sort", None)
        for name, kind in self.filter_fields:
            self.params[name] = defaults[name]
            field = self.filter_inputs[name]
            if field.enabled is not None:
                field.enabled.setChecked(False)
            elif field.kind == "bool":
                field.input.setChecked(False)
            elif field.is_text:
                field.input.clear()
        self.search.clear()
        self.refresh()

    def set_filters(self, **values):
        """Set filter parameters from code and reload (used by tests and captures)."""
        self.params.update(values)
        for name, value in values.items():
            field = self.filter_inputs.get(name)
            if field is None:
                continue
            if field.enabled is not None:
                field.enabled.setChecked(value is not None)
            if value is None:
                continue
            if isinstance(field.input, QComboBox):
                field.input.setCurrentIndex(max(0, field.input.findData(value)))
            elif field.kind == "bool":
                field.input.setChecked(value)
            elif field.is_text:
                field.input.setText(value)
            elif field.kind in ("int", "num"):
                field.input.setValue(value)
            elif field.kind == "date":
                field.input.setDate(QDate.fromString(value, Qt.ISODate))
        self.refresh()

    def _week_changed(self, value):
        self.params["week"] = value
        self.refresh()

    def _update_pagination(self):
        self.previous_button.setEnabled(bool(self.cursor_history) and not self.loading)
        self.next_button.setEnabled(bool(self.next_cursor) and not self.loading)
        paged = bool(self.cursor_history) or self.next_cursor is not None
        self.pager.setVisible(paged)
        self.page_label.setText(self.tr_text("status.page", "Page {page}", page=len(self.cursor_history) + 1))

    def refresh(self):
        self.cursor_history.clear()
        self.fetch(None)

    def next(self):
        if self.next_cursor is not None:
            self.cursor_history.append(self.cursor)
            self.fetch(self.next_cursor)

    def previous(self):
        if self.cursor_history:
            self.fetch(self.cursor_history.pop())

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    # ----- loading --------------------------------------------------------

    def fetch(self, cursor):
        tr = self.tr_text
        self.generation += 1
        generation = self.generation
        self.cursor = cursor
        self.loading = True
        self.next_cursor = None
        self.status.setText(tr("status.loading", "Loading records..."))
        self.refresh_button.setEnabled(False)
        if not self.rows:
            self.overlay.set_message(tr("status.loading", "Loading records..."), "running")
        self._sync_filter_button()
        self._update_pagination()
        self.update_actions()
        params = {**self.params, "keyword": self.search.text().strip(), "cursor": cursor, "limit": 40}
        if self.dynamic_catalog and self.catalog_context is None:
            self.load_catalog_context()

        def finish(data, error):
            if generation != self.generation:
                return  # A newer request replaced this one; its late result is ignored.
            self.loading = False
            self.loaded = True
            previous_closed = getattr(self, "failed_code", None) == "category_closed"
            self.failed = error is not None
            self.failed_code = error.code if error else None
            self.refresh_button.setEnabled(True)
            if error:
                self.total = None
                self.render([])
                self.status.setText(tr("status.failed", "Could not load"))
                # One primary location: the banner carries the cause and the single retry (UI-07).
                closed = error.code == "category_closed"
                self.banner.show_message(self.window.error_text(error), "warn" if closed else "error",
                                         "" if closed else tr("action.retry", "Try again"),
                                         None if closed else self.refresh)
            else:
                if self.banner.tone() in ("error", "warn") and (
                        self.banner.action.text() == tr("action.retry", "Try again") or previous_closed):
                    self.banner.clear()
                self.next_cursor = data["next_cursor"]
                self.total = data.get("total")
                self.meta = data.get("meta") or {}
                self.render(data["items"])
                self.status.setText(self._count_text())
                if self.dynamic_catalog:
                    self._show_catalog_meta()
                if self.spec.get("live") and self.meta.get("running"):
                    QTimer.singleShot(LIVE_REFRESH_MS, lambda generation=self.generation: self._live_refresh(generation))
            self.update_actions()
            self._update_pagination()
            self._sync_pending()
        self.window.request(self.key + ".list", params, finish)

    def _count_text(self):
        tr = self.tr_text
        count = len(self.rows)
        if not count:
            return tr("status.none", "No records")
        if self.total is not None and self.total > count:
            return tr("status.results_total", "{count} of {total} records", count=count, total=self.total)
        return tr("status.results", "{count} visible records", count=count)

    def _empty_text(self):
        tr = self.tr_text
        if self.failed:
            if getattr(self, "failed_code", None) == "category_closed":
                return tr("catalog.empty_closed", "This category is closed in the current round.")
            return tr("status.failed_hint", "Nothing to show. The cause and Try again are above.")
        meta = getattr(self, "meta", {}) or {}
        if self.key == "catalog" and meta:
            if not meta.get("complete", True):
                return tr("catalog.empty_incomplete", "No matches in the pages read so far. Use Next to continue.")
            if meta.get("unverified"):
                return tr("catalog.empty_unverified",
                          "No section with confirmed open seats matches. {count} sections have unknown "
                          "availability and are hidden by Open seats only.", count=meta["unverified"])
        if self.search.text().strip() or self._active_filters() or (self.is_schedule and self.params["week"] != 7):
            return tr("status.empty", "No matching records. Change the filters and try again.")
        return tr("status.empty_page", "Nothing here yet.")

    # ----- selection and actions -----------------------------------------

    def selected(self):
        if isinstance(self.table, QTreeWidget):
            item = self.table.currentItem()
            return item.data(0, Qt.UserRole) if item and self.table.selectedItems() else None
        if self.is_schedule and not self.narrow:
            blocks = self.grid.blocks()
            index = self.grid._selected
            return blocks[index].row if 0 <= index < len(blocks) else None
        index = self.table.currentRow()
        rows = self._agenda if self.is_schedule else self.rows
        return rows[index] if 0 <= index < len(rows) and self.table.selectedItems() else None

    def _detail_pairs(self, row):
        tr = self.tr_text
        pairs = []
        # Listed columns first in their table order, then extra fields, then opaque IDs.
        skip = {self.title_field, "course_id"} | ({"code", "course", "section"} if self.key == "catalog" else set())
        skip |= HIDDEN_DETAIL_FIELDS | {name for name in OPTIONAL_DETAIL_FIELDS if not row.get(name)}
        if self.narrow:
            skip |= {"run_summary", "started_at", "finished_at", "department", "nature", "hours"}
        columns = self.spec["columns"]
        names = sorted((name for name in row if name not in skip),
                       key=lambda name: (name == "id" or name.endswith(("_id", "_ids")),
                                         columns.index(name) if name in columns else len(columns)))
        for name in names:
            value = row[name]
            if name == "day" and isinstance(value, int) and 1 <= value <= 7:
                value = tr("day." + DAYS[value - 1].lower(), DAYS[value - 1])
            pairs.append((label_for(tr, name), display(tr, value, name)))
        return pairs

    def update_actions(self):
        tr = self.tr_text
        row = self.selected()
        has_actions = bool(self.action_buttons)
        if row:
            name = record_name(row)
            if self.key == "catalog":
                name = f"{row['code']} {row['course']} \u00b7 {label_for(tr, 'section')} {row['section']}"
            self.detail.show_record(name, detail_tags(tr, row, display, label_for), has_actions)
        else:
            hint = (tr("status.select_action", "Select a record to see its details and actions.") if has_actions
                    else tr("status.select_detail", "Select a record to see its details."))
            self.detail.show_hint(hint, has_actions)
        self.detail_wanted = bool(self.rows) or has_actions
        self._fit_body()
        busy = self.loading or self.action_running
        for entry, action in (*self.action_buttons, *self.menu_items):
            enabled, reason = not busy and row is not None, ""
            if row is None:
                reason = tr("hint.select_record", "Select a record first.")
            elif action["id"] == "registration.withdraw" and not row["can_withdraw"]:
                enabled, reason = False, row.get("withdraw_reason") or tr(
                    "error.withdrawal_blocked", "This section cannot be withdrawn.")
            elif self.key == "catalog" and row.get("read_only") and action["id"] in (
                    "registration.submit", "queue.add", "watchlist.add", "preferences.save"):
                enabled, reason = False, tr("error.registration_read_only",
                                            "University timetable entries are read-only in this round.")
            elif self.key == "facilities" and hasattr(self.window, "session_changed"):
                if action["id"] == "facilities.reserve" and row["status"] != "Available":
                    enabled, reason = False, tr("error.venue_slot", "Select an available time slot.")
                elif action["id"] == "facilities.cancel" and not row["id"].startswith("order-"):
                    enabled, reason = False, tr("error.venue_order", "Select a reservation to cancel.")
            elif action["id"] in VERIFICATION_STEPS.values():
                expected = VERIFICATION_STEPS.get(self.challenge.get(row["id"], {}).get("challenge_kind"))
                if expected != action["id"]:
                    enabled, reason = False, tr("hint.no_challenge", "Sign in first to start verification.")
            entry.setEnabled(enabled)
            entry.setToolTip(reason)
        for entry, _action in self.page_actions:
            entry.setEnabled(not busy)
        self.more_button.setEnabled(any(item.isEnabled() for item, _ in self.menu_items if item.isVisible()))

    def run_action(self, action):
        tr = self.tr_text
        row = self.selected()
        if action["selected"] and not row:
            return
        title = tr("action." + action["id"], action["label"])
        if action["id"] == "queue.test_enrollment":
            # The owner must pick the exact section again; nothing is preselected.
            options = [("", tr("test.choose", "Choose the exact section"))] + [
                (item["section_id"], f"{item['course']} · {item['section_id']}") for item in self.rows]
            self._confirm_action(action, row, title, {"confirm_section_id": options})
            return
        if any(name == "plan_id" for name, _kind in action["fields"]):
            # Offer the existing plans by name instead of asking for an opaque ID.
            self.action_running = True
            self.update_actions()

            def with_plans(data, error):
                self.action_running = False
                self.update_actions()
                plans = [] if error else [(plan["id"], f"{plan['name']} ({plan['id']})") for plan in data["items"]]
                self._confirm_action(action, row, title, {"plan_id": plans} if plans else None)
            self.window.request("plans.list", default_query("plans"), with_plans)
        else:
            choices = None
            if action["id"] == "plans.remove_section" and row and row.get("section_ids"):
                choices = {"section_id": [(value, value) for value in row["section_ids"]]}
            self._confirm_action(action, row, title, choices)

    def build_dialog(self, action, row, title=None, choices=None):
        """Create the confirmation dialog for an action on a row (not yet shown)."""
        tr = self.tr_text
        title = title or tr("action." + action["id"], action["label"])
        defaults = dict(row or {})
        if action["id"] == "watchlist.add":
            defaults.update(interval_seconds=15, keep_awake=True)
        if action["id"] in VERIFICATION_STEPS.values() and row:
            challenge = self.challenge.get(row["id"], {})
            defaults["challenge_id"] = challenge.get("challenge_id", "")
            defaults["_challenge_image"] = challenge.get("challenge_image")
            defaults["_masked_destination"] = challenge.get("masked_destination")
        summary = ""
        if row:
            summary = record_name(row)
            if self.key == "catalog":
                summary = f"{row['code']} {row['course']} \u00b7 {label_for(tr, 'section')} {row['section']}"
                defaults["_facts"] = ' \xb7 '.join((row["teacher"], row["meeting"],
                                                 f"{tr('catalog.seats', 'Seats')} {seats_text(tr, row)}"))
                if action["id"] == "registration.submit" and (section_full(row) or row["conflict"]):
                    defaults["_warning"] = tr(
                        "confirm.section_warning",
                        "This section is full or conflicts with your schedule, so the request is likely to be rejected.")
        if action["id"] == "queue.test_enrollment":
            defaults["_warning"] = tr("confirm.test_warning",
                                      "This sends one real enrollment request for the exact section you choose and "
                                      "leaves a successful enrollment in place. Offline fixture mode sends it only to "
                                      "the synthetic service.")
            defaults["acknowledged"] = False
        return ActionDialog(self, action, title, summary, self.window.action_description(action),
                            defaults, choices, action["id"] in DANGER_ACTIONS)

    def _confirm_action(self, action, row, title, choices):
        params = {action["selected"]: row["id"]} if action["selected"] else {}
        if action["id"] not in DIRECT_ACTIONS:
            dialog = self.build_dialog(action, row, title, choices)
            accepted = dialog.exec_() == QDialog.Accepted
            values = dialog.values() if accepted else {}
            dialog.deleteLater()
            if not accepted:
                return
            params.update(values)
        self.send_action(action, params, row, title)

    def send_action(self, action, params, row, title):
        """Send one confirmed action; its progress and outcome appear as a lower-right notice."""
        tr = self.tr_text
        key = f"action:{self.key}:{action['id']}:{params.get(action['selected'] or 'id', '')}"
        delay = DEFERRED_ACTIONS.get(action["id"])
        if delay:
            notice = self.window.toast(tr("notice.sending", "{action} in {seconds} s", action=title,
                                          seconds=delay // 1000),
                                       tr("notice.cancel_window", "Nothing has been sent yet. Cancel stops it."),
                                       "info", key=key, pending=True)
            deferred = self.window.defer(delay, lambda: self._dispatch(action, params, row, title, notice))
            deferred.notice = notice

            def cancel():
                if deferred.cancel():
                    notice.set_content(title=tr("notice.not_sent", "{action} cancelled", action=title),
                                       detail=tr("notice.not_sent_detail", "The request was not sent."),
                                       tone="info", actions=[], pending=False)
                else:
                    notice.set_content(detail=tr("notice.already_sent", "Already sent. Cancellation is no longer possible."),
                                       actions=[])
                return True
            notice.set_content(actions=[(tr("action.cancel", "Cancel"), cancel)])
            self.pending_deferred = deferred
            return deferred
        notice = self.window.toast(tr("status.working", "Working: {action}...", action=title), "", "info",
                                   key=key, pending=True)
        self._dispatch(action, params, row, title, notice)
        return None

    def _dispatch(self, action, params, row, title, notice):
        tr = self.tr_text
        self.action_running = True
        self.update_actions()
        if action["id"] in DEFERRED_ACTIONS and not notice.closed:
            notice.set_content(title=tr("status.working", "Working: {action}...", action=title),
                               detail=tr("notice.sent", "Sent. Waiting for the verified result."), actions=[],
                               pending=True)
        removed = None
        if action["id"] in UNDOABLE and row:
            removed = (dict(row), next((index for index, item in enumerate(self.rows) if item["id"] == row["id"]), 0))

        def finish(result, error):
            self.action_running = False
            self.update_actions()
            if error:
                self._report_failure(action, title, error, notice)
                if action["id"] == "registration.submit":
                    self.refresh()
                return
            message = self.window.receipt_text(result)
            if result["challenge_id"] and row:
                self.challenge[row["id"]] = result
            elif row and action["id"] in ("session.sign_out", "session.verify"):
                self.challenge.pop(row["id"], None)
            if action["id"] == "accounts.activate":
                self.window.active_account_id = row["id"]
                self.window.invalidate_pages()
            if not result["challenge_id"] and hasattr(self.window, "session_changed"):
                self.window.session_changed(action["id"], result)
            next_step = VERIFICATION_STEPS.get(result["challenge_kind"]) if row else None
            actions = []
            if next_step:
                # Verification is account state: it stays next to the controls as a banner.
                step = next(spec for spec in self.spec["actions"] if spec["id"] == next_step)
                self.banner.show_message(message, "warn", tr("action." + next_step, step["label"]),
                                         lambda: self._continue(row["id"], step))
                self._close(notice)
            elif result["link"]:
                self._finish_notice(notice, tr("result.link_title", "Link resolved"), result["link"], "success")
                self.window.present_link(result["link"])
            elif result["job_id"] and result["status"] == "accepted":
                notice.set_content(title=tr("result.job_checking", "Request {job_id} accepted. Checking its status...",
                                            job_id=result["job_id"]), detail="", pending=True, actions=[])
                self.job_notice = notice
                self.window.track_registration(result["job_id"], page=self)
            else:
                if removed is not None:
                    actions.append((tr("action.undo", "Undo"),
                                    lambda: self._undo(UNDOABLE[action["id"]], removed[0], removed[1], notice)))
                if action["id"] in ("registration.submit", "queue.test_enrollment"):
                    # A verified enrollment: concise title, the readable course and section, and a
                    # secondary Withdraw… that opens the separate, confirmed withdrawal flow (UI-06).
                    section_id = params.get("section_id")
                    actions.append((tr("action.compensate", "Withdraw…"),
                                    lambda: self._offer_withdrawal(section_id)))
                    self._finish_notice(notice, tr("result.enrollment_confirmed", "Enrollment confirmed"),
                                        section_name(row) if row else message, "success", actions)
                    self.refresh()
                    return
                detail = record_name(row) if row and result["message_key"] == "result.completed" else message
                self._finish_notice(notice, tr("status.action_done_title", "{action} completed", action=title),
                                    detail, "success", actions)
            if action["id"] == "registration.withdraw" and "withdrawals" in self.window.pages:
                self.window.pages["withdrawals"].refresh()  # Linked refresh of the history.
            self.refresh()
        self.window.request(action["id"], params, finish)

    def _report_failure(self, action, title, error, notice):
        tr = self.tr_text
        reason = self.window.error_text(error)
        actions = []
        if error.code == "uncertain_result":
            # An uncertain write never offers Undo; it is reconciled before anything else is tried.
            actions.append((tr("action.open_activity", "Open activity"),
                            lambda: self.window.show_route("activity")))
            self._finish_notice(notice, tr("notice.uncertain", "{action}: result not confirmed", action=title),
                                reason, "warn", actions)
            return
        if error.retryable:
            actions.append((tr("action.retry", "Try again"), lambda: self.run_action(action)))
        self._finish_notice(notice, tr("status.action_failed_title", "{action} failed", action=title),
                            reason, "error", actions)

    def _finish_notice(self, notice, title, detail, tone, actions=()):
        if notice.closed:
            notice = self.window.toast(title, detail, tone, actions=actions)
        else:
            notice.set_content(title=title, detail=detail, tone=tone, actions=list(actions), pending=False)
        self.last_notice = notice
        return notice

    @staticmethod
    def _close(notice):
        if not notice.closed:
            notice.dismiss()

    def _undo(self, list_name, record, position, notice):
        """Restore the exact removed record, then report the verified result."""
        tr = self.tr_text
        notice.set_content(title=tr("notice.undoing", "Restoring…"), detail="", actions=[], pending=True)

        def done(result, error):
            if error:
                self._finish_notice(notice, tr("notice.undo_failed", "Could not restore"),
                                    self.window.error_text(error), "error")
            else:
                self._finish_notice(notice, tr("notice.undone", "Restored"),
                                    record_name(record), "success")
            self.refresh()
        self.window.request("lists.restore", {"list": list_name, "record": record, "position": position}, done)
        return True

    def _offer_withdrawal(self, section_id):
        """Compensate a verified enrollment only through a permitted, separately confirmed withdrawal."""
        tr = self.tr_text

        def checked(data, error):
            if error:
                self.window.toast(tr("notice.compensate_failed", "Could not check the enrolled list"),
                                  self.window.error_text(error), "error")
                return
            current = next((row for row in data["items"] if row["section_id"] == section_id), None)
            if current is None or not current["can_withdraw"]:
                self.window.toast(tr("notice.compensate_blocked", "Withdrawal is not available"),
                                  (current or {}).get("withdraw_reason") or tr(
                                      "notice.compensate_missing", "The section is not in your enrolled list."), "warn")
                return
            action = next(spec for spec in PAGES["enrolled"]["actions"] if spec["id"] == "registration.withdraw")
            title = tr("action.compensate_title", "Withdraw the section you just enrolled in")
            dialog = ActionDialog(self, action, title, record_name(current), tr(
                "confirm.compensate", "This sends a separate withdrawal request for this exact section. "
                "It does not undo the earlier request; the result is verified against the enrolled list."),
                {}, None, True)
            accepted = dialog.exec_() == QDialog.Accepted
            dialog.deleteLater()
            if accepted:
                self.send_action(action, {"id": current["id"]}, current, title)
        self.window.request("enrolled.list", default_query("enrolled"), checked)
        return False

    def export_plans(self, path=None):
        tr = self.tr_text
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("action.plans_export", "Export…"),
                                                  "campus-desk-plans.json", "JSON (*.json)")
            if not path:
                return

        def done(data, error):
            if error:
                self.window.toast(tr("notice.export_failed", "Export failed"), self.window.error_text(error), "error")
                return
            Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            self.window.toast(tr("notice.exported", "Plans exported"), str(path), "success")
        self.window.request("registration.export", {}, done)

    def import_plans(self, path=None):
        tr = self.tr_text
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, tr("action.plans_import", "Import…"), "", "JSON (*.json)")
            if not path:
                return
        try:
            bundle = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.window.toast(tr("notice.import_failed", "Import failed"),
                              tr("error.import_rejected", "The file is not a supported plan export."), "error")
            return
        if not isinstance(bundle, dict):
            bundle = {"version": None}

        def done(result, error):
            if error:
                self.window.toast(tr("notice.import_failed", "Import failed"), self.window.error_text(error), "error")
            else:
                self.window.toast(tr("notice.imported", "Plans imported"), self.window.receipt_text(result), "success")
            self.refresh()
        self.window.request("registration.import", {"bundle": bundle}, done)

    def _continue(self, row_id, step):
        """Reselect the profile and open its next verification step."""
        for index, row in enumerate(self.rows):
            if row["id"] == row_id:
                self.table.selectRow(index)
                self.run_action(step)
                return

    def job_finished(self, message, tone):
        notice = getattr(self, "job_notice", None)
        if notice is not None:
            self._finish_notice(notice, message, "", tone)
        else:
            self.window.toast(message, "", tone)
        self.refresh()

    # ----- rendering ------------------------------------------------------

    def render(self, rows):
        selected = self.selected()
        self.rows = rows
        if self.key == "catalog":
            self._render_catalog()
        elif self.spec.get("group_by"):
            self._render_grouped()
        elif self.is_schedule:
            self._render_schedule()
        else:
            self._render_table()
        self.overlay.set_message("" if rows or not self.loaded else self._empty_text(),
                                 "error" if self.failed else "empty")
        if selected:
            self._reselect(selected["id"])
        elif self.key == "accounts" and hasattr(self.window, "session_changed"):
            active = next((row for row in rows if row["active"]), None)
            if active:
                self._reselect(active["id"])
        self.update_actions()

    def _reselect(self, row_id):
        if isinstance(self.table, QTreeWidget):
            for index in range(self.table.topLevelItemCount()):
                parent = self.table.topLevelItem(index)
                candidates = [parent] + [parent.child(child) for child in range(parent.childCount())]
                for item in candidates:
                    data = item.data(0, Qt.UserRole)
                    if data and data["id"] == row_id:
                        self.table.setCurrentItem(item)
                        return
        elif self.is_schedule and not self.narrow:
            for index, block in enumerate(self.grid.blocks()):
                if block.row["id"] == row_id:
                    self.grid.select_index(index)
                    return
        else:
            rows = self._agenda if self.is_schedule else self.rows
            for index, row in enumerate(rows):
                if row["id"] == row_id:
                    self.table.selectRow(index)
                    return

    def refresh_theme(self):
        """Recolor in place: rows, selection, scroll position and filters are kept (U04)."""
        for (item, action) in self.menu_items:
            item.setIcon(make_icon(action["icon"], "danger" if action["id"] in DANGER_ACTIONS else "text"))
        self.banner.refresh_icon()
        self.overlay.refresh_icon()
        if isinstance(self.table, QTableWidget):
            if self.table.verticalHeader().defaultSectionSize() != Metrics.ROW_HEIGHT:
                self.table.verticalHeader().setDefaultSectionSize(Metrics.ROW_HEIGHT)
            for row in range(self.table.rowCount()):
                for column in range(self.table.columnCount()):
                    self._apply_tone(self.table.item(row, column))
        else:
            stack = [self.table.topLevelItem(index) for index in range(self.table.topLevelItemCount())]
            while stack:
                item = stack.pop()
                for column in range(self.table.columnCount()):
                    tone = item.data(column, TONE_ROLE)
                    if tone:
                        item.setIcon(column, make_icon(tone[0], tone[1]) if tone[0] else make_icon(""))
                        item.setForeground(column, QColor(getattr(Color, tone[2])))
                stack.extend(item.child(index) for index in range(item.childCount()))
        if self.grid is not None:
            self.grid.update()
        self.table.viewport().update()

    def _apply_tone(self, item):
        if item is None:
            return
        tone = item.data(TONE_ROLE)
        if tone:
            if tone[0]:
                item.setIcon(make_icon(tone[0], tone[1]))
            item.setForeground(QColor(getattr(Color, tone[2])))

    def set_narrow(self, narrow):
        if narrow == self.narrow:
            if self.key == "catalog":
                self._catalog_columns()
            return
        self.narrow = narrow
        if hasattr(self, "filter_grid"):
            self.filter_grid.setContentsMargins(*((12, 8, 12, 8) if narrow else (14, 10, 14, 10)))
            self.filter_grid.setVerticalSpacing(6 if narrow else 8)
        self._layout_filters()
        self._layout_actions()
        self.search_button.setText("" if narrow else self.tr_text("action.search", "Search"))
        self.search_button.setToolTip(self.tr_text("action.search", "Search"))
        self.search_button.setAccessibleName(self.tr_text("action.search", "Search"))
        self.render(self.rows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_narrow(event.size().width() < 700)
        self._fit_body()

    def _visible_columns(self):
        columns = self.spec["columns"]
        if not self.narrow:
            return columns
        keep = [name for name in columns if name == self.title_field or name in STATUS_FIELDS or name in FLAG_FIELDS]
        for name in columns:
            if len(keep) >= 4:
                break
            if name not in keep and name not in WIDE_FIELDS:
                keep.append(name)
        return [name for name in columns if name in keep]

    def _cell(self, name, value):
        text = display(self.tr_text, value, name)
        item = QTableWidgetItem(text)
        item.setToolTip(text)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        tone = tone_for(name, value) or (("", "muted", "MUTED") if value is None else None)
        if tone:
            item.setData(TONE_ROLE, tone)
            self._apply_tone(item)
        return item

    def _render_table(self):
        columns = self._visible_columns()
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([label_for(self.tr_text, name) for name in columns])
        self.table.setRowCount(len(self.rows))
        numeric = set()
        for index, row in enumerate(self.rows):
            for column, name in enumerate(columns):
                item = self._cell(name, row.get(name))  # Extension 1.1 columns are optional.
                if item.textAlignment() & Qt.AlignRight:
                    numeric.add(column)
                self.table.setItem(index, column, item)
        header = self.table.horizontalHeader()
        stretch = [column for column, name in enumerate(columns) if name == self.title_field or name in WIDE_FIELDS]
        for column, name in enumerate(columns):
            header.setSectionResizeMode(column, QHeaderView.Stretch if column in stretch
                                        else QHeaderView.ResizeToContents)
            if column in numeric:
                self.table.horizontalHeaderItem(column).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.setStretchLastSection(not stretch)
        self.table.clearSelection()

    def _render_catalog(self):
        tr = self.tr_text
        self.table.clear()
        self.table.setColumnCount(6)
        self.table.setHeaderLabels([
            tr("catalog.course_section", "Course / section"), label_for(tr, "teacher"),
            label_for(tr, "credits"), label_for(tr, "meeting"),
            tr("catalog.seats", "Seats"), label_for(tr, "status"),
        ])
        groups = {}
        for row in self.rows:
            groups.setdefault((row.get("category_id", ""), row["course_id"]), []).append(row)
        bold_font = None
        for (category, _course), rows in groups.items():
            first = rows[0]
            if len(rows) == 1 and category in FLAT_CATEGORIES:
                item = QTreeWidgetItem(self.table)
                self._fill_section(item, first, f"{first['code']}  {first['course']} · "
                                                 f"{label_for(tr, 'section')} {first['section']}")
                continue
            counts = group_counts(rows)
            summary = group_summary(counts)
            parent = QTreeWidgetItem(self.table, [f"{first['code']}  {first['course']}   \u2014   {summary}"])
            parent.setFirstColumnSpanned(True)  # The counts never truncate behind the status column.
            parent.setToolTip(0, f"{first['code']} {first['course']}\n{summary}\n" + tr(
                "catalog.group_precedence", "Each section is counted once: full, then conflicting, then unknown, "
                "then available. The service's full flag takes precedence over seat counts."))
            parent.setData(0, Qt.UserRole + 1, summary)
            if bold_font is None:
                bold_font = parent.font(0)
                bold_font.setBold(True)
            parent.setFont(0, bold_font)
            parent.setData(5, TONE_ROLE, ("", "muted", "MUTED"))
            parent.setForeground(5, QColor(Color.MUTED))
            for row in rows:
                child = QTreeWidgetItem(parent)
                self._fill_section(child, row, f"{label_for(tr, 'section')} {row['section']}")
            parent.setExpanded(True)
        self._catalog_columns()

    def _fill_section(self, item, row, label):
        tr = self.tr_text
        full = section_full(row)
        if full:
            tone, text = "full", tr("catalog.full", "Full")
        elif row["conflict"]:
            tone, text = "conflict", tr("catalog.conflict", "Conflict")
        elif full is None:
            tone, text = "unknown", tr("catalog.unknown", "Unknown availability")
        else:
            tone, text = "available", tr("catalog.available", "Available")
        if full and row["conflict"]:
            text += " / " + tr("catalog.conflict", "Conflict")
        if row.get("read_only"):
            text += " · " + tr("catalog.read_only", "Read-only")
        values = [label, row["teacher"], display(tr, row["credits"]), row["meeting"], seats_text(tr, row), text]
        for column, value in enumerate(values):
            item.setText(column, value)
            item.setToolTip(column, value)
        if flag_overrides_counts(row):
            # The service flag says open although every counted seat is taken; the flag takes precedence.
            item.setToolTip(4, tr("catalog.flag_override", "{seats} seats taken. The service still reports this "
                                  "section as open, and its flag takes precedence over the counts.",
                                  seats=seats_text(tr, row)))
            item.setToolTip(5, item.toolTip(4))
        item.setData(0, Qt.UserRole, row)
        item.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
        item.setTextAlignment(4, Qt.AlignRight | Qt.AlignVCenter)
        colors = {"available": ("available", "available", "AVAILABLE"), "full": ("full", "full", "FULL"),
                  "conflict": ("conflict", "conflict", "CONFLICT"), "unknown": ("pending", "muted", "MUTED")}
        item.setData(5, TONE_ROLE, colors[tone])
        item.setIcon(5, make_icon(*colors[tone][:2]))
        item.setForeground(5, QColor(getattr(Color, colors[tone][2])))

    def _render_grouped(self):
        """Tree of runs (or other groups); each group expands to its records."""
        tr = self.tr_text
        group_by = self.spec["group_by"]
        expanded = {self.table.topLevelItem(index).data(0, Qt.UserRole + 1)
                    for index in range(self.table.topLevelItemCount())
                    if self.table.topLevelItem(index).isExpanded()}
        self.expanded_groups |= expanded
        columns = self._visible_columns()
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHeaderLabels([label_for(tr, name) for name in columns])
        groups = {}
        for row in self.rows:
            groups.setdefault(row.get(group_by) or row["id"], []).append(row)
        for index, (group, rows) in enumerate(groups.items()):
            first = rows[0]
            parent = QTreeWidgetItem(self.table, [first.get("run_summary") or str(group)])
            parent.setFirstColumnSpanned(True)
            parent.setData(0, Qt.UserRole + 1, group)
            tone = tone_for("status", first.get("run_state") or "")
            if tone:
                parent.setData(0, TONE_ROLE, tone)
                parent.setIcon(0, make_icon(tone[0], tone[1]))
            font = parent.font(0)
            font.setBold(True)
            parent.setFont(0, font)
            for row in rows:
                child = QTreeWidgetItem(parent, ["" if row.get(name) is None else display(tr, row.get(name), name)
                                                 for name in columns])
                child.setData(0, Qt.UserRole, row)
                for column, name in enumerate(columns):
                    child.setToolTip(column, child.text(column))
                    if isinstance(row.get(name), (int, float)) and not isinstance(row.get(name), bool):
                        child.setTextAlignment(column, Qt.AlignRight | Qt.AlignVCenter)
            parent.setExpanded(group in self.expanded_groups or (index == 0 and first.get("run_state") == "Running")
                               or (not self.expanded_groups and index == 0))
        header = self.table.header()
        header.setStretchLastSection(True)
        for column in range(len(columns)):
            header.setSectionResizeMode(column, QHeaderView.Interactive if column else QHeaderView.Stretch)

    def _live_refresh(self, generation):
        """Re-read progress while a run is active; a newer request, a hidden or a closed page stops it."""
        try:
            if generation != self.generation or self.loading or not self.isVisible():
                return
        except RuntimeError:
            return  # The window was closed before the timer fired.
        self.fetch(self.cursor)

    # ----- catalog context, selectors, history and presets ---------------

    def load_catalog_context(self):
        tr = self.tr_text
        self.catalog_context = {}

        def done(data, error):
            if error:
                self.catalog_context = None
                self.context_line.setText(self.window.error_text(error))
                return
            self.catalog_context = data
            combo = self.filter_inputs["category"].input
            current = combo.currentData() or ""
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(tr("catalog.all_categories", "All available categories"), "")
            model = combo.model()
            for category in data["categories"]:
                label = category["label"] + (" " + tr("catalog.read_only_suffix", "(read-only)")
                                             if category["read_only"] else "")
                combo.addItem(label, category["id"])
                index = combo.count() - 1
                combo.setItemData(index, category["reason"] or category["server_label"], Qt.ToolTipRole)
                if not category["enabled"]:
                    model.item(index).setEnabled(False)
                    combo.setItemText(index, f"{label} — {category['reason']}")
            combo.setCurrentIndex(max(0, combo.findData(current)))
            combo.blockSignals(False)
            self._show_catalog_meta()
        self.window.request("registration.context", {}, done)

    def _category_changed(self):
        """A new category clears only the dependent filter values, then loads its dictionaries."""
        tr = self.tr_text
        combo = self.filter_inputs["category"].input
        category = combo.currentData() or ""
        combo.setToolTip(combo.currentText())  # The full name when a compact window shortens it.
        for field in self.option_inputs.values():
            self.option_grid.removeWidget(field.widget)
            field.widget.deleteLater()
        self.option_inputs = {}
        self.option_hint.setVisible(not category)
        self._sync_pending()
        self.options_generation += 1
        generation = self.options_generation
        if not category:
            return

        def done(data, error):
            if generation != self.options_generation or error:
                return
            for index, spec in enumerate(data["filters"]):
                choices = None if spec["free_text"] else [("", tr("catalog.any", "Any"))] + [
                    (choice["value"], choice["label"]) for choice in spec["choices"]]
                field = Field(tr, spec["name"], "text", None, choices, inline=True)
                field.label = spec["label"]
                if field.is_text:
                    field.input.setPlaceholderText(spec["label"])
                    field.input.returnPressed.connect(self.apply_filters)
                field.input.setAccessibleName(spec["label"])
                field.input.setToolTip(spec["label"])
                wrapper = QWidget()
                line = QHBoxLayout(wrapper)
                line.setContentsMargins(0, 0, 0, 0)
                line.addWidget(QLabel(spec["label"]))
                line.addWidget(field.widget, 1)
                field.widget = wrapper
                self.option_inputs[spec["name"]] = field
                self._watch(field)
                applied = (self.params.get("filters") or {}).get(spec["name"])
                if applied and self.params.get("category") == category:
                    if isinstance(field.input, QComboBox):
                        field.input.setCurrentIndex(max(0, field.input.findData(applied)))
                    else:
                        field.input.setText(applied)
            self.sort_input.clear()
            for sort in data["sorts"]:
                self.sort_input.addItem(tr("catalog.sort." + sort["value"], sort["label"]), sort["value"])
            applied_sort = self.params.get("sort") or "default"
            self.sort_input.setCurrentIndex(max(0, self.sort_input.findData(applied_sort)))
            self._layout_options()
            polish_controls(self.option_panel)
            self._sync_pending()
        self.window.request("registration.options", {"category": category}, done)

    def _option_values(self):
        return {name: field.value() for name, field in self.option_inputs.items()}

    def _show_catalog_meta(self):
        tr = self.tr_text
        context, meta = self.catalog_context or {}, self.meta or {}
        parts = [context.get("account") or meta.get("account"),
                 tr("catalog.term", "Term {term}", term=context.get("term") or meta.get("term") or "?"),
                 tr("catalog.round", "{round} ({code})", round=context.get("batch_name") or "Round", code=context.get("batch") or meta.get("batch") or "?")]
        if context and not context.get("can_select"):
            parts.append(context.get("closed_reason"))
        if meta.get("fetched_at"):
            parts.append(tr("catalog.updated", "Updated {time}", time=display(tr, meta["fetched_at"], "fetched_at")))
        if meta:
            if meta.get("complete"):
                parts.append(tr("catalog.complete", "All {pages} pages read across {count} categories",
                                pages=meta.get("fetched_pages", 0), count=len(meta.get("scope", []))))
            else:
                parts.append(tr("catalog.partial", "More pages remain"))
            if meta.get("closed_categories"):
                parts.append(tr("catalog.closed_categories", "Closed: {categories}",
                                categories=", ".join(meta["closed_categories"])))
            if meta.get("unverified"):
                parts.append(tr("catalog.unverified", "{count} with unknown availability", count=meta["unverified"]))
        self.context_line.setText("  ·  ".join(part for part in parts if part))

    def current_query(self):
        return {"keyword": self.search.text().strip(), "category": self.filter_inputs["category"].value() or "",
                "filters": {name: value for name, value in self._option_values().items() if value},
                "sort": self.sort_input.currentData() or "default",
                "open_only": self.filter_inputs["open_only"].value(),
                "hide_conflicts": self.filter_inputs["hide_conflicts"].value(),
                "min_credits": self.filter_inputs["min_credits"].value(),
                "max_credits": self.filter_inputs["max_credits"].value()}

    def apply_query(self, query):
        """Apply a saved or recent query to the visible controls, then search."""
        self.search.setText(query.get("keyword") or "")
        combo = self.filter_inputs["category"].input
        combo.setCurrentIndex(max(0, combo.findData(query.get("category") or "")))
        self.set_filters(open_only=bool(query.get("open_only")), hide_conflicts=bool(query.get("hide_conflicts")),
                         min_credits=query.get("min_credits"), max_credits=query.get("max_credits"))
        self.params["filters"] = dict(query.get("filters") or {})
        self.params["sort"] = query.get("sort") or "default"
        self.refresh()

    def _fill_recent(self):
        tr = self.tr_text
        self.recent_menu.clear()
        loading = self.recent_menu.addAction(tr("status.loading", "Loading records..."))
        loading.setEnabled(False)

        def done(data, error):
            self.recent_menu.clear()
            items = [] if error else data["items"]
            if not items:
                self.recent_menu.addAction(tr("catalog.no_history", "No recent searches")).setEnabled(False)
            for item in items[:20]:
                self.recent_menu.addAction(item["label"], lambda query=item["query"]: self.apply_query(query))
        self.window.request("catalog.history", default_query("favorites"), done)

    def _fill_presets(self):
        tr = self.tr_text
        self.presets_menu.clear()
        self.presets_menu.addAction(tr("catalog.save_preset", "Save current filters…"), self.save_preset)

        def done(data, error):
            items = [] if error else data["items"]
            if items:
                self.presets_menu.addSeparator()
            for item in items:
                self.presets_menu.addAction(item["label"], lambda query=item["query"]: self.apply_query(query))
            if items:
                manage = self.presets_menu.addMenu(tr("catalog.manage_presets", "Rename or delete"))
                for item in items:
                    entry = manage.addMenu(item["label"])
                    entry.addAction(tr("action.rename", "Rename…"), lambda preset=item: self.rename_preset(preset))
                    entry.addAction(tr("action.delete", "Delete"), lambda preset=item: self.delete_preset(preset))
        self.window.request("catalog.presets", default_query("favorites"), done)

    def _ask_name(self, title, initial=""):
        panel = ModalPanel(self, title)
        field = make_field(self.tr_text("catalog.preset_name", "Preset name"))
        field.setText(initial)
        panel.content.addWidget(field)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=panel.card)
        buttons.accepted.connect(panel.accept)
        buttons.rejected.connect(panel.reject)
        panel.content.addWidget(buttons)
        accepted = panel.exec_()
        name = field.text().strip()
        panel.deleteLater()
        return name if accepted else None

    def save_preset(self, name=None):
        tr = self.tr_text
        name = name or self._ask_name(tr("catalog.save_preset", "Save current filters…"))
        if not name:
            return
        self.window.request("catalog.save_preset", {"name": name, "query": self.current_query()},
                            lambda result, error: self.window.toast(
                                tr("notice.preset_saved", "Preset saved") if not error else
                                tr("notice.preset_failed", "Preset not saved"),
                                name if not error else self.window.error_text(error),
                                "success" if not error else "error"))

    def rename_preset(self, preset, name=None):
        tr = self.tr_text
        name = name or self._ask_name(tr("action.rename", "Rename…"), preset["label"])
        if name:
            self.window.request("catalog.rename_preset", {"id": preset["id"], "name": name},
                                lambda result, error: self.window.toast(
                                    tr("notice.preset_renamed", "Preset renamed") if not error else
                                    self.window.error_text(error), name, "success" if not error else "error"))

    def delete_preset(self, preset):
        tr = self.tr_text
        self.window.request("catalog.delete_preset", {"id": preset["id"]},
                            lambda result, error: self.window.toast(
                                tr("notice.preset_deleted", "Preset deleted") if not error else
                                self.window.error_text(error), preset["label"], "success" if not error else "error"))

    def _catalog_columns(self):
        if not hasattr(self, "table") or self.table.columnCount() != 6:
            return
        header = self.table.header()
        header.setStretchLastSection(False)
        for column in (2, 4):
            self.table.headerItem().setTextAlignment(column, Qt.AlignRight | Qt.AlignVCenter)
        scale = max(1.0, Metrics.FONT_SIZE / 13)
        seats, status, credits = (round(width * scale) for width in (72, 190, 62))
        width = max(450, self.table.viewport().width())
        flexible = width - seats - status - (0 if self.narrow else credits)
        teacher = 0 if self.narrow else max(112, round(flexible * 0.20))
        meeting = max(88, round((flexible - teacher) * 0.40))
        for column, size in ((1, teacher), (2, credits), (3, meeting), (4, seats), (5, status)):
            header.setSectionResizeMode(column, QHeaderView.Interactive)
            if size:
                self.table.setColumnWidth(column, size)
        for column in range(6):
            self.table.setColumnHidden(column, self.narrow and column in (1, 2))
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for index in range(self.table.topLevelItemCount()):
            # In the narrow layout the course row spans the table so its title is never cut.
            item = self.table.topLevelItem(index)
            if item.data(0, Qt.UserRole) is None:
                # A course group: its counts span the row at every width so they are never truncated (UI-12).
                item.setFirstColumnSpanned(True)
                title, summary = (item.toolTip(0).split("\n") + ["", ""])[:2]
                item.setText(0, f"{title}   —   {summary}" if summary else title)
                continue
            item.setFirstColumnSpanned(self.narrow)
            item.setText(0, item.toolTip(0).replace("\n", '  \xb7  ') if self.narrow else item.toolTip(0).split("\n", 1)[0])

    def _render_schedule(self):
        tr = self.tr_text
        names = [tr("day." + day.lower(), day) for day in DAYS]
        self._agenda = sorted(self.rows, key=lambda row: (row["day"], row["start_period"]))
        self.content.setCurrentWidget(self.table if self.narrow else self.grid)
        if not self.narrow:
            self.grid.set_rows(self.rows, names, self._empty_text() if self.loaded else "",
                               labels=(tr("schedule.planned", "Planned"), tr("schedule.overlap", "Overlap")))
            return
        columns = [tr("field.day", "Day"), label_for(tr, "period"), label_for(tr, "course"), label_for(tr, "room")]
        if self.key == "preview":
            columns.append(label_for(tr, "state"))
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(self._agenda))
        for index, row in enumerate(self._agenda):
            values = (names[row["day"] - 1], f"{row['start_period']}-{row['end_period']}", row["course"], row["room"])
            if self.key == "preview":
                values += (row["state"],)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(index, column, item)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(len(columns)):
            header.setSectionResizeMode(column, QHeaderView.Stretch if column >= 2 else QHeaderView.ResizeToContents)
        self.table.clearSelection()
