"""Versioned registration extension of the Campus Desk contract (extension 1.1).

Version 1.0 operations keep their names, required keys and meaning. This
extension only adds:

- optional request keys (catalog `filters` and `sort`, withdrawal filters);
- optional response keys (extra section, result and activity fields, and a
  `meta` object on some list pages);
- new operations listed in NEW_OPERATIONS.

One deliberate widening: catalog `capacity`, `enrolled` and `credits`, and
enrolled/withdrawal `credits`, accept null. REQUIREMENTS.md requires a missing
number to stay unknown rather than become zero, which the 1.0 integer types
could not express. A 1.0 provider that always sends numbers still validates.

`register_registration_extension()` is idempotent and is called by the
fixture launcher, the owner launcher and the tests.
"""

from copy import deepcopy

from desktop_ui.gateway import CONTRACT, PAGES

EXTENSION = "registration-1.1"
STRING = {"type": "string"}
NULLABLE_STRING = {"type": ["string", "null"]}
NULLABLE_NUMBER = {"type": ["number", "null"]}
NULLABLE_INTEGER = {"type": ["integer", "null"], "minimum": 0}
NULLABLE_BOOL = {"type": ["boolean", "null"]}
BOOL = {"type": "boolean"}
DATE = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}
ID = {"type": "string", "minLength": 1}
OBJECT = {"type": "object"}
SORTS = ["default", "course", "teacher", "seats", "credits"]

NEW_OPERATIONS = (
    "registration.context", "registration.options", "registration.health", "registration.reconcile",
    "catalog.details", "catalog.history", "catalog.presets", "catalog.save_preset", "catalog.rename_preset",
    "catalog.delete_preset", "queue.test_enrollment", "preferences.update", "lists.restore",
    "registration.export", "registration.import", "plans.copy_to_queue",
    # S13 preselection pool and registration workflows.
    "pool.list", "pool.add", "pool.remove", "workflow.list", "workflow.get", "workflow.create", "workflow.save",
    "workflow.rename", "workflow.delete", "workflow.validate", "workflow.arm", "workflow.disarm", "workflow.stop",
    "workflow.dry_run", "workflow.start_late", "workflow.resume", "workflow.rematch", "workflow.run_state",
    # VPN-01 WebVPN address conversion (no network request).
    "webvpn.encode", "webvpn.decode",
)


def _list_operation(item_properties, extra_request=None):
    base = deepcopy(CONTRACT["operations"]["favorites.list"])
    base["request"]["properties"].update(extra_request or {})
    item = base["response"]["properties"]["items"]["items"]
    item["properties"] = {"id": ID, **item_properties}
    item["required"] = ["id", *item_properties]
    item["additionalProperties"] = True
    base["response"]["properties"]["meta"] = OBJECT
    return base


def _object(properties, required=None, additional=False):
    return {"type": "object", "properties": properties, "required": list(properties if required is None else required),
            "additionalProperties": additional}


def _receipt_operation(request_properties, optional=()):
    receipt = deepcopy(CONTRACT["operations"]["favorites.remove"]["response"])
    request = _object(request_properties, [name for name in request_properties if name not in optional])
    return {"request": request, "response": receipt}


def _widen_items(operation, properties, nullable=()):
    item = CONTRACT["operations"][operation]["response"]["properties"]["items"]["items"]
    for name in nullable:
        item["properties"][name] = {"type": [item["properties"][name]["type"], "null"],
                                    **({"minimum": 0} if "minimum" in item["properties"][name] else {})}
    item["properties"].update(properties)
    CONTRACT["operations"][operation]["response"]["properties"]["meta"] = OBJECT


def register_registration_extension():
    operations = CONTRACT["operations"]
    if CONTRACT.get("extensions", {}).get("registration") == EXTENSION:
        return
    CONTRACT.setdefault("extensions", {})["registration"] = EXTENSION

    catalog = operations["catalog.list"]["request"]["properties"]
    catalog["filters"] = {"type": "object", "additionalProperties": {"type": "string"}}
    catalog["sort"] = {"enum": SORTS}
    _widen_items("catalog.list", {
        "category_id": STRING, "department": STRING, "nature": STRING, "course_kind": STRING,
        "hours": NULLABLE_NUMBER, "remaining": NULLABLE_INTEGER, "full": NULLABLE_BOOL,
        "conflict_state": {"enum": ["yes", "no", "unknown"]}, "availability": STRING,
        "need_book": NULLABLE_BOOL, "has_test": NULLABLE_BOOL, "chosen": NULLABLE_BOOL, "read_only": BOOL,
        "fetched_at": STRING, "batch": STRING, "unreadable_meeting": STRING,
    }, nullable=("capacity", "enrolled", "credits"))
    _widen_items("activity.list", {
        "run_id": STRING, "run_summary": STRING, "run_state": STRING, "run_kind": STRING,
        "completed": {"type": "integer"}, "total": {"type": "integer"}, "started_at": STRING,
        "finished_at": NULLABLE_STRING, "stage_ms": NULLABLE_NUMBER, "total_ms": {"type": "integer"},
    })
    _widen_items("enrolled.list", {"round": STRING, "rank": NULLABLE_INTEGER, "state": STRING,
                                   "withdraw_reason": STRING}, nullable=("credits",))
    withdrawals = operations["withdrawals.list"]["request"]["properties"]
    withdrawals.update(from_date=DATE, to_date=DATE, operation=STRING)
    _widen_items("withdrawals.list", {"teacher": STRING, "operator": STRING, "credits": NULLABLE_NUMBER,
                                      "campus": STRING, "time_known": BOOL, "original_time": STRING})
    _widen_items("preview.list", {"conflicts_with": STRING, "source": STRING})
    operations["preview.list"]["request"]["properties"]["include_candidates"] = {
        "type": "boolean", "default": False,
        "description": "Include queued and watched sections as planning overlays.",
    }
    _widen_items("preferences.list", {"warnings": STRING})
    _widen_items("watchlist.list", {"observed_interval_seconds": NULLABLE_NUMBER})

    operations["registration.context"] = {"request": _object({}), "response": _object({
        "account": STRING, "term": STRING, "batch": STRING, "batch_name": STRING, "can_select": BOOL,
        "closed_reason": STRING, "fetched_at": STRING, "server_offset_seconds": {"type": "number"},
        "categories": {"type": "array", "items": _object({
            "id": ID, "label": STRING, "server_label": STRING, "enabled": BOOL, "read_only": BOOL,
            "reason": STRING})}})}
    operations["registration.options"] = {"request": _object({"category": STRING}), "response": _object({
        "category": STRING,
        "filters": {"type": "array", "items": _object({
            "name": ID, "label": STRING, "free_text": BOOL,
            "choices": {"type": "array", "items": _object({"value": STRING, "label": STRING})}})},
        "sorts": {"type": "array", "items": _object({"value": STRING, "label": STRING})}})}
    operations["registration.health"] = {"request": _object({"force": BOOL}, []), "response": _object({
        "state": STRING, "deduplicated": BOOL, "last_success": NULLABLE_STRING})}
    operations["registration.reconcile"] = {"request": _object({}), "response": _object({
        "resolved": {"type": "array", "items": _object({"op_id": STRING, "class_id": STRING, "state": STRING,
                                                        "flow": STRING}, additional=True)}})}
    operations["catalog.details"] = {"request": _object({"section_id": ID}), "response": _object({
        "section_id": STRING, "fields": {"type": "array", "items": _object({"name": STRING, "value": STRING})}})}
    query_item = {"label": STRING, "query": OBJECT, "time": STRING}
    operations["catalog.history"] = _list_operation(query_item)
    operations["catalog.presets"] = _list_operation(query_item)
    operations["catalog.save_preset"] = _receipt_operation({"name": STRING, "query": OBJECT, "id": STRING},
                                                           optional=("id",))
    operations["catalog.rename_preset"] = _receipt_operation({"id": ID, "name": STRING})
    operations["catalog.delete_preset"] = _receipt_operation({"id": ID})
    operations["queue.test_enrollment"] = _receipt_operation({"section_id": ID, "confirm_section_id": STRING,
                                                              "acknowledged": BOOL})
    operations["preferences.update"] = _receipt_operation({"id": ID, "rank": {"type": "integer", "minimum": 1}})
    operations["lists.restore"] = _receipt_operation({"list": {"enum": ["favorites", "preferences"]},
                                                      "record": OBJECT, "position": {"type": "integer", "minimum": 0}})
    operations["plans.copy_to_queue"] = _receipt_operation({"id": ID})
    operations["registration.export"] = {"request": _object({}), "response": _object({
        "format": STRING, "version": {"type": "integer"}, "batch": STRING, "entries": {"type": "array"}},
        additional=True)}
    operations["registration.import"] = _receipt_operation({"bundle": OBJECT})

    _register_workflow_operations()
    _register_pages()


def _register_workflow_operations():
    """S13: graph documents are validated by app.selection.workflow; the contract checks the envelope."""
    operations = CONTRACT["operations"]
    integer = {"type": "integer", "minimum": 1}
    document = {"type": "object"}
    operations["pool.list"] = _list_operation({"section_id": ID, "code": STRING, "course": STRING,
                                               "section": STRING, "teacher": STRING, "state": STRING})
    operations["pool.add"] = _receipt_operation({"section_id": ID})
    operations["pool.remove"] = _receipt_operation({"id": ID})
    operations["workflow.list"] = {"request": _object({}), "response": _object({
        "items": {"type": "array", "items": _object({"id": ID, "name": STRING, "state": STRING},
                                                    additional=True)},
        "next_cursor": NULLABLE_STRING, "total": {"type": "integer", "minimum": 0}})}
    operations["workflow.get"] = {"request": _object({"id": ID}), "response": _object({
        "workflow": document, "diagnostics": {"type": "array"}, "preview": {"type": "array"},
        "run": {"type": ["object", "null"]}, "summary": document})}
    operations["workflow.create"] = _receipt_operation({"name": STRING})
    operations["workflow.save"] = _receipt_operation({"id": ID, "revision": integer, "graph": document})
    operations["workflow.rename"] = _receipt_operation({"id": ID, "name": STRING})
    operations["workflow.delete"] = _receipt_operation({"id": ID})
    operations["workflow.validate"] = {"request": _object({"graph": document}), "response": _object({
        "diagnostics": {"type": "array"}, "preview": {"type": "array"}})}
    operations["workflow.arm"] = _receipt_operation({"id": ID, "revision": integer})
    for name in ("disarm", "stop", "start_late", "resume"):
        operations[f"workflow.{name}"] = _receipt_operation({"id": ID})
    operations["workflow.dry_run"] = {"request": _object({"id": ID, "simulate": {
        "type": "object", "additionalProperties": {"type": "string"}}}, ["id"]),
        "response": _object({"run": document})}
    operations["workflow.rematch"] = _receipt_operation({"id": ID, "node_id": ID})
    operations["workflow.run_state"] = {"request": _object({"id": ID}), "response": _object({
        "run": {"type": ["object", "null"]}, "state": STRING})}
    for name in ("encode", "decode"):
        operations[f"webvpn.{name}"] = {"request": _object({"url": {"type": "string", "maxLength": 8192}}),
                                        "response": _object({"url": STRING, "gateway": STRING})}


def _register_pages():
    catalog = PAGES["catalog"]
    catalog["fields"] = [["category", "choice"], ["min_credits", "num?"], ["max_credits", "num?"],
                         ["open_only", "bool"], ["hide_conflicts", "bool"]]
    catalog["columns"] = [*catalog["columns"], "remaining", "availability"]
    # S13: catalog sections go to the preselection pool, which is a local save only.
    catalog["actions"] = [{"id": "pool.add", "label": "Add to registration queue", "icon": "pool",
                           "selected": "section_id", "fields": []} if action["id"] == "queue.add" else action
                          for action in catalog["actions"]]
    PAGES["queue"]["icon"] = "workflow"
    PAGES["activity"]["group_by"] = "run_id"
    PAGES["activity"]["live"] = True
    PAGES["activity"]["columns"] = ["stage", "section_id", "status", "stage_ms", "elapsed_ms", "message"]
    queue_actions = PAGES["queue"]["actions"]
    for action in queue_actions:
        if action["id"] == "queue.test":
            action["label"] = "Check connection (read-only)"
    if not any(action["id"] == "queue.test_enrollment" for action in queue_actions):
        queue_actions.insert(2, {"id": "queue.test_enrollment", "label": "Test enrollment", "icon": "send",
                                 "selected": "section_id", "fields": [["confirm_section_id", "choice"],
                                                                      ["acknowledged", "bool"]]})
    PAGES["withdrawals"]["fields"] = [["from_date", "date?"], ["to_date", "date?"], ["operation", "text"]]
    PAGES["withdrawals"]["columns"] = ["course", "teacher", "requested_at", "status", "operator", "credits", "message"]
    PAGES["enrolled"]["columns"] = ["code", "course", "teacher", "credits", "meeting", "rank", "state", "can_withdraw"]
    PAGES["preferences"]["columns"] = ["course", "rank", "status", "warnings"]
    prefs = PAGES["preferences"]["actions"]
    if not any(action["id"] == "preferences.update" for action in prefs):
        prefs.insert(0, {"id": "preferences.update", "label": "Change rank", "icon": "edit", "selected": "id",
                         "fields": [["rank", "int"]]})
    # Shown as permanently disabled controls with their reason; no operation is registered for them.
    PAGES["preferences"]["disabled_actions"] = [
        {"id": "preferences.submit_remote", "label": "Submit to first stage", "icon": "send",
         "reason": "Remote first-stage submission and exchange stay disabled until the account owner "
                   "verifies an open first-stage round."},
        {"id": "preferences.exchange_remote", "label": "Exchange preference", "icon": "reset",
         "reason": "Remote first-stage submission and exchange stay disabled until the account owner "
                   "verifies an open first-stage round."},
    ]
    PAGES["watchlist"]["columns"] = ["course", "interval_seconds", "observed_interval_seconds", "enabled",
                                     "status", "last_checked_at"]
    PAGES["preview"]["columns"] = [*PAGES["preview"]["columns"], "conflicts_with"]
    plans = PAGES["plans"]["actions"]
    if not any(action["id"] == "plans.copy_to_queue" for action in plans):
        plans.append({"id": "plans.copy_to_queue", "label": "Copy to queue (paused)", "icon": "queue",
                      "selected": "id", "fields": []})
