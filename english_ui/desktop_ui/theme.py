"""Visual tokens and application styling for Campus Desk.

`Color` and `Metrics` hold the current token values. They are updated in
place by `apply_theme`, so painting code must read them at paint time rather
than copying values at import time.
"""

from PyQt5.QtGui import QColor, QFont, QPalette
from PyQt5.QtWidgets import QAbstractSpinBox, QApplication, QComboBox, QTableWidget, QWidget

from .appearance import CORNERS, DENSITIES, Appearance, derive_palette


class Color:
    """Current color tokens; values are replaced when the appearance changes."""


class Metrics:
    CONTROL_HEIGHT = 30
    ROW_HEIGHT = 32
    RADIUS = 4
    FONT_SIZE = 13


COMPACT_WIDTH = 980
_current = Appearance()

_STYLE = """
QAbstractItemView, QHeaderView, QStatusBar, QMenu, QToolTip, QMessageBox QLabel {
              font-family: "Segoe UI"; font-size: @FONTpx; }
QMainWindow { background: @RAIL; }
QDialog { background: @WINDOW; }
QFrame#rail { background: @RAIL; border: 0; }
QFrame#workspaceSurface { background: @WINDOW; border-top-left-radius: 12px; border: 1px solid @BORDER; }
QLabel#brand { font-size: @FONT_BRANDpx; font-weight: 600; color: @TEXT; }
QLabel#railNote { color: @MUTED; font-size: @FONT_SMALLpx; }
QListWidget#nav { background: transparent; border: 0; outline: 0; }
QLabel#eyebrow { color: @MUTED; font-size: @FONT_SMALLpx; font-weight: 600; }
QLabel#tileValue { font-size: @FONT_TITLEpx; font-weight: 600; color: @TEXT; background: transparent; }
QPushButton#tile { text-align: left; padding: 0; min-height: 54px; }
QPushButton#tile QLabel { background: transparent; }
QPushButton#launcher { text-align: left; padding: 0 12px; border-color: @BORDER; }
QPushButton#launcher:focus { padding: 0 11px; border-color: @ACCENT; }

QLabel#pageTitle { font-size: @FONT_TITLEpx; font-weight: 600; color: @TEXT; }
QLabel#sectionTitle { font-size: @FONT_HEADpx; font-weight: 600; color: @TEXT; }
QLabel#detailTitle { font-size: @FONT_HEADpx; font-weight: 600; color: @TEXT; }
QLabel#detailHint { color: @MUTED; }
QLabel[role="muted"] { color: @MUTED; }
QLabel[role="error"] { color: @FULL; }
QLabel#emptyState { color: @MUTED; background: transparent; }

QPushButton { min-height: @CONTROL_INNERpx; padding: 0 12px; border: 1px solid @BORDER_STRONG;
              border-radius: @RADIUSpx; background: @SURFACE; color: @TEXT; }
QPushButton:hover { background: @HOVER; }
QPushButton:pressed { background: @PRESSED; }
QPushButton:checked { background: @SELECT; border-color: @ACCENT; }
QPushButton:focus { border: 2px solid @ACCENT; padding: 0 11px; }
QPushButton:disabled { color: @DISABLED; background: @HOVER; border-color: @BORDER; }
QPushButton[variant="primary"] { background: @ACCENT; border-color: @ACCENT; color: @ON_ACCENT; font-weight: 600; }
QPushButton[variant="primary"]:hover { background: @ACCENT_HOVER; }
QPushButton[variant="primary"]:focus { border: 2px solid @ACCENT_DEEP; }
QPushButton[variant="primary"]:disabled { color: @DISABLED; background: @HOVER; border-color: @BORDER; font-weight: 400; }
QPushButton[variant="danger"] { color: @FULL; border-color: @FULL; }
QPushButton[variant="danger"]:hover { background: @ERROR_BG; }
QPushButton[variant="danger"]:focus { border: 2px solid @FULL; }
QPushButton[variant="danger"]:disabled { color: @DISABLED; border-color: @BORDER; }
QPushButton::menu-indicator { image: none; width: 0px; }
QPushButton#swatch { min-height: 22px; max-height: 22px; min-width: 22px; max-width: 22px; padding: 0;
              border-radius: 12px; border: 1px solid @BORDER_STRONG; }
QPushButton#swatch:checked { border: 2px solid @TEXT; }
QPushButton#swatch:focus { border: 2px solid @TEXT; padding: 0; }

QLineEdit[role="field"], QPlainTextEdit { border: 1px solid @BORDER_STRONG; border-radius: @RADIUSpx; padding: 0 8px;
              background: @SURFACE; color: @TEXT; selection-background-color: @ACCENT; selection-color: @ON_ACCENT; }
QLineEdit[role="field"] { min-height: @CONTROL_INNERpx; }
QLineEdit[role="field"]:focus, QPlainTextEdit:focus { border: 2px solid @ACCENT; padding: 0 7px; }
QLineEdit[role="field"]:disabled, QLineEdit[role="field"]:read-only { background: @HOVER; color: @MUTED; }
QPlainTextEdit { padding: 4px 6px; }

QTreeWidget, QTableWidget, QListWidget#picker { background: @SURFACE; border: 1px solid @BORDER;
              border-radius: @RADIUSpx; outline: 0; }
QTreeWidget:focus, QTableWidget:focus, QListWidget#picker:focus { border: 1px solid @BORDER; }
QListWidget#picker::item { padding: 6px 8px; border-bottom: 1px solid @ROW_LINE; color: @TEXT; }
QListWidget#picker::item:selected { background: @SELECT; color: @TEXT; }
QTreeView::item, QTableView::item { padding: 0 8px; border: 0; border-bottom: 1px solid @ROW_LINE; }
QTreeView::item { min-height: @ROW_INNERpx; }
QTreeView::item:focus, QTableView::item:focus, QListWidget#picker::item:focus { background: @HOVER; }
QTreeView::item:selected, QTableView::item:selected { background: @SELECT; color: @TEXT; }
QTreeView::item:selected:focus, QTableView::item:selected:focus, QListWidget#picker::item:selected:focus {
              background: @SELECT; border-bottom: 2px solid @ACCENT; }
QHeaderView::section { background: @HEADER; color: @MUTED; padding: 0 8px; height: @HEADER_HEIGHTpx; border: 0;
              border-bottom: 1px solid @BORDER; font-size: @FONT_SMALLpx; font-weight: 600; }
QTableCornerButton::section { background: @HEADER; border: 0; }

QTabBar { background: transparent; }
QTabBar::tab { padding: 5px 12px; margin: 0 4px 0 0; border: 1px solid transparent; border-radius: @TAB_RADIUSpx;
              background: transparent; color: @MUTED; }
QTabBar::tab:hover { color: @TEXT; background: @HOVER; }
QTabBar::tab:selected { color: @TEXT; background: @SELECT; border: 1px solid @ACCENT; }
QTabBar::tab:focus { border: 1px solid @ACCENT_DEEP; }

QProgressBar { background: @PRESSED; border: 0; border-radius: 3px; }
QProgressBar::chunk { background: @ACCENT; border-radius: 3px; }

QFrame#band { background: @SURFACE; border: 1px solid @BORDER; border-radius: @RADIUSpx; }
QFrame#banner { border-radius: @RADIUSpx; }
QFrame#banner[tone="info"] { background: @INFO_BG; border: 1px solid @INFO_LINE; }
QFrame#banner[tone="warn"] { background: @WARN_BG; border: 1px solid @WARN_LINE; }
QFrame#banner[tone="error"] { background: @ERROR_BG; border: 1px solid @ERROR_LINE; }
QFrame#banner QLabel { color: @TEXT; background: transparent; }
QFrame#notice { background: @SURFACE; border: 1px solid @BORDER_STRONG; border-radius: @TAB_RADIUSpx; }
QFrame#notice[tone="success"] { border-color: @INFO_LINE; }
QFrame#notice[tone="warn"] { background: @WARN_BG; border-color: @WARN_LINE; }
QFrame#notice[tone="error"] { background: @ERROR_BG; border-color: @ERROR_LINE; }
QFrame#notice:focus { border: 2px solid @ACCENT; }
QFrame#notice QLabel { background: transparent; color: @TEXT; }
QFrame#notice QLabel[role="muted"] { color: @MUTED; }
QLabel#noticeTitle { font-weight: 600; }
QProgressBar#noticeCountdown { background: @PRESSED; border: 0; border-radius: 1px; }
QProgressBar#noticeCountdown::chunk { background: @ACCENT; border-radius: 1px; }
QWidget#notificationHost { background: transparent; }
QFrame#rule { background: @BORDER; border: 0; max-height: 1px; min-height: 1px; }

QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget > QWidget { background: @WINDOW; border: 0; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle { background: @BORDER_STRONG; border-radius: 3px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: @MUTED; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle { background: @BORDER_STRONG; border-radius: 3px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: @MUTED; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { background: @RAIL; color: @MUTED; border-top: 1px solid @BORDER; }
QStatusBar::item { border: 0; }
QMenu { background: @SURFACE; color: @TEXT; border: 1px solid @BORDER_STRONG; padding: 4px; }
QMenu::item { padding: 6px 22px 6px 10px; border-radius: 3px; }
QMenu::item:selected { background: @SELECT; color: @TEXT; }
QMenu::item:disabled { color: @DISABLED; }
QMenu::icon { padding-left: 8px; }
QToolTip { background: @SURFACE; color: @TEXT; border: 1px solid @BORDER_STRONG; padding: 3px 6px; }
"""

_FONT_CLASSES = ("QAbstractItemView", "QHeaderView", "QStatusBar", "QMenu", "QMenuBar", "QTabBar", "QToolTip",
                 "QMessageBox", "QComboBox", "QAbstractSpinBox", "QLineEdit", "QCalendarWidget",
                 "QAbstractButton", "QLabel", "QGroupBox", "QPlainTextEdit")


def current_appearance() -> Appearance:
    return _current


def _stylesheet(tokens: dict[str, object]) -> str:
    sheet = _STYLE
    for name in sorted(tokens, key=len, reverse=True):
        sheet = sheet.replace(f"@{name}", str(tokens[name]))
    return sheet


def _palette() -> QPalette:
    palette = QPalette()
    roles = {
        QPalette.Window: Color.WINDOW, QPalette.WindowText: Color.TEXT, QPalette.Base: Color.SURFACE,
        QPalette.AlternateBase: Color.WINDOW, QPalette.Text: Color.TEXT, QPalette.Button: Color.SURFACE,
        QPalette.ButtonText: Color.TEXT, QPalette.Highlight: Color.SELECT, QPalette.HighlightedText: Color.TEXT,
        QPalette.ToolTipBase: Color.SURFACE, QPalette.ToolTipText: Color.TEXT, QPalette.PlaceholderText: Color.MUTED,
        QPalette.Mid: Color.BORDER, QPalette.Dark: Color.BORDER_STRONG, QPalette.Light: Color.SURFACE,
        QPalette.Midlight: Color.HOVER, QPalette.Shadow: Color.BORDER_STRONG, QPalette.BrightText: Color.FULL,
        QPalette.Link: Color.ACCENT,
    }
    for role, value in roles.items():
        palette.setColor(role, QColor(value))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(Color.DISABLED))
    return palette


def apply_theme(app: QApplication, appearance: Appearance | None = None) -> None:
    """Apply the Fusion style, palette, fonts, and stylesheet for an appearance."""
    global _current
    _current = appearance or _current
    for name, value in derive_palette(_current).items():
        setattr(Color, name, value)
    Metrics.ROW_HEIGHT, Metrics.CONTROL_HEIGHT = DENSITIES[_current.density]
    Metrics.RADIUS = CORNERS[_current.corners]
    Metrics.FONT_SIZE = _current.text_size

    if not app.property("campusDeskFusion"):
        # Set once: with an application stylesheet the style's name no longer reads "fusion",
        # and resetting the style on every theme change cost about 25 ms.
        app.setStyle("Fusion")
        app.setProperty("campusDeskFusion", True)
    font = QFont("Segoe UI")
    font.setPixelSize(Metrics.FONT_SIZE)
    app.setFont(font)
    # The platform theme assigns its own fonts to these classes; override them so
    # tables, menus, and the status bar share the application type size.
    for class_name in _FONT_CLASSES:
        app.setFont(font, class_name)
    app.setPalette(_palette())

    tokens: dict[str, object] = {name: value for name, value in vars(Color).items() if name.isupper()}
    tokens.update({
        "FONT_TITLE": Metrics.FONT_SIZE + 7, "FONT_BRAND": Metrics.FONT_SIZE + 3, "FONT_HEAD": Metrics.FONT_SIZE + 1,
        "FONT_SMALL": Metrics.FONT_SIZE - 1, "FONT": Metrics.FONT_SIZE,
        "CONTROL_INNER": Metrics.CONTROL_HEIGHT - 2, "ROW_INNER": Metrics.ROW_HEIGHT - 2,
        "HEADER_HEIGHT": max(26, Metrics.ROW_HEIGHT - 2), "RADIUS": Metrics.RADIUS,
        "TAB_RADIUS": min(Metrics.RADIUS + 2, 12),
    })
    app.setStyleSheet(_stylesheet(tokens))


def polish_controls(root: QWidget) -> None:
    """Give native combo boxes, spin boxes, and table rows the current metrics."""
    for widget in root.findChildren(QWidget):
        if isinstance(widget, (QComboBox, QAbstractSpinBox)):
            widget.setFixedHeight(Metrics.CONTROL_HEIGHT)
        elif isinstance(widget, QTableWidget):
            header = widget.verticalHeader()
            header.setMinimumSectionSize(Metrics.ROW_HEIGHT)
            header.setDefaultSectionSize(Metrics.ROW_HEIGHT)


for _name, _value in derive_palette(_current).items():
    setattr(Color, _name, _value)
