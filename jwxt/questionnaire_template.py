import json
import os.path
from dataclasses import dataclass
from typing import List
from enum import Enum
from .judge import QuestionnaireData, QuestionnaireOptionData


@dataclass
class QuestionnaireTemplateData:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    name: str
    #
    ZBDM: str = ""
    #
    DAPX: str = "1"
    #
    ZGDA: str = ""
    #
    TXDM: str = "01"

    def json(self):
        return {
            "name": self.name,
            "ZBDM": self.ZBDM,
            "DAPX": self.DAPX,
            "ZGDA": self.ZGDA,
            "TXDM": self.TXDM
        }

    @classmethod
    def from_json(cls, data):
        return cls(**data)


class QuestionnaireTemplate:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    class Type(Enum):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        THEORY = 1
        #
        PHYSICAL = 2
        #
        PROJECT = 3
        #
        EXPERIMENT = 4
        #
        IDEOLOGY = 5
        #
        GENERAL = 6

    class Score(Enum):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        HUNDRED = 1
        #
        EIGHTY = 2
        #
        SIXTY = 3
        #
        FORTY = 4

    __type_map = {Type.THEORY: "theory", Type.PHYSICAL: "physical", Type.PROJECT: "project", Type.EXPERIMENT: "experiment",
                  Type.IDEOLOGY: "ideology", Type.GENERAL: "general"}
    __score_map = {Score.HUNDRED: "100", Score.EIGHTY: "80", Score.SIXTY: "60", Score.FORTY: "40"}

    def __init__(self, name=None, data: List[QuestionnaireTemplateData] = None):
        self.name = name
        self.data = data or []

    def append(self, data: QuestionnaireTemplateData):
        self.data.append(data)

    @classmethod
    def score_to_int(cls, score: Score) -> int:
        return {cls.Score.HUNDRED: 100, cls.Score.EIGHTY: 80, cls.Score.SIXTY: 60, cls.Score.FORTY: 40}[score]

    def json(self):
        return {
            "name": self.name,
            "data": [data.json() for data in self.data]
        }

    @classmethod
    def from_json(cls, data):
        return cls(data["name"], [QuestionnaireTemplateData.from_json(one) for one in data["data"]])

    def complete(self, data: QuestionnaireData, options: List[QuestionnaireOptionData], always_complete=False, default_score=100, default_subjective='\u65e0'):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for one in self.data:
            #
            if one.ZBDM == data.ZBDM:
                if data.TXDM == "01":
                    data.setOption(options, one.DAPX)
                elif data.TXDM == "02":
                    data.setSubjectiveOption(one.ZGDA)
                #
                break
        #
        else:
            for one in self.data:
                if one.name in data.ZBMC:
                    if data.TXDM == "01":
                        data.setOption(options, one.DAPX)
                    elif data.TXDM == "02":
                        data.setSubjectiveOption(one.ZGDA)
                    break
            #
            else:
                if always_complete:
                    if data.TXDM == "01":
                        #
                        data.setOption(options, str(min(6 - default_score / 20, 5)))
                    elif data.TXDM == "03":
                        max_option = data.getMaxScore()
                        data.setScore(int(default_score / 100 * max_option))
                    else:
                        data.setSubjectiveOption(default_subjective)

    @classmethod
    def from_file(cls, type_: Type, score: Score):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with open(os.path.join("jwxt", "templates", f"{cls.__type_map[type_]}-{cls.__score_map[score]}.json"), "r", encoding="utf-8") as f:
            return cls.from_json(json.load(f))








