"""Shared student-service operations and normalized response models.

`StudentServices` is the one adapter behind the redesigned student-service
pages. It talks to *client objects* with the production client method names
and return types (`HelloProfile`, `CampusCard`, `VenueUtil`, `Library`,
`EmptyRoom`, `Fitness`, the notice source registry and crawlers):

- `LiveProvider` passes `LiveServiceClients`, which builds the real clients on
  the account's authenticated sessions (existing CAS/WebVPN routing, headers
  and account scope stay in those clients);
- the offline composition passes `student_fixture.SyntheticServiceClients`,
  which returns the same dataclasses built from the anonymized fixtures.

So both modes run the same mapping code below and the pages receive the same
normalized shapes. Values are never invented: an empty client field becomes
null, a failed sub-read becomes an explicit "unknown" or a per-item error.
Authentic upstream strings (venue names, area labels, notice titles, error
messages) are passed through unchanged; only labels this application owns
are English.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from desktop_ui.gateway import failure, receipt, success

CAMPUS_ZONE = ZoneInfo("Asia/Shanghai")
PERIODS = tuple(range(1, 12))
# Break labels shown between period columns in the room matrix.
PERIOD_BREAKS = {2: "Morning break", 4: "Lunch", 6: "Afternoon break", 8: "Dinner"}
ROOM_PAGE_SIZE = 500  # The empty-room query asks for one page of this size.
ROOM_CACHE_SECONDS = 600
SLOT_STATES = ("available", "locked", "unavailable")
# Library seat status codes from the seat-layout payload (legacy VisualSeatView).
SEAT_STATUS = {2: "available", 0: "reserved", 1: "occupied", 3: "away", -1: "blocked"}
SEAT_LAYERS = {"reserved": "book", "occupied": "inside", "away": "leave", "blocked": "blanket"}
LIBRARY_ACTIONS = {"check_in": "firstruguan", "cancel": "cancel", "leave": "midleave", "return": "midreturn"}
LIBRARY_CAMPUS_LABELS = {"east": "East campus", "inno": "Innovation campus", "west": "West campus"}
FITNESS_ITEM_LABELS = {
    "bmi": ("Height and weight (BMI)", "kg/m²"), "vc": ("Vital capacity", "ml"),
    "jump": ("Standing long jump", "cm"), "sit_and_reach": ("Sit and reach", "cm"),
    "pull_and_sit": ("Pull-ups or sit-ups", "count"), "50m": ("50 m sprint", "s"),
    "run": ("800 m or 1000 m run", "min:s"),
}
ORDER_STATUS = {0: ("Awaiting payment", ["pay", "cancel"]), 1: ("Booked", ["cancel"]), 2: ("Cancelled", [])}
NOTICE_PAGE_LIMIT = 200


def now_iso(clock: Callable[[], float]) -> str:
    return datetime.fromtimestamp(clock(), timezone.utc).isoformat().replace("+00:00", "Z")


def blank(value: Any) -> Any:
    """Empty client strings mean "not provided" and become null."""
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def decimal(value: Any) -> float | None:
    """A number that keeps fractions (89.5); non-numeric text is not a score and stays null."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def campus_time(text: str) -> str | None:
    """'2026-11-02 12:30:00' (campus local) -> ISO instant with offset; None if unreadable."""
    text = (text or "").strip()
    if not text:
        return None
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text[:19], pattern)
            return parsed.replace(tzinfo=CAMPUS_ZONE).isoformat()
        except ValueError:
            continue
    return None


def ref_for(*parts: Any) -> str:
    return "ref-" + hashlib.sha256("|".join(map(str, parts)).encode("utf-8")).hexdigest()[:20]


def mask(value: str | None, keep: int = 4) -> str | None:
    if not value:
        return None
    return ("•" * max(0, len(value) - keep)) + value[-keep:]


def sniff_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"GIF8":
        return "image/gif"
    return "application/octet-stream"


class PreferenceFile:
    """Small JSON store for per-account service settings (notice subscriptions, read state, last queries)."""

    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.data: dict[str, Any] = {}
        if self.path and self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.data = {}

    def get(self, account: str, key: str, default: Any = None) -> Any:
        with self.lock:
            return json.loads(json.dumps(self.data.get(account, {}).get(key, default)))

    def set(self, account: str, key: str, value: Any) -> None:
        with self.lock:
            self.data.setdefault(account, {})[key] = value
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.path.with_suffix(".tmp")
                temporary.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
                temporary.replace(self.path)


class StudentServices:
    def __init__(self, clients, *, account: Callable[[], str | None], clock: Callable[[], float] = time.time,
                 preferences: PreferenceFile | None = None, today: Callable[[], date] | None = None):
        self.clients = clients
        self.account = account
        self.clock = clock
        self.preferences = preferences or PreferenceFile(None)
        self.today = today or (lambda: datetime.now(CAMPUS_ZONE).date())
        self.media: dict[str, tuple[str, Any]] = {}  # opaque reference -> (kind, locator); never sent to the UI
        self.venues: dict[int, Any] = {}
        self.room_cache: dict[tuple, tuple[float, Any]] = {}
        self.room_snapshots: dict[str, dict[str, Any]] = {}
        self.notice_items: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()

    def handlers(self) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
        return {
            "profile.get": self.profile, "profile.photo": self.photo,
            "wallet.summary": self.wallet_summary, "wallet.transactions": self.wallet_transactions,
            "facilities.venues": self.venue_list, "facilities.slots": self.slots, "facilities.book": self.book,
            "facilities.orders": self.orders, "facilities.order_cancel": self.cancel_order,
            "library.campuses": self.library_campuses, "library.floor": self.library_floor,
            "library.layout": self.library_layout, "library.image": self.image,
            "library.bookings": self.library_booking, "library.book": self.library_book,
            "library.swap": self.library_swap, "library.action": self.library_action,
            "rooms.campuses": self.room_campuses, "rooms.day": self.room_day, "rooms.range": self.room_range,
            "rooms.export": self.room_export,
            "fitness.years": self.fitness_years, "fitness.report": self.fitness_report,
            "notices.sources": self.notice_sources, "notices.update_subscriptions": self.update_subscriptions,
            "notices.feed": self.notice_feed, "notices.detail": self.notice_detail, "notices.open": self.notice_open,
            "notices.set_read": self.notice_set_read,
        }

    def _account(self) -> str:
        return self.account() or "anonymous"

    def _media(self, kind: str, locator: Any) -> str:
        reference = ref_for(kind, self._account(), locator)
        self.media[reference] = (kind, locator)
        return reference

    # ----- profile (P01-P03) ---------------------------------------------------

    def profile(self, params):
        raw = self.clients.profile().get_profile()
        data = asdict(raw) if is_dataclass(raw) else dict(raw)
        fields = ("name", "student_no", "sex", "birthdate", "grade", "campus", "academy", "department", "major",
                  "class_name", "schooling_len", "enter_school_date", "card_id")
        profile = {name: blank(data.get(name)) for name in fields}
        picture = blank(data.get("picture_url"))
        profile["photo"] = {"available": bool(picture), "reference": self._media("photo", picture) if picture else None}
        profile["class_teacher"] = {"role": "Class teacher", "name": blank(data.get("class_teacher")),
                                    "phone": blank(data.get("class_teacher_phone")), "office": None}
        profile["counselor"] = {"role": "Counselor", "name": blank(data.get("counselor")),
                                "phone": blank(data.get("counselor_phone")),
                                "office": blank(data.get("counselor_office"))}
        missing = [name for name in fields if profile[name] is None]
        return success({"profile": profile, "missing": missing, "fetched_at": now_iso(self.clock),
                        "account_key": self._account()})

    def photo(self, params):
        return self.image({"reference": params["reference"]}, kind="photo")

    def image(self, params, kind=None):
        entry = self.media.get(params["reference"])
        if entry is None or (kind and entry[0] != kind):
            return failure("not_found", "error.not_found")
        try:
            data = self.clients.fetch_image(entry[0], entry[1])
        except Exception as exc:  # noqa: BLE001 - a missing image is a display state, not a page failure.
            return success({"reference": params["reference"], "state": "unavailable", "mime": None, "data": None,
                            "message": str(exc) or "The image could not be loaded."})
        if not data:
            return success({"reference": params["reference"], "state": "unavailable", "mime": None, "data": None,
                            "message": "The service returned no image."})
        return success({"reference": params["reference"], "state": "loaded", "mime": sniff_mime(data),
                        "data": base64.b64encode(data).decode("ascii"), "message": ""})

    # ----- campus card and wallet (C01-C03) -----------------------------------

    def wallet_summary(self, params):
        info = self.clients.card().get_card_info()
        status = "Lost" if info.lost else "Frozen" if info.frozen else "Active"
        label = " · ".join(part for part in (info.name, mask(info.account)) if part)
        return success({"card": {
            "identity_label": label or "Campus card", "name": blank(info.name), "account_masked": mask(info.account),
            "balance_cents": info.balance_cents, "pending_amount_cents": info.pending_amount_cents,
            "currency": "CNY", "status": status, "lost": bool(info.lost), "frozen": bool(info.frozen),
            "card_type": blank(info.card_type), "expire_date": blank(info.expire_date)},
            "fetched_at": now_iso(self.clock)})

    def wallet_transactions(self, params):
        """Server-paged transactions in a date range; a keyword search reads every page of the range."""
        end = date.fromisoformat(params["to_date"]) if params.get("to_date") else self.today()
        start = date.fromisoformat(params["from_date"]) if params.get("from_date") else end - timedelta(days=90)
        if start > end:
            return failure("invalid_state", "error.wallet_range")
        cursor = params.get("cursor")
        if cursor is not None and not str(cursor).isdecimal():
            return failure("invalid_cursor", "error.invalid_cursor")
        limit = max(1, min(100, int(params.get("limit") or 50)))
        keyword = (params.get("keyword") or "").strip().casefold()
        card = self.clients.card()
        if keyword:
            server_total, records = card.get_all_transactions(start, end, page_size=80)
            matched = [record for record in records if keyword in
                       f"{record.merchant} {record.type_name} {record.description}".casefold()]
            offset = int(cursor or 0)
            page = matched[offset:offset + limit]
            items = [self._transaction(record, offset + index) for index, record in enumerate(page)]
            following = str(offset + limit) if offset + limit < len(matched) else None
            scope = f"Searched all {server_total} records in the range; {len(matched)} match."
            return success({"items": items, "next_cursor": following, "total": len(matched),
                            "server_total": server_total, "scope": scope, "from_date": start.isoformat(),
                            "to_date": end.isoformat(), "fetched_at": now_iso(self.clock)})
        page_number = int(cursor or 0) + 1
        server_total, records = card.get_transactions(start, end, page_number, limit)
        items = [self._transaction(record, (page_number - 1) * limit + index) for index, record in enumerate(records)]
        following = str(page_number) if page_number * limit < server_total else None
        scope = f"Page {page_number} of {max(1, -(-server_total // limit))}; {server_total} records in the range."
        return success({"items": items, "next_cursor": following, "total": server_total,
                        "server_total": server_total, "scope": scope, "from_date": start.isoformat(),
                        "to_date": end.isoformat(), "fetched_at": now_iso(self.clock)})

    @staticmethod
    def _transaction(record, position: int) -> dict[str, Any]:
        amount = int(record.amount_cents)
        return {"id": ref_for("txn", position, record.time, amount, record.balance_cents),
                "occurred_at": campus_time(record.time), "raw_time": record.time, "amount_cents": amount,
                "direction": "credit" if amount > 0 else "debit" if amount < 0 else "none",
                "balance_after_cents": int(record.balance_cents), "merchant": blank(record.merchant),
                "type_name": blank(record.type_name), "description": blank(record.description), "currency": "CNY"}

    # ----- facilities (V01-V05) -----------------------------------------------

    def _venue_rows(self) -> list[Any]:
        venues = self.clients.venue().get_venues()  # Reads every directory page (8 per page) until a short page.
        self.venues = {venue.id: venue for venue in venues}
        return venues

    def venue_list(self, params):
        venues = self._venue_rows()
        cursor = params.get("cursor")
        if cursor is not None and not str(cursor).isdecimal():
            return failure("invalid_cursor", "error.invalid_cursor")
        offset, limit = int(cursor or 0), max(1, min(100, int(params.get("limit") or 50)))
        today = self.today()
        items = []
        for venue in venues[offset:offset + limit]:
            days = max(1, int(getattr(venue, "advanceday", 7) or 7))
            limit_slots = max(1, int(getattr(venue, "advancenum", 8) or 8))
            rules = getattr(venue, "rules", None) or (
                f"Book up to {days} day{'s' if days != 1 else ''} ahead; up to {limit_slots} "
                f"slot{'s' if limit_slots != 1 else ''} per booking.")
            items.append({"service_id": venue.id, "name": venue.name, "address": blank(venue.address),
                          "category": blank(getattr(venue, "category", "")), "rules": rules,
                          "advance_days": days, "max_slots": limit_slots,
                          "dates": [(today + timedelta(days=step)).isoformat() for step in range(days)]})
        return success({"items": items, "next_cursor": str(offset + limit) if offset + limit < len(venues) else None,
                        "total": len(venues), "fetched_at": now_iso(self.clock)})

    def _venue(self, service_id: int):
        if service_id not in self.venues:
            self._venue_rows()
        return self.venues.get(service_id)

    def slots(self, params):
        service_id, day = int(params["service_id"]), params["date"]
        venue = self._venue(service_id)
        if venue is None:
            return failure("not_found", "error.not_found")
        client = self.clients.venue()
        available = client.get_available_slots(service_id, day)
        try:
            locked = client.get_locked_slots(service_id, day)
            locked_error = None
        except Exception as exc:  # noqa: BLE001 - locked stock is supplementary; say it is unknown.
            locked, locked_error = [], str(exc)
        cells: dict[tuple[int, int], dict[str, Any]] = {}
        for slot, origin in [(slot, "available") for slot in available] + [(slot, "locked") for slot in locked]:
            key = (int(slot.area_id), int(slot.stock_id))
            state = "locked" if origin == "locked" else ("available" if slot.is_available else "unavailable")
            if key in cells and cells[key]["status"] == "available" and state == "locked":
                cells[key]["status"] = "locked"
                continue
            cells.setdefault(key, {"area_id": int(slot.area_id), "stock_id": int(slot.stock_id),
                                   "area_name": slot.area_name, "time_slot": slot.time_slot,
                                   "price": float(slot.price), "using": int(slot.using_num),
                                   "capacity": int(slot.all_count), "status": state, "date": day})
        rows = sorted(cells.values(), key=lambda cell: (cell["time_slot"], cell["area_name"], cell["area_id"]))
        return success({"service_id": service_id, "date": day, "cells": rows,
                        "courts": sorted({cell["area_name"] for cell in rows}),
                        "times": sorted({cell["time_slot"] for cell in rows}),
                        "max_slots": max(1, int(getattr(venue, "advancenum", 8) or 8)),
                        "locked_error": locked_error, "fetched_at": now_iso(self.clock)})

    def book(self, params):
        if params.get("acknowledged") is not True:
            return failure("invalid_state", "error.acknowledge_required")
        service_id, day = int(params["service_id"]), params["date"]
        selections = [(int(item["area_id"]), int(item["stock_id"])) for item in params["selections"]]
        venue = self._venue(service_id)
        if venue is None or not selections:
            return failure("invalid_state", "error.venue_slot")
        limit = max(1, int(getattr(venue, "advancenum", 8) or 8))
        if len(selections) > limit:
            return failure("invalid_state", "error.venue_limit", {"limit": limit})
        client = self.clients.venue()
        fresh = {(int(slot.area_id), int(slot.stock_id)): slot for slot in client.get_available_slots(service_id, day)}
        stale = [pair for pair in selections if pair not in fresh or not fresh[pair].is_available]
        if stale:
            return failure("invalid_state", "error.venue_slot")
        before = {order.orderid for order in client.get_orders()}
        amount = round(sum(float(fresh[pair].price) for pair in selections), 2)
        try:
            response = self.clients.book_venue(service_id, selections, params.get("captcha"))
        except Exception as exc:  # noqa: BLE001 - the request may have been delivered; reconcile first (V05).
            return self._reconcile_booking(client, before, selections, day, str(exc))
        order = response.get("object") if isinstance(response.get("object"), dict) else {}
        order_id = str(order.get("orderid") or "") or None
        if order_id or str(response.get("result")) in ("1", "2"):
            price = decimal(order.get("price"))
            price = amount if price is None else price
            link = self.clients.pay_url(order_id) if order_id and price > 0 else None
            return success(receipt(order_id or "booking", message_key="result.venue_booked",
                                   message_args={"count": len(selections), "amount": f"{price:.2f}"}, link=link,
                                   status="completed"))
        message = str(response.get("message") or "")
        if response.get("captcha_failed"):
            return failure("captcha_failed", "error.venue_captcha")
        return failure("provider_error", "error.provider",
                       {"message": message or "The venue did not accept this booking."})

    def _reconcile_booking(self, client, before, selections, day, detail):
        try:
            after = client.get_orders()
        except Exception:  # noqa: BLE001
            return failure("uncertain_result", "error.venue_uncertain", {"detail": detail})
        for order in after:
            if order.orderid in before:
                continue
            if any(item.date == day for item in order.details):
                link = self.clients.pay_url(order.orderid) if order.price > 0 and order.status == 0 else None
                return success(receipt(order.orderid, message_key="result.venue_reconciled",
                                       message_args={"order": order.orderid}, link=link))
        return failure("uncertain_result", "error.venue_not_applied", {"detail": detail})

    def orders(self, params):
        orders = self.clients.venue().get_orders()  # Every page of 20, newest first.
        cursor = params.get("cursor")
        if cursor is not None and not str(cursor).isdecimal():
            return failure("invalid_cursor", "error.invalid_cursor")
        offset, limit = int(cursor or 0), max(1, min(100, int(params.get("limit") or 50)))
        items = [self._order(order) for order in orders[offset:offset + limit]]
        return success({"items": items, "next_cursor": str(offset + limit) if offset + limit < len(orders) else None,
                        "total": len(orders), "fetched_at": now_iso(self.clock)})

    def _order(self, order) -> dict[str, Any]:
        label, actions = ORDER_STATUS.get(order.status, (f"Status {order.status}", []))
        actions = [action for action in actions if action != "pay" or float(order.price) > 0]
        return {"order_id": order.orderid, "status_code": order.status, "status": label,
                "created_at": campus_time(order.createdate), "amount": round(float(order.price), 2),
                "venue": blank(order.venue_name), "allowed_actions": actions,
                "pay_link": self.clients.pay_url(order.orderid) if "pay" in actions else None,
                "items": [{"date": item.date, "time_slot": item.time_slot, "area": item.area_name,
                           "price": round(float(item.price), 2), "service_id": item.service_id,
                           "venue": item.service_name} for item in order.details]}

    def cancel_order(self, params):
        if params.get("acknowledged") is not True:
            return failure("invalid_state", "error.acknowledge_required")
        client = self.clients.venue()
        current = next((order for order in client.get_orders() if order.orderid == params["order_id"]), None)
        if current is None or "cancel" not in ORDER_STATUS.get(current.status, ("", []))[1]:
            return failure("invalid_state", "error.venue_order")
        try:
            result = client.cancel_order(current.orderid)
        except Exception as exc:  # noqa: BLE001
            result = {"result": "unknown", "message": str(exc)}
        # Verify against the authoritative order list rather than the response alone (V04, V05).
        after = next((order for order in client.get_orders() if order.orderid == current.orderid), None)
        if after is None or after.status == 2:
            return success(receipt(current.orderid, message_key="result.venue_cancelled",
                                   message_args={"order": current.orderid}))
        return failure("provider_error", "error.provider",
                       {"message": str(result.get("message") or "Cancellation was not confirmed by the order list.")})

    # ----- library (L01-L06) --------------------------------------------------

    def library_campuses(self, params):
        library = self.clients.library()
        current = library.get_current_campus()
        campuses = []
        for code, floors in self.clients.library_floors().items():
            items = []
            for floor in floors:
                match = re.search(r"(\d+)floor$", floor)
                items.append({"code": floor, "name": f"Level {match.group(1)}" if match else floor,
                              "image": self._media("library-floor", floor)})
            campuses.append({"code": code, "name": self.clients.campus_label(code),
                             "current": code == current, "floors": items})
        return success({"campuses": campuses, "current": current or None, "fetched_at": now_iso(self.clock)})

    def _ensure_campus(self, library, campus: str | None) -> dict[str, Any]:
        """Switch the reading-room campus when a floor of another campus is opened (L06)."""
        current = library.get_current_campus()
        if not campus or current == campus:
            return {"switched": False, "campus": current or None}
        if not library.switch_campus(campus):
            raise RuntimeError("The library did not accept the campus change.")
        confirmed = library.get_current_campus()
        if confirmed != campus:
            raise RuntimeError("The library still reports the previous campus.")
        return {"switched": True, "campus": confirmed, "previous": current or None}

    def library_floor(self, params):
        library = self.clients.library()
        campus = self._ensure_campus(library, params.get("campus_code"))
        floor = params["floor_code"]
        positions, status = library.get_seat_layout(floor)
        names = library.get_area_names(floor)
        stats: dict[str, Any] = {}
        if names:
            try:
                _seats, stats = library.get_seats(next(iter(names)))
            except Exception:  # noqa: BLE001 - counts are supplementary to the floor map.
                stats = {}
        areas = []
        for code, name in names.items():
            rect = positions.get(code)
            counts = stats.get(code)
            areas.append({"code": code, "name": name,
                          "available": getattr(counts, "available", None), "total": getattr(counts, "total", None),
                          "hotspot": self._rect(rect)})
        width, height = self.clients.image_size("library-floor", floor)
        return success({"floor_code": floor, "campus": campus, "areas": areas,
                        "image": {"reference": self._media("library-floor", floor), "width": width, "height": height},
                        "coordinate_system": "Image pixels of the base layer, origin top-left; scale x and y by "
                                             "displayed size divided by natural size.",
                        "fetched_at": now_iso(self.clock)})

    @staticmethod
    def _rect(value) -> dict[str, float] | None:
        if not value or len(value) < 4:
            return None
        x, y, width, height = (float(part) for part in value[:4])
        return {"x": x, "y": y, "width": width, "height": height}

    def library_layout(self, params):
        library = self.clients.library()
        area = params["area_code"]
        positions, status = library.get_seat_layout(area)
        seats_list, stats = library.get_seats(area)
        availability = {seat.seat_id: seat.available for seat in seats_list}
        seats = []
        for seat_id, rect in positions.items():
            if seat_id in ("cancel", "spacecancel") or status.get(seat_id) == -2:
                continue  # The legacy "back" hotspot is navigation, not a seat.
            code = status.get(seat_id)
            state = SEAT_STATUS.get(code, "unknown" if code is not None else (
                "available" if availability.get(seat_id) else "unknown"))
            seats.append({"seat_id": seat_id, **(self._rect(rect) or {}), "status": state, "status_code": code,
                          "available": state == "available"})
        seats.sort(key=lambda seat: seat["seat_id"])
        counts = stats.get(area)
        layers = {"base": self._media("library-layer", (area, "base"))}
        for name in ("book", "inside", "leave", "blanket"):
            layers[name] = self._media("library-layer", (area, name))
        width, height = self.clients.image_size("library-layer", (area, "base"))
        totals = {"available": getattr(counts, "available", None), "total": getattr(counts, "total", None)}
        if totals["total"] is None and seats:
            totals = {"available": sum(seat["available"] for seat in seats), "total": len(seats)}
        return success({"area_code": area, "seats": seats, "counts": totals,
                        "image": {"reference": layers["base"], "width": width, "height": height, "layers": layers},
                        "coordinate_system": "Image pixels of the base layer, origin top-left; scale x and y by "
                                             "displayed size divided by natural size.",
                        "fetched_at": now_iso(self.clock)})

    def library_booking(self, params):
        booking = self.clients.library().get_my_booking()
        return success({"booking": self._booking(booking), "fetched_at": now_iso(self.clock)})

    @staticmethod
    def _booking(booking) -> dict[str, Any] | None:
        if booking is None:
            return None
        allowed = []
        for action, param in LIBRARY_ACTIONS.items():
            if any(f"?{param}=1" in url or f"&{param}=1" in url for url in booking.action_urls.values()):
                allowed.append(action)
        reserve = next((match.group(1) for url in booking.action_urls.values()
                        if (match := re.search(r"[?&]ri=([^&]+)", url))), None)
        return {"reserve_id": reserve, "seat_id": booking.seat_id, "area": booking.area,
                "status_text": booking.status_text, "allowed_actions": allowed}

    def library_book(self, params):
        if params.get("acknowledged") is not True:
            return failure("invalid_state", "error.acknowledge_required")
        library = self.clients.library()
        if library.get_my_booking() is not None:
            return failure("invalid_state", "error.library_change_seat")
        return self._seat_write(library, params["seat_id"], params["area_code"], library.book_seat)

    def library_swap(self, params):
        """Explicit change of seat; the result is verified against the authoritative booking (L04)."""
        if params.get("acknowledged") is not True:
            return failure("invalid_state", "error.acknowledge_required")
        library = self.clients.library()
        original = library.get_my_booking()
        if original is None:
            return failure("invalid_state", "error.library_no_booking")
        result = library._swap_seat(params["seat_id"], params["area_code"])
        booking = library.get_my_booking()
        if booking is not None and booking.seat_id.casefold() == params["seat_id"].casefold():
            return success(receipt(booking.seat_id, message_key="result.library_swapped",
                                   message_args={"seat": booking.seat_id}))
        kept = booking.seat_id if booking else None
        return failure("library_swap_failed", "error.library_swap_failed",
                       {"message": result.message, "kept": kept or original.seat_id})

    def _seat_write(self, library, seat_id, area, write):
        result = write(seat_id, area)
        booking = library.get_my_booking()
        if booking is not None and booking.seat_id.casefold() == seat_id.casefold():
            return success(receipt(seat_id, message_key="result.library_booked", message_args={"seat": seat_id}))
        return failure("provider_error", "error.provider", {"message": result.message})

    def library_action(self, params):
        """Run only an action the current booking offers; then report the refreshed state (L05)."""
        if params.get("acknowledged") is not True:
            return failure("invalid_state", "error.acknowledge_required")
        library = self.clients.library()
        booking = library.get_my_booking()
        current = self._booking(booking)
        action = params["action"]
        if current is None or action not in current["allowed_actions"]:
            return failure("invalid_state", "error.library_action_unavailable")
        if params.get("booking_id") and current["reserve_id"] and params["booking_id"] != current["reserve_id"]:
            return failure("invalid_state", "error.library_action_unavailable")
        url = next(url for url in booking.action_urls.values()
                   if f"?{LIBRARY_ACTIONS[action]}=1" in url or f"&{LIBRARY_ACTIONS[action]}=1" in url)
        result = library.execute_action(url)
        refreshed = self._booking(library.get_my_booking())
        if action == "cancel" and refreshed is not None:
            return failure("provider_error", "error.provider", {"message": result.message})
        if not result.success:
            return failure("provider_error", "error.provider", {"message": result.message})
        return success(receipt(current["seat_id"], message_key="result.library_action",
                               message_args={"action": action.replace("_", " "),
                                             "state": (refreshed or {}).get("status_text") or "No booking"}))

    # ----- rooms (R01-R06) ----------------------------------------------------

    def room_campuses(self, params):
        rooms = self.clients.rooms()
        campuses = rooms.getCampusCode()
        buildings = rooms.getBuildingCode()
        mapping = self.clients.campus_buildings()
        result = []
        for name, code in campuses.items():
            names = mapping.get(name)
            choices = [{"code": buildings[item], "name": item} for item in names if item in buildings] if names \
                else []
            result.append({"code": code, "name": name, "buildings": choices,
                           "mapping": "client constant" if choices else "none"})
        unmapped = [{"code": code, "name": name} for name, code in buildings.items()]
        return success({"campuses": result, "all_buildings": unmapped,
                        "last_query": self.preferences.get(self._account(), "rooms.last_query"),
                        "fetched_at": now_iso(self.clock)})

    def _room_read(self, campus, building, day, start, end, force=False):
        key = (self._account(), campus, building, day, start, end)
        cached = self.room_cache.get(key)
        if cached and not force and self.clock() - cached[0] < ROOM_CACHE_SECONDS:
            return cached[1], cached[0], True
        rows = self.clients.rooms().getEmptyRoom(campus, building, day, start, end)
        stamp = self.clock()
        self.room_cache[key] = (stamp, rows)
        return rows, stamp, False

    def room_day(self, params):
        """Whole-day matrix: one read per period and building, bounded concurrency (R02, R05)."""
        campus, day = params["campus_code"], params["date"]
        buildings = list(dict.fromkeys(params["building_codes"]))
        if not buildings:
            return failure("invalid_state", "error.rooms_building")
        jobs = [(building, period) for building in buildings for period in PERIODS]
        results: dict[tuple[str, int], tuple[str, Any]] = {}

        def read(job):
            building, period = job
            try:
                rows, stamp, cached = self._room_read(campus, building, day, period, period,
                                                      bool(params.get("force_refresh")))
                return job, ("ok", (rows, stamp, cached))
            except Exception as exc:  # noqa: BLE001 - recorded per building and period.
                return job, ("error", str(exc) or exc.__class__.__name__)

        with ThreadPoolExecutor(max_workers=4) as pool:
            for job, outcome in pool.map(read, jobs):
                results[job] = outcome
        rooms: dict[tuple[str, str], dict[str, Any]] = {}
        failures, stamps, cached_any = [], [], False
        for building in buildings:
            for period in PERIODS:
                state, value = results[(building, period)]
                if state == "error":
                    failures.append({"building_code": building, "period": period, "message": value})
                    continue
                rows, stamp, cached = value
                stamps.append(stamp)
                cached_any |= cached
                for row in rows:
                    key = (building, row["name"])
                    room = rooms.setdefault(key, {
                        "id": ref_for(campus, building, row["name"]), "name": row["name"],
                        "building_code": building, "building": row.get("buildingName") or building,
                        "campus": row.get("campusName"), "type": blank(row.get("type")),
                        "capacity": _count(row.get("capacity")), "exam_capacity": _count(row.get("exam_capacity")),
                        "periods": {}})
                    room["periods"][str(period)] = "free"
        complete = {(building, period): results[(building, period)][0] == "ok" and
                    len(results[(building, period)][1][0]) < ROOM_PAGE_SIZE
                    for building in buildings for period in PERIODS}
        for room in rooms.values():
            for period in PERIODS:
                if str(period) in room["periods"]:
                    continue
                # Absent from a complete, successful read of a room we know exists: occupied. Otherwise unknown.
                room["periods"][str(period)] = "occupied" if complete[(room["building_code"], period)] else "unknown"
        rows = sorted(rooms.values(), key=lambda room: (room["building"], room["name"]))
        snapshot = ref_for("rooms", campus, ",".join(buildings), day, self.clock())
        fetched = min(stamps) if stamps else self.clock()
        data = {"snapshot_id": snapshot, "campus_code": campus, "building_codes": buildings, "date": day,
                "periods": list(PERIODS), "breaks": {str(key): value for key, value in PERIOD_BREAKS.items()},
                "rows": rows, "failures": failures, "cached": cached_any,
                "fetched_at": datetime.fromtimestamp(fetched, timezone.utc).isoformat().replace("+00:00", "Z"),
                "inventory_note": "Rooms are known from at least one period's response; a room that is never free "
                                  "that day is not listed."}
        self.room_snapshots[snapshot] = data
        self.preferences.set(self._account(), "rooms.last_query", {
            "mode": "day", "campus_code": campus, "building_codes": buildings, "date": day})
        return success(data)

    def room_range(self, params):
        campus, day = params["campus_code"], params["date"]
        start, end = int(params["start_period"]), int(params["end_period"])
        if not 1 <= start <= end <= 11:
            return failure("invalid_state", "error.room_period")
        items, failures = [], []
        for building in dict.fromkeys(params["building_codes"] or [""]):
            try:
                rows, _stamp, _cached = self._room_read(campus, building, day, start, end)
            except Exception as exc:  # noqa: BLE001
                failures.append({"building_code": building, "message": str(exc)})
                continue
            for row in rows:
                items.append({"id": ref_for(campus, building, row["name"], start, end), "room": row["name"],
                              "building": row.get("buildingName"), "campus": row.get("campusName"),
                              "capacity": _count(row.get("capacity")),
                              "exam_capacity": _count(row.get("exam_capacity")), "from_period": start,
                              "to_period": end})
        items.sort(key=lambda item: (item["building"] or "", item["room"]))
        self.preferences.set(self._account(), "rooms.last_query", {
            "mode": "range", "campus_code": campus, "building_codes": params["building_codes"], "date": day,
            "start_period": start, "end_period": end})
        return success({"items": items, "failures": failures, "date": day, "fetched_at": now_iso(self.clock)})

    def room_export(self, params):
        snapshot = self.room_snapshots.get(params["snapshot_id"])
        if snapshot is None:
            return failure("not_found", "error.rooms_snapshot")
        return success({"snapshot_id": params["snapshot_id"], "date": snapshot["date"],
                        "campus_code": snapshot["campus_code"], "building_codes": snapshot["building_codes"],
                        "rows": len(snapshot["rows"]), "fetched_at": snapshot["fetched_at"]})

    # ----- fitness (F01-F02) --------------------------------------------------

    def fitness_years(self, params):
        years = self.clients.fitness().get_years()
        return success({"items": [{"year_num": year.year_num, "name": year.name, "checked": bool(year.checked)}
                                  for year in years], "fetched_at": now_iso(self.clock)})

    def fitness_report(self, params):
        score = self.clients.fitness().get_score(params["year_num"])
        items = []
        for item in score.items:
            label, unit = FITNESS_ITEM_LABELS.get(item.key, (item.name, None))
            value = blank(getattr(item, "value", None))
            numeric = decimal(item.score)
            grade = blank(item.grade)
            untested = numeric is None and not value
            items.append({"key": item.key, "name": label, "upstream_name": item.name,
                          "value": value, "unit": blank(getattr(item, "unit", None)) or unit,
                          "score": numeric, "score_text": blank(item.score), "grade": grade,
                          "style_class": blank(item.style_class),
                          "status": "not_tested" if untested else "tested"})
        return success({"year_num": params["year_num"], "summary": {
            "total_score": decimal(score.total_score), "total_score_text": blank(score.total_score),
            "total_grade": blank(score.total_grade), "report_type": blank(score.report_type),
            "report_status": blank(score.report_status), "sex": blank(score.sex), "grade": blank(score.grade)},
            "items": items, "fetched_at": now_iso(self.clock)})

    # ----- notices (N01-N03) --------------------------------------------------

    def _subscriptions(self) -> dict[str, Any]:
        registry = self.clients.notice_registry()
        stored = self.preferences.get(self._account(), "notices.subscriptions")
        if stored is None:
            stored = {"enabled": list(registry.defaults()), "rules": {}, "poll_minutes": 30, "desktop": True}
        return stored

    def notice_sources(self, params):
        registry = self.clients.notice_registry()
        settings = self._subscriptions()
        status = self.preferences.get(self._account(), "notices.status", {})
        sources = []
        for source in registry.sources(include_unverified=False):
            state = status.get(source.id, {})
            sources.append({"id": source.id, "name": source.display_name, "enabled": source.id in settings["enabled"],
                            "rules": settings["rules"].get(source.id, []), "last_success_at": state.get("success"),
                            "last_error": state.get("error"), "last_error_at": state.get("error_at")})
        return success({"sources": sources, "poll_minutes": settings["poll_minutes"],
                        "desktop": settings["desktop"], "fetched_at": now_iso(self.clock)})

    def update_subscriptions(self, params):
        registry = self.clients.notice_registry()
        known = {source.id for source in registry.sources(include_unverified=False)}
        enabled = [source for source in params["enabled"] if source in known]
        rules = {source: [str(rule).strip() for rule in values if str(rule).strip()][:20]
                 for source, values in (params.get("rules") or {}).items() if source in known}
        minutes = max(5, min(1440, int(params.get("poll_minutes") or 30)))
        self.preferences.set(self._account(), "notices.subscriptions", {
            "enabled": enabled, "rules": rules, "poll_minutes": minutes, "desktop": bool(params.get("desktop", True))})
        return success(receipt("notices", message_key="result.notices_saved"))

    def notice_feed(self, params):
        """Every enabled (or requested) source; a failing source is reported, not hidden (N01, N03)."""
        settings = self._subscriptions()
        registry = self.clients.notice_registry()
        wanted = params.get("source_ids") or settings["enabled"]
        sources = [source for source in registry.sources(include_unverified=False) if source.id in wanted]
        read = set(self.preferences.get(self._account(), "notices.read", []))
        status = self.preferences.get(self._account(), "notices.status", {})
        start = params.get("from_date")
        end = params.get("to_date")
        keyword = (params.get("keyword") or "").strip().casefold()
        rows, errors = [], []
        for source in sources:
            try:
                notices = self.clients.notices(source.id)
                status[source.id] = {"success": now_iso(self.clock), "error": None, "error_at": None}
            except Exception as exc:  # noqa: BLE001 - one source failing keeps the others readable.
                message = str(exc) or exc.__class__.__name__
                errors.append({"source_id": source.id, "source": source.display_name, "message": message})
                status[source.id] = {**status.get(source.id, {}), "error": message, "error_at": now_iso(self.clock)}
                continue
            # Subscription rules govern the background feed. Explicit source
            # browsing shows that source regardless of its subscription policy.
            rules = [] if params.get("source_ids") else [
                rule.casefold() for rule in settings["rules"].get(source.id, [])]
            for item in notices:
                published = item.date.isoformat() if item.date else None
                if start and (published is None or published < start):
                    continue
                if end and (published is None or published > end):
                    continue
                if rules and not any(rule in item.title.casefold() for rule in rules):
                    continue
                if keyword and keyword not in f"{item.title} {item.description or ''}".casefold():
                    continue
                key = ref_for("notice", source.id, item.link)
                record = {"id": key, "source_id": source.id, "source": source.display_name, "title": item.title,
                          "published_at": published, "summary": blank(item.description),
                          "has_link": bool(item.link), "read": key in read, "tags": list(item.tags or [])}
                self.notice_items[key] = dict(record, link=item.link)
                rows.append(record)
        self.preferences.set(self._account(), "notices.status", status)
        rows.sort(key=lambda row: (row["published_at"] or "", row["title"]), reverse=True)
        cursor = params.get("cursor")
        if cursor is not None and not str(cursor).isdecimal():
            return failure("invalid_cursor", "error.invalid_cursor")
        offset, limit = int(cursor or 0), max(1, min(NOTICE_PAGE_LIMIT, int(params.get("limit") or 50)))
        return success({"items": rows[offset:offset + limit], "total": len(rows), "errors": errors,
                        "next_cursor": str(offset + limit) if offset + limit < len(rows) else None,
                        "unread": sum(not row["read"] for row in rows), "fetched_at": now_iso(self.clock)})

    def notice_detail(self, params):
        record = self.notice_items.get(params["id"])
        if record is None:
            return failure("not_found", "error.notice_missing")
        return success({"notice": {key: value for key, value in record.items() if key != "link"},
                        "link_host": re.sub(r"^https?://([^/]+).*$", r"\1", record["link"] or "") or None})

    def notice_open(self, params):
        """Return the original link only after an explicit Open; marks the notice read."""
        record = self.notice_items.get(params["id"])
        if record is None or not record.get("link"):
            return failure("not_found", "error.notice_missing")
        self.notice_set_read({"id": params["id"], "read": True})
        return success(receipt(params["id"], link=record["link"], message_key="result.notice_opened"))

    def notice_set_read(self, params):
        read = set(self.preferences.get(self._account(), "notices.read", []))
        if params.get("read", True):
            read.add(params["id"])
        else:
            read.discard(params["id"])
        self.preferences.set(self._account(), "notices.read", sorted(read)[-5000:])
        if params["id"] in self.notice_items:
            self.notice_items[params["id"]]["read"] = params["id"] in read
        return success(receipt(params["id"]))


def _count(value: Any) -> int | None:
    number = decimal(value)
    return int(number) if number is not None and number >= 0 and number.is_integer() else None


class LiveServiceClients:
    """Production clients on the provider's authenticated sessions (existing routing and headers)."""

    def __init__(self, provider):
        self.provider = provider
        self.images: dict[tuple, bytes] = {}

    def profile(self):
        from hello.profile import HelloProfile
        return HelloProfile(self.provider.session("hello"))

    def card(self):
        return self.provider.card_service()

    def venue(self):
        from app.venues.venue import VenueUtil
        return VenueUtil(self.provider.session("venue"))

    def pay_url(self, order_id):
        from app.venues.venue import VenueUtil
        return VenueUtil.pay_url(order_id)

    def book_venue(self, service_id, selections, captcha=None):
        """Reuse the existing slider solver; a rejected proof is retried up to three times."""
        import requests
        from captcha_solver import build_yzm, detect_gap, fetch_captcha, gen_track

        session = self.provider.session("venue")
        service = self.venue()
        response: dict[str, Any] = {}
        for _ in range(3):
            try:
                cid, background, slider = fetch_captcha(session.backend.session)
                offset, _confidence = detect_gap(background, slider)
                proof = build_yzm(gen_track(offset), cid)
            except (requests.RequestException, RuntimeError, ValueError):
                continue
            response = service.book(service_id, selections, proof)
            message = str(response.get("message") or "")
            if response.get("object") or str(response.get("result")) in ("1", "2"):
                return response
            if '\u9a8c\u8bc1\u7801' not in message and "captcha" not in message.casefold():
                return response
        return dict(response, captcha_failed=True)

    def library(self):
        from library.seats import Library
        return Library(self.provider.session("library"))

    def library_floors(self):
        from library.seats import CAMPUS_FLOORS
        return CAMPUS_FLOORS

    def campus_label(self, code):
        return LIBRARY_CAMPUS_LABELS.get(code, code.capitalize())

    def rooms(self):
        from jwxt.empty_room import EmptyRoom
        return EmptyRoom(self.provider.session("jwxt"))

    def campus_buildings(self):
        from jwxt.empty_room import CAMPUS_BUILDING_DICT
        return CAMPUS_BUILDING_DICT

    def fitness(self):
        from fitness.score import Fitness
        return Fitness(self.provider.session("fitness"))

    def notice_registry(self):
        from notification.source import source_registry
        return source_registry

    def notices(self, source_id):
        from notification.crawlers import create_crawler
        return create_crawler(source_id).get_notifications()

    def fetch_image(self, kind, locator):
        key = (kind, json.dumps(locator, default=str))
        if key in self.images:
            return self.images[key]
        if kind == "photo":
            session = self.provider.session("hello")
            response = session.get(locator, timeout=20)
            data = response.content if response.ok else None
        elif kind == "library-floor":
            data = self.library().get_floor_image(locator)
        else:
            area, layer = locator
            images = self.library().get_floor_images(area)
            for name, value in images.items():
                self.images[("library-layer", json.dumps([area, name]))] = value
            data = images.get(layer)
        if data:
            self.images[key] = data
        return data

    def image_size(self, kind, locator):
        """Natural pixel size of an image, read from its header, or (None, None) before it is loaded."""
        try:
            data = self.fetch_image(kind, list(locator) if isinstance(locator, tuple) else locator)
        except Exception:  # noqa: BLE001
            return None, None
        return image_size(data)


def image_size(data: bytes | None) -> tuple[int | None, int | None]:
    if not data:
        return None, None
    if data.startswith(b"\x89PNG") and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:3] == b"\xff\xd8\xff":
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            length = int.from_bytes(data[index + 2:index + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2):
                return int.from_bytes(data[index + 7:index + 9], "big"), int.from_bytes(data[index + 5:index + 7],
                                                                                         "big")
            index += 2 + length
    return None, None
