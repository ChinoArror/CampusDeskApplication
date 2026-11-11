"""Structured meeting model for visible course time strings.

The parser is conservative: it recognizes the native week/day/period format
(compared through escaped constants) and the English synthetic format used by
offline fixtures. A segment it cannot read is never guessed; callers keep the
original text and report that a collision could not be established.

Each segment keeps the legacy keys (first_week, last_week, weekday,
first_period, last_period) and adds `weeks`, the exact set of teaching weeks,
which preserves odd/even and split week ranges.
"""

from __future__ import annotations

import re

DAY = {name: index for index, name in enumerate('\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5', 1)}
ENGLISH_DAY = {name: index for index, name in enumerate(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), 1)}
ODD, EVEN = '\u5355', '\u53cc'
RANGE = '[-\uff0d—~\u81f3]'
NATIVE = re.compile(
    '(?P<weeks>\\d{1,2}(?:\\s*' + RANGE + '\\s*\\d{1,2})?(?:\\s*[,\uff0c]\\s*\\d{1,2}(?:\\s*' + RANGE +
    '\\s*\\d{1,2})?)*)\\s*(?P<parity>[' + ODD + EVEN + '])?\\s*\u5468'
    '[^\uff1b;\\n]*?(?:\u661f\u671f|\u5468)(?P<day>[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u65e5\u5929])'
    '[^\uff1b;\\n]*?(?:\u7b2c)?(?P<period>\\d{1,2})(?:\\s*\u8282?\\s*' + RANGE + '\\s*'
    '(?:\u7b2c)?(?P<end>\\d{1,2}))?\\s*\u8282'
    '(?P<room>[^\uff1b;\\n]*)')
ENGLISH = re.compile(
    r"(?P<weeks>\d{1,2}(?:\s*-\s*\d{1,2})?(?:\s*,\s*\d{1,2}(?:\s*-\s*\d{1,2})?)*)\s*"
    r"(?:(?P<parity>odd|even)\s+)?weeks?\s+(?P<day>mon|tue|wed|thu|fri|sat|sun)\w*\s+"
    r"(?P<period>\d{1,2})(?:\s*-\s*(?P<end>\d{1,2}))?\s*periods?(?P<room>[^;\n]*)", re.IGNORECASE)


WEEK_HEADERS = (
    re.compile(r"(?:^|(?<=[,\uff0c;\uff1b\n]))\s*\d{1,2}(?:\s*" + RANGE + r"\s*\d{1,2})?(?:\s*[,\uff0c]\s*\d{1,2}(?:\s*" + RANGE
               + r"\s*\d{1,2})?)*\s*[\u5355\u53cc]?\s*\u5468"),
    re.compile(r"(?:^|(?<=[,;\n]))\s*\d{1,2}(?:\s*-\s*\d{1,2})?(?:\s*,\s*\d{1,2}(?:\s*-\s*\d{1,2})?)*\s*"
               r"(?:(?:odd|even)\s+)?weeks?\b", re.IGNORECASE),
)


def _meeting_parts(text: str) -> list[str]:
    """Bound each meeting before its room can consume the next schedule."""
    boundaries = {0, len(text)}
    for header in WEEK_HEADERS:
        boundaries.update(match.start() for match in header.finditer(text))
    starts = sorted(boundaries)
    parts = [text[start:stop].strip(" ,\uff0c;\uff1b\n") for start, stop in zip(starts, starts[1:])]
    return [part for part in parts if part]


def _week_set(spec: str, parity: str | None) -> list[int]:
    weeks: set[int] = set()
    for part in re.split('[,\uff0c]', spec):
        bounds = [int(value) for value in re.findall(r"\d{1,2}", part)]
        if not bounds:
            continue
        first, last = bounds[0], bounds[-1]
        if not 1 <= first <= last <= 30:
            return []
        weeks.update(range(first, last + 1))
    if parity in (ODD, "odd"):
        weeks = {week for week in weeks if week % 2}
    elif parity in (EVEN, "even"):
        weeks = {week for week in weeks if not week % 2}
    return sorted(weeks)


def parse_meetings(text: str | None) -> list[dict]:
    """Return every readable meeting segment of a schedule string."""
    if not text:
        return []
    result = []
    parts = _meeting_parts(text)
    for pattern, days in ((NATIVE, None), (ENGLISH, ENGLISH_DAY)):
        matches = (match for part in parts for match in pattern.finditer(part))
        for match in matches:
            period, end = int(match.group("period")), int(match.group("end") or match.group("period"))
            weeks = _week_set(match.group("weeks"), (match.group("parity") or "").lower() or None)
            if not weeks or not 1 <= period <= end <= 16:
                continue
            if days is None:
                weekday = DAY['\u65e5' if match.group("day") == '\u5929' else match.group("day")]
            else:
                weekday = days[match.group("day").lower()[:3]]
            result.append({"first_week": weeks[0], "last_week": weeks[-1], "weeks": weeks,
                           "weekday": weekday, "first_period": period, "last_period": end,
                           "room": match.group("room").strip(" ,\uff0c"), "source": match.group(0).strip()})
    return result


def unreadable_parts(text: str | None) -> list[str]:
    """Segments of a schedule string that produced no meeting (kept as original text)."""
    if not text:
        return []
    parts = [part.strip() for chunk in _meeting_parts(text)
             for part in re.split('[;\uff1b\\n]', chunk) if part.strip()]
    return [part for part in parts if not parse_meetings(part)]


def overlaps(first: dict, second: dict) -> bool:
    """True when two segments share a teaching week, a weekday and a period."""
    return (first["weekday"] == second["weekday"]
            and first["first_period"] <= second["last_period"]
            and second["first_period"] <= first["last_period"]
            and bool(set(first.get("weeks") or range(first["first_week"], first["last_week"] + 1))
                     & set(second.get("weeks") or range(second["first_week"], second["last_week"] + 1))))
