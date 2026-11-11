from auth import ServerError
from jwapp.util import JwappUtil


class Score:
    def __init__(self, session):
        self.session = session
        self._termNo = None
        self._util = JwappUtil(session)

    def grade(self, term: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term is None:
            term = '*'
        response = self._post("http://jwapp.xjtu.edu.cn/api/biz/v410/score/termScore",
                              json={"termCode": term})
        result = response.json()
        if result["code"] != 200:
            raise ServerError(result["code"], result["msg"])
        for one_term in result["data"]["termScoreList"]:
            for one_score in one_term["scoreList"]:
                try:
                    one_score["score"] = float(one_score["score"])
                except ValueError:
                    pass
                one_score["coursePoint"] = float(one_score["coursePoint"])
        return result["data"]["termScoreList"]

    def detail(self, id_: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._post("http://jwapp.xjtu.edu.cn/api/biz/v410/score/scoreDetail",
                              json={"id": id_})
        result = response.json()
        if result["code"] != 200:
            raise ServerError(result["code"], result["msg"])
        result = result["data"]
        result["gpa"] = float(result["gpa"])
        result["coursePoint"] = float(result["coursePoint"])
        result["score"] = float(result["score"])
        for one in result["itemList"]:
            one["itemPercent"] = float(one["itemPercent"].strip('%')) / 100
            one["itemScore"] = float(one["itemScore"])
        return result

    def rank(self, id_: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self._post("http://jwapp.xjtu.edu.cn/api/biz/v410/score/scoreAnalyze",
                              json={"id": id_})
        result = response.json()
        if result["code"] != 200:
            raise ServerError(result["code"], result["msg"])
        return result["data"]

    def _get(self, url, **kwargs):
        response = self.session.get(url, **kwargs)
        response.raise_for_status()
        return response

    def _post(self, url, **kwargs):
        response = self.session.post(url, **kwargs)
        response.raise_for_status()
        return response
