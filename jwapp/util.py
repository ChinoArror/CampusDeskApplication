from __future__ import annotations

import datetime

from auth import JWAPP_URL, NewLogin, NewWebVPNLogin, ServerError
from auth.new_qrcode_login import QRCodeLoginMixin


class JwappNewLogin(NewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session=None, visitor_id=None):
        super().__init__(JWAPP_URL, session=session, visitor_id=visitor_id)

    def postLogin(self, login_response) -> None:
        try:
            token = login_response.url.split("token=")[1].split('&')[0]
        except IndexError:
            raise ServerError(500, '\u670d\u52a1\u5668\u51fa\u73b0\u5185\u90e8\u9519\u8bef\u3002')
        self.session.headers.update({"Authorization": token})

        return self.session


class JwappNewWebVPNLogin(NewWebVPNLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session: object | None = None, visitor_id: object | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(JWAPP_URL, session=session, visitor_id=visitor_id)

    def postLogin(self, login_response: object) -> object:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            token = login_response.url.split("token=")[1].split('&')[0]
        except IndexError:
            raise ServerError(500, '\u670d\u52a1\u5668\u51fa\u73b0\u5185\u90e8\u9519\u8bef\u3002')
        self.session.headers.update({"Authorization": token})

        return self.session


class JwappNewQRCodeLogin(QRCodeLoginMixin, JwappNewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session: object | None = None, visitor_id: str | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(session=session, visitor_id=visitor_id)


class JwappNewWebVPNQRCodeLogin(QRCodeLoginMixin, JwappNewWebVPNLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session: object | None = None, visitor_id: str | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(session=session, visitor_id=visitor_id)


JwappNewQRCodeWebVPNLogin = JwappNewWebVPNQRCodeLogin


class JwappUtil:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session):
        self.session = session
        self._termNo = None
        self._basisData = None

    def getTimeTableBasis(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._get("https://jwapp.xjtu.edu.cn/api/biz/v410/common/school/time")
        result = response.json()
        if result["code"] != 200:
            raise ServerError(result["code"], result["msg"])
        else:
            self._basisData = result
            return result

    def getBeginOfTerm(self) -> datetime.date:
        if self._basisData is None:
            self.getTimeTableBasis()

        return (datetime.date.today() -
                datetime.timedelta(days=7*(self._basisData["todayWeekNum"]-1)+self._basisData["todayWeekDay"]-1))

    def getCurrentTerm(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        result = self.getTimeTableBasis()
        return result["xnxqdm"]

    def _get(self, url, **kwargs):
        response = self.session.get(url, **kwargs)
        response.raise_for_status()
        return response

    def _post(self, url, **kwargs):
        response = self.session.post(url, **kwargs)
        response.raise_for_status()
        return response
