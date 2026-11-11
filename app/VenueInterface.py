"Legacy implementation reference. See SOURCE_GUIDE.md."

from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, timedelta
from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot, QTimer, QPropertyAnimation, QParallelAnimationGroup, QEasingCurve, QUrl
from PyQt5.QtGui import QColor, QDesktopServices
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QFrame, QHBoxLayout,
                             QSizePolicy, QHeaderView, QStackedWidget,
                             QTableWidgetItem, QCheckBox, QPushButton)
from qfluentwidgets import (ScrollArea, TitleLabel, StrongBodyLabel,
                            BodyLabel, CaptionLabel, FluentIcon, TableWidget,
                            FlowLayout, BreadcrumbBar, PrimaryPushButton,
                            TransparentToolButton, PushButton, Pivot,
                            InfoBar, InfoBarPosition, ComboBox,
                            CheckBox, MessageBox, MessageBoxBase, SubtitleLabel)

from .utils import StyleSheet, accounts, AccountDataManager, cfg
from .venues.venue import VenueInfo, AreaSlot, OrderInfo, VenueUtil
from .threads.VenueThread import VenueThread
from .threads.ProcessWidget import ProcessWidget
from .cards.venue_card import VenueCard, VenueSkeletonCard
from .sub_interfaces.lms.common import (
    PageStatus, create_retry_frame, apply_stretch_and_fixed_column_width)

_log = logging.getLogger("default")


#

class VenueStartPage(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    queryRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("venueStartPage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.startFrame = QFrame(self)
        startLayout = QVBoxLayout(self.startFrame)

        self.startLabel = BodyLabel(
            self.tr('\u8fd8\u6ca1\u6709\u573a\u9986\u4fe1\u606f'), self.startFrame)
        self.startButton = PrimaryPushButton(
            self.tr('\u67e5\u8be2\u573a\u9986'), self.startFrame)
        self.startButton.setFixedWidth(150)
        self.startButton.clicked.connect(self.queryRequested.emit)

        startLayout.addWidget(self.startLabel, alignment=Qt.AlignHCenter)
        startLayout.addWidget(self.startButton, alignment=Qt.AlignHCenter)

        layout.addStretch(1)
        layout.addWidget(self.startFrame,
                         alignment=Qt.AlignVCenter | Qt.AlignHCenter)
        layout.addStretch(1)

    def setInteractionEnabled(self, enabled: bool):
        self.startButton.setEnabled(enabled)


#

class OrderPage(QFrame):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    refreshRequested = pyqtSignal()
    retryRequested = pyqtSignal()
    orderClicked = pyqtSignal(object)     # OrderInfo
    cancelRequested = pyqtSignal(object)  # OrderInfo
    payRequested = pyqtSignal(object)     # OrderInfo

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("orderPage")
        self._orders: list[OrderInfo] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignTop)

        #
        topBar = QFrame(self)
        tb = QHBoxLayout(topBar)
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(12)
        self.refreshBtn = PushButton(FluentIcon.SYNC, self.tr('\u5237\u65b0'), topBar)
        self.refreshBtn.setFixedWidth(90)
        self.refreshBtn.clicked.connect(self.refreshRequested.emit)
        tb.addWidget(self.refreshBtn)
        self.hintLabel = CaptionLabel(self.tr(""), topBar)
        tb.addWidget(self.hintLabel)
        tb.addStretch(1)
        layout.addWidget(topBar)

        #
        self.table = TableWidget(self)
        self.table.setEditTriggers(TableWidget.NoEditTriggers)
        self.table.setSelectionMode(TableWidget.SelectionMode.NoSelection)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        #
        self.failFrame, self.retryBtn = create_retry_frame(self)
        layout.addWidget(self.failFrame)
        self.failFrame.setVisible(False)
        self.retryBtn.clicked.connect(self.retryRequested.emit)

    def setPageStatus(self, status: int):
        self.table.setVisible(status == PageStatus.NORMAL)
        self.failFrame.setVisible(status == PageStatus.ERROR)

    def setOrders(self, orders: list):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._orders = list(orders)
        self.table.setRowCount(0)
        self.table.setColumnCount(0)
        if not orders:
            self.table.setRowCount(1)
            self.table.setColumnCount(1)
            self.table.setItem(0, 0, QTableWidgetItem(self.tr('\u6682\u65e0\u8ba2\u5355')))
            self.hintLabel.setText(self.tr(""))
            return
        cols = [self.tr('\u72b6\u6001'), self.tr('\u573a\u9986'), self.tr('\u65e5\u671f'),
                self.tr('\u91d1\u989d'), self.tr('\u4e0b\u5355\u65f6\u95f4'), self.tr('\u64cd\u4f5c')]
        self.table.setRowCount(len(orders))
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        for r, o in enumerate(orders):
            first = o.details[0] if o.details else None
            self._setItem(r, 0, o.status_text,
                          color=self._status_color(o.status))
            self._setItem(r, 1, o.venue_name)
            self._setItem(r, 2, first.date if first else "")
            self._setItem(r, 3, f"\u00a5{o.price:.2f}")
            self._setItem(r, 4, o.createdate)
            self._setActionCell(r, o)
        self.table.resizeColumnsToContents()
        #
        self.table.setColumnWidth(5, 220)
        apply_stretch_and_fixed_column_width(self.table)
        self.hintLabel.setText(self.tr('\u5171 {0} \u5355').format(len(orders)))

    def _setItem(self, row: int, col: int, text: str, color=None):
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        if color:
            item.setForeground(color)
        self.table.setItem(row, col, item)

    @staticmethod
    def _status_color(status: int):
        if status == 0:
            return QColor("#ed6a0c")   #
        if status == 1:
            return QColor("#2e7d32")   #
        return QColor("#888888")        #

    def _setActionCell(self, row: int, order: OrderInfo):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        w = QWidget(self.table)
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 0, 4, 0)
        h.setSpacing(4)
        h.addStretch(1)
        #
        btn = PushButton(self.tr('\u8be6\u60c5'), w)
        btn.setFixedSize(60, 26)
        btn.clicked.connect(
            lambda _, o=order: self.orderClicked.emit(o))
        h.addWidget(btn)
        if order.status == 0:
            btn = PushButton(self.tr('\u53bb\u652f\u4ed8'), w)
            btn.setFixedSize(72, 26)
            btn.clicked.connect(
                lambda _, o=order: self.payRequested.emit(o))
            h.addWidget(btn)
        if order.status == 0 or order.status == 1:
            btn = PushButton(self.tr('\u53d6\u6d88'), w)
            btn.setFixedSize(60, 26)
            btn.clicked.connect(
                lambda _, o=order: self.cancelRequested.emit(o))
            h.addWidget(btn)
        elif order.status == 2:
            lbl = CaptionLabel(self.tr('\u5df2\u53d6\u6d88'), w)
            lbl.setTextColor("#888888", "#999999")
            h.addWidget(lbl)
        h.addStretch(1)
        self.table.setCellWidget(row, 5, w)

    def clear(self):
        self._orders = []
        self.table.setRowCount(0)
        self.table.setColumnCount(0)


#

class PayDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, orderid: str, parent=None):
        super().__init__(parent=parent)
        self.orderid = str(orderid)

        self.titleLabel = SubtitleLabel(self.tr('\u53bb\u652f\u4ed8'), self)
        self.contentLabel = BodyLabel(
            self.tr('\u8ba2\u5355\u5c1a\u672a\u652f\u4ed8\uff0c\u8bf7\u5148\u5728\u6d4f\u89c8\u5668\u4e2d\u767b\u5f55\uff0c\u518d\u524d\u5f80\u652f\u4ed8\u3002\n\n'
                    '\u8ba2\u5355\u53f7\uff1a{0}').format(self.orderid), self)
        self.contentLabel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addWidget(self.contentLabel)

        #
        self.yesButton.setText(self.tr('\u53bb\u652f\u4ed8'))
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self._onPay)
        #
        self.cancelButton.setText(self.tr('\u53bb\u767b\u5f55'))
        self.cancelButton.clicked.disconnect()
        self.cancelButton.clicked.connect(self._onLogin)
        #
        self.closeButton = PushButton(self.tr('\u5173\u95ed'), self.buttonGroup)
        self.closeButton.clicked.connect(self.reject)
        self.buttonLayout.addWidget(self.closeButton)

        self.widget.setMinimumWidth(420)

    def _onLogin(self):
        QDesktopServices.openUrl(QUrl(VenueUtil.LOGIN_URL))
        #

    def _onPay(self):
        QDesktopServices.openUrl(QUrl(VenueUtil.pay_url(self.orderid)))
        self.accept()


#

class VenueInterface(ScrollArea):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._venues: list[VenueInfo] = []
        self._selected_id: int = 0
        self._selected_name: str = ""
        self._advancenum: int = 8  #
        self._venue_subpage: str = "list"  #
        self._title_hidden: bool = False  #
        self._skeleton_cards: list[VenueSkeletonCard] = []
        self._venuePageCached = False
        self._enter_animations: list[QParallelAnimationGroup] = []
        self._last_slots_data: list[AreaSlot] = []
        self._slot_checkboxes: dict[tuple[int, int], CheckBox] = {}
        self._onlyNotice = None  #
        self._current_page = None  #

        #
        self.view = QWidget(self)
        self.view.setObjectName("view")
        self.vBoxLayout = QVBoxLayout(self.view)
        self.vBoxLayout.setAlignment(Qt.AlignTop)

        #
        self.titleLabel = TitleLabel(self.tr('\u4f53\u80b2\u573a\u9986'), self.view)
        self.titleLabel.setContentsMargins(10, 15, 0, 0)
        self.titleLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.titleLabel.setObjectName("titleLabel")
        self.vBoxLayout.addWidget(self.titleLabel)

        self.subtitleLabel = StrongBodyLabel(
            self.tr('\u67e5\u770b\u573a\u9986\u548c\u53ef\u9884\u8ba2\u65f6\u6bb5'), self.view)
        self.subtitleLabel.setContentsMargins(15, 5, 0, 0)
        self.subtitleLabel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.vBoxLayout.addWidget(self.subtitleLabel)
        self.titleSpacer = QWidget(self.view)
        self.titleSpacer.setFixedHeight(10)
        self.vBoxLayout.addWidget(self.titleSpacer)

        #
        self.pivotBar = QWidget(self.view)
        pivotLayout = QHBoxLayout(self.pivotBar)
        pivotLayout.setContentsMargins(10, 0, 0, 0)
        self.pivot = Pivot(self.pivotBar)
        self.pivot.addItem("venues", self.tr('\u4f53\u80b2\u573a\u9986'),
                           onClick=lambda: self._onPivotChanged("venues"))
        self.pivot.addItem("orders", self.tr('\u6211\u7684\u8ba2\u5355'),
                           onClick=lambda: self._onPivotChanged("orders"))
        self.pivot.setCurrentItem("venues")
        pivotLayout.addWidget(self.pivot)
        pivotLayout.addStretch(1)
        self.vBoxLayout.addWidget(self.pivotBar)

        #
        self.navFrame = QFrame(self.view)
        navLayout = QHBoxLayout(self.navFrame)
        navLayout.setContentsMargins(10, 0, 0, 0)
        navLayout.setSpacing(8)
        self.returnButton = TransparentToolButton(FluentIcon.RETURN, self.navFrame)
        self.returnButton.setToolTip(self.tr('\u8fd4\u56de'))
        self.returnButton.clicked.connect(self._onReturnButtonClicked)
        self.breadcrumbBar = BreadcrumbBar(self.navFrame)
        self.breadcrumbBar.setSpacing(20)
        self.breadcrumbBar.currentItemChanged.connect(self._onBreadcrumbChanged)
        navLayout.addWidget(self.returnButton, 0, Qt.AlignVCenter)
        navLayout.addWidget(self.breadcrumbBar, 1, Qt.AlignVCenter)
        self.vBoxLayout.addWidget(self.navFrame)

        #
        self.stackHost = QStackedWidget(self.view)
        self.vBoxLayout.addWidget(self.stackHost, 1)

        #
        self.contentFrame = QFrame(self.stackHost)
        self.stackHost.addWidget(self.contentFrame)
        self.contentLayout = QVBoxLayout(self.contentFrame)
        self.contentLayout.setContentsMargins(0, 0, 0, 0)
        self.contentLayout.setSpacing(10)
        self.contentLayout.setAlignment(Qt.AlignTop)

        #
        self.pageHost = QWidget(self.contentFrame)
        self.pageLayout = QVBoxLayout(self.pageHost)
        self.pageLayout.setContentsMargins(0, 0, 0, 0)
        self.contentLayout.addWidget(self.pageHost)

        #
        self.startPage = VenueStartPage(self.view)
        self.pageLayout.addWidget(self.startPage)
        self.startPage.queryRequested.connect(self._query)

        #
        self.venuePage = QWidget(self.view)
        self.pageLayout.addWidget(self.venuePage)
        self.venuePage.setVisible(False)
        self.vpLayout = QVBoxLayout(self.venuePage)
        self.vpLayout.setContentsMargins(0, 0, 0, 0)
        self.vpLayout.setSpacing(10)
        self.vpLayout.setAlignment(Qt.AlignTop)

        self.venueSection = StrongBodyLabel(self.tr('\u573a\u9986'), self.venuePage)
        self.vpLayout.addWidget(self.venueSection)

        self.venueHost = QWidget(self.venuePage)
        self.venueFlow = FlowLayout(self.venueHost, needAni=False)
        self.venueFlow.setContentsMargins(0, 0, 0, 0)
        self.venueFlow.setVerticalSpacing(12)
        self.venueFlow.setHorizontalSpacing(16)
        self.vpLayout.addWidget(self.venueHost)

        #
        self.venueFailFrame, self.venueRetryBtn = create_retry_frame(
            self.venuePage)
        self.vpLayout.addWidget(self.venueFailFrame)
        self.venueFailFrame.setVisible(False)
        self.venueRetryBtn.clicked.connect(self._query)

        self.contentLayout.addWidget(self.venuePage)

        #
        self.slotPage = QWidget(self.view)
        self.pageLayout.addWidget(self.slotPage)
        self.slotPage.setVisible(False)
        self.spLayout = QVBoxLayout(self.slotPage)
        self.spLayout.setContentsMargins(0, 0, 0, 0)
        self.spLayout.setSpacing(10)
        self.spLayout.setAlignment(Qt.AlignTop)

        #
        dateBar = QFrame(self.slotPage)
        db = QHBoxLayout(dateBar)
        db.setContentsMargins(0, 0, 0, 0)
        db.setSpacing(12)
        db.addWidget(StrongBodyLabel(self.tr('\u65e5\u671f\uff1a'), dateBar))
        self.dateCombo = ComboBox(dateBar)
        self.dateCombo.setMinimumWidth(200)
        self.dateCombo.currentIndexChanged.connect(self._onDateChanged)
        db.addWidget(self.dateCombo)
        db.addStretch(1)
        self.spLayout.addWidget(dateBar)
        self._setupDates()

        #
        self.venueRuleLabel = CaptionLabel(self.tr(""), self.slotPage)
        self.venueRuleLabel.setContentsMargins(0, 0, 0, 0)
        self.spLayout.addWidget(self.venueRuleLabel)

        #
        self.slotTable = TableWidget(self.slotPage)
        self.slotTable.setEditTriggers(TableWidget.NoEditTriggers)
        self.slotTable.setSelectionMode(TableWidget.SelectionMode.NoSelection)
        self.slotTable.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        self.slotTable.verticalHeader().setVisible(True)
        self.spLayout.addWidget(self.slotTable)

        #
        self.bookBtn = PrimaryPushButton(FluentIcon.SHOPPING_CART, self.tr('  \u9884\u8ba2'), self.slotPage)
        self.bookBtn.setFixedWidth(120)
        self.bookBtn.setVisible(False)
        self.bookBtn.clicked.connect(self._onBookClicked)
        self.spLayout.addWidget(self.bookBtn)

        #
        self.slotFailFrame, self.slotRetryBtn = create_retry_frame(
            self.slotPage)
        self.spLayout.addWidget(self.slotFailFrame)
        self.slotFailFrame.setVisible(False)
        self.slotRetryBtn.clicked.connect(self._retryLoadSlots)

        #
        self.orderPage = OrderPage(self.stackHost)
        self.stackHost.addWidget(self.orderPage)
        self.orderPage.setVisible(False)
        self.orderPage.refreshRequested.connect(self.refreshOrders)
        self.orderPage.retryRequested.connect(self.refreshOrders)
        self.orderPage.orderClicked.connect(self._onOrderClicked)
        self.orderPage.cancelRequested.connect(self._onCancelOrder)
        self.orderPage.payRequested.connect(self._onPayOrder)

        #
        StyleSheet.VENUE_INTERFACE.apply(self)
        self.setObjectName("VenueInterface")
        self.setWidget(self.view)
        self.setWidgetResizable(True)
        self.setMinimumWidth(500)

        #
        self.thread_ = VenueThread(self)
        self._connectThreadSignals()

        self.processWidget = ProcessWidget(
            self.thread_, self.view, stoppable=False, hide_on_end=True)
        self.processWidget.setVisible(False)
        #
        self.vBoxLayout.insertWidget(
            self.vBoxLayout.indexOf(self.stackHost), self.processWidget)

        accounts.currentAccountChanged.connect(self._onAccountChanged)

    def _setupDates(self, days: int = 7):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        days = max(1, min(int(days), 14))
        today = date.today()
        weekdays = ['\u4e00', '\u4e8c', '\u4e09', '\u56db', '\u4e94', '\u516d', '\u65e5']
        self.dateCombo.blockSignals(True)
        self.dateCombo.clear()
        for i in range(days):
            d = today + timedelta(days=i)
            label = f"{d.isoformat()}\uff08{'\u4eca\u5929' if i == 0 else f'\u5468{weekdays[d.weekday()]}'}\uff09"
            self.dateCombo.addItem(label, userData=d.isoformat())
        self.dateCombo.setCurrentIndex(0)
        self.dateCombo.blockSignals(False)

    #

    def _query(self):
        #
        if self._isCacheEnabled():
            cached = self._readVenueCache()
            if cached:
                self._venuePageCached = True
                self._displayVenues(cached)
                self._setVenuePageStatus(PageStatus.NORMAL)
        self.processWidget.setVisible(True)
        self._lock()
        self.thread_.load_venues()

    def _loadSlots(self):
        if self._selected_id == 0:
            return
        dt = self.dateCombo.currentData() or date.today().isoformat()
        self.processWidget.setVisible(True)
        self._lock()
        self.thread_.load_slots(self._selected_id, dt)

    def _lock(self):
        self.returnButton.setEnabled(False)
        self.dateCombo.setEnabled(False)
        self.startPage.setInteractionEnabled(False)

    def _unlock(self):
        #
        self.dateCombo.setEnabled(True)
        self.startPage.setInteractionEnabled(True)
        self._updateReturnButtonState()

    #

    @pyqtSlot(str, str)
    def _onThreadError(self, title, msg):
        _log.info("_onThreadError: %s %s", title, msg)
        self.error(title, msg)
        if self.stackHost.currentWidget() is self.orderPage:
            self.orderPage.setPageStatus(PageStatus.ERROR)
        elif self._current_page is self.slotPage:
            self._setSlotPageStatus(PageStatus.ERROR)
        elif self._venue_subpage == "list" and not self._venues:
            #
            self._title_hidden = False
            self.switchPage(self.startPage)
            self.startPage.setInteractionEnabled(True)
        else:
            self._setVenuePageStatus(PageStatus.ERROR)

    @pyqtSlot()
    def _onThreadFinished(self):
        self._unlock()

    #

    def _onPivotChanged(self, key: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if key == "orders":
            self.stackHost.setCurrentWidget(self.orderPage)
            #
            self._title_hidden = True
            self.titleLabel.setVisible(False)
            self.subtitleLabel.setVisible(False)
            self.titleSpacer.setVisible(False)
            #
            self.breadcrumbBar.blockSignals(True)
            self.breadcrumbBar.clear()
            self.breadcrumbBar.addItem(self.ROUTE_ORDERS, self.tr('\u6211\u7684\u8ba2\u5355'))
            self.breadcrumbBar.blockSignals(False)
            self._updateReturnButtonState()
            #
            if not self.orderPage._orders:
                self.refreshOrders()
        else:
            self.stackHost.setCurrentWidget(self.contentFrame)
            #
            self.titleLabel.setVisible(False)
            self.subtitleLabel.setVisible(False)
            self.titleSpacer.setVisible(False)
            #
            self._syncVenueBreadcrumb()

    @staticmethod
    def _truncateBreadcrumbLabel(text: str, limit: int = 20) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        safe = str(text or "-")
        if len(safe) > limit:
            return f"{safe[:limit]}..."
        return safe

    def _syncVenueBreadcrumb(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.breadcrumbBar.blockSignals(True)
        self.breadcrumbBar.clear()
        self.breadcrumbBar.addItem(self.ROUTE_VENUES, self.tr('\u573a\u9986\u5217\u8868'))
        if self._venue_subpage == "slots" and self._selected_name:
            self.breadcrumbBar.addItem(
                self.ROUTE_SLOTS,
                self._truncateBreadcrumbLabel(self._selected_name))
        self.breadcrumbBar.blockSignals(False)
        self._updateReturnButtonState()

    def refreshOrders(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        has_visible = bool(self.orderPage._orders)
        self.orderPage.setPageStatus(
            PageStatus.NORMAL if has_visible else PageStatus.LOADING)
        self.processWidget.setVisible(True)
        self._lock()
        if not self.thread_.load_orders():
            #
            self.processWidget.setVisible(False)
            self._unlock()

    @pyqtSlot(list)
    def _onOrdersLoaded(self, orders):
        self.orderPage.setOrders(orders)
        self.orderPage.setPageStatus(PageStatus.NORMAL)
        self.success(self.tr('\u5df2\u66f4\u65b0'), self.tr('\u5171 {0} \u4e2a\u8ba2\u5355').format(len(orders)))

    @pyqtSlot(bool, str, str)
    def _onOrderCanceled(self, ok: bool, msg: str, orderid: str):
        self._unlock()
        self.processWidget.setVisible(False)
        if ok:
            self.success(self.tr('\u53d6\u6d88\u6210\u529f'), msg)
            #
            if self.stackHost.currentWidget() is self.orderPage:
                self.refreshOrders()
        else:
            self.error(self.tr('\u53d6\u6d88\u5931\u8d25'), msg)

    @pyqtSlot(object)
    def _onOrderClicked(self, order):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        lines = [self.tr('\u8ba2\u5355\u53f7\uff1a{0}').format(order.orderid),
                 self.tr('\u4e0b\u5355\u65f6\u95f4\uff1a{0}').format(order.createdate),
                 self.tr('\u573a\u9986\uff1a{0}').format(order.venue_name),
                 ""]
        for d in order.details:
            lines.append(self.tr("  {0}  {1}  {2}").format(
                d.date, d.time_slot, d.area_name))
        lines.append("")
        lines.append(self.tr('\u5408\u8ba1\uff1a\xa5{0:.2f}').format(order.price))
        box = MessageBox(self.tr('\u8ba2\u5355\u8be6\u60c5'), "\n".join(lines),
                         self.window())
        box.yesButton.setText(self.tr('\u5173\u95ed'))
        box.cancelButton.setVisible(False)
        box.exec_()

    @pyqtSlot(object)
    def _onCancelOrder(self, order):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        box = MessageBox(
            self.tr('\u53d6\u6d88\u8ba2\u5355'),
            self.tr('\u786e\u5b9a\u8981\u53d6\u6d88\u8ba2\u5355 {0} \u5417\uff1f\n\n\u652f\u4ed8\u91d1\u989d\u5c06\u4e8e 3 \u4e2a\u5de5\u4f5c\u65e5\u5185'
                    '\u539f\u8def\u9000\u8fd8\u81f3\u4e00\u5361\u901a\u8d26\u6237').format(order.orderid),
            self.window())
        box.yesButton.setText(self.tr('\u786e\u8ba4'))
        box.cancelButton.setText(self.tr('\u53d6\u6d88'))
        if not box.exec_():
            return
        self.processWidget.setVisible(True)
        self._lock()
        self.thread_.cancel_order(order.orderid)

    @pyqtSlot(object)
    def _onPayOrder(self, order):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._openPayDialog(order.orderid)

    def _openPayDialog(self, orderid: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        dlg = PayDialog(orderid, self.window())
        dlg.exec_()

    #

    def _setVenuePageStatus(self, status: int):
        ok = status == PageStatus.NORMAL
        loading = status == PageStatus.LOADING
        self.venueHost.setVisible(ok)
        self.venueSection.setVisible(ok or loading)
        self.venueFailFrame.setVisible(status == PageStatus.ERROR)
        if loading:
            self._showSkeletons()
        else:
            self._clearSkeletons()

    def _showSkeletons(self):
        self._clearSkeletons()
        for _ in range(6):
            sk = VenueSkeletonCard(self.venueHost)
            self.venueFlow.addWidget(sk)
            self._skeleton_cards.append(sk)

    def _clearSkeletons(self):
        for sk in self._skeleton_cards:
            try:
                self.venueFlow.removeWidget(sk)
                sk.deleteLater()
            except RuntimeError:
                pass  #
        self._skeleton_cards.clear()

    def _setSlotPageStatus(self, status: int):
        self.slotTable.setVisible(status == PageStatus.NORMAL)
        self.slotFailFrame.setVisible(status == PageStatus.ERROR)

    def _retryLoadSlots(self):
        self._setSlotPageStatus(PageStatus.NORMAL)
        self._loadSlots()

    #

    def _onCheckChanged(self, row: int, col: int, state: int, cb=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if state == 2 and cb is not None and self._advancenum > 0:
            total = sum(1 for c in self._slot_checkboxes.values()
                        if c.isChecked())
            if total > self._advancenum:
                #
                #
                cb.blockSignals(True)
                cb.setCheckState(Qt.Unchecked)
                cb.blockSignals(False)
                self.warning(
                    self.tr('\u8d85\u51fa\u6570\u91cf\u9650\u5236'),
                    self.tr('\u5355\u6b21\u6700\u591a\u53ef\u9884\u8ba2 {0} \u4e2a\u65f6\u6bb5').format(
                        self._advancenum))
                return
        checked = any(cb_.isChecked()
                      for cb_ in self._slot_checkboxes.values())
        self.bookBtn.setVisible(checked)

    @staticmethod
    def _sortAreas(areas) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        def key(x):
            m = re.search(r'\d+', x)
            return (int(m.group()), x) if m else (float('inf'), x)
        return sorted(set(areas), key=key)

    def _selected_slots(self) -> list[AreaSlot]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        all_slots = getattr(self, '_last_slots_data', [])
        if not all_slots:
            return []
        times = sorted(set(s.time_slot for s in all_slots))
        areas = self._sortAreas(s.area_name for s in all_slots)
        lookup = {(s.area_name, s.time_slot): s for s in all_slots}
        selected: list[AreaSlot] = []
        for (r, c), cb in self._slot_checkboxes.items():
            if not cb.isChecked():
                continue
            if r >= len(times) or c >= len(areas):
                continue
            s = lookup.get((areas[c], times[r]))
            if s is not None and s.is_available:
                selected.append(s)
        return selected

    def _onBookClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        selected = self._selected_slots()
        if not selected:
            self.error(self.tr('\u8bf7\u5148\u9009\u62e9'), self.tr('\u8bf7\u52fe\u9009\u81f3\u5c11\u4e00\u4e2a\u53ef\u9884\u8ba2\u7684\u65f6\u6bb5'))
            return

        total = sum(s.price for s in selected)
        lines = [self.tr('\u573a\u9986\uff1a{0}').format(self._selected_name),
                 self.tr('\u65e5\u671f\uff1a{0}').format(
                     self.dateCombo.currentText().split('\uff08')[0])]
        for s in selected:
            lines.append(self.tr('  {0}  {1}  \xa5{2:.0f}').format(
                s.time_slot, s.area_name, s.price))
        lines.append(self.tr('\u5171 {0} \u4e2a\u65f6\u6bb5\uff0c\u5408\u8ba1 \xa5{1:.0f}').format(
            len(selected), total))

        box = MessageBox(self.tr('\u786e\u8ba4\u9884\u8ba2'), "\n".join(lines), self.window())
        if not box.exec_():
            return

        self.bookBtn.setVisible(False)
        self.processWidget.setVisible(True)
        self._lock()
        selections = [(s.area_id, s.stock_id) for s in selected]
        if not self.thread_.do_book(self._selected_id, selections):
            #
            self._unlock()
            self.processWidget.setVisible(False)
            self.error(self.tr('\u64cd\u4f5c\u8fdb\u884c\u4e2d'), self.tr('\u8bf7\u7b49\u5f85\u5f53\u524d\u64cd\u4f5c\u5b8c\u6210'))

    def _onBookingResult(self, success: bool, msg: str, info=None):
        self._unlock()
        self.processWidget.setVisible(False)
        if success:
            self.success(self.tr('\u9884\u8ba2\u6210\u529f'), msg)
            #
            if isinstance(info, dict):
                oid = info.get("orderid", "")
                price = float(info.get("price") or 0)
                if oid and price > 0:
                    self._promptPay(oid)
            #
            self._loadSlots()
        else:
            self.error(self.tr('\u9884\u8ba2\u5931\u8d25'), msg)

    def _promptPay(self, orderid: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._openPayDialog(orderid)

    def _onVenuesLoaded(self, venues):
        was_cached = self._venuePageCached
        self._venuePageCached = False
        if self._isCacheEnabled():
            self._writeVenueCache(venues)
        self._displayVenues(venues)
        self._setVenuePageStatus(PageStatus.NORMAL)
        if venues:
            if was_cached:
                self.success(self.tr('\u573a\u9986\u5df2\u662f\u6700\u65b0'), self.tr('\u7f13\u5b58\u4e0e\u7f51\u7edc\u6570\u636e\u4e00\u81f4'))
            else:
                self.success(self.tr('\u52a0\u8f7d\u5b8c\u6210'), self.tr('\u5df2\u83b7\u53d6 {0} \u4e2a\u573a\u9986').format(len(venues)))
        else:
            self.success(self.tr('\u6682\u65e0\u573a\u9986'), self.tr('\u5f53\u524d\u8d26\u53f7\u672a\u83b7\u53d6\u5230\u573a\u9986'))

    def _displayVenues(self, venue_data):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.startPage.isVisible():
            self.switchPage(self.venuePage)
        self._clearContainer()
        #
        self._venues = [VenueInfo(v["id"], v["name"], v.get("address", ""),
                                  v.get("icon", ""), v.get("category", ""),
                                  advanceday=v.get("advanceday", 7),
                                  advancenum=v.get("advancenum", 8))
                        if isinstance(v, dict)
                        else v for v in venue_data]
        if not self._venues:
            self.venueFlow.addWidget(
                BodyLabel(self.tr('\u6682\u65e0\u573a\u9986'), self.venueHost))
            return
        for v in self._venues:
            card = VenueCard(v.id, v.name, v.address, self.venueHost)
            card.venueClicked.connect(self._onVenueClicked)
            self.venueFlow.addWidget(card)
        self._animateCardsIn()

    def _animateCardsIn(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for ani in self._enter_animations:
            ani.stop()
        self._enter_animations.clear()

        cards = self.venueFlow.findChildren(VenueCard)
        if not cards:
            return

        self.venueFlow.activate()
        ordered = sorted(cards, key=lambda c: (c.y(), c.x()))
        row_tolerance = 12
        rows: list[list] = []
        for card in ordered:
            if not rows or abs(card.y() - rows[-1][0].y()) > row_tolerance:
                rows.append([card])
            else:
                rows[-1].append(card)
        for row in rows:
            row.sort(key=lambda c: c.x())

        duration = 360
        within_row_step = 70
        between_row_gap = 30
        row_start_delay = 0

        for row in rows:
            for col_idx, card in enumerate(row):
                delay = row_start_delay + col_idx * within_row_step
                card.setMinimumHeight(0)
                card.setMaximumHeight(0)
                card.updateGeometry()

                min_h = QPropertyAnimation(card, b"minimumHeight", card)
                min_h.setDuration(duration)
                min_h.setStartValue(0)
                min_h.setEndValue(160)
                min_h.setEasingCurve(QEasingCurve.OutBack)

                max_h = QPropertyAnimation(card, b"maximumHeight", card)
                max_h.setDuration(duration)
                max_h.setStartValue(0)
                max_h.setEndValue(160)
                max_h.setEasingCurve(QEasingCurve.OutBack)

                group = QParallelAnimationGroup(self)
                group.addAnimation(min_h)
                group.addAnimation(max_h)

                def finalize(target=card):
                    try:
                        target.setMinimumHeight(160)
                        target.setMaximumHeight(160)
                        target.updateGeometry()
                    except RuntimeError:
                        return
                group.finished.connect(finalize)
                self._enter_animations.append(group)

                QTimer.singleShot(delay, group.start)

            row_anim_span = (len(row) - 1) * within_row_step + duration
            row_start_delay += row_anim_span + between_row_gap

    def _onSlotsLoaded(self, ok_slots, locked_slots):
        self._setSlotPageStatus(PageStatus.NORMAL)
        self._last_slots_data = list(ok_slots) + list(locked_slots)
        all_slots = self._last_slots_data
        if not all_slots:
            self.slotTable.setRowCount(0)
            self.slotTable.setColumnCount(0)
            self.success(self.tr('\u65e0\u65f6\u6bb5'), self.tr('\u8be5\u573a\u9986\u5f53\u5929\u6682\u65e0\u53ef\u7528\u65f6\u6bb5'))
            return

        self.slotTable.setRowCount(0)
        self.slotTable.setColumnCount(0)
        self._slot_checkboxes.clear()
        areas = self._sortAreas(s.area_name for s in all_slots)
        times = sorted(set(s.time_slot for s in all_slots))
        lookup = {(s.area_name, s.time_slot): s for s in all_slots}

        self.slotTable.setRowCount(len(times))
        self.slotTable.setColumnCount(len(areas))
        self.slotTable.setHorizontalHeaderLabels(areas)
        self.slotTable.setVerticalHeaderLabels(times)

        for r, ts in enumerate(times):
            for c, an in enumerate(areas):
                s = lookup.get((an, ts))
                cb = CheckBox()
                cb.setFixedSize(90, 26)
                if s is not None and s.is_available:
                    cb.setText(self.tr('\u53ef\u8ba2'))
                    cb.setTextColor("#2e7d32", "#81c784")
                    cb.stateChanged.connect(
                        lambda state, rr=r, cc=c, cbc=cb:
                        self._onCheckChanged(rr, cc, state, cbc))
                    self._slot_checkboxes[(r, c)] = cb
                else:
                    cb.setText(self.tr('\u5360\u7528') if s else self.tr('\u4e0d\u53ef\u7528'))
                    cb.setEnabled(False)
                self.slotTable.setCellWidget(r, c, cb)

        self.slotTable.horizontalHeader().setSectionResizeMode(
            QHeaderView.Fixed)
        self.slotTable.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        #
        for c in range(len(areas)):
            self.slotTable.setColumnWidth(c, 100)
        self.success(self.tr('\u5df2\u66f4\u65b0'),
                      self.tr('\u53ef\u7528 {0} / \u5df2\u5360\u7528 {1}').format(
                          len(ok_slots), len(locked_slots)))

    #

    def switchPage(self, page):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._current_page = page
        pages = (self.startPage, self.venuePage, self.slotPage)
        for p in pages:
            p.setVisible(p is page)
        if page is self.slotPage:
            self._venue_subpage = "slots"
        elif page is self.venuePage or page is self.startPage:
            self._venue_subpage = "list"
        self._updatePageHeader(page)
        self.pageHost.adjustSize()
        self.view.adjustSize()
        self.verticalScrollBar().setValue(0)

    def _updatePageHeader(self, page):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        on_start_page = (page is self.startPage and not self._title_hidden)
        self.titleLabel.setVisible(on_start_page)
        self.subtitleLabel.setVisible(on_start_page)
        self.titleSpacer.setVisible(on_start_page)
        if self.stackHost.currentWidget() is not self.orderPage:
            self._syncVenueBreadcrumb()

    def _updateReturnButtonState(self):
        self.returnButton.setEnabled(len(self.breadcrumbBar.items) > 1)

    def _onVenueClicked(self, vid):
        _log.info("_onVenueClicked: vid=%s type=%s", vid, type(vid).__name__)
        for v in self._venues:
            if str(v.id) == str(vid):
                self._selected_id = v.id
                self._selected_name = v.name
                self._advancenum = v.advancenum
                #
                self._setupDates(v.advanceday)
                #
                self.venueRuleLabel.setText(self.tr(
                    '\u672c\u573a\u9986\u63d0\u524d {0} \u5929\u5f00\u653e\u9884\u8ba2\uff0c\u5355\u6b21\u6700\u591a\u53ef\u8ba2 {1} \u4e2a\u65f6\u6bb5'
                ).format(v.advanceday, v.advancenum))
                break
        self.switchPage(self.slotPage)
        self._setSlotPageStatus(PageStatus.LOADING)
        self._loadSlots()

    def _goBack(self):
        self.switchPage(self.venuePage)
        self.slotTable.setRowCount(0)
        self.slotTable.setColumnCount(0)
        self.venueRuleLabel.setText("")
        self.verticalScrollBar().setValue(0)

    def _onDateChanged(self):
        if self.slotPage.isVisible():
            self._loadSlots()

    VENUE_CACHE = "venue_venues_cache.json"
    ROUTE_VENUES = "venues"
    ROUTE_SLOTS = "slots"
    ROUTE_ORDERS = "orders"

    def _cachePath(self) -> str | None:
        cur = accounts.current
        if cur is None:
            return None
        return AccountDataManager(cur).path(self.VENUE_CACHE)

    def _isCacheEnabled(self) -> bool:
        return bool(cfg.venueCacheEnable.value)

    def _readVenueCache(self) -> list[dict]:
        if not self._isCacheEnabled():
            return []
        path = self._cachePath()
        if not path:
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
        return []

    def _writeVenueCache(self, venues: list):
        path = self._cachePath()
        if not path:
            return
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump([{"id": v.id, "name": v.name,
                            "address": v.address, "icon": v.icon,
                            "category": getattr(v, "category", ""),
                            "advanceday": getattr(v, "advanceday", 7),
                            "advancenum": getattr(v, "advancenum", 8)}
                           for v in venues], f, ensure_ascii=False)
        except (OSError, TypeError, ValueError):
            pass

    def _onReturnButtonClicked(self):
        if len(self.breadcrumbBar.items) <= 1:
            self._updateReturnButtonState()
            return
        self.breadcrumbBar.setCurrentIndex(len(self.breadcrumbBar.items) - 2)

    def _onBreadcrumbChanged(self, route_key: str):
        if route_key == self.ROUTE_VENUES:
            self._goBack()
    def _connectThreadSignals(self):
        self.thread_.venuesLoaded.connect(self._onVenuesLoaded)
        self.thread_.slotsLoaded.connect(self._onSlotsLoaded)
        self.thread_.ordersLoaded.connect(self._onOrdersLoaded)
        self.thread_.orderCanceled.connect(self._onOrderCanceled)
        self.thread_.bookingResult.connect(self._onBookingResult)
        self.thread_.error.connect(self._onThreadError)
        self.thread_.finished.connect(self._onThreadFinished)

    def _cleanupThread(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for sig in (self.thread_.venuesLoaded, self.thread_.slotsLoaded,
                    self.thread_.ordersLoaded, self.thread_.orderCanceled,
                    self.thread_.bookingResult, self.thread_.error,
                    self.thread_.finished):
            try:
                sig.disconnect()
            except (TypeError, RuntimeError):
                pass
        if self.thread_.isRunning():
            self.thread_.requestInterruption()
            self.thread_.wait(3000)
        self._connectThreadSignals()

    def _onAccountChanged(self):
        self._venues = []
        self._selected_id = 0
        self._selected_name = ""
        self._advancenum = 8
        self._venue_subpage = "list"
        self._title_hidden = False  #
        self.venueRuleLabel.setText("")
        self.orderPage.clear()
        self._onPivotChanged("venues")
        self._venuePageCached = False
        self._clearContainer()
        self._cleanupThread()
        self.slotTable.setRowCount(0)
        self.slotTable.setColumnCount(0)
        self.switchPage(self.startPage)

    def success(self, title, msg, duration=2000,
                position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._show_notice("success", title, msg, duration, position, parent)

    def warning(self, title, msg, duration=2500,
                position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._show_notice("warning", title, msg, duration, position, parent)

    def error(self, title, msg, duration=3000,
              position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._show_notice("error", title, msg, duration, position, parent)

    def _show_notice(self, kind, title, msg, duration, position, parent):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                pass
            self._onlyNotice = None
        target = parent or self.window()
        factory = getattr(InfoBar, kind)
        if self.window().isActiveWindow():
            self._onlyNotice = factory(
                title, msg, duration=duration, position=position, parent=target)
        else:
            self._onlyNotice = factory(
                title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT,
                parent=target, isClosable=True)

    #

    def _clearContainer(self):
        while self.venueFlow.count():
            w = self.venueFlow.takeAt(0)  #
            if w:
                w.deleteLater()
