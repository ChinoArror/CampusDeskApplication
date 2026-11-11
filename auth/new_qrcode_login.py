from __future__ import annotations

import enum
import json
import re
import time
from dataclasses import dataclass
from typing import Optional, Union

import requests

from .new_login import LoginState, NewLogin, NewWebVPNLogin
from .util import ServerError


def extract_global_config_bool(html_content: str, key: str, default: bool = False) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    match = re.search(r'globalConfig\s*=\s*eval\(\'\(\'\s*\+\s*"(.*?)"\s*\+\s*\'\)\'\s*\);',
                      html_content, re.DOTALL)
    if not match:
        return default

    json_text = match.group(1).encode("utf-8").decode("unicode_escape")
    try:
        config = json.loads(json_text)
    except ValueError:
        return default
    if not isinstance(config, dict):
        return default

    value = config.get(key)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() == "true"
    return default


class QRCodeLoginStatus(enum.Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    WAITING = "waiting"
    SCANNED = "scanned"
    AUTHORIZED = "authorized"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    ERROR = "error"


@dataclass(frozen=True)
class QRCodeCometResult:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    status: QRCodeLoginStatus
    message: str
    user_id: str = ""
    state_key: str = ""


class QRCodeLoginMixin:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    QRCODE_URL = "https://login.xjtu.edu.cn/cas/qr/qrcode"
    COMET_URL = "https://login.xjtu.edu.cn/cas/qr/comet"

    def __init__(self, *args: object, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(*args, **kwargs)
        self._init_qrcode_login()

    def _init_qrcode_login(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._qr_user_id: str | None = None
        self._qr_state_key: str | None = None
        self.mfa_qrcode_login_enabled = extract_global_config_bool(
            self.initial_login_page_html,
            "mfaQrCodeLoginEnabled",
            default=False,
        )

    def get_qrcode_image(self) -> bytes:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._get(
            self.QRCODE_URL,
            params={"r": str(int(time.time() * 1000))},
            headers={"Referer": self.post_url},
        )
        response.raise_for_status()
        return response.content

    def poll_qrcode_status(self) -> QRCodeCometResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._post(
            self.COMET_URL,
            headers={"Referer": self.post_url},
            timeout=1,
        )
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError as exc:
            raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u4e8c\u7ef4\u7801\u72b6\u6001\u3002') from exc

        if not isinstance(result, dict):
            return QRCodeCometResult(QRCodeLoginStatus.ERROR, '\u4e8c\u7ef4\u7801\u72b6\u6001\u683c\u5f0f\u5f02\u5e38\u3002')

        code = result.get("code")
        if code in (1, "1"):
            return QRCodeCometResult(QRCodeLoginStatus.EXPIRED, '\u4e8c\u7ef4\u7801\u5df2\u8fc7\u671f\uff0c\u8bf7\u5237\u65b0\u3002')
        if code not in (0, "0"):
            message = str(result.get("message") or '\u4e8c\u7ef4\u7801\u72b6\u6001\u5f02\u5e38\uff0c\u8bf7\u5237\u65b0\u3002')
            return QRCodeCometResult(QRCodeLoginStatus.ERROR, message)

        data = result.get("data")
        if not isinstance(data, dict):
            return QRCodeCometResult(QRCodeLoginStatus.ERROR, '\u4e8c\u7ef4\u7801\u72b6\u6001\u7f3a\u5c11\u6570\u636e\u3002')

        state_key = str(data.get("stateKey") or "")
        qr_code = data.get("qrCode")
        if not isinstance(qr_code, dict):
            return QRCodeCometResult(QRCodeLoginStatus.ERROR, '\u4e8c\u7ef4\u7801\u72b6\u6001\u7f3a\u5c11\u626b\u7801\u4fe1\u606f\u3002')

        status = str(qr_code.get("status") or "")
        if status == "1":
            return QRCodeCometResult(QRCodeLoginStatus.WAITING, '\u8bf7\u4f7f\u7528\u79fb\u52a8\u4ea4\u901a\u5927\u5b66 App \u626b\u7801\u767b\u5f55\u3002')
        if status == "2":
            return QRCodeCometResult(QRCodeLoginStatus.SCANNED, '\u5df2\u626b\u7801\uff0c\u8bf7\u5728\u624b\u673a\u4e0a\u786e\u8ba4\u767b\u5f55\u3002')
        if status == "3":
            user_id = str(qr_code.get("userId") or "")
            if not user_id or not state_key:
                return QRCodeCometResult(QRCodeLoginStatus.ERROR, '\u670d\u52a1\u5668\u9519\u8bef\uff1a\u626b\u7801\u786e\u8ba4\u7ed3\u679c\u7f3a\u5c11\u767b\u5f55\u51ed\u636e\u3002')
            return QRCodeCometResult(QRCodeLoginStatus.AUTHORIZED, '\u626b\u7801\u786e\u8ba4\u6210\u529f\uff0c\u6b63\u5728\u767b\u5f55\u3002', user_id, state_key)
        if status == "4":
            return QRCodeCometResult(QRCodeLoginStatus.CANCELLED, '\u5df2\u5728\u624b\u673a\u4e0a\u53d6\u6d88\u767b\u5f55\uff0c\u8bf7\u5237\u65b0\u4e8c\u7ef4\u7801\u3002')
        return QRCodeCometResult(QRCodeLoginStatus.ERROR, '\u672a\u77e5\u4e8c\u7ef4\u7801\u72b6\u6001\uff0c\u8bf7\u5237\u65b0\u3002')

    def login_qrcode(
            self,
            user_id: str | None = None,
            state_key: str | None = None,
            account_type: NewLogin.AccountType = NewLogin.POSTGRADUATE,
            trust_agent: bool = True) -> tuple[LoginState, Union[NewLogin.MFAContext, object, None]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._already_authenticated_response is not None:
            authenticated_response = self._already_authenticated_response
            self._already_authenticated_response = None
            self.has_login = True
            self.postLogin(authenticated_response)
            return LoginState.SUCCESS, self.session

        if self._choose_account_response:
            return self._finish_account_choice(account_type, trust_agent=trust_agent)

        if self._safety_verify_response is not None:
            if not self._safety_verify_mfa_requested:
                return self._require_safety_verify_mfa(self._safety_verify_response)
            return self._finish_safety_verify()

        if self.has_login:
            raise RuntimeError('\u5df2\u7ecf\u767b\u5f55\uff0c\u4e0d\u80fd\u91cd\u590d\u767b\u5f55\u3002\u8bf7\u91cd\u65b0\u521b\u5efa NewQRCodeLogin \u5bf9\u8c61\u4ee5\u767b\u5f55\u5176\u4ed6\u8d26\u53f7\u3002')

        if user_id is not None and state_key is not None:
            self._qr_user_id = user_id
            self._qr_state_key = state_key
        elif self._qr_user_id is None or self._qr_state_key is None:
            raise ValueError('\u9996\u6b21\u8c03\u7528 login_qrcode \u65f6\u5fc5\u987b\u63d0\u4f9b user_id \u548c state_key\u3002')

        if self.execution_input is None:
            raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u7684\u767b\u5f55\u9875\u7f3a\u5c11 execution \u5b57\u6bb5\u3002')

        if self.mfa_enabled and self.mfa_qrcode_login_enabled and (
                self.mfa_context is None or not self.mfa_context.required):
            response = self._post(
                "https://login.xjtu.edu.cn/cas/mfa/detect",
                data={
                    "username": self._qr_user_id,
                    "password": self._qr_state_key,
                    "fpVisitorId": self.fp_visitor_id,
                    "loginType": "qrCodeLogin",
                },
                headers={"Referer": self.post_url},
            )
            try:
                data = response.json()
            except ValueError as exc:
                raise ServerError(500, '\u670d\u52a1\u5668\u5728\u4e8c\u7ef4\u7801 MFA \u9a8c\u8bc1\u65f6\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u4fe1\u606f') from exc
            if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
                raise ServerError(500, '\u670d\u52a1\u5668\u5728\u4e8c\u7ef4\u7801 MFA \u9a8c\u8bc1\u65f6\u8fd4\u56de\u4e86\u65e0\u6cd5\u8bc6\u522b\u7684\u4fe1\u606f')

            result_data = data["data"]
            state = str(result_data.get("state") or "")
            need = result_data.get("need") is True
            self.mfa_context = self.MFAContext(
                self,
                state,
                required=need,
                flow=self.MFAFlow.MFA_DETECT,
            )
            if need:
                return LoginState.REQUIRE_MFA, self.mfa_context

        mfa_state = self.mfa_context.state if self.mfa_context else ""
        if self.mfa_context is not None and self.mfa_context.required:
            current_trust_agent = "true" if trust_agent else "false"
        else:
            current_trust_agent = ""

        login_response = self._post(
            self.post_url,
            data={
                "username": self._qr_user_id,
                "password": self._qr_state_key,
                "currentMenu": "3",
                "mfaState": mfa_state,
                "execution": self.execution_input,
                "_eventId": "submitQrCodeKey",
                "geolocation": "",
                "fpVisitorId": self.fp_visitor_id,
                "trustAgent": current_trust_agent,
            },
            allow_redirects=True,
        )
        return self._process_login_response(login_response)


class NewQRCodeLogin(QRCodeLoginMixin, NewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, login_url: str, session: requests.Session | None = None,
                 visitor_id: str | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(login_url, session=session, visitor_id=visitor_id)


class NewWebVPNQRCodeLogin(QRCodeLoginMixin, NewWebVPNLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, login_url: str, session: requests.Session | None = None,
                 visitor_id: str | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(login_url, session=session, visitor_id=visitor_id)


NewQRCodeWebVPNLogin = NewWebVPNQRCodeLogin
