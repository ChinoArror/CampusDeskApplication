"""Contract extension `student-services-1.0`: activity, watch status and student-service operations.

Only new operation names are added, so 1.0 and registration-1.1 callers keep
working (`profile.list`, `wallet.list`, `facilities.list`, `library.list`,
`rooms.list`, `fitness.list`, `notices.list`, `activity.list`, `card.list`).
The proposed `activity.list` record feed is served as `activity.records`,
because `activity.list` already carries the 1.0 stage rows.

`register_student_extension()` is idempotent; both launchers and the tests call it.
"""

from copy import deepcopy

from desktop_ui.gateway import CONTRACT, PAGES

EXTENSION = "student-services-1.0"
STRING = {"type": "string"}
NULL_STRING = {"type": ["string", "null"]}
NULL_NUMBER = {"type": ["number", "null"]}
NULL_INTEGER = {"type": ["integer", "null"]}
INTEGER = {"type": "integer"}
NUMBER = {"type": "number"}
BOOL = {"type": "boolean"}
ID = {"type": "string", "minLength": 1}
DATE = {"type": "string", "format": "date"}
NULL_DATE = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}
CURSOR = {"type": ["string", "null"], "maxLength": 512}
LIMIT = {"type": "integer", "minimum": 1, "maximum": 200}
ACK = {"const": True}
ANY_OBJECT = {"type": "object"}
STRINGS = {"type": "array", "items": STRING, "maxItems": 64}


def _object(properties, required=None, additional=False):
    return {"type": "object", "properties": properties,
            "required": list(properties if required is None else required), "additionalProperties": additional}


def _receipt(request, optional=()):
    return {"request": _object(request, [name for name in request if name not in optional]),
            "response": deepcopy(CONTRACT["operations"]["favorites.remove"]["response"])}


def _read(request, response, optional=None):
    optional = set(optional or ())
    return {"request": _object(request, [name for name in request if name not in optional]),
            "response": _object(response, additional=True)}


def _page(item, extra=None):
    return {"items": {"type": "array", "items": item}, "next_cursor": CURSOR, **(extra or {})}


NEW_OPERATIONS = (
    "activity.records", "activity.detail", "activity.sources", "watchlist.status",
    "profile.get", "profile.photo", "wallet.summary", "wallet.transactions",
    "facilities.venues", "facilities.slots", "facilities.book", "facilities.orders", "facilities.order_cancel",
    "library.campuses", "library.floor", "library.layout", "library.image", "library.bookings", "library.book",
    "library.swap", "library.action",
    "rooms.campuses", "rooms.day", "rooms.range", "rooms.export",
    "fitness.years", "fitness.report",
    "notices.sources", "notices.update_subscriptions", "notices.feed", "notices.detail", "notices.open",
    "notices.set_read",
)


def register_student_extension():
    if CONTRACT.get("extensions", {}).get("student") == EXTENSION:
        return
    CONTRACT.setdefault("extensions", {})["student"] = EXTENSION
    ops = CONTRACT["operations"]
    record = _object({"record_id": ID, "feature_id": ID, "feature_label": STRING, "operation": STRING,
                      "status": STRING, "started_at": STRING}, additional=True)
    ops["activity.records"] = _read(
        {"features": STRINGS, "from_at": NULL_STRING, "to_at": NULL_STRING, "keyword": STRING, "cursor": CURSOR,
         "limit": LIMIT},
        _page(record, {"matching_total": INTEGER, "earliest_retained_at": NULL_STRING,
                       "retention_days": INTEGER, "retention_records": INTEGER}),
        optional={"features", "from_at", "to_at", "keyword", "cursor", "limit"})
    ops["activity.detail"] = _read({"record_id": ID}, {"record": ANY_OBJECT})
    ops["activity.sources"] = _read({}, {"sources": {"type": "array", "items": _object(
        {"id": ID, "label": STRING, "operations": STRINGS})}})
    status_item = _object({"task_id": ID, "state": STRING, "scheduler_alive": BOOL,
                           "configured_interval_seconds": NULL_NUMBER, "last_attempt_at": NULL_STRING,
                           "last_success_at": NULL_STRING, "next_scan_at": NULL_STRING,
                           "observed_interval_seconds": NULL_NUMBER, "current_capacity": NULL_INTEGER,
                           "current_enrolled": NULL_INTEGER, "last_error": NULL_STRING, "heartbeat_at": NULL_STRING,
                           "blocked_reason": NULL_STRING}, additional=True)
    ops["watchlist.status"] = _read({}, {"items": {"type": "array", "items": status_item},
                                         "scheduler_alive": BOOL, "heartbeat_at": NULL_STRING})

    person = _object({"role": STRING, "name": NULL_STRING, "phone": NULL_STRING, "office": NULL_STRING})
    ops["profile.get"] = _read({"force_refresh": BOOL}, {"profile": _object(
        {"name": NULL_STRING, "photo": _object({"available": BOOL, "reference": NULL_STRING}),
         "class_teacher": person, "counselor": person}, additional=True), "missing": STRINGS, "fetched_at": STRING},
        optional={"force_refresh"})
    image = {"reference": ID, "state": {"enum": ["loaded", "unavailable"]}, "mime": NULL_STRING,
             "data": NULL_STRING, "message": STRING}
    ops["profile.photo"] = _read({"reference": ID}, image)
    ops["library.image"] = _read({"reference": ID}, image)
    ops["wallet.summary"] = _read({"force_refresh": BOOL}, {"card": _object(
        {"identity_label": STRING, "balance_cents": INTEGER, "pending_amount_cents": INTEGER, "currency": STRING,
         "status": STRING, "card_type": NULL_STRING, "expire_date": NULL_STRING}, additional=True),
        "fetched_at": STRING}, optional={"force_refresh"})
    transaction = _object({"id": ID, "occurred_at": NULL_STRING, "raw_time": STRING, "amount_cents": INTEGER,
                           "balance_after_cents": INTEGER, "merchant": NULL_STRING, "type_name": NULL_STRING,
                           "description": NULL_STRING, "currency": STRING}, additional=True)
    ops["wallet.transactions"] = _read(
        {"from_date": NULL_DATE, "to_date": NULL_DATE, "keyword": STRING, "cursor": CURSOR, "limit": LIMIT},
        _page(transaction, {"total": INTEGER, "server_total": INTEGER, "scope": STRING}),
        optional={"from_date", "to_date", "keyword", "cursor", "limit"})

    venue = _object({"service_id": INTEGER, "name": STRING, "address": NULL_STRING, "rules": STRING,
                     "dates": STRINGS, "max_slots": INTEGER}, additional=True)
    ops["facilities.venues"] = _read({"cursor": CURSOR, "limit": LIMIT}, _page(venue, {"total": INTEGER}),
                                     optional={"cursor", "limit"})
    cell = _object({"area_id": INTEGER, "stock_id": INTEGER, "area_name": STRING, "time_slot": STRING,
                    "price": NUMBER, "status": {"enum": ["available", "locked", "unavailable"]}}, additional=True)
    ops["facilities.slots"] = _read({"service_id": INTEGER, "date": DATE},
                                    {"cells": {"type": "array", "items": cell}, "max_slots": INTEGER})
    selection = _object({"area_id": INTEGER, "stock_id": INTEGER})
    ops["facilities.book"] = _receipt({"service_id": INTEGER, "date": DATE, "selections": {
        "type": "array", "items": selection, "minItems": 1, "maxItems": 16}, "captcha": STRING, "acknowledged": ACK},
        optional=("captcha",))
    order = _object({"order_id": ID, "status": STRING, "amount": NUMBER, "allowed_actions": STRINGS,
                     "items": {"type": "array"}}, additional=True)
    ops["facilities.orders"] = _read({"cursor": CURSOR, "limit": LIMIT}, _page(order, {"total": INTEGER}),
                                     optional={"cursor", "limit"})
    ops["facilities.order_cancel"] = _receipt({"order_id": ID, "acknowledged": ACK})

    ops["library.campuses"] = _read({}, {"campuses": {"type": "array"}})
    ops["library.floor"] = _read({"campus_code": NULL_STRING, "floor_code": ID},
                                 {"areas": {"type": "array"}, "image": ANY_OBJECT}, optional={"campus_code"})
    seat = _object({"seat_id": ID, "status": {"enum": ["available", "reserved", "occupied", "away", "blocked",
                                                       "unknown"]}}, additional=True)
    ops["library.layout"] = _read({"area_code": ID}, {"seats": {"type": "array", "items": seat},
                                                      "image": ANY_OBJECT, "counts": ANY_OBJECT})
    booking = {"anyOf": [{"type": "null"}, _object({"seat_id": STRING, "area": STRING, "status_text": STRING,
                                                    "allowed_actions": STRINGS}, additional=True)]}
    ops["library.bookings"] = _read({"force_refresh": BOOL}, {"booking": booking}, optional={"force_refresh"})
    for name in ("book", "swap"):
        ops[f"library.{name}"] = _receipt({"seat_id": ID, "area_code": ID, "acknowledged": ACK})
    ops["library.action"] = _receipt({"booking_id": NULL_STRING, "action": {"enum": ["check_in", "cancel", "leave",
                                                                                    "return"]},
                                      "acknowledged": ACK}, optional=("booking_id",))

    ops["rooms.campuses"] = _read({}, {"campuses": {"type": "array"}})
    period = {"type": "integer", "minimum": 1, "maximum": 11}
    room = _object({"name": STRING, "capacity": NULL_INTEGER, "periods": {
        "type": "object", "additionalProperties": {"enum": ["free", "occupied", "unknown"]}}}, additional=True)
    ops["rooms.day"] = _read({"campus_code": STRING, "building_codes": STRINGS, "date": DATE, "force_refresh": BOOL},
                             {"snapshot_id": ID, "rows": {"type": "array", "items": room},
                              "failures": {"type": "array"}, "fetched_at": STRING, "cached": BOOL},
                             optional={"force_refresh"})
    ops["rooms.range"] = _read({"campus_code": STRING, "building_codes": STRINGS, "date": DATE,
                                "start_period": period, "end_period": period},
                               {"items": {"type": "array"}, "failures": {"type": "array"}})
    ops["rooms.export"] = _read({"snapshot_id": ID}, {"snapshot_id": ID, "date": STRING})

    ops["fitness.years"] = _read({}, {"items": {"type": "array", "items": _object(
        {"year_num": STRING, "name": STRING, "checked": BOOL})}})
    item = _object({"key": STRING, "name": STRING, "value": NULL_STRING, "unit": NULL_STRING, "score": NULL_NUMBER,
                    "grade": NULL_STRING, "status": {"enum": ["tested", "not_tested"]}}, additional=True)
    ops["fitness.report"] = _read({"year_num": STRING}, {"summary": ANY_OBJECT, "items": {"type": "array",
                                                                                         "items": item}})

    ops["notices.sources"] = _read({}, {"sources": {"type": "array"}, "poll_minutes": INTEGER, "desktop": BOOL})
    ops["notices.update_subscriptions"] = _receipt({"enabled": STRINGS, "rules": {
        "type": "object", "additionalProperties": STRINGS}, "poll_minutes": {"type": "integer", "minimum": 5,
                                                                             "maximum": 1440}, "desktop": BOOL},
        optional=("rules", "poll_minutes", "desktop"))
    notice = _object({"id": ID, "source_id": STRING, "source": STRING, "title": STRING,
                      "published_at": NULL_STRING, "read": BOOL}, additional=True)
    ops["notices.feed"] = _read({"source_ids": STRINGS, "from_date": NULL_DATE, "to_date": NULL_DATE,
                                 "keyword": STRING, "cursor": CURSOR, "limit": LIMIT},
                                _page(notice, {"total": INTEGER, "errors": {"type": "array"}, "unread": INTEGER}),
                                optional={"source_ids", "from_date", "to_date", "keyword", "cursor", "limit"})
    ops["notices.detail"] = _read({"id": ID}, {"notice": ANY_OBJECT})
    ops["notices.open"] = _receipt({"id": ID})
    ops["notices.set_read"] = _receipt({"id": ID, "read": BOOL})
    # The 1.0 fitness rows keep fractional scores (F02): widen the score to a number.
    fitness_item = ops["fitness.list"]["response"]["properties"]["items"]["items"]["properties"]
    for name in ("score", "value"):
        if name in fitness_item:
            fitness_item[name] = {"type": ["number", "null"]}
    watch = ops["watchlist.list"]["response"]
    watch["properties"]["items"]["items"]["additionalProperties"] = True
    watch["properties"]["meta"] = ANY_OBJECT
    _register_pages()


def _register_pages():
    """Live-only pages are part of every composition, so the offline app shows them too (X06)."""
    if "card" not in PAGES:
        from live_pages import register_live_pages
        register_live_pages()
    PAGES["card"]["title"] = "Campus card"
    PAGES["watchlist"]["live"] = True
    PAGES["watchlist"]["columns"] = ["course", "state", "interval_seconds", "observed_interval_seconds",
                                     "last_attempt_at", "last_success_at", "next_scan_at", "seats"]
