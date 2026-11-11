from __future__ import annotations

from app.sessions.common_session import CommonLoginSession
from app.sessions.session_backend import AccessMode
from app.utils import cfg
from auth import GSTE_LOGIN_URL
from auth.new_login import NewLogin, NewWebVPNLogin
from auth.new_qrcode_login import NewQRCodeLogin, NewWebVPNQRCodeLogin


class GSTESession(CommonLoginSession):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    site_key = "gste"
    site_name = '\u7814\u7a76\u751f\u8bc4\u6559\u7cfb\u7edf'
    supports_webvpn = True
    use_webvpn_when_off_campus = True

    def _login(self, username: str, password: str, **kwargs: object) -> None:
        login_class = NewWebVPNLogin if self.access_mode == AccessMode.WEBVPN else NewLogin
        qrcode_login_class = NewWebVPNQRCodeLogin if self.access_mode == AccessMode.WEBVPN else NewQRCodeLogin
        self.perform_cas_login(
            username,
            password,
            kwargs=kwargs,
            password_login_factory=lambda: login_class(GSTE_LOGIN_URL, session=self, visitor_id=str(cfg.loginId.value)),
            qrcode_login_factory=lambda: qrcode_login_class(GSTE_LOGIN_URL, session=self, visitor_id=str(cfg.loginId.value)),
            account_type=NewLogin.POSTGRADUATE,
            allow_qrcode_login=kwargs.get("allow_qrcode_login") is not False,
        )

        self.reset_timeout()
        self.has_login = True

    _re_login = _login

    def validate_login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        url = "http://gste.xjtu.edu.cn/app/sshd4Stu/list.do"

        response = self.get(url, timeout=10, _skip_auth_check=True)
        if not response.ok or self.is_auth_failure_response(response):
            return False

        page = response.text
        return "sshd4Stu" in page or "questionnaire" in page or '\u8bc4\u6559' in page or response.url.startswith(url)
