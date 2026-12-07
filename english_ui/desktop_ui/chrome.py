"""App-owned title bars and rounded modal panels."""

import os
from pathlib import Path

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PyQt5.QtWidgets import QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QMainWindow, QToolButton, QVBoxLayout, QWidget
from qframelesswindow import FramelessMainWindow

from .icons import bind_icon, make_icon
from .theme import Color


WorkspaceWindow = QMainWindow if os.environ.get("QT_QPA_PLATFORM") == "offscreen" else FramelessMainWindow
TITLE_HEIGHT = 28


def campus_mark():
    supplied = Path(__file__).resolve().parents[2] / "assets" / "icons" / "campus-desk.ico"
    if not supplied.is_file():
        supplied = Path(__file__).resolve().parents[1] / "assets" / "icons" / "campus-desk.ico"
    if supplied.is_file():
        return QIcon(str(supplied))
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(Color.ACCENT))
    painter.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    roof = QPainterPath()
    roof.moveTo(12, 27)
    roof.lineTo(32, 14)
    roof.lineTo(52, 27)
    roof.closeSubpath()
    painter.fillPath(roof, QColor(Color.ON_ACCENT))
    painter.setBrush(QColor(Color.ON_ACCENT))
    for x in (17, 29, 41):
        painter.drawRoundedRect(QRectF(x, 30, 6, 15), 1, 1)
    painter.drawRoundedRect(QRectF(13, 47, 38, 4), 1, 1)
    painter.end()
    return QIcon(pixmap)


def configure_title_bar(window, layout):
    layout.setContentsMargins(0, TITLE_HEIGHT, 0, 0)
    bar = getattr(window, "titleBar", None)
    if bar is None:
        return
    bar.setObjectName("appTitleBar")
    bar.setAttribute(Qt.WA_StyledBackground)
    bar.setFixedHeight(TITLE_HEIGHT)
    bar.resize(window.width(), TITLE_HEIGHT)
    for button, name in ((bar.minBtn, "Minimize"), (bar.maxBtn, "Maximize or restore"), (bar.closeBtn, "Close")):
        button.setFixedHeight(TITLE_HEIGHT)
        button.setAccessibleName(name)
        button.setToolTip(name)
    strip = QWidget(bar)
    controls = QHBoxLayout(strip)
    controls.setContentsMargins(8, 0, 0, 0)
    controls.setSpacing(4)
    toggle = QToolButton(strip)
    toggle.setObjectName("sidebarToggle")
    toggle.setFocusPolicy(Qt.TabFocus)
    toggle.setFixedSize(32, 24)
    toggle.clicked.connect(window.toggle_sidebar)
    controls.addWidget(toggle)
    window.sidebar_toggle = toggle
    sync_sidebar_toggle(window)
    for label, menu in window.title_menus():
        button = QToolButton(strip)
        button.setText(label)
        button.setMenu(menu)
        button.setPopupMode(QToolButton.InstantPopup)
        controls.addWidget(button)
    bar.hBoxLayout.insertWidget(0, strip)
    refresh_title_bar(window)
    bar.raise_()


def sync_sidebar_toggle(window):
    """Lucide panel-left-close while the sidebar is expanded, panel-left-open while collapsed (UI-10)."""
    toggle = getattr(window, "sidebar_toggle", None)
    if toggle is None:
        return
    expanded = window.appearance.nav_labels
    text = "Collapse sidebar" if expanded else "Expand sidebar"
    bind_icon(toggle, "sidebar_collapse" if expanded else "sidebar_expand")
    toggle.setAccessibleName(text)
    toggle.setAccessibleDescription("The sidebar shows labels." if expanded else "The sidebar shows icons only.")
    toggle.setToolTip(f"{text} (Ctrl+B)")
    toggle.setProperty("expanded", expanded)


def refresh_title_bar(window):
    bar = getattr(window, "titleBar", None)
    if bar is None:
        return
    foreground, hover = QColor(Color.TEXT), QColor(Color.HOVER)
    bar.setStyleSheet(f"""
        #appTitleBar {{ background: {Color.RAIL}; }}
        #appTitleBar QToolButton {{ border: 0; padding: 0 7px; height: 24px; color: {Color.TEXT}; }}
        #appTitleBar QToolButton:hover {{ background: {Color.HOVER}; border-radius: 4px; }}
        #appTitleBar QToolButton::menu-indicator {{ image: none; }}
        #appTitleBar QToolButton#sidebarToggle {{ border-radius: 6px; padding: 0; }}
        #appTitleBar QToolButton#sidebarToggle:hover {{ background: {Color.HOVER}; border-radius: 6px; }}
        #appTitleBar QToolButton#sidebarToggle:pressed {{ background: {Color.PRESSED}; border-radius: 6px; }}
        #appTitleBar QToolButton#sidebarToggle:focus {{ border: 2px solid {Color.ACCENT}; border-radius: 6px; }}
    """)
    for button in (bar.minBtn, bar.maxBtn, bar.closeBtn):
        button.setNormalColor(foreground)
        button.setHoverColor(foreground)
        button.setNormalBackgroundColor(QColor(Color.RAIL))
        button.setHoverBackgroundColor(hover)
    bar.closeBtn.setHoverColor(QColor("white"))
    bar.closeBtn.setHoverBackgroundColor(QColor("#b33331"))


class ModalPanel(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setObjectName("appModal")
        self.setStyleSheet("#appModal { background: transparent; }")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 20)
        self.card = QFrame(self)
        self.card.setObjectName("appModalCard")
        self.card.setStyleSheet(
            f"#appModalCard {{ background: {Color.WINDOW}; border: 1px solid {Color.BORDER}; border-radius: 16px; }}")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(25)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 52))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        self.content = QVBoxLayout(self.card)
        self.content.setContentsMargins(20, 17, 20, 17)
        self.content.setSpacing(8)
        header = QHBoxLayout()
        heading = QLabel(title, self.card)
        heading.setObjectName("pageTitle")
        heading.setWordWrap(True)
        header.addWidget(heading, 1)
        close = QToolButton(self.card)
        close.setIcon(make_icon("close"))
        close.setText("Close")
        close.setAccessibleName("Close")
        close.setToolTip("Close")
        close.setAutoRaise(True)
        close.clicked.connect(self.reject)
        header.addWidget(close, 0, Qt.AlignTop)
        self.content.addLayout(header)
        self.shade = None

    def showEvent(self, event):
        super().showEvent(event)
        owner = self.parentWidget()
        surface = QWidget.window(owner) if owner else None
        if isinstance(surface, ModalPanel):
            # Nested over another panel (for example the date picker over the scheduling dialog): the
            # outer panel already dims the window, and shading its translucent margins drew a dark
            # rectangle with a second shadow (UI-08). Center on the outer card instead.
            card = surface.card
            center = card.mapToGlobal(card.rect().center())
            self.move(center - self.rect().center())
            return
        if owner and self.shade is None:
            self.shade = QWidget(surface)
            self.shade.setGeometry(surface.rect())
            self.shade.setAttribute(Qt.WA_StyledBackground)
            self.shade.setStyleSheet("background: rgba(0, 0, 0, 38);")
            self.shade.show()
            self.shade.raise_()
            self.move(surface.frameGeometry().center() - self.rect().center())

    def hideEvent(self, event):
        if self.shade:
            self.shade.hide()
            self.shade.deleteLater()
            self.shade = None
        super().hideEvent(event)
