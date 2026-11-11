"Legacy implementation reference. See SOURCE_GUIDE.md."

from __future__ import annotations

import logging

import requests

from auth import NewLogin
from app.sessions.common_session import CommonLoginSession

_log = logging.getLogger("default")


class VenueSession(CommonLoginSession):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    site_key = "venue"
    site_name = '\u4f53\u80b2\u573a\u9986'
    supports_webvpn = False
    use_webvpn_when_off_campus = False

    OAUTH_URL = (
        "https://org.xjtu.edu.cn/openplatform/oauth/authorize?"
        "responseType=code&scope=user_info&appId=1659&state=1&"
        "redirectUri=http://202.117.17.144:8080/web/cas/oauth2url.html"
    )
    BASE_URL = "http://202.117.17.144:8080"

    def _login(self, username: str, password: str, **kwargs: object) -> None:
        #
        self.perform_cas_login(
            username,
            password,
            kwargs=kwargs,
            password_login_factory=lambda: NewLogin(
                self.OAUTH_URL, session=self,
            ),
            qrcode_login_factory=None,
            allow_qrcode_login=False,
        )

        #
        r = self.get(
            f"{self.BASE_URL}/web/index.html",
            allow_redirects=True,
            timeout=15,
            _skip_auth_check=True,
        )
        r.raise_for_status()

        if "userno" not in r.text or 'value=""' in r.text.split('userno')[1][:50]:
            raise ValueError('\u573a\u9986\u767b\u5f55\u5931\u8d25\uff1auserno \u672a\u83b7\u53d6')

        _log.info("Venue login OK, cookies: %s",
                  requests.utils.dict_from_cookiejar(self.cookies))

    _re_login = _login

    def validate_login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            r = self.get(
                f"{self.BASE_URL}/web/product/productData.html",
                params={"page": "1", "rows": "8",
                        "merccode": "100001", "remark": "defaultProList"},
                headers={"Referer": f"{self.BASE_URL}/web/index.html"},
                timeout=15,
                _skip_auth_check=True,
            )
            if r.status_code != 200:
                return False
            data = r.json()
            return isinstance(data, list) and len(data) > 0
        except Exception:
            return False

    def keep_alive(self, **kwargs) -> dict:
        return {"valid": self.validate_login()}
