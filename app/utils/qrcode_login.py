from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from app.utils.mfa import MFACancelledError, MFAUnavailableError
from auth.new_qrcode_login import QRCodeLoginMixin


class QRCodeLoginActionType(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    REFRESH = "refresh"
    CANCEL = "cancel"


@dataclass(frozen=True)
class QRCodeLoginAction:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    type: QRCodeLoginActionType


@dataclass(frozen=True)
class QRCodeLoginRequest:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    account_uuid: str
    account_name: str
    site_key: str
    site_name: str


@dataclass(frozen=True)
class QRCodeLoginResult:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    user_id: str
    state_key: str


class QRCodeLoginError(Exception):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class QRCodeLoginCancelledError(QRCodeLoginError, MFACancelledError):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class QRCodeLoginUnavailableError(QRCodeLoginError, MFAUnavailableError):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class QRCodeLoginProvider(Protocol):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def handle(self, login_util: QRCodeLoginMixin, request: QRCodeLoginRequest) -> QRCodeLoginResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    def submit_action(self, action: QRCodeLoginAction) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
