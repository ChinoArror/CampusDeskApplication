from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from auth.new_login import NewLogin


class MFAActionType(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    SEND_CODE = "send_code"
    #
    VERIFY_CODE = "verify_code"
    #
    CANCEL = "cancel"


@dataclass(frozen=True)
class MFARequest:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    account_uuid: str
    #
    account_name: str
    #
    site_key: str
    #
    site_name: str
    #
    phone_number: str


@dataclass(frozen=True)
class MFAAction:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    type: MFAActionType
    #
    code: str = ""
    #
    trust_agent: bool = True


class MFACancelledError(Exception):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class MFAUnavailableError(Exception):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class MFAProvider(Protocol):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def handle(self, context: NewLogin.MFAContext, request: MFARequest) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    def report_send_result(self, request: MFARequest, success: bool, message: str = "") -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
