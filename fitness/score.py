from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from collections.abc import Mapping

import requests

from auth import ServerError


@dataclass
class FitnessYear:
    year_num: str
    name: str
    checked: bool


@dataclass
class FitnessItem:
    key: str
    name: str
    score: str
    grade: str
    style_class: str


@dataclass
class FitnessScore:
    student_num: str
    student_name: str
    total_score: str
    total_grade: str
    report_type: str
    report_status: str
    sex: str
    grade: str
    items: list[FitnessItem] = field(default_factory=list)


ITEM_NAMES = {
    "bmi": '\u8eab\u9ad8\u4f53\u91cd',
    "vc": '\u80ba\u6d3b\u91cf',
    "jump": '\u7acb\u5b9a\u8df3\u8fdc',
    "sit_and_reach": '\u5750\u4f4d\u4f53\u524d\u5c48',
    "pull_and_sit": '\u5f15\u4f53\u5411\u4e0a / \u4ef0\u5367\u8d77\u5750',
    "50m": '50 \u7c73',
    "run": '800 / 1000 \u7c73',
}


class Fitness:
    API_ROOT = "https://tyxylp.xjtu.edu.cn/bdlp_h5_fitness_test/public/index.php/index"

    def __init__(self, session: requests.Session):
        self.session = session

    def _headers(self) -> dict[str, str]:
        referer = getattr(self.session, "referer_url", None) or self.session.headers.get(
            "X-Fitness-Referer",
            "https://tyxylp.xjtu.edu.cn/bdlp_h5_fitness_test/view/h5xajt/#/pages/index/index",
        )
        return {
            "Origin": "https://tyxylp.xjtu.edu.cn",
            "Referer": referer,
            "X-Requested-With": "XMLHttpRequest",
        }

    def get_years(self) -> list[FitnessYear]:
        response = self.session.post(
            f"{self.API_ROOT}/fitness/fitnessYear",
            data={"from": "1"},
            headers=self._headers(),
            timeout=20,
        )
        payload = _json(response)
        if payload.get("status") != 1:
            raise ServerError(1, payload.get("info") or '\u67e5\u8be2\u4f53\u6d4b\u5b66\u5e74\u5931\u8d25')
        today = date.today()
        current = today.year if today.month >= 9 else today.year - 1
        years = []
        data = payload.get("data")
        if data is None:
            data = {}
        if not isinstance(data, Mapping):
            raise ServerError(1, '\u4f53\u6d4b\u5b66\u5e74\u6570\u636e\u4e3a\u7a7a')
        raw_list = data.get("list")
        if raw_list is None:
            raw_list = []
        if not isinstance(raw_list, list):
            raise ServerError(1, '\u4f53\u6d4b\u5b66\u5e74\u5217\u8868\u683c\u5f0f\u9519\u8bef')
        for item in raw_list:
            if not isinstance(item, Mapping):
                raise ServerError(1, '\u4f53\u6d4b\u5b66\u5e74\u9879\u76ee\u683c\u5f0f\u9519\u8bef')
            year_num = str(item.get("year_num") or "")
            try:
                if int(year_num) > current:
                    continue
            except ValueError:
                pass
            years.append(FitnessYear(
                year_num=year_num,
                name=str(item.get("name") or year_num),
                checked=bool(item.get("checked")),
            ))
        return years

    def get_score(self, year_num: str) -> FitnessScore:
        response = self.session.post(
            f"{self.API_ROOT}/Report/getStudentScore",
            data={"year_num": year_num},
            headers=self._headers(),
            timeout=20,
        )
        payload = _json(response)
        if payload.get("status") != 1:
            raise ServerError(1, payload.get("info") or '\u67e5\u8be2\u4f53\u6d4b\u6210\u7ee9\u5931\u8d25')
        data = payload.get("data")
        if not isinstance(data, Mapping):
            raise ServerError(1, '\u4f53\u6d4b\u6210\u7ee9\u6570\u636e\u4e3a\u7a7a')
        items = []
        for key, name in ITEM_NAMES.items():
            score_key = f"{key}_score"
            if key == "bmi" and "bmi_score_new" in data and data["bmi_score_new"] is not None:
                score_key = "bmi_score_new"
            items.append(FitnessItem(
                key=key,
                name=name,
                score=_text(data, score_key),
                grade=_text(data, f"{key}_grade"),
                style_class=_text(data, f"{key}_class"),
            ))
        return FitnessScore(
            student_num=_text(data, "student_num"),
            student_name=_text(data, "student_name"),
            total_score=_text(data, "total_score"),
            total_grade=_text(data, "total_grade"),
            report_type=_text(data, "report_type"),
            report_status=_text(data, "report_status"),
            sex=_text(data, "sex"),
            grade=_text(data, "grade"),
            items=items,
        )


def _text(data: dict, key: str) -> str:
    if key not in data or data[key] is None:
        return ""
    return str(data[key])


def _json(response: requests.Response) -> dict:
    try:
        payload = response.json()
    except ValueError as exc:
        raise ServerError(1, '\u4f53\u6d4b\u63a5\u53e3\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e') from exc
    if not isinstance(payload, dict):
        raise ServerError(1, '\u4f53\u6d4b\u63a5\u53e3\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e')
    return payload
