"""Connect Course Desk tokens to the existing desktop controls."""

from PyQt5.QtCore import QEvent, QObject
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QApplication, QAbstractItemView, QHeaderView, QTableWidget
from qfluentwidgets import (
    ComboBox, LineEdit, PrimaryPushButton, PushButton, StyleSheetBase,
    SwitchButton, TitleLabel, isDarkTheme,
)
from qfluentwidgets.common.style_sheet import addStyleSheet, updateStyleSheet

from .appearance import Appearance
from .icons import DeskIcon
from .theme import Color, Metrics, apply_theme, control_styles


class DeskControlSheet(StyleSheetBase):
    def content(self, theme=None):
        return control_styles()


class DesktopDesign(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.sheet = DeskControlSheet()
        QApplication.instance().installEventFilter(self)

    def apply(self, accent):
        mode = "dark" if isDarkTheme() else "light"
        apply_theme(QApplication.instance(), Appearance(mode=mode, accent=QColor(accent).name()))
        self.window.setCustomBackgroundColor(Color.WINDOW, Color.WINDOW)
        updateStyleSheet(lazy=True)
        for switch in self.window.findChildren(SwitchButton):
            switch.setCheckedIndicatorColor(Color.ACCENT, Color.ACCENT)
        self.window.navigationInterface.fit_window(self.window.width())

    def eventFilter(self, widget, event):
        if event.type() != QEvent.Show or not isinstance(widget, (
                PushButton, ComboBox, LineEdit, SwitchButton, TitleLabel, QAbstractItemView, QHeaderView)):
            return False
        if widget.property("deskStyled"):
            return False
        widget.setProperty("deskStyled", True)
        if isinstance(widget, PrimaryPushButton):
            widget.setProperty("variant", "primary")
        elif isinstance(widget, TitleLabel):
            widget.setProperty("deskTitle", True)
        elif isinstance(widget, LineEdit):
            widget.setProperty("role", "field")
        elif isinstance(widget, QTableWidget):
            widget.verticalHeader().setDefaultSectionSize(Metrics.ROW_HEIGHT)
        elif isinstance(widget, SwitchButton):
            widget.setCheckedIndicatorColor(Color.ACCENT, Color.ACCENT)
        if isinstance(widget, PushButton):
            self._style_action(widget)
        addStyleSheet(widget, self.sheet)
        return False

    @staticmethod
    def _style_action(button):
        if not button.icon().isNull():
            return
        label = button.text()
        if any(word in label for word in ('\u5220\u9664', '\u79fb\u9664', '\u9000\u9009')) and '\u65e5\u5fd7' not in label:
            button.setProperty("variant", "danger")
        for words, key in (
            (('\u5237\u65b0', '\u91cd\u65b0\u52a0\u8f7d'), "refresh"), (('\u67e5\u8be2', '\u641c\u7d22'), "search"),
            (('\u65b0\u5efa', '\u521b\u5efa', '\u6dfb\u52a0', '\u52a0\u5165'), "add"), (('\u79fb\u9664', '\u5220\u9664'), "remove"),
            (('\u9000\u9009\u9009\u4e2d',), "drop"), (('\u91cd\u7f6e', '\u6e05\u7a7a'), "reset"),
            (('\u8fde\u63a5', '\u6fc0\u6d3b'), "connect"), (('\u5bfc\u51fa',), "export"), (('\u5bfc\u5165',), "import"),
        ):
            if any(word in label for word in words):
                tone = {"primary": "on_accent", "danger": "danger"}.get(button.property("variant"), "text")
                button.setIcon(DeskIcon(key, tone))
                break
