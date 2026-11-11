"""Room finder: campus and building selectors, whole-day period matrix and range list (R01-R06).

Campus and building choices come from the service dictionaries. The day
matrix shows every room seen that day against periods 1-11 with break
labels; a cell is Free, Occupied (absent from a complete, successful read)
or Unknown (that building's read failed for the period). Cached results are
labeled with their read time. Export renders the entire matrix, with its
query heading, to a PNG image; nothing is clipped because the image is drawn
from the data, not grabbed from the screen.
"""

from __future__ import annotations

from datetime import date, timedelta

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMenu, QSpinBox, QStackedWidget,
    QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from .details import FlowLayout
from .service_pages import ServicePage, cell, data_table, date_edit, iso_date, local_time, show, updated_text
from .theme import Color, Metrics, polish_controls
from .widgets import muted_label, styled_button

STATE_TEXT = {"free": "Free", "occupied": "In use", "unknown": "Unknown"}


def state_color(state):
    return {"free": Color.AVAILABLE, "occupied": Color.FULL, "unknown": Color.MUTED}[state]


class BuildingPicker(QToolButton):
    """A multi-select of buildings for the chosen campus."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setPopupMode(QToolButton.InstantPopup)
        self.setAccessibleName("Buildings")
        self.menu = QMenu(self)
        self.setMenu(self.menu)
        self.choices = []
        self.selected = []
        self._sync()

    def set_choices(self, choices, selected=None):
        self.choices = choices
        codes = {choice["code"] for choice in choices}
        self.selected = [code for code in (selected or []) if code in codes] or [choice["code"] for choice in
                                                                                  choices[:1]]
        self.menu.clear()
        for choice in choices:
            action = self.menu.addAction(choice["name"])
            action.setCheckable(True)
            action.setChecked(choice["code"] in self.selected)
            action.toggled.connect(lambda checked, code=choice["code"]: self._toggle(code, checked))
        self._sync()

    def _toggle(self, code, checked):
        if checked and code not in self.selected:
            self.selected.append(code)
        elif not checked and code in self.selected:
            self.selected.remove(code)
        self._sync()

    def _sync(self):
        names = [choice["name"] for choice in self.choices if choice["code"] in self.selected]
        self.setText(("Buildings: " + ", ".join(names)) if names else "Choose buildings")
        self.setToolTip("\n".join(names))


class RoomsPage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "rooms", "Room finder",
                         "Find free classrooms by campus and building. The whole-day view shows periods 1 to 11 for "
                         "every room; the range view lists rooms free for a continuous set of periods.", scroll=False)
        bar_host = QWidget()
        bar = FlowLayout(bar_host, 8)
        self.campus = QComboBox()
        self.campus.setAccessibleName("Campus")
        self.campus.setMinimumWidth(150)
        self.campus.currentIndexChanged.connect(self._campus_changed)
        self.buildings = BuildingPicker(self)
        self.day = date_edit(date.today(), "Date")
        self.mode = QComboBox()
        self.mode.setAccessibleName("View")
        self.mode.addItem("Whole day", "day")
        self.mode.addItem("Period range", "range")
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.start = QSpinBox()
        self.start.setRange(1, 11)
        self.start.setAccessibleName("First period")
        self.end = QSpinBox()
        self.end.setRange(1, 11)
        self.end.setValue(2)
        self.end.setAccessibleName("Last period")
        self.range_label = QLabel("Periods")
        self.search_button = styled_button("Search", "search", "primary")
        self.search_button.clicked.connect(self.search)
        self.export_button = styled_button("Export image", "down", tooltip="Save the entire matrix as a PNG image")
        self.export_button.clicked.connect(self.export)
        self.buildings.setMinimumWidth(220)
        for widget in (QLabel("Campus"), self.campus, self.buildings, QLabel("Date"), self.day, self.mode,
                       self.range_label, self.start, self.end, self.search_button, self.export_button):
            bar.addWidget(widget)
        self.bar = bar
        self.body.addWidget(bar_host)
        self.legend = QLabel()
        self.legend.setTextFormat(Qt.RichText)
        self.body.addWidget(self.legend)
        self.views = QStackedWidget()
        self.matrix = QTableWidget(0, 0)
        self.matrix.setAccessibleName("Room availability by period")
        self.matrix.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.matrix.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.matrix.verticalHeader().hide()
        self.matrix.verticalHeader().setDefaultSectionSize(Metrics.ROW_HEIGHT)
        self.matrix.setShowGrid(True)
        self.views.addWidget(self.matrix)
        self.list = data_table(["Room", "Building", "Campus", "Seats", "Exam seats", "Periods"], stretch=0)
        self.list.setAccessibleName("Free rooms for the period range")
        self.views.addWidget(self.list)
        self.body.addWidget(self.views, 1)
        self.note = muted_label("", wrap=True)
        self.body.addWidget(self.note)
        self.campuses = []
        self.snapshot = None
        self.last_query = None
        self._mode_changed()
        polish_controls(self)

    def clear(self):
        self.matrix.setRowCount(0)
        self.list.setRowCount(0)
        self.snapshot = None
        self.export_button.setEnabled(False)

    def load(self, force=False):
        def done(data, error):
            if error:
                return
            self.campuses = data["campuses"]
            self.last_query = data.get("last_query")
            self.campus.blockSignals(True)
            self.campus.clear()
            for campus in self.campuses:
                self.campus.addItem(campus["name"], campus["code"])
            self.campus.blockSignals(False)
            last = self.last_query or {}
            if last:
                # Restore the last settings (R03); the date restarts at today when the saved one has passed.
                self.campus.setCurrentIndex(max(0, self.campus.findData(last.get("campus_code"))))
                self.mode.setCurrentIndex(max(0, self.mode.findData(last.get("mode"))))
                self.start.setValue(int(last.get("start_period") or 1))
                self.end.setValue(int(last.get("end_period") or 2))
                saved = last.get("date")
                if saved and saved >= date.today().isoformat():
                    self.day.setDate(date_edit(date.fromisoformat(saved), "").date())
            self._campus_changed(selected=last.get("building_codes"))
            self.meta.setText("Dictionaries " + updated_text(data.get("fetched_at")).lower())
            if self.buildings.selected and not self.snapshot:
                self.search()  # Show the day for the remembered (or first) building straight away.
        self.call("rooms.campuses", {}, done)

    def _campus_changed(self, _index=None, selected=None):
        campus = next((item for item in self.campuses if item["code"] == self.campus.currentData()), None)
        self.buildings.set_choices(campus["buildings"] if campus else [], selected)

    def _mode_changed(self):
        day = self.mode.currentData() == "day"
        for widget in (self.range_label, self.start, self.end):
            widget.setVisible(not day)
        self.views.setCurrentIndex(0 if day else 1)
        self.export_button.setVisible(day)
        self._legend()

    def _legend(self):
        if self.mode.currentData() != "day":
            self.legend.setText("")
            return
        self.legend.setText(" &nbsp; ".join(f"<span style='color:{state_color(state)}'>■</span> "
                                            f"{STATE_TEXT[state]}" for state in ("free", "occupied", "unknown")))

    def search(self):
        if not self.buildings.selected:
            self.banner.show_message("Choose at least one building.", "warn")
            return
        if self.mode.currentData() == "day":
            self._search_day()
        else:
            self._search_range()

    def _search_day(self, force=False):
        params = {"campus_code": self.campus.currentData(), "building_codes": list(self.buildings.selected),
                  "date": iso_date(self.day), "force_refresh": force}
        self.note.setText("Reading 11 periods for each building…")

        def done(data, error):
            if error:
                self.note.setText("")
                return
            self.snapshot = data
            self.rows = data["rows"]
            self.show_matrix(data)
        self.call("rooms.day", params, done)

    def show_matrix(self, data):
        periods = data["periods"]
        headers = ["Room", "Building", "Seats"] + [str(period) for period in periods]
        self.matrix.clear()
        self.matrix.setColumnCount(len(headers))
        self.matrix.setHorizontalHeaderLabels(headers)
        for index, period in enumerate(periods):
            label = data["breaks"].get(str(period))
            item = QTableWidgetItem(str(period))
            item.setToolTip(f"Period {period}" + (f"; {label} follows" if label else ""))
            self.matrix.setHorizontalHeaderItem(3 + index, item)
        rows = data["rows"]
        self.matrix.setRowCount(len(rows))
        for row, room in enumerate(rows):
            self.matrix.setItem(row, 0, cell(room["name"]))
            self.matrix.setItem(row, 1, cell(show(room.get("building"))))
            self.matrix.setItem(row, 2, cell(show(room.get("capacity")), "", Qt.AlignRight,
                                             f"Exam seats: {show(room.get('exam_capacity'))}"))
            for index, period in enumerate(periods):
                state = room["periods"].get(str(period), "unknown")
                item = QTableWidgetItem({"free": "✓", "occupied": "—", "unknown": "?"}[state])
                item.setTextAlignment(Qt.AlignCenter)
                color = QColor(state_color(state))
                item.setForeground(QBrush(color))
                background = QColor(color)
                background.setAlpha(36 if state != "unknown" else 22)
                item.setBackground(QBrush(background))
                item.setToolTip(f"{room['name']}, period {period}: {STATE_TEXT[state]}")
                item.setData(Qt.AccessibleTextRole, STATE_TEXT[state])
                self.matrix.setItem(row, 3 + index, item)
        header = self.matrix.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        self.matrix.setColumnWidth(0, max(110, self.matrix.fontMetrics().horizontalAdvance(
            max((room["name"] for room in rows), key=len, default="Room")) + 24))
        self.matrix.setColumnHidden(1, bool(self.narrow))
        for index in range(len(periods)):
            header.setSectionResizeMode(3 + index, QHeaderView.Fixed)
            self.matrix.setColumnWidth(3 + index, 38)
        failures = data["failures"]
        names = {choice["code"]: choice["name"] for choice in self.buildings.choices}
        if failures:
            grouped = {}
            for failure in failures:
                grouped.setdefault(failure["building_code"], []).append(str(failure["period"]))
            text = "; ".join(f"{names.get(code, code)} periods {', '.join(periods)}" for code, periods in
                             grouped.items())
            self.banner.show_message(f"Some reads failed and are shown as Unknown: {text}.", "warn", "Read again",
                                     lambda: self._search_day(force=True))
        else:
            self.banner.clear()
        self.meta.setText(updated_text(data["fetched_at"], data.get("cached")) +
                          f" · {len(rows)} rooms on {data['date']}")
        self.note.setText(data.get("inventory_note", ""))
        self.export_button.setEnabled(bool(rows))

    def _search_range(self):
        if self.start.value() > self.end.value():
            self.banner.show_message("The last period must be the same as or after the first.", "warn")
            return
        params = {"campus_code": self.campus.currentData(), "building_codes": list(self.buildings.selected),
                  "date": iso_date(self.day), "start_period": self.start.value(), "end_period": self.end.value()}

        def done(data, error):
            if error:
                return
            items = data["items"]
            self.rows = items
            self.list.setRowCount(len(items))
            for row, item in enumerate(items):
                values = [cell(item["room"]), cell(show(item.get("building"))), cell(show(item.get("campus"))),
                          cell(show(item.get("capacity")), "", Qt.AlignRight),
                          cell(show(item.get("exam_capacity")), "", Qt.AlignRight),
                          cell(f"{item['from_period']}–{item['to_period']}")]
                for column, value in enumerate(values):
                    self.list.setItem(row, column, value)
            if data["failures"]:
                self.banner.show_message("Some buildings could not be read: " + "; ".join(
                    failure["message"] for failure in data["failures"]), "warn")
            self.meta.setText(updated_text(data.get("fetched_at")) + f" · {len(items)} free rooms")
            self.note.setText("")
        self.call("rooms.range", params, done)

    # ----- export (R04) ----------------------------------------------------------------

    def render_image(self, data=None):
        """The whole matrix as an image with its query heading, independent of scroll and window size."""
        data = data or self.snapshot
        rows, periods = data["rows"], data["periods"]
        names = {choice["code"]: choice["name"] for choice in self.buildings.choices}
        campus = self.campus.currentText()
        heading = (f"Free rooms · {campus} · "
                   f"{', '.join(names.get(code, code) for code in data['building_codes'])} · {data['date']}")
        sub = f"Read {local_time(data['fetched_at'])}" + (" (cached)" if data.get("cached") else "")
        font = QFont("Segoe UI", 10)
        bold = QFont("Segoe UI", 10, QFont.DemiBold)
        room_width, building_width, seats_width, cell_width, row_height = 200, 150, 60, 40, 26
        width = 24 * 2 + room_width + building_width + seats_width + cell_width * len(periods)
        height = 24 + 26 + 20 + 12 + row_height * (len(rows) + 1) + 40
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(QColor(Color.SURFACE))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor(Color.TEXT))
        painter.setFont(QFont("Segoe UI", 12, QFont.DemiBold))
        painter.drawText(24, 34, heading)
        painter.setFont(font)
        painter.setPen(QColor(Color.MUTED))
        painter.drawText(24, 54, sub)
        top = 70
        x_room, x_building, x_seats = 24, 24 + room_width, 24 + room_width + building_width
        x_cells = x_seats + seats_width
        painter.setFont(bold)
        painter.setPen(QColor(Color.MUTED))
        for text, x in (("Room", x_room), ("Building", x_building), ("Seats", x_seats)):
            painter.drawText(QRectF(x + 4, top, 200, row_height), Qt.AlignVCenter, text)
        for index, period in enumerate(periods):
            painter.drawText(QRectF(x_cells + index * cell_width, top, cell_width, row_height), Qt.AlignCenter,
                             str(period))
        painter.setFont(font)
        line = QPen(QColor(Color.ROW_LINE))
        for row, room in enumerate(rows):
            y = top + row_height * (row + 1)
            painter.setPen(line)
            painter.drawLine(24, int(y), width - 24, int(y))
            painter.setPen(QColor(Color.TEXT))
            painter.drawText(QRectF(x_room + 4, y, room_width - 8, row_height), Qt.AlignVCenter, room["name"])
            painter.drawText(QRectF(x_building + 4, y, building_width - 8, row_height), Qt.AlignVCenter,
                             show(room.get("building")))
            painter.drawText(QRectF(x_seats + 4, y, seats_width - 8, row_height), Qt.AlignVCenter | Qt.AlignRight,
                             show(room.get("capacity")))
            for index, period in enumerate(periods):
                state = room["periods"].get(str(period), "unknown")
                color = QColor(state_color(state))
                fill = QColor(color)
                fill.setAlpha(60)
                box = QRectF(x_cells + index * cell_width + 3, y + 3, cell_width - 6, row_height - 6)
                painter.fillRect(box, fill)
                painter.setPen(color)
                painter.drawText(box, Qt.AlignCenter, {"free": "✓", "occupied": "—", "unknown": "?"}[state])
        painter.setPen(QColor(Color.MUTED))
        painter.drawText(24, height - 14, "✓ Free   — In use   ? Unknown (read failed)")
        painter.end()
        return image, heading

    def export(self, path=None):
        if not self.snapshot:
            return None

        def done(meta, error):
            if error:
                return
            image, heading = self.render_image()
            target = path
            if target is None:
                target, _filter = QFileDialog.getSaveFileName(self, "Export room matrix",
                                                              f"rooms-{self.snapshot['date']}.png", "PNG image (*.png)")
            if not target:
                return
            if image.save(target, "PNG"):
                self.window.toast("Room matrix exported", f"{meta['rows']} rooms saved as an image.", "success")
            else:
                self.window.toast("Export failed", "The image could not be saved.", "error")
        self.side_call("rooms.export", {"snapshot_id": self.snapshot["snapshot_id"]}, done)
        return True

    def refresh_theme(self):
        super().refresh_theme()
        self._legend()
        if self.snapshot and self.mode.currentData() == "day":
            self.show_matrix(self.snapshot)

    def set_narrow(self, narrow):
        self.matrix.setColumnHidden(1, narrow)
        self.list.setColumnHidden(2, narrow)
