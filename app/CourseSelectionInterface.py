"""Course-selection workspace in the existing MyToolbox desktop shell."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QInputDialog, QScrollArea, QSizePolicy, QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget, QTableWidgetItem,
)
from qfluentwidgets import BodyLabel, ComboBox, LineEdit, MessageBox, PrimaryPushButton, PushButton, SpinBox

from .components.CampusPage import CampusPage
from .design.controls import DateTimePicker, DeskSwitch, EmptyTableLabel
from .design.icons import DeskIcon
from .design.navigation import DeskTabs
from .design.theme import Color
from .selection.client import COURSE_ENDPOINT, FILTERS, SelectionClient, filter_by_credit, flatten_courses
from .selection.executor import SelectionExecutor
from .selection.meetings import parse_meetings
from .selection.scheduler import SelectionScheduler
from .selection.store import SelectionStore
from .utils import accounts
from .utils.migrate_data import account_data_directory
from .utils.notification import notify

CATEGORY_NAMES = {"TJKC": '\u4e3b\u4fee\u63a8\u8350\u8bfe\u7a0b', "FANKC": '\u65b9\u6848\u5185\u8de8\u5e74\u7ea7\uff08\u5176\u4ed6\uff09\u8bfe\u7a0b', "FAWKC": '\u65b9\u6848\u5916\u8bfe\u7a0b',
                  "XGXK": '\u57fa\u7840\u901a\u8bc6\u7c7b\uff08\u6838\u5fc3/\u9009\u4fee\uff09', "SYKC": '\u5b9e\u9a8c\u8bfe\u7a0b\uff08\u5173\u8054\u4e3b\u8bfe\uff09',
                  "CXKC": '\u91cd\u4fee\u8bfe\u7a0b', "TYKC": '\u4f53\u80b2\u8bfe\u7a0b',
                  "FXKC": '\u8f85\u4fee\u8bfe\u7a0b', "QXKC": '\u5168\u6821\u8bfe\u8868\u67e5\u8be2'}
FILTER_NAMES = {"nature": '\u8bfe\u7a0b\u6027\u8d28', "course_kind": '\u8bfe\u7a0b\u7c7b\u522b', "grade": '\u5e74\u7ea7\u4ee3\u7801',
                "department": '\u5b66\u9662\u4ee3\u7801', "major": '\u4e13\u4e1a\u4ee3\u7801', "general_kind": '\u901a\u8bc6\u7c7b\u522b',
                "section": '\u8bfe\u7a0b\u677f\u5757', "retake_kind": '\u91cd\u4fee\u7c7b\u578b', "credit_kind": '\u5b66\u5206\u7c7b\u578b'}
DICTIONARY = {"nature": "KCXZ", "course_kind": "KCLB", "general_kind": "XGXKLB",
              "section": "KCBK"}
PHASE_NAMES = {
    "credit_limit_reached": '\u5df2\u8fbe\u5230\u76ee\u6807\u5b66\u5206', "credit_limit_unavailable": '\u65e0\u6cd5\u6838\u5bf9\u76ee\u6807\u5b66\u5206',
    "submit": '\u63d0\u4ea4\u8bf7\u6c42', "withdraw": '\u9000\u9009\u8bf7\u6c42',
    "target_started": '\u5f00\u59cb\u5904\u7406\u6559\u5b66\u73ed', "already_selected": '\u5df2\u9009\u8fc7\u8be5\u73ed',
    "uncertain": '\u7ed3\u679c\u5f85\u6838\u9a8c', "timeout": '\u5904\u7406\u8d85\u65f6', "cancelled": '\u5df2\u505c\u6b62',
    "status_error": '\u8bfb\u53d6\u5904\u7406\u72b6\u6001\u5931\u8d25', "health_error": '\u5065\u5eb7\u68c0\u67e5\u5931\u8d25',
    "verify_error": '\u6838\u9a8c\u5df2\u9009\u72b6\u6001\u5931\u8d25',
    "scheduler_error": '\u540e\u53f0\u4efb\u52a1\u9519\u8bef', "watch_query_error": '\u5019\u8865\u67e5\u8be2\u5931\u8d25',
    "watch_waiting_open": '\u7b49\u5f85\u9009\u8bfe\u5f00\u653e', "rush_waiting_open": '\u7b49\u5f85\u9009\u8bfe\u5f00\u653e',
    "submit_started": '\u53d1\u51fa\u9009\u8bfe\u8bf7\u6c42', "submit_response": '\u9009\u8bfe\u8bf7\u6c42\u8fd4\u56de', "status": '\u67e5\u8be2\u5904\u7406\u72b6\u6001',
    "verify": '\u6838\u9a8c\u5df2\u9009\u6559\u5b66\u73ed', "withdraw_started": '\u53d1\u51fa\u9000\u9009\u8bf7\u6c42',
    "withdraw_response": '\u9000\u9009\u8bf7\u6c42\u8fd4\u56de', "operation_finished": '\u64cd\u4f5c\u7ed3\u675f',
    "watch_scan": '\u5019\u8865\u626b\u63cf', "watch_result": '\u5019\u8865\u7ed3\u679c', "rush_started": '\u5f00\u59cb\u62a2\u8bfe',
    "rush_finished": '\u62a2\u8bfe\u7ed3\u675f', "rush_missed": '\u9519\u8fc7\u5f00\u59cb\u65f6\u95f4', "rush_needs_review": '\u9700\u4eba\u5de5\u6838\u9a8c',
    "auth_required": '\u4f1a\u8bdd\u5931\u6548', "session_restored": '\u4f1a\u8bdd\u5df2\u6062\u590d',
    "relogin_failed": '\u91cd\u767b\u5931\u8d25', "auth_paused": '\u7b49\u5f85\u624b\u52a8\u6fc0\u6d3b',
}
_ACTIVE_ACTION_THREADS = set()


class ActionThread(QThread):
    result = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, action, parent=None):
        super().__init__(parent)
        self.action = action

    def run(self):
        try:
            self.result.emit(self.action())
        except Exception as exc:
            self.error.emit(str(exc))


class CourseSelectionInterface(CampusPage):
    progress_signal = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__("courseSelectionInterface", '\u9009\u8bfe', '\u8bfe\u7a0b\u67e5\u8be2\u3001\u6e05\u5355\u4e0e\u81ea\u52a8\u4efb\u52a1', parent)
        self.client = self.store = self.executor = self.scheduler = self.action_thread = None
        self.account_uuid = self.batch_code = ""
        self.connection_id = ""
        self.auto_relogin_enabled = False
        self.current_rows = []
        self._loaded_courses = None
        self.current_selected = []
        self.page_number = 0
        self.page_total = 0
        self.page_names = []
        self.query_filter_timer = QTimer(self)
        self.query_filter_timer.setSingleShot(True)
        self.query_filter_timer.setInterval(180)
        self.query_filter_timer.timeout.connect(self._refresh_visible_catalog)
        self.progress_signal.connect(self._show_progress)
        self.session_status = BodyLabel('\u8bf7\u5148\u8fde\u63a5\u9009\u8bfe\u670d\u52a1', self.view)
        login = PrimaryPushButton('\u8fde\u63a5\u5e76\u767b\u5f55', self.view)
        login.clicked.connect(self.connect_service)
        activate = PushButton('\u624b\u52a8\u6fc0\u6d3b\u4f1a\u8bdd', self.view)
        activate.clicked.connect(self.connect_service)
        self.add_toolbar(self.session_status, login, activate)
        self.pivot = DeskTabs(self.view)
        self.compact_nav = ComboBox(self.view)
        self.compact_nav.setAccessibleName('\u9009\u8bfe\u5b50\u9875')
        self.compact_nav.hide()
        self.compact_nav.currentIndexChanged.connect(self._open_compact_page)
        self.stack = QStackedWidget(self.view)
        self.stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.stack.setMinimumHeight(340)
        self.pivot_scroll = QScrollArea(self.view)
        self.pivot_scroll.setWidget(self.pivot)
        self.pivot_scroll.setWidgetResizable(False)
        self.pivot_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.pivot_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pivot_scroll.setFixedHeight(40)
        self.pivot_scroll.setFrameShape(QScrollArea.NoFrame)
        self.vBoxLayout.addWidget(self.pivot_scroll)
        self.vBoxLayout.addWidget(self.compact_nav, 0, Qt.AlignLeft)
        self.vBoxLayout.addWidget(self.stack, 1)
        self._build_query()
        self._build_local_pages()
        self._build_tasks()
        self._build_results()
        self._build_session()
        self.pivot.currentItemChanged.connect(self._sync_page)
        self.pivot.setCurrentItem('\u67e5\u8be2')
        self.on_account_changed()

    def _sync_page(self, route_key):
        if route_key not in self.page_names:
            return
        index = self.page_names.index(route_key)
        self.compact_nav.blockSignals(True)
        self.compact_nav.setCurrentIndex(index)
        self.compact_nav.blockSignals(False)
        if self.stack.currentIndex() != index:
            self.stack.setCurrentIndex(index)
        if not self.client or not self.store:
            return
        if route_key == '\u67e5\u8be2':
            self.refresh_courses()
        elif route_key == '\u5df2\u9009\u8bfe\u7a0b':
            self.refresh_selected()
        elif route_key == '\u9000\u9009\u65e5\u5fd7':
            self.refresh_return_logs()
        elif route_key == '\u8bfe\u8868\u9884\u89c8':
            self._refresh_preview_from_service()
        elif route_key in ('\u6536\u85cf', '\u9009\u8bfe\u6e05\u5355', '\u5fd7\u613f\u6e05\u5355', '\u5019\u8865', '\u62a2\u8bfe'):
            self.refresh_local()

    def _page(self, name):
        panel = QWidget(self.stack)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(6)
        self.stack.addWidget(panel)
        icons = {
            '\u67e5\u8be2': "catalog", '\u6536\u85cf': "favorites", '\u9009\u8bfe\u6e05\u5355': "plans", '\u5fd7\u613f\u6e05\u5355': "presets",
            '\u5019\u8865': "watchlist", '\u62a2\u8bfe': "queue", '\u5df2\u9009\u8bfe\u7a0b': "enrolled", '\u9000\u9009\u65e5\u5fd7': "recent",
            '\u8bfe\u8868\u9884\u89c8': "schedule", '\u6267\u884c\u8fdb\u5ea6': "activity", '\u8d26\u6237\u4e0e\u4f1a\u8bdd': "account",
        }
        self.pivot.addItem(name, name, icon=DeskIcon(icons[name]))
        self.page_names.append(name)
        self.compact_nav.addItem(name, icon=DeskIcon(icons[name]).qicon(), userData=name)
        return panel, layout

    def _open_compact_page(self):
        route = self.compact_nav.currentData()
        if route in self.page_names:
            self.pivot.setCurrentItem(route)

    @staticmethod
    def _add_toolbar_row(layout, *widgets):
        panel = QWidget()
        line = QHBoxLayout(panel)
        line.setContentsMargins(0, 0, 0, 0)
        for widget in widgets:
            line.addWidget(widget)
        line.addStretch(1)
        layout.addWidget(panel)

    def _build_query(self):
        panel, layout = self._page('\u67e5\u8be2')
        self.category = ComboBox(panel)
        for code, name in CATEGORY_NAMES.items():
            self.category.addItem(name, userData=code)
            if code == "SYKC":
                self.category.setItemEnabled(self.category.count() - 1, False)
        self.category.currentIndexChanged.connect(self._show_category_filters)
        self.category.currentIndexChanged.connect(self._category_changed)
        self.keyword = LineEdit(panel)
        self.keyword.setPlaceholderText('\u8bfe\u53f7\u3001\u8bfe\u540d\u6216\u6559\u5e08')
        self.keyword.returnPressed.connect(self.refresh_courses)
        refresh = PrimaryPushButton('\u624b\u52a8\u5237\u65b0', panel)
        refresh.clicked.connect(self.refresh_courses)
        reset = PushButton('\u91cd\u7f6e\u7b5b\u9009', panel)
        reset.clicked.connect(self.reset_query)
        filters_button = PushButton(DeskIcon("filters"), '\u9ad8\u7ea7\u7b5b\u9009', panel)
        top = QHBoxLayout()
        top.addWidget(self.category)
        top.addWidget(self.keyword, 1)
        top.addWidget(filters_button)
        top.addWidget(refresh)
        layout.addLayout(top)
        self.filter_line = QWidget(panel)
        filter_layout = QGridLayout(self.filter_line)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        self.filter_widgets = {}
        for index, (key, title) in enumerate(FILTER_NAMES.items()):
            widget = ComboBox(panel) if key in DICTIONARY else LineEdit(panel)
            if isinstance(widget, ComboBox):
                widget.addItem(title + '\uff1a\u5168\u90e8', userData="")
            else:
                widget.setPlaceholderText(title)
            filter_layout.addWidget(widget, index // 3, index % 3)
            self.filter_widgets[key] = widget
        layout.addWidget(self.filter_line)
        self.advanced_filters = False
        filters_button.clicked.connect(self._toggle_advanced_filters)
        self.credit_min = SpinBox(panel)
        self.credit_max = SpinBox(panel)
        for box in (self.credit_min, self.credit_max):
            box.setRange(0, 30)
        self.only_available = DeskSwitch('\u4ec5\u672a\u6ee1', panel)
        self.exclude_conflict = DeskSwitch('\u6392\u9664\u51b2\u7a81', panel)
        self.only_available.toggled.connect(self._section_filter_changed)
        self.exclude_conflict.toggled.connect(self._section_filter_changed)
        self.sort_mode = ComboBox(panel)
        for title, mode in (('\u9ed8\u8ba4\u987a\u5e8f', "default"), ('\u6309\u8bfe\u53f7', "course"),
                            ('\u6309\u6559\u5e08', "teacher"), ('\u6309\u5269\u4f59\u540d\u989d', "seats")):
            self.sort_mode.addItem(title, userData=mode)
        save_filter = PushButton('\u4fdd\u5b58\u7b5b\u9009\u5668', panel)
        save_filter.clicked.connect(self.save_filter)
        self.saved_filters = ComboBox(panel)
        self.saved_filters.addItem('\u5df2\u5b58\u7b5b\u9009\u5668', userData="")
        self.saved_filters.currentIndexChanged.connect(self.apply_filter)
        self.search_history = ComboBox(panel)
        self.search_history.addItem('\u6700\u8fd1\u67e5\u8be2', userData="")
        self.search_history.currentIndexChanged.connect(self.apply_history)
        self._add_toolbar_row(layout, BodyLabel('\u5b66\u5206 \u2265', panel), self.credit_min, BodyLabel('\u2264', panel),
                              self.credit_max, self.only_available, self.exclude_conflict, self.sort_mode)
        self._add_toolbar_row(layout, self.search_history, self.saved_filters, save_filter, reset)
        self.query_info = BodyLabel('\u5b66\u5206 0 \u8868\u793a\u4e0d\u9650', panel)
        self.query_info.setProperty("role", "muted")
        prev_button = PushButton('\u4e0a\u4e00\u9875', panel)
        next_button = PushButton('\u4e0b\u4e00\u9875', panel)
        prev_button.clicked.connect(lambda: self.change_page(-1))
        next_button.clicked.connect(lambda: self.change_page(1))
        summary = QHBoxLayout()
        summary.addWidget(self.query_info, 1)
        summary.addWidget(prev_button)
        summary.addWidget(next_button)
        layout.addLayout(summary)
        self.course_tree = QTreeWidget(panel)
        self.course_tree.setColumnCount(11)
        self.course_tree.setHeaderLabels(['\u8bfe\u53f7', '\u8bfe\u7a0b / \u6559\u5b66\u73ed', '\u5f00\u8bfe\u5355\u4f4d', '\u6027\u8d28', '\u7c7b\u522b', '\u6559\u5e08',
                                          '\u5b66\u5206', '\u5b66\u65f6', '\u65f6\u95f4\u5730\u70b9', '\u5df2\u9009/\u5bb9\u91cf', '\u72b6\u6001'])
        self.course_tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.course_tree.setUniformRowHeights(True)
        self.course_tree.setAllColumnsShowFocus(True)
        self.course_tree.header().setStretchLastSection(False)
        self.course_tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.course_tree.header().setSectionResizeMode(8, QHeaderView.Stretch)
        self.course_tree.header().setSectionResizeMode(10, QHeaderView.ResizeToContents)
        for column, width in {0: 114, 2: 116, 3: 54, 4: 88, 5: 100, 6: 52, 7: 52, 9: 84}.items():
            self.course_tree.setColumnWidth(column, width)
        self.course_tree.itemSelectionChanged.connect(self._update_course_detail)
        self.catalog_empty = EmptyTableLabel(self.course_tree, '\u8fde\u63a5\u9009\u8bfe\u670d\u52a1\u540e\u53ef\u67e5\u8be2\u6559\u5b66\u73ed')
        layout.addWidget(self.course_tree, 1)
        detail = QFrame(panel)
        detail.setObjectName("band")
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(12, 8, 12, 8)
        self.course_detail = BodyLabel('\u9009\u4e2d\u4e00\u4e2a\u6559\u5b66\u73ed\u67e5\u770b\u8be6\u7ec6\u4fe1\u606f', detail)
        self.course_detail.setWordWrap(True)
        detail_layout.addWidget(self.course_detail)
        self.add_course_button = PrimaryPushButton(DeskIcon("add", "on_accent"), '\u6dfb\u52a0\u5230\u2026', detail)
        self.add_course_button.clicked.connect(self._open_course_actions)
        self.class_detail_button = PushButton('\u6559\u5b66\u73ed\u8be6\u60c5', detail)
        self.class_detail_button.clicked.connect(self.show_class_details)
        self.test_button = PushButton('\u6d4b\u8bd5\u9009\u8bfe\u901a\u8def\uff08\u771f\u5b9e\u9009\u8bfe\uff09', panel)
        self.test_button.clicked.connect(self.test_selection)
        self._add_toolbar_row(detail_layout, self.add_course_button, self.class_detail_button, self.test_button)
        layout.addWidget(detail)
        self._update_course_detail()
        self._show_category_filters()

    def _build_local_pages(self):
        panel, layout = self._page('\u6536\u85cf')
        self.favorites_table = self.make_table(['\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5b66\u73ed', '\u6559\u5e08'])
        layout.addWidget(self.favorites_table)
        remove = PushButton('\u79fb\u9664\u9009\u4e2d\u6536\u85cf', panel)
        remove.clicked.connect(lambda: self.remove_local("favorite", self.favorites_table))
        layout.addWidget(remove)
        panel, layout = self._page('\u9009\u8bfe\u6e05\u5355')
        self.plan_picker = ComboBox(panel)
        self.plan_picker.addItem('\u6211\u7684\u6e05\u5355', userData='\u6211\u7684\u6e05\u5355')
        create_plan = PushButton('\u521b\u5efa\u6e05\u5355', panel)
        create_plan.clicked.connect(self._open_plan_dialog)
        self._add_toolbar_row(layout, self.plan_picker, create_plan)
        self.plan_table = self.make_table(['\u987a\u5e8f', '\u6e05\u5355', '\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5b66\u73ed', '\u6559\u5e08', '\u5907\u6ce8'])
        layout.addWidget(self.plan_table)
        plan_up = PushButton('\u9009\u4e2d\u8bfe\u7a0b\u4e0a\u79fb', panel)
        plan_down = PushButton('\u9009\u4e2d\u8bfe\u7a0b\u4e0b\u79fb', panel)
        plan_up.clicked.connect(lambda: self.move_plan(-1))
        plan_down.clicked.connect(lambda: self.move_plan(1))
        remove = PushButton('\u4ece\u6e05\u5355\u79fb\u9664\u9009\u4e2d\u8bfe\u7a0b', panel)
        remove.clicked.connect(lambda: self.remove_local("plan", self.plan_table))
        export = PushButton('\u5bfc\u51fa\u8ba1\u5212', panel)
        export.clicked.connect(self.export_plans)
        import_button = PushButton('\u5bfc\u5165\u8ba1\u5212', panel)
        import_button.clicked.connect(self.import_plans)
        self._add_toolbar_row(layout, plan_up, plan_down, remove, export, import_button)
        panel, layout = self._page('\u5fd7\u613f\u6e05\u5355')
        layout.addWidget(BodyLabel('\u7b2c\u4e00\u9636\u6bb5\u8fdc\u7aef\u5fd7\u613f\u63d0\u4ea4\u5f85\u9a8c\u8bc1\uff1b\u6b64\u5904\u4fdd\u5b58\u672c\u5730\u8349\u7a3f\u3002', panel))
        self.volunteer_rank = SpinBox(panel)
        self.volunteer_rank.setRange(1, 9)
        self.volunteer_rank.setValue(1)
        self._add_toolbar_row(layout, BodyLabel('\u5fd7\u613f\u5e8f\u53f7', panel), self.volunteer_rank)
        self.volunteer_table = self.make_table(['\u5fd7\u613f', '\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5b66\u73ed'])
        layout.addWidget(self.volunteer_table)
        remove = PushButton('\u79fb\u9664\u9009\u4e2d\u5fd7\u613f\u8349\u7a3f', panel)
        remove.clicked.connect(lambda: self.remove_local("volunteer_draft", self.volunteer_table))
        layout.addWidget(remove)

    def _build_tasks(self):
        panel, layout = self._page('\u5019\u8865')
        self.watch_interval = SpinBox(panel)
        self.watch_interval.setRange(1, 3600)
        self.watch_interval.setValue(15)
        self.watch_start = DateTimePicker('\u9009\u62e9\u5f00\u59cb\u65e5\u671f\uff08\u53ef\u9009\uff09', panel)
        self.watch_end = DateTimePicker('\u9009\u62e9\u622a\u6b62\u65e5\u671f\uff08\u53ef\u9009\uff09', panel)
        self.watch_prevent_sleep = DeskSwitch('\u8fd0\u884c\u65f6\u963b\u6b62\u7535\u8111\u81ea\u52a8\u7761\u7720', panel)
        self.watch_prevent_sleep.setChecked(True)
        self._add_toolbar_row(layout, BodyLabel('\u626b\u63cf\u9891\u6b21\uff08\u79d2\uff09', panel), self.watch_interval, self.watch_prevent_sleep)
        self._add_toolbar_row(layout, self.watch_start, self.watch_end)
        self.watch_table = self.make_table(['\u8bfe\u7a0b', '\u6559\u5b66\u73ed', '\u9891\u6b21', '\u6700\u8fd1\u626b\u63cf', '\u542f\u7528', '\u72b6\u6001'])
        layout.addWidget(self.watch_table)
        toggle = PushButton('\u542f\u7528 / \u6682\u505c\u9009\u4e2d\u5019\u8865', panel)
        toggle.clicked.connect(lambda: self.toggle_task("watch", self.watch_table))
        update = PushButton('\u66f4\u65b0\u9009\u4e2d\u4efb\u52a1\u9891\u6b21\u4e0e\u9632\u7761\u7720', panel)
        update.clicked.connect(self.update_watch)
        remove = PushButton('\u5220\u9664\u9009\u4e2d\u5019\u8865', panel)
        remove.clicked.connect(lambda: self.remove_local("watch", self.watch_table))
        self._add_toolbar_row(layout, toggle, update, remove)
        panel, layout = self._page('\u62a2\u8bfe')
        self.rush_dialog, rush_form = self._form_dialog('\u521b\u5efa\u62a2\u8bfe\u4efb\u52a1')
        self.rush_name = LineEdit(self.rush_dialog)
        self.rush_name.setPlaceholderText('\u4efb\u52a1\u540d\u79f0')
        self.rush_start = DateTimePicker('\u9009\u62e9\u5f00\u59cb\u65e5\u671f', self.rush_dialog)
        self.rush_end = DateTimePicker('\u9009\u62e9\u622a\u6b62\u65e5\u671f\uff08\u53ef\u9009\uff09', self.rush_dialog)
        self.rush_prevent_sleep = DeskSwitch('\u8fd0\u884c\u65f6\u963b\u6b62\u7535\u8111\u81ea\u52a8\u7761\u7720', self.rush_dialog)
        self.rush_prevent_sleep.setChecked(True)
        rush_form.addRow('\u540d\u79f0', self.rush_name)
        rush_form.addRow('\u5f00\u59cb\uff08\u5317\u4eac\u65f6\u95f4\uff09', self.rush_start)
        rush_form.addRow('\u622a\u6b62\uff08\u5317\u4eac\u65f6\u95f4\uff09', self.rush_end)
        self.rush_max_success = SpinBox(panel)
        self.rush_max_success.setRange(1, 30)
        self.rush_max_success.setValue(1)
        self.rush_credit_cap = SpinBox(panel)
        self.rush_credit_cap.setRange(0, 40)
        self.rush_credit_cap.setValue(0)
        self.rush_on_full = ComboBox(panel)
        self.rush_on_full.addItem('\u6ee1\u989d\uff1a\u540c\u7ec4\u4e0b\u4e2a\u6559\u5e08', userData="next_teacher")
        self.rush_on_full.addItem('\u6ee1\u989d\uff1a\u4e0b\u95e8\u8bfe', userData="next_course")
        self.rush_on_full.addItem('\u6ee1\u989d\uff1a\u505c\u6b62', userData="stop")
        self.rush_on_conflict = ComboBox(panel)
        self.rush_on_conflict.addItem('\u51b2\u7a81/\u5b66\u5206\uff1a\u4e0b\u95e8\u8bfe', userData="next_course")
        self.rush_on_conflict.addItem('\u51b2\u7a81/\u5b66\u5206\uff1a\u505c\u6b62', userData="stop")
        self.rush_on_other = ComboBox(panel)
        self.rush_on_other.addItem('\u5176\u4ed6\u9519\u8bef\uff1a\u4e0b\u95e8\u8bfe', userData="next_course")
        self.rush_on_other.addItem('\u5176\u4ed6\u9519\u8bef\uff1a\u505c\u6b62', userData="stop")
        rush_form.addRow('\u6700\u591a\u9009\u4e2d', self.rush_max_success)
        rush_form.addRow('\u76ee\u6807\u603b\u5b66\u5206\uff080 \u4e0d\u9650\uff09', self.rush_credit_cap)
        rush_form.addRow('\u540d\u989d\u5df2\u6ee1', self.rush_on_full)
        rush_form.addRow('\u51b2\u7a81\u6216\u5b66\u5206\u9650\u5236', self.rush_on_conflict)
        rush_form.addRow('\u5176\u4ed6\u9519\u8bef', self.rush_on_other)
        rush_form.addRow(self.rush_prevent_sleep)
        self._form_buttons(self.rush_dialog, rush_form, '\u521b\u5efa\u4efb\u52a1')
        layout.addWidget(BodyLabel('\u9884\u9009\u6c60 \xb7 \u6309\u8868\u4e2d\u987a\u5e8f\u5904\u7406\uff0c\u540c\u4e00\u95e8\u8bfe\u7684\u6559\u5b66\u73ed\u4f5c\u4e3a\u5907\u9009', panel))
        self.pool_table = self.make_table(['\u987a\u5e8f', '\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5b66\u73ed', '\u6559\u5e08'])
        layout.addWidget(self.pool_table)
        up, down, remove = (PushButton(text, panel) for text in ('\u4e0a\u79fb', '\u4e0b\u79fb', '\u79fb\u51fa\u9884\u9009\u6c60'))
        up.clicked.connect(lambda: self.move_pool(-1))
        down.clicked.connect(lambda: self.move_pool(1))
        remove.clicked.connect(self.remove_pool)
        self._add_toolbar_row(layout, up, down, remove)
        create = PrimaryPushButton('\u6309\u9884\u9009\u6c60\u987a\u5e8f\u521b\u5efa\u62a2\u8bfe\u4efb\u52a1', panel)
        create.clicked.connect(self._open_rush_dialog)
        test_pool = PushButton('\u6d4b\u8bd5\u9009\u4e2d\u9884\u9009\u6c60\u6559\u5b66\u73ed\u7684\u9009\u8bfe\u901a\u8def\uff08\u771f\u5b9e\u9009\u8bfe\uff09', panel)
        test_pool.clicked.connect(self.test_pool_selection)
        self._add_toolbar_row(layout, create, test_pool)
        layout.addWidget(BodyLabel('\u5df2\u5efa\u4efb\u52a1', panel))
        self.rush_table = self.make_table(['\u4efb\u52a1', '\u5f00\u59cb\u65f6\u95f4', '\u542f\u7528', '\u72b6\u6001'])
        layout.addWidget(self.rush_table)
        toggle = PushButton('\u542f\u7528 / \u6682\u505c\u9009\u4e2d\u4efb\u52a1', panel)
        toggle.clicked.connect(lambda: self.toggle_task("rush", self.rush_table))
        remove = PushButton('\u5220\u9664\u9009\u4e2d\u62a2\u8bfe\u4efb\u52a1', panel)
        remove.clicked.connect(lambda: self.remove_local("rush", self.rush_table))
        self._add_toolbar_row(layout, toggle, remove)

    def _build_results(self):
        panel, layout = self._page('\u5df2\u9009\u8bfe\u7a0b')
        refresh = PushButton('\u5237\u65b0\u5df2\u9009', panel)
        refresh.clicked.connect(self.refresh_selected)
        self.withdraw_button = PushButton('\u9000\u9009\u9009\u4e2d\u8bfe\u7a0b', panel)
        self.withdraw_button.setEnabled(False)
        self.withdraw_button.clicked.connect(self.withdraw_selected)
        self._add_toolbar_row(layout, refresh, self.withdraw_button)
        self.selected_table = self.make_table(['\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5b66\u73ed', '\u6559\u5e08', '\u5b66\u5206', '\u65f6\u95f4\u5730\u70b9', '\u53ef\u9000\u9009'])
        self.selected_table.itemSelectionChanged.connect(self._update_withdraw_button)
        layout.addWidget(self.selected_table)
        panel, layout = self._page('\u9000\u9009\u65e5\u5fd7')
        refresh = PushButton('\u5237\u65b0\u9000\u9009\u65e5\u5fd7', panel)
        refresh.clicked.connect(self.refresh_return_logs)
        self.return_keyword = LineEdit(panel)
        self.return_keyword.setPlaceholderText('\u6309\u8bfe\u53f7\u3001\u8bfe\u540d\u3001\u6559\u5e08\u3001\u64cd\u4f5c\u7c7b\u578b\u7b5b\u9009')
        self.return_keyword.textChanged.connect(self._filter_return_logs)
        self._add_toolbar_row(layout, self.return_keyword, refresh)
        self.current_logs = []
        self.return_table = self.make_table(['\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5e08', '\u9000\u9009\u65f6\u95f4', '\u64cd\u4f5c\u7c7b\u578b',
                                             '\u64cd\u4f5c\u4eba', '\u5fd7\u613f', '\u6821\u533a', '\u5b66\u5206'])
        layout.addWidget(self.return_table)
        panel, layout = self._page('\u8bfe\u8868\u9884\u89c8')
        layout.addWidget(BodyLabel('\u5df2\u9009\u4e3a\u786e\u5b9a\u5b89\u6392\uff1b\u6e05\u5355\u4e2d\u7684\u8bfe\u7a0b\u4e3a\u6682\u5b9a\u5b89\u6392\u3002', panel))
        self.preview_week = SpinBox(panel)
        self.preview_week.setRange(1, 25)
        self.preview_week.setValue(9)
        self.preview_week.valueChanged.connect(self.refresh_preview)
        self.preview_plan_picker = ComboBox(panel)
        self.preview_plan_picker.addItem('\u4ec5\u5df2\u9009', userData="")
        self.preview_plan_picker.currentIndexChanged.connect(self.refresh_preview)
        self._add_toolbar_row(layout, BodyLabel('\u7b2c\u51e0\u5468', panel), self.preview_week,
                  BodyLabel('\u53e0\u52a0\u6e05\u5355', panel), self.preview_plan_picker)
        self.preview_grid = self.make_table(['\u8282\u6b21', '\u5468\u4e00', '\u5468\u4e8c', '\u5468\u4e09', '\u5468\u56db', '\u5468\u4e94', '\u5468\u516d', '\u5468\u65e5'])
        self.preview_grid.setRowCount(12)
        self.preview_grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.preview_grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.preview_grid.horizontalHeader().setStretchLastSection(False)
        layout.addWidget(self.preview_grid)
        self.preview_table = self.make_table(['\u72b6\u6001', '\u8bfe\u53f7', '\u8bfe\u7a0b', '\u6559\u5e08', '\u65f6\u95f4\u5730\u70b9'])
        layout.addWidget(self.preview_table)
        refresh = PushButton('\u5237\u65b0\u9884\u89c8', panel)
        refresh.clicked.connect(self._refresh_preview_from_service)
        layout.addWidget(refresh)
        panel, layout = self._page('\u6267\u884c\u8fdb\u5ea6')
        self.progress_status = BodyLabel('\u5c1a\u65e0\u6267\u884c\u4efb\u52a1', panel)
        layout.addWidget(self.progress_status)
        history = PushButton('\u67e5\u770b\u6700\u8fd1\u6267\u884c\u8bb0\u5f55\u4e0e\u9636\u6bb5\u8017\u65f6', panel)
        history.clicked.connect(self.load_operation_history)
        layout.addWidget(history)
        self.progress_table = self.make_table(['\u65f6\u95f4', '\u6559\u5b66\u73ed', '\u9636\u6bb5', '\u9636\u6bb5\u8017\u65f6 ms', '\u7d2f\u8ba1\u8017\u65f6 ms', '\u7ed3\u679c / \u4e2d\u6587\u6d88\u606f'])
        layout.addWidget(self.progress_table)

    def _build_session(self):
        panel, layout = self._page('\u8d26\u6237\u4e0e\u4f1a\u8bdd')
        self.auto_relogin = DeskSwitch('\u4f1a\u8bdd\u88ab\u9876\u51fa\u540e\u81ea\u52a8\u5c1d\u8bd5\u91cd\u65b0\u767b\u5f55', panel)
        self.auto_relogin.stateChanged.connect(self.save_session_options)
        layout.addWidget(self.auto_relogin)
        layout.addWidget(BodyLabel('\u9700\u8981\u56fe\u5f62\u6216\u77ed\u4fe1\u4e8c\u6b21\u9a8c\u8bc1\u65f6\uff0c\u4efb\u52a1\u4f1a\u7b49\u5f85\u4f60\u5b8c\u6210\u3002', panel))
        activate = PushButton('\u624b\u52a8\u6fc0\u6d3b\u4f1a\u8bdd', panel)
        activate.clicked.connect(self.connect_service)
        layout.addWidget(activate)

    def _show_category_filters(self, *_):
        category = self.category.currentData() or "TJKC"
        active = FILTERS.get(category, {})
        for key, widget in self.filter_widgets.items():
            widget.setVisible(key in active)
        self.filter_widgets["department"].setPlaceholderText(
            '\u5f00\u8bfe\u5355\u4f4d\u4ee3\u7801' if category == "QXKC" else '\u5b66\u9662\u4ee3\u7801')
        self.filter_line.setVisible(bool(active) and self.advanced_filters)

    def _toggle_advanced_filters(self):
        self.advanced_filters = not self.advanced_filters
        self._show_category_filters()

    def _form_dialog(self, title):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(400)
        form = QFormLayout(dialog)
        form.setContentsMargins(20, 20, 20, 20)
        form.setVerticalSpacing(10)
        return dialog, form

    @staticmethod
    def _form_buttons(dialog, form, confirm):
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=dialog)
        buttons.button(QDialogButtonBox.Ok).setText(confirm)
        buttons.button(QDialogButtonBox.Ok).setProperty("variant", "primary")
        buttons.button(QDialogButtonBox.Cancel).setText('\u53d6\u6d88')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

    def _open_plan_dialog(self):
        if not self._ready():
            return
        dialog, form = self._form_dialog('\u521b\u5efa\u9009\u8bfe\u6e05\u5355')
        name = LineEdit(dialog)
        target = SpinBox(dialog)
        target.setRange(0, 40)
        form.addRow('\u6e05\u5355\u540d\u79f0', name)
        form.addRow('\u76ee\u6807\u5b66\u5206', target)
        self._form_buttons(dialog, form, '\u521b\u5efa\u6e05\u5355')
        if dialog.exec_() == QDialog.Accepted:
            self.create_plan(name.text(), target.value())
        dialog.deleteLater()

    def _open_rush_dialog(self):
        if self._ready() and self.rush_dialog.exec_() == QDialog.Accepted:
            self.create_rush()

    def _open_course_actions(self):
        if not self._ready():
            return
        row = self._chosen()
        if not row:
            return
        dialog, form = self._form_dialog('\u6dfb\u52a0\u6559\u5b66\u73ed')
        heading = BodyLabel(f"{row['course_name']} \u00b7 {row['teacher'] or '\u6559\u5e08\u672a\u5b9a'}", dialog)
        heading.setObjectName("detailTitle")
        heading.setWordWrap(True)
        form.addRow(heading)
        destination = ComboBox(dialog)
        for label, kind in (('\u6536\u85cf', "favorite"), ('\u9009\u8bfe\u6e05\u5355', "plan"), ('\u5fd7\u613f\u8349\u7a3f', "volunteer_draft"),
                            ('\u5019\u8865\u76d1\u6d4b', "watch"), ('\u62a2\u8bfe\u9884\u9009\u6c60', "pool")):
            destination.addItem(label, userData=kind)
        plans = ComboBox(dialog)
        for index in range(self.plan_picker.count()):
            plans.addItem(self.plan_picker.itemText(index), userData=self.plan_picker.itemData(index))
        note = LineEdit(dialog)
        note.setPlaceholderText('\u6e05\u5355\u5907\u6ce8\uff08\u53ef\u9009\uff09')
        rank = SpinBox(dialog)
        rank.setRange(1, 9)
        rank.setValue(self.volunteer_rank.value())
        form.addRow('\u6dfb\u52a0\u5230', destination)
        form.addRow('\u6e05\u5355', plans)
        form.addRow('\u5907\u6ce8', note)
        form.addRow('\u5fd7\u613f\u5e8f\u53f7', rank)
        def update_fields():
            for field, kind in ((plans, "plan"), (note, "plan"), (rank, "volunteer_draft")):
                visible = destination.currentData() == kind
                field.setVisible(visible)
                form.labelForField(field).setVisible(visible)
        destination.currentIndexChanged.connect(update_fields)
        update_fields()
        self._form_buttons(dialog, form, '\u6dfb\u52a0')
        if dialog.exec_() == QDialog.Accepted:
            kind = destination.currentData()
            if kind == "watch":
                self.add_watch()
            elif kind == "pool":
                self.add_pool()
            else:
                self.save_selected(kind, plans.currentData(), note.text(), rank.value())
        dialog.deleteLater()

    def _category_changed(self, *_):
        self.page_number = 0
        self._loaded_courses = None
        self.current_rows = []
        self.course_tree.clear()
        self.catalog_empty.setText('\u5237\u65b0\u540e\u663e\u793a\u5f53\u524d\u5206\u7c7b\u7684\u6559\u5b66\u73ed')
        self.query_info.setText('\u5df2\u5207\u6362\u8bfe\u7a0b\u5206\u7c7b')
        self._section_filter_changed()

    def _refresh_visible_catalog(self):
        if self.stack.currentIndex() == 0 and self.isVisible():
            self.refresh_courses()

    def reset_query(self):
        self.keyword.clear()
        self.credit_min.setValue(0)
        self.credit_max.setValue(0)
        self.only_available.setChecked(False)
        self.exclude_conflict.setChecked(False)
        self.sort_mode.setCurrentIndex(0)
        for widget in self.filter_widgets.values():
            if isinstance(widget, ComboBox):
                widget.setCurrentIndex(0)
            else:
                widget.clear()
        self.page_number = 0
        if self.client:
            self.refresh_courses()

    def _ready(self):
        if self.client and self.store and self.account_uuid == getattr(accounts.current, "uuid", None):
            return True
        self.warn('\u5c1a\u672a\u8fde\u63a5', '\u8bf7\u5148\u8fde\u63a5\u9009\u8bfe\u670d\u52a1')
        return False

    def on_account_changed(self):
        self.query_filter_timer.stop()
        if self.executor:
            self.executor.cancel.set()
        if self.scheduler:
            self.scheduler.stop()
        self.client = self.store = self.executor = self.scheduler = None
        self.account_uuid = self.batch_code = ""
        self.connection_id = ""
        self.auto_relogin_enabled = False
        if hasattr(self, "course_tree"):
            self.catalog_empty.setText('\u8fde\u63a5\u9009\u8bfe\u670d\u52a1\u540e\u53ef\u67e5\u8be2\u6559\u5b66\u73ed')
            self.course_tree.clear()
            for table in (self.favorites_table, self.plan_table, self.volunteer_table,
                          self.watch_table, self.pool_table, self.rush_table,
                          self.selected_table, self.return_table, self.preview_table, self.progress_table):
                table.setRowCount(0)
            self.current_rows = []
            self._loaded_courses = None
            self._update_course_detail()
            self.current_selected = []
            self.current_logs = []
            self.withdraw_button.setEnabled(False)
            for combo, label, default in ((self.saved_filters, '\u5df2\u5b58\u7b5b\u9009\u5668', ""),
                                          (self.search_history, '\u6700\u8fd1\u67e5\u8be2', ""),
                                          (self.plan_picker, '\u6211\u7684\u6e05\u5355', '\u6211\u7684\u6e05\u5355'),
                                          (self.preview_plan_picker, '\u4ec5\u5df2\u9009', "")):
                combo.blockSignals(True)
                combo.clear()
                combo.addItem(label, userData=default)
                combo.blockSignals(False)
            self.refresh_preview()
        if hasattr(self, "session_status"):
            self.session_status.setText('\u8bf7\u9009\u62e9\u8d26\u6237\u5e76\u8fde\u63a5\u9009\u8bfe\u670d\u52a1' if accounts.current else '\u8bf7\u5148\u6dfb\u52a0\u8d26\u6237')

    def connect_service(self):
        if not self.require_account():
            return

        def connect(session):
            client = SelectionClient(session)
            return client, client.bootstrap(), client.categories(), client.dictionary()

        self.session_status.setText('\u6b63\u5728\u8fde\u63a5\u9009\u8bfe\u670d\u52a1\u2026')
        self.start_job("course_selection", '\u6b63\u5728\u8fde\u63a5\u9009\u8bfe\u670d\u52a1\u2026', connect, self._connected)

    def _connected(self, result):
        client, info, categories, dictionary = result
        account = accounts.current
        if account is None:
            return
        if self.executor:
            self.executor.cancel.set()
        if self.scheduler:
            self.scheduler.stop()
        self.client = client
        self.account_uuid = account.uuid
        self.batch_code = info["batch"]
        self.connection_id = str(uuid.uuid4())
        client.expected_batch = self.batch_code
        self.store = SelectionStore(Path(account_data_directory(account)) / "course_selection.db")
        def report(event, account_uuid=self.account_uuid, batch_code=self.batch_code,
                   connection_id=self.connection_id):
            self.progress_signal.emit({"account_uuid": account_uuid, "batch_code": batch_code,
                                       "connection_id": connection_id, **event})
        self.executor = SelectionExecutor(client, progress=report)
        self.scheduler = SelectionScheduler(self.store, self.account_uuid, self.batch_code, client,
                                            self.executor, progress=report,
                                            refresh_client=self._background_relogin,
                                            health_enabled=lambda: True)
        self.category.clear()
        for entry in categories:
            self.category.addItem(entry["name"] or CATEGORY_NAMES.get(entry["type"], entry["type"]),
                                  userData=entry["type"])
        self.category.addItem(CATEGORY_NAMES["SYKC"], userData="SYKC")
        self.category.setItemEnabled(self.category.count() - 1, False)
        self._load_dictionary(dictionary)
        self.refresh_local()
        settings = self.store.get(self.account_uuid, self.batch_code, "config", "session") or {}
        self.auto_relogin.blockSignals(True)
        self.auto_relogin.setChecked(bool(settings.get("auto_relogin")))
        self.auto_relogin_enabled = self.auto_relogin.isChecked()
        self.auto_relogin.blockSignals(False)
        self.scheduler.start()
        self.session_status.setText(f"\u5df2\u8fde\u63a5 \u00b7 {info.get('term') or ''}")
        self.session_status.setToolTip(f"\u5f53\u524d\u6279\u6b21 {self.batch_code}")
        self.success('\u8fde\u63a5\u6210\u529f', '\u9009\u8bfe\u4e1a\u52a1\u4f1a\u8bdd\u5df2\u5efa\u7acb')
        self._sync_page(self.page_names[self.stack.currentIndex()])

    def _background_relogin(self):
        if not self.auto_relogin_enabled:
            return False
        account = accounts.current
        if not account or account.uuid != self.account_uuid:
            raise RuntimeError('\u8d26\u6237\u5df2\u5207\u6362')
        session = account.session_manager.get_session("course_selection")
        session.ensure_login(account.username, account.password, force=True, account=account,
                             mfa_provider=account.session_manager.mfa_provider)
        self.client.bootstrap()
        return True

    def _load_dictionary(self, data):
        for key, widget in self.filter_widgets.items():
            if not isinstance(widget, ComboBox):
                continue
            widget.clear()
            widget.addItem(FILTER_NAMES[key] + '\uff1a\u5168\u90e8', userData="")
            for item in data.get(DICTIONARY[key]) or []:
                widget.addItem(str(item.get("name") or item.get("code")), userData=str(item.get("code") or ""))

    def _filters(self):
        active = FILTERS.get(self.category.currentData() or "TJKC", {})
        result = {}
        for key in active:
            widget = self.filter_widgets[key]
            value = widget.currentData() if isinstance(widget, ComboBox) else widget.text().strip()
            if value:
                result[key] = str(value)
        return result

    def refresh_courses(self):
        self.query_filter_timer.stop()
        if not self._ready():
            return
        category = self.category.currentData()
        keyword = self.keyword.text().strip()
        filters = self._filters()
        low, high = self.credit_min.value() or None, self.credit_max.value() or None
        available = self.only_available.isChecked()
        sort_mode = self.sort_mode.currentData() or "default"
        conflict = "1" if self.exclude_conflict.isChecked() else "2"

        full_scan = bool(low or high or available or conflict == "1")
        if full_scan:
            self.page_number = 0
        page = self.page_number

        def query(_):
            self.client.bootstrap()
            if full_scan:
                courses = self.client.all_courses(category, keyword=keyword, filters=filters, conflict=conflict)
                count = len(courses)
            else:
                courses, count = self.client.list_courses(category, keyword=keyword, filters=filters,
                                                         conflict=conflict, page=page)
            rows = flatten_courses(category, courses)
            if low or high:
                rows = filter_by_credit(rows, low, high)
            if sort_mode == "course":
                rows.sort(key=lambda item: (item.get("course_number") or "", item.get("class_index") or ""))
            elif sort_mode == "teacher":
                rows.sort(key=lambda item: (item.get("teacher") or "", item.get("course_number") or ""))
            elif sort_mode == "seats":
                def seats(item):
                    try:
                        return int(item.get("capacity")) - int(item.get("selected"))
                    except (ValueError, TypeError):
                        return -1
                rows.sort(key=seats, reverse=True)
            state = {"category": category, "keyword": keyword, "filters": filters,
                     "credit_min": low or 0, "credit_max": high or 0,
                     "available": available, "exclude_conflict": conflict == "1",
                     "sort_mode": sort_mode}
            return rows, count, full_scan, state

        self.query_info.setText('\u6b63\u5728\u67e5\u8be2\u8bfe\u7a0b\u2026')
        self.catalog_empty.setText('\u6b63\u5728\u67e5\u8be2\u6559\u5b66\u73ed\u2026')
        self.start_job("course_selection", '\u6b63\u5728\u67e5\u8be2\u8bfe\u7a0b\u2026', query, self._courses_loaded)

    def _courses_loaded(self, result):
        rows, count, full_scan, state = result
        self._loaded_courses = result
        self.page_total = count
        self._apply_section_filters()
        if self.store:
            key = json.dumps(state, ensure_ascii=False, sort_keys=True)
            self.store.put(self.account_uuid, self.batch_code, "search_history", key, state)
            self._populate_history()

    @staticmethod
    def _row_states(row):
        states = []
        if str(row.get("is_chosen")) == "1":
            states.append(('\u5df2\u9009', "enrolled", "accent"))
        try:
            capacity = int(row.get("capacity"))
            full = capacity > 0 and int(row.get("selected")) >= capacity
        except (ValueError, TypeError):
            full = False
        if str(row.get("is_full")) == "1" or full:
            states.append(('\u5df2\u6ee1', "full", "full"))
        if str(row.get("is_conflict")) == "1":
            states.append(('\u51b2\u7a81', "conflict", "conflict"))
        return states or [('\u53ef\u67e5', "available", "available")]

    def _apply_section_filters(self, *_):
        if self._loaded_courses is None:
            return
        rows, count, full_scan, state = self._loaded_courses
        category = state["category"]
        if category != self.category.currentData() and self.sender() is not None:
            return
        states = [(row, self._row_states(row)) for row in rows]
        states = [(row, status) for row, status in states
                  if not ((self.only_available.isChecked() and any(item[1] == "full" for item in status))
                          or (self.exclude_conflict.isChecked() and any(item[1] == "conflict" for item in status)))]
        self.current_rows = [row for row, _ in states]
        self.catalog_empty.setText('\u6ca1\u6709\u7b26\u5408\u5f53\u524d\u7b5b\u9009\u6761\u4ef6\u7684\u6559\u5b66\u73ed')
        self.course_tree.setUpdatesEnabled(False)
        self.course_tree.clear()
        parents = {}
        summaries = {}
        for row, statuses in states:
            key = row["course_number"] or row["class_id"]
            if category == "XGXK":
                parent = self.course_tree
            else:
                if key not in parents:
                    parents[key] = QTreeWidgetItem(self.course_tree,
                        [str(row["course_number"] or ""), str(row["course_name"] or ""),
                         str(row["department"] or ""), str(row["nature"] or ""),
                         str(row["course_kind"] or ""), "", str(row["credit"] or ""),
                         str(row["hours"] or ""), "", "", ""])
                parent = parents[key]
                summary = summaries.setdefault(key, {'\u53ef\u67e5': 0, '\u5df2\u9009': 0, '\u5df2\u6ee1': 0, '\u51b2\u7a81': 0})
                for label, _, _ in statuses:
                    summary[label] += 1
            section = QTreeWidgetItem(parent, [str(row["course_number"] or "") if category == "XGXK" else "",
                str(row["course_name"] if category == "XGXK" else row["class_index"] or '\u6559\u5b66\u73ed'),
                str(row["department"] or ""), str(row["nature"] or ""),
                str(row["course_kind"] or ""), str(row["teacher"] or ""),
                str(row["credit"] or ""), str(row["hours"] or ""), str(row["place"] or ""),
                f"{row['selected'] or 0}/{row['capacity'] or '?'}",
                " / ".join(label for label, _, _ in statuses)])
            section.setData(0, Qt.UserRole, row)
            _, icon, tone = statuses[-1]
            section.setIcon(10, DeskIcon(icon, tone).qicon())
            section.setToolTip(8, str(row["place"] or ""))
        for key, parent in parents.items():
            summary = summaries[key]
            parent.setText(10, ' \xb7 '.join(f"{number} {label}" for label, number in summary.items() if number))
            parent.setText(8, f"{parent.childCount()} \u4e2a\u6559\u5b66\u73ed")
            font = parent.font(1)
            font.setBold(True)
            parent.setFont(1, font)
        self.course_tree.setUpdatesEnabled(True)
        self._update_course_detail()
        self.query_info.setText(f"\u663e\u793a {len(states)} \u4e2a\u6559\u5b66\u73ed \u00b7 \u670d\u52a1\u7aef\u8bfe\u7a0b\u6570 {count} \u00b7 "
                                f"{'\u5df2\u5b8c\u6574\u5206\u9875' if full_scan else f'\u7b2c {self.page_number + 1} \u9875'}")

    def _section_filter_changed(self, *_):
        self._apply_section_filters()
        if self.client and self.store and self.account_uuid == getattr(accounts.current, "uuid", None):
            self.query_filter_timer.start()

    def change_page(self, delta):
        if not self._ready():
            return
        if self._loaded_courses and self._loaded_courses[2]:
            self.info('\u5df2\u663e\u793a\u5b8c\u6574\u7b5b\u9009\u7ed3\u679c', '\u672c\u6b21\u67e5\u8be2\u5df2\u8bfb\u53d6\u5168\u90e8\u5206\u9875')
            return
        proposed = self.page_number + delta
        if proposed < 0 or (delta > 0 and proposed * 50 >= self.page_total):
            return
        self.page_number = proposed
        self.refresh_courses()

    def show_class_details(self):
        if not self._ready():
            return
        row = self._chosen()
        if not row:
            return
        def render(response):
            data = response.get("data") or response.get("dataList") or {}
            detail = data[0] if isinstance(data, list) and data else data
            if not isinstance(detail, dict):
                detail = {}
            text = (f"\u8bfe\u53f7\uff1a{row.get('course_number')}\n\u6559\u5e08\uff1a{row.get('teacher')}\n"
                    f"\u5f00\u8bfe\u5355\u4f4d\uff1a{row.get('department')}\n\u8bfe\u7a0b\u6027\u8d28\uff1a{row.get('nature')}\n"
                    f"\u8bfe\u7a0b\u7c7b\u522b\uff1a{row.get('course_kind')}\n\u5b66\u5206/\u5b66\u65f6\uff1a{row.get('credit')}/{row.get('hours')}\n"
                    f"\u65f6\u95f4\u5730\u70b9\uff1a{detail.get('teachingPlace') or row.get('place')}\n"
                    f"\u5bb9\u91cf\uff1a{row.get('selected')}/{row.get('capacity')}\n"
                    f"\u6559\u5b66\u73ed\uff1a{row.get('class_id')}\n\u51b2\u7a81\uff1a{row.get('is_conflict')}\n\u6559\u6750\u8981\u6c42\uff1a{row.get('need_book')}")
            box = MessageBox('\u6559\u5b66\u73ed\u8be6\u60c5', text, self)
            box.cancelButton.hide()
            box.exec()
        self.start_job("course_selection", '\u6b63\u5728\u8bfb\u53d6\u6559\u5b66\u73ed\u8be6\u60c5\u2026',
                       lambda _: self.client.class_details(row["class_id"]), render)

    def _chosen(self):
        item = self.course_tree.currentItem()
        row = item.data(0, Qt.UserRole) if item else None
        if not row:
            self.warn('\u8bf7\u9009\u62e9\u6559\u5b66\u73ed', '\u5c55\u5f00\u8bfe\u7a0b\u5e76\u9009\u4e2d\u5177\u4f53\u6559\u5b66\u73ed')
        return row

    def _update_course_detail(self):
        item = self.course_tree.currentItem()
        row = item.data(0, Qt.UserRole) if item else None
        for button in (self.add_course_button, self.class_detail_button, self.test_button):
            button.setEnabled(bool(row))
        if not row:
            self.course_detail.setText('\u9009\u4e2d\u4e00\u4e2a\u6559\u5b66\u73ed\u67e5\u770b\u8be6\u7ec6\u4fe1\u606f')
            return
        facts = [row.get("course_number"), row.get("course_name"), row.get("teacher"),
                 row.get("department"), row.get("place")]
        self.course_detail.setText(' \xb7 '.join(str(fact) for fact in facts if fact))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "course_tree"):
            compact = event.size().width() < 1080
            self.pivot_scroll.setVisible(not compact)
            self.compact_nav.setVisible(compact)
            for column in (2, 3, 4, 7):
                self.course_tree.setColumnHidden(column, compact)

    @staticmethod
    def _local_item(row):
        keys = ("category", "course_number", "course_name", "class_id", "class_index",
                "teacher", "credit", "department", "nature", "course_kind", "hours", "place",
                "capacity", "selected", "is_full", "is_conflict", "is_chosen", "need_book", "has_test")
        return {key: row.get(key) for key in keys}

    @staticmethod
    def _parse_beijing_time(value):
        return (datetime.strptime(value, "%Y-%m-%d %H:%M").replace(
            tzinfo=ZoneInfo("Asia/Shanghai")).isoformat() if value else None)

    def _watch_times(self):
        try:
            start_at = self._parse_beijing_time(self.watch_start.value)
            end_at = self._parse_beijing_time(self.watch_end.value)
        except ValueError:
            self.warn('\u65f6\u95f4\u683c\u5f0f\u4e0d\u6b63\u786e', '\u4f7f\u7528\u5317\u4eac\u65f6\u95f4 YYYY-MM-DD HH:MM\uff0c\u6216\u7559\u7a7a')
            return None
        if end_at and datetime.fromisoformat(end_at).timestamp() <= time.time():
            self.warn('\u622a\u6b62\u65f6\u95f4\u5df2\u8fc7', '\u8bf7\u6307\u5b9a\u672a\u6765\u7684\u622a\u6b62\u65f6\u95f4')
            return None
        if start_at and end_at and datetime.fromisoformat(end_at) <= datetime.fromisoformat(start_at):
            self.warn('\u65f6\u95f4\u8303\u56f4\u65e0\u6548', '\u622a\u6b62\u65f6\u95f4\u5fc5\u987b\u665a\u4e8e\u5f00\u59cb\u65f6\u95f4')
            return None
        return start_at, end_at

    def save_selected(self, kind, list_name=None, note="", rank=None):
        if not self._ready():
            return
        row = self._chosen()
        if not row:
            return
        item = self._local_item(row)
        if kind == "plan":
            item["list_name"] = list_name or self.plan_picker.currentData() or '\u6211\u7684\u6e05\u5355'
            existing = [x for x in self.store.list(self.account_uuid, self.batch_code, "plan")
                        if x["data"].get("list_name") == item["list_name"]]
            item["position"] = len(existing) + 1
            item["note"] = note.strip()
        if kind == "volunteer_draft":
            item["rank"] = rank or self.volunteer_rank.value()
        key = item.get("list_name", "") + ":" + item["class_id"]
        self.store.put(self.account_uuid, self.batch_code, kind, key, item)
        self.refresh_local()
        self.success('\u5df2\u4fdd\u5b58', '\u5df2\u6dfb\u52a0\u5230\u672c\u5730\u6e05\u5355')

    def create_plan(self, name, target_credits):
        if not self._ready():
            return
        name = name.strip()
        if not name or name == '\u9884\u9009\u6c60':
            self.warn('\u6e05\u5355\u540d\u79f0\u65e0\u6548', '\u8bf7\u8f93\u5165\u6e05\u5355\u540d\u79f0\uff1b\u9884\u9009\u6c60\u662f\u62a2\u8bfe\u4e13\u7528\u540d\u79f0')
            return
        self.store.put(self.account_uuid, self.batch_code, "plan_list", name,
                       {"name": name, "target_credits": target_credits})
        self.refresh_local()
        index = self.plan_picker.findData(name)
        if index >= 0:
            self.plan_picker.setCurrentIndex(index)

    def add_watch(self):
        if not self._ready():
            return
        times = self._watch_times()
        if times is None:
            return
        row = self._chosen()
        if not row or row["category"] == "QXKC" or row["has_test"] == "1":
            self.warn('\u4e0d\u53ef\u76d1\u6d4b', '\u8bf7\u9009\u62e9\u5f53\u524d\u8f6e\u6b21\u53ef\u9009\u7684\u666e\u901a\u6559\u5b66\u73ed')
            return
        item = self._local_item(row)
        key = item["course_number"] or item["class_id"]
        task = self.store.get(self.account_uuid, self.batch_code, "watch", key) or {
            "enabled": False, "status": "paused", "interval_seconds": self.watch_interval.value(),
            "prevent_sleep": self.watch_prevent_sleep.isChecked(), "targets": []}
        task.update(start_at=times[0], end_at=times[1])
        if item["class_id"] not in {x["class_id"] for x in task["targets"]}:
            task["targets"].append(item)
        self.store.put(self.account_uuid, self.batch_code, "watch", key, task)
        self.refresh_local()
        self.success('\u5019\u8865\u5df2\u4fdd\u5b58', '\u5728\u5019\u8865\u9875\u542f\u7528\u4efb\u52a1\u540e\u5f00\u59cb\u76d1\u6d4b')

    def add_pool(self):
        if not self._ready():
            return
        row = self._chosen()
        if not row or row["category"] == "QXKC" or row["has_test"] == "1":
            self.warn('\u4e0d\u53ef\u52a0\u5165', '\u8bf7\u9009\u62e9\u5f53\u524d\u8f6e\u6b21\u53ef\u9009\u7684\u666e\u901a\u6559\u5b66\u73ed')
            return
        current = [x for x in self.store.list(self.account_uuid, self.batch_code, "plan")
                   if x["data"].get("list_name") == '\u9884\u9009\u6c60']
        item = {**self._local_item(row), "list_name": '\u9884\u9009\u6c60', "position": len(current) + 1}
        self.store.put(self.account_uuid, self.batch_code, "plan", '\u9884\u9009\u6c60:' + item["class_id"], item)
        self.refresh_local()

    def move_plan(self, delta):
        if not self._ready() or self.plan_table.currentRow() < 0:
            return
        key = self.plan_table.item(self.plan_table.currentRow(), 0).data(Qt.UserRole)
        selected = self.store.get(self.account_uuid, self.batch_code, "plan", key)
        if not selected:
            return
        peers = sorted((x for x in self.store.list(self.account_uuid, self.batch_code, "plan")
                        if x["data"].get("list_name") == selected.get("list_name")),
                       key=lambda x: x["data"].get("position", 0))
        index = next((i for i, entry in enumerate(peers) if entry["key"] == key), -1)
        target = index + delta
        if index < 0 or not 0 <= target < len(peers):
            return
        peers[index]["data"]["position"], peers[target]["data"]["position"] = (
            peers[target]["data"].get("position", target + 1),
            peers[index]["data"].get("position", index + 1))
        for entry in (peers[index], peers[target]):
            self.store.put(self.account_uuid, self.batch_code, "plan", entry["key"], entry["data"])
        self.refresh_local()

    def move_pool(self, delta):
        if not self._ready() or self.pool_table.currentRow() < 0:
            return
        pool = sorted((x for x in self.store.list(self.account_uuid, self.batch_code, "plan")
                       if x["data"].get("list_name") == '\u9884\u9009\u6c60'),
                      key=lambda x: x["data"].get("position", 0))
        index = self.pool_table.currentRow()
        target = index + delta
        if not 0 <= target < len(pool):
            return
        pool[index]["data"]["position"], pool[target]["data"]["position"] = (
            pool[target]["data"].get("position", target + 1), pool[index]["data"].get("position", index + 1))
        for entry in (pool[index], pool[target]):
            self.store.put(self.account_uuid, self.batch_code, "plan", entry["key"], entry["data"])
        self.refresh_local()
        self.pool_table.selectRow(target)

    def remove_pool(self):
        if not self._ready() or self.pool_table.currentRow() < 0:
            return
        key = self.pool_table.item(self.pool_table.currentRow(), 0).data(Qt.UserRole)
        self.store.remove(self.account_uuid, self.batch_code, "plan", key)
        self.refresh_local()

    def create_rush(self):
        if not self._ready():
            return
        pool = sorted((x["data"] for x in self.store.list(self.account_uuid, self.batch_code, "plan")
                       if x["data"].get("list_name") == '\u9884\u9009\u6c60'), key=lambda x: x.get("position", 0))
        if not pool:
            self.warn('\u9884\u9009\u6c60\u4e3a\u7a7a', '\u5148\u4ece\u67e5\u8be2\u9875\u52a0\u5165\u6559\u5b66\u73ed')
            return
        try:
            start_at = self._parse_beijing_time(self.rush_start.value)
        except ValueError:
            self.warn('\u65f6\u95f4\u683c\u5f0f\u4e0d\u6b63\u786e', '\u4f7f\u7528\u5317\u4eac\u65f6\u95f4 YYYY-MM-DD HH:MM')
            return
        if not start_at:
            self.warn('\u7f3a\u5c11\u5f00\u59cb\u65f6\u95f4', '\u8bf7\u8f93\u5165\u5317\u4eac\u65f6\u95f4 YYYY-MM-DD HH:MM')
            return
        if datetime.fromisoformat(start_at).timestamp() <= time.time():
            self.warn('\u5f00\u59cb\u65f6\u95f4\u5df2\u8fc7', '\u8bf7\u8f93\u5165\u672a\u6765\u7684\u5317\u4eac\u65f6\u95f4')
            return
        end_text = self.rush_end.value
        try:
            end_at = self._parse_beijing_time(end_text)
        except ValueError:
            self.warn('\u622a\u6b62\u65f6\u95f4\u683c\u5f0f\u4e0d\u6b63\u786e', '\u4f7f\u7528\u5317\u4eac\u65f6\u95f4 YYYY-MM-DD HH:MM')
            return
        if end_at and datetime.fromisoformat(end_at) <= datetime.fromisoformat(start_at):
            self.warn('\u622a\u6b62\u65f6\u95f4\u65e0\u6548', '\u622a\u6b62\u65f6\u95f4\u5fc5\u987b\u665a\u4e8e\u5f00\u59cb\u65f6\u95f4')
            return
        groups = {}
        for item in pool:
            groups.setdefault(item["course_number"], {"targets": []})["targets"].append(item)
        self.store.put(self.account_uuid, self.batch_code, "rush", str(uuid.uuid4()),
                       {"name": self.rush_name.text().strip() or '\u62a2\u8bfe\u4efb\u52a1', "enabled": False,
                        "status": "draft", "start_at": start_at,
                        "end_at": end_at,
                        "prevent_sleep": self.rush_prevent_sleep.isChecked(), "groups": list(groups.values()),
                        "policy": {"max_success": self.rush_max_success.value(),
                                   "max_total_credits": self.rush_credit_cap.value(),
                                   "on_full": self.rush_on_full.currentData(),
                                   "on_conflict": self.rush_on_conflict.currentData(),
                                   "on_other": self.rush_on_other.currentData()}})
        self.refresh_local()
        self.success('\u5df2\u521b\u5efa', '\u6838\u5bf9\u4efb\u52a1\u540e\uff0c\u5728\u62a2\u8bfe\u9875\u542f\u7528')

    def toggle_task(self, kind, table):
        if not self._ready() or table.currentRow() < 0:
            return
        key = table.item(table.currentRow(), 0).data(Qt.UserRole)
        task = self.store.get(self.account_uuid, self.batch_code, kind, key)
        if task:
            task["enabled"] = not task.get("enabled")
            self.store.put(self.account_uuid, self.batch_code, kind, key, task)
            self.refresh_local()

    def remove_local(self, kind, table):
        if not self._ready() or table.currentRow() < 0:
            return
        key = table.item(table.currentRow(), 0).data(Qt.UserRole)
        entry = self.store.get(self.account_uuid, self.batch_code, kind, key)
        if entry and entry.get("enabled"):
            self.warn('\u4efb\u52a1\u6b63\u5728\u542f\u7528', '\u8bf7\u5148\u6682\u505c\u4efb\u52a1\u518d\u5220\u9664')
            return
        self.store.remove(self.account_uuid, self.batch_code, kind, key)
        self.refresh_local()

    def export_plans(self):
        if not self._ready():
            return
        path, _ = QFileDialog.getSaveFileName(self, '\u5bfc\u51fa\u9009\u8bfe\u8ba1\u5212', "xkfw-plans.json", 'JSON \u6587\u4ef6 (*.json)')
        if not path:
            return
        bundle = self.store.export_bundle(self.account_uuid, self.batch_code)
        try:
            Path(path).write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            self.warn('\u5bfc\u51fa\u5931\u8d25', str(exc))
            return
        self.success('\u5bfc\u51fa\u5b8c\u6210', f"\u5df2\u5bfc\u51fa {len(bundle['entries'])} \u6761\u8ba1\u5212\u8bb0\u5f55")

    def import_plans(self):
        if not self._ready():
            return
        path, _ = QFileDialog.getOpenFileName(self, '\u5bfc\u5165\u9009\u8bfe\u8ba1\u5212', "", 'JSON \u6587\u4ef6 (*.json)')
        if not path:
            return
        try:
            bundle = json.loads(Path(path).read_text(encoding="utf-8"))
            count = self.store.import_bundle(self.account_uuid, self.batch_code, bundle)
        except (OSError, ValueError, TypeError) as exc:
            self.warn('\u5bfc\u5165\u5931\u8d25', str(exc))
            return
        self.refresh_local()
        self.success('\u5bfc\u5165\u5b8c\u6210', f"\u5df2\u5bfc\u5165 {count} \u6761\u8bb0\u5f55\uff1b\u81ea\u52a8\u4efb\u52a1\u5df2\u6682\u505c\uff0c\u9700\u6838\u5bf9\u540e\u542f\u7528")

    def update_watch(self):
        if not self._ready() or self.watch_table.currentRow() < 0:
            return
        times = self._watch_times()
        if times is None:
            return
        key = self.watch_table.item(self.watch_table.currentRow(), 0).data(Qt.UserRole)
        task = self.store.get(self.account_uuid, self.batch_code, "watch", key)
        if task:
            task["interval_seconds"] = self.watch_interval.value()
            task["prevent_sleep"] = self.watch_prevent_sleep.isChecked()
            task["start_at"], task["end_at"] = times
            self.store.put(self.account_uuid, self.batch_code, "watch", key, task)
            if self.scheduler:
                self.scheduler.next_scan.pop(key, None)
            self.refresh_local()

    def refresh_local(self):
        if not self.store:
            return
        a, b = self.account_uuid, self.batch_code
        def fill(table, values):
            table.setRowCount(len(values))
            for row_index, (key, data) in enumerate(values):
                for column, value in enumerate(data):
                    cell = QTableWidgetItem(str(value if value is not None else ""))
                    if column == 0:
                        cell.setData(Qt.UserRole, key)
                    table.setItem(row_index, column, cell)
        def rows(kind, keys):
            return [(x["key"], [x["data"].get(k) for k in keys]) for x in self.store.list(a, b, kind)]
        fill(self.favorites_table, rows("favorite", ("course_number", "course_name", "class_id", "teacher")))
        plans = sorted(self.store.list(a, b, "plan"),
                       key=lambda x: (x["data"].get("list_name") or "", x["data"].get("position", 0)))
        fill(self.plan_table, [(x["key"], [x["data"].get("position"), x["data"].get("list_name"),
             x["data"].get("course_number"), x["data"].get("course_name"), x["data"].get("class_id"),
             x["data"].get("teacher"), x["data"].get("note")]) for x in plans])
        fill(self.volunteer_table, rows("volunteer_draft", ("rank", "course_number", "course_name", "class_id")))
        pool = sorted((x for x in self.store.list(a, b, "plan")
                       if x["data"].get("list_name") == '\u9884\u9009\u6c60'),
                      key=lambda x: x["data"].get("position", 0))
        fill(self.pool_table, [(x["key"], [i + 1, x["data"].get("course_number"), x["data"].get("course_name"),
                                x["data"].get("class_id"), x["data"].get("teacher")]) for i, x in enumerate(pool)])
        fill(self.watch_table, [(x["key"], [x["data"]["targets"][0].get("course_name"),
                ", ".join(t.get("class_index") or t.get("class_id") or "" for t in x["data"]["targets"]),
                x["data"].get("interval_seconds"),
                datetime.fromtimestamp(x["data"]["last_scan_at"], ZoneInfo("Asia/Shanghai")).strftime("%m-%d %H:%M:%S")
                if x["data"].get("last_scan_at") else '\u5c1a\u672a\u626b\u63cf',
                '\u662f' if x["data"].get("enabled") else '\u5426', x["data"].get("status")])
                for x in self.store.list(a, b, "watch") if x["data"].get("targets")])
        fill(self.rush_table, [(x["key"], [x["data"].get("name"), x["data"].get("start_at"),
                '\u662f' if x["data"].get("enabled") else '\u5426', x["data"].get("status")])
                for x in self.store.list(a, b, "rush")])
        self.saved_filters.blockSignals(True)
        self.saved_filters.clear()
        self.saved_filters.addItem('\u5df2\u5b58\u7b5b\u9009\u5668', userData="")
        for entry in self.store.list(a, b, "saved_search"):
            self.saved_filters.addItem(entry["key"], userData=entry["key"])
        self.saved_filters.blockSignals(False)
        current_plan = self.plan_picker.currentData()
        self.plan_picker.clear()
        self.plan_picker.addItem('\u6211\u7684\u6e05\u5355', userData='\u6211\u7684\u6e05\u5355')
        for entry in self.store.list(a, b, "plan_list"):
            if entry["key"] != '\u6211\u7684\u6e05\u5355':
                self.plan_picker.addItem(entry["key"], userData=entry["key"])
        index = self.plan_picker.findData(current_plan)
        if index >= 0:
            self.plan_picker.setCurrentIndex(index)
        self._populate_history()
        current_preview = self.preview_plan_picker.currentData()
        self.preview_plan_picker.blockSignals(True)
        self.preview_plan_picker.clear()
        self.preview_plan_picker.addItem('\u4ec5\u5df2\u9009', userData="")
        for entry in self.store.list(a, b, "plan_list"):
            self.preview_plan_picker.addItem(entry["key"], userData=entry["key"])
        if self.preview_plan_picker.findData('\u6211\u7684\u6e05\u5355') < 0:
            self.preview_plan_picker.addItem('\u6211\u7684\u6e05\u5355', userData='\u6211\u7684\u6e05\u5355')
        index = self.preview_plan_picker.findData(current_preview)
        if index >= 0:
            self.preview_plan_picker.setCurrentIndex(index)
        self.preview_plan_picker.blockSignals(False)
        self.refresh_preview()

    def _populate_history(self):
        if not self.store:
            return
        self.search_history.blockSignals(True)
        self.search_history.clear()
        self.search_history.addItem('\u6700\u8fd1\u67e5\u8be2', userData="")
        for entry in self.store.list(self.account_uuid, self.batch_code, "search_history")[:100]:
            data = entry["data"]
            label = f"{CATEGORY_NAMES.get(data.get('category'), data.get('category'))} \u00b7 {data.get('keyword') or '\u5168\u90e8'}"
            self.search_history.addItem(label, userData=entry["key"])
        self.search_history.blockSignals(False)

    def apply_history(self, *_):
        if not self.store:
            return
        key = self.search_history.currentData()
        data = self.store.get(self.account_uuid, self.batch_code, "search_history", key) if key else None
        if data:
            self._apply_query_state(data)
            self.refresh_courses()

    def save_filter(self):
        if not self._ready():
            return
        name, accepted = QInputDialog.getText(self, '\u4fdd\u5b58\u7b5b\u9009\u5668', '\u7b5b\u9009\u5668\u540d\u79f0')
        if not accepted:
            return
        name = name.strip()
        if not name:
            self.warn('\u8bf7\u8f93\u5165\u540d\u79f0', '\u8bf7\u5148\u4e3a\u7b5b\u9009\u5668\u547d\u540d')
            return
        self.store.put(self.account_uuid, self.batch_code, "saved_search", name,
                       {"category": self.category.currentData(), "keyword": self.keyword.text(),
                        "filters": self._filters(), "credit_min": self.credit_min.value(),
                        "credit_max": self.credit_max.value(), "available": self.only_available.isChecked(),
                        "exclude_conflict": self.exclude_conflict.isChecked(),
                        "sort_mode": self.sort_mode.currentData()})
        self.refresh_local()

    def apply_filter(self, *_):
        if not self.store:
            return
        name = self.saved_filters.currentData()
        data = self.store.get(self.account_uuid, self.batch_code, "saved_search", name) if name else None
        if not data:
            return
        self._apply_query_state(data)
        self.refresh_courses()

    def _apply_query_state(self, data):
        index = self.category.findData(data.get("category"))
        if index >= 0:
            self.category.setCurrentIndex(index)
        self.keyword.setText(data.get("keyword") or "")
        self.credit_min.setValue(data.get("credit_min") or 0)
        self.credit_max.setValue(data.get("credit_max") or 0)
        self.only_available.setChecked(bool(data.get("available")))
        self.exclude_conflict.setChecked(bool(data.get("exclude_conflict")))
        index = self.sort_mode.findData(data.get("sort_mode") or "default")
        if index >= 0:
            self.sort_mode.setCurrentIndex(index)
        for key, value in (data.get("filters") or {}).items():
            widget = self.filter_widgets.get(key)
            if isinstance(widget, ComboBox):
                index = widget.findData(value)
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif widget:
                widget.setText(value)

    def refresh_selected(self):
        if self._ready():
            self.start_job("course_selection", '\u6b63\u5728\u8bfb\u53d6\u5df2\u9009\u8bfe\u7a0b\u2026',
                           lambda _: self.client.selected_rows(), self._selected_loaded)

    def _selected_loaded(self, rows):
        self.current_selected = rows
        self.selected_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row.get(key) for key in ("courseNumber", "courseName", "teachingClassID", "teacherName",
                                                "credit", "teachingPlace")]
            values.append('\u53ef\u9000' if str(row.get("canDelete")) == "1" else '\u4e0d\u53ef\u9000')
            for col, value in enumerate(values):
                self.selected_table.setItem(i, col, QTableWidgetItem(str(value or "")))
        self._update_withdraw_button()
        self.refresh_preview()

    def _update_withdraw_button(self):
        index = self.selected_table.currentRow()
        allowed = 0 <= index < len(self.current_selected) and str(
            self.current_selected[index].get("canDelete")) == "1"
        self.withdraw_button.setEnabled(allowed)

    def refresh_return_logs(self):
        if self._ready():
            self.start_job("course_selection", '\u6b63\u5728\u8bfb\u53d6\u9000\u9009\u65e5\u5fd7\u2026',
                           lambda _: self.client.return_logs(), self._logs_loaded)

    def _logs_loaded(self, rows):
        self.current_logs = rows
        self._filter_return_logs()

    def _filter_return_logs(self, *_):
        keyword = self.return_keyword.text().strip().lower()
        rows = [row for row in self.current_logs
                if not keyword or keyword in " ".join(str(row.get(key) or "") for key in (
                    "courseNumber", "courseName", "teacherName", "deleteOperateTypeName")).lower()]
        self.return_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for col, key in enumerate(("courseNumber", "courseName", "teacherName",
                                       "deleteOperateTime", "deleteOperateTypeName",
                                       "deleteOperatePersonName", "chooseVolunteer", "campusName", "credit")):
                self.return_table.setItem(i, col, QTableWidgetItem(str(row.get(key) or "")))

    def refresh_preview(self):
        list_name = self.preview_plan_picker.currentData()
        planned = ([x["data"] for x in self.store.list(self.account_uuid, self.batch_code, "plan")
                    if x["data"].get("list_name") == list_name] if self.store and list_name else [])
        rows = [('\u5df2\u9009', x.get("courseNumber"), x.get("courseName"), x.get("teacherName"), x.get("teachingPlace"))
                for x in self.current_selected]
        rows.extend(('\u8ba1\u5212', x.get("course_number"), x.get("course_name"), x.get("teacher"), x.get("place"))
                    for x in planned)
        self.preview_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for col, value in enumerate(row):
                self.preview_table.setItem(i, col, QTableWidgetItem(str(value or "")))
        week = self.preview_week.value()
        occupied = {}
        for state, _, course_name, _, place in rows:
            for meeting in parse_meetings(str(place or "")):
                if meeting["first_week"] <= week <= meeting["last_week"]:
                    for period in range(meeting["first_period"], min(12, meeting["last_period"]) + 1):
                        occupied.setdefault((period - 1, meeting["weekday"]), []).append(
                            f"{course_name}\uff08{state}\uff09")
        for period in range(12):
            self.preview_grid.setItem(period, 0, QTableWidgetItem(str(period + 1)))
            for day in range(1, 8):
                entries = occupied.get((period, day), [])
                label = '\u51b2\u7a81\uff1a' + " / ".join(entries) if len(entries) > 1 else (entries[0] if entries else "")
                cell = QTableWidgetItem(label)
                if entries:
                    background = Color.WARN_BG if len(entries) > 1 else (
                        Color.INFO_BG if entries[0].endswith('\uff08\u5df2\u9009\uff09') else Color.HEADER)
                    cell.setBackground(QColor(background))
                self.preview_grid.setItem(period, day, cell)

    def _refresh_preview_from_service(self):
        self.refresh_preview()
        if self.client and self.store:
            self.refresh_selected()

    def _start_action(self, action):
        if self.action_thread and self.action_thread.isRunning():
            self.warn('\u5df2\u6709\u4efb\u52a1\u6267\u884c', '\u8bf7\u5148\u7b49\u5f85\u5f53\u524d\u9009\u8bfe\u6216\u9000\u9009\u7ed3\u675f')
            return
        started_account = self.account_uuid
        started_connection = self.connection_id
        self.action_thread = ActionThread(action)
        _ACTIVE_ACTION_THREADS.add(self.action_thread)
        self.action_thread.finished.connect(lambda thread=self.action_thread: _ACTIVE_ACTION_THREADS.discard(thread))
        self.action_thread.result.connect(lambda result: self._action_done(result)
                                          if (started_account == self.account_uuid and
                                              started_connection == self.connection_id) else None)
        self.action_thread.error.connect(lambda message: self.warn('\u64cd\u4f5c\u5931\u8d25', message)
                                         if (started_account == self.account_uuid and
                                             started_connection == self.connection_id) else None)
        self.action_thread.start()

    def test_pool_selection(self):
        if not self._ready() or self.pool_table.currentRow() < 0:
            self.warn('\u8bf7\u9009\u62e9\u6559\u5b66\u73ed', '\u5148\u5728\u9884\u9009\u6c60\u4e2d\u9009\u4e2d\u4e00\u4e2a\u5177\u4f53\u6559\u5b66\u73ed')
            return
        key = self.pool_table.item(self.pool_table.currentRow(), 0).data(Qt.UserRole)
        row = self.store.get(self.account_uuid, self.batch_code, "plan", key)
        if row:
            self.test_selection(row)

    def test_selection(self, target=None):
        if not self._ready():
            return
        row = target if isinstance(target, dict) else self._chosen()
        if not row:
            return
        if self.client.batch.get("canSelect") != "1" or row["category"] == "QXKC" or row["has_test"] == "1":
            self.warn('\u4e0d\u53ef\u6d4b\u8bd5', '\u5f53\u524d\u6559\u5b66\u73ed\u4e0d\u80fd\u6309\u666e\u901a\u6d41\u7a0b\u63d0\u4ea4')
            return
        if row["is_full"] == "1":
            self.warn('\u6559\u5b66\u73ed\u5df2\u6ee1', '\u8bf7\u5237\u65b0\u540e\u9009\u62e9\u4ecd\u6709\u540d\u989d\u7684\u6559\u5b66\u73ed\u8fdb\u884c\u901a\u8def\u6d4b\u8bd5')
            return
        item = self._local_item(row)
        box = MessageBox('\u6d4b\u8bd5\u9009\u8bfe\u901a\u8def', f"\u5c06\u771f\u5b9e\u9009\u62e9 {item['course_name']} / {item['teacher']}\n\u6559\u5b66\u73ed {item['class_id']}\u3002\u6210\u529f\u540e\u4e0d\u4f1a\u81ea\u52a8\u9000\u9009\u3002", self)
        box.yesButton.setText('\u786e\u8ba4\u771f\u5b9e\u9009\u8bfe')
        if not box.exec():
            return
        self.stack.setCurrentIndex(self.page_names.index('\u6267\u884c\u8fdb\u5ea6'))
        self.pivot.setCurrentItem('\u6267\u884c\u8fdb\u5ea6')
        def run_test():
            self.client.bootstrap()
            if self.client.batch.get("canSelect") != "1":
                raise RuntimeError('\u5f53\u524d\u9009\u8bfe\u8f6e\u6b21\u672a\u5f00\u653e\uff0c\u8bf7\u5237\u65b0\u540e\u91cd\u8bd5')
            rows, _ = self.client.list_courses(item["category"], keyword=item["course_number"] or "")
            current = next((candidate for candidate in flatten_courses(item["category"], rows)
                            if candidate["class_id"] == item["class_id"]), None)
            if current is None:
                raise RuntimeError('\u76ee\u6807\u6559\u5b66\u73ed\u672a\u51fa\u73b0\u5728\u5f53\u524d\u8f6e\u6b21\u8bfe\u7a0b\u5217\u8868\u4e2d')
            if current["is_full"] == "1":
                raise RuntimeError('\u76ee\u6807\u6559\u5b66\u73ed\u5df2\u6ee1\uff0c\u8bf7\u5237\u65b0\u540e\u53e6\u9009\u6d4b\u8bd5\u76ee\u6807')
            return self.executor.run([item])
        self._start_action(run_test)

    def withdraw_selected(self):
        if not self._ready():
            return
        index = self.selected_table.currentRow()
        if not 0 <= index < len(self.current_selected):
            self.warn('\u8bf7\u9009\u62e9\u8bfe\u7a0b', '\u5148\u9009\u4e2d\u5df2\u9009\u8bfe\u7a0b')
            return
        row = self.current_selected[index]
        if str(row.get("canDelete")) != "1":
            self.warn('\u4e0d\u53ef\u9000\u9009', '\u670d\u52a1\u7aef\u6807\u8bb0\u8be5\u8bfe\u7a0b\u4e0d\u53ef\u9000\u9009')
            return
        class_id = row["teachingClassID"]
        box = MessageBox('\u786e\u8ba4\u9000\u9009', f"\u786e\u8ba4\u9000\u9009 {row.get('courseName')}\uff08{class_id}\uff09\uff1f", self)
        box.yesButton.setText('\u786e\u8ba4\u9000\u9009')
        if not box.exec():
            return
        self._start_action(lambda: self.executor.withdraw(class_id))

    def _action_done(self, result):
        if self.store:
            safe = json.loads(json.dumps(result, ensure_ascii=False).replace(self.client.number, '<\u5b66\u53f7>'))
            self.store.put(self.account_uuid, self.batch_code, "operation", str(uuid.uuid4()), safe)
        final_state = result.get("result") or (result.get("steps") or [{}])[-1].get("result") or '\u672a\u77e5'
        self._show_progress({"phase": "operation_finished", "message": str(final_state),
                             "elapsed_ms": result.get("total_ms", "")})
        self.refresh_selected()

    def load_operation_history(self):
        if not self._ready():
            return
        self.progress_table.setRowCount(0)
        entries = self.store.list(self.account_uuid, self.batch_code, "operation")[:50]
        for entry in reversed(entries):
            data = entry["data"]
            attempts = data.get("steps") or []
            if isinstance(data.get("result"), list):
                attempts = [attempt for group in data["result"]
                            for attempt in group.get("attempts") or []]
            elif data.get("stages"):
                attempts = [data]
            clock = datetime.fromtimestamp(entry["updated"]).strftime("%m-%d %H:%M:%S")
            for attempt in attempts:
                elapsed = 0.0
                for stage in attempt.get("stages") or []:
                    duration = float(stage.get("duration_ms") or 0)
                    elapsed += duration
                    self._append_progress_row(clock, attempt.get("class_id"),
                        PHASE_NAMES.get(stage.get("phase"), stage.get("phase") or ""),
                        duration, round(elapsed, 3), stage.get("message") or stage.get("code") or "")
                self._append_progress_row(clock, attempt.get("class_id"), '\u6700\u7ec8\u72b6\u6001', "",
                                          attempt.get("total_ms") or "",
                                          f"{attempt.get('result') or ''} {attempt.get('message') or ''}")
        self.progress_status.setText(f"\u5df2\u8f7d\u5165\u6700\u8fd1 {len(entries)} \u6b21\u6267\u884c\u8bb0\u5f55")

    def _append_progress_row(self, clock, class_id, phase, duration, elapsed, message):
        if self.client and self.client.number:
            message = str(message).replace(self.client.number, '<\u5b66\u53f7>')
        row = self.progress_table.rowCount()
        if row >= 500:
            self.progress_table.removeRow(0)
            row -= 1
        self.progress_table.insertRow(row)
        for col, value in enumerate((clock, class_id or "", phase, duration, elapsed, message)):
            self.progress_table.setItem(row, col, QTableWidgetItem(str(value)))
        self.progress_table.scrollToBottom()

    def _show_progress(self, event):
        if event.get("account_uuid") and (event["account_uuid"] != self.account_uuid or
                                          event.get("batch_code") != self.batch_code or
                                          event.get("connection_id") != self.connection_id):
            return
        message = str(event.get("message") or event.get("code") or "")
        if self.client and self.client.number:
            message = message.replace(self.client.number, '<\u5b66\u53f7>')
        raw_phase = str(event.get("phase") or "")
        phase = PHASE_NAMES.get(raw_phase, raw_phase)
        if raw_phase in {"watch_result", "rush_finished"} and event.get("result"):
            groups = event["result"]
            message = f"\u5df2\u9009\u4e2d {sum(bool(group.get('selected_class_id')) for group in groups)} \u4e2a\u6559\u5b66\u73ed"
        group = (f"\u7b2c {event['group']}/{event.get('total_groups', '?')} \u7ec4 \u00b7 "
                 if event.get("group") else "")
        self.progress_status.setText(f"{group}{event.get('class_id') or event.get('key') or ''} \u00b7 {phase} \u00b7 {message}")
        if raw_phase in {"auth_required", "auth_paused", "relogin_failed"}:
            self.session_status.setText('\u9009\u8bfe\u4f1a\u8bdd\u9700\u8981\u91cd\u65b0\u767b\u5f55')
        elif raw_phase == "session_restored":
            self.session_status.setText('\u9009\u8bfe\u4e1a\u52a1\u4f1a\u8bdd\u5df2\u6062\u590d')
        elif raw_phase in {"watch_scan", "watch_result", "rush_finished", "rush_missed", "rush_needs_review"}:
            self.refresh_local()
        if raw_phase in {"watch_result", "rush_finished", "rush_missed", "rush_needs_review"}:
            result = event.get("result") or []
            count = sum(bool(group.get("selected_class_id")) for group in result)
            if raw_phase == "watch_result" and count:
                title, body = '\u5019\u8865\u9009\u8bfe\u6210\u529f', f"\u5df2\u9009\u4e2d {count} \u4e2a\u6559\u5b66\u73ed\uff0c\u8bf7\u5728\u5df2\u9009\u8bfe\u7a0b\u6838\u5bf9"
            elif raw_phase == "watch_result" and self.store and event.get("key") and (
                self.store.get(self.account_uuid, self.batch_code, "watch", event["key"]) or {}
            ).get("status") == "needs_review":
                title, body = '\u5019\u8865\u7ed3\u679c\u9700\u8981\u6838\u9a8c', '\u5df2\u6682\u505c\u4efb\u52a1\uff0c\u8bf7\u68c0\u67e5\u5df2\u9009\u8bfe\u7a0b\u4e0e\u6267\u884c\u8bb0\u5f55'
            elif raw_phase == "rush_finished":
                title, body = '\u62a2\u8bfe\u4efb\u52a1\u7ed3\u675f', f"\u5df2\u9009\u4e2d {count} \u4e2a\u6559\u5b66\u73ed\uff0c\u8bf7\u67e5\u770b\u6267\u884c\u8fdb\u5ea6"
            elif raw_phase == "rush_missed":
                title, body = '\u62a2\u8bfe\u4efb\u52a1\u9519\u8fc7\u5f00\u59cb\u65f6\u95f4', '\u5df2\u505c\u6b62\u81ea\u52a8\u63d0\u4ea4\uff0c\u8bf7\u91cd\u65b0\u68c0\u67e5\u4efb\u52a1'
            elif raw_phase == "rush_needs_review":
                title, body = '\u62a2\u8bfe\u7ed3\u679c\u9700\u8981\u6838\u9a8c', '\u5df2\u505c\u6b62\u81ea\u52a8\u63d0\u4ea4\uff0c\u8bf7\u68c0\u67e5\u5df2\u9009\u8bfe\u7a0b\u4e0e\u6267\u884c\u8bb0\u5f55'
            else:
                title = body = ""
            if title:
                try:
                    notify(title, body)
                except Exception:
                    pass
        self._append_progress_row(datetime.now().strftime("%H:%M:%S"), event.get("class_id") or "",
                                  phase, event.get("duration_ms") or "",
                                  event.get("elapsed_ms") or event.get("total_ms") or "", message)

    def save_session_options(self, *_):
        self.auto_relogin_enabled = self.auto_relogin.isChecked()
        if self.store:
            self.store.put(self.account_uuid, self.batch_code, "config", "session",
                           {"auto_relogin": self.auto_relogin.isChecked()})

    def closeEvent(self, event):
        if self.executor:
            self.executor.cancel.set()
        if self.scheduler:
            self.scheduler.stop()
        super().closeEvent(event)
