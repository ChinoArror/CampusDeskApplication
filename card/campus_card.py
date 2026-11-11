from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any, Protocol

import requests

from auth import ServerError


class CampusCardTransport(Protocol):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        ...


@dataclass(frozen=True)
class CardProfile:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    name: str
    student_no: str
    account: str

    def __post_init__(self) -> None:
        for field in ("name", "student_no", "account"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u7f3a\u5c11{field}\u5b57\u6bb5")


@dataclass
class CardInfo:
    name: str
    student_no: str
    account: str
    balance_cents: int
    pending_amount_cents: int
    lost: bool
    frozen: bool
    expire_date: str
    card_type: str

    @property
    def balance(self) -> float:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.balance_cents / 100

    @property
    def pending_amount(self) -> float:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.pending_amount_cents / 100


@dataclass
class CardTransaction:
    time: str
    amount_cents: int
    merchant: str
    balance_cents: int
    type_name: str
    description: str

    @property
    def amount(self) -> float:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.amount_cents / 100

    @property
    def balance(self) -> float:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.balance_cents / 100


class CampusCard:
    BASE = "https://ncard.xjtu.edu.cn"

    def __init__(self, transport: CampusCardTransport, profile: CardProfile):
        if not isinstance(profile, CardProfile):
            raise TypeError("profile must be a CardProfile")
        self.transport = transport
        self.profile = profile

    def get_card_info(self) -> CardInfo:
        operation = '\u67e5\u8be2\u6821\u56ed\u5361'
        response = self.transport.get(
            f"{self.BASE}/berserker-app/ykt/tsm/queryCard?synAccessSource=h5",
            timeout=20,
        )
        payload = _json_object(response, operation)
        _require_success(payload, operation)
        data = _data_object(payload, operation)
        cards = _required_list(data, "card", operation)
        if not cards:
            raise ServerError(1, f"{operation}\u8fd4\u56de\u4e86\u7a7a\u5361\u7247\u6570\u636e")
        card = cards[0]
        if not isinstance(card, dict):
            raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u5361\u7247\u6570\u636e\u683c\u5f0f\u9519\u8bef")

        expire = str(card.get("expdate") or "")
        if len(expire) == 8:
            expire = f"{expire[:4]}-{expire[4:6]}-{expire[6:]}"
        return CardInfo(
            name=self.profile.name,
            student_no=self.profile.student_no,
            account=self.profile.account,
            balance_cents=_integer(card.get("elec_accamt"), '\u4f59\u989d', operation),
            pending_amount_cents=_integer(card.get("unsettle_amount"), '\u672a\u7ed3\u7b97\u91d1\u989d', operation),
            lost=card.get("barflag") == 1,
            frozen=card.get("freezeflag") == 1,
            expire_date=expire,
            card_type=str(card.get("cardname") or ""),
        )

    def get_transactions(
            self,
            time_from: date | None = None,
            time_to: date | None = None,
            page: int = 1,
            page_size: int = 30) -> tuple[int, list[CardTransaction]]:
        operation = '\u67e5\u8be2\u6821\u56ed\u5361\u6d41\u6c34'
        if page <= 0 or page_size <= 0:
            raise ServerError(1, f"{operation}\u7684\u5206\u9875\u53c2\u6570\u5fc5\u987b\u4e3a\u6b63\u6570")
        end = time_to or date.today()
        start = time_from or (end - timedelta(days=90))
        response = self.transport.get(
            f"{self.BASE}/berserker-search/search/personal/turnover",
            params={
                "size": page_size,
                "current": page,
                "timeFrom": start.isoformat(),
                "timeTo": end.isoformat(),
                "synAccessSource": "h5",
            },
            timeout=20,
        )
        payload = _json_object(response, operation)
        _require_success(payload, operation)
        data = _data_object(payload, operation)
        total = _integer(data.get("total"), '\u6d41\u6c34\u603b\u6570', operation)
        if total < 0:
            raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u6d41\u6c34\u603b\u6570\u683c\u5f0f\u9519\u8bef")
        raw_records = _required_list(data, "records", operation)

        records: list[CardTransaction] = []
        for item in raw_records:
            if not isinstance(item, dict):
                raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u6d41\u6c34\u8bb0\u5f55\u683c\u5f0f\u9519\u8bef")
            amount_cents = _integer(item.get("tranamt"), '\u6d41\u6c34\u91d1\u989d', operation)
            type_name = str(item.get("turnoverType") or "")
            icon = str(item.get("icon") or "")
            resume = str(item.get("resume") or "")
            merchant = str(item.get("toMerchant") or resume.split("-", 1)[0])
            records.append(CardTransaction(
                time=str(item.get("jndatetimeStr") or ""),
                amount_cents=_signed_amount_cents(amount_cents, type_name, icon),
                merchant=merchant,
                balance_cents=_integer(item.get("cardBalance"), '\u6d41\u6c34\u4f59\u989d', operation),
                type_name=type_name,
                description=resume,
            ))
        return total, records

    def get_all_transactions(
            self,
            time_from: date | None = None,
            time_to: date | None = None,
            page_size: int = 80) -> tuple[int, list[CardTransaction]]:
        operation = '\u67e5\u8be2\u6821\u56ed\u5361\u6d41\u6c34'
        if page_size <= 0:
            raise ServerError(1, f"{operation}\u7684\u5206\u9875\u53c2\u6570\u5fc5\u987b\u4e3a\u6b63\u6570")

        records: list[CardTransaction] = []
        seen_pages: set[str] = set()
        expected_total: int | None = None
        max_pages = 1

        page = 1
        while page <= max_pages:
            total, batch = self.get_transactions(
                time_from, time_to, page=page, page_size=page_size,
            )
            if expected_total is None:
                expected_total = total
                max_pages = max(1, (total + page_size - 1) // page_size)
            elif total != expected_total:
                raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u603b\u6570\u5728\u5206\u9875\u8fc7\u7a0b\u4e2d\u53d1\u751f\u53d8\u5316")

            if batch:
                page_payload = json.dumps(
                    [asdict(item) for item in batch],
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
                page_signature = hashlib.sha256(page_payload).hexdigest()
                if page_signature in seen_pages:
                    raise ServerError(1, f"{operation}\u8fd4\u56de\u4e86\u91cd\u590d\u5206\u9875\u6570\u636e")
                seen_pages.add(page_signature)
                records.extend(batch)

            if len(records) > expected_total:
                raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u6d41\u6c34\u8bb0\u5f55\u8d85\u8fc7\u603b\u6570")
            if not batch:
                if len(records) == expected_total:
                    return expected_total, records
                raise ServerError(1, f"{operation}\u8fd4\u56de\u4e86\u6b8b\u7f3a\u6d41\u6c34\u6570\u636e")
            if len(records) == expected_total:
                return expected_total, records
            if page == max_pages:
                raise ServerError(1, f"{operation}\u8fd4\u56de\u4e86\u6b8b\u7f3a\u6d41\u6c34\u6570\u636e")
            page += 1


_INCOME_MARKERS = ('\u5145\u503c', '\u5708\u5b58', '\u9000\u6b3e', '\u8865\u52a9', "recharge", "transfer-in", "refund", "subsidy")
_EXPENSE_MARKERS = ('\u6d88\u8d39', '\u652f\u51fa', '\u6263\u6b3e', "consume", "expense", "transfer-out")


def _signed_amount_cents(raw_amount: int, type_name: str, icon: str) -> int:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if raw_amount < 0:
        return raw_amount
    normalized = f"{type_name} {icon}".casefold()
    #
    if any(marker.casefold() in normalized for marker in _INCOME_MARKERS):
        return abs(raw_amount)
    if any(marker.casefold() in normalized for marker in _EXPENSE_MARKERS):
        return -abs(raw_amount)
    return raw_amount


def _json_object(response: requests.Response, operation: str) -> dict[str, Any]:
    if not response.ok:
        raise ServerError(1, f"{operation}\u8bf7\u6c42\u5931\u8d25")
    text = response.text or ""
    if '\u79fb\u52a8\u7aef\u6a21\u5f0f' in text:
        raise ServerError(1, f"{operation}\u8981\u6c42\u4f7f\u7528\u79fb\u52a8\u7aef\u6a21\u5f0f")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ServerError(1, f"{operation}\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e") from exc
    if not isinstance(payload, dict):
        raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u6570\u636e\u683c\u5f0f\u9519\u8bef")
    return payload


def _require_success(payload: dict[str, Any], operation: str) -> None:
    if "code" not in payload or str(payload.get("code")) != "200":
        code = payload.get("code", 1)
        message = payload.get("message") or '\u4e1a\u52a1\u8bf7\u6c42\u5931\u8d25'
        raise ServerError(code, f"{operation}\u5931\u8d25\uff1a{message}")


def _data_object(payload: dict[str, Any], operation: str) -> dict[str, Any]:
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ServerError(1, f"{operation}\u8fd4\u56de\u7684\u6570\u636e\u683c\u5f0f\u9519\u8bef")
    return data


def _required_list(data: dict[str, Any], key: str, operation: str) -> list[Any]:
    values = data.get(key)
    if not isinstance(values, list):
        raise ServerError(1, f"{operation}\u8fd4\u56de\u7684{key}\u683c\u5f0f\u9519\u8bef")
    return values


def _integer(value: Any, field: str, operation: str) -> int:
    if isinstance(value, bool):
        raise ServerError(1, f"{operation}\u8fd4\u56de\u7684{field}\u683c\u5f0f\u9519\u8bef")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        digits = text.removeprefix("-")
        if text and digits.isascii() and digits.isdigit():
            return int(text)
    raise ServerError(1, f"{operation}\u8fd4\u56de\u7684{field}\u683c\u5f0f\u9519\u8bef")
