"""Additional original MyToolbox features exposed through the English workspace."""

from copy import deepcopy

from desktop_ui.gateway import CONTRACT, PAGES


def register_live_pages():
    if "card" in PAGES:
        return  # Idempotent: the owner launcher and the student-services extension both call this.
    operations = CONTRACT["operations"]
    paging = operations["favorites.list"]
    record_id = {"type": "string", "minLength": 1}
    for key, title, group, icon, columns, filters in (
        ("exams", "Exams", "Study", "calendar", ("course", "term", "meeting", "room", "seat"), ("term",)),
        ("checkins", "Check-in history", "Study", "attendance", ("occurred_at", "location", "status"), ()),
        ("card", "Campus card details", "Student services", "wallet",
         ("name", "balance", "pending_amount", "expiry", "status"), ()),
    ):
        PAGES[key] = {"title": title, "group": group, "icon": icon, "columns": list(columns),
                      "fields": [(name, "text") for name in filters], "actions": []}
        contract = deepcopy(paging)
        for name in filters:
            contract["request"]["properties"][name] = {"type": "string"}
            contract["request"]["required"].append(name)
        item = contract["response"]["properties"]["items"]["items"]
        item["properties"] = {"id": record_id, **{name: {"type": "string"} for name in columns}}
        for name in ("balance", "pending_amount"):
            if name in columns:
                item["properties"][name] = {"type": "number"}
        item["required"] = ["id", *columns]
        operations[key + ".list"] = contract

    PAGES["calendar"]["actions"].append({"id": "calendar.open", "label": "Open official calendar", "icon": "open",
                                         "selected": "id", "fields": []})
    operations["calendar.open"] = deepcopy(operations["learning.open"])
