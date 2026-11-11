"""Build the English localization catalog from code and presentation metadata.

Run after adding or changing interface text. Keys are stable identifiers:
this script only ever adds keys or updates their English text.
"""

import ast
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "desktop_ui"
TARGET = ROOT / "locale.en.json"
sys.path[:0] = [str(ROOT), str(ROOT.parent)]
from desktop_ui.gateway import CONTRACT as contract, PAGES as pages  # noqa: E402
from registration_contract import register_registration_extension  # noqa: E402

register_registration_extension()  # Include the registration extension's pages and fields.
messages = {"page.home": "Overview", "page.settings": "Settings", "page.registration": "Registration"}
# Message tables written as dictionaries in the source use these key prefixes.
TABLE_PREFIXES = ("error.", "result.", "confirm.")


def strings(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


for path in [*sorted(SOURCE.glob("*.py")), ROOT / "registration.py", ROOT / "registration_contract.py"]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            function = getattr(node.func, "id", getattr(node.func, "attr", ""))
            args = node.args[1:] if function == "button" else node.args
            if function in ("tr", "tr_text", "button") and len(args) >= 2 and all(map(strings, args[:2])):
                messages[args[0].value] = args[1].value
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if strings(key) and strings(value) and key.value.startswith(TABLE_PREFIXES):
                    messages[key.value] = value.value

for key, page in pages.items():
    messages[f"page.{key}"] = page["title"]
    messages["group." + page["group"]] = page["group"]
    for action in page["actions"]:
        messages["action." + action["id"]] = action["label"]
    for action in page.get("disabled_actions", []):
        messages["action." + action["id"]] = action["label"]
        messages["reason." + action["id"]] = action["reason"]

for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
    messages["day." + day.lower()] = day
for name in ("Forest", "Ocean", "Indigo", "Plum", "Rust", "Graphite"):
    messages["accent." + name.lower()] = name
for group, names in (("density", ("compact", "comfortable", "spacious")), ("corners", ("square", "soft", "round"))):
    for name in names:
        messages[f"settings.{group}.{name}"] = name.capitalize()

labels = {
    "id": "ID", "plan_id": "Plan ID", "account_id": "Account ID", "section_id": "Section ID",
    "elapsed_ms": "Elapsed (ms)", "starts_at": "Starts at", "ends_at": "Ends at",
    "stage_ms": "Stage (ms)", "observed_interval_seconds": "Observed interval (s)",
    "confirm_section_id": "Exact section", "acknowledged": "I understand this sends one enrollment",
    "secret": "Passphrase", "open_only": "Open seats only", "hide_conflicts": "Hide conflicts",
    "interval_seconds": "Interval (seconds)",
}
fields = {"status", "period"}
for spec in contract["operations"].values():
    fields.update(spec["request"]["properties"])
    if "items" in spec["response"].get("properties", {}):
        fields.update(spec["response"]["properties"]["items"]["items"]["properties"])
for name in fields:
    messages["field." + name] = labels.get(name, name.replace("_", " ").capitalize())

# Keys are a stable interface for private locale files: never drop one that already shipped.
if TARGET.exists():
    for key, value in json.loads(TARGET.read_text(encoding="utf-8")).items():
        messages.setdefault(key, value)
TARGET.write_text(json.dumps(messages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(f"Wrote {len(messages)} keys to {TARGET.name}")
