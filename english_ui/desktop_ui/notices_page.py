"""Notices: sources, subscriptions and rules, persistent read state and explicit Open (N01-N03).

The feed reads every enabled source; a failing source is listed with its
error and a retry while the other sources stay readable. A notice's original
page opens only when the person chooses Open. `NoticePoller` checks the
enabled sources in the background at the chosen interval and raises a
notification for new unread items when desktop notifications are on.
"""

from __future__ import annotations

from datetime import date, timedelta

from PyQt5.QtCore import QObject, Qt, QTimer
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from .service_pages import FactGrid, ServicePage, date_edit, iso_date, section, show, updated_text
from .theme import Color, polish_controls
from .widgets import CheckBox, Switch, make_field, muted_label, styled_button


class NoticesPage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "notices", "Notices",
                         "Choose a source to browse its notices. Open original opens the selected notice in your browser.",
                         scroll=False)
        self.settings_button = styled_button("Subscriptions", "settings", tooltip="Sources, rules and polling")
        self.settings_button.clicked.connect(self.edit_subscriptions)
        self.actions.insertWidget(0, self.settings_button)
        bar = QHBoxLayout()
        self.search = make_field("Search titles and summaries", "search")
        self.search.setAccessibleName("Search notices")
        self.search.returnPressed.connect(self.load_feed)
        self.from_date = date_edit(date.today() - timedelta(days=60), "From date")
        self.unread_only = CheckBox("Unread only")
        self.unread_only.toggled.connect(lambda _value: self._show_items())
        apply = styled_button("Search", "search", "primary")
        apply.clicked.connect(self.load_feed)
        bar.addWidget(self.search, 1)
        bar.addWidget(QLabel("Since"))
        bar.addWidget(self.from_date)
        bar.addWidget(self.unread_only)
        bar.addWidget(apply)
        self.body.addLayout(bar)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        heading = QLabel("Sources")
        heading.setObjectName("sectionTitle")
        left_layout.addWidget(heading)
        self.source_list = QListWidget()
        self.source_list.setObjectName("picker")
        self.source_list.setAccessibleName("Notice sources")
        self.source_list.currentItemChanged.connect(lambda item, _old: self._source_selected(item))
        left_layout.addWidget(self.source_list, 1)
        self.split.addWidget(left)
        middle = QWidget()
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        self.items_list = QListWidget()
        self.items_list.setObjectName("picker")
        self.items_list.setAccessibleName("Notices")
        self.items_list.setWordWrap(True)
        self.items_list.currentItemChanged.connect(lambda item, _old: self.show_detail(item))
        middle_layout.addWidget(self.items_list, 1)
        self.count = muted_label("")
        middle_layout.addWidget(self.count)
        self.split.addWidget(middle)
        detail, detail_layout = section("Notice")
        self.detail_title = detail.findChild(QLabel)
        self.detail_title.setWordWrap(True)
        self.detail_facts = FactGrid(1)
        detail_layout.addWidget(self.detail_facts)
        row = QHBoxLayout()
        self.open_button = styled_button("Open original", "open_external", "primary",
                                         tooltip="Open the source page in your browser")
        self.open_button.clicked.connect(self.open_notice)
        self.read_button = styled_button("Mark as unread", "check")
        self.read_button.clicked.connect(self.toggle_read)
        row.addWidget(self.open_button)
        row.addWidget(self.read_button)
        row.addStretch(1)
        detail_layout.addLayout(row)
        detail_layout.addStretch(1)
        self.split.addWidget(detail)
        self.split.setSizes([220, 460, 320])
        self.body.addWidget(self.split, 1)
        self.sources = []
        self.items = []
        self.errors = []
        self.settings = {}
        polish_controls(self)

    def clear(self):
        self.source_list.clear()
        self.items_list.clear()
        self.items = []
        self.show_detail(None)

    def load(self, force=False):
        def done(data, error):
            if error:
                return
            self.sources = data["sources"]
            self.settings = {"poll_minutes": data["poll_minutes"], "desktop": data["desktop"]}
            self._show_sources()
            self.load_feed()
        self.call("notices.sources", {}, done)

    def _show_sources(self):
        selected = self.source_list.currentItem()
        source_id = selected.data(Qt.UserRole) if selected else None
        position = self.source_list.verticalScrollBar().value()
        self.source_list.blockSignals(True)
        self.source_list.clear()
        errors = {error["source_id"]: error["message"] for error in self.errors}
        for source in self.sources:
            state = errors.get(source["id"]) or source.get("last_error")
            subtitle = (f"Error: {state}" if state else
                        f"Read {source['last_success_at'][11:16]} UTC" if source.get("last_success_at") else "")
            item = QListWidgetItem(source["name"] + (f"\n{subtitle}" if subtitle else ""))
            item.setData(Qt.UserRole, source["id"])
            item.setFlags(item.flags() & ~Qt.ItemIsUserCheckable)
            if state:
                item.setForeground(QColor(Color.FULL))
                item.setToolTip(state)
            self.source_list.addItem(item)
            if source["id"] == source_id:
                self.source_list.setCurrentItem(item)
        if self.source_list.currentItem() is None and self.source_list.count():
            self.source_list.setCurrentRow(0)
        self.source_list.verticalScrollBar().setValue(position)
        self.source_list.blockSignals(False)

    def _source_selected(self, item):
        if item is not None:
            self.load_feed()

    def save_subscriptions(self, enabled, rules=None, minutes=None, desktop=None):
        params = {"enabled": enabled,
                  "rules": rules if rules is not None else {source["id"]: source.get("rules", [])
                                                            for source in self.sources},
                  "poll_minutes": minutes or self.settings.get("poll_minutes", 30),
                  "desktop": self.settings.get("desktop", True) if desktop is None else desktop}

        def done(_data, error):
            if error:
                self.window.toast("Subscriptions not saved", self.window.error_text(error), "error")
                return
            self.window.notice_settings_changed()
            self.load()
        self.window.request("notices.update_subscriptions", params, done)

    def load_feed(self):
        source = self.source_list.currentItem()
        self.items = []
        self.rows = []
        self._show_items()
        if source is None:
            self.count.setText("No notice sources available")
            return
        params = {"source_ids": [source.data(Qt.UserRole)], "from_date": iso_date(self.from_date),
                  "keyword": self.search.text().strip(), "limit": 200}
        self.count.setText("Loading notices…")

        def done(data, error):
            if error:
                self.count.setText("Could not load this source. Choose Refresh to try again.")
                return
            self.items = data["items"]
            self.rows = self.items
            self.errors = data["errors"]
            self._show_items()
            self._show_sources()
            if self.errors:
                text = "; ".join(f"{error['source']}: {error['message']}" for error in self.errors)
                self.banner.show_message(f"Some sources could not be read: {text}", "warn", "Try again",
                                         self.load_feed)
            elif self.banner.tone() == "warn":
                self.banner.clear()
            self.meta.setText(updated_text(data.get("fetched_at")) + f" · {data['unread']} unread")
        self.call("notices.feed", params, done)

    def _show_items(self):
        current = self.items_list.currentItem().data(Qt.UserRole) if self.items_list.currentItem() else None
        self.items_list.blockSignals(True)
        self.items_list.clear()
        shown = [item for item in self.items if not self.unread_only.isChecked() or not item["read"]]
        for notice in shown:
            dot = "● " if not notice["read"] else ""
            text = f"{dot}{notice['title']}\n{notice['source']} · {notice.get('published_at') or 'Undated'}"
            if notice.get("summary"):
                text += f"\n{notice['summary']}"
            entry = QListWidgetItem(text)
            entry.setData(Qt.UserRole, notice["id"])
            entry.setToolTip(notice["title"])
            font = entry.font()
            font.setBold(not notice["read"])
            entry.setFont(font)
            self.items_list.addItem(entry)
            if notice["id"] == current:
                self.items_list.setCurrentItem(entry)
        self.items_list.blockSignals(False)
        if shown and self.items_list.currentItem() is None:
            self.items_list.setCurrentRow(0)
        self.count.setText(f"{len(shown)} of {len(self.items)} notices" if shown else "No matching notices")
        self.show_detail(self.items_list.currentItem())

    def _notice(self, item):
        if item is None:
            return None
        return next((notice for notice in self.items if notice["id"] == item.data(Qt.UserRole)), None)

    def show_detail(self, item):
        notice = self._notice(item)
        if notice is None:
            self.detail_title.setText("Notice")
            self.detail_facts.set_message("Select a notice to read its summary.")
            self.open_button.setEnabled(False)
            self.read_button.setEnabled(False)
            return
        self.detail_title.setText(notice["title"])
        self.detail_facts.set_pairs([("Source", notice["source"]), ("Published", notice.get("published_at")),
                                     ("Summary", notice.get("summary")), ("Tags", ", ".join(notice.get("tags") or []))])
        self.open_button.setEnabled(bool(notice.get("has_link")))
        self.read_button.setEnabled(True)
        self.read_button.setText("Mark as unread" if notice["read"] else "Mark as read")
        polish_controls(self)

    def open_notice(self):
        notice = self._notice(self.items_list.currentItem())
        if notice is None:
            return

        def done(data, error):
            if error:
                self.window.toast("Open failed", self.window.error_text(error), "error")
                return
            notice["read"] = True
            self._show_items()
            self.open_link(data.get("link"), "the notice")
        self.window.request("notices.open", {"id": notice["id"]}, done)

    def toggle_read(self):
        notice = self._notice(self.items_list.currentItem())
        if notice is None:
            return
        target = not notice["read"]

        def done(_data, error):
            if not error:
                notice["read"] = target
                self._show_items()
        self.window.request("notices.set_read", {"id": notice["id"], "read": target}, done)

    def edit_subscriptions(self):
        from .chrome import ModalPanel

        panel = ModalPanel(self.window, "Notice subscriptions")
        panel.setMinimumWidth(460)
        panel.content.addWidget(muted_label("Followed sources are read together. Rules keep only notices whose title "
                                            "contains one of the words (one per line); leave empty to keep all.",
                                            wrap=True))
        boxes, rules = {}, {}
        for source in self.sources:
            box = CheckBox(source["name"])
            box.setChecked(source["enabled"])
            panel.content.addWidget(box)
            text = QPlainTextEdit("\n".join(source.get("rules") or []))
            text.setFixedHeight(46)
            text.setPlaceholderText("Title keywords, one per line")
            text.setAccessibleName(f"{source['name']} rules")
            panel.content.addWidget(text)
            boxes[source["id"]], rules[source["id"]] = box, text
        row = QHBoxLayout()
        row.addWidget(QLabel("Check every"))
        minutes = QSpinBox()
        minutes.setRange(5, 1440)
        minutes.setSuffix(" minutes")
        minutes.setValue(self.settings.get("poll_minutes", 30))
        minutes.setAccessibleName("Polling interval")
        row.addWidget(minutes)
        row.addStretch(1)
        panel.content.addLayout(row)
        desktop = Switch("Show a notification for new notices")
        desktop.setChecked(self.settings.get("desktop", True))
        panel.content.addWidget(desktop)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = styled_button("Cancel")
        cancel.clicked.connect(panel.reject)
        save = styled_button("Save", "check", "primary")
        save.clicked.connect(panel.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        panel.content.addLayout(buttons)
        polish_controls(panel)
        if panel.exec_():
            self.save_subscriptions([key for key, box in boxes.items() if box.isChecked()],
                                    {key: [line for line in text.toPlainText().splitlines() if line.strip()]
                                     for key, text in rules.items()}, minutes.value(), desktop.isChecked())
        panel.deleteLater()

    def focus_search(self):
        self.search.setFocus()

    def set_narrow(self, narrow):
        self.split.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)


class NoticePoller(QObject):
    """Background check of followed sources; new unread notices raise one notification (N02)."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.known: set[str] | None = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.poll)
        self.minutes = 30
        self.desktop = True

    def start(self, delay_ms=60_000):
        self.timer.start(delay_ms)

    def reset(self):
        self.known = None
        self.start(5_000)

    def poll(self):
        def settings(data, error):
            if error:
                self.start(self.minutes * 60_000)
                return
            self.minutes, self.desktop = data["poll_minutes"], data["desktop"]
            self.window.request("notices.feed", {"limit": 200}, feed)

        def feed(data, error):
            self.start(self.minutes * 60_000)
            if error:
                return
            unread = {item["id"]: item for item in data["items"] if not item["read"]}
            if self.known is not None and self.desktop:
                fresh = [item for key, item in unread.items() if key not in self.known]
                if fresh:
                    title = fresh[0]["title"] if len(fresh) == 1 else f"{len(fresh)} new notices"
                    self.window.toast(title, ", ".join(sorted({item["source"] for item in fresh})), "info",
                                      actions=[("Open Notices", lambda: self.window.show_route("notices"))])
            self.known = set(unread) | (self.known or set())
        self.window.request("notices.sources", {}, settings)
