"""Presentation controls for scheduling and course options."""

from datetime import datetime
from zoneinfo import ZoneInfo

from PyQt5.QtCore import QDate, QEvent, QRectF, QSize, Qt, QTime
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QCalendarWidget, QCheckBox, QDialog, QDialogButtonBox, QLabel, QTimeEdit, QToolButton, QVBoxLayout,
)
from qfluentwidgets import PushButton

from .icons import DeskIcon
from .motion import Motion, animate_value
from .theme import Color


class EmptyTableLabel(QLabel):
    def __init__(self, table, text='\u6682\u65e0\u8bb0\u5f55'):
        super().__init__(text, table.viewport())
        self.setObjectName("emptyState")
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.viewport = table.viewport()
        self.model = table.model()
        self.viewport.installEventFilter(self)
        self.model.rowsInserted.connect(self.refresh)
        self.model.rowsRemoved.connect(self.refresh)
        self.model.modelReset.connect(self.refresh)
        self.refresh()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(watched.rect())
        return False

    def refresh(self, *_):
        self.setGeometry(self.viewport.rect())
        self.setVisible(self.model.rowCount() == 0)


class DeskSwitch(QCheckBox):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.position = 0.0
        self.animation = None
        self.toggled.connect(self._slide)
        self.setCursor(Qt.PointingHandCursor)

    def _slide(self, checked):
        if self.animation is not None:
            self.animation.stop()
        self.animation = animate_value(self, self.position, float(checked), self._set_position,
                                       Motion.FAST, on_finished=self._finish_slide)

    def _finish_slide(self):
        self.animation = None

    def _set_position(self, value):
        self.position = value
        self.update()

    def setChecked(self, checked):
        super().setChecked(checked)
        if self.signalsBlocked():
            if self.animation is not None:
                self.animation.stop()
                self.animation = None
            self._set_position(float(checked))

    def sizeHint(self):
        return QSize(44 + self.fontMetrics().horizontalAdvance(self.text()), 30)

    minimumSizeHint = sizeHint

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        track = QRectF(2, (self.height() - 18) / 2, 34, 18)
        painter.setPen(QPen(QColor(Color.ACCENT_DEEP), 1) if self.hasFocus() else Qt.NoPen)
        painter.setBrush(QColor(Color.ACCENT if self.isChecked() else Color.BORDER_STRONG))
        painter.drawRoundedRect(track, 9, 9)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(Color.ON_ACCENT if self.isChecked() else Color.SURFACE))
        painter.drawEllipse(QRectF(track.x() + 3 + 16 * self.position, track.y() + 3, 12, 12))
        painter.setPen(QColor(Color.TEXT if self.isEnabled() else Color.DISABLED))
        painter.drawText(self.rect().adjusted(44, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, self.text())


class DateTimePicker(PushButton):
    """A calendar-first date and time field storing Beijing wall time."""

    def __init__(self, label, parent=None):
        super().__init__(parent=parent)
        self.setText(label)
        self.setIcon(DeskIcon("schedule"))
        self.label = label
        self.value = ""
        self.clicked.connect(self.choose)

    def set_value(self, value):
        self.value = value
        self.setText(value or self.label)

    def choose(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.label + ' \xb7 \u5317\u4eac\u65f6\u95f4')
        layout = QVBoxLayout(dialog)
        calendar = QCalendarWidget(dialog)
        for name, icon in (("qt_calendar_prevmonth", "previous"), ("qt_calendar_nextmonth", "next")):
            button = calendar.findChild(QToolButton, name)
            if button is not None:
                button.setIcon(DeskIcon(icon).qicon())
        calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        time = QTimeEdit(dialog)
        time.setDisplayFormat("HH:mm")
        start = (datetime.strptime(self.value, "%Y-%m-%d %H:%M") if self.value
                 else datetime.now(ZoneInfo("Asia/Shanghai")))
        calendar.setSelectedDate(QDate(start.year, start.month, start.day))
        time.setTime(QTime(start.hour, start.minute))
        layout.addWidget(calendar)
        layout.addWidget(time)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=dialog)
        buttons.button(QDialogButtonBox.Ok).setText('\u786e\u5b9a')
        buttons.button(QDialogButtonBox.Ok).setProperty("variant", "primary")
        buttons.button(QDialogButtonBox.Cancel).setText('\u53d6\u6d88')
        clear = buttons.addButton('\u6e05\u9664\u65f6\u95f4', QDialogButtonBox.ResetRole)
        clear.clicked.connect(lambda: (self.set_value(""), dialog.reject()))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec_() == QDialog.Accepted:
            self.set_value(f"{calendar.selectedDate().toString('yyyy-MM-dd')} {time.time().toString('HH:mm')}")
