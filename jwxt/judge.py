import json

from requests import Session
from collections import namedtuple
from typing import List, Tuple
from dataclasses import dataclass

#
#
Questionnaire = namedtuple("Questionnaire", ["BPJS", "BPR", "DBRS", "JSSJ", "JXBID", "KCH", "KCM",
                                             "KSSJ", "PCDM", "PGLXDM", "PGNR", "WJDM", "WJMC", "XNXQDM"])


#
#
#
#
#
#
#
#
#
#
#
#
#
#


@dataclass
class QuestionnaireData:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    WJDM: str
    #
    CPR: str
    #
    BPR: str
    #
    PGNR: str
    #
    ZBDM: str
    #
    PCDM: str
    #
    TXDM: str
    #
    JXBID: str
    #
    DA: str
    #
    ZBMC: str
    #
    DADM: str
    #
    ZGDA: str = ""
    #
    SFBT: str = "1"
    #
    DAXH: str = "1"
    #
    FZ: str = None

    def getMaxScore(self) -> int:
        if self.TXDM != "03":
            raise ValueError('\u6b64\u9898\u76ee\u4e0d\u662f\u5206\u503c\u9898')
        if self.FZ is None:
            raise ValueError('\u6b64\u9898\u76ee\u7684\u5206\u503c\u4fe1\u606f\u4e0d\u53ef\u7528')
        return int(self.FZ)

    def setScore(self, score: int):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.TXDM != "03":
            raise ValueError('\u6b64\u9898\u76ee\u4e0d\u662f\u5206\u503c\u9898')
        if self.FZ is None:
            raise ValueError('\u6b64\u9898\u76ee\u7684\u5206\u503c\u4fe1\u606f\u4e0d\u53ef\u7528')
        max_score = int(self.FZ)
        if score < 0 or score > max_score:
            raise ValueError(f"\u5206\u503c\u5fc5\u987b\u5728 0 \u5230 {max_score} \u4e4b\u95f4")
        self.DA = str(score)

    def setOption(self, option, score="1"):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.TXDM != "01":
            raise ValueError('\u6b64\u9898\u76ee\u4e0d\u662f\u5ba2\u89c2\u9898')
        if self.ZBDM not in option:
            raise ValueError('\u65e0\u6cd5\u5728\u8f93\u5165\u7684\u7b54\u6848\u9009\u9879\u4e2d\u627e\u5230\u6b64\u9898\u76ee')
        options = option[self.ZBDM]
        if len(options) == 0:
            raise ValueError('\u6b64\u9898\u76ee\u6ca1\u6709\u53ef\u9009\u7684\u9009\u9879')
        for one_option in options:
            if one_option.DAPX == score:
                self.DA = one_option.DA
                return
        #
        score = float(score)
        min_diff = 100
        for one_option in options:
            diff = abs(float(one_option.DAPX) - score)
            if diff < min_diff:
                min_diff = diff
                self.DA = one_option.DA

    def getOptionMaxScore(self, options) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.TXDM != "01":
            raise ValueError('\u6b64\u9898\u76ee\u4e0d\u662f\u5ba2\u89c2\u9898')
        if self.ZBDM not in options:
            raise ValueError('\u65e0\u6cd5\u5728\u8f93\u5165\u7684\u7b54\u6848\u9009\u9879\u4e2d\u627e\u5230\u6b64\u9898\u76ee')
        options = options[self.ZBDM]
        if len(options) == 0:
            raise ValueError('\u6b64\u9898\u76ee\u6ca1\u6709\u53ef\u9009\u7684\u9009\u9879')
        max_score = 0
        for one_option in options:
            score = int(one_option.DAPX)
            if score > max_score:
                max_score = score
        return str(max_score)

    def getOptionMinScore(self, options) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.TXDM != "01":
            raise ValueError('\u6b64\u9898\u76ee\u4e0d\u662f\u5ba2\u89c2\u9898')
        if self.ZBDM not in options:
            raise ValueError('\u65e0\u6cd5\u5728\u8f93\u5165\u7684\u7b54\u6848\u9009\u9879\u4e2d\u627e\u5230\u6b64\u9898\u76ee')
        options = options[self.ZBDM]
        if len(options) == 0:
            raise ValueError('\u6b64\u9898\u76ee\u6ca1\u6709\u53ef\u9009\u7684\u9009\u9879')
        min_score = 100
        for one_option in options:
            score = int(one_option.DAPX)
            if score < min_score:
                min_score = score
        return str(min_score)

    def setSubjectiveOption(self, data: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.TXDM != "02":
            raise ValueError('\u6b64\u9898\u76ee\u4e0d\u662f\u4e3b\u89c2\u9898')
        self.DA = ""
        self.ZGDA = data

    def json(self):
        return {
            "WJDM": self.WJDM,
            "CPR": self.CPR,
            "BPR": self.BPR,
            "PGNR": self.PGNR,
            "ZBDM": self.ZBDM,
            "PCDM": self.PCDM,
            "TXDM": self.TXDM,
            "JXBID": self.JXBID,
            "DA": self.DA,
            "ZBMC": self.ZBMC,
            "DADM": self.DADM,
            "ZGDA": self.ZGDA,
            "SFBT": self.SFBT,
            "DAXH": self.DAXH,
            "FZ": self.FZ,
            "SFXYTJFJXX": "",
            "FJXXSFBT": "",
            "FJXX": ""
        }


@dataclass
class QuestionnaireOptionData:
    #
    ZBDM: str
    #
    ZBMC: str
    #
    DADM: str
    #
    DA: str
    #
    TXDM: str
    #
    DAPX: str
    #
    FZ: str


class AutoJudge:
    #
    #

    def __init__(self, session: Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

        #
        self._termString = None

    def getCurrentTerm(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/modules/xspj/cxxtcs.do",
                                     headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"},
                                     data={
                                         "setting": '[{"name":"CSDM","value":"PJGLPJSJ","builder":"equal","linkOpt":"AND'
                                                    '"},{"name":"ZCSDM","value":"PJXNXQ","builder":"m_value_equal","linkOpt":"AND"}]'})
        data = response.json()
        return data["datas"]["cxxtcs"]["rows"][0]["CSZA"]

    def midTermQuestionnaires(self, timestamp: str = None, finished=False) -> List[Questionnaire]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if timestamp is None:
            if self._termString is None:
                self._termString = self.getCurrentTerm()
            timestamp = self._termString

        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/modules/xspj/cxdwpj.do",
                                     data={"PGLXDM": "05",  #
                                           #
                                           "SFPG": 1 if finished else 0,
                                           "SFKF": 1,
                                           "SFFB": 1,
                                           "XNXQDM": timestamp
                                           },
                                     headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
        result = response.json()
        data = result["datas"]["cxdwpj"]["rows"]
        result_questionnaires = [Questionnaire(one["BPJS"], one["BPR"], one["DBRS"], one["JSSJ"], one["JXBID"],
                                               one["KCH"], one["KCM"], one["KSSJ"], one["PCDM"], one["PGLXDM"],
                                               one["PGNR"], one["WJDM"], one["WJMC"], one["XNXQDM"]) for one in data]
        return result_questionnaires

    def endTermQuestionnaires(self, timestamp: str = None, finished=False) -> List[Questionnaire]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if timestamp is None:
            if self._termString is None:
                self._termString = self.getCurrentTerm()
            timestamp = self._termString

        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/modules/xspj/cxdwpj.do",
                                     data={"PGLXDM": "01",  #
                                           #
                                           "SFPG": 1 if finished else 0,
                                           "SFKF": 1,
                                           "SFFB": 1,
                                           "XNXQDM": timestamp
                                           },
                                     headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
        result = response.json()
        data = result["datas"]["cxdwpj"]["rows"]
        result_questionnaires = [Questionnaire(one["BPJS"], one["BPR"], one["DBRS"], one["JSSJ"], one["JXBID"],
                                               one["KCH"], one["KCM"], one["KSSJ"], one["PCDM"], one["PGLXDM"],
                                               one["PGNR"], one["WJDM"], one["WJMC"], one["XNXQDM"]) for one in data]
        return result_questionnaires

    def allQuestionnaires(self, timestamp: str = None) -> List[Questionnaire]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        finished = self.finishedQuestionnaires(timestamp)
        unfinished = self.unfinishedQuestionnaires(timestamp)
        finished.extend(unfinished)
        return finished

    def finishedQuestionnaires(self, timestamp: str = None) -> List[Questionnaire]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        midTerm = self.midTermQuestionnaires(timestamp, True)
        endTerm = self.endTermQuestionnaires(timestamp, True)
        midTerm.extend(endTerm)
        return midTerm

    def unfinishedQuestionnaires(self, timestamp: str = None) -> List[Questionnaire]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        midTerm = self.midTermQuestionnaires(timestamp, False)
        endTerm = self.endTermQuestionnaires(timestamp, False)
        midTerm.extend(endTerm)
        return midTerm

    def questionnaireData(self, questionnaire: Questionnaire, username: str) -> List[QuestionnaireData]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/modules/wj/cxwjzb.do",
                                     data={"WJDM": questionnaire.WJDM, "JXBID": questionnaire.JXBID},
                                     headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
        result = response.json()
        data = result["datas"]["cxwjzb"]["rows"]
        questionnaire_data = [
            QuestionnaireData(one["WJDM"], username, questionnaire.BPR, questionnaire.PGNR, one["ZBDM"],
                              questionnaire.PCDM, one["TXDM"], questionnaire.JXBID, "", one["ZBMC"], DADM=one["DADM"], SFBT=one["SFBT"],
                              FZ=one["FZ"]) for
            one in data]

        return questionnaire_data

    def questionnaireOptions(self, questionnaire: Questionnaire, username: str, finished=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/modules/wj/cxxswjzbxq.do",
                                     data={"WJDM": questionnaire.WJDM, "CPR": username,
                                           "PCDM": questionnaire.PCDM, "SFPG": 1 if finished else 0,
                                           "BPR": questionnaire.BPR, "PGNR": questionnaire.PGNR,
                                           "querySetting": json.dumps([
                                               {"name": "BPR", "value": questionnaire.BPR, "linkOpt": "AND",
                                                "builder": "equal"},
                                               {"name": "CPR", "value": username, "linkOpt": "AND", "builder": "equal"},
                                               {"name": "JXBID", "value": questionnaire.JXBID, "linkOpt": "AND",
                                                "builder": "equal"},
                                               {"name": "PGNR", "value": questionnaire.PGNR, "linkOpt": "AND",
                                                "builder": "equal"},
                                               {"name": "WJDM", "value": questionnaire.WJDM, "linkOpt": "AND",
                                                "builder": "equal"},
                                               {"name": "PCDM", "value": questionnaire.PCDM, "linkOpt": "AND",
                                                "builder": "equal"},
                                           ])},
                                     headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
        result = response.json()
        data = result["datas"]["cxxswjzbxq"]["rows"]
        result_json = {}
        for one_data in data:
            one_data_obj = QuestionnaireOptionData(one_data["ZBDM"], one_data["ZBMC"], one_data["DADM"],
                                                   one_data["DAFXDM"], one_data["TXDM"], one_data["DAPX"],
                                                   one_data["FZ"])
            if one_data["ZBDM"] not in result_json:
                result_json[one_data["ZBDM"]] = [one_data_obj]
            else:
                result_json[one_data["ZBDM"]].append(one_data_obj)
        return result_json

    def submitQuestionnaire(self, questionnaire: Questionnaire, data: List[QuestionnaireData]) -> Tuple[bool, str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/WspjwjController/addXsPgysjg.do",
                                     data={"requestParamStr": json.dumps(
                                             {"WJDM": questionnaire.WJDM, "PCDM": questionnaire.PCDM, "PGLY": "1",
                                              "SFTJ": "1",
                                              "WJYSJG": json.dumps([one.json() for one in data])}
                                         )},
                                     headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        data = response.json()
        return data["code"] == '0' and data["datas"].get("code", "-1") == '0', data["datas"]["msg"]

    def editQuestionnaire(self, questionnaire: Questionnaire, username: str) -> Tuple[bool, str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wspjyyapp/WspjwjController/updateCprZt.do",
                                     data={"requestParamStr": json.dumps(
                                         {"WJDM": questionnaire.WJDM, "PCDM": questionnaire.PCDM,
                                          "CPRXX": json.dumps([{
                                              "WJDM": questionnaire.WJDM,
                                              "PCDM": questionnaire.PCDM,
                                              "CPR": username,
                                              "BPR": questionnaire.BPR,
                                              "PGNR": questionnaire.PGNR,
                                              "JXBID": questionnaire.JXBID,
                                              "SFPG": "0",
                                              "ZF": "0.0",
                                              "PJYS": "0"
                                          }])}
                                     )},
                                     headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        data = response.json()
        return data["code"] == '0' and data["datas"].get("code", "-1") == '0', data["datas"]["msg"]
