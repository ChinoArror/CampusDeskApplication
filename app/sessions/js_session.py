from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from auth import ServerError
from auth.new_login import NewLogin
from app.sessions.common_session import CommonLoginSession
from ..utils import cfg


class JsSession(CommonLoginSession):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    site_key = "js"
    site_name = '\u6559\u5b66\u670d\u52a1\u5e73\u53f0'
    supports_webvpn = False
    use_webvpn_when_off_campus = False

    JS_CAS_URL = "https://login.xjtu.edu.cn/cas/login?service=https://js.xjtu.edu.cn/"
    JS_TOKEN_URL = "https://js.xjtu.edu.cn/server/cas/loginCas"

    def _login(self, username: str, password: str, **kwargs: object) -> None:
        #
        self.perform_cas_login(
            username,
            password,
            kwargs=kwargs,
            password_login_factory=lambda: NewLogin(
                self.JS_CAS_URL, session=self, visitor_id=str(cfg.loginId.value)
            ),
            #
            qrcode_login_factory=None,
            allow_qrcode_login=False,
        )

        #
        r = self.get(self.JS_CAS_URL, allow_redirects=True, _skip_auth_check=True)
        parsed = urlparse(r.url)
        ticket = parse_qs(parsed.query).get("ticket", [None])[0]
        if ticket is None:
            raise ServerError(500, '\u672a\u80fd\u83b7\u53d6 CAS ticket')

        #
        resp = self.post(
            self.JS_TOKEN_URL,
            json={"ticket": ticket, "serviceUrl": "https://js.xjtu.edu.cn/"},
            headers={
                "Content-Type": "application/json;charset=UTF-8",
                "X-System": "WEB",
                "Origin": "https://js.xjtu.edu.cn",
            },
            _skip_auth_check=True,
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 200:
            raise ServerError(500, 'TOKEN-AUTH \u4ea4\u6362\u5931\u8d25')

        #
        self.headers["TOKEN-AUTH"] = data["data"]["tokenValue"]
        self.reset_timeout()
        self.has_login = True

    _re_login = _login

    def validate_login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            r = self.post(
                "https://js.xjtu.edu.cn/server/onlineSchedule/dataList",
                json={
                    "jasmc": "",
                    "kcm": "",
                    "checkDate": "",
                    "xnxqdm": "",
                    "skzc": "",
                },
                headers={
                    "Content-Type": "application/json;charset=UTF-8",
                    "X-System": "WEB",
                },
                timeout=10,
                _skip_auth_check=True,
            )
            if r.status_code != 200:
                return False
            body = r.json()
            return body.get("code") == 0 or body.get("code") == 400
        except Exception:
            return False

    def get_schedule_lessons(self, xnxqdm: str = None, total_weeks: int = 20) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if xnxqdm is None:
            import datetime
            now = datetime.date.today()
            y = now.year
            m = now.month
            if m < 2:
                xnxqdm = f"{y-1}-{y}-1"
            elif m < 9:
                xnxqdm = f"{y-1}-{y}-2"
            else:
                xnxqdm = f"{y}-{y+1}-1"

        lesson_map: dict[tuple, dict] = {}

        for week in range(1, total_weeks + 1):
            body = self._post_raw(
                "/server/onlineSchedule/dataList",
                {
                    "jasmc": "",
                    "kcm": "",
                    "checkDate": "",
                    "xnxqdm": xnxqdm,
                    "skzc": str(week),
                },
            )
            if body.get("code") != 0:
                continue

            days = body.get("data", {}).get("dataList", [])
            for di, day_entry in enumerate(days):
                day = di + 1
                for ci in day_entry.get("classInfo", []):
                    cd = ci.get("classData")
                    if cd is None:
                        continue
                    jc = ci["classJc"]
                    key = (cd["kcm"], cd.get("xm", ""), cd.get("jasmc", ""), day)
                    if key not in lesson_map:
                        lesson_map[key] = {"start": jc, "end": jc, "weeks": set()}
                    else:
                        cur = lesson_map[key]
                        cur["start"] = min(cur["start"], jc)
                        cur["end"] = max(cur["end"], jc)
                    lesson_map[key]["weeks"].add(week)

        lessons = []
        for (name, teacher, location, day), info in lesson_map.items():
            skzc = ["0"] * total_weeks
            for w in info["weeks"]:
                skzc[w - 1] = "1"
            lessons.append({
                "KCM": name,
                "SKJS": teacher,
                "JASMC": location,
                "SKXQ": str(day),
                "KSJC": str(info["start"]),
                "JSJC": str(info["end"]),
                "SKZC": "".join(skzc),
                "XNXQDM": xnxqdm,
            })
        return lessons

    def _post_raw(self, path: str, json_data: dict = None) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        url = f"https://js.xjtu.edu.cn{path}"
        r = self.post(
            url,
            json=json_data or {},
            headers={
                "Content-Type": "application/json;charset=UTF-8",
                "X-System": "WEB",
            },
            _skip_auth_check=True,
        )
        r.raise_for_status()
        body = r.json()
        if not isinstance(body, dict):
            raise ValueError(f"js API \u8fd4\u56de\u975e dict \u5185\u5bb9: {body!r}")
        return body
