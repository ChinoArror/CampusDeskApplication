"""Readable record summaries: a title plus compact, wrapping metadata tags (UI-09).

`detail_tags` turns one contract row into short tags such as
"MATH-101 · Section A", "Monday · Periods 3–4 · Room 301" or "4 credits".
Field prefixes, technical identifiers, raw round codes and empty values are
left out of the summary; the row itself keeps every identifier for routing
and verification. Meeting text that is not in the synthetic English format
(for example authentic upstream text at runtime) is shown unchanged.
"""

from __future__ import annotations

import re

from PyQt5.QtCore import QPoint, QRect, QSize, Qt
from PyQt5.QtWidgets import QLabel, QLayout, QSizePolicy, QWidgetItem

DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday",
        "Sat": "Saturday", "Sun": "Sunday"}
MEETING = re.compile(r"^(?P<weeks>\d+(?:-\d+)?)(?: (?P<parity>odd|even))? weeks (?P<day>Mon|Tue|Wed|Thu|Fri|Sat|Sun) "
                     r"(?P<periods>\d+(?:-\d+)?) periods?(?: (?P<room>.+))?$")
# Fields that never appear as tags: identifiers, bookkeeping and values shown in the title.
SKIP = {"id", "course_id", "section_id", "category_id", "batch", "round", "fetched_at", "availability", "full",
        "conflict_state", "run_id", "run_kind", "run_state", "total_ms", "completed", "total", "time_known",
        "code", "course", "section", "remaining", "capacity", "enrolled", "conflict", "read_only", "chosen",
        "need_book", "has_test", "unreadable_meeting", "hours", "department", "nature", "course_kind"}
STATE_FIELDS = ("status", "state", "run_summary")
POSITIVE = {"verified", "completed", "available", "selected", "enrolled", "armed", "open", "yes"}
CAUTION = {"full", "conflict", "needs review", "paused", "pending", "waiting", "unknown availability"}


def dash(text: str) -> str:
    return text.replace("-", "–")


def meeting_tags(text: str) -> list[str]:
    """'1-16 weeks Mon 1-2 periods Room 101' -> ['Monday · Periods 1–2 · Room 101 · Weeks 1–16']."""
    tags = []
    for part in [segment.strip() for segment in str(text or "").split(";") if segment.strip()]:
        match = MEETING.match(part)
        if not match:
            tags.append(part)
            continue
        weeks = "Weeks " + dash(match["weeks"]) + (f" ({match['parity']})" if match["parity"] else "")
        pieces = [DAYS[match["day"]], "Periods " + dash(match["periods"])]
        if match["room"]:
            pieces.append(match["room"])
        pieces.append(weeks)
        tags.append(" · ".join(pieces))
    return tags


def plural(count, word, many=None):
    return f"{count} {word if count == 1 else (many or word + 's')}"


def detail_tags(tr, row: dict, display, label_for) -> list[tuple[str, str]]:
    """(text, tone) tags for a record; tone is '', 'positive', 'caution' or 'muted'."""
    tags: list[tuple[str, str]] = []
    if row.get("code") and row.get("section"):
        tags.append((f"{row['code']} · Section {row['section']}", ""))
    if row.get("teacher"):
        tags.append((str(row["teacher"]), ""))
    for meeting in meeting_tags(row.get("meeting") or row.get("place") or ""):
        tags.append((meeting, ""))
    if isinstance(row.get("credits"), (int, float)):
        tags.append((f"{row['credits']:g} credit" + ("" if row["credits"] == 1 else "s"), ""))
    if row.get("capacity") is not None and row.get("enrolled") is not None:
        tags.append((f"{row['enrolled']} of {row['capacity']} seats taken", "muted"))
    for name in STATE_FIELDS:
        value = row.get(name)
        if isinstance(value, str) and value:
            word = value.casefold()
            tone = "positive" if word in POSITIVE else "caution" if word in CAUTION else ""
            tags.append((value, tone))
    if row.get("category"):
        tags.append((str(row["category"]), "muted"))
    for name, value in row.items():
        if name in SKIP or name in STATE_FIELDS or name.endswith(("_id", "_ids")) or name in (
                "teacher", "meeting", "place", "credits", "category"):
            continue
        if value in (None, "", [], False):
            continue
        text = display(tr, value, name)
        if not text or text == tr("value.empty", "Not set"):
            continue
        if value is True:
            tags.append((label_for(tr, name), "muted"))
        else:
            tags.append((f"{label_for(tr, name)}: {text}", "muted"))
    seen, unique = set(), []
    for text, tone in tags:
        if text not in seen:
            seen.add(text)
            unique.append((text, tone))
    return unique


class FlowLayout(QLayout):
    """Left-to-right layout that wraps its items onto new lines."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802 - Qt naming
        self.items.append(item)

    def addWidget(self, widget):  # noqa: N802 - Qt naming
        self.addChildWidget(widget)
        self.addItem(QWidgetItem(widget))

    def count(self):
        return len(self.items)

    def itemAt(self, index):  # noqa: N802 - Qt naming
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):  # noqa: N802 - Qt naming
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):  # noqa: N802 - Qt naming
        return Qt.Orientations(0)

    def hasHeightForWidth(self):  # noqa: N802 - Qt naming
        return True

    def heightForWidth(self, width):  # noqa: N802 - Qt naming
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):  # noqa: N802 - Qt naming
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def sizeHint(self):  # noqa: N802 - Qt naming
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802 - Qt naming
        size = QSize()
        for item in self.items:
            size = size.expandedTo(QSize(min(item.sizeHint().width(), 160), item.sizeHint().height()))
        return size

    def _arrange(self, rect, apply):
        x, y, line = rect.x(), rect.y(), 0
        spacing = self.spacing()
        for item in self.items:
            hint = item.sizeHint()
            width = min(hint.width(), rect.width()) if rect.width() > 0 else hint.width()
            if x + width > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + spacing, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), QSize(width, hint.height())))
            x += width + spacing
            line = max(line, hint.height())
        return y + line - rect.y()


def tag_label(text, tone, colors):
    """A compact rounded tag; colors maps tone -> (text color, border color)."""
    label = QLabel(text)
    label.setObjectName("metaTag")
    label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    foreground, border = colors.get(tone, colors[""])
    label.setStyleSheet(f"QLabel#metaTag {{ color: {foreground}; border: 1px solid {border}; border-radius: 9px; "
                        f"padding: 1px 8px; background: transparent; }}")
    label.setToolTip(text)
    label.setAccessibleName(text)
    return label
