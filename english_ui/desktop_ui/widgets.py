"""Shared native widgets: navigation, switches, banners, and empty states."""

from PyQt5.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView, QAction, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QProgressBar, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout,
    QWidget,
)

from . import icons
from .motion import Motion, animate_value, reveal
from .theme import Color, Metrics


def styled_button(text: str, icon: str = "", variant: str = "", tooltip: str = "") -> QPushButton:
    """A push button with an optional themed icon and a primary or danger variant."""
    widget = QPushButton(text)
    if variant:
        widget.setProperty("variant", variant)
    if tooltip:
        widget.setToolTip(tooltip)
    if icon:
        icons.bind_icon(widget, icon)
    return widget


def make_field(placeholder: str = "", icon: str = "") -> QLineEdit:
    field = QLineEdit()
    field.setProperty("role", "field")
    field.setPlaceholderText(placeholder)
    if icon and icons.available():
        action = QAction(field)
        action.setIcon(icons.make_icon(icon, "muted"))
        field.addAction(action, QLineEdit.LeadingPosition)
        field.setProperty("leadingIcon", icon)
    return field


def refresh_field_icons(root: QWidget) -> None:
    """Recolor the leading icons of fields after a theme change."""
    for field in root.findChildren(QLineEdit):
        key = field.property("leadingIcon")
        if key:
            for action in field.actions():
                if not action.icon().isNull():
                    action.setIcon(icons.make_icon(key, "muted"))
                    break


def muted_label(text: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "muted")
    label.setWordWrap(wrap)
    return label


def rule() -> QFrame:
    line = QFrame()
    line.setObjectName("rule")
    return line


class ElidedLabel(QLabel):
    """A single-line label that elides instead of forcing its parent wider."""

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full_text = text
        self._apply()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.FontChange:
            self._apply()

    def _apply(self) -> None:
        shown = self.fontMetrics().elidedText(self._full_text, Qt.ElideRight, max(0, self.width() - 2))
        super().setText(shown)
        self.setToolTip(self._full_text if shown != self._full_text else "")


class Switch(QCheckBox):
    """On/off switch built on QCheckBox so keyboard and accessibility stay native.

    The state is shown by the knob position and the track color only (UI-04);
    screen readers still get the native check box role, name and checked state.
    `on_text` and `off_text` are kept for call compatibility and are not drawn.
    """

    TRACK_WIDTH = 34
    TRACK_HEIGHT = 18
    GAP = 8

    def __init__(self, text: str = "", on_text: str = "On", off_text: str = "Off") -> None:
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self._words = (off_text, on_text)
        self._position = 0.0
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        animate_value(self, self._position, 1.0 if checked else 0.0, self._set_position, Motion.FAST)

    def _set_position(self, value) -> None:
        self._position = float(value)
        self.update()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        if self.signalsBlocked() or not self.isVisible():
            # A silent or off-screen state sync snaps the knob without animating.
            self._set_position(1.0 if checked else 0.0)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        label = metrics.horizontalAdvance(self.text()) + self.GAP if self.text() else 0
        return QSize(self.TRACK_WIDTH + 6 + label, max(26, metrics.height() + 8))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, position) -> bool:
        return self.rect().contains(position)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        top = (self.height() - self.TRACK_HEIGHT) / 2
        track = QRectF(3, top, self.TRACK_WIDTH, self.TRACK_HEIGHT)
        enabled = self.isEnabled()
        on_color = QColor(Color.ACCENT if enabled else Color.DISABLED)
        off_color = QColor(Color.BORDER_STRONG if enabled else Color.BORDER)
        amount = self._position
        blend = QColor(
            round(off_color.red() + (on_color.red() - off_color.red()) * amount),
            round(off_color.green() + (on_color.green() - off_color.green()) * amount),
            round(off_color.blue() + (on_color.blue() - off_color.blue()) * amount))
        painter.setPen(Qt.NoPen)
        painter.setBrush(blend)
        painter.drawRoundedRect(track, self.TRACK_HEIGHT / 2, self.TRACK_HEIGHT / 2)
        knob_size = self.TRACK_HEIGHT - 6
        travel = self.TRACK_WIDTH - knob_size - 6
        painter.setBrush(QColor(Color.ON_ACCENT if amount > 0.5 else Color.SURFACE))
        painter.drawEllipse(QRectF(track.left() + 3 + travel * amount, top + 3, knob_size, knob_size))
        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(Color.ACCENT_DEEP), 1.5))
            painter.drawRoundedRect(track.adjusted(-1.5, -1.5, 1.5, 1.5), 11, 11)
        text_x = int(track.right()) + self.GAP
        painter.setPen(QColor(Color.TEXT if enabled else Color.DISABLED))
        painter.drawText(self.rect().adjusted(text_x, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class CheckBox(QCheckBox):
    """Native check box with a theme-aware indicator.

    Fusion draws the indicator from palette shades that vanish on a dark
    surface, so it is painted from the theme tokens instead.
    """

    MARK = 16
    GAP = 8
    INSET = 3.5  # Paint space for the 1.5 px focus ring drawn 2 px outside the box (UI-03).

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        return QSize(int(self.INSET * 2) + self.MARK + self.GAP + metrics.horizontalAdvance(self.text()) + 4,
                     max(24, metrics.height() + 8))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, position) -> bool:
        return self.rect().contains(position)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.INSET, (self.height() - self.MARK) / 2, self.MARK, self.MARK)
        enabled, checked = self.isEnabled(), self.isChecked()
        radius = min(Metrics.RADIUS, 4)
        fill = Color.ACCENT if checked else Color.SURFACE
        edge = Color.ACCENT if checked else Color.BORDER_STRONG
        if not enabled:
            fill, edge = (Color.DISABLED if checked else Color.HOVER), Color.BORDER
        painter.setPen(QPen(QColor(edge), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(box, radius, radius)
        if checked:
            painter.setPen(QPen(QColor(Color.ON_ACCENT), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            origin = box.topLeft()
            painter.drawPolyline(origin + QPointF(4, 8.4), origin + QPointF(7, 11.2), origin + QPointF(12, 5.2))
        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(Color.ACCENT_DEEP), 1.5))
            painter.drawRoundedRect(box.adjusted(-2.5, -2.5, 2.5, 2.5), radius + 2.5, radius + 2.5)
        painter.setPen(QColor(Color.TEXT if enabled else Color.DISABLED))
        painter.drawText(self.rect().adjusted(int(self.INSET) + self.MARK + self.GAP, 0, 0, 0),
                         Qt.AlignVCenter | Qt.AlignLeft, self.text())


KIND_ROLE = Qt.UserRole
GROUP_ROLE = Qt.UserRole + 1
ICON_ROLE = Qt.UserRole + 2


class _NavDelegate(QStyledItemDelegate):
    """Paints navigation rows from theme tokens: icon, label, chevron, hover, focus."""

    def sizeHint(self, option, index) -> QSize:
        nav = self.parent()
        return QSize(40, max(0, round(nav.row_height() * nav.row_factor(index))))

    def paint(self, painter: QPainter, option, index) -> None:
        nav = self.parent()
        if option.rect.height() < 6:
            return
        kind, key = index.data(KIND_ROLE)
        is_group = kind == "group"
        active = (not is_group and key == nav.active_key()) or (is_group and nav.pill_on_group(key))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipRect(option.rect)
        frame = QRectF(option.rect).adjusted(8, 2, -8, -2)
        radius = min(Metrics.RADIUS + 2, frame.height() / 2)
        if option.state & QStyle.State_MouseOver and not active:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(Color.BORDER))
            painter.drawRoundedRect(frame, radius, radius)
        if nav.keyboard_focus() and nav.currentIndex() == index:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(Color.ACCENT), 1.5))
            painter.drawRoundedRect(frame.adjusted(1, 1, -1, -1), radius, radius)
        icons_only = nav.icons_only()
        size = icons.NAV_ICON_SIZE.width()
        indent = nav.child_indent() if index.data(GROUP_ROLE) and not icons_only else 0
        icon_x = frame.center().x() - size / 2 if icons_only else frame.left() + 8 + indent
        tone = "accent" if active else "text" if is_group else "muted"
        pixmap = nav.pixmap_for(index.data(ICON_ROLE), tone)
        if not pixmap.isNull():
            painter.drawPixmap(QRect(int(icon_x), int(frame.center().y() - size / 2), size, size), pixmap)
        if not icons_only:
            font = QFont(option.font)
            if is_group or active:
                font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(Color.TEXT if is_group or active else Color.MUTED))
            text_left = icon_x + size + 9
            text_right = frame.right() - (24 if is_group else 6)
            text_rect = QRectF(text_left, frame.top(), max(0.0, text_right - text_left), frame.height())
            label = painter.fontMetrics().elidedText(index.data(Qt.DisplayRole), Qt.ElideRight, int(text_rect.width()))
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, label)
            if is_group:
                caret = nav.pixmap_for("caret_down" if nav.is_expanded(key) else "caret_right", "muted", 12)
                painter.drawPixmap(QRect(int(frame.right() - 20), int(frame.center().y() - 6), 12, 12), caret)
        painter.restore()


class NavList(QListWidget):
    """Accordion navigation: groups expand to show their routes.

    The active route is marked by a rounded tinted fill that glides between
    rows. When the active route's group is collapsed the fill rests on the
    group row, so the current location is always visible.
    """

    route_selected = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("nav")
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)
        self.setItemDelegate(_NavDelegate(self))
        self._routes: dict[str, QListWidgetItem] = {}
        self._groups: dict[str, QListWidgetItem] = {}
        self._factors: dict[str, float] = {}
        self._expanded: str | None = None
        self._active = ""
        self._icons_only = False
        self._pill = QRectF()
        self._pixmaps: dict[tuple, object] = {}
        self._compact = False
        self._keyboard = False
        self.itemClicked.connect(self._activate)
        self.itemActivated.connect(self._activate)
        self.verticalScrollBar().valueChanged.connect(lambda _value: self.sync_pill())

    # ----- construction ---------------------------------------------------

    def add_group(self, name: str, text: str, icon: str) -> None:
        item = QListWidgetItem(text)
        item.setData(KIND_ROLE, ("group", name))
        item.setData(ICON_ROLE, icon)
        item.setToolTip(text)
        self.addItem(item)
        self._groups[name] = item
        self._factors[name] = 0.0

    def add_route(self, key: str, text: str, icon: str, group: str | None = None) -> None:
        item = QListWidgetItem(text)
        item.setData(KIND_ROLE, ("route", key))
        item.setData(GROUP_ROLE, group)
        item.setData(ICON_ROLE, icon)
        item.setToolTip(text)
        self.addItem(item)
        self._routes[key] = item
        if group:
            item.setHidden(True)

    # ----- state used by the delegate ------------------------------------

    def row_height(self) -> int:
        return Metrics.CONTROL_HEIGHT + (0 if self._compact else 4)

    def child_indent(self) -> int:
        return 6 if self._compact else 14

    def set_compact(self, compact: bool) -> None:
        """Use shorter rows and less indent so a full group fits a small window."""
        self._compact = compact
        self.refresh()

    def row_factor(self, index) -> float:
        group = index.data(GROUP_ROLE)
        return self._factors.get(group, 1.0) if group else 1.0

    def keyboard_focus(self) -> bool:
        """True while the list has focus and was last driven from the keyboard."""
        return self._keyboard and self.hasFocus()

    def focusInEvent(self, event) -> None:
        self._keyboard = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        super().focusInEvent(event)

    def mousePressEvent(self, event) -> None:
        self._keyboard = False
        super().mousePressEvent(event)

    def active_key(self) -> str:
        return self._active

    def icons_only(self) -> bool:
        return self._icons_only

    def is_expanded(self, group: str) -> bool:
        return self._expanded == group

    def group_of(self, key: str) -> str | None:
        item = self._routes.get(key)
        return item.data(GROUP_ROLE) if item else None

    def pill_on_group(self, group: str) -> bool:
        return self.group_of(self._active) == group and self._expanded != group

    def pixmap_for(self, key: str, tone: str, size: int = 0):
        size = size or icons.NAV_ICON_SIZE.width()
        cache_key = (key, tone, size)
        if cache_key not in self._pixmaps:
            self._pixmaps[cache_key] = icons.make_icon(key, tone).pixmap(size, size)
        return self._pixmaps[cache_key]

    # ----- behavior -------------------------------------------------------

    def set_active(self, key: str) -> None:
        """Mark a route as current and open its group."""
        self._active = key
        if key not in self._routes:
            self._move_pill()
            return
        group = self.group_of(key)
        if group and self._expanded != group:
            self.expand(group)
        self.setCurrentItem(self._routes[key])
        self._move_pill()
        self.viewport().update()

    def expand(self, group: str | None) -> None:
        """Open one group and close the others (pass None to close all)."""
        previous, self._expanded = self._expanded, group
        for name in (previous, group):
            if name:
                opening = name == group
                for item in self._children(name):
                    if opening:
                        item.setHidden(False)
                animate_value(self, self._factors[name], 1.0 if opening else 0.0,
                              lambda value, target=name: self._set_factor(target, value), Motion.BASE,
                              on_finished=lambda target=name: self._finish_factor(target))
        self.viewport().update()

    def _children(self, group: str) -> list[QListWidgetItem]:
        return [item for item in self._routes.values() if item.data(GROUP_ROLE) == group]

    def _set_factor(self, group: str, value) -> None:
        self._factors[group] = float(value)
        self.scheduleDelayedItemsLayout()
        self.executeDelayedItemsLayout()
        self.sync_pill()

    def _finish_factor(self, group: str) -> None:
        if self._expanded != group:
            for item in self._children(group):
                item.setHidden(True)
        self._factors[group] = 1.0 if self._expanded == group else 0.0
        self.scheduleDelayedItemsLayout()
        self.executeDelayedItemsLayout()
        self._move_pill()

    def _activate(self, item: QListWidgetItem) -> None:
        kind, key = item.data(KIND_ROLE)
        if kind == "group":
            self.expand(None if self._expanded == key else key)
            self._move_pill()
        else:
            self.route_selected.emit(key)

    def keyPressEvent(self, event) -> None:
        self._keyboard = True
        self.viewport().update()
        item = self.currentItem()
        if item is not None:
            kind, key = item.data(KIND_ROLE)
            if event.key() == Qt.Key_Space:
                self._activate(item)
                return
            if kind == "group" and event.key() == Qt.Key_Right and self._expanded != key:
                self.expand(key)
                return
            if event.key() == Qt.Key_Left:
                group = key if kind == "group" else item.data(GROUP_ROLE)
                if group and self._expanded == group:
                    self.setCurrentItem(self._groups[group])
                    self.expand(None)
                    self._move_pill()
                    return
        super().keyPressEvent(event)

    def set_icons_only(self, icons_only: bool) -> None:
        self._icons_only = icons_only
        self.refresh()

    def refresh(self) -> None:
        """Drop cached pixmaps and relayout after a theme or metric change."""
        self._pixmaps.clear()
        self.scheduleDelayedItemsLayout()
        self.executeDelayedItemsLayout()
        self.sync_pill()

    # ----- selection fill -------------------------------------------------

    def _target(self) -> QRectF:
        item = self._routes.get(self._active)
        if item is None:
            return QRectF()
        if item.isHidden() or self._factors.get(item.data(GROUP_ROLE), 1.0) < 1.0 and self._expanded != item.data(GROUP_ROLE):
            item = self._groups.get(item.data(GROUP_ROLE), item)
        rect = self.visualItemRect(item)
        return QRectF(rect).adjusted(8, 2, -8, -2) if rect.height() > 6 else QRectF()

    def _set_pill(self, rect) -> None:
        self._pill = QRectF(rect)
        self.viewport().update()

    def _move_pill(self) -> None:
        target = self._target()
        if self._pill.isEmpty() or target.isEmpty() or not self.isVisible():
            self._set_pill(target)
        else:
            animate_value(self, QRectF(self._pill), target, self._set_pill, Motion.BASE)

    def sync_pill(self) -> None:
        self._set_pill(self._target())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.sync_pill()

    def _group_track(self) -> QRectF:
        """Area behind the open group's routes; ties icons together when labels are hidden."""
        if not (self._icons_only and self._expanded):
            return QRectF()
        track = QRectF()
        for item in self._children(self._expanded):
            if not item.isHidden():
                track = track.united(QRectF(self.visualItemRect(item)))
        return track.adjusted(8, 0, -8, 0) if track.height() > 6 else QRectF()

    def paintEvent(self, event) -> None:
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        track = self._group_track()
        if not track.isEmpty():
            painter.setBrush(QColor(Color.PRESSED))
            painter.drawRoundedRect(track, Metrics.RADIUS + 2, Metrics.RADIUS + 2)
        if not self._pill.isEmpty():
            radius = min(Metrics.RADIUS + 2, self._pill.height() / 2)
            painter.setBrush(QColor(Color.NAV_SELECT))
            painter.drawRoundedRect(self._pill, radius, radius)
        painter.end()
        super().paintEvent(event)


class Banner(QFrame):
    """Inline message strip with an icon, an optional action, and a busy indicator."""

    TONE_ICONS = {"info": ("notice", "available"), "success": ("ok", "available"),
                  "warn": ("warn", "conflict"), "error": ("error", "full")}

    def __init__(self, dismiss_text: str = "Dismiss", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("banner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 8, 6)
        layout.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        layout.addWidget(self.icon)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.label, 1)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setFixedSize(72, 4)
        layout.addWidget(self.busy)
        self.action = styled_button("")
        self.action.clicked.connect(self._run_action)
        layout.addWidget(self.action)
        self.dismiss = styled_button(dismiss_text, "close")
        self.dismiss.clicked.connect(self.clear)
        layout.addWidget(self.dismiss)
        self._callback = None
        self._tone = "info"
        self.hide()

    def show_message(self, text: str, tone: str = "info", action_text: str = "", callback=None,
                     dismissible: bool = True, busy: bool = False) -> None:
        self.label.setText(text)
        self._tone = tone
        self.setProperty("tone", "info" if tone == "success" else tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.refresh_icon()
        self._callback = callback
        self.action.setText(action_text)
        self.action.setVisible(bool(action_text))
        self.dismiss.setVisible(dismissible and not busy)
        self.busy.setVisible(busy)
        self.setAccessibleDescription(text)
        if self.isHidden():
            reveal(self)

    def message(self) -> str:
        return self.label.text()

    def tone(self) -> str:
        return self._tone

    def refresh_icon(self) -> None:
        key, tone = self.TONE_ICONS.get(self._tone, self.TONE_ICONS["info"])
        self.icon.setPixmap(icons.make_icon(key, tone).pixmap(18, 18))
        self.icon.setVisible(icons.available())

    def clear(self) -> None:
        self.hide()

    def _run_action(self) -> None:
        if self._callback:
            self._callback()


class EmptyOverlay(QWidget):
    """Centered icon and message shown over an item view with nothing to list."""

    def __init__(self, view: QAbstractItemView) -> None:
        super().__init__(view.viewport())
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addStretch(1)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon)
        self.label = QLabel()
        self.label.setObjectName("emptyState")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        layout.addStretch(1)
        self._icon_key = "empty"
        view.viewport().installEventFilter(self)
        self.hide()

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Resize:
            self.setGeometry(watched.rect().adjusted(16, 8, -16, -8))
        return False

    def set_message(self, text: str, icon: str = "empty") -> None:
        if not text:
            self.hide()
            return
        self._icon_key = icon
        self.label.setText(text)
        self.refresh_icon()
        self.setGeometry(self.parentWidget().rect().adjusted(16, 8, -16, -8))
        self.show()
        self.raise_()

    def message(self) -> str:
        return "" if self.isHidden() else self.label.text()

    def refresh_icon(self) -> None:
        self.icon.setPixmap(icons.make_icon(self._icon_key, "muted").pixmap(28, 28))
        self.icon.setVisible(icons.available())
