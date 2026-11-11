"""Icons: Lucide outlines first (see lucide.py), then the Phosphor set bundled with QtAwesome.

Icons are font glyphs colored from the current theme tokens. If the library
is not installed the application still runs: every lookup returns an empty
icon and status cells fall back to text marks.
"""

import weakref

from PyQt5.QtCore import QSize
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QAbstractButton

from . import lucide
from .theme import Color

try:
    import qtawesome
except ImportError:  # The icon library is optional at run time.
    qtawesome = None


ICON_SIZE = QSize(16, 16)
NAV_ICON_SIZE = QSize(18, 18)

# Semantic keys drawn from Lucide outlines; they take precedence over NAMES.
LUCIDE = {
    "sidebar": "panel-left-close", "sidebar_collapse": "panel-left-close", "sidebar_expand": "panel-left-open",
    "workflow": "workflow", "node_start": "clock", "node_try": "send", "node_condition": "split",
    "node_end": "flag", "zoom_in": "zoom-in", "zoom_out": "zoom-out", "fit": "scan", "undo": "undo-2",
    "redo": "redo-2", "copy": "copy", "open_external": "external-link", "convert": "arrow-right-left",
    "webvpn": "shield-check", "arm": "play", "stop_run": "circle-stop", "pool": "list-plus",
    "dry_run": "flask-conical", "globe": "globe", "rename": "pencil", "resume": "rotate-ccw",
    "disarm": "power-off", "new": "plus", "delete": "trash-2",
}

NAMES = {
    "sidebar": "msc.layout-sidebar-left",
    "home": "ph.house", "more": "ph.dots-three", "caret_down": "ph.caret-down", "caret_right": "ph.caret-right",
    # Groups and routes
    "study": "ph.book-open", "services": "ph.buildings", "tools": "ph.wrench", "settings": "ph.sliders-horizontal",
    "attendance": "ph.clipboard-text", "grades": "ph.chart-bar", "learning": "ph.notebook", "directory": "ph.list-bullets",
    "evaluations": "ph.check-square", "calendar": "ph.calendar-check", "profile": "ph.identification-card",
    "wallet": "ph.wallet", "facilities": "ph.barbell", "library": "ph.armchair", "rooms": "ph.map-pin",
    "fitness": "ph.heartbeat", "notices": "ph.bell", "links": "ph.link-simple", "preview": "ph.columns",
    "withdrawals": "ph.receipt", "sign_in": "ph.sign-in", "send": "ph.paper-plane-tilt", "key": "ph.key",
    "next": "ph.arrow-right", "previous": "ph.arrow-left",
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
}
TONES = {
    "text": "TEXT", "muted": "MUTED", "accent": "ACCENT", "on_accent": "ON_ACCENT", "danger": "FULL",
    "available": "AVAILABLE", "full": "FULL", "conflict": "CONFLICT",
}
VARIANT_TONES = {"primary": "on_accent", "danger": "danger"}

_bound: list[tuple[weakref.ref, str, str]] = []


def available() -> bool:
    return qtawesome is not None


def make_icon(key: str, tone: str = "text", selected_tone: str | None = None) -> QIcon:
    """Return a themed icon for a semantic key, or an empty icon if unavailable."""
    # A tone is a theme token name, or a literal "#rrggbb" color.
    color = tone if tone.startswith("#") else getattr(Color, TONES[tone])
    if key in LUCIDE and lucide.available():
        return lucide.icon(LUCIDE[key], color, Color.DISABLED)
    if qtawesome is None or key not in NAMES:
        return QIcon()
    selected = getattr(Color, TONES[selected_tone]) if selected_tone else color
    try:
        return qtawesome.icon(NAMES[key], color=color, color_active=color, color_selected=selected,
                              color_disabled=Color.DISABLED)
    except Exception:  # An unknown glyph must never break the interface.
        return QIcon()


def bind_icon(button: QAbstractButton, key: str, tone: str | None = None) -> None:
    """Set a button icon and remember it so it is recolored when the theme changes."""
    tone = tone or VARIANT_TONES.get(button.property("variant") or "", "text")
    button.setIcon(make_icon(key, tone))
    button.setIconSize(ICON_SIZE)
    _bound[:] = [entry for entry in _bound if entry[0]() is not None and entry[0]() is not button]
    _bound.append((weakref.ref(button), key, tone))


def refresh_icons() -> None:
    """Recolor every bound button icon from the current theme tokens."""
    for reference, key, tone in list(_bound):
        button = reference()
        if button is None:
            continue
        try:
            button.setIcon(make_icon(key, tone))
        except RuntimeError:  # The underlying Qt object was already deleted.
            continue
