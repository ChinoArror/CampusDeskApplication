"""Facilities: venue directory, court-by-time matrix with multi-slot booking, and My orders (V01-V05).

The matrix shows available, locked and unavailable stock for one venue and
date. Selection respects the venue's slot limit; Book re-reads availability
in the provider, confirms the exact slots and amount, and returns the server
order. Payment is an explicit handoff: the order's payment page opens only
when the person chooses Pay. Cancel is offered only for orders whose status
allows it and is verified against the refreshed order list.
"""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from .service_pages import FactGrid, ServicePage, cell, data_table, local_time, section, show, updated_text
from .theme import Color, Metrics, polish_controls
from .widgets import make_field, muted_label, styled_button

STATE_TEXT = {"available": "Available", "locked": "Locked", "unavailable": "Booked"}


def blend(color, alpha):
    value = QColor(color)
    value.setAlpha(alpha)
    return value


class FacilitiesPage(ServicePage):
    def error_text(self, error):
        return (super().error_text(error) +
                "\nBooking service hours: 08:40-21:40 (Asia/Shanghai, UTC+08:00).")

    def __init__(self, window):
        super().__init__(window, "facilities", "Facilities",
                         "Book sports and activity venues. Choose a venue and date, select one or more available "
                         "court times within the venue's limit, then confirm. Payment opens only when you choose "
                         "Pay on the order.", scroll=False)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.body.addWidget(self.tabs, 1)
        self.tabs.addTab(self._booking_tab(), "Book a venue")
        self.tabs.addTab(self._orders_tab(), "My orders")
        self.tabs.currentChanged.connect(lambda index: self.load_orders() if index == 1 else None)
        self.venues = []
        self.venue = None
        self.slot_data = None
        self.selected = []
        self.orders = []
        polish_controls(self)

    # ----- layout ----------------------------------------------------------------

    def _booking_tab(self):
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 8, 0, 0)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.venue_search = make_field("Find a venue", "search")
        self.venue_search.setAccessibleName("Find a venue")
        self.venue_search.textChanged.connect(self._filter_venues)
        left_layout.addWidget(self.venue_search)
        self.venue_list = QListWidget()
        self.venue_list.setObjectName("picker")
        self.venue_list.setAccessibleName("Venues")
        self.venue_list.currentItemChanged.connect(lambda item, _old: self.choose_venue(item))
        left_layout.addWidget(self.venue_list, 1)
        self.venue_count = muted_label("")
        left_layout.addWidget(self.venue_count)
        self.split.addWidget(left)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        info, info_layout = section("Venue")
        self.venue_title = info.findChild(QLabel)
        self.venue_facts = FactGrid(2)
        info_layout.addWidget(self.venue_facts)
        right_layout.addWidget(info)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Date"))
        self.date = QComboBox()
        self.date.setAccessibleName("Booking date")
        self.date.setMinimumWidth(140)
        self.date.activated.connect(lambda _index: self.load_slots())
        bar.addWidget(self.date)
        bar.addStretch(1)
        self.legend = QLabel()
        self.legend.setTextFormat(Qt.RichText)
        bar.addWidget(self.legend)
        right_layout.addLayout(bar)
        self.matrix = QTableWidget(0, 0)
        self.matrix.setAccessibleName("Court and time matrix")
        self.matrix.setSelectionMode(QAbstractItemView.NoSelection)
        self.matrix.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.matrix.verticalHeader().setDefaultSectionSize(Metrics.ROW_HEIGHT + 4)
        self.matrix.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.matrix.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.matrix.setShowGrid(True)
        self.matrix.cellClicked.connect(self.toggle_cell)
        self.matrix.cellActivated.connect(self.toggle_cell)
        right_layout.addWidget(self.matrix, 1)
        summary = QHBoxLayout()
        self.selection_text = muted_label("")
        self.selection_text.setAccessibleName("Selected slots")
        summary.addWidget(self.selection_text, 1)
        self.clear_button = styled_button("Clear selection", "close")
        self.clear_button.clicked.connect(self.clear_selection)
        self.book_button = styled_button("Book selected", "check", "primary")
        self.book_button.clicked.connect(self.book)
        summary.addWidget(self.clear_button)
        summary.addWidget(self.book_button)
        right_layout.addLayout(summary)
        self.split.addWidget(right)
        self.split.setSizes([260, 700])
        layout.addWidget(self.split)
        return host

    def _orders_tab(self):
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 8, 0, 0)
        self.order_table = data_table(["Order", "Venue", "Booked times", "Amount", "Status", "Created"], stretch=2)
        self.order_table.setAccessibleName("Venue orders")
        self.order_table.itemSelectionChanged.connect(self.show_order)
        layout.addWidget(self.order_table, 1)
        detail, detail_layout = section("Order details")
        self.order_facts = FactGrid(3)
        detail_layout.addWidget(self.order_facts)
        row = QHBoxLayout()
        self.pay_button = styled_button("Pay", "open_external", "primary",
                                        tooltip="Open this order's payment page in your browser")
        self.pay_button.clicked.connect(self.pay)
        self.cancel_button = styled_button("Cancel order", "close", "danger")
        self.cancel_button.clicked.connect(self.cancel_order)
        row.addWidget(self.pay_button)
        row.addWidget(self.cancel_button)
        row.addStretch(1)
        detail_layout.addLayout(row)
        layout.addWidget(detail)
        self.orders_note = muted_label("")
        layout.addWidget(self.orders_note)
        return host

    # ----- loading ---------------------------------------------------------------

    def clear(self):
        self.venue_list.clear()
        self.matrix.setRowCount(0)
        self.matrix.setColumnCount(0)
        self.order_table.setRowCount(0)
        self.selected = []
        self._sync_selection()

    def load(self, force=False):
        def done(data, error):
            if error:
                return
            current = self.venue["service_id"] if self.venue else None
            self.venues = data["items"]
            self.rows = self.venues
            self._filter_venues()
            self.venue_count.setText(f"{data['total']} venues in the directory")
            self.meta.setText(updated_text(data.get("fetched_at")))
            index = next((row for row in range(self.venue_list.count())
                          if self.venue_list.item(row).data(Qt.UserRole) == current), 0)
            if self.venue_list.count():
                self.venue_list.setCurrentRow(index)
        self.call("facilities.venues", {"limit": 200}, done)
        if self.tabs.currentIndex() == 1:
            self.load_orders()

    def _filter_venues(self):
        query = self.venue_search.text().strip().casefold()
        current = self.venue["service_id"] if self.venue else None
        self.venue_list.blockSignals(True)
        self.venue_list.clear()
        for venue in self.venues:
            if query and query not in f"{venue['name']} {venue.get('address') or ''}".casefold():
                continue
            item = QListWidgetItem(f"{venue['name']}\n{venue.get('address') or 'Address not provided'}")
            item.setData(Qt.UserRole, venue["service_id"])
            self.venue_list.addItem(item)
            if venue["service_id"] == current:
                self.venue_list.setCurrentItem(item)
        self.venue_list.blockSignals(False)

    def choose_venue(self, item):
        if item is None:
            return
        venue = next((venue for venue in self.venues if venue["service_id"] == item.data(Qt.UserRole)), None)
        if venue is None or venue is self.venue:
            return
        self.venue = venue
        self.venue_title.setText(venue["name"])
        self.venue_facts.set_pairs([("Address", venue.get("address")), ("Rules", venue["rules"]),
                                    ("Book ahead", f"{venue['advance_days']} days"),
                                    ("Slots per booking", str(venue["max_slots"]))])
        self.date.clear()
        for value in venue["dates"]:
            self.date.addItem(value, value)
        self.date.setCurrentIndex(min(1, self.date.count() - 1))
        self.load_slots()

    def load_slots(self):
        if not self.venue or not self.date.currentData():
            return
        self.selected = []
        self._sync_selection()

        def done(data, error):
            if error:
                self.matrix.setRowCount(0)
                return
            self.slot_data = data
            self.show_matrix(data)
            note = "" if not data.get("locked_error") else " · locked stock unknown: " + data["locked_error"]
            self.meta.setText(updated_text(data.get("fetched_at")) + note)
        self.call("facilities.slots", {"service_id": self.venue["service_id"], "date": self.date.currentData()}, done)

    def show_matrix(self, data):
        courts, times = data["courts"], data["times"]
        self.matrix.clear()
        self.matrix.setColumnCount(len(courts))
        self.matrix.setRowCount(len(times))
        self.matrix.setHorizontalHeaderLabels(courts)
        self.matrix.setVerticalHeaderLabels(times)
        lookup = {(cell_data["time_slot"], cell_data["area_name"]): cell_data for cell_data in data["cells"]}
        colors = {"available": Color.AVAILABLE, "locked": Color.MUTED, "unavailable": Color.FULL}
        for row, time_slot in enumerate(times):
            for column, court in enumerate(courts):
                entry = lookup.get((time_slot, court))
                if entry is None:
                    item = QTableWidgetItem("—")
                    item.setFlags(Qt.ItemIsEnabled)
                    item.setToolTip("Not offered")
                else:
                    chosen = (entry["area_id"], entry["stock_id"]) in self.selected
                    text = "Selected" if chosen else (f"¥{entry['price']:.2f}" if entry["status"] == "available"
                                                      else STATE_TEXT[entry["status"]])
                    item = QTableWidgetItem(text)
                    item.setData(Qt.UserRole, entry)
                    # The table stylesheet owns cell backgrounds, so state is carried by text, color and weight.
                    item.setForeground(QBrush(QColor(Color.ACCENT if chosen else colors[entry["status"]])))
                    if chosen:
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)
                        item.setText("✓ Selected")
                    item.setToolTip(f"{court}, {time_slot}: {STATE_TEXT[entry['status']]}, ¥{entry['price']:.2f}")
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable if entry["status"] == "available"
                                  else Qt.ItemIsEnabled)
                item.setTextAlignment(Qt.AlignCenter)
                self.matrix.setItem(row, column, item)
        self.legend.setText(
            f"<span style='color:{Color.AVAILABLE}'>■</span> Available &nbsp; "
            f"<span style='color:{Color.MUTED}'>■</span> Locked &nbsp; "
            f"<span style='color:{Color.FULL}'>■</span> Booked &nbsp; "
            f"<span style='color:{Color.ACCENT}'>■</span> Selected")

    def toggle_cell(self, row, column):
        item = self.matrix.item(row, column)
        entry = item.data(Qt.UserRole) if item else None
        if not entry or entry["status"] != "available":
            return
        key = (entry["area_id"], entry["stock_id"])
        if key in self.selected:
            self.selected.remove(key)
        elif len(self.selected) >= self.slot_data["max_slots"]:
            self.window.toast("Slot limit reached", f"This venue allows up to {self.slot_data['max_slots']} "
                                                    f"slot{'s' if self.slot_data['max_slots'] != 1 else ''} per "
                                                    "booking.", "warn")
            return
        else:
            self.selected.append(key)
        self.show_matrix(self.slot_data)
        self._sync_selection()

    def clear_selection(self):
        self.selected = []
        if self.slot_data:
            self.show_matrix(self.slot_data)
        self._sync_selection()

    def _chosen_cells(self):
        if not self.slot_data:
            return []
        lookup = {(entry["area_id"], entry["stock_id"]): entry for entry in self.slot_data["cells"]}
        return [lookup[key] for key in self.selected if key in lookup]

    def _sync_selection(self):
        cells = self._chosen_cells()
        limit = self.slot_data["max_slots"] if self.slot_data else 0
        if cells:
            amount = sum(entry["price"] for entry in cells)
            self.selection_text.setText(f"{len(cells)} of {limit} slot{'s' if limit != 1 else ''} selected · "
                                        f"¥{amount:.2f}")
        else:
            self.selection_text.setText(f"Select available cells (up to {limit})." if limit else "")
        self.book_button.setEnabled(bool(cells))
        self.clear_button.setEnabled(bool(cells))

    # ----- booking (V02, V03, V05) ---------------------------------------------------

    def book(self):
        cells = self._chosen_cells()
        if not cells or not self.venue:
            return
        lines = "\n".join(f"• {entry['area_name']}, {entry['time_slot']} — ¥{entry['price']:.2f}"
                          for entry in cells)
        amount = sum(entry["price"] for entry in cells)
        self.confirm("Book venue", f"{self.venue['name']} on {self.date.currentData()}:\n{lines}\n\nTotal "
                                   f"¥{amount:.2f}. Availability is checked again before the booking is sent; "
                                   "the venue's verification step runs automatically.",
                     "Book", "I want to book these slots", self._send_booking)

    def _send_booking(self):
        params = {"service_id": self.venue["service_id"], "date": self.date.currentData(),
                  "selections": [{"area_id": area, "stock_id": stock} for area, stock in self.selected],
                  "acknowledged": True}
        self.action_running = True
        self.book_button.setEnabled(False)

        def done(data, error):
            self.action_running = False
            if error:
                self.window.toast("Booking not completed", self.window.error_text(error), "error")
                self.load_slots()
                return
            actions = [("Pay", lambda link=data["link"]: self.open_link(link, "payment"))] if data.get("link") else []
            self.window.toast("Booking created", self.window.receipt_text(data), "success", actions=actions,
                              timeout_ms=12000 if actions else None)
            self.selected = []
            self.load_slots()
            self.load_orders()
        self.window.request("facilities.book", params, done)

    # ----- orders (V04) ----------------------------------------------------------------

    def load_orders(self):
        def done(data, error):
            if error:
                self.orders_note.setText("Orders could not be loaded.")
                return
            self.orders = data["items"]
            self.order_table.setRowCount(len(self.orders))
            for index, order in enumerate(self.orders):
                times = "; ".join(f"{item['date']} {item['time_slot']} {item['area']}" for item in order["items"])
                tone = {"Booked": "positive", "Cancelled": "muted", "Awaiting payment": "caution"}.get(
                    order["status"], "")
                values = [cell(order["order_id"]), cell(show(order.get("venue"))), cell(times or "—",
                                                                                         tooltip=times),
                          cell(f"¥{order['amount']:.2f}", "", Qt.AlignRight), cell(order["status"], tone),
                          cell(local_time(order.get("created_at")))]
                for column, value in enumerate(values):
                    self.order_table.setItem(index, column, value)
            self.orders_note.setText(f"{data['total']} order{'s' if data['total'] != 1 else ''}. "
                                     "Pay and Cancel follow what each order's status allows.")
            if self.orders:
                self.order_table.selectRow(0)
            self.show_order()
        self.side_call("facilities.orders", {"limit": 200}, done)

    def selected_order(self):
        rows = self.order_table.selectionModel().selectedRows() if self.order_table.selectionModel() else []
        return self.orders[rows[0].row()] if rows and rows[0].row() < len(self.orders) else None

    def show_order(self):
        order = self.selected_order()
        if order is None:
            self.order_facts.set_message("Select an order to see its booked times and actions.")
            self.pay_button.setEnabled(False)
            self.cancel_button.setEnabled(False)
            return
        self.order_facts.set_pairs([
            ("Order", order["order_id"]), ("Status", order["status"]), ("Amount", f"¥{order['amount']:.2f}"),
            ("Venue", order.get("venue")), ("Created", local_time(order.get("created_at"))),
            ("Booked times", "\n".join(f"{item['date']} {item['time_slot']} · {item['area']} · "
                                       f"¥{item['price']:.2f}" for item in order["items"]))])
        self.pay_button.setEnabled("pay" in order["allowed_actions"] and bool(order.get("pay_link")))
        self.cancel_button.setEnabled("cancel" in order["allowed_actions"])
        polish_controls(self)

    def pay(self):
        order = self.selected_order()
        if order and order.get("pay_link"):
            self.open_link(order["pay_link"], "payment")

    def cancel_order(self):
        order = self.selected_order()
        if order is None or "cancel" not in order["allowed_actions"]:
            return

        def send():
            def done(data, error):
                if error:
                    self.window.toast("Cancellation not confirmed", self.window.error_text(error), "error")
                else:
                    self.window.toast("Order cancelled", self.window.receipt_text(data), "success")
                self.load_orders()
                self.load_slots()
            self.window.request("facilities.order_cancel", {"order_id": order["order_id"], "acknowledged": True}, done)
        self.confirm("Cancel order", f"Cancel order {order['order_id']} at {show(order.get('venue'))}? The result is "
                                     "checked against the refreshed order list.", "Cancel order",
                     "I want to cancel this order", send)

    def refresh_theme(self):
        super().refresh_theme()
        if self.slot_data:
            self.show_matrix(self.slot_data)

    def focus_search(self):
        self.venue_search.setFocus()

    def set_narrow(self, narrow):
        self.split.setOrientation(Qt.Vertical if narrow else Qt.Horizontal)
        self.order_table.setColumnHidden(5, narrow)
