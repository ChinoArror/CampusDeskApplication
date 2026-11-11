"""Registration workflow graphs: model, validation, compilation and plan preview (S13).

A workflow is a small directed graph saved in a versioned local format. It
has one Scheduled Start node, Try Section nodes (one exact teaching section
each), Condition nodes and End nodes. Edges connect a named output port to the
input port of another node.

`validate()` reports blocking diagnostics per node and port. `compile_plan()`
turns a valid graph into a deterministic plan that the runner follows. Both
are pure Python so they are testable without Qt or a service.
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

FORMAT = "campus-desk-workflow"
VERSION = 1
CAMPUS_TIMEZONE = ZoneInfo("Asia/Shanghai")

# Output ports per node type, in display order, with their labels.
TRY_OUTPUTS = (("verified", "Verified success"), ("full", "Full"), ("conflict", "Conflict"),
               ("credit", "Credit or requirement"), ("rejected", "Other rejection"))
CONDITION_OUTPUTS = (("true", "True"), ("false", "False"), ("unknown", "Unknown"))
NODE_TYPES = {
    "start": {"label": "Scheduled Start", "inputs": (), "outputs": (("next", "Start"),)},
    "try": {"label": "Try Section", "inputs": (("in", "Run"),), "outputs": TRY_OUTPUTS},
    "condition": {"label": "Condition", "inputs": (("in", "Check"),), "outputs": CONDITION_OUTPUTS},
    "end": {"label": "End", "inputs": (("in", "Finish"),), "outputs": ()},
}
# Outputs that must be connected; the others pause the run for review when left open.
REQUIRED_OUTPUTS = {"start": {"next"}, "try": {"verified"}, "condition": {"true", "false"}}
END_KINDS = {"completed": "Completed", "exhausted": "Alternatives exhausted", "review": "Review needed"}
METRICS = {"successes": "Confirmed successes in this run", "enrolled_credits": "Enrolled credits",
           "availability": "Known availability of a section"}
OPERATORS = (">=", "<=", "==")
MAX_NODES = 200


class WorkflowError(ValueError):
    pass


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def campus_instant(value: str | None) -> datetime | None:
    if not value:
        return None
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=CAMPUS_TIMEZONE)
    return stamp


def utc_iso(value: str | None) -> str | None:
    stamp = campus_instant(value)
    return stamp.astimezone(timezone.utc).isoformat() if stamp else None


def section_label(section: dict | None) -> str:
    if not section:
        return "No section chosen"
    parts = [str(section.get("course_number") or ""), str(section.get("course_name") or "")]
    head = " ".join(part for part in parts if part).strip() or str(section.get("class_id"))
    index = section.get("class_index")
    return f"{head} / Section {index}" if index else head


def node_title(node: dict) -> str:
    kind = node["type"]
    if kind == "try":
        return "Try " + section_label(node.get("section")) if node.get("section") else "Try a section"
    if kind == "end":
        return "End: " + (node.get("label") or END_KINDS.get(node.get("kind", "completed"), "Completed")).lower()
    if kind == "condition":
        metric = node.get("metric") or "successes"
        if metric == "availability":
            return f"If {node.get('section_id') or 'section'} has open seats"
        return f"If {METRICS[metric].lower()} {node.get('op', '>=')} {node.get('value', 1):g}"
    return NODE_TYPES[kind]["label"]


def new_workflow(name: str, account: str, term: str, batch: str) -> dict[str, Any]:
    start = {"id": new_id("start"), "type": "start", "x": 40, "y": 160, "start_at": None, "deadline": None,
             "keep_awake": True}
    return {"format": FORMAT, "version": VERSION, "id": new_id("wf"), "name": name.strip() or "Workflow",
            "account": account, "term": term, "batch": batch, "revision": 1, "state": "draft",
            "nodes": [start], "edges": [], "armed_revision": None, "created": None, "updated": None}


def load(data: Any) -> dict[str, Any]:
    """Validate the stored shape (not the graph semantics); refuse unsupported revisions."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise WorkflowError("This is not a Campus Desk workflow.")
    if data.get("version") != VERSION:
        raise WorkflowError(f"Workflow format version {data.get('version')} is not supported.")
    if not isinstance(data.get("nodes"), list) or not isinstance(data.get("edges"), list):
        raise WorkflowError("The workflow has no node or edge list.")
    if len(data["nodes"]) > MAX_NODES:
        raise WorkflowError("The workflow has too many nodes.")
    ids = set()
    for node in data["nodes"]:
        if not isinstance(node, dict) or node.get("type") not in NODE_TYPES or not isinstance(node.get("id"), str):
            raise WorkflowError("The workflow contains an invalid node.")
        if node["id"] in ids:
            raise WorkflowError("Two nodes share one identifier.")
        ids.add(node["id"])
        node.setdefault("x", 0)
        node.setdefault("y", 0)
    for edge in data["edges"]:
        if not isinstance(edge, dict) or not all(isinstance(edge.get(key), str)
                                                 for key in ("id", "source", "source_port", "target")):
            raise WorkflowError("The workflow contains an invalid edge.")
        edge.setdefault("target_port", "in")
    return data


def outputs_of(node: dict) -> tuple[tuple[str, str], ...]:
    return NODE_TYPES[node["type"]]["outputs"]


def port_label(node: dict, port: str) -> str:
    return dict(outputs_of(node)).get(port) or dict(NODE_TYPES[node["type"]]["inputs"]).get(port) or port


def connect(graph: dict, source: str, port: str, target: str) -> dict:
    """Return a copy of the graph with `source.port -> target.in` (replacing that port's edge)."""
    graph = copy.deepcopy(graph)
    nodes = {node["id"]: node for node in graph["nodes"]}
    if source not in nodes or target not in nodes:
        raise WorkflowError("Both nodes must exist.")
    if port not in dict(outputs_of(nodes[source])):
        raise WorkflowError(f"{node_title(nodes[source])} has no output named {port}.")
    if not NODE_TYPES[nodes[target]["type"]]["inputs"]:
        raise WorkflowError(f"{node_title(nodes[target])} has no input port.")
    if source == target:
        raise WorkflowError("A node cannot lead to itself.")
    graph["edges"] = [edge for edge in graph["edges"] if not (edge["source"] == source and edge["source_port"] == port)]
    graph["edges"].append({"id": new_id("edge"), "source": source, "source_port": port, "target": target,
                           "target_port": "in"})
    return graph


def disconnect(graph: dict, source: str, port: str) -> dict:
    graph = copy.deepcopy(graph)
    graph["edges"] = [edge for edge in graph["edges"] if not (edge["source"] == source and edge["source_port"] == port)]
    return graph


def remove_node(graph: dict, node_id: str) -> dict:
    graph = copy.deepcopy(graph)
    graph["nodes"] = [node for node in graph["nodes"] if node["id"] != node_id]
    graph["edges"] = [edge for edge in graph["edges"] if node_id not in (edge["source"], edge["target"])]
    return graph


def validate(graph: dict, *, current_batch: str | None = None, now: datetime | None = None) -> list[dict]:
    """Blocking (`error`) and advisory (`warning`) diagnostics, each tied to a node and port."""
    issues: list[dict] = []

    def issue(level, node, port, message):
        issues.append({"level": level, "node": node, "port": port, "message": message})

    nodes = {node["id"]: node for node in graph["nodes"]}
    starts = [node for node in graph["nodes"] if node["type"] == "start"]
    if len(starts) != 1:
        issue("error", starts[1]["id"] if len(starts) > 1 else None, None,
              "A workflow needs exactly one Scheduled Start node.")
    outgoing: dict[tuple[str, str], list[dict]] = {}
    for edge in graph["edges"]:
        source, target = nodes.get(edge["source"]), nodes.get(edge["target"])
        if source is None or target is None:
            issue("error", edge["source"] if source else None, edge["source_port"], "An edge points to a missing node.")
            continue
        if edge["source_port"] not in dict(outputs_of(source)):
            issue("error", source["id"], edge["source_port"], f"{node_title(source)} has no output named "
                                                             f"{edge['source_port']}.")
        if edge.get("target_port", "in") not in dict(NODE_TYPES[target["type"]]["inputs"]):
            issue("error", target["id"], edge.get("target_port"), f"{node_title(target)} cannot accept a connection.")
        outgoing.setdefault((source["id"], edge["source_port"]), []).append(edge)
    for (node_id, port), edges in outgoing.items():
        if len(edges) > 1:
            issue("error", node_id, port, f"{port_label(nodes[node_id], port)} leads to more than one node.")
    for node in graph["nodes"]:
        kind = node["type"]
        for port, label in outputs_of(node):
            if (node["id"], port) in outgoing:
                continue
            if port in REQUIRED_OUTPUTS.get(kind, set()):
                issue("error", node["id"], port, f"Connect {label} to the next node or to an End.")
            elif kind == "try":
                issue("warning", node["id"], port, f"{label} is not connected; that outcome pauses for review.")
            elif kind == "condition" and port == "unknown":
                issue("warning", node["id"], port, "Unknown is not connected; an unknown value pauses for review.")
        if kind == "try":
            section = node.get("section") or {}
            if not section.get("class_id"):
                issue("error", node["id"], None, "Choose an exact teaching section for this node.")
            elif current_batch and section.get("batch") and section["batch"] != current_batch:
                issue("error", node["id"], None, f"This section was saved in round {section['batch']}. "
                                                 "Match it again in the current round before arming.")
            if section.get("read_only"):
                issue("error", node["id"], None, "University timetable entries are read-only.")
        elif kind == "condition":
            metric = node.get("metric")
            if metric not in METRICS:
                issue("error", node["id"], None, "Choose what this condition checks.")
            elif metric == "availability" and not node.get("section_id"):
                issue("error", node["id"], None, "Choose the section whose availability is checked.")
            elif metric != "availability" and (node.get("op") not in OPERATORS or
                                               not isinstance(node.get("value"), (int, float))):
                issue("error", node["id"], None, "Choose a comparison and a number.")
        elif kind == "start":
            start, deadline = campus_instant(node.get("start_at")), campus_instant(node.get("deadline"))
            if start is None:
                issue("error", node["id"], None, "Set the start date and time (Asia/Shanghai).")
            if start and deadline and deadline <= start:
                issue("error", node["id"], None, "The deadline must be after the start.")
            if start and now and deadline and deadline <= now:
                issue("error", node["id"], None, "The deadline has already passed.")
    if len(starts) == 1:
        reached, stack = set(), [starts[0]["id"]]
        while stack:
            current = stack.pop()
            if current in reached:
                continue
            reached.add(current)
            stack.extend(edge["target"] for edge in graph["edges"] if edge["source"] == current
                         and edge["target"] in nodes)
        for node in graph["nodes"]:
            if node["id"] not in reached:
                issue("error", node["id"], None, f"{node_title(node)} cannot be reached from the start.")
        cycle = _find_cycle(graph, nodes)
        if cycle:
            issue("error", cycle[0], None, "The workflow contains a loop: " +
                  " → ".join(node_title(nodes[node_id]) for node_id in cycle) + ".")
        if not any(node["type"] == "end" for node in graph["nodes"] if node["id"] in reached):
            issue("error", starts[0]["id"], None, "Add an End node so finished runs have an explicit path.")
        if not any(node["type"] == "try" for node in graph["nodes"] if node["id"] in reached):
            issue("error", starts[0]["id"], None, "Add at least one Try Section node.")
    return issues


def _find_cycle(graph, nodes):
    state: dict[str, int] = {}
    path: list[str] = []

    def visit(node_id):
        state[node_id] = 1
        path.append(node_id)
        for edge in sorted(graph["edges"], key=lambda item: (item["source"], item["source_port"])):
            if edge["source"] != node_id or edge["target"] not in nodes:
                continue
            target = edge["target"]
            if state.get(target) == 1:
                return path[path.index(target):] + [target]
            if state.get(target) is None:
                found = visit(target)
                if found:
                    return found
        path.pop()
        state[node_id] = 2
        return None

    for node_id in sorted(nodes):
        if state.get(node_id) is None:
            found = visit(node_id)
            if found:
                return found
    return None


def blocking(issues: list[dict]) -> list[dict]:
    return [item for item in issues if item["level"] == "error"]


def compile_plan(graph: dict, **validation) -> dict[str, Any]:
    """A deterministic, frozen execution plan. Raises WorkflowError when the graph is invalid."""
    errors = blocking(validate(graph, **validation))
    if errors:
        raise WorkflowError(errors[0]["message"])
    nodes = {node["id"]: node for node in graph["nodes"]}
    start = next(node for node in graph["nodes"] if node["type"] == "start")
    routes = {node_id: {} for node_id in nodes}
    for edge in graph["edges"]:
        routes[edge["source"]][edge["source_port"]] = edge["target"]
    order, seen, queue = [], set(), [start["id"]]
    while queue:  # Breadth-first from the start, ports in their declared order: deterministic.
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        order.append(current)
        for port, _label in outputs_of(nodes[current]):
            if port in routes[current]:
                queue.append(routes[current][port])
    steps = {}
    for node_id in order:
        node = nodes[node_id]
        step = {"id": node_id, "type": node["type"], "title": node_title(node), "routes": dict(routes[node_id])}
        if node["type"] == "try":
            step["section"] = dict(node["section"])
            step["busy_retries"] = int(node.get("busy_retries", 1))
        elif node["type"] == "condition":
            step.update({key: node.get(key) for key in ("metric", "op", "value", "section_id")})
        elif node["type"] == "end":
            step["kind"] = node.get("kind", "completed")
            step["label"] = node.get("label") or END_KINDS[step["kind"]]
        else:
            step.update(start_at=utc_iso(node.get("start_at")), deadline=utc_iso(node.get("deadline")),
                        keep_awake=bool(node.get("keep_awake", True)))
        steps[node_id] = step
    return {"workflow": graph["id"], "revision": graph["revision"], "start": start["id"], "order": order,
            "steps": steps, "start_at": steps[start["id"]]["start_at"], "deadline": steps[start["id"]]["deadline"],
            "keep_awake": steps[start["id"]]["keep_awake"],
            "sections": [steps[node_id]["section"]["class_id"] for node_id in order if steps[node_id]["type"] == "try"]}


def preview(plan: dict, device_zone=None) -> list[str]:
    """Readable effective plan: normal order first, then each fallback condition."""
    steps = plan["steps"]
    start = steps[plan["start"]]
    when = campus_instant(start["start_at"]).astimezone(CAMPUS_TIMEZONE)
    lines = [f"Starts {when:%Y-%m-%d %H:%M:%S} Asia/Shanghai"]
    if device_zone is not None:
        local = when.astimezone(device_zone)
        if local.utcoffset() != when.utcoffset():
            lines[0] += f" ({local:%Y-%m-%d %H:%M:%S} on this device)"
    if start["deadline"]:
        lines.append(f"Stops trying at {campus_instant(start['deadline']).astimezone(CAMPUS_TIMEZONE):%Y-%m-%d %H:%M:%S}"
                     " Asia/Shanghai")
    labels = dict(TRY_OUTPUTS) | dict(CONDITION_OUTPUTS) | {"next": "Start"}
    normal, current, seen = [], start["routes"].get("next"), set()
    while current and current not in seen:  # The path when every attempt succeeds.
        seen.add(current)
        step = steps[current]
        normal.append(step["title"])
        current = step["routes"].get("verified") or step["routes"].get("true")
    lines.append("Normal order: " + " → ".join(normal))
    for node_id in plan["order"]:
        step = steps[node_id]
        if step["type"] not in ("try", "condition"):
            continue
        for port, target in step["routes"].items():
            if port in ("verified", "true"):
                continue
            lines.append(f"{step['title']} — {labels[port]} → {steps[target]['title']}")
        if step["type"] == "try":
            open_ports = [label for port, label in TRY_OUTPUTS if port not in step["routes"]]
            if open_ports:
                lines.append(f"{step['title']} — {', '.join(open_ports)} → pause for review")
            lines.append(f"{step['title']} — Uncertain → pause and reconcile before any later write")
        elif "unknown" not in step["routes"]:
            lines.append(f"{step['title']} — Unknown → pause for review")
    return lines


def migrate_queue(queue_task: dict, account: str, term: str, batch: str) -> dict[str, Any] | None:
    """Turn the older single queue into an unarmed workflow with the same sections and order."""
    candidates = sorted(queue_task.get("candidates") or [], key=lambda item: item.get("priority", 0))
    if not candidates:
        return None
    workflow = new_workflow("Migrated queue", account, term, batch)
    start = workflow["nodes"][0]
    start["start_at"] = queue_task.get("start_at")
    start["deadline"] = queue_task.get("end_at")
    start["keep_awake"] = queue_task.get("prevent_sleep", True)
    groups: dict[str, list[dict]] = {}
    for item in candidates:
        groups.setdefault(item.get("course_number") or item["class_id"], []).append(item)
    previous, previous_port = start["id"], "next"
    exhausted = {"id": new_id("end"), "type": "end", "kind": "exhausted", "label": "Alternatives exhausted",
                 "x": 0, "y": 0}
    completed = {"id": new_id("end"), "type": "end", "kind": "completed", "label": "Completed", "x": 0, "y": 0}
    column = 1
    last_success_sources: list[str] = []
    for course_index, group in enumerate(groups.values()):
        heads = []
        for row, item in enumerate(group):
            node = {"id": new_id("try"), "type": "try", "section": dict(item, batch=batch),
                    "x": 40 + column * 280, "y": 60 + row * 200, "busy_retries": 1}
            workflow["nodes"].append(node)
            heads.append(node)
        for index, node in enumerate(heads):
            if index + 1 < len(heads):
                workflow["edges"].append({"id": new_id("edge"), "source": node["id"], "source_port": "full",
                                          "target": heads[index + 1]["id"], "target_port": "in"})
        for source in last_success_sources or [previous]:
            port = "verified" if last_success_sources else previous_port
            workflow["edges"].append({"id": new_id("edge"), "source": source, "source_port": port,
                                      "target": heads[0]["id"], "target_port": "in"})
        workflow["edges"].append({"id": new_id("edge"), "source": heads[-1]["id"], "source_port": "full",
                                  "target": exhausted["id"], "target_port": "in"})
        last_success_sources = [node["id"] for node in heads]
        column += 1
    for source in last_success_sources:
        workflow["edges"].append({"id": new_id("edge"), "source": source, "source_port": "verified",
                                  "target": completed["id"], "target_port": "in"})
    completed.update(x=40 + column * 280, y=60)
    exhausted.update(x=40 + column * 280, y=260)
    workflow["nodes"] += [completed, exhausted]
    workflow["migrated_from"] = "queue"
    return workflow


def default_deadline(start_at: str, minutes: int = 30) -> str:
    return (campus_instant(start_at) + timedelta(minutes=minutes)).isoformat()
