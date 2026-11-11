"""Icons from the Phosphor set bundled with the QtAwesome icon library.

Icons are font glyphs colored from the current theme tokens. Labels remain
available if an icon cannot be rendered.
"""

from PyQt5.QtGui import QIcon
from qfluentwidgets import FluentIconBase
from qfluentwidgets.common.icon import drawIcon

from .theme import Color

try:
    import qtawesome
except ImportError:  # The icon library is optional at run time.
    qtawesome = None


NAMES = {
    # Navigation
    "catalog": "ph.books", "favorites": "ph.star", "plans": "ph.notebook", "watchlist": "ph.eye",
    "queue": "ph.queue", "enrolled": "ph.graduation-cap", "schedule": "ph.calendar-blank",
    "activity": "ph.clock-counter-clockwise", "account": "ph.user-circle",
    # Actions
    "refresh": "ph.arrows-clockwise", "add": "ph.plus", "remove": "ph.trash", "open": "ph.arrow-square-out",
    "search": "ph.magnifying-glass", "recent": "ph.clock-counter-clockwise", "presets": "ph.bookmark-simple",
    "filters": "ph.funnel", "reset": "ph.arrow-counter-clockwise", "up": "ph.arrow-up", "down": "ph.arrow-down",
    "test": "ph.flask", "run": "ph.play", "stop": "ph.stop", "edit": "ph.pencil-simple", "drop": "ph.sign-out",
    "check": "ph.check", "close": "ph.x", "connect": "ph.link", "disconnect": "ph.link-break",
    "week": "ph.columns", "day": "ph.calendar", "timer": "ph.timer", "palette": "ph.palette",
    "light": "ph.sun", "dark": "ph.moon", "session": "ph.wifi-high", "offline": "ph.wifi-slash",
    # States
    "available": "ph.check-circle", "full": "ph.prohibit", "conflict": "ph.warning",
    "ok": "ph.check-circle", "skip": "ph.minus-circle", "fail": "ph.x-circle", "info": "ph.flag",
    "running": "ph.spinner", "pending": "ph.circle", "notice": "ph.info", "warn": "ph.warning",
    "error": "ph.warning-circle", "empty": "ph.squares-four",
    "home": "ph.house", "toolbox": "ph.squares-four", "settings": "ph.gear",
    "attendance": "ph.check-square", "score": "ph.chart-bar", "lms": "ph.book-open",
    "profile": "ph.identification-card", "card": "ph.credit-card", "venue": "ph.basketball",
    "library": "ph.books", "room": "ph.door", "fitness": "ph.person-simple-run",
    "bell": "ph.bell", "web": "ph.globe", "pin": "ph.push-pin", "more": "ph.dots-three",
    "export": "ph.export", "import": "ph.download-simple",
    "previous": "ph.caret-left", "next": "ph.caret-right",
}
TONES = {
    "text": "TEXT", "muted": "MUTED", "accent": "ACCENT", "on_accent": "ON_ACCENT", "danger": "FULL",
    "available": "AVAILABLE", "full": "FULL", "conflict": "CONFLICT",
}


def make_icon(key: str, tone: str = "text", selected_tone: str | None = None) -> QIcon:
    """Return a themed icon for a semantic key, or an empty icon if unavailable."""
    if qtawesome is None or key not in NAMES:
        return QIcon()
    # A tone is a theme token name, or a literal "#rrggbb" color.
    color = tone if tone.startswith("#") else getattr(Color, TONES[tone])
    selected = getattr(Color, TONES[selected_tone]) if selected_tone else color
    try:
        return qtawesome.icon(NAMES[key], color=color, color_active=color, color_selected=selected,
                              color_disabled=Color.DISABLED)
    except Exception:  # An unknown glyph must never break the interface.
        return QIcon()

class DeskIcon(FluentIconBase):
    """Render a Phosphor glyph with live theme colors in existing Fluent controls."""

    def __init__(self, key, tone="text", fallback=None):
        self.key = key
        self.tone = tone
        self.fallback = fallback

    def icon(self, theme=None, color=None):
        icon = make_icon(self.key, self.tone)
        if icon.isNull() and self.fallback is not None:
            return self.fallback.icon() if theme is None else self.fallback.icon(theme)
        return icon

    def render(self, painter, rect, theme=None, indexes=None, **attributes):
        drawIcon(self.icon(theme), painter, rect)
