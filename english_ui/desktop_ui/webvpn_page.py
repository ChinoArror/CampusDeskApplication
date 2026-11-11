"""Tools -> WebVPN: convert between a direct URL and its WebVPN address (VPN-01).

Conversion runs in the provider (`webvpn.encode` / `webvpn.decode`), which
reuses the legacy WebVPN scheme. Each field has its own Copy button with a
compact confirmation. Open is available only for a result the provider just
produced and that has not been edited since, and it opens only when the user
chooses it. Pasted addresses are not written to history, settings, the
status bar or notifications; copy confirmations never repeat them.
"""

from __future__ import annotations

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .theme import polish_controls
from .widgets import Banner, muted_label, styled_button

CONFIRM_MS = 1800


class UrlField(QWidget):
    """A labeled, wrapping address box with Copy and Open."""

    def __init__(self, page, title, placeholder, name):
        super().__init__()
        self.page = page
        self.name = name
        self.validated = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(6)
        label = QLabel(title)
        label.setObjectName("sectionTitle")
        head.addWidget(label, 1)
        self.confirm = muted_label("")
        self.confirm.setAccessibleName(f"{title} copy status")
        head.addWidget(self.confirm)
        self.copy = styled_button("Copy", "copy", tooltip=f"Copy the {title}")
        self.copy.setAccessibleName(f"Copy {title}")
        self.copy.clicked.connect(self.copy_text)
        head.addWidget(self.copy)
        self.open = styled_button("Open", "open_external", tooltip="Open this converted address in your browser")
        self.open.setAccessibleName(f"Open {title} in the browser")
        self.open.clicked.connect(lambda: page.open_url(self))
        head.addWidget(self.open)
        layout.addLayout(head)
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setAccessibleName(title)
        self.edit.setTabChangesFocus(True)
        self.edit.setFixedHeight(76)
        self.edit.textChanged.connect(self.changed)
        layout.addWidget(self.edit)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.confirm.setText(""))
        self.changed()

    def text(self):
        return self.edit.toPlainText().strip()

    def set_result(self, value):
        self.edit.blockSignals(True)
        self.edit.setPlainText(value)
        self.edit.blockSignals(False)
        self.validated = value or None
        self.changed()

    def clear_result(self):
        self.set_result("")

    def changed(self):
        if self.validated is not None and self.text() != self.validated:
            self.validated = None  # Edited after conversion: Open waits for a new conversion.
        self.copy.setEnabled(bool(self.text()))
        self.open.setEnabled(self.validated is not None and self.text() == self.validated)

    def copy_text(self):
        if not self.text():
            return
        QApplication.clipboard().setText(self.text())
        self.confirm.setText("Copied")
        self.timer.start(CONFIRM_MS)


class WebVpnPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.generation = 0
        self.action_running = False
        self.loading = False
        self.loaded = True
        self.total = None
        self.rows = [{"id": "webvpn"}]
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 14, 24, 16)
        layout.setSpacing(10)
        title = QLabel("WebVPN")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        layout.addWidget(muted_label(
            "Convert a direct campus address into its WebVPN address for use off campus, or decode a WebVPN address "
            "back to the direct one. The scheme, port, path, query and fragment are kept, including addresses "
            "nested in query values. Conversion happens on this computer; nothing is sent and pasted addresses "
            "are not saved.", wrap=True))
        self.banner = Banner("Dismiss")
        layout.addWidget(self.banner)
        self.status = muted_label("")
        self.status.hide()
        band = QFrame()
        band.setObjectName("band")
        grid = QGridLayout(band)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setVerticalSpacing(10)
        self.direct = UrlField(self, "Direct URL", "https://library.example.edu/search?q=...", "direct")
        self.vpn = UrlField(self, "WebVPN URL", "https://webvpn.example.edu/https/...", "webvpn")
        grid.addWidget(self.direct, 0, 0)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.encode_button = styled_button("Generate WebVPN URL", "down", "primary")
        self.encode_button.clicked.connect(self.encode)
        self.decode_button = styled_button("Decode to direct URL", "up")
        self.decode_button.clicked.connect(self.decode)
        actions.addWidget(self.encode_button)
        actions.addWidget(self.decode_button)
        actions.addStretch(1)
        grid.addLayout(actions, 1, 0)
        grid.addWidget(self.vpn, 2, 0)
        layout.addWidget(band)
        layout.addWidget(QLabel("Help"))
        layout.addWidget(muted_label(
            "A WebVPN address has the form https://<gateway>/<scheme>[-<port>]/<encoded host>/<path>. Generate "
            "keeps everything after the host as it is. Decode accepts only addresses on this app's WebVPN gateway "
            "and reports a damaged or foreign address instead of guessing. Open is available for a converted "
            "result until you edit it. The conversion matches the legacy MyToolbox tool, which follows the "
            "open-source webvpn-dlut scheme (its repository also offers a Python API).", wrap=True))
        layout.addStretch(1)
        polish_controls(self)

    # ----- contract-page interface ------------------------------------------------

    def refresh(self):
        pass

    def refresh_theme(self):
        self.banner.refresh_icon()

    def focus_search(self):
        self.direct.edit.setFocus()

    def render(self, _rows):
        self.direct.clear_result()
        self.vpn.clear_result()
        self.banner.clear()

    # ----- conversion -------------------------------------------------------------

    def encode(self):
        self._convert("webvpn.encode", self.direct, self.vpn)

    def decode(self):
        self._convert("webvpn.decode", self.vpn, self.direct)

    def _convert(self, operation, source, target):
        self.generation += 1
        generation = self.generation
        source.validated = None
        source.changed()

        def done(data, error):
            if generation != self.generation:
                return
            if error:
                target.clear_result()  # A failed conversion never leaves a stale result behind.
                self.banner.show_message(self.window.error_text(error), "error")
                return
            self.banner.clear()
            target.set_result(data["url"])
        self.window.request(operation, {"url": source.text()}, done)

    def open_url(self, field):
        if field.validated is None or field.text() != field.validated:
            return
        if self.window.link_opener is None:
            # The offline build has no browser opener; the address is not echoed into a notification.
            self.window.toast("Open is not available", "This build has no system browser opener.", "warn")
            return
        self.window.link_opener(field.validated)
