"""Vacancy watch with the scheduler status envelope (W02-W05).

The rule table, editing and removal stay on the shared workspace page. Above
it, a band reads `watchlist.status` (served without the provider lock) and
shows whether the scheduler thread is alive, its last heartbeat, restarts,
keep-awake and any blocking reason, so a stale screen is distinguishable
from a stopped scheduler. Both refresh while the page is visible.
"""

from __future__ import annotations

from datetime import datetime, timezone

from PyQt5 import sip
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from .service_pages import local_time
from .theme import Color
from .views import WorkspacePage
from .widgets import muted_label

STATUS_MS = 2000


class WatchPage(WorkspacePage):
    def __init__(self, window, key="watchlist"):
        super().__init__(window, key)
        self.scheduler_band = QFrame()
        self.scheduler_band.setObjectName("band")
        band = QVBoxLayout(self.scheduler_band)
        band.setContentsMargins(14, 8, 14, 8)
        band.setSpacing(2)
        head = QHBoxLayout()
        self.scheduler_state = QLabel("Scheduler status not read yet")
        self.scheduler_state.setObjectName("sectionTitle")
        self.scheduler_state.setAccessibleName("Scheduler status")
        head.addWidget(self.scheduler_state, 1)
        self.heartbeat = muted_label("")
        head.addWidget(self.heartbeat)
        band.addLayout(head)
        self.scheduler_note = muted_label("", wrap=True)
        band.addWidget(self.scheduler_note)
        layout = self.layout()
        layout.insertWidget(min(3, layout.count()), self.scheduler_band)
        self.status_timer = QTimer(self)
        self.status_timer.setInterval(STATUS_MS)
        self.status_timer.timeout.connect(self.read_status)
        self.envelope = None
        self.status_pending = False

    def refresh(self):
        super().refresh()
        self.read_status()
        self.status_timer.start()

    def read_status(self):
        if sip.isdeleted(self):
            return
        if self.status_pending or (not self.isVisible() and self.envelope is not None):
            return
        self.status_pending = True
        status_generation = self.generation

        def done(data, error):
            if sip.isdeleted(self):
                return
            self.status_pending = False
            if status_generation != self.generation:
                return
            if error:
                self.scheduler_state.setText("Scheduler status unavailable")
                self.scheduler_note.setText(self.window.error_text(error))
                return
            self.show_status(data)
            if self.loading or not self.isVisible():
                return
            self.status_pending = True
            generation = self.generation

            def rows_done(result, problem):
                if sip.isdeleted(self):
                    return
                self.status_pending = False
                if problem or generation != self.generation:
                    return
                def stable(rows):
                    return [{key: value for key, value in row.items() if key != "heartbeat_at"} for row in rows]
                if stable(result["items"]) != stable(self.rows):
                    self.render(result["items"])
            self.window.request("watchlist.list", {**self.params, "keyword": self.search.text().strip(),
                                                  "cursor": self.cursor, "limit": 40}, rows_done)
        self.window.request("watchlist.status", {}, done)

    def _live_refresh(self, generation):
        # The single status timer owns background reads. A normal fetch would
        # reset selection, loading feedback and actions on every heartbeat.
        return

    def show_status(self, data):
        self.envelope = data
        items = data["items"]
        armed = [item for item in items if item["enabled"]]
        alive = data["scheduler_alive"]
        if not items:
            title, tone = "No watch rules", Color.MUTED
        elif alive and any(item.get("state") == "auth_required" for item in armed):
            title, tone = "Scheduler waiting for sign-in", Color.CONFLICT
        elif alive:
            title, tone = f"Scheduler running · {len(armed)} active rule{'s' if len(armed) != 1 else ''}", \
                Color.AVAILABLE
        elif armed:
            title, tone = "Scheduler not running", Color.FULL
        else:
            title, tone = "Scheduler idle · no active rules", Color.MUTED
        self.scheduler_state.setText(title)
        self.scheduler_state.setStyleSheet(f"color: {tone};")
        beat = data.get("heartbeat_at")
        age = None
        if beat:
            try:
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(beat)).total_seconds()
            except ValueError:
                age = None
        self.heartbeat.setText(f"Heartbeat {local_time(beat, True)}" + (f" ({round(age)} s ago)" if age is not None
                                                                         else "") if beat else "No heartbeat yet")
        notes = []
        reasons = sorted({item["blocked_reason"] for item in armed if item.get("blocked_reason")})
        notes += reasons
        if data.get("restarts"):
            notes.append(f"Restarted {data['restarts']} time{'s' if data['restarts'] != 1 else ''}: "
                         f"{data.get('last_restart_reason') or 'the scheduler thread had stopped'}")
        if data.get("keep_awake_active"):
            notes.append("Keeping this computer awake while a rule is active.")
        if alive and age is not None and age > 10:
            notes.append("The heartbeat is late: the scheduler may be waiting for another operation.")
        self.scheduler_note.setText(" ".join(notes) or "Each scan's outcome, including full and failed scans, is "
                                                       "recorded in Execution activity.")

    def refresh_theme(self):
        super().refresh_theme()
        if self.envelope:
            self.show_status(self.envelope)
