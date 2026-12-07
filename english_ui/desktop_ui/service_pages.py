"""Redesigned student-service pages: shared building blocks plus profile, card/wallet and fitness.

Every page talks to the Gateway only (`window.request`), so the offline
fixture composition and the owner's live composition render the same page
arrangement from the same normalized responses (see student_services.py).
Pages keep the contract-page interface the window expects: `generation`,
`loading`, `loaded`, `total`, `status`, `banner`, `render`, `refresh`,
`refresh_theme` and `focus_search`.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta

from PyQt5.QtCore import QDate, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import icons
from .datetime_picker import CompactDateEdit
from .theme import Color, Metrics, polish_controls
from .widgets import Banner, make_field, muted_label, styled_button

NOT_PROVIDED = "Not provided"


# ----- formatting --------------------------------------------------------------

def money(cents, signed=False):
    if cents is None:
        return "—"
    value = abs(int(cents)) / 100
    sign = ("+" if cents > 0 else "−" if cents < 0 else "") if signed else ("−" if cents < 0 else "")
    return f"{sign}¥{value:,.2f}"


def local_time(value, with_seconds=False):
    """An ISO instant shown in this device's time zone; None stays a dash."""
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    return parsed.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")


def updated_text(value, cached=False):
    text = f"Updated {local_time(value)}" if value else "Not loaded yet"
    return text + (" · cached result" if cached else "")


def show(value):
    return NOT_PROVIDED if value in (None, "") else str(value)


# ----- building blocks ---------------------------------------------------------

class Tile(QFrame):
    """A labeled value: eyebrow, large value and an optional note."""

    def __init__(self, label, value="—", note=""):
        super().__init__()
        self.setObjectName("band")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)
        self.label = QLabel(label)
        self.label.setObjectName("eyebrow")
        self.value = QLabel(value)
        self.value.setObjectName("tileValue")
        self.value.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.note = muted_label(note, wrap=True)
        layout.addWidget(self.label)
        layout.addWidget(self.value)
        layout.addWidget(self.note)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)  # Never squeezed below its text.

    def set(self, value, note=None, tone=""):
        self.value.setText(value)
        self.value.setStyleSheet(f"color: {tone_color(tone)};" if tone else "")
        if note is not None:
            self.note.setText(note)


def tone_color(tone):
    return {"positive": Color.AVAILABLE, "negative": Color.FULL, "caution": Color.CONFLICT,
            "muted": Color.MUTED}.get(tone, Color.TEXT)


class FactGrid(QWidget):
    """Label/value pairs that reflow between two and four columns."""

    def __init__(self, columns=2):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(6)
        self.columns = columns
        self.pairs = []
        self.values = {}

    def set_pairs(self, pairs):
        self.pairs = list(pairs)
        self.message = None
        self._layout()

    def set_message(self, text):
        """A single quiet line instead of label/value pairs (for example "Select a record")."""
        self.pairs = []
        self.message = text
        self._layout()

    def set_columns(self, columns):
        if columns != self.columns:
            self.columns = columns
            self._layout()

    def _layout(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.values = {}
        for column in range(8):
            self.grid.setColumnStretch(column, 0)
        if getattr(self, "message", None):
            self.grid.addWidget(muted_label(self.message, wrap=True), 0, 0)
            self.grid.setColumnStretch(0, 1)
            return
        for index, (label, value) in enumerate(self.pairs):
            row, column = divmod(index, self.columns)
            name = muted_label(label)
            text = QLabel(show(value))
            text.setWordWrap(True)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            text.setAccessibleName(label)
            if value in (None, ""):
                text.setProperty("role", "muted")
            self.grid.addWidget(name, row * 2, column)
            self.grid.addWidget(text, row * 2 + 1, column)
            self.grid.setColumnStretch(column, 1)
            self.values[label] = text


def section(title, subtitle=""):
    frame = QFrame()
    frame.setObjectName("band")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)
    head = QLabel(title)
    head.setObjectName("sectionTitle")
    layout.addWidget(head)
    if subtitle:
        layout.addWidget(muted_label(subtitle, wrap=True))
    return frame, layout


def data_table(columns, stretch=None):
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(Metrics.ROW_HEIGHT)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setTabKeyNavigation(False)
    table.setFocusPolicy(Qt.StrongFocus)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setSectionsClickable(False)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    if stretch is not None:
        header.setSectionResizeMode(stretch, QHeaderView.Stretch)
    else:
        header.setStretchLastSection(True)
    return table


def cell(text, tone="", align=None, tooltip=""):
    item = QTableWidgetItem(text)
    if tone:
        item.setForeground(QColor(tone_color(tone)))
    if align is not None:
        item.setTextAlignment(int(align | Qt.AlignVCenter))
    if tooltip:
        item.setToolTip(tooltip)
    return item


def date_edit(value: date, name):
    edit = CompactDateEdit(QDate(value.year, value.month, value.day))
    edit.setAccessibleName(name)
    edit.setMinimumWidth(130)  # The full date stays readable next to the calendar button.
    return edit


def iso_date(edit):
    return edit.date().toString("yyyy-MM-dd")


class ServicePage(QWidget):
    """Common header, banner and request plumbing for the student-service pages."""

    narrow_changed = pyqtSignal(bool)

    def __init__(self, window, key, title, description, eyebrow="Student services", scroll=True):
        super().__init__()
        self.window = window
        self.key = key
        self.generation = 0
        self.action_running = False
        self.loading = False
        self.loaded = False
        self.total = None
        self.rows = []
        self.narrow = None
        self.epoch = 0  # Changes when the page is cleared for another account.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body_host = QWidget()
        if scroll:
            area = QScrollArea()
            area.setObjectName("pageScroll")
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setWidget(body_host)
            outer.addWidget(area)
            self.scroll_area = area
        else:
            outer.addWidget(body_host)
            self.scroll_area = None
        self.body = QVBoxLayout(body_host)
        self.body.setContentsMargins(24, 14, 24, 14)
        self.body.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(8)
        heading = QVBoxLayout()
        heading.setSpacing(0)
        small = QLabel(eyebrow)
        small.setObjectName("eyebrow")
        heading.addWidget(small)
        self.title = QLabel(title)
        self.title.setObjectName("pageTitle")
        heading.addWidget(self.title)
        header.addLayout(heading, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        header.addLayout(self.actions)
        self.body.addLayout(header)
        self.description = muted_label(description, wrap=True)
        self.body.addWidget(self.description)
        self.meta = muted_label("")
        self.meta.setAccessibleName(f"{title} data status")
        self.body.addWidget(self.meta)
        self.banner = Banner("Dismiss")
        self.body.addWidget(self.banner)
        self.status = muted_label("")
        self.status.hide()
        self.refresh_button = styled_button("Refresh", "refresh", tooltip="Read again from the service")
        self.refresh_button.clicked.connect(lambda: self.refresh(force=True))
        self.actions.addWidget(self.refresh_button)

    # ----- contract-page interface -----------------------------------------------

    def refresh(self, force=False):
        self.load(force)

    def load(self, force=False):
        raise NotImplementedError

    def render(self, rows):
        """Called by the window when the account changes: forget what was shown."""
        self.rows = list(rows)
        self.epoch += 1
        self.meta.setText("")
        self.clear()

    def clear(self):
        pass

    def refresh_theme(self):
        self.banner.refresh_icon()
        polish_controls(self)

    def focus_search(self):
        self.refresh_button.setFocus()

    # ----- plumbing --------------------------------------------------------------

    def error_text(self, error):
        return self.window.error_text(error)

    def call(self, operation, params, done, *, busy=True, quiet=False):
        """A provider call whose late result is dropped when the page or account moved on."""
        self.generation += 1 if busy else 0
        generation = self.generation
        if busy:
            self.loading = True
            self.refresh_button.setEnabled(False)

        def finish(data, error):
            if generation != self.generation:
                return
            if busy:
                self.loading = False
                self.loaded = True
                self.refresh_button.setEnabled(True)
            if error and not quiet:
                self.banner.show_message(self.error_text(error), "warn" if error.code == "disconnected"
                                         else "error", "Try again", lambda: self.refresh(force=True))
            elif not error and busy and self.banner.tone() == "error":
                self.banner.clear()
            done(data, error)
        self.window.request(operation, params, finish)

    def side_call(self, operation, params, done):
        """A secondary read (photo, image layer, booking) that a newer main request does not cancel.

        It is dropped only when the page is cleared for another account.
        """
        epoch = self.epoch

        def finish(data, error):
            if epoch == self.epoch:
                done(data, error)
        self.window.request(operation, params, finish)

    def resizeEvent(self, event):  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        narrow = event.size().width() < 760
        if narrow != self.narrow:
            self.narrow = narrow
            self.set_narrow(narrow)

    def set_narrow(self, narrow):
        pass

    def confirm(self, title, text, action, acknowledgement, on_accept):
        """An explicit confirmation for a write; the action button stays off until the box is ticked."""
        from .chrome import ModalPanel
        from .widgets import CheckBox

        panel = ModalPanel(self.window, title)
        panel.setMinimumWidth(420)
        panel.content.addWidget(muted_label(text, wrap=True))
        box = CheckBox(acknowledgement)
        panel.content.addWidget(box)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = styled_button("Cancel")
        cancel.clicked.connect(panel.reject)
        go = styled_button(action, "check", "primary")
        go.setEnabled(False)
        box.toggled.connect(go.setEnabled)
        go.clicked.connect(panel.accept)
        row.addWidget(cancel)
        row.addWidget(go)
        panel.content.addLayout(row)
        polish_controls(panel)
        accepted = panel.exec_()
        panel.deleteLater()
        if accepted:
            on_accept()

    def open_link(self, link, label="this page"):
        """Open an external page only after an explicit choice; never echo the address."""
        if not link:
            return
        if self.window.link_opener is None:
            self.window.toast("Open is not available", f"This build has no system browser opener for {label}.",
                              "warn")
            return
        self.window.link_opener(link)


def pixmap_from(data):
    if not data or data.get("state") != "loaded" or not data.get("data"):
        return None
    pixmap = QPixmap()
    if pixmap.loadFromData(base64.b64decode(data["data"])):
        return pixmap
    return None


# ----- profile (P01-P03) -----------------------------------------------------

class Portrait(QLabel):
    SIZE = QSize(132, 165)

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.SIZE)
        self.setAlignment(Qt.AlignCenter)
        self.setAccessibleName("Student photo")
        self.set_state("loading")

    def set_state(self, state, pixmap=None):
        self.setPixmap(QPixmap())
        if pixmap is not None:
            self.setPixmap(pixmap.scaled(self.SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.setToolTip("Photo from the student profile service")
            self.setStyleSheet(f"border: 1px solid {Color.BORDER}; border-radius: 6px;")
            return
        text = {"loading": "Loading photo…", "none": "No photo on file",
                "error": "Photo could not be loaded"}.get(state, state)
        self.setText(text)
        self.setWordWrap(True)
        self.setStyleSheet(f"border: 1px dashed {Color.BORDER_STRONG}; border-radius: 6px; color: {Color.MUTED};"
                           f"background: {Color.HOVER};")


class AdviserCard(QFrame):
    def __init__(self, page, role):
        super().__init__()
        self.page = page
        self.setObjectName("band")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        title = QLabel(role)
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        self.name = QLabel(NOT_PROVIDED)
        self.name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.name.setAccessibleName(f"{role} name")
        layout.addWidget(self.name)
        self.facts = FactGrid(1)
        layout.addWidget(self.facts)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.copy = styled_button("Copy phone", "copy", tooltip=f"Copy the {role.lower()}'s phone number")
        self.copy.setAccessibleName(f"Copy {role.lower()} phone")
        self.copy.clicked.connect(self.copy_phone)
        self.call_button = styled_button("Call", "open_external", tooltip=f"Call the {role.lower()} with this "
                                                                          f"computer's phone app")
        self.call_button.setAccessibleName(f"Call {role.lower()}")
        self.call_button.clicked.connect(self.call_phone)
        row.addWidget(self.copy)
        row.addWidget(self.call_button)
        row.addStretch(1)
        layout.addLayout(row)
        self.confirm = muted_label("")
        layout.addWidget(self.confirm)
        self.phone = None
        self.role = role
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.confirm.setText(""))

    def set_person(self, person):
        person = person or {}
        self.name.setText(show(person.get("name")))
        self.name.setProperty("role", "" if person.get("name") else "muted")
        pairs = [("Phone", person.get("phone"))]
        if "office" in person and self.role == "Counselor":
            pairs.append(("Office", person.get("office")))
        self.facts.set_pairs(pairs)
        self.phone = person.get("phone")
        self.copy.setEnabled(bool(self.phone))
        self.call_button.setEnabled(bool(self.phone))
        polish_controls(self)

    def copy_phone(self):
        if self.phone:
            QApplication.clipboard().setText(self.phone)  # The number shown on this card, not the other adviser's.
            self.confirm.setText("Copied")
            self.timer.start(1800)

    def call_phone(self):
        if self.phone:
            self.page.open_link("tel:" + "".join(ch for ch in self.phone if ch.isdigit() or ch == "+"), "calls")


class ProfilePage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "profile", "Student profile",
                         "Your record from the student profile service, with your class teacher and counselor "
                         "kept separate. Fields the service leaves empty show as Not provided.")
        top = QHBoxLayout()
        top.setSpacing(12)
        card, card_layout = section("Identity")
        identity = QHBoxLayout()
        identity.setSpacing(14)
        self.portrait = Portrait()
        identity.addWidget(self.portrait, 0, Qt.AlignTop)
        names = QVBoxLayout()
        names.setSpacing(4)
        self.name = QLabel("—")
        self.name.setObjectName("pageTitle")
        self.name.setWordWrap(True)
        self.name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        names.addWidget(self.name)
        self.identity = FactGrid(2)
        names.addWidget(self.identity)
        names.addStretch(1)
        identity.addLayout(names, 1)
        card_layout.addLayout(identity)
        top.addWidget(card, 3)
        self.body.addLayout(top)
        academic, academic_layout = section("Academic record")
        self.academic = FactGrid(4)
        academic_layout.addWidget(self.academic)
        self.body.addWidget(academic)
        advisers = QHBoxLayout()
        advisers.setSpacing(12)
        self.teacher = AdviserCard(self, "Class teacher")
        self.counselor = AdviserCard(self, "Counselor")
        advisers.addWidget(self.teacher, 1)
        advisers.addWidget(self.counselor, 1)
        self.advisers = advisers
        self.body.addLayout(advisers)
        self.body.addStretch(1)
        self.clear()
        polish_controls(self)

    def clear(self):
        self.name.setText("—")
        self.portrait.set_state("none")
        self.identity.set_pairs([("Student number", None), ("Sex", None), ("Date of birth", None),
                                 ("Card ID", None)])
        self.academic.set_pairs([])
        self.teacher.set_person({})
        self.counselor.set_person({})

    def load(self, force=False):
        self.meta.setText("Loading the student profile…")

        def done(data, error):
            if error:
                self.meta.setText("The profile could not be loaded.")
                if not self.rows:
                    self.clear()
                return
            self.rows = [data["profile"]]
            self.show_profile(data)
        self.call("profile.get", {"force_refresh": bool(force)}, done)

    def show_profile(self, data):
        profile = data["profile"]
        self.name.setText(show(profile.get("name")))
        self.identity.set_pairs([("Student number", profile.get("student_no")), ("Sex", profile.get("sex")),
                                 ("Date of birth", profile.get("birthdate")), ("Card ID", profile.get("card_id"))])
        length = profile.get("schooling_len")
        self.academic.set_pairs([
            ("Grade", profile.get("grade")), ("Campus", profile.get("campus")), ("College", profile.get("academy")),
            ("Department", profile.get("department")), ("Major", profile.get("major")),
            ("Class", profile.get("class_name")),
            ("Length of study", f"{length} years" if length and str(length).isdigit() else length),
            ("Enrollment date", profile.get("enter_school_date"))])
        self.teacher.set_person(profile.get("class_teacher"))
        self.counselor.set_person(profile.get("counselor"))
        missing = data.get("missing") or []
        self.meta.setText(updated_text(data.get("fetched_at")) + (
            f" · {len(missing)} field{'s' if len(missing) != 1 else ''} not provided" if missing else ""))
        photo = profile.get("photo") or {}
        if not photo.get("available"):
            self.portrait.set_state("none")
            return
        self.portrait.set_state("loading")

        def loaded(image, error):
            pixmap = None if error else pixmap_from(image)
            self.portrait.set_state("error" if pixmap is None else "", pixmap)
        self.side_call("profile.photo", {"reference": photo["reference"]}, loaded)
        polish_controls(self)

    def set_narrow(self, narrow):
        self.academic.set_columns(2 if narrow else 4)
        self.advisers.setDirection(QVBoxLayout.TopToBottom if narrow else QHBoxLayout.LeftToRight)


# ----- campus card and wallet (C01-C03) ----------------------------------------

class CardSummary(QWidget):
    """Balance, unsettled amount and card state from `wallet.summary` (shared by Campus card and Wallet)."""

    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        self.grid = grid
        self.identity = Tile("Card", "—")
        self.balance = Tile("Balance", "—")
        self.pending = Tile("Unsettled", "—", "Charges the card has not settled yet")
        self.state = Tile("Card status", "—")
        self.tiles = [self.identity, self.balance, self.pending, self.state]
        self.set_columns(4)

    def set_columns(self, columns):
        for tile in self.tiles:
            self.grid.removeWidget(tile)
        for index, tile in enumerate(self.tiles):
            self.grid.addWidget(tile, index // columns, index % columns)

    def show_card(self, card):
        self.identity.set(card.get("identity_label") or "Campus card", card.get("card_type") or "")
        self.balance.set(money(card.get("balance_cents")), "Electronic purse")
        pending = card.get("pending_amount_cents")
        self.pending.set(money(pending), "Charges the card has not settled yet",
                         "caution" if pending else "")
        status = card.get("status") or "—"
        expiry = card.get("expire_date")
        self.state.set(status, f"Expires {expiry}" if expiry else "Expiry not provided",
                       "positive" if status == "Active" else "negative")

    def clear(self):
        for tile in self.tiles:
            tile.set("—", "")


class CardPage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "card", "Campus card",
                         "Card balance, unsettled amount, type, status and expiry from the campus card service. "
                         "Transactions are under Campus wallet and share this card's account and refresh.",
                         scroll=True)
        self.summary = CardSummary()
        self.body.addWidget(self.summary)
        details, layout = section("Card details")
        self.facts = FactGrid(3)
        layout.addWidget(self.facts)
        self.body.addWidget(details)
        row = QHBoxLayout()
        self.open_wallet = styled_button("View transactions", "wallet", "primary",
                                         tooltip="Open Campus wallet for this card")
        self.open_wallet.clicked.connect(lambda: self.window.show_route("wallet"))
        row.addWidget(self.open_wallet)
        row.addStretch(1)
        self.body.addLayout(row)
        self.body.addStretch(1)
        polish_controls(self)

    def clear(self):
        self.summary.clear()
        self.facts.set_pairs([])

    def load(self, force=False):
        def done(data, error):
            if error:
                self.meta.setText("The card could not be read.")
                return
            card = data["card"]
            self.rows = [card]
            self.summary.show_card(card)
            self.facts.set_pairs([("Card holder", card.get("name")), ("Account", card.get("account_masked")),
                                  ("Card type", card.get("card_type")), ("Expiry", card.get("expire_date")),
                                  ("Reported lost", "Yes" if card.get("lost") else "No"),
                                  ("Frozen", "Yes" if card.get("frozen") else "No"),
                                  ("Currency", card.get("currency"))])
            self.meta.setText(updated_text(data.get("fetched_at")))
            polish_controls(self)
        self.call("wallet.summary", {"force_refresh": bool(force)}, done)

    def set_narrow(self, narrow):
        self.summary.set_columns(2 if narrow else 4)
        self.facts.set_columns(2 if narrow else 3)


class WalletPage(ServicePage):
    PAGE_SIZE = 50

    def __init__(self, window):
        super().__init__(window, "wallet", "Campus wallet",
                         "Card summary and every transaction in the chosen dates. Amounts keep cents and signs; "
                         "a search reads all pages of the range before matching.", scroll=False)
        self.summary = CardSummary()
        self.body.addWidget(self.summary)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        today = date.today()
        self.from_date = date_edit(today - timedelta(days=90), "From date")
        self.to_date = date_edit(today, "To date")
        self.search = make_field("Search merchant, type or description", "search")
        self.search.setAccessibleName("Search transactions")
        self.search.returnPressed.connect(self.apply)
        self.apply_button = styled_button("Search", "search", "primary")
        self.apply_button.clicked.connect(self.apply)
        bar.addWidget(QLabel("From"))
        bar.addWidget(self.from_date)
        bar.addWidget(QLabel("To"))
        bar.addWidget(self.to_date)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.apply_button)
        self.bar = bar
        self.body.addLayout(bar)
        self.table = data_table(["Time", "Merchant", "Type", "Description", "Amount", "Balance after"], stretch=3)
        self.table.setAccessibleName("Card transactions")
        self.body.addWidget(self.table, 1)
        foot = QHBoxLayout()
        self.scope = muted_label("")
        self.scope.setAccessibleName("Transaction scope")
        foot.addWidget(self.scope, 1)
        self.previous_button = styled_button("Previous", "previous")
        self.previous_button.clicked.connect(self.previous)
        self.next_button = styled_button("Next", "next")
        self.next_button.clicked.connect(self.next)
        foot.addWidget(self.previous_button)
        foot.addWidget(self.next_button)
        self.body.addLayout(foot)
        self.cursor = None
        self.history = []
        self.next_cursor = None
        polish_controls(self)

    def clear(self):
        self.summary.clear()
        self.table.setRowCount(0)
        self.scope.setText("")
        self.cursor, self.history, self.next_cursor = None, [], None
        self._sync_paging()

    def load(self, force=False):
        self.fetch(self.cursor)
        self.side_call("wallet.summary", {"force_refresh": bool(force)}, self._summary)

    def _summary(self, data, error):
        if not error:
            self.summary.show_card(data["card"])

    def apply(self):
        self.cursor, self.history = None, []
        self.fetch(None)

    def previous(self):
        if self.history:
            self.fetch(self.history.pop())

    def next(self):
        if self.next_cursor is not None:
            self.history.append(self.cursor)
            self.fetch(self.next_cursor)

    def fetch(self, cursor):
        if self.from_date.date() > self.to_date.date():
            self.banner.show_message("Choose a From date on or before the To date.", "warn")
            return
        self.cursor = cursor
        params = {"from_date": iso_date(self.from_date), "to_date": iso_date(self.to_date),
                  "keyword": self.search.text().strip(), "cursor": cursor, "limit": self.PAGE_SIZE}
        self.scope.setText("Loading transactions…")

        def done(data, error):
            if error:
                self.scope.setText("Transactions could not be loaded.")
                self.table.setRowCount(0)
                self.next_cursor = None
                self._sync_paging()
                return
            self.rows = data["items"]
            self.total = data["total"]
            self.next_cursor = data["next_cursor"]
            self.show_rows(data["items"])
            self.scope.setText(data["scope"])
            self.meta.setText(updated_text(data.get("fetched_at")) +
                              f" · {data['from_date']} to {data['to_date']}")
            self._sync_paging()
        self.call("wallet.transactions", params, done)

    def show_rows(self, rows):
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            amount = row["amount_cents"]
            values = [cell(local_time(row["occurred_at"]) if row["occurred_at"] else row["raw_time"],
                           tooltip=f"Service time: {row['raw_time']}"),
                      cell(show(row.get("merchant"))), cell(show(row.get("type_name"))),
                      cell(show(row.get("description")), tooltip=row.get("description") or ""),
                      cell(money(amount, signed=True), "positive" if amount > 0 else "negative" if amount < 0 else "",
                           Qt.AlignRight),
                      cell(money(row["balance_after_cents"]), "", Qt.AlignRight)]
            for column, item in enumerate(values):
                self.table.setItem(index, column, item)

    def _sync_paging(self):
        self.previous_button.setEnabled(bool(self.history))
        self.next_button.setEnabled(self.next_cursor is not None)

    def refresh_theme(self):
        super().refresh_theme()
        if self.rows:
            self.show_rows(self.rows)

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def set_narrow(self, narrow):
        self.summary.set_columns(2 if narrow else 4)
        for column in (2, 5):
            self.table.setColumnHidden(column, narrow)


# ----- fitness (F01-F02) ---------------------------------------------------------

class FitnessPage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "fitness", "Fitness results",
                         "Choose an academic year offered by the fitness service. Fractional scores are kept, and "
                         "items without a result are marked Not tested.", scroll=False)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Academic year"))
        self.year = QComboBox()
        self.year.setAccessibleName("Academic year")
        self.year.setMinimumWidth(180)
        self.year.activated.connect(lambda _index: self.load_report())
        bar.addWidget(self.year)
        bar.addStretch(1)
        self.body.addLayout(bar)
        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        self.total_tile = Tile("Total score")
        self.grade_tile = Tile("Overall grade")
        self.report_tile = Tile("Report")
        for tile in (self.total_tile, self.grade_tile, self.report_tile):
            tiles.addWidget(tile, 1)
        self.tiles = tiles
        self.body.addLayout(tiles)
        self.table = data_table(["Item", "Measured value", "Unit", "Score", "Grade", "Status"], stretch=0)
        self.table.setAccessibleName("Fitness items")
        self.body.addWidget(self.table, 1)
        self.note = muted_label("", wrap=True)
        self.body.addWidget(self.note)
        self.report = None
        polish_controls(self)

    def clear(self):
        self.year.clear()
        self.table.setRowCount(0)
        for tile in (self.total_tile, self.grade_tile, self.report_tile):
            tile.set("—", "")

    def load(self, force=False):
        def done(data, error):
            if error:
                return
            current = self.year.currentData()
            self.year.clear()
            for item in data["items"]:
                self.year.addItem(item["name"], item["year_num"])
            index = self.year.findData(current) if current else 0
            self.year.setCurrentIndex(max(0, index))
            if not data["items"]:
                self.meta.setText("The fitness service lists no academic years.")
                return
            self.load_report()
        self.call("fitness.years", {}, done)

    def load_report(self):
        year = self.year.currentData()
        if not year:
            return

        def done(data, error):
            if error:
                self.table.setRowCount(0)
                return
            self.report = data
            self.rows = data["items"]
            self.show_report(data)
        self.call("fitness.report", {"year_num": year}, done)

    def show_report(self, data):
        summary = data["summary"]
        total = summary.get("total_score")
        self.total_tile.set(f"{total:g}" if total is not None else "Not scored",
                            summary.get("total_score_text") and f"Reported as {summary['total_score_text']}" or "")
        self.grade_tile.set(show(summary.get("total_grade")), "")
        self.report_tile.set(show(summary.get("report_status")), show(summary.get("report_type")))
        items = data["items"]
        self.table.setRowCount(len(items))
        for index, item in enumerate(items):
            tested = item["status"] == "tested"
            score = item.get("score")
            values = [cell(item["name"], tooltip=f"Service label: {item.get('upstream_name')}"),
                      cell(show(item.get("value")) if item.get("value") else "—", "" if tested else "muted"),
                      cell(item.get("unit") or "—", "muted"),
                      cell(f"{score:g}" if score is not None else "—", "", Qt.AlignRight),
                      cell(show(item.get("grade")), "" if tested else "muted"),
                      cell("Tested" if tested else "Not tested", "positive" if tested else "caution")]
            for column, value in enumerate(values):
                self.table.setItem(index, column, value)
        provided = any(item.get("value") for item in items)
        self.note.setText("" if provided else "Measured values: the fitness service returns scores and grades "
                                              "only, so measurements are not shown.")
        self.meta.setText(updated_text(data.get("fetched_at")))

    def refresh_theme(self):
        super().refresh_theme()
        if self.report:
            self.show_report(self.report)

    def set_narrow(self, narrow):
        self.tiles.setDirection(QVBoxLayout.TopToBottom if narrow else QHBoxLayout.LeftToRight)
        self.table.setColumnHidden(2, narrow)
