"""Library: campus floors, floor overview, area seat map and My booking (L01-L06).

Seat and area positions are rectangles in the base image's pixel space
(origin top-left), exactly as the seat-layout payload gives them. Items are
placed in that space and the view's transform scales image and hit boxes
together, so zoom and pan never misalign a seat. A seat is drawn by cropping
the image layer that matches its state (reserved, occupied, away, blocked),
like the legacy viewer; without a layer it falls back to a colored outline.

Booking re-reads the area before sending. A person who already has a booking
uses Change seat, which the provider verifies against the authoritative
booking and which keeps the old seat when the change fails. Booking actions
are only those the current booking offers.
"""

from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QFrame, QGraphicsObject, QGraphicsScene, QGraphicsView, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from .service_pages import FactGrid, ServicePage, pixmap_from, section, show, updated_text
from .theme import Color, polish_controls
from .widgets import muted_label, styled_button

STATE_LABELS = {"available": "Available", "reserved": "Reserved", "occupied": "In use", "away": "Away",
                "blocked": "Unavailable", "unknown": "Unknown"}
LAYER_FOR = {"reserved": "book", "occupied": "inside", "away": "leave", "blocked": "blanket"}
ACTION_LABELS = {"check_in": "Check in", "leave": "Leave temporarily", "return": "Return", "cancel": "Cancel booking"}


def state_color(state):
    return {"available": Color.AVAILABLE, "reserved": Color.CONFLICT, "occupied": Color.FULL,
            "away": Color.ACCENT, "blocked": Color.MUTED}.get(state, Color.BORDER_STRONG)


class HotspotItem(QGraphicsObject):
    """A clickable rectangle in base-image pixels: a seat on an area map, or an area on a floor map."""

    def __init__(self, view, key, rect, state="available", label=""):
        super().__init__()
        self.view, self.key, self.state, self.label = view, key, state, label
        self.rect = rect if isinstance(rect, QRectF) else QRectF(*(float(part) for part in rect))
        self.hovered = False
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"{label or key}: {STATE_LABELS.get(state, state)}" if view.mode == "seats" else label or key)
        self.setFlag(QGraphicsObject.ItemIsFocusable, True)

    def boundingRect(self):  # noqa: N802 - Qt naming
        return self.rect.adjusted(-3, -3, 3, 3)

    def paint(self, painter, option, widget=None):
        selected = self.view.selected == self.key
        layer = self.view.layers.get(LAYER_FOR.get(self.state, "")) if self.view.mode == "seats" else None
        if layer is not None:
            clipped = self.rect.intersected(QRectF(layer.rect()))
            if not clipped.isEmpty():
                painter.drawPixmap(clipped, layer, clipped)
        color = QColor(state_color(self.state))
        pen = QPen(QColor(Color.ACCENT) if selected else color, 4 if selected else (3 if self.hovered else 2))
        pen.setCosmetic(True)
        painter.setPen(pen)
        fill = QColor(color)
        fill.setAlpha(40 if self.view.mode == "seats" and layer is None else 18)
        painter.setBrush(QBrush(fill))
        painter.drawRoundedRect(self.rect, 6, 6)
        if self.view.mode == "areas" and self.label:
            painter.setPen(QColor(Color.TEXT))
            painter.drawText(self.rect.adjusted(8, 8, -8, -8), Qt.AlignTop | Qt.AlignLeft | Qt.TextWordWrap,
                             self.label)

    def hoverEnterEvent(self, event):  # noqa: N802
        self.hovered = True
        self.update()

    def hoverLeaveEvent(self, event):  # noqa: N802
        self.hovered = False
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.view.choose(self.key)
            event.accept()
            return
        super().mousePressEvent(event)


class MapView(QGraphicsView):
    chosen = pyqtSignal(str)
    zoom_changed = pyqtSignal(float)

    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setAccessibleName("Seat map" if mode == "seats" else "Floor map")
        self.layers: dict[str, QPixmap] = {}
        self.items: dict[str, HotspotItem] = {}
        self.base_item = None
        self.selected = None
        self.natural = None
        self.scale_value = 1.0
        self.fitted = False

    def set_plan(self, size, hotspots):
        scene = self.scene()
        scene.clear()
        self.items, self.base_item = {}, None
        width, height = size if size and all(size) else (900, 450)
        self.natural = (width, height)
        frame = scene.addRect(QRectF(0, 0, width, height), QPen(QColor(Color.BORDER)), QBrush(QColor(Color.SURFACE)))
        frame.setZValue(-200)
        for key, rect, state, label in hotspots:
            item = HotspotItem(self, key, rect, state, label)
            scene.addItem(item)
            self.items[key] = item
        scene.setSceneRect(QRectF(0, 0, width, height))
        self.set_layers({})  # The new plan's image layers arrive separately.
        self.fitted = False
        self.fit()

    def set_layers(self, layers):
        self.layers = dict(layers)
        base = self.layers.get("base")
        if self.base_item is not None:
            self.scene().removeItem(self.base_item)
            self.base_item = None
        if base is not None:
            self.base_item = self.scene().addPixmap(base)
            self.base_item.setZValue(-100)
        for item in self.items.values():
            item.update()

    def choose(self, key):
        self.selected = key
        for item in self.items.values():
            item.update()
        self.chosen.emit(key)

    def fit(self):
        if not self.natural:
            return
        self.resetTransform()
        self.fitInView(QRectF(0, 0, *self.natural), Qt.KeepAspectRatio)
        self.scale_value = self.transform().m11()
        self.zoom_changed.emit(self.scale_value)

    def zoom(self, factor):
        target = max(0.2, min(6.0, self.scale_value * factor))
        self.scale(target / self.scale_value, target / self.scale_value)
        self.scale_value = target
        self.zoom_changed.emit(target)

    def wheelEvent(self, event):  # noqa: N802
        self.zoom(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if not self.fitted and self.viewport().width() > 60:
            self.fitted = True
            self.fit()

    def view_rect(self, key):
        """The on-screen rectangle of a hotspot, after the current scale (used to check hit boxes)."""
        item = self.items.get(key)
        return self.mapFromScene(item.rect).boundingRect() if item else None


class LibraryPage(ServicePage):
    def __init__(self, window):
        super().__init__(window, "library", "Library",
                         "Choose a campus floor, then an area, then a seat. Seat states come from the library's "
                         "live layout; availability is read again before any booking is sent.", scroll=False)
        crumbs = QHBoxLayout()
        crumbs.setSpacing(4)
        self.back_button = styled_button("Back", "previous", tooltip="Go up one level")
        self.back_button.clicked.connect(self.back)
        crumbs.addWidget(self.back_button)
        self.crumb_host = QHBoxLayout()
        self.crumb_host.setSpacing(2)
        crumbs.addLayout(self.crumb_host)
        crumbs.addStretch(1)
        self.body.addLayout(crumbs)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.stack = QStackedWidget()
        self.overview = QWidget()
        self.overview_layout = QVBoxLayout(self.overview)
        self.overview_layout.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.overview)
        floor = QWidget()
        floor_layout = QVBoxLayout(floor)
        floor_layout.setContentsMargins(0, 0, 0, 0)
        self.floor_view = MapView("areas")
        self.floor_view.chosen.connect(self.open_area)
        floor_layout.addWidget(self.floor_view, 3)
        self.area_cards = QGridLayout()
        self.area_cards.setSpacing(8)
        floor_layout.addLayout(self.area_cards)
        self.stack.addWidget(floor)
        area = QWidget()
        area_layout = QVBoxLayout(area)
        area_layout.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        for text, icon, slot in (("Zoom out", "zoom_out", lambda: self.seat_view.zoom(1 / 1.25)),
                                 ("Zoom in", "zoom_in", lambda: self.seat_view.zoom(1.25)),
                                 ("Fit", "fit", lambda: self.seat_view.fit())):
            button = styled_button("", icon, tooltip=text)
            button.setAccessibleName(text)
            button.clicked.connect(slot)
            tools.addWidget(button)
        self.zoom_label = muted_label("")
        tools.addWidget(self.zoom_label)
        tools.addStretch(1)
        self.legend = QLabel()
        self.legend.setTextFormat(Qt.RichText)
        self.legend.setAccessibleName("Seat states and counts")
        tools.addWidget(self.legend)
        area_layout.addLayout(tools)
        self.seat_view = MapView("seats")
        self.seat_view.chosen.connect(self.choose_seat)
        self.seat_view.zoom_changed.connect(lambda value: self.zoom_label.setText(f"{round(value * 100)}%"))
        area_layout.addWidget(self.seat_view, 1)
        self.stack.addWidget(area)
        self.split.addWidget(self.stack)
        panel_scroll = QScrollArea()
        panel_scroll.setObjectName("pageScroll")
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setFrameShape(QFrame.NoFrame)
        panel_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel_scroll.setWidget(self._booking_panel())
        self.split.addWidget(panel_scroll)
        self.split.setSizes([760, 300])
        self.body.addWidget(self.split, 1)
        self.campuses = []
        self.campus = None
        self.floor = None
        self.area = None
        self.layout_data = None
        self.floor_data = None
        self.booking = None
        self.seat = None
        polish_controls(self)

    def _booking_panel(self):
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(8)
        mine, mine_layout = section("My booking")
        self.booking_facts = FactGrid(1)
        mine_layout.addWidget(self.booking_facts)
        self.action_row = QVBoxLayout()
        self.action_row.setSpacing(6)
        mine_layout.addLayout(self.action_row)
        layout.addWidget(mine)
        chosen, chosen_layout = section("Selected seat")
        self.seat_facts = FactGrid(1)
        chosen_layout.addWidget(self.seat_facts)
        self.book_button = styled_button("Book this seat", "check", "primary")
        self.book_button.clicked.connect(self.book_seat)
        chosen_layout.addWidget(self.book_button)
        self.seat_note = muted_label("", wrap=True)
        chosen_layout.addWidget(self.seat_note)
        layout.addWidget(chosen)
        layout.addStretch(1)
        return host

    # ----- navigation ------------------------------------------------------------

    def clear(self):
        self.booking = None
        self.seat = None
        self.layout_data = None
        self.stack.setCurrentIndex(0)
        self._show_booking()
        self._show_seat()

    def load(self, force=False):
        def done(data, error):
            if error:
                return
            self.campuses = data["campuses"]
            self.rows = self.campuses
            self._build_overview()
            self.meta.setText(updated_text(data.get("fetched_at")))
            if self.area:
                self.open_area(self.area, refresh=True)
            elif self.floor:
                self.open_floor(self.campus, self.floor)
        self.call("library.campuses", {}, done)
        self.load_booking()

    def _crumbs(self):
        while self.crumb_host.count():
            item = self.crumb_host.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        parts = [("Library", self.go_overview)]
        campus = next((item for item in self.campuses if item["code"] == self.campus), None)
        if campus and self.floor:
            floor_name = next((item["name"] for item in campus["floors"] if item["code"] == self.floor), self.floor)
            parts.append((campus["name"], self.go_overview))
            parts.append((floor_name, lambda: self.open_floor(self.campus, self.floor)))
        if self.area and self.floor_data:
            name = next((area["name"] for area in self.floor_data["areas"] if area["code"] == self.area), self.area)
            parts.append((name, None))
        for index, (text, action) in enumerate(parts):
            if index:
                separator = muted_label("›")
                self.crumb_host.addWidget(separator)
            button = QPushButton(text)
            button.setFlat(True)
            button.setEnabled(action is not None and index < len(parts) - 1)
            button.setAccessibleName(f"Breadcrumb {text}")
            if action is not None:
                button.clicked.connect(action)
            self.crumb_host.addWidget(button)
        self.back_button.setEnabled(len(parts) > 1)

    def _build_overview(self):
        while self.overview_layout.count():
            item = self.overview_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget():
                        child.widget().deleteLater()
        for campus in self.campuses:
            head = QLabel(campus["name"] + ("  ·  current reading-room campus" if campus["current"] else ""))
            head.setObjectName("sectionTitle")
            self.overview_layout.addWidget(head)
            grid = QGridLayout()
            grid.setSpacing(8)
            for index, floor in enumerate(campus["floors"]):
                card = QPushButton(f"{floor['name']}\nOpen the floor map")
                card.setObjectName("launcher")
                card.setMinimumHeight(56)
                card.setAccessibleName(f"{campus['name']} {floor['name']}")
                card.clicked.connect(lambda _checked=False, c=campus["code"], f=floor["code"]: self.open_floor(c, f))
                grid.addWidget(card, index // 3, index % 3)
            self.overview_layout.addLayout(grid)
        self.overview_layout.addStretch(1)
        polish_controls(self.overview)
        self._crumbs()

    def go_overview(self):
        self.floor, self.area = None, None
        self.stack.setCurrentIndex(0)
        self._crumbs()

    def back(self):
        if self.area:
            self.open_floor(self.campus, self.floor)
        else:
            self.go_overview()

    def open_floor(self, campus, floor):
        self.campus, self.floor, self.area = campus, floor, None
        self.stack.setCurrentIndex(1)
        self._crumbs()

        def done(data, error):
            if error:
                return
            self.floor_data = data
            hotspots = [(area["code"], (area["hotspot"]["x"], area["hotspot"]["y"], area["hotspot"]["width"],
                                        area["hotspot"]["height"]),
                         "available" if (area.get("available") or 0) > 0 else "blocked",
                         f"{area['name']}\n{self._count(area)}")
                        for area in data["areas"] if area.get("hotspot")]
            self.floor_view.set_plan((data["image"]["width"], data["image"]["height"]), hotspots)
            self._load_layers(self.floor_view, {"base": data["image"]["reference"]})
            self._area_cards(data["areas"])
            switched = data.get("campus") or {}
            note = " · reading-room campus changed and confirmed" if switched.get("switched") else ""
            self.meta.setText(updated_text(data.get("fetched_at")) + note)
            self._crumbs()
        self.call("library.floor", {"campus_code": campus, "floor_code": floor}, done)

    @staticmethod
    def _count(area):
        if area.get("total") is None:
            return "Seat count unknown"
        return f"{area['available']} of {area['total']} seats free"

    def _area_cards(self, areas):
        while self.area_cards.count():
            item = self.area_cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        columns = 2 if self.narrow else 3
        for index, area in enumerate(areas):
            card = QPushButton(f"{area['name']}\n{self._count(area)}")
            card.setObjectName("launcher")
            card.setMinimumHeight(52)
            card.setAccessibleName(f"Area {area['name']}, {self._count(area)}")
            card.clicked.connect(lambda _checked=False, code=area["code"]: self.open_area(code))
            self.area_cards.addWidget(card, index // columns, index % columns)
        polish_controls(self)

    def open_area(self, code, refresh=False, then=None):
        self.area = code
        self.stack.setCurrentIndex(2)
        if not refresh:
            self.seat = None
            self._show_seat()
        self._crumbs()

        def done(data, error):
            if error:
                return
            self.layout_data = data
            hotspots = [(seat["seat_id"], (seat["x"], seat["y"], seat["width"], seat["height"]), seat["status"],
                         seat["seat_id"]) for seat in data["seats"] if "x" in seat]
            self.seat_view.selected = self.seat
            self.seat_view.set_plan((data["image"]["width"], data["image"]["height"]), hotspots)
            self._load_layers(self.seat_view, data["image"]["layers"])
            self._legend(data)
            self.meta.setText(updated_text(data.get("fetched_at")))
            self._show_seat()
            if then:
                then(data)
        self.call("library.layout", {"area_code": code}, done)

    def _legend(self, data):
        counts = {}
        for seat in data["seats"]:
            counts[seat["status"]] = counts.get(seat["status"], 0) + 1
        totals = data.get("counts") or {}
        parts = [f"<span style='color:{state_color(state)}'>■</span> {STATE_LABELS[state]} {counts.get(state, 0)}"
                 for state in ("available", "reserved", "occupied", "away", "blocked", "unknown")
                 if counts.get(state) or state in ("available", "occupied")]
        if totals.get("total") is not None:
            parts.append(f"<b>{totals['available']} of {totals['total']} free</b>")
        self.legend.setText(" &nbsp; ".join(parts))

    def _load_layers(self, view, references):
        loaded = {}
        for name, reference in references.items():
            if not reference:
                continue

            def done(data, error, name=name):
                pixmap = None if error else pixmap_from(data)
                if pixmap is not None:
                    loaded[name] = pixmap
                    view.set_layers(loaded)
            self.side_call("library.image", {"reference": reference}, done)

    # ----- seats and booking (L03-L05) --------------------------------------------------

    def choose_seat(self, seat_id):
        self.seat = seat_id
        self._show_seat()

    def _seat(self):
        if not self.layout_data or not self.seat:
            return None
        return next((seat for seat in self.layout_data["seats"] if seat["seat_id"] == self.seat), None)

    def _show_seat(self):
        seat = self._seat()
        if seat is None:
            self.seat_facts.set_message("No seat selected.")
            self.book_button.setEnabled(False)
            self.book_button.setText("Book this seat")
            self.seat_note.setText("Select a seat on the map.")
            return
        self.seat_facts.set_pairs([("Seat", seat["seat_id"]), ("State", STATE_LABELS.get(seat["status"]))])
        changing = self.booking is not None
        self.book_button.setText("Change to this seat" if changing else "Book this seat")
        mine = changing and self.booking["seat_id"].casefold() == seat["seat_id"].casefold()
        self.book_button.setEnabled(seat["status"] == "available" and not mine)
        self.seat_note.setText("This is your current seat." if mine else
                               "Only available seats can be booked." if seat["status"] != "available" else
                               "Your current booking is kept if the change does not take effect." if changing else
                               "Availability is checked again before booking.")

    def load_booking(self):
        def done(data, error):
            if error:
                return
            self.booking = data["booking"]
            self._show_booking()
            self._show_seat()
        self.side_call("library.bookings", {"force_refresh": True}, done)

    def _show_booking(self):
        while self.action_row.count():
            item = self.action_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        booking = self.booking
        if booking is None:
            self.booking_facts.set_message("No current booking.")
            return
        self.booking_facts.set_pairs([("Seat", booking["seat_id"]), ("Area", booking["area"]),
                                      ("Status", booking["status_text"]), ("Reservation", booking.get("reserve_id"))])
        for action in booking["allowed_actions"]:
            button = styled_button(ACTION_LABELS.get(action, action), "close" if action == "cancel" else "check",
                                   "danger" if action == "cancel" else "")
            button.setAccessibleName(ACTION_LABELS.get(action, action))
            button.clicked.connect(lambda _checked=False, name=action: self.booking_action(name))
            self.action_row.addWidget(button)
        polish_controls(self)

    def book_seat(self):
        seat = self._seat()
        if seat is None:
            return
        area = self.area

        def after_refresh(data):
            fresh = next((item for item in data["seats"] if item["seat_id"] == seat["seat_id"]), None)
            if fresh is None or fresh["status"] != "available":
                self.window.toast("Seat no longer available", f"Seat {seat['seat_id']} changed to "
                                                               f"{STATE_LABELS.get(fresh['status'] if fresh else 'unknown')}"
                                                               ". Choose another seat.", "warn")
                return
            changing = self.booking is not None
            operation = "library.swap" if changing else "library.book"
            text = (f"Change your booking from {self.booking['seat_id']} to {seat['seat_id']}? If the change does not "
                    "take effect, your current seat stays booked." if changing else
                    f"Book seat {seat['seat_id']}?")

            def send():
                def done(result, error):
                    if error:
                        self.window.toast("Seat change not completed" if changing else "Booking not completed",
                                          self.window.error_text(error), "error")
                    else:
                        self.window.toast("Seat changed" if changing else "Seat booked",
                                          self.window.receipt_text(result), "success")
                    self.load_booking()
                    self.open_area(area, refresh=True)
                self.window.request(operation, {"seat_id": seat["seat_id"], "area_code": area, "acknowledged": True},
                                    done)
            self.confirm("Change seat" if changing else "Book seat", text, "Change seat" if changing else "Book",
                         "I want to make this booking change" if changing else "I want to book this seat", send)
        self.open_area(area, refresh=True, then=after_refresh)  # Refresh before booking (L03).

    def booking_action(self, action):
        booking = self.booking
        if booking is None or action not in booking["allowed_actions"]:
            return

        def send():
            def done(result, error):
                if error:
                    self.window.toast(f"{ACTION_LABELS[action]} not completed", self.window.error_text(error), "error")
                else:
                    self.window.toast(ACTION_LABELS[action], self.window.receipt_text(result), "success")
                self.load_booking()
                if self.area:
                    self.open_area(self.area, refresh=True)
            self.window.request("library.action", {"booking_id": booking.get("reserve_id"), "action": action,
                                                   "acknowledged": True}, done)
        self.confirm(ACTION_LABELS[action], f"{ACTION_LABELS[action]} for seat {booking['seat_id']} "
                                            f"({booking['area']})? The booking is read again afterwards.",
                     ACTION_LABELS[action], "I want to do this", send)

    def refresh_theme(self):
        super().refresh_theme()
        for view in (self.floor_view, self.seat_view):
            view.scene().update()
        if self.layout_data:
            self._legend(self.layout_data)

    def set_narrow(self, narrow):
        self.split.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)
        # Compact: the map keeps most of the height; the booking panel scrolls below it.
        self.split.setSizes([300, 160] if narrow else [760, 300])
        for view in (self.floor_view, self.seat_view):
            view.fitted = False
        if self.floor_data:
            self._area_cards(self.floor_data["areas"])
