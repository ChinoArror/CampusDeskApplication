"""Overview and Settings: the two shell pages that are not contract lists."""

from dataclasses import replace

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QButtonGroup, QColorDialog, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from . import icons
from .appearance import ACCENT_PRESETS, CORNERS, DENSITIES, TEXT_SIZES, Appearance, lightness_of
from .chrome import ModalPanel
from .gateway import PAGES
from .theme import Color, current_appearance, polish_controls
from .views import button, default_query, display, label_for, tone_for
from .widgets import ElidedLabel, Switch, make_field, muted_label, rule, styled_button


SECTIONS = ("Study", "Registration", "Student services", "Tools")
GROUP_ICONS = {"Study": "study", "Registration": "queue", "Student services": "services", "Tools": "tools"}
# Overview summaries: page key, and an optional predicate that picks the rows to count.
SUMMARIES = (
    ("enrolled", None),
    ("queue", None),
    ("watchlist", None),
    ("notices", lambda row: not row["read"]),
)


def scroll_page(margins=(24, 14, 24, 16)):
    """Return (scroll area, layout) for a vertically scrolling page."""
    scroll = QScrollArea()
    scroll.setObjectName("pageScroll")
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    content = QWidget()
    scroll.setWidget(content)
    layout = QVBoxLayout(content)
    layout.setContentsMargins(*margins)
    layout.setSpacing(10)
    return scroll, layout


def heading(text):
    label = QLabel(text)
    label.setObjectName("sectionTitle")
    return label


class StatTile(QPushButton):
    """A summary count that opens its page."""

    def __init__(self, caption, icon):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.caption_text = caption
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 7)
        layout.setSpacing(0)
        top = QHBoxLayout()
        self.value = QLabel('\u2013')
        self.value.setObjectName("tileValue")
        top.addWidget(self.value, 1)
        self.icon_key = icon
        self.icon_label = QLabel()
        top.addWidget(self.icon_label, 0, Qt.AlignTop)
        layout.addLayout(top)
        self.caption = ElidedLabel(caption)
        self.caption.setProperty("role", "muted")
        layout.addWidget(self.caption)
        for label in (self.value, self.icon_label, self.caption):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setMinimumHeight(58)
        self.refresh_icon()

    def set_value(self, text, tooltip=""):
        self.value.setText(text)
        self.setToolTip(tooltip or self.caption_text)
        self.setAccessibleName(f"{self.caption_text}: {text}")

    def refresh_icon(self):
        self.icon_label.setPixmap(icons.make_icon(self.icon_key, "muted").pixmap(18, 18))


class HomePage(QWidget):
    """Session state, a few live counts, and a searchable list of every workspace."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.tr_text = window.tr_text
        tr = self.tr_text
        self.generation = 0
        self.columns = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        self.scroll = scroll
        outer.addWidget(scroll)

        head = QHBoxLayout()
        head.setSpacing(10)
        title = QLabel(window.title_for("home"))
        title.setObjectName("pageTitle")
        head.addWidget(title)
        intro = ElidedLabel(tr("home.description", "Browse the full workspace with fictional records and local actions."))
        intro.setProperty("role", "muted")
        head.addWidget(intro, 1)
        self.refresh_button = button(tr, "action.refresh", "Refresh", "refresh")
        self.refresh_button.setToolTip(tr("hint.refresh", "Reload this list (F5)"))
        self.refresh_button.clicked.connect(self.refresh)
        head.addWidget(self.refresh_button)
        layout.addLayout(head)
        self.session_band = QFrame()
        self.session_band.setObjectName("band")
        session = QHBoxLayout(self.session_band)
        session.setContentsMargins(14, 10, 14, 10)
        session.setSpacing(12)
        self.session_icon = QLabel()
        session.addWidget(self.session_icon)
        text = QVBoxLayout()
        text.setSpacing(1)
        self.session_title = ElidedLabel()
        self.session_title.setObjectName("detailTitle")
        self.session_detail = ElidedLabel()
        self.session_detail.setProperty("role", "muted")
        text.addWidget(self.session_title)
        text.addWidget(self.session_detail)
        session.addLayout(text, 1)
        manage = button(tr, "home.manage_accounts", "Manage accounts", "account")
        manage.clicked.connect(lambda: window.show_route("accounts"))
        session.addWidget(manage)
        layout.addWidget(self.session_band)

        layout.addWidget(heading(tr("home.glance", "At a glance")))
        self.tile_grid = QGridLayout()
        self.tile_grid.setSpacing(10)
        self.tiles = {}
        captions = {
            "enrolled": tr("home.count.enrolled", "Enrolled sections"),
            "queue": tr("home.count.queue", "Queue candidates"),
            "watchlist": tr("home.count.watchlist", "Watch rules"),
            "notices": tr("home.count.notices", "Unread notices"),
        }
        for key, _predicate in SUMMARIES:
            tile = StatTile(captions[key], PAGES[key]["icon"])
            tile.clicked.connect(lambda _, route=key: window.show_route(route))
            self.tiles[key] = tile
        layout.addLayout(self.tile_grid)

        layout.addWidget(heading(tr("home.workspaces", "All workspaces")))
        self.search = make_field(tr("home.search", "Find a workspace"), "search")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(tr("home.search", "Find a workspace"))
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._open_first)
        layout.addWidget(self.search)
        self.groups = []
        for group in SECTIONS:
            label = muted_label(tr("group." + group, group))
            label.setObjectName("eyebrow")
            layout.addWidget(label)
            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(5)
            entries = []
            for key, spec in PAGES.items():
                if spec["group"] == group:
                    entry = styled_button(window.title_for(key), spec["icon"])
                    entry.setObjectName("launcher")
                    entry.clicked.connect(lambda _, route=key: window.show_route(route))
                    entries.append(entry)
            layout.addLayout(grid)
            self.groups.append((label, grid, entries))
        self.empty = muted_label(tr("home.no_match", "No workspace matches this search."))
        self.empty.hide()
        layout.addWidget(self.empty)
        layout.addStretch(1)
        self._layout_grids(3)

    def _layout_grids(self, columns):
        if columns == self.columns:
            return
        self.columns = columns
        tiles = list(self.tiles.values())
        per_row = 4 if columns == 3 else 2
        for tile in tiles:
            self.tile_grid.removeWidget(tile)
        for index, tile in enumerate(tiles):
            self.tile_grid.addWidget(tile, index // per_row, index % per_row)
        for column in range(4):
            self.tile_grid.setColumnStretch(column, 1 if column < per_row else 0)
        self._filter(self.search.text())

    def _filter(self, text):
        """Show matching workspaces and repack each group so no gaps remain."""
        query = text.strip().casefold()
        found = False
        for label, grid, entries in self.groups:
            visible = [entry for entry in entries if query in entry.text().casefold()]
            for entry in entries:
                grid.removeWidget(entry)
                if entry not in visible:
                    entry.hide()
            for index, entry in enumerate(visible):
                grid.addWidget(entry, index // self.columns, index % self.columns)
                entry.show()
            for column in range(3):
                grid.setColumnStretch(column, 1 if column < self.columns else 0)
            label.setVisible(bool(visible))
            found |= bool(visible)
        self.empty.setVisible(not found)

    def _open_first(self):
        for _label, _grid, entries in self.groups:
            for entry in entries:
                if entry.isVisible() or (not self.isVisible() and not entry.isHidden()):
                    entry.click()
                    return

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_grids(2 if event.size().width() < 700 else 3)

    def refresh(self):
        """Load the session state and the summary counts through the gateway."""
        tr = self.tr_text
        self.generation += 1
        generation = self.generation
        self.scroll.verticalScrollBar().setValue(0)
        self.session_title.setText(tr("status.loading", "Loading records..."))
        self.session_detail.setText("")

        def accounts(data, error):
            if generation != self.generation:
                return
            if error:
                self._show_session(None, self.window.error_text(error))
            else:
                self._show_session(next((row for row in data["items"] if row["active"]), None), "")
        self.window.request("accounts.list", default_query("accounts"), accounts)

        for key, predicate in SUMMARIES:
            self.tiles[key].set_value('\u2026')

            def counted(data, error, tile=self.tiles[key], predicate=predicate):
                if generation != self.generation:
                    return
                if error:
                    tile.set_value("!", self.window.error_text(error))
                    return
                rows = [row for row in data["items"] if predicate is None or predicate(row)]
                more = data["next_cursor"] is not None
                total = data.get("total")
                value = total if predicate is None and total is not None else len(rows)
                tile.set_value(f"{value}+" if more and (predicate is not None or total is None) else str(value))
            self.window.request(key + ".list", default_query(key), counted)

    def _show_session(self, row, problem):
        tr = self.tr_text
        if row is None:
            self.session_title.setText(problem or tr("home.no_profile", "No active profile"))
            self.session_detail.setText(tr("home.no_profile_hint", "Open Accounts and session to activate a profile."))
            tone = ("error", "full") if problem else ("skip", "muted")
        else:
            icon, icon_tone, _color = tone_for("status", row["status"])
            tone = (icon, icon_tone)
            self.session_title.setText(tr("home.profile", '{label} \xb7 {status}', label=row["label"], status=row["status"]))
            self.session_detail.setText(tr("home.expires", "{field}: {value}", field=label_for(tr, "expires_at"),
                                           value=display(tr, row["expires_at"], "expires_at")))
        self._session_tone = tone
        self.session_icon.setPixmap(icons.make_icon(*tone).pixmap(22, 22))
        self.session_icon.setVisible(icons.available())

    def refresh_theme(self):
        for tile in self.tiles.values():
            tile.refresh_icon()
        if hasattr(self, "_session_tone"):
            self.session_icon.setPixmap(icons.make_icon(*self._session_tone).pixmap(22, 22))


class SettingsPage(QWidget):
    """Appearance preferences, applied live."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.tr_text = window.tr_text
        tr = self.tr_text
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)
        self.preferences_layout = layout
        title = QLabel(window.title_for("settings"))
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(muted_label(tr("settings.description",
                                        "Changes apply immediately to every page."), wrap=True))
        layout.addWidget(heading(tr("settings.appearance", "Appearance")))

        def row(text):
            line = QHBoxLayout()
            line.setSpacing(8)
            caption = QLabel(text)
            caption.setFixedWidth(110)
            line.addWidget(caption)
            layout.addLayout(line)
            return line

        theme_row = row(tr("theme.mode", "Theme"))
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        for mode, key, english in (("light", "theme.light", "Light"), ("dark", "theme.dark", "Dark")):
            entry = styled_button(tr(key, english), mode)
            entry.setCheckable(True)
            entry.clicked.connect(lambda _, value=mode: self._change(mode=value))
            self.mode_group.addButton(entry)
            self.mode_buttons[mode] = entry
            theme_row.addWidget(entry)
        theme_row.addStretch(1)

        accent_row = row(tr("theme.accent", "Accent color"))
        self.swatch_group = QButtonGroup(self)
        self.swatches = {}
        for name, color in ACCENT_PRESETS.items():
            self.swatches[color] = self._swatch(tr("accent." + name.lower(), name), color)
            accent_row.addWidget(self.swatches[color])
        self.custom_swatch = self._swatch(tr("accent.custom", "Custom"), "#888888")
        accent_row.addWidget(self.custom_swatch)
        self.custom_button = button(tr, "accent.choose", "Choose color...", "palette")
        self.custom_button.clicked.connect(self._choose_accent)
        accent_row.addWidget(self.custom_button)
        accent_row.addStretch(1)

        self.density_combo = QComboBox()
        for key in DENSITIES:
            self.density_combo.addItem(tr("settings.density." + key, key.capitalize()), key)
        self.corner_combo = QComboBox()
        for key in CORNERS:
            self.corner_combo.addItem(tr("settings.corners." + key, key.capitalize()), key)
        self.size_combo = QComboBox()
        for size in TEXT_SIZES:
            self.size_combo.addItem(tr("settings.pixels", "{size} px", size=size), size)
        self.density_combo.activated.connect(lambda _: self._change(density=self.density_combo.currentData()))
        self.corner_combo.activated.connect(lambda _: self._change(corners=self.corner_combo.currentData()))
        self.size_combo.activated.connect(lambda _: self._change(text_size=self.size_combo.currentData()))
        for text, combo in ((tr("settings.density", "Density"), self.density_combo),
                            (tr("settings.corners", "Corners"), self.corner_combo),
                            (tr("settings.text_size", "Text size"), self.size_combo)):
            combo.setAccessibleName(text)
            combo.setMinimumWidth(150)
            line = row(text)
            line.addWidget(combo)
            line.addStretch(1)

        words = (tr("value.on", "On"), tr("value.off", "Off"))
        self.motion_switch = Switch(tr("settings.animations", "Animations"), *words)
        self.motion_switch.toggled.connect(lambda on: self._change(animations=on))
        layout.addSpacing(2)
        layout.addWidget(self.motion_switch)
        layout.addSpacing(4)
        self.default_button = button(tr, "settings.restore", "Restore default appearance", "reset")
        self.default_button.clicked.connect(lambda: window.set_appearance(Appearance()))
        restore = QHBoxLayout()
        restore.addWidget(self.default_button)
        restore.addStretch(1)
        layout.addLayout(restore)
        self.note = muted_label("", wrap=True)
        layout.addWidget(self.note)
        layout.addWidget(rule())
        provider = getattr(window.gateway.transport, "provider", window.gateway.transport)
        registration = getattr(provider, "registration", None)
        if registration is not None:
            layout.addWidget(heading("Selection executor"))
            poll_row = QFrame()
            poll_layout = QHBoxLayout(poll_row)
            poll_layout.setContentsMargins(0, 0, 0, 0)
            poll_label = QLabel("Status polling interval")
            self.selection_poll_interval = QSpinBox()
            self.selection_poll_interval.setAccessibleName("Selection status polling interval in milliseconds")
            self.selection_poll_interval.setRange(10, 5000)
            self.selection_poll_interval.setSuffix(" ms")
            self.selection_poll_interval.setSingleStep(10)
            self.selection_poll_interval.setValue(round(registration.poll_interval * 1000))
            self.selection_poll_interval.setFixedWidth(120)
            poll_label.setBuddy(self.selection_poll_interval)
            poll_layout.addWidget(poll_label)
            poll_layout.addWidget(self.selection_poll_interval)
            poll_layout.addStretch(1)
            self.selection_poll_interval.valueChanged.connect(registration.set_poll_interval_ms)
            layout.addWidget(poll_row)
            layout.addWidget(muted_label("Applies to manual enrollment, vacancy watch and workflows. "
                                        "The next status read starts after the previous read and this interval.", wrap=True))
            layout.addWidget(rule())
        layout.addWidget(heading(tr("settings.keys", "Keyboard")))
        layout.addWidget(muted_label(tr(
            "settings.keys_text",
            "F5 reloads the current page. Ctrl+F moves to its search field. Ctrl+K opens Overview and finds a "
            "workspace. In the navigation, arrow keys move, Enter opens, and Left or Right closes or opens a group."),
            wrap=True))
        layout.addStretch(1)
        polish_controls(self)
        self.sync()

    def add_session_settings(self, cfg, session_settings, vault_action, refresh_action, tray_available=False):
        layout = self.preferences_layout
        position = layout.count() - 1
        explanation = muted_label(
            "Credentials are stored with the original MyToolbox storage settings: the system credential store when "
            "keyring storage is enabled, otherwise the encrypted account file. Campus Desk keeps no separate copy. "
            "Restore sessions on startup decides whether signed-in sessions are kept between launches.", wrap=True)
        explanation.setMinimumWidth(200)
        entries = [rule(), heading("Accounts and session"), explanation]
        interval = QComboBox()
        interval.setAccessibleName("Keep-alive interval")
        for option in type(cfg.sessionKeepAliveInterval.value):
            interval.addItem(f"Every {option.value} minutes", option)
        interval.setCurrentIndex(interval.findData(cfg.sessionKeepAliveInterval.value))
        interval.activated.connect(lambda _: cfg.set(cfg.sessionKeepAliveInterval, interval.currentData()))
        interval_row = QWidget()
        interval_line = QHBoxLayout(interval_row)
        interval_line.setContentsMargins(Switch.TRACK_WIDTH + Switch.GAP + 3, 0, 0, 0)
        interval_line.setSpacing(8)
        interval_label = QLabel("Keep-alive interval")
        interval_label.setBuddy(interval)
        interval_line.addWidget(interval_label)
        interval_line.addWidget(interval)
        interval_line.addStretch(1)
        self.keep_alive_interval = interval
        for label, setting in (("Restore sessions on startup", cfg.keepSessionOnExit),
                               ("Keep sessions active in the background", cfg.sessionKeepAliveEnabled)):
            switch = Switch(label)
            switch.setChecked(setting.value)
            switch.toggled.connect(lambda enabled, item=setting: cfg.set(item, enabled))
            entries.append(switch)
            if setting is cfg.sessionKeepAliveEnabled:
                interval.setEnabled(setting.value)
                switch.toggled.connect(interval.setEnabled)
                entries.append(interval_row)
        reconnect = Switch("Reconnect selection tasks after session loss")
        reconnect.setChecked(session_settings.value("selectionReconnect", False, type=bool))
        reconnect.toggled.connect(lambda on: session_settings.setValue("selectionReconnect", on))
        if tray_available:
            from app.utils.config import TraySetting

            tray = Switch("Keep running in the notification area when closed")
            tray.setChecked(cfg.traySetting.value == TraySetting.MINIMIZE)
            tray.toggled.connect(lambda on: cfg.set(cfg.traySetting, TraySetting.MINIMIZE if on else TraySetting.QUIT))
            entries.append(tray)
        entries.extend((reconnect, button(self.tr_text, "settings.account_vault", 'Account vault\u2026', "key"),
                        button(self.tr_text, "settings.session_check", "Check current session", "refresh")))
        entries[-2].clicked.connect(vault_action)
        entries[-1].clicked.connect(refresh_action)
        for offset, entry in enumerate(entries):
            # Text and the interval row take the full width so they wrap instead of being cut off.
            stretch = entry is explanation or entry is interval_row or isinstance(entry, QFrame)
            layout.insertWidget(position + offset, entry, 0, Qt.Alignment() if stretch else Qt.AlignLeft)
        polish_controls(self)

    def _swatch(self, name, color):
        entry = QPushButton()
        entry.setObjectName("swatch")
        entry.setCheckable(True)
        entry.setToolTip(name)
        entry.setAccessibleName(name)
        entry.setProperty("swatchColor", color)
        entry.clicked.connect(lambda _, source=entry: self._change(accent=source.property("swatchColor")))
        self.swatch_group.addButton(entry)
        return entry

    def _paint_swatch(self, entry, color, checked):
        entry.setProperty("swatchColor", color)
        entry.setStyleSheet(f"background: {color};")
        entry.setChecked(checked)
        mark = "#ffffff" if lightness_of(color) < 0.6 else "#111111"
        entry.setIcon(icons.make_icon("check" if checked else "", mark))
        entry.setIconSize(icons.ICON_SIZE)

    def sync(self):
        """Show the current appearance in every control without re-triggering changes."""
        appearance = self.window.appearance
        for mode, entry in self.mode_buttons.items():
            entry.setChecked(appearance.mode == mode)
        accent = appearance.accent.lower()
        for color, entry in self.swatches.items():
            self._paint_swatch(entry, color, color == accent)
        custom = accent not in self.swatches
        self.custom_swatch.setVisible(custom)
        self._paint_swatch(self.custom_swatch, accent if custom else "#888888", custom)
        for combo, value in ((self.density_combo, appearance.density), (self.corner_combo, appearance.corners),
                             (self.size_combo, appearance.text_size)):
            combo.setCurrentIndex(max(0, combo.findData(value)))
        self.motion_switch.blockSignals(True)
        self.motion_switch.setChecked(appearance.animations)
        self.motion_switch.blockSignals(False)
        self.note.setText(
            self.tr_text("settings.saved", "Appearance is saved on this device and restored the next time the app starts.")
            if self.window.appearance_path else
            self.tr_text("settings.not_saved", "Appearance applies to this window only and is not saved."))

    def _change(self, **changes):
        self.window.set_appearance(replace(self.window.appearance, **changes))

    def _choose_accent(self):
        title = self.tr_text("accent.choose", "Choose color...")
        dialog = ModalPanel(self, title)
        picker = QColorDialog(QColor(current_appearance().accent), dialog)
        picker.setOption(QColorDialog.DontUseNativeDialog)
        picker.setWindowFlags(Qt.Widget)
        picker.accepted.connect(dialog.accept)
        picker.rejected.connect(dialog.reject)
        dialog.content.addWidget(picker)
        chosen = picker.selectedColor() if dialog.exec_() == dialog.Accepted else QColor()
        dialog.deleteLater()
        if chosen.isValid():
            self._change(accent=chosen.name())

    def refresh_theme(self):
        self.sync()
