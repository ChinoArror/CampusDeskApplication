"Legacy implementation reference. See SOURCE_GUIDE.md."

from __future__ import annotations

import logging
from enum import Enum

from PyQt5.QtCore import pyqtSignal

from app.venues.venue import VenueUtil, VenueAPIError
from app.threads.ProcessWidget import ProcessThread
from app.utils import accounts

from captcha_solver import fetch_captcha, detect_gap, gen_track, build_yzm

_log = logging.getLogger("default")


class VenueAction(Enum):
    LOAD_VENUES = "venues"
    LOAD_SLOTS = "slots"
    BOOK = "book"
    LOAD_ORDERS = "orders"
    CANCEL_ORDER = "cancel_order"


class VenueThread(ProcessThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    venuesLoaded = pyqtSignal(list)    # list[VenueInfo]
    slotsLoaded = pyqtSignal(list, list)  # (ok_slots, locked_slots)
    ordersLoaded = pyqtSignal(list)    # list[OrderInfo]
    orderCanceled = pyqtSignal(bool, str, str)  # (success, message, orderid)
    bookingResult = pyqtSignal(bool, str, object)  # (success, message, info|None)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.util: VenueUtil | None = None
        self.action = VenueAction.LOAD_VENUES
        self.venue_id: int = 0
        self.date_str: str = ""
        self._selections: list[tuple[int, int]] = []  # [(area_id, stock_id)]
        self._order_id: str = ""
        #
        self.account = None

    @property
    def session(self):
        return self.account.session_manager.get_session("venue")

    def _ensure_idle(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return not self.isRunning()

    def load_venues(self):
        if not self._ensure_idle():
            return
        self.action = VenueAction.LOAD_VENUES
        self.start()

    def load_slots(self, venue_id: int, date_str: str):
        if not self._ensure_idle():
            return
        self.venue_id = venue_id
        self.date_str = date_str
        self.action = VenueAction.LOAD_SLOTS
        self.start()

    def do_book(self, venue_id: int, selections: list[tuple[int, int]]) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self._ensure_idle():
            return False
        self.venue_id = venue_id
        self._selections = selections
        self.action = VenueAction.BOOK
        self.start()
        return True

    def load_orders(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self._ensure_idle():
            return False
        self.action = VenueAction.LOAD_ORDERS
        self.start()
        return True

    def cancel_order(self, orderid: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self._ensure_idle():
            return
        self._order_id = orderid
        self.action = VenueAction.CANCEL_ORDER
        self.start()

    def run(self):
        self.can_run = True
        #
        self.account = accounts.current
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return

        def aborted() -> bool:
            "Legacy implementation reference. See SOURCE_GUIDE.md."
            return self.isInterruptionRequested() or not self.can_run

        try:
            self.setIndeterminate.emit(True)

            if self.action != VenueAction.BOOK:
                #
                self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u2026'))
                self.session.ensure_login(
                    self.account.username, self.account.password,
                    account=self.account,
                    mfa_provider=self.account.session_manager.mfa_provider,
                )
                if aborted():
                    self.canceled.emit()
                    return

            if self.util is None:
                self.util = VenueUtil(self.session)

            if self.action == VenueAction.LOAD_VENUES:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u52a0\u8f7d\u573a\u9986\u2026'))
                venues = self.util.get_venues()
                if aborted():
                    self.canceled.emit()
                    return
                self.venuesLoaded.emit(venues)

            elif self.action == VenueAction.LOAD_ORDERS:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u52a0\u8f7d\u8ba2\u5355\u2026'))
                orders = self.util.get_orders()
                if aborted():
                    self.canceled.emit()
                    return
                self.ordersLoaded.emit(orders)

            elif self.action == VenueAction.CANCEL_ORDER:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u53d6\u6d88\u8ba2\u5355\u2026'))
                result = self.util.cancel_order(self._order_id)
                if aborted():
                    self.canceled.emit()
                    return
                code = str(result.get("result", ""))
                msg = str(result.get("message", ""))
                ok = code == "1"
                self.orderCanceled.emit(
                    ok, msg or (self.tr('\u53d6\u6d88\u6210\u529f') if ok else self.tr('\u53d6\u6d88\u5931\u8d25')),
                    self._order_id)

            elif self.action == VenueAction.LOAD_SLOTS:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u52a0\u8f7d\u65f6\u6bb5\u2026'))
                ok = self.util.get_available_slots(self.venue_id, self.date_str)
                locked = self.util.get_locked_slots(self.venue_id, self.date_str)
                if aborted():
                    self.canceled.emit()
                    return
                self.slotsLoaded.emit(ok, locked)

            elif self.action == VenueAction.BOOK:
                self.messageChanged.emit(self.tr('\u6b63\u5728\u5904\u7406\u9a8c\u8bc1\u7801\u2026'))
                #
                for attempt in range(3):
                    try:
                        #
                        raw = self.session.backend.session
                        cid, bg, sl = fetch_captcha(raw)
                        move_x, conf = detect_gap(bg, sl)
                        track = gen_track(move_x)
                        yzm = build_yzm(track, cid)
                    except Exception:
                        _log.info("book: captcha fetch failed (attempt %d), retry",
                                  attempt + 1)
                        continue
                    if aborted():
                        self.canceled.emit()
                        return

                    self.messageChanged.emit(
                        self.tr('\u6b63\u5728\u63d0\u4ea4\u9884\u8ba2\uff08\u7b2c {0} \u6b21\uff09\u2026').format(attempt + 1))
                    result = self.util.book(
                        self.venue_id, self._selections, yzm)

                    code = result.get("result", "")
                    msg = result.get("message", "")
                    has_order = (isinstance(result.get("object"), dict)
                                 and result["object"].get("orderid"))

                    if code == "2" or has_order:
                        oid = result.get("object", {}).get("orderid", "")
                        price = result.get("object", {}).get("price", 0)
                        info = {"orderid": oid, "price": price}
                        self.bookingResult.emit(
                            True, self.tr('\u9884\u8ba2\u6210\u529f\uff01\u8ba2\u5355\u53f7\uff1a{0}').format(oid), info)
                        self.hasFinished.emit()
                        return
                    elif '\u9a8c\u8bc1\u7801' in msg or "captcha" in msg.lower():
                        continue  #
                    else:
                        self.bookingResult.emit(
                            False, msg or self.tr('\u9884\u8ba2\u5931\u8d25\uff08{0}\uff09').format(code), None)
                        self.hasFinished.emit()
                        return

                self.bookingResult.emit(False, self.tr('\u9a8c\u8bc1\u7801\u8bc6\u522b\u5931\u8d25\uff0c\u8bf7\u91cd\u8bd5'), None)

            self.hasFinished.emit()

        except VenueAPIError as e:
            #
            self.error.emit(self.tr('\u6682\u4e0d\u53ef\u9884\u8ba2'), str(e))
            self.canceled.emit()
        except Exception as e:
            self.error.emit(self.tr('\u64cd\u4f5c\u5931\u8d25'), str(e))
            self.canceled.emit()
