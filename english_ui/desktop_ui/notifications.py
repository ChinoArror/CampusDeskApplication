"""Lower-right timed notifications and deferred dispatch (U01).

`NotificationHost` is one application-level stack anchored to the lower-right
corner of the workspace. Each `Notice` has an accessible title, a concise
detail, a severity, a visible countdown and Dismiss. Long text stays readable
through Details. A notice pauses while the pointer is over it or while any of
its controls has keyboard focus. A pending notice has no countdown and never
claims success; it is updated in place with the actual outcome.

`DeferredDispatch` gives a sensitive request a short Cancel window before it
is sent. Cancellation and dispatch run on the GUI thread and check one state
variable, so at the deadline exactly one of them happens.
"""

from __future__ import annotations

from PyQt5.QtCore import QElapsedTimer, QEvent, QObject, QTimer, Qt, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QToolButton,
    QVBoxLayout, QWidget,
)

from . import icons

TICK_MS = 16  # Repaint interval; the remaining time itself comes from elapsed wall time (UI-06).
PROGRESS_STEPS = 10000
NOTICE_WIDTH = 320
MAX_VISIBLE = 4
DETAIL_PREVIEW = 140
TONE_ICONS = {"info": ("notice", "accent"), "success": ("ok", "available"), "warn": ("warn", "conflict"),
              "error": ("error", "full"), "pending": ("running", "accent")}
DEFAULT_TIMEOUT = {"info": 6000, "success": 6000, "warn": 9000, "error": 12000, "pending": 0}


class Notice(QFrame):
    dismissed = pyqtSignal(object)

    def __init__(self, host, key=None):
        super().__init__(host)
        self.host = host
        self.key = key
        self.setObjectName("notice")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFixedWidth(NOTICE_WIDTH)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(shadow)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 6, 6)
        outer.setSpacing(4)
        top = QGridLayout()
        top.setHorizontalSpacing(8)
        top.setVerticalSpacing(2)
        top.setColumnStretch(1, 1)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignCenter)
        top.addWidget(self.icon, 0, 0, Qt.AlignTop)
        self.title = QLabel()
        self.title.setObjectName("noticeTitle")
        self.title.setWordWrap(True)
        self.title.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setProperty("role", "muted")
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top.addWidget(self.title, 0, 1)
        top.addWidget(self.detail, 1, 1)
        self.close_button = QToolButton()
        self.close_button.setAutoRaise(True)
        self.close_button.setAccessibleName("Dismiss notification")
        self.close_button.setToolTip("Dismiss (Esc)")
        icons.bind_icon(self.close_button, "close")
        self.close_button.clicked.connect(self.dismiss)
        top.addWidget(self.close_button, 0, 2, Qt.AlignTop)
        outer.addLayout(top)
        self.full_detail = QLabel()
        self.full_detail.setWordWrap(True)
        self.full_detail.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.full_detail.hide()
        outer.addWidget(self.full_detail)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(6)
        self.buttons.setContentsMargins(26, 0, 0, 0)
        self.details_button = QPushButton("Details")
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self._toggle_details)
        self.buttons.addWidget(self.details_button)
        self.buttons.addStretch(1)
        outer.addLayout(self.buttons)
        self.progress = QProgressBar()
        self.progress.setObjectName("noticeCountdown")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.setAccessibleName("Time remaining")
        outer.addWidget(self.progress)
        self.action_buttons: list[QPushButton] = []
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        self.clock = QElapsedTimer()
        self.last_ms = 0
        self.timeout_ms = 0
        self.remaining_ms = 0
        self.tone = "info"
        self.hovered = False
        self.pending = False
        self.closed = False
        self.text_detail = ""

    # ----- content --------------------------------------------------------

    def set_content(self, title=None, detail=None, tone=None, timeout_ms=None, actions=None, pending=None):
        if title is not None:
            self.title.setText(title)
        if detail is not None:
            self.text_detail = detail
            short = detail if len(detail) <= DETAIL_PREVIEW else detail[:DETAIL_PREVIEW].rsplit(" ", 1)[0] + "…"
            self.detail.setText(short)
            self.detail.setVisible(bool(detail))
            self.full_detail.setText(detail)
            long_text = len(detail) > DETAIL_PREVIEW
            self.details_button.setVisible(long_text)
            if not long_text:
                self.details_button.setChecked(False)
        if pending is not None:
            self.pending = pending
        if tone is not None:
            self.tone = tone
        shown_tone = "pending" if self.pending else self.tone
        self.setProperty("tone", shown_tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.refresh_icon()
        if actions is not None:
            self.set_actions(actions)
        if timeout_ms is None and tone is not None:
            timeout_ms = DEFAULT_TIMEOUT.get(shown_tone, 6000)
        if timeout_ms is not None:
            self.timeout_ms = 0 if self.pending else timeout_ms
            self.remaining_ms = self.timeout_ms
        self.progress.setVisible(self.timeout_ms > 0)
        self.progress.setRange(0, PROGRESS_STEPS)
        self._show_remaining()
        self.setAccessibleName(f"{self.title.text()}. {self.text_detail}")
        if self.timeout_ms > 0:
            self.clock.start()
            self.last_ms = 0
            self.timer.start()
        else:
            self.timer.stop()
        self.host.relayout()

    def set_actions(self, actions):
        for entry in self.action_buttons:
            self.buttons.removeWidget(entry)
            entry.deleteLater()
        self.action_buttons = []
        for index, (label, callback) in enumerate(actions):
            entry = QPushButton(label)
            entry.clicked.connect(lambda _=False, run=callback: self._run(run))
            entry.installEventFilter(self)
            self.buttons.insertWidget(index, entry)
            self.action_buttons.append(entry)

    def _run(self, callback):
        keep = callback()
        if keep is not True:
            self.dismiss()

    def refresh_icon(self):
        self.title.ensurePolished()
        line_height = max(18, self.title.fontMetrics().height())
        self.title.setContentsMargins(0, (line_height - self.title.fontMetrics().height()) // 2, 0, 0)
        self.icon.setFixedSize(18, line_height)
        self.close_button.setFixedSize(line_height, line_height)
        key, tone = TONE_ICONS.get("pending" if self.pending else self.tone, TONE_ICONS["info"])
        self.icon.setPixmap(icons.make_icon(key, tone).pixmap(18, 18))

    def _toggle_details(self, shown):
        self.full_detail.setVisible(shown)
        self.detail.setVisible(not shown and bool(self.text_detail))
        self.details_button.setText("Hide details" if shown else "Details")
        self.host.relayout()

    # ----- countdown ------------------------------------------------------

    def paused(self):
        return self.hovered or self.focus_inside()

    def focus_inside(self):
        widget = QApplication.focusWidget()
        return widget is not None and (widget is self or self.isAncestorOf(widget))

    def _show_remaining(self):
        fraction = self.remaining_ms / self.timeout_ms if self.timeout_ms else 0
        self.progress.setValue(round(fraction * PROGRESS_STEPS))
        # QProgressBar may throttle repaints despite intermediate value changes,
        # especially under the notice's shadow effect. Paint every timer frame.
        self.progress.update()

    def _tick(self):
        """Count down by the wall time that actually passed, so the bar moves smoothly at any frame rate."""
        now = self.clock.elapsed() if self.clock.isValid() else self.last_ms + TICK_MS
        delta, self.last_ms = max(0, now - self.last_ms), now
        if self.paused():
            return
        self._consume(delta)

    def _consume(self, milliseconds):
        self.remaining_ms = max(0, self.remaining_ms - milliseconds)
        self._show_remaining()
        if self.remaining_ms == 0:
            self.dismiss()

    def advance(self, milliseconds):
        """Move the countdown forward (tests use this instead of waiting)."""
        if not self.closed and not self.paused():
            self._consume(milliseconds)

    def enterEvent(self, event):
        self.hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        super().leaveEvent(event)

    def eventFilter(self, watched, event):
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.dismiss()
            return
        super().keyPressEvent(event)

    def dismiss(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.hide()
        self.dismissed.emit(self)
        self.deleteLater()


class NotificationHost(QWidget):
    """Stack of notices in the lower-right corner of a parent widget."""

    MARGIN = 16
    # Keeps the page's bottom action row (including destructive actions on the right) visible.
    BOTTOM_CLEARANCE = 84

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("notificationHost")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.notices: list[Notice] = []
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(8)
        self.layout_.addStretch(1)
        parent.installEventFilter(self)
        self.hide()

    def show_notice(self, title, detail="", tone="info", timeout_ms=None, actions=(), key=None,
                    pending=False) -> Notice:
        notice = next((item for item in self.notices if key is not None and item.key == key and not item.closed), None)
        if notice is None:
            notice = Notice(self, key)
            notice.dismissed.connect(self._removed)
            self.notices.append(notice)
            self.layout_.addWidget(notice)
            while len([item for item in self.notices if not item.closed]) > MAX_VISIBLE:
                oldest = next(item for item in self.notices if not item.closed and not item.pending)
                oldest.dismiss()
        notice.set_content(title=title, detail=detail, tone=tone, actions=list(actions), pending=pending,
                      timeout_ms=timeout_ms)
        notice.show()
        self.show()
        self.raise_()
        return notice

    def visible_notices(self) -> list[Notice]:
        return [item for item in self.notices if not item.closed]

    def _removed(self, notice):
        if notice in self.notices:
            self.notices.remove(notice)
        self.layout_.removeWidget(notice)
        self.relayout()
        if not self.notices:
            self.hide()

    def relayout(self):
        """Position now, then again once Qt has laid out newly added buttons and wrapped text."""
        self._place()
        QTimer.singleShot(0, self._place)

    def _place(self):
        parent = self.parentWidget()
        if parent is None:
            return
        for notice in self.notices:
            if notice.closed:
                continue
            notice.setMinimumHeight(0)
            notice.setMaximumHeight(16777215)
            notice.layout().invalidate()
            notice.layout().activate()
            height = notice.heightForWidth(notice.width()) if notice.hasHeightForWidth() else -1
            notice.setFixedHeight(max(height, notice.sizeHint().height()))
        self.layout_.activate()
        self.adjustSize()
        hint = self.sizeHint()
        width, height = hint.width(), min(hint.height(), max(0, parent.height() - 2 * self.MARGIN))
        bottom = self.MARGIN + self.BOTTOM_CLEARANCE
        height = min(height, max(0, parent.height() - bottom - self.MARGIN))
        self.setGeometry(parent.width() - width - self.MARGIN, parent.height() - height - bottom, width, height)
        self.raise_()

    def eventFilter(self, watched, event):
        if watched is self.parentWidget() and event.type() in (QEvent.Resize, QEvent.Show):
            self.relayout()
        return False

    def refresh_theme(self):
        for notice in self.notices:
            notice.refresh_icon()


class DeferredDispatch(QObject):
    """Run `dispatch` after `delay_ms` unless cancelled first; never both."""

    WAITING, CANCELLED, DISPATCHED = "waiting", "cancelled", "dispatched"
    changed = pyqtSignal(str)

    def __init__(self, delay_ms, dispatch, parent=None):
        super().__init__(parent)
        self.state = self.WAITING
        self.delay_ms = delay_ms
        self.dispatch = dispatch
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.fire)
        self.timer.start(delay_ms)

    def remaining_ms(self):
        return max(0, self.timer.remainingTime()) if self.state == self.WAITING else 0

    def cancel(self) -> bool:
        if self.state != self.WAITING:
            return False
        self.state = self.CANCELLED
        self.timer.stop()
        self.changed.emit(self.state)
        return True

    def fire(self) -> bool:
        if self.state != self.WAITING:
            return False
        self.state = self.DISPATCHED
        self.timer.stop()
        self.changed.emit(self.state)
        self.dispatch()
        return True
