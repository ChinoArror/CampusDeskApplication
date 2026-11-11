"""User appearance preferences and the color palette derived from them.

Pure Python: no Qt imports, so the color math and persistence are testable
without a display. Preferences are local presentation settings only.
"""

from __future__ import annotations

import colorsys
import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path


ACCENT_PRESETS = {
    "Forest": "#1d5f4e",
    "Ocean": "#1f5fa8",
    "Indigo": "#4a4fb5",
    "Plum": "#7a3f8f",
    "Rust": "#a8502a",
    "Graphite": "#46525c",
}
MODES = ("light", "dark")
DENSITIES = {"compact": (26, 26), "comfortable": (32, 30), "spacious": (38, 34)}  # row, control height
CORNERS = {"square": 0, "soft": 4, "round": 9}
TEXT_SIZES = (12, 13, 14, 15)

_LIGHT = {
    "WINDOW": "#f5f5f1", "SURFACE": "#ffffff", "RAIL": "#e9e9e3", "HEADER": "#eeeee8", "HOVER": "#efefea",
    "PRESSED": "#e2e2db", "ROW_LINE": "#ecece6", "BORDER": "#d6d6cd", "BORDER_STRONG": "#aeaea3",
    "TEXT": "#1b1f1c", "MUTED": "#555c57", "DISABLED": "#959a96",
    "AVAILABLE": "#1d6a4f", "FULL": "#a3352b", "CONFLICT": "#805300",
    "INFO_BG": "#e6f0ec", "INFO_LINE": "#b5d0c6", "WARN_BG": "#fbf3df", "WARN_LINE": "#e0c98c",
    "ERROR_BG": "#f9e7e4", "ERROR_LINE": "#e3b3ad",
}
_DARK = {
    "WINDOW": "#181b19", "SURFACE": "#202422", "RAIL": "#131614", "HEADER": "#272c29", "HOVER": "#2b312d",
    "PRESSED": "#353c37", "ROW_LINE": "#2a2f2c", "BORDER": "#383f3a", "BORDER_STRONG": "#5a645e",
    "TEXT": "#e7ebe8", "MUTED": "#a5aea8", "DISABLED": "#6b736e",
    "AVAILABLE": "#6fcfae", "FULL": "#f08a7e", "CONFLICT": "#e3b25a",
    "INFO_BG": "#1f332c", "INFO_LINE": "#2f5648", "WARN_BG": "#3a3018", "WARN_LINE": "#6a5626",
    "ERROR_BG": "#3d2220", "ERROR_LINE": "#6e3a35",
}


def _rgb(value: str) -> tuple[float, float, float]:
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) / 255 for index in (0, 2, 4))


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, channel)) * 255):02x}" for channel in rgb)


def is_color(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        return False
    try:
        int(value[1:], 16)
    except ValueError:
        return False
    return True


def with_lightness(value: str, lightness: float) -> str:
    hue, _old, saturation = colorsys.rgb_to_hls(*_rgb(value))
    return _hex(colorsys.hls_to_rgb(hue, lightness, saturation))


def lightness_of(value: str) -> float:
    return colorsys.rgb_to_hls(*_rgb(value))[1]


def mix(base: str, tint: str, amount: float) -> str:
    """Blend tint into base; amount 0 keeps base, 1 gives tint."""
    return _hex(tuple(b + (t - b) * amount for b, t in zip(_rgb(base), _rgb(tint))))


def contrast_ratio(first: str, second: str) -> float:
    def luminance(value: str) -> float:
        channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in _rgb(value)]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@dataclass(frozen=True)
class Appearance:
    mode: str = "light"
    accent: str = ACCENT_PRESETS["Forest"]
    density: str = "comfortable"
    corners: str = "soft"
    text_size: int = 13
    nav_labels: bool = True
    animations: bool = True

    @classmethod
    def from_dict(cls, data: object) -> "Appearance":
        """Build from untrusted data; any invalid field falls back to its default."""
        default = cls()
        if not isinstance(data, dict):
            return default
        checks = {
            "mode": lambda value: value in MODES,
            "accent": is_color,
            "density": lambda value: value in DENSITIES,
            "corners": lambda value: value in CORNERS,
            "text_size": lambda value: value in TEXT_SIZES,
            "nav_labels": lambda value: isinstance(value, bool),
            "animations": lambda value: isinstance(value, bool),
        }
        values = {}
        for item in fields(cls):
            value = data.get(item.name)
            try:
                valid = checks[item.name](value)
            except TypeError:
                valid = False
            values[item.name] = value if valid else getattr(default, item.name)
        return cls(**values)

    def to_dict(self) -> dict:
        return asdict(self)


def load_appearance(path: Path | None) -> Appearance:
    if path is None:
        return Appearance()
    try:
        return Appearance.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return Appearance()


def save_appearance(path: Path | None, appearance: Appearance) -> bool:
    if path is None:
        return False
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(appearance.to_dict(), indent=2), encoding="utf-8")
    except OSError:
        return False
    return True


def derive_palette(appearance: Appearance) -> dict[str, str]:
    """Return every color token for the chosen mode and accent.

    The accent is adjusted so filled buttons and accent text keep readable
    contrast in both modes. Status colors stay fixed so a custom accent can
    never make 'Available' look like 'Full'.
    """
    dark = appearance.mode == "dark"
    palette = dict(_DARK if dark else _LIGHT)
    accent = appearance.accent if is_color(appearance.accent) else ACCENT_PRESETS["Forest"]
    level = lightness_of(accent)
    palette["ON_ACCENT"] = "#101311" if dark else "#ffffff"
    # Hue lightness is not perceptual (yellow is far brighter than blue at the same
    # value), so step the accent until it measurably contrasts with its label and
    # with the surface it is drawn on.
    step = 0.02 if dark else -0.02
    level = max(level, 0.66) if dark else min(level, 0.40)
    accent = with_lightness(accent, level)
    while 0.04 < level < 0.96 and min(contrast_ratio(palette["ON_ACCENT"], accent),
                                      contrast_ratio(accent, palette["SURFACE"])) < 4.6:
        level += step
        accent = with_lightness(accent, level)
    palette["ACCENT"] = accent
    palette["ACCENT_HOVER"] = with_lightness(accent, min(max(level + 3.5 * step, 0.03), 0.95))
    palette["ACCENT_DEEP"] = with_lightness(accent, min(max(level + 8 * step, 0.02), 0.97))

    def tint(base: str, amount: float) -> str:
        """Blend the accent into a surface, backing off until body text stays readable."""
        color = mix(base, accent, amount)
        while amount > 0.04 and contrast_ratio(palette["TEXT"], color) < 7.2:
            amount -= 0.02
            color = mix(base, accent, amount)
        return color

    palette["SELECT"] = tint(palette["SURFACE"], 0.24 if dark else 0.15)
    palette["NAV_SELECT"] = tint(palette["RAIL"], 0.30 if dark else 0.22)
    return palette
