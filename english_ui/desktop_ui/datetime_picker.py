"""Themed calendar and a precise campus-time date/time field (U02).

`ThemedCalendar` replaces the stock popup everywhere a date is chosen. It
reads the current theme tokens each time it is shown, so it follows light,
dark, accent and corner settings.

`DateTimeField` is one date-and-time control for scheduled work. People can
type or use the arrow keys in `yyyy-MM-dd HH:mm:ss`, or open a panel with the
calendar and explicit hour, minute and second boxes and confirm with Apply or
Cancel. The campus time zone is shown beside the control. The value is an
RFC 3339 instant with the campus offset and round-trips to the second.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from PyQt5.QtCore import QDate, QDateTime, QEvent, QLocale, QTime, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QTextCharFormat
from PyQt5.QtWidgets import (
    QAbstractSpinBox, QApplication, QCalendarWidget, QDateEdit, QDateTimeEdit, QDialogButtonBox,
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSpinBox,
    QToolButton, QVBoxLayout, QWidget,
)

from . import icons
from .chrome import ModalPanel
from .theme import Color, Metrics

CAMPUS_TIMEZONE = ZoneInfo("Asia/Shanghai")
CAMPUS_ZONE_LABEL = "Asia/Shanghai (UTC+08:00)"
YEAR_SPAN = 12  # Years listed before and after the shown year.


class YearList(QListWidget):
    """Popup list of years that replaces the calendar's editable year box (UI-08)."""

    def __init__(self, calendar):
        super().__init__(calendar)
        self.calendar = calendar
        self.setWindowFlags(Qt.Popup)
        self.setObjectName("picker")
        self.setAccessibleName("Choose year")
        self.setFixedSize(120, 240)
        self.itemActivated.connect(self._choose)
        self.itemClicked.connect(self._choose)

    def open_for(self, anchor):
        self.clear()
        shown = self.calendar.yearShown()
        for year in range(shown - YEAR_SPAN, shown + YEAR_SPAN + 1):
            item = QListWidgetItem(str(year))
            item.setData(Qt.UserRole, year)
            item.setTextAlignment(Qt.AlignCenter)
            self.addItem(item)
            if year == shown:
                self.setCurrentItem(item)
        self.setStyleSheet(f"QListWidget {{ background: {Color.SURFACE}; color: {Color.TEXT}; "
                           f"border: 1px solid {Color.BORDER_STRONG}; }} QListWidget::item {{ padding: 4px; }} "
                           f"QListWidget::item:selected {{ background: {Color.SELECT}; color: {Color.TEXT}; }}")
        self.move(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        self.show()
        self.scrollToItem(self.currentItem(), QListWidget.PositionAtCenter)
        self.setFocus()

    def _choose(self, item):
        year = item.data(Qt.UserRole)
        selected = self.calendar.selectedDate()
        month = self.calendar.monthShown()
        day = min(selected.day(), QDate(year, month, 1).daysInMonth())
        self.calendar.setSelectedDate(QDate(year, month, day))
        self.calendar.setCurrentPage(year, month)
        self.hide()


class TwoDigitSpin(QSpinBox):
    """Hour, minute or second box that always shows two digits (09:05:07)."""

    def textFromValue(self, value):  # noqa: N802 - Qt naming
        return f"{value:02d}"


class ThemedCalendar(QCalendarWidget):
    """Calendar grid drawn from the Campus Desk tokens, with keyboard navigation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        self.setGridVisible(False)
        self.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
        self.setFirstDayOfWeek(Qt.Monday)
        self.setAccessibleName("Calendar")
        self.years = YearList(self)
        self.year_button = self.findChild(QToolButton, "qt_calendar_yearbutton")
        if self.year_button is not None:
            self.year_button.setAccessibleName("Choose year")
            self.year_button.setToolTip("Choose year")
            self.year_button.installEventFilter(self)
        self.retheme()

    def eventFilter(self, watched, event):  # noqa: N802 - Qt naming
        """Clicking the year opens a selectable list instead of an editable box with arrows."""
        if watched is self.year_button:
            kind = event.type()
            if kind == QEvent.MouseButtonPress:
                return True
            if kind == QEvent.MouseButtonRelease or (kind == QEvent.KeyPress and event.key() in (
                    Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter)):
                self.years.open_for(self.year_button)
                return True
        return super().eventFilter(watched, event)

    def retheme(self):
        radius = min(Metrics.RADIUS, 8)
        self.setStyleSheet(f"""
            QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {Color.HEADER};
                border-top-left-radius: {radius}px; border-top-right-radius: {radius}px; }}
            QCalendarWidget QToolButton {{ color: {Color.TEXT}; background: transparent; border: 0;
                padding: 4px 8px; border-radius: {radius}px; font-weight: 600; }}
            QCalendarWidget QToolButton:hover {{ background: {Color.HOVER}; }}
            QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
            QCalendarWidget QMenu {{ background: {Color.SURFACE}; color: {Color.TEXT}; }}
            QCalendarWidget QSpinBox {{ background: {Color.SURFACE}; color: {Color.TEXT};
                border: 1px solid {Color.BORDER_STRONG}; border-radius: {radius}px; }}
            QCalendarWidget QAbstractItemView {{ background: {Color.SURFACE}; color: {Color.TEXT};
                selection-background-color: {Color.ACCENT}; selection-color: {Color.ON_ACCENT};
                outline: 0; border: 1px solid {Color.BORDER}; }}
            QCalendarWidget QAbstractItemView:focus {{ border: 1px solid {Color.ACCENT}; }}
            QCalendarWidget QAbstractItemView:disabled {{ color: {Color.DISABLED}; }}
        """)
        for button, key, name in ((self.findChild(QToolButton, "qt_calendar_prevmonth"), "previous", "Previous month"),
                                  (self.findChild(QToolButton, "qt_calendar_nextmonth"), "next", "Next month")):
            if button is not None:
                button.setIcon(icons.make_icon(key))
                button.setAccessibleName(name)
                button.setToolTip(name)
        header = QTextCharFormat()
        header.setForeground(QColor(Color.MUTED))
        header.setBackground(QColor(Color.SURFACE))
        self.setHeaderTextFormat(header)
        weekend = QTextCharFormat()
        weekend.setForeground(QColor(Color.TEXT))
        for day in (Qt.Saturday, Qt.Sunday):
            self.setWeekdayTextFormat(day, weekend)
        today = QTextCharFormat()
        today.setFontWeight(700)
        today.setForeground(QColor(Color.ACCENT))
        self.setDateTextFormat(QDate.currentDate(), today)

    def showEvent(self, event):
        self.retheme()
        super().showEvent(event)


class DatePopup(QFrame):
    """Small anchored calendar shared by date-only filters."""

    def __init__(self, field):
        super().__init__(field, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.field = field
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        self.calendar = ThemedCalendar(self)
        self.calendar.setFixedSize(286, 220)
        self.calendar.clicked.connect(self.choose)
        self.calendar.activated.connect(self.choose)
        layout.addWidget(self.calendar)
        self.today = QPushButton("Today", self)
        self.today.clicked.connect(self.choose_today)
        layout.addWidget(self.today)

    def choose(self, day):
        self.field.setDate(day)
        self.hide()
        self.field.setFocus()

    def choose_today(self):
        now = datetime.now(CAMPUS_TIMEZONE)
        self.choose(QDate(now.year, now.month, now.day))

    def open(self):
        self.calendar.setSelectedDate(self.field.date())
        self.calendar.setCurrentPage(self.field.date().year(), self.field.date().month())
        self.calendar.retheme()
        self.setStyleSheet(f"QFrame {{ background: {Color.SURFACE}; border: 1px solid {Color.BORDER}; }}")
        self.adjustSize()
        point = self.field.mapToGlobal(self.field.rect().bottomLeft())
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        if screen:
            bounds = screen.availableGeometry()
            point.setX(max(bounds.left(), min(point.x(), bounds.right() - self.width() + 1)))
            if point.y() + self.height() > bounds.bottom():
                point.setY(self.field.mapToGlobal(self.field.rect().topLeft()).y() - self.height())
        self.move(point)
        self.show()
        self.calendar.setFocus()


class CompactDateEdit(QDateEdit):
    """QDateEdit-compatible field with a compact, English, themed calendar."""

    def __init__(self, value=None, parent=None):
        super().__init__(value or QDate.currentDate(), parent)
        self.setDisplayFormat("yyyy-MM-dd")
        self.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        self.setCalendarPopup(False)
        self.setReadOnly(True)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.lineEdit().installEventFilter(self)
        self.popup = DatePopup(self)
        self.pick = QToolButton(self)
        self.pick.setAccessibleName("Choose date")
        self.pick.setToolTip("Choose date")
        icons.bind_icon(self.pick, "day")
        self.pick.clicked.connect(self.popup.open)
        self.setMinimumWidth(130)

    def calendarWidget(self):
        return self.popup.calendar

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.pick.setGeometry(max(0, self.width() - 28), 2, 26, max(0, self.height() - 4))
        self.lineEdit().setTextMargins(0, 0, 28, 0)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.popup.open()
            event.accept()
        else:
            super().mousePressEvent(event)

    def eventFilter(self, watched, event):
        if watched is self.lineEdit() and event.type() == QEvent.MouseButtonRelease:
            if event.button() == Qt.LeftButton:
                self.popup.open()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Down):
            self.popup.open()
            event.accept()
        else:
            super().keyPressEvent(event)


def campus_from_iso(value: str | None) -> datetime:
    if not value:
        now = datetime.now(CAMPUS_TIMEZONE).replace(microsecond=0)
        return now
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=CAMPUS_TIMEZONE)
    return stamp.astimezone(CAMPUS_TIMEZONE)


class DateTimePanel(ModalPanel):
    """Calendar plus explicit hour, minute and second boxes; Apply or Cancel."""

    def __init__(self, parent, value: datetime):
        super().__init__(parent, "Choose date and time")
        self.calendar = ThemedCalendar(self.card)
        self.calendar.setSelectedDate(QDate(value.year, value.month, value.day))
        self.content.addWidget(self.calendar)
        line = QHBoxLayout()
        line.setSpacing(6)
        self.hour, self.minute, self.second = (self._spin(23, value.hour, "Hour"),
                                               self._spin(59, value.minute, "Minute"),
                                               self._spin(59, value.second, "Second"))
        for index, (label, spin) in enumerate((("Hour", self.hour), ("Minute", self.minute),
                                              ("Second", self.second))):
            if index:
                line.addWidget(QLabel(":"))
            spin.setToolTip(label)
            line.addWidget(spin)
        line.addSpacing(8)
        zone = QLabel(CAMPUS_ZONE_LABEL)
        zone.setProperty("role", "muted")
        line.addWidget(zone)
        line.addStretch(1)
        self.content.addLayout(line)
        buttons = QDialogButtonBox(self.card)
        today = buttons.addButton("Today", QDialogButtonBox.ResetRole)
        today.setToolTip("Select today in Asia/Shanghai; the time stays as entered")
        today.clicked.connect(self.select_today)
        apply = buttons.addButton("Apply", QDialogButtonBox.AcceptRole)
        apply.setProperty("variant", "primary")
        apply.setDefault(True)
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.content.addWidget(buttons)
        self.calendar.setFocus()

    def _spin(self, maximum, value, name):
        spin = TwoDigitSpin(self.card)
        spin.setRange(0, maximum)
        spin.setValue(value)
        spin.setWrapping(True)
        spin.setDisplayIntegerBase(10)
        spin.setSpecialValueText("")
        spin.setAccessibleName(name)
        spin.setFixedWidth(64)
        spin.setAlignment(Qt.AlignRight)
        return spin

    def select_today(self):
        """Select and reveal today's campus date, keeping the hour, minute and second."""
        now = datetime.now(CAMPUS_TIMEZONE)
        self.calendar.setSelectedDate(QDate(now.year, now.month, now.day))
        self.calendar.setCurrentPage(now.year, now.month)
        self.calendar.setFocus()

    def value(self) -> datetime:
        day = self.calendar.selectedDate()
        return datetime(day.year(), day.month(), day.day(), self.hour.value(), self.minute.value(),
                        self.second.value(), tzinfo=CAMPUS_TIMEZONE)


class DateTimeField(QWidget):
    """Typed or picked campus date and time, precise to the second."""

    changed = pyqtSignal()

    def __init__(self, initial: str | None = None, parent=None):
        super().__init__(parent)
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        self.edit = QDateTimeEdit()
        self.edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.edit.setCalendarPopup(False)
        self.edit.setTimeSpec(Qt.UTC)  # A neutral container; the wall time is always campus time.
        self.edit.setAccessibleName("Date and time")
        self.edit.dateTimeChanged.connect(lambda _value: self.changed.emit())
        line.addWidget(self.edit, 1)
        self.pick = QToolButton()
        self.pick.setAccessibleName("Open calendar")
        self.pick.setToolTip("Choose date and time")
        icons.bind_icon(self.pick, "day")
        self.pick.clicked.connect(self.open_panel)
        line.addWidget(self.pick)
        zone = QLabel(CAMPUS_ZONE_LABEL)
        zone.setProperty("role", "muted")
        line.addWidget(zone)
        self.set_value(campus_from_iso(initial))

    def setAccessibleName(self, name):  # noqa: N802 - Qt naming
        super().setAccessibleName(name)
        self.edit.setAccessibleName(name)

    def set_value(self, value: datetime):
        value = value.astimezone(CAMPUS_TIMEZONE)
        self.edit.setDateTime(QDateTime(QDate(value.year, value.month, value.day),
                                        QTime(value.hour, value.minute, value.second), Qt.UTC))

    def campus_value(self) -> datetime:
        wall = self.edit.dateTime()
        day, time = wall.date(), wall.time()
        return datetime(day.year(), day.month(), day.day(), time.hour(), time.minute(), time.second(),
                        tzinfo=CAMPUS_TIMEZONE)

    def value(self) -> str:
        return self.campus_value().isoformat()

    def open_panel(self):
        panel = DateTimePanel(self, self.campus_value())
        if panel.exec_():
            self.set_value(panel.value())
        panel.deleteLater()
