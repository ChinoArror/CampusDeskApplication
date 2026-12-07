from __future__ import annotations

import os

from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urljoin, urlparse

from auth import ServerError
from auth.constant import CAMPUS_CARD_LOGIN_URL, MOBILE_BROWSER_UA
from auth.new_login import NewLogin
from .common_session import CommonLoginSession
from ..utils import cfg

if TYPE_CHECKING:
    from ..utils.session_persistence import SiteSnapshot


class CampusCardSession(CommonLoginSession):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    site_key = "campus_card"
    site_name = '\u6821\u56ed\u5361'
    supports_webvpn = False
    use_webvpn_when_off_campus = False
    user_agent = MOBILE_BROWSER_UA

    TOKEN_URL = "https://ncard.xjtu.edu.cn/berserker-auth/oauth/token"
    USER_URL = "https://ncard.xjtu.edu.cn/berserker-base/user?synAccessSource=h5"
    # Public OAuth application identity from the existing desktop adapter; not a user credential.
    TOKEN_BASIC_AUTH = os.environ.get("CAMPUS_DESK_CARD_CLIENT_AUTH", "Basic bW9iaWxlX3NlcnZpY2VfcGxhdGZvcm06bW9iaWxlX3NlcnZpY2VfcGxhdGZvcm1fc2VjcmV0")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.access_token = ""
        self.card_account = ""
        self.user_name = ""
        self.student_no = ""
        self._pending_card_urls = []
        self.headers["synAccessSource"] = "h5"

    def clear_site_state(self) -> None:
        super().clear_site_state()
        self.access_token = ""
        self.card_account = ""
        self.user_name = ""
        self.student_no = ""
        self._pending_card_urls = []
        self.headers["synAccessSource"] = "h5"

    def restore_site_snapshot(self, snapshot: SiteSnapshot) -> None:
        super().restore_site_snapshot(snapshot)
        auth_header = str(self.headers.get("Synjones-Auth", ""))
        scheme, separator, token = auth_header.partition(" ")
        self.access_token = token.strip() if separator and scheme.lower() == "bearer" else ""
        self.card_account = ""
        self.user_name = ""
        self.student_no = ""
        self._pending_card_urls = []
        self.headers["synAccessSource"] = "h5"

    def _store_token(self) -> None:
        self.headers["Synjones-Auth"] = f"bearer {self.access_token}"
        self.headers["synAccessSource"] = "h5"

    def _load_user_profile(self) -> None:
        response = self.get(
            self.USER_URL,
            timeout=15,
            _skip_auth_check=True,
        )
        if not response.ok:
            raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u8bf7\u6c42\u5931\u8d25')
        try:
            payload = response.json()
        except ValueError as exc:
            raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e') from exc
        if not isinstance(payload, dict):
            raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u8fd4\u56de\u7684\u6570\u636e\u683c\u5f0f\u9519\u8bef')
        if "code" in payload and str(payload["code"]) != "200":
            raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u67e5\u8be2\u5931\u8d25')

        data = payload.get("data")
        if not isinstance(data, dict):
            raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u8fd4\u56de\u7684\u6570\u636e\u683c\u5f0f\u9519\u8bef')

        values: dict[str, str] = {}
        for field in ("name", "sno", "cardAccount"):
            value = data.get(field)
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u7f3a\u5c11\u5fc5\u8981\u5b57\u6bb5')
            text = str(value).strip()
            if not text:
                raise ServerError(1, '\u6821\u56ed\u5361\u7528\u6237\u8d44\u6599\u7f3a\u5c11\u5fc5\u8981\u5b57\u6bb5')
            values[field] = text

        self.user_name = values["name"]
        self.student_no = values["sno"]
        self.card_account = values["cardAccount"]

    def _login(self, username: str, password: str, **kwargs: object) -> None:
        self.perform_cas_login(
            username,
            password,
            kwargs=kwargs,
            password_login_factory=self._password_login,
            qrcode_login_factory=None,
            allow_qrcode_login=False,
        )
        if not self._complete_login():
            raise ServerError(102, '\u6821\u56ed\u5361 SSO \u672a\u62ff\u5230 ticket\uff0c\u9700\u8981\u91cd\u65b0\u767b\u5f55')
        self.reset_timeout()
        self.has_login = True

    _re_login = _login

    def _password_login(self):
        login = NewLogin(CAMPUS_CARD_LOGIN_URL, session=self, visitor_id=str(cfg.loginId.value))
        # All successful password/MFA/account-choice paths call this hook.
        login.postLogin = self._remember_login_response
        return login

    def _remember_login_response(self, response) -> None:
        for hop in [*getattr(response, "history", []), response]:
            address = str(getattr(hop, "url", ""))
            location = getattr(hop, "headers", {}).get("Location", "")
            for candidate in (address, urljoin(address, location) if location else ""):
                if candidate and candidate not in self._pending_card_urls:
                    self._pending_card_urls.append(candidate)

    def _consume_login_response(self) -> bool:
        candidates, self._pending_card_urls = self._pending_card_urls, []
        return any(self._try_ticket(candidate) for candidate in candidates)

    def _complete_login(self) -> bool:
        if self._consume_login_response():
            return True
        for _attempt in range(2):
            response = self.get(CAMPUS_CARD_LOGIN_URL, allow_redirects=True, timeout=20, _skip_auth_check=True)
            self._remember_login_response(response)
            if self._consume_login_response():
                return True
        return False

    def _try_ticket(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "ncard.xjtu.edu.cn":
            return False
        query = parse_qs(parsed.query)
        fragment = parse_qs(parsed.fragment.partition("?")[2] or parsed.fragment)
        ticket = query.get("ticket", fragment.get("ticket", [""]))[0]
        if not ticket:
            return False
        token_response = self.post(
            self.TOKEN_URL,
            headers={"Authorization": self.TOKEN_BASIC_AUTH},
            data={
                "username": ticket,
                "password": ticket,
                "grant_type": "password",
                "scope": "all",
                "loginFrom": "h5",
                "logintype": "sso",
                "device_token": "h5",
                "synAccessSource": "h5",
            },
            timeout=20,
            _skip_auth_check=True,
        )
        try:
            token = token_response.json().get("access_token")
        except ValueError:
            return False
        if not token:
            return False
        self.access_token = token
        self._store_token()
        self._load_user_profile()
        return True

    def is_auth_failure_response(self, response) -> bool:
        if super().is_auth_failure_response(response):
            return True
        try:
            payload = response.json()
        except ValueError:
            return False
        if not isinstance(payload, dict):
            return False
        message = str(payload.get("message") or "")
        return str(payload.get("code")) == "401" or '\u5176\u4ed6\u8bbe\u5907' in message or '\u672a\u767b\u5f55' in message

    def validate_login(self) -> bool:
        if not self.access_token:
            return False
        response = self.get(
            "https://ncard.xjtu.edu.cn/berserker-app/ykt/tsm/queryCard?synAccessSource=h5",
            timeout=10,
            _skip_auth_check=True,
        )
        if not response.ok or self.is_auth_failure_response(response):
            return False
        try:
            payload = response.json()
        except ValueError:
            return False
        if not isinstance(payload, dict) or str(payload.get("code")) != "200":
            return False
        if not all((self.user_name, self.student_no, self.card_account)):
            try:
                self._load_user_profile()
            except ServerError:
                return False
        return True
