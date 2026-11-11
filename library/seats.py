from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from html import unescape as html_unescape
from typing import Any

import requests
from lxml import html as lxml_html

logger = logging.getLogger("default")


BASE_URL = "http://rg.lib.xjtu.edu.cn:8086"

#
SEAT_ID_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]\d{2,4}(?![0-9])")
#
#
#
CONFIRM_RE = re.compile(r"showConfirmModal\('[^']*', '(\w+)', '(\d+)'\)")

#
ACTION_LABELS = {
    "cancel": '\u53d6\u6d88\u9884\u7ea6',
    "ruguan1": '\u5165\u9986\u7b7e\u5230',
    "leave": '\u4e2d\u9014\u79bb\u5f00',
    "return": '\u4e2d\u9014\u8fd4\u56de',
}
#
#
#
ACTION_PARAMS = {
    '\u53d6\u6d88\u9884\u7ea6': "cancel",
    '\u5165\u9986\u7b7e\u5230': "firstruguan",
    '\u4e2d\u9014\u79bb\u5f00': "midleave",
    '\u4e2d\u9014\u8fd4\u56de': "midreturn",
}

#
ALREADY_BOOKED_TOKENS = ('\u5df2\u6709\u9884\u7ea6', '\u5df2\u9884\u7ea6', '\u6362\u5ea7', '\u5df2\u7ecf\u9884\u7ea6', '\u5b58\u5728\u9884\u7ea6')
NO_BOOKING_TOKENS = ('\u6682\u65e0\u9884\u7ea6', '\u6ca1\u6709\u9884\u7ea6', '\u65e0\u9884\u7ea6')

#
CAMPUSES = {
    "east": '\u5174\u5e86',
    "inno": '\u521b\u65b0\u6e2f',
    "west": '\u96c1\u5854',
}
#
#
FLOOR_PREFIX_CAMPUS = {
    "xingqing": '\u5174\u5e86',
    "inno": '\u521b\u65b0\u6e2f',
    "yanta": '\u96c1\u5854',
}
#
PREFIX_CAMPUS_ID = {"xingqing": "east", "inno": "inno", "yanta": "west"}
#
CAMPUS_FLOORS = {
    "east": ["xingqing2floor", "xingqing3floor", "xingqing4floor"],
    "inno": ["inno1floor", "inno2floor"],
    "west": ["yanta1floor", "yanta2floor", "yanta3floor", "yanta4floor"],
}


@dataclass
class SeatInfo:
    seat_id: str
    available: bool


@dataclass
class AreaStats:
    available: int
    total: int


@dataclass
class BookResult:
    success: bool
    message: str
    final_url: str = ""
    booking: MyBooking | None = None


@dataclass
class MyBooking:
    seat_id: str
    area: str
    status_text: str
    action_urls: dict[str, str] = field(default_factory=dict)


class Library:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session: requests.Session):
        self.session = session
        self.area_stats: dict[str, AreaStats] = {}

    #

    def _get(self, url: str, ajax: bool = False, timeout: int = 15) -> requests.Response:
        headers = {}
        if ajax:
            headers = {
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json, text/javascript, */*; q=0.01",
            }
        return self.session.get(url, headers=headers, timeout=timeout)

    def _parse_json(self, body: str) -> dict[str, Any]:
        if not (body.lstrip().startswith("{") or body.lstrip().startswith("[")):
            raise RuntimeError('\u56fe\u4e66\u9986\u63a5\u53e3\u8fd4\u56de\u5f02\u5e38\uff08\u975e JSON \u54cd\u5e94\uff09')
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError('\u56fe\u4e66\u9986\u63a5\u53e3\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e') from exc

    @staticmethod
    def _parse_scount(scount: Any) -> dict[str, AreaStats]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        result: dict[str, AreaStats] = {}
        for key, value in (scount or {}).items():
            if not key or not isinstance(value, list) or len(value) < 2:
                continue
            try:
                result[key] = AreaStats(available=int(value[1]), total=int(value[0]))
            except (TypeError, ValueError):
                continue
        return result

    #

    def get_seats(self, area_code: str) -> tuple[list[SeatInfo], dict[str, AreaStats]]:
        response = self._get(f"{BASE_URL}/qseat?sp={area_code}", ajax=True)
        payload = self._parse_json(response.text)
        stats = self._parse_scount(payload.get("scount"))
        if stats:
            self.area_stats = stats
        seats = [
            SeatInfo(seat_id=seat_id, available=int(status) == 0)
            for seat_id, status in (payload.get("seat") or {}).items()
        ]
        seats.sort(key=lambda item: (item.seat_id[:1], item.seat_id))
        return seats, self.area_stats

    def get_seat_layout(self, area_code: str) -> tuple[dict[str, tuple[float, ...]], dict[str, int]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._get(f"{BASE_URL}/qseatuist?sp={area_code}", ajax=True)
        return self._parse_layout_payload(self._parse_json(response.text))

    @staticmethod
    def _parse_layout_payload(payload: dict) -> tuple[dict[str, tuple[float, ...]], dict[str, int]]:
        positions: dict[str, tuple[float, ...]] = {}
        status: dict[str, int] = {}
        for seat_id, value in payload.items():
            if seat_id in ("", "spacecancel") or not isinstance(value, list) or len(value) < 4:
                continue
            try:
                positions[seat_id] = tuple(float(v) for v in value[:4])
                if len(value) >= 5:
                    status[seat_id] = int(value[4])
            except (TypeError, ValueError):
                continue
        return positions, status

    def get_area_names(self, floor_code: str) -> dict[str, str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            response = self._get(f"{BASE_URL}/qspace?lang=zh&floor={floor_code}", ajax=True)
            payload = self._parse_json(response.text)
        except RuntimeError:
            return {}
        return {key: name for key, name in (payload.get("sp") or {}).items() if key}

    def get_current_campus(self) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            html = self._get(f"{BASE_URL}/modify", timeout=20).text
        except requests.RequestException as exc:
            logger.debug("get_current_campus: %s", exc)
            return ""
        try:
            tree = lxml_html.fromstring(html)
            values = tree.xpath("//select[@id='rplace']//option[@selected]/@value")
            return values[0] if values else ""
        except Exception:
            return ""

    def switch_campus(self, campus: str) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            html = self._get(f"{BASE_URL}/modify", timeout=20).text
        except requests.RequestException as exc:
            logger.debug("switch_campus: %s", exc)
            return False
        csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
        email = re.search(r'id="email"[^>]*value="([^"]*)"', html)
        tel = re.search(r'id="tel"[^>]*value="([^"]*)"', html)
        if not (csrf and email and tel):
            return False
        try:
            self.session.post(
                f"{BASE_URL}/modify",
                data={
                    "csrf_token": csrf.group(1),
                    "email": email.group(1),
                    "tel": tel.group(1),
                    "rplace": campus,
                    "subit": '\u786e\u8ba4',
                },
                timeout=20,
            )
        except requests.RequestException as exc:
            logger.debug("switch_campus post: %s", exc)
            return False
        return True

    def get_floor_image(self, code: str) -> bytes | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            response = self._get(f"{BASE_URL}/static/images/ui10/{code}.jpg", timeout=20)
        except requests.RequestException as exc:
            raise RuntimeError(f"\u56fe\u4e66\u9986\u5e73\u9762\u56fe\u52a0\u8f7d\u5931\u8d25: {code}") from exc
        if not response.ok or not response.content:
            raise RuntimeError(f"\u56fe\u4e66\u9986\u5e73\u9762\u56fe\u52a0\u8f7d\u5931\u8d25: {code}")
        return response.content

    def get_floor_images(self, area_code: str) -> dict[str, bytes | None]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        variants = {
            "base": f"{area_code}.jpg",
            "book": f"{area_code}-book.jpg",
            "inside": f"{area_code}-inside.jpg",
            "leave": f"{area_code}-leave.jpg",
            "blanket": "blanket.jpg",
        }
        result: dict[str, bytes | None] = {}
        for key, filename in variants.items():
            try:
                response = self._get(f"{BASE_URL}/static/images/ui10/{filename}", timeout=20)
            except requests.RequestException as exc:
                if key == "base":
                    raise RuntimeError(f"\u56fe\u4e66\u9986\u5e73\u9762\u56fe\u52a0\u8f7d\u5931\u8d25: {filename}") from exc
                result[key] = None
                continue
            if not response.ok or not response.content:
                if key == "base":
                    raise RuntimeError(f"\u56fe\u4e66\u9986\u5e73\u9762\u56fe\u52a0\u8f7d\u5931\u8d25: {filename}")
                result[key] = None
                continue
            result[key] = response.content
        return result

    #

    def book_seat(self, seat_id: str, area_code: str) -> BookResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._get(f"{BASE_URL}/seat/?kid={seat_id}&sp={area_code}")
        logger.info("book_seat: seat=%s area=%s landed=%s len=%s", seat_id, area_code, response.url, len(response.text))
        if self._is_my_page(response.url):
            booking = self._booking_from_html(response.text, response.url)
            return BookResult(True, f"\u5ea7\u4f4d {seat_id} \u9884\u7ea6\u6210\u529f", response.url, booking=booking)
        body_text = self._body_text(response.text)
        if any(token in body_text for token in ALREADY_BOOKED_TOKENS):
            return self._swap_seat(seat_id, area_code)
        return BookResult(False, self._failure_reason(body_text), response.url)

    def _swap_seat(self, seat_id: str, area_code: str) -> BookResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._get(f"{BASE_URL}/updateseat/?kid={seat_id}&sp={area_code}")
        booking = self.get_my_booking()
        booked = booking.seat_id if booking else ""
        if booked and booked.lower() == seat_id.lower():
            return BookResult(True, f"\u5df2\u6362\u5ea7\u5230 {booked}", response.url, booking=booking)
        return BookResult(False, f"\u6362\u5ea7\u672a\u751f\u6548{f'\uff08\u5f53\u524d\u4ecd\u4e3a {booked}\uff09' if booked else ''}", response.url)

    def _is_my_page(self, url: str) -> bool:
        candidates = [url]
        try:
            from auth import getOrdinaryUrl
            ordinary = getOrdinaryUrl(url)
            if ordinary:
                candidates.append(ordinary)
        except Exception:
            pass
        return any("/my/" in item or "/seat/my" in item for item in candidates)

    #

    def get_my_booking(self) -> MyBooking | None:
        response = self._get(f"{BASE_URL}/my/", timeout=12)
        logger.info("get_my_booking: %s len=%s", response.url, len(response.text))
        return self._booking_from_html(response.text, response.url)

    #

    def _booking_from_html(self, html: str, url: str = "") -> MyBooking | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            tree = lxml_html.fromstring(html)
        except Exception:
            return None
        cards = tree.xpath("//div[@class='well']")
        if not cards:
            return None
        card = cards[0]
        hrs = card.xpath(".//hr")
        if not hrs or not (hrs[0].tail or "").strip():
            return None
        tail = hrs[0].tail.strip()
        if "\xa0" not in tail:  #
            return None
        area, seat = tail.rsplit("\xa0", 1)
        area, seat = area.strip(), seat.strip()
        status_nodes = card.xpath(
            ".//div[contains(@class, 'cta-button')]//h3[not(@class)]")
        status_text = status_nodes[0].text_content().strip() if status_nodes else ""
        reserve_id, actions_present = self._reserve_id_and_actions(html, url)
        booking = MyBooking(
            seat, area, status_text,
            self._build_actions(reserve_id, actions_present))
        logger.info(
            "get_my_booking: seat=%s area=%s status=%s actions=%s",
            booking.seat_id, booking.area, booking.status_text,
            list(booking.action_urls))
        return booking

    def _reserve_id_and_actions(self, html: str, url: str) -> tuple[str, set[str]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        normalized = html_unescape(html)
        present: set[str] = set()
        reserve_id = ""
        for action, ri in CONFIRM_RE.findall(normalized):
            label = ACTION_LABELS.get(action)
            if label:
                present.add(label)
            if not reserve_id:
                reserve_id = ri
        if not reserve_id:
            match = re.search(r"[?&]ri=(\d+)", url)
            if match:
                reserve_id = match.group(1)
        return reserve_id, present

    def _build_actions(self, reserve_id: str, actions_present: set[str]) -> dict[str, str]:
        if not reserve_id or not actions_present:
            return {}
        return {
            label: f"{BASE_URL}/my/?{param}=1&ri={reserve_id}"
            for label, param in ACTION_PARAMS.items()
            if label in actions_present
        }

    @staticmethod
    def _body_text(html: str) -> str:
        try:
            return lxml_html.fromstring(html).text_content()
        except Exception:
            return html

    #

    def execute_action(self, url: str) -> BookResult:
        response = self._get(url)
        if "cancel=1" in url:
            booking = self.get_my_booking()
            if booking is None:
                return BookResult(True, '\u5df2\u53d6\u6d88\u9884\u7ea6', response.url)
            return BookResult(False, f"\u53d6\u6d88\u672a\u751f\u6548\uff0c\u5f53\u524d\u4ecd\u4e3a {booking.seat_id}", response.url)
        #
        return BookResult(True, '\u64cd\u4f5c\u5df2\u63d0\u4ea4\uff0c\u7a0d\u540e\u81ea\u52a8\u5237\u65b0\u6700\u65b0\u72b6\u6001', response.url)

    #

    def _failure_reason(self, body_text: str) -> str:
        if '30\u5206\u949f' in body_text:
            return '30 \u5206\u949f\u5185\u4e0d\u80fd\u91cd\u590d\u9884\u7ea6'
        if '\u5df2\u88ab\u9884\u7ea6' in body_text or '\u5df2\u88ab\u5360' in body_text:
            return '\u8be5\u5ea7\u4f4d\u5df2\u88ab\u4ed6\u4eba\u9884\u7ea6'
        if any(token in body_text for token in ALREADY_BOOKED_TOKENS):
            return '\u60a8\u5df2\u6709\u5176\u4ed6\u5ea7\u4f4d\u9884\u7ea6'
        if '\u4e0d\u5728\u9884\u7ea6\u65f6\u95f4' in body_text or '\u672a\u5f00\u653e' in body_text:
            return '\u5f53\u524d\u4e0d\u5728\u9884\u7ea6\u5f00\u653e\u65f6\u95f4'
        if '\u7ef4\u62a4' in body_text:
            return '\u7cfb\u7edf\u7ef4\u62a4\u4e2d'
        return '\u9884\u7ea6\u5931\u8d25'
