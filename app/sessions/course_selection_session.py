"""CAS login adapter for the course selection service.

Only the service landing page is known. No enrolment API is called here.
"""

from __future__ import annotations

from urllib.parse import urlparse

from auth.new_login import NewLogin
from auth.new_qrcode_login import NewQRCodeLogin

from .common_session import CommonLoginSession
from ..utils import cfg


COURSE_SELECTION_URL = "https://xkfw.xjtu.edu.cn/xsxkapp/sys/xsxkapp/*default/index.do"


class CourseSelectionSession(CommonLoginSession):
    site_key = "course_selection"
    site_name = '\u9009\u8bfe\u670d\u52a1'
    supports_webvpn = False
    use_webvpn_when_off_campus = False

    def _login(self, username: str, password: str, **kwargs: object) -> None:
        account = kwargs.get("account")
        account_type = NewLogin.UNDERGRADUATE
        if account is not None and getattr(account, "type", None) == getattr(account, "POSTGRADUATE", None):
            account_type = NewLogin.POSTGRADUATE

        self.perform_cas_login(
            username,
            password,
            kwargs=kwargs,
            password_login_factory=lambda: NewLogin(
                COURSE_SELECTION_URL, session=self, visitor_id=str(cfg.loginId.value)
            ),
            qrcode_login_factory=lambda: NewQRCodeLogin(
                COURSE_SELECTION_URL, session=self, visitor_id=str(cfg.loginId.value)
            ),
            account_type=account_type,
            allow_qrcode_login=kwargs.get("allow_qrcode_login") is not False,
        )
        self.reset_timeout()
        self.has_login = True

    _re_login = _login

    def validate_login(self) -> bool:
        """Confirm a service page was reached without assuming any enrolment API."""
        try:
            response = self.get(
                COURSE_SELECTION_URL,
                allow_redirects=True,
                timeout=15,
                _skip_auth_check=True,
            )
        except Exception:
            return False
        parsed = urlparse(response.url)
        return (
            response.ok
            and parsed.scheme == "https"
            and parsed.hostname == "xkfw.xjtu.edu.cn"
            and parsed.path.startswith("/xsxkapp/")
            and not self.is_auth_failure_response(response)
        )
