"""Fixture adapter: synthetic student-service clients for the offline composition.

Each class has the production client's method names and returns the
production dataclasses (`StudentProfile`, `CardInfo`, `CardTransaction`,
`VenueInfo`, `AreaSlot`, `OrderInfo`, `SeatInfo`, `AreaStats`, `MyBooking`,
`BookResult`, `FitnessYear`, `FitnessScore`, `Notification`). The values come
from `fixtures/student_services.json` (independently generated English
values). Where that file is smaller than the scenario the handoff asks for,
the adapter extends it deterministically and says so in `PROVENANCE`:

- measured: field names and types observed for successful owner reads
  (`fixtures/real_shape_status.json`);
- inferred: structure taken from the checked-in client models;
- synthetic: every value, plus the extra records listed in PROVENANCE.

Images (portrait placeholder, floor plans, seat layers) are drawn here with
Pillow; no original images are used. Nothing here performs network access.
"""

from __future__ import annotations

import io
import json
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.venues.venue import AreaSlot, OrderDetail, OrderInfo, VenueInfo
from card.campus_card import CardInfo, CardTransaction
from fitness.score import FitnessItem, FitnessScore, FitnessYear
from hello.profile import StudentProfile
from library.seats import AreaStats, BookResult, MyBooking, SeatInfo
from notification.notification import Notification

ROOT = Path(__file__).resolve().parent / "fixtures"
PROVENANCE = {
    "measured": "Field names and scalar types of successful owner reads: profile, library booking (empty), venue "
                "directory (23 entries), fitness years (5), library layout, rooms dictionaries, venue orders (empty).",
    "inferred": "Card, wallet and fitness report structures follow the checked-in client models because those owner "
                "reads failed; their live shapes are unconfirmed.",
    "synthetic": "All values. Extensions: wallet records generated up to the declared server total (143); 23 venues "
                 "to match the observed directory size; extra library areas, rooms, buildings, notice sources and "
                 "fitness years; measured values and units for fitness items (not provided by the production client).",
}


def load_fixtures() -> dict[str, Any]:
    return json.loads((ROOT / "student_services.json").read_text(encoding="utf-8"))


def png(width: int, height: int, draw) -> bytes:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (width, height), (247, 246, 242))
    draw(ImageDraw.Draw(image))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class InjectedFailure(RuntimeError):
    """A synthetic service failure used by the scenarios."""


class Scenario:
    """Mutable scenario switches shared by the synthetic clients (tests flip these)."""

    def __init__(self):
        self.failures: dict[str, list[str]] = {}
        self.calls: list[tuple[str, Any]] = []
        self.photo_available = True
        self.lock = threading.Lock()

    def fail(self, name: str, message: str = "Synthetic service failure", times: int = 1) -> None:
        self.failures.setdefault(name, []).extend([message] * times)

    def check(self, name: str, detail: Any = None) -> None:
        with self.lock:
            self.calls.append((name, detail))
            queue = self.failures.get(name)
            if queue:
                raise InjectedFailure(queue.pop(0))


# ----- profile -----------------------------------------------------------------

class SyntheticProfile:
    def __init__(self, data, scenario):
        self.data, self.scenario = data, scenario

    def get_profile(self) -> StudentProfile:
        self.scenario.check("profile")
        return StudentProfile(**self.data)


# ----- campus card -------------------------------------------------------------

class SyntheticCard:
    """`CampusCard` stand-in: 143 transactions, newest first, server-paged like the real endpoint."""

    def __init__(self, card, wallet, scenario, anchor: date):
        self.card, self.scenario = card, scenario
        base = wallet["transactions"]
        total = int(wallet["total"])
        records = []
        newest = datetime.combine(anchor, datetime.min.time()).replace(hour=12, minute=30)
        for index in range(total):
            template = base[index % len(base)]
            extended = index >= len(base)
            amount = int(template["amount_cents"]) - (index % 7 if extended else 0)
            # Balance-after values are the fixture's own; generated records continue its pattern.
            balance = int(template["balance_cents"]) - (index // len(base)) * len(base)
            records.append(CardTransaction(
                time=(newest - timedelta(hours=12 * index)).strftime("%Y-%m-%d %H:%M:%S"), amount_cents=amount,
                merchant=template["merchant"], balance_cents=balance, type_name=template["type_name"],
                description=template["description"]))
        self.records = records

    def get_card_info(self) -> CardInfo:
        self.scenario.check("card")
        return CardInfo(**{key: self.card[key] for key in (
            "name", "student_no", "account", "balance_cents", "pending_amount_cents", "lost", "frozen",
            "expire_date", "card_type")})

    def _range(self, time_from, time_to):
        start = (time_from or date.min).isoformat()
        end = (time_to or date.max).isoformat()
        return [record for record in self.records if start <= record.time[:10] <= end]

    def get_transactions(self, time_from=None, time_to=None, page=1, page_size=30):
        self.scenario.check("wallet", page)
        rows = self._range(time_from, time_to)
        return len(rows), rows[(page - 1) * page_size:page * page_size]

    def get_all_transactions(self, time_from=None, time_to=None, page_size=80):
        rows, page = [], 1
        while True:
            total, batch = self.get_transactions(time_from, time_to, page, page_size)
            rows.extend(batch)
            if not batch or len(rows) >= total:
                return total, rows
            page += 1


# ----- facilities --------------------------------------------------------------

VENUE_NAMES = ("North Badminton Hall", "Riverside Tennis Courts", "West Gymnasium", "Aquatic Center Lanes",
               "East Table Tennis Room", "South Basketball Courts", "Campus Squash Room", "Lakeside Volleyball",
               "Fitness Studio A", "Fitness Studio B", "Dance Rehearsal Room", "Indoor Track", "Climbing Wall",
               "Martial Arts Hall", "Yoga Studio", "Rowing Ergometer Room", "Futsal Court", "Archery Range",
               "Chess and Go Room", "Outdoor Fitness Park", "Multipurpose Hall", "Graduate Sports Room")
TIMES = ("08:00-09:00", "10:00-11:00", "14:00-15:00", "16:00-17:00", "18:00-19:00", "19:00-20:00", "20:00-21:00")


class SyntheticVenue:
    def __init__(self, data, scenario):
        self.scenario = scenario
        first = data["venues"][0]
        self.venues = [VenueInfo(first["service_id"], first["name"], first["address"], category="G",
                                 advanceday=7, advancenum=2)]
        self.venues[0].rules = first["rules"]
        for index, name in enumerate(VENUE_NAMES, 1):
            self.venues.append(VenueInfo(101 + index, name, f"{index + 20} University Lane", category="X",
                                         advanceday=3 + index % 5, advancenum=1 + index % 3))
        self.template = data["slots"]
        self.orders = []
        for order in data["orders"]:
            details = [OrderDetail(item["date"], item["time"], item["area"], order["amount"] / len(order["details"]),
                                   str(first["service_id"]), first["name"]) for item in order["details"]]
            self.orders.append(OrderInfo(order["orderid"], 0, "2026-11-11 13:00:00", order["amount"], details))
        self.booked: set[tuple[int, int]] = set()
        self.stock_index: dict[int, tuple[str, str, str]] = {}
        self.sequence = 1
        self.race: set[tuple[int, int]] = set()  # Slots another user takes between read and booking (V05).

    def get_venues(self):
        self.scenario.check("venues")
        return list(self.venues)  # The production client reads every page of 8.

    def _slots(self, service_id, day, locked):
        """Stock IDs encode the day, like the real stock records, so a booking knows its date."""
        courts = [(item["area_id"], item["area_name"]) for item in self.template]
        ordinal = date.fromisoformat(day).toordinal() % 10000 if day else 0
        rows = []
        for time_index, time_slot in enumerate(TIMES):
            for court_index, (area_id, area_name) in enumerate(courts):
                stock_id = ordinal * 100 + time_index * 10 + court_index + 1
                self.stock_index[stock_id] = (day, time_slot, area_name)
                is_locked = (court_index + time_index) % 5 == 2 or (time_slot == "18:00-19:00" and area_id == 3)
                taken = (service_id, stock_id) in self.booked or (court_index * 3 + time_index) % 7 == 0
                if locked != is_locked:
                    continue
                rows.append(AreaSlot(area_id, area_name, stock_id, time_slot, 15.5, day,
                                     status=0 if locked or taken else 1, using_num=1 if taken else 0, all_count=1))
        return rows

    def get_available_slots(self, service_id, date_str):
        self.scenario.check("slots", service_id)
        return self._slots(service_id, date_str, False)

    def get_locked_slots(self, service_id, date_str):
        self.scenario.check("locked", service_id)
        return self._slots(service_id, date_str, True)

    def book(self, service_id, selections, yzm):
        self.scenario.check("book", selections)
        if any((area, stock) in self.race for area, stock in selections):
            return {"result": "0", "message": "The selected slot has just been booked by someone else."}
        self.sequence += 1
        order_id = f"ORDER-SYN-{self.sequence:02d}"
        venue = next(venue for venue in self.venues if venue.id == service_id)
        details = []
        for area, stock in selections:
            day, time_slot, area_name = self.stock_index.get(stock, ("", "", str(area)))
            self.booked.add((service_id, stock))
            details.append(OrderDetail(day, time_slot, area_name, 15.5, str(service_id), venue.name))
        price = round(15.5 * len(selections), 2)
        self.orders.insert(0, OrderInfo(order_id, 0, "2026-11-11 14:00:00", price, details))
        return {"result": "1", "message": "Booking created", "object": {"orderid": order_id, "price": price}}

    def get_orders(self):
        self.scenario.check("orders")
        return list(self.orders)

    def cancel_order(self, orderid):
        self.scenario.check("cancel", orderid)
        for index, order in enumerate(self.orders):
            if order.orderid == orderid:
                self.orders[index] = OrderInfo(order.orderid, 2, order.createdate, order.price, order.details)
                return {"result": "1", "message": "Order cancelled"}
        return {"result": "0", "message": "Order not found"}


# ----- library -----------------------------------------------------------------

STATUS_CODES = {"available": 2, "reserved": 0, "occupied": 1, "away": 3, "blocked": -1}
LAYER_COLORS = {"base": None, "book": (232, 168, 56), "inside": (196, 72, 64), "leave": (74, 128, 196),
                "blanket": (150, 150, 150)}


class SyntheticLibrary:
    """`Library` stand-in with the legacy layout model: seat rectangles in base-image pixels plus status codes."""

    def __init__(self, data, scenario):
        self.scenario = scenario
        self.campuses = {"central": "Central Campus", "river": "River Campus"}
        self.floors = {"central": ["central2floor", "central3floor"], "river": ["river1floor"]}
        self.current = "central"
        layout = data["layout"]
        fixture_seats = {seat["seat_id"]: seat for seat in layout["seats"]}
        self.areas = {
            "central2floor": {"A-W": "West Reading Room", "A-E": "East Reading Room", "A-G": "Group Study Area"},
            "central3floor": {"B-1": "Quiet Study Hall", "B-2": "Periodicals Room"},
            "river1floor": {"R-1": "River Reading Room"},
        }
        self.layouts: dict[str, dict[str, Any]] = {"A-W": {
            "size": (layout["image_width"], layout["image_height"]),
            "seats": {seat_id: (seat["x"], seat["y"], seat["width"], seat["height"],
                                STATUS_CODES.get(seat["status"], 2)) for seat_id, seat in fixture_seats.items()}}}
        for floor, areas in self.areas.items():
            for index, code in enumerate(areas):
                if code in self.layouts:
                    continue
                seats = {}
                for row in range(3 + index % 2):
                    for column in range(6):
                        number = row * 6 + column + 1
                        status = (2, 2, 1, 0, 2, 3, -1, 2, 1)[(number + index) % 9]
                        seats[f"{code[0]}{number:03d}"] = (120 + column * 100, 60 + row * 110, 56, 56, status)
                self.layouts[code] = {"size": (800, 420), "seats": seats}
        booking = data["booking"]
        self.booking: dict[str, Any] | None = {"seat": booking["seat_id"], "area": "A-W",
                                               "status": booking["status_text"], "ri": booking["reserve_id"],
                                               "actions": list(booking["allowed_actions"])}
        self.swap_fail: set[str] = set()

    # Read endpoints ---------------------------------------------------------------

    def get_current_campus(self):
        self.scenario.check("library_campus")
        return self.current

    def switch_campus(self, campus):
        self.scenario.check("library_switch", campus)
        if campus not in self.campuses:
            return False
        self.current = campus
        return True

    def get_area_names(self, floor_code):
        self.scenario.check("library_areas", floor_code)
        return dict(self.areas.get(floor_code, {}))

    def _effective(self, area):
        seats = {seat_id: list(value) for seat_id, value in self.layouts[area]["seats"].items()}
        if self.booking and self.booking["area"] == area and self.booking["seat"] in seats:
            code = {"Reserved": 0, "Checked in": 1, "Away": 3}.get(self.booking["status"], 0)
            seats[self.booking["seat"]][4] = code
        return seats

    def get_seats(self, area_code):
        self.scenario.check("library_seats", area_code)
        seats = self._effective(area_code)
        stats = {}
        for floor_areas in self.areas.values():
            for code in floor_areas:
                values = self._effective(code).values()
                stats[code] = AreaStats(available=sum(value[4] == 2 for value in values), total=len(values))
        return [SeatInfo(seat_id, value[4] == 2) for seat_id, value in sorted(seats.items())], stats

    def get_seat_layout(self, code):
        self.scenario.check("library_layout", code)
        if code in self.areas:  # A floor: area hotspots on the floor overview.
            positions = {}
            for index, area in enumerate(self.areas[code]):
                positions[area] = (60 + index * 250, 80, 220, 260)
            return positions, {}
        seats = self._effective(code)
        positions = {seat_id: tuple(float(part) for part in value[:4]) for seat_id, value in seats.items()}
        positions["cancel"] = (10.0, 10.0, 60.0, 30.0)  # The legacy back hotspot, ignored by the adapter.
        status = {seat_id: value[4] for seat_id, value in seats.items()}
        status["cancel"] = -2
        return positions, status

    def floor_image(self, floor):
        areas = self.areas.get(floor, {})

        def draw(canvas):
            canvas.rectangle((20, 20, 860, 420), outline=(120, 120, 120), width=3)
            for index, (code, _name) in enumerate(areas.items()):
                left = 60 + index * 250
                canvas.rectangle((left, 80, left + 220, 340), fill=(226, 232, 226), outline=(90, 110, 96), width=2)
                canvas.text((left + 12, 92), code, fill=(40, 60, 48))
            canvas.text((40, 380), floor, fill=(110, 110, 110))
        return png(880, 440, draw)

    def area_image(self, area, layer):
        width, height = self.layouts[area]["size"]
        color = LAYER_COLORS.get(layer)
        seats = self.layouts[area]["seats"]

        def draw(canvas):
            canvas.rectangle((10, 10, width - 10, height - 10), outline=(130, 130, 130), width=2)
            canvas.rectangle((width - 120, height - 60, width - 20, height - 20), outline=(130, 130, 130))
            for seat_id, (x, y, w, h, _status) in seats.items():
                fill = color or (255, 255, 255)
                canvas.rounded_rectangle((x, y, x + w, y + h), radius=6, fill=fill, outline=(90, 90, 90), width=2)
                canvas.text((x + 6, y + h / 2 - 6), seat_id, fill=(30, 30, 30) if not color else (255, 255, 255))
        return png(width, height, draw)

    def get_floor_image(self, code):
        self.scenario.check("library_image", code)
        return self.floor_image(code)

    def get_floor_images(self, area_code):
        self.scenario.check("library_image", area_code)
        return {name: self.area_image(area_code, name) for name in ("base", "book", "inside", "leave", "blanket")}

    # Booking ----------------------------------------------------------------------

    def _actions(self):
        if not self.booking:
            return {}
        params = {"check_in": "firstruguan", "cancel": "cancel", "leave": "midleave", "return": "midreturn"}
        return {name: f"https://library.example.invalid/my/?{params[name]}=1&ri={self.booking['ri']}"
                for name in self.booking["actions"]}

    def get_my_booking(self):
        self.scenario.check("library_booking")
        if not self.booking:
            return None
        name = next((areas[self.booking["area"]] for areas in self.areas.values() if self.booking["area"] in areas),
                    self.booking["area"])
        return MyBooking(self.booking["seat"], name, self.booking["status"], self._actions())

    def _area_of(self, seat_id):
        return next((area for area, layout in self.layouts.items() if seat_id in layout["seats"]), None)

    def book_seat(self, seat_id, area_code):
        self.scenario.check("library_book", seat_id)
        value = self._effective(area_code).get(seat_id)
        if value is None or value[4] != 2:
            return BookResult(False, "This seat is no longer available.")
        self.booking = {"seat": seat_id, "area": area_code, "status": "Reserved", "ri": "BOOK-SYN-02",
                        "actions": ["check_in", "cancel"]}
        return BookResult(True, f"Seat {seat_id} booked", booking=self.get_my_booking())

    def _swap_seat(self, seat_id, area_code):
        self.scenario.check("library_swap", seat_id)
        value = self._effective(area_code).get(seat_id)
        if seat_id in self.swap_fail or value is None or value[4] != 2:
            return BookResult(False, "The seat change did not take effect.")
        self.booking.update(seat=seat_id, area=area_code, status="Reserved", actions=["check_in", "cancel"])
        return BookResult(True, f"Changed to seat {seat_id}")

    def execute_action(self, url):
        self.scenario.check("library_action", url)
        if not self.booking:
            return BookResult(False, "No booking")
        if "cancel=1" in url:
            self.booking = None
            return BookResult(True, "Booking cancelled")
        transitions = {"firstruguan=1": ("Checked in", ["leave", "cancel"]), "midleave=1": ("Away", ["return", "cancel"]),
                       "midreturn=1": ("Checked in", ["leave", "cancel"])}
        for marker, (status, actions) in transitions.items():
            if marker in url:
                self.booking.update(status=status, actions=actions)
                return BookResult(True, "Action submitted")
        return BookResult(False, "Unknown action")


# ----- rooms -------------------------------------------------------------------

class SyntheticRooms:
    """`EmptyRoom` stand-in: free-room lists per period range, with an injected partial failure."""

    def __init__(self, data, scenario):
        self.scenario = scenario
        self.campuses = {item["name"]: item["code"] for item in data["campuses"]}
        self.campuses["River Campus"] = "C2"
        self.buildings = {item["name"]: item["code"] for item in data["buildings"]}
        self.buildings["River Hall"] = "B3"
        self.mapping = {"Central Campus": ["Science Hall", "Main Building C"], "River Campus": ["River Hall"]}
        self.rooms = {code: [] for code in self.buildings.values()}
        names = {code: name for name, code in self.buildings.items()}
        campus_names = {code: name for name, code in self.campuses.items()}
        for row in data["rows"]:
            self.rooms[row["building_code"]].append(dict(row, building=names[row["building_code"]],
                                                         campus=campus_names[row["campus_code"]]))
        for index in range(6):
            periods = {str(period): "occupied" if (period + index) % 4 == 0 else "free" for period in range(1, 12)}
            self.rooms["B2"].append({"name": f"Main C{201 + index}", "capacity": 40 + index * 8,
                                     "exam_capacity": 20 + index * 4, "building": "Main Building C",
                                     "campus": "Central Campus", "periods": periods})
        for index in range(3):
            periods = {str(period): "occupied" if period % (3 + index) == 0 else "free" for period in range(1, 12)}
            self.rooms["B3"].append({"name": f"River {101 + index}", "capacity": 60, "exam_capacity": 30,
                                     "building": "River Hall", "campus": "River Campus", "periods": periods})
        self.unavailable: set[tuple[str, int]] = {("B2", period) for period in (9, 10, 11)}

    def getCampusCode(self):  # noqa: N802 - production method name
        self.scenario.check("room_campuses")
        return dict(self.campuses)

    def getBuildingCode(self):  # noqa: N802
        self.scenario.check("room_buildings")
        return dict(self.buildings)

    def getEmptyRoom(self, campusCode, buildingCode, date, startTime, endTime):  # noqa: N802,N803
        self.scenario.check("room_query", (buildingCode, startTime, endTime))
        for period in range(int(startTime), int(endTime) + 1):
            if (buildingCode, period) in self.unavailable:
                raise InjectedFailure("The room service did not answer for this building and period.")
        result = []
        for building, rooms in self.rooms.items():
            if buildingCode and building != buildingCode:
                continue
            for room in rooms:
                if all(room["periods"].get(str(period)) == "free" for period in range(int(startTime),
                                                                                       int(endTime) + 1)):
                    result.append({"name": room["name"], "buildingName": room["building"], "type": "Classroom",
                                   "capacity": room["capacity"], "exam_capacity": room["exam_capacity"],
                                   "campusName": room["campus"]})
        return result


# ----- fitness -----------------------------------------------------------------

@dataclass
class FixtureFitnessItem(FitnessItem):
    """Presentation fields from the anonymized fixture; the production client has no value or unit."""

    value: str = ""
    unit: str = ""


class SyntheticFitness:
    def __init__(self, data, scenario):
        self.scenario = scenario
        self.years = [FitnessYear(item["year_num"], item["name"], True) for item in data["years"]]
        self.years += [FitnessYear("Y25", "2025–2026", False), FitnessYear("Y24", "2024–2025", False)]
        self.report = data["report"]

    def get_years(self):
        self.scenario.check("fitness_years")
        return list(self.years)

    def get_score(self, year_num):
        self.scenario.check("fitness_report", year_num)
        by_key = {item["key"]: item for item in self.report["items"]}
        extra = {"bmi": ("21.4", "kg/m²", "100", "Excellent"), "sit_and_reach": ("14.2", "cm", "76", "Pass"),
                 "pull_and_sit": ("38", "count", "62.5", "Pass"), "50m": ("7.9", "s", "80.5", "Good")}
        items = []
        for key, name in (("bmi", "Height and weight"), ("vc", "Vital capacity"), ("jump", "Standing long jump"),
                          ("sit_and_reach", "Sit and reach"), ("pull_and_sit", "Pull-ups or sit-ups"),
                          ("50m", "50 m sprint"), ("run", "Distance run")):
            source = by_key.get(key) or by_key.get({"vc": "vital"}.get(key, key))
            if source:
                score = "" if source["score"] is None else f"{source['score']:g}"
                value = "" if source["value"] is None else str(source["value"])
                items.append(FixtureFitnessItem(key, source["name"], score, source["grade"], "", value,
                                                source["unit"]))
            else:
                value, unit, score, grade = extra[key]
                items.append(FixtureFitnessItem(key, name, score, grade, "", value, unit))
        if year_num != self.years[0].year_num:
            items = [FixtureFitnessItem(item.key, item.name, "", "Not tested", "", "", item.unit) for item in items]
            return FitnessScore("SYN-1042", "Alex Morgan", "", "", "Annual", "Not published", "Female", "2026", items)
        return FitnessScore("SYN-1042", "Alex Morgan", f"{self.report['total_score']:g}", self.report["grade"],
                            "Annual", "Published", "Female", "2026", items)


# ----- notices -----------------------------------------------------------------

@dataclass(frozen=True)
class FixtureSource:
    id: str
    display_name: str
    default_on: bool


class FixtureRegistry:
    def __init__(self, sources):
        self._sources = sources

    def sources(self, *, include_unverified=True):
        return tuple(self._sources)

    def defaults(self):
        return tuple(source.id for source in self._sources if source.default_on)

    def get(self, source_id):
        return next((source for source in self._sources if source.id == source_id), None)


class SyntheticNotices:
    def __init__(self, data, scenario, anchor: date):
        self.scenario = scenario
        sources = [FixtureSource(item["id"], item["name"], item["enabled"]) for item in data["sources"]]
        sources.append(FixtureSource("careers", "Career Center", True))
        self.registry = FixtureRegistry(sources)
        self.items: dict[str, list[Notification]] = {"academic": [], "library": [], "careers": []}
        for index, item in enumerate(data["items"]):
            self.items[item["source"]].append(Notification(
                item["title"], item["link"], item["source"], item["summary"], ["Service"],
                anchor - timedelta(days=index)))
        for index in range(3):
            self.items["library"].append(Notification(
                f"Library opening hours update {index + 1}", f"https://example.invalid/library/{index + 1}", "library",
                "Extended evening hours during the examination period.", ["Library"], anchor - timedelta(days=index * 2)))
            self.items["careers"].append(Notification(
                f"Career fair session {index + 1}", f"https://example.invalid/careers/{index + 1}", "careers",
                "Employer presentations and registration details.", ["Careers"], anchor - timedelta(days=index + 1)))

    def get(self, source_id):
        self.scenario.check("notices", source_id)
        self.scenario.check(f"notices:{source_id}")
        return list(self.items.get(source_id, []))


# ----- composition -------------------------------------------------------------

class SyntheticServiceClients:
    """The fixture counterpart of `student_services.LiveServiceClients`."""

    def __init__(self, data: dict[str, Any] | None = None, anchor: date | None = None):
        data = data or load_fixtures()
        self.data = data
        self.anchor = anchor or (date.today() - timedelta(days=1))
        self.scenario = Scenario()
        self._profile = SyntheticProfile(data["profile"], self.scenario)
        self._card = SyntheticCard(data["card"], data["wallet"], self.scenario, self.anchor)
        self._venue = SyntheticVenue(data["facilities"], self.scenario)
        self._library = SyntheticLibrary(data["library"], self.scenario)
        self._rooms = SyntheticRooms(data["rooms"], self.scenario)
        self._fitness = SyntheticFitness(data["fitness"], self.scenario)
        self._notices = SyntheticNotices(data["notices"], self.scenario, self.anchor)

    def profile(self):
        return self._profile

    def card(self):
        return self._card

    def venue(self):
        return self._venue

    def pay_url(self, order_id):
        return f"https://pay.example.invalid/show?id={order_id}"

    def book_venue(self, service_id, selections, captcha=None):
        self.scenario.check("captcha")
        return self._venue.book(service_id, selections, captcha or "fixture-proof")

    def library(self):
        return self._library

    def library_floors(self):
        return dict(self._library.floors)

    def campus_label(self, code):
        return self._library.campuses.get(code, code)

    def rooms(self):
        return self._rooms

    def campus_buildings(self):
        return dict(self._rooms.mapping)

    def fitness(self):
        return self._fitness

    def notice_registry(self):
        return self._notices.registry

    def notices(self, source_id):
        return self._notices.get(source_id)

    def fetch_image(self, kind, locator):
        if kind == "photo":
            self.scenario.check("photo")
            if not self.scenario.photo_available:
                return None
            return avatar_placeholder(self.data["profile"]["name"])
        if kind == "library-floor":
            return self._library.get_floor_image(locator)
        area, layer = locator
        return self._library.area_image(area, layer)

    def image_size(self, kind, locator):
        if kind == "library-floor":
            return 880, 440
        area = locator[0]
        return self._library.layouts[area]["size"]


def avatar_placeholder(name: str) -> bytes:
    """A generated initials badge; never a portrait."""
    initials = "".join(part[0] for part in name.split()[:2]).upper() or "?"

    def draw(canvas):
        canvas.rectangle((0, 0, 240, 300), fill=(214, 226, 218))
        canvas.ellipse((50, 60, 190, 200), fill=(46, 107, 82))
        canvas.text((104, 122), initials, fill=(255, 255, 255))
        canvas.text((62, 250), "Synthetic placeholder", fill=(80, 90, 84))
    return png(240, 300, draw)


def seed_activity(log, account_key: str, data: dict[str, Any] | None = None) -> int:
    """Load the 123 anonymized activity records for the fixture account (A03, A04 scenarios)."""
    data = data or load_fixtures()
    feature_map = {"workflow": "workflow", "library": "library", "wallet": "wallet", "rooms": "rooms",
                   "fitness": "fitness", "watch": "watch"}
    records = []
    for index, item in enumerate(data["activity"]["items"]):
        started = datetime.fromisoformat(item["started_at"].replace("Z", "+00:00"))
        started = started.replace(hour=5 + index // 60, minute=index % 60) - timedelta(days=1)
        records.append({"record_id": item["record_id"], "feature_id": feature_map.get(item["feature_id"], "tools"),
                    "operation": item["operation"], "account_key": account_key,
                    "target_id": item["record_id"], "target_label": item["target_label"],
                    "started": started.timestamp(), "finished": started.timestamp() + item["duration_ms"] / 1000,
                    "status": item["status"], "duration_ms": item["duration_ms"],
                    "business_code": item["business_code"], "message": item["message"],
                        "transport_status": "ok" if item["status"] == "Completed" else "error"})
    log.append_many(records)
    return len(records)


def live_page_rows() -> dict[str, list[dict[str, Any]]]:
    """Synthetic rows for the 1.0 views of the live-only pages, so the offline app can open them (X06)."""
    data = load_fixtures()
    card = data["card"]
    return {
        "card": [{"id": "campus-card", "name": card["name"], "balance": card["balance_cents"] / 100,
                  "pending_amount": card["pending_amount_cents"] / 100, "expiry": card["expire_date"],
                  "status": "Active"}],
        "exams": [{"id": f"exam-{index}", "course": course, "term": "2030 Autumn", "meeting": when, "room": room,
                   "seat": seat} for index, (course, when, room, seat) in enumerate((
                       ("Data structures", "2030-12-18 09:00-11:00", "Science 301", "14"),
                       ("Linear algebra", "2030-12-20 14:00-16:00", "Main C203", "22"),
                       ("Physics laboratory", "2030-12-22 09:00-10:30", "Science 305", "7")))],
        "checkins": [{"id": f"check-{index}", "occurred_at": f"2030-10-{14 + index}T00:{10 + index}:00Z",
                      "location": location, "status": status} for index, (location, status) in enumerate((
                          ("Science 301", "On time"), ("Main C203", "Late"), ("Science 305", "On time")))],
    }
