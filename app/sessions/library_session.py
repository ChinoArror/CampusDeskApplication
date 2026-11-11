from __future__ import annotations

from auth import ServerError
from auth.constant import LIBRARY_LOGIN_URL
from auth.new_login import NewLogin, NewWebVPNLogin
from .common_session import CommonLoginSession
from .session_backend import AccessMode
from ..utils import cfg


def looks_like_seat_page(body: str) -> bool:
    return any(marker in body for marker in ("btn-group", "tab-select", "qseat", '\u5ea7\u4f4d', "scount"))


class LibrarySession(CommonLoginSession):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    site_key = "library"
    site_name = '\u56fe\u4e66\u9986'
    supports_webvpn = True
    use_webvpn_when_off_campus = True

    def _login(self, username: str, password: str, **kwargs: object) -> None:
        login_class = NewWebVPNLogin if self.access_mode == AccessMode.WEBVPN else NewLogin
        self.perform_cas_login(
            username,
            password,
            kwargs=kwargs,
            password_login_factory=lambda: login_class(
                LIBRARY_LOGIN_URL, session=self, visitor_id=str(cfg.loginId.value)
            ),
            qrcode_login_factory=None,
            allow_qrcode_login=False,
        )
        response = self.get(LIBRARY_LOGIN_URL, allow_redirects=True, timeout=20, _skip_auth_check=True)
        if not looks_like_seat_page(response.text):
            raise ServerError(1, '\u56fe\u4e66\u9986\u5ea7\u4f4d\u7cfb\u7edf\u767b\u5f55\u5931\u8d25\uff0c\u8bf7\u786e\u8ba4\u5df2\u8fde\u63a5\u6821\u56ed\u7f51\u6216 WebVPN')
        self.reset_timeout()
        self.has_login = True

    _re_login = _login

    def validate_login(self) -> bool:
        response = self.get(LIBRARY_LOGIN_URL, timeout=10, _skip_auth_check=True)
        if not response.ok or self.is_auth_failure_response(response):
            return False
        return looks_like_seat_page(response.text)
