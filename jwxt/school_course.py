from __future__ import annotations

import json
from dataclasses import dataclass

import requests

from auth import ServerError


CAMPUS_OPTIONS = {
    "": '\u5168\u90e8\u6821\u533a',
    "1": '\u5174\u5e86\u6821\u533a',
    "2": '\u96c1\u5854\u6821\u533a',
    "3": '\u66f2\u6c5f\u6821\u533a',
    "4": '\u82cf\u5dde\u6821\u533a',
    "5": '\u521b\u65b0\u6e2f\u6821\u533a',
}

ELECTIVE_OPTIONS = {
    "": '\u5168\u90e8',
    "06": '\u57fa\u7840\u901a\u8bc6\u9009\u4fee',
    "07": '\u57fa\u7840\u901a\u8bc6\u6838\u5fc3',
    "08": '\u94b1\u5b66\u68ee\u7279\u8272',
}


@dataclass
class SchoolCourse:
    course_code: str
    course_name: str
    class_code: str
    teachers: str
    department: str
    credit: str
    hours: str
    campus: str
    capacity: str
    selected: str
    time_place: str
    elective: str
    term: str


class SchoolCourseQuery:
    INIT_URL = "https://jwxt.xjtu.edu.cn/jwapp/sys/kcbcx/*default/index.do"
    CURRENT_TERM_URL = "https://jwxt.xjtu.edu.cn/jwapp/sys/kcbcx/modules/bjkcb/dqxnxq.do"
    TERM_LIST_URL = "https://jwxt.xjtu.edu.cn/jwapp/sys/kcbcx/modules/bjkcb/xnxqcx.do"
    DEPT_URL = "https://jwxt.xjtu.edu.cn/jwapp/code/44e02e19-e31b-4916-91b2-0a04380cbd3a.do"
    QUERY_URL = "https://jwxt.xjtu.edu.cn/jwapp/sys/kcbcx/modules/qxkcb/qxfbkccx.do"
    AJAX_HEADERS = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": INIT_URL,
    }

    def __init__(self, session: requests.Session):
        self.session = session
        self._inited = False

    def _init(self) -> None:
        if self._inited:
            return
        self.session.get(self.INIT_URL, headers={"Accept": "text/html"}, timeout=20)
        self._inited = True

    def current_term(self) -> str:
        self._init()
        response = self.session.post(self.CURRENT_TERM_URL, headers=self.AJAX_HEADERS, timeout=15)
        rows = ((response.json().get("datas") or {}).get("dqxnxq") or {}).get("rows") or []
        return str((rows[0] or {}).get("DM") or "") if rows else ""

    def term_list(self) -> list[tuple[str, str]]:
        self._init()
        response = self.session.post(
            self.TERM_LIST_URL, data={"*order": "-DM"}, headers=self.AJAX_HEADERS, timeout=15,
        )
        rows = ((response.json().get("datas") or {}).get("xnxqcx") or {}).get("rows") or []
        return [(str(row.get("DM") or ""), str(row.get("MC") or row.get("DM") or "")) for row in rows]

    def departments(self) -> list[tuple[str, str]]:
        self._init()
        response = self.session.post(self.DEPT_URL, headers=self.AJAX_HEADERS, timeout=15)
        rows = ((response.json().get("datas") or {}).get("code") or {}).get("rows") or []
        return [(str(row.get("id") or ""), str(row.get("name") or "")) for row in rows]

    def query(
            self,
            term: str,
            course_name: str = "",
            department: str = "",
            campus: str = "",
            weekday: str = "",
            start_section: str = "",
            end_section: str = "",
            elective: str = "",
            page: int = 1,
            page_size: int = 20) -> tuple[int, list[SchoolCourse]]:
        self._init()
        conditions: list = [
            {"name": "XNXQDM", "value": term, "linkOpt": "and", "builder": "equal"},
            [
                {"name": "RWZTDM", "value": "1", "linkOpt": "and", "builder": "equal"},
                {"name": "RWZTDM", "linkOpt": "or", "builder": "isNull"},
            ],
        ]
        if course_name:
            conditions.append({
                "name": "KCM", "caption": '\u8bfe\u7a0b\u540d', "linkOpt": "AND",
                "builderList": "cbl_String", "builder": "include", "value": course_name,
            })
        if department:
            conditions.append({
                "name": "KKDWDM", "caption": '\u5f00\u8bfe\u5355\u4f4d', "linkOpt": "AND",
                "builderList": "cbl_String", "builder": "equal", "value": department,
            })
        if campus:
            conditions.append({
                "name": "XXXQDM", "caption": '\u6821\u533a', "linkOpt": "AND",
                "builderList": "cbl_String", "builder": "equal", "value": campus,
            })
        if elective:
            conditions.append({
                "name": "XGXKLBDM", "caption": '\u9009\u4fee\u7c7b\u522b', "linkOpt": "AND",
                "builderList": "cbl_m_List", "builder": "m_value_equal", "value": elective,
            })
        response = self.session.post(
            self.QUERY_URL,
            data={
                "querySetting": json.dumps(conditions, ensure_ascii=False),
                "*order": "+KKDWDM,+KCH,+KXH",
                "SKXQ": weekday,
                "KSJC": start_section,
                "JSJC": end_section,
                "pageSize": str(page_size),
                "pageNumber": str(page),
            },
            headers=self.AJAX_HEADERS,
            timeout=20,
        )
        try:
            block = ((response.json().get("datas") or {}).get("qxfbkccx") or {})
        except ValueError as exc:
            raise ServerError(1, '\u5168\u6821\u8bfe\u7a0b\u63a5\u53e3\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e') from exc
        courses = []
        for row in block.get("rows") or []:
            courses.append(SchoolCourse(
                course_code=str(row.get("KCH") or ""),
                course_name=str(row.get("KCM") or ""),
                class_code=str(row.get("KXH") or ""),
                teachers=str(row.get("SKJS") or ""),
                department=str(row.get("KKDWDM_DISPLAY") or ""),
                credit=str(row.get("XF") or ""),
                hours=str(row.get("XS") or ""),
                campus=str(row.get("XXXQDM_DISPLAY") or ""),
                capacity=str(row.get("KRL") or ""),
                selected=str(row.get("XKZRS") or row.get("NSXKRS") or ""),
                time_place=str(row.get("YPSJDD") or ""),
                elective=str(row.get("XGXKLBDM_DISPLAY") or ""),
                term=str(row.get("XNXQDM") or term),
            ))
        return int(block.get("totalSize") or len(courses)), courses
