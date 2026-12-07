"""The course-selection site's read API and guarded mutation endpoints."""

from __future__ import annotations

import json
import re
import time
from contextlib import nullcontext
from email.utils import parsedate_to_datetime
from typing import Any

API = "https://xkfw.xjtu.edu.cn/xsxkapp/sys/xsxkapp"
ENTRY = API + "/*default/index.do"
COURSE_ENDPOINT = {
    "TJKC": "recommendedCourse.do", "FANKC": "programCourse.do",
    "FAWKC": "programCourse.do", "XGXK": "publicCourse.do",
    "CXKC": "programCourse.do", "TYKC": "programCourse.do",
    "FXKC": "recommendedCourse.do", "QXKC": "queryCourse.do",
}
FILTERS = {
    "TJKC": {"nature": "KCXZ", "course_kind": "KCLB"},
    "FANKC": {"nature": "KCXZ", "course_kind": "KCLB"},
    "FAWKC": {"nature": "KCXZ", "course_kind": "KCLB", "grade": "ZXNJ", "department": "ZXYX", "major": "ZXZY"},
    "XGXK": {"general_kind": "XGXKLBDM", "section": "KCBK"},
    "CXKC": {"nature": "KCXZ", "course_kind": "KCLB", "retake_kind": "CXCKLX"},
    "TYKC": {"nature": "KCXZ", "course_kind": "KCLB"},
    "FXKC": {"nature": "KCXZ", "course_kind": "KCLB", "grade": "FXNJ", "department": "FXYX", "major": "FXZY"},
    "QXKC": {"general_kind": "XGXKLBDM", "department": "KKDWDM", "credit_kind": "XFLB"},
}


class SelectionAuthRequired(RuntimeError):
    pass


class SelectionCategoryClosed(RuntimeError):
    """The service explicitly reports that this course category is closed."""


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def build_query_setting(*, student_code: str, batch_code: str, campus: str,
                        category: str, keyword: str = "", filters: dict[str, str] | None = None,
                        page: int = 0, page_size: int = 50, conflict: str = "2",
                        order: str = "") -> dict[str, str]:
    if category not in COURSE_ENDPOINT:
        raise ValueError("Unknown course category")
    filters = filters or {}
    if set(filters) - FILTERS[category].keys():
        raise ValueError("Unknown filter for category")
    content = keyword.strip()
    if category == "XGXK":
        for name, marker in FILTERS[category].items():
            if filters.get(name):
                content += ("," if content else "") + marker + ":" + filters[name]
    else:
        for name, marker in FILTERS[category].items():
            if filters.get(name):
                content = marker + ":" + filters[name] + "," + content
    data = {
        "studentCode": student_code, "campus": str(campus),
        "electiveBatchCode": batch_code, "isMajor": "0" if category == "FXKC" else "1",
        "teachingClassType": category, "queryContent": content,
    }
    if category != "QXKC":
        data["checkConflict"] = str(conflict)
    return {"querySetting": _compact({"data": data, "pageSize": str(page_size),
                                      "pageNumber": str(page), "order": order})}


def filter_by_credit(rows: list[dict[str, Any]], minimum: float | None,
                     maximum: float | None) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        try:
            credit = float(row.get("credit"))
        except (ValueError, TypeError):
            continue
        if (minimum is None or credit >= minimum) and (maximum is None or credit <= maximum):
            result.append(row)
    return result


class SelectionClient:
    def __init__(self, session):
        self.session = session
        self.number = ""
        self.token = ""
        self.student: dict[str, Any] = {}
        self.batch: dict[str, Any] = {}
        self.expected_batch: str | None = None
        self.server_offset_seconds = 0.0

    def _json(self, method: str, path: str, *, auth: bool = True, **kwargs) -> dict[str, Any]:
        headers = {"X-Requested-With": "XMLHttpRequest", "Referer": ENTRY}
        if auth:
            if not self.token:
                raise SelectionAuthRequired('\u9009\u8bfe\u4e1a\u52a1\u4ee4\u724c\u5c1a\u672a\u5efa\u7acb')
            headers["token"] = self.token
        # A mutation must never be silently replayed by CommonLoginSession.
        lock = getattr(getattr(self.session, "backend", None), "login_lock", None)
        # The executor holds the provider/student operation guards. Only this
        # read may overlap its in-flight enrollment write; serializing its HTTP
        # I/O behind login_lock would prevent status polling until write ack.
        # Automatic authentication/replay remains disabled for both requests.
        if path == "/elective/studentstatus.do":
            lock = None
        with lock if lock is not None else nullcontext():
            response = self.session.request(method, API + path, headers=headers, timeout=20,
                                            _skip_auth_check=True, **kwargs)
        if response.status_code in (401, 403):
            raise SelectionAuthRequired('\u9009\u8bfe\u4e1a\u52a1\u4f1a\u8bdd\u5df2\u5931\u6548')
        response.raise_for_status()
        try:
            try:
                decoded = response.content.decode("utf-8")
            except UnicodeDecodeError:
                decoded = response.content.decode("gb18030")
            payload = json.loads(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SelectionAuthRequired('\u9009\u8bfe\u670d\u52a1\u8fd4\u56de\u4e86\u975e JSON \u9875\u9762') from exc
        if not isinstance(payload, dict):
            raise RuntimeError('\u9009\u8bfe\u670d\u52a1\u8fd4\u56de\u683c\u5f0f\u9519\u8bef')
        if payload.get("code") == "302" or payload.get("keyExpired") is True:
            raise SelectionAuthRequired('\u9009\u8bfe\u4e1a\u52a1\u4f1a\u8bdd\u5df2\u5931\u6548')
        return payload

    def bootstrap(self) -> dict[str, Any]:
        lock = getattr(getattr(self.session, "backend", None), "login_lock", None)
        started = time.time()
        with lock if lock is not None else nullcontext():
            response = self.session.get(ENTRY, timeout=20, _skip_auth_check=True)
        finished = time.time()
        if response.status_code in (401, 403):
            raise SelectionAuthRequired('\u9009\u8bfe\u5165\u53e3\u4f1a\u8bdd\u5df2\u5931\u6548')
        response.raise_for_status()
        if response.headers.get("Date"):
            try:
                self.server_offset_seconds = parsedate_to_datetime(response.headers["Date"]).timestamp() - (started + finished) / 2
            except (TypeError, ValueError):
                pass
        match = re.search(r"\b(?:var\s+)?uid\s*=\s*['\"]([^'\"]+)['\"]", response.text)
        if not match:
            raise SelectionAuthRequired('\u9009\u8bfe\u5165\u53e3\u672a\u63d0\u4f9b\u5df2\u767b\u5f55\u7528\u6237\u6807\u8bc6')
        registered = self._json("GET", "/student/register.do", auth=False, params={"number": match.group(1)})
        if registered.get("code") != "1":
            raise SelectionAuthRequired('\u9009\u8bfe\u4e1a\u52a1\u6ce8\u518c\u5931\u8d25')
        self.token = registered["data"]["token"]
        self.number = registered["data"]["number"]
        student = self._json("GET", "/student/" + self.number + ".do")
        if student.get("code") != "1":
            raise SelectionAuthRequired('\u65e0\u6cd5\u8bfb\u53d6\u9009\u8bfe\u5b66\u751f\u4fe1\u606f')
        self.student = student["data"]
        batches = self.student.get("electiveBatchList") or []
        self.batch = (next((x for x in batches if x.get("code") == self.expected_batch), None)
                      if self.expected_batch else None) or next(
                          (x for x in batches if x.get("canSelect") == "1"), batches[0] if batches else {})
        if not self.batch:
            raise RuntimeError('\u5f53\u524d\u6ca1\u6709\u9009\u8bfe\u8f6e\u6b21')
        if self.expected_batch and self.batch.get("code") != self.expected_batch:
            raise RuntimeError('\u9009\u8bfe\u8f6e\u6b21\u5df2\u53d8\u5316\uff0c\u8bf7\u91cd\u65b0\u68c0\u67e5\u6e05\u5355\u548c\u4efb\u52a1')
        return {"term": self.batch.get("schoolTerm"), "batch": self.batch.get("code"),
                "can_select": self.batch.get("canSelect") == "1"}

    def categories(self) -> list[dict[str, str]]:
        term = str(self.batch.get("schoolTerm") or "").rsplit("-", 1)[-1]
        data = self._json("GET", "/mobile/querySummary.do", params={
            "number": self.number, "xklcdm": self.batch["code"], "xqdm": term})
        return [{"type": x.get("type", ""), "name": x.get("typeName", "")}
                for x in data.get("dataList") or [] if x.get("type") in COURSE_ENDPOINT]

    def dictionary(self) -> dict[str, list[dict[str, str]]]:
        data = self._json("GET", "/publicinfo/dictionary.do", params={"timestamp": int(time.time() * 1000)})
        return (data.get("data") or {}).get("dictionaryList") or {}

    def class_details(self, class_id: str) -> dict[str, Any]:
        response = self._json("GET", "/publicinfo/queryjxb.do", params={
            "xklcdm": self.batch["code"], "jxbid": class_id})
        if response.get("code") != "1":
            raise RuntimeError(str(response.get("msg") or '\u67e5\u8be2\u6559\u5b66\u73ed\u8be6\u60c5\u5931\u8d25'))
        return response

    def list_courses(self, category: str, *, keyword: str = "", filters: dict[str, str] | None = None,
                     conflict: str = "2", page: int = 0, page_size: int = 50,
                     order: str = "") -> tuple[list[dict[str, Any]], int]:
        form = build_query_setting(student_code=self.number, batch_code=self.batch["code"],
                                   campus=str(self.student.get("campus") or ""), category=category,
                                   keyword=keyword, filters=filters, page=page, page_size=page_size,
                                   conflict=conflict, order=order)
        if category == "QXKC":
            form["electiveBatchCode"] = self.batch["code"]
        data = self._json("POST", "/elective/" + COURSE_ENDPOINT[category], data=form)
        if str(data.get("code")) != "1":
            message = str(data.get("msg") or '\u67e5\u8be2\u8bfe\u7a0b\u5931\u8d25')
            # The category summary can advertise minor courses when the list is still closed.
            closed_message = "\u8f85\u4fee\u8bfe\u7a0b\u672a\u5f00\u653e"
            if category == "FXKC" and message.strip().rstrip(" .!\u3002\uff01") in {
                closed_message, "\u67e5\u8be2\u7ed3\u679c:" + closed_message,
                "\u67e5\u8be2\u7ed3\u679c\uff1a" + closed_message,
            }:
                raise SelectionCategoryClosed(message)
            raise RuntimeError(message)
        return data.get("dataList") or [], int(data.get("totalCount") or 0)

    def all_courses(self, category: str, **kwargs) -> list[dict[str, Any]]:
        results = []
        for page in range(1000):
            rows, total = self.list_courses(category, page=page, **kwargs)
            results.extend(rows)
            if not rows or len(results) >= total:
                return results
        raise RuntimeError('\u8bfe\u7a0b\u5206\u9875\u8d85\u8fc7\u5b89\u5168\u4e0a\u9650')

    def selected_rows(self) -> list[dict[str, Any]]:
        params = {"timestamp": int(time.time() * 1000), "studentCode": self.number,
                  "electiveBatchCode": self.batch["code"]}
        rows: dict[str, dict[str, Any]] = {}
        for endpoint in ("courseResult.do", "volunteerResult.do", "publicCourseResult.do"):
            response = self._json("GET", "/elective/" + endpoint, params=params)
            if response.get("code") != "1":
                raise RuntimeError(str(response.get("msg") or endpoint))
            for row in response.get("dataList") or []:
                classes = row.get("tcList") or [row]
                for section in classes:
                    class_id = section.get("teachingClassID")
                    if class_id:
                        rows[class_id] = {**row, **section}
        return list(rows.values())

    def selected_ids(self) -> set[str]:
        return {row["teachingClassID"] for row in self.selected_rows()}

    def return_logs(self) -> list[dict[str, Any]]:
        response = self._json("GET", "/elective/returnResults.do", params={
            "timestamp": int(time.time() * 1000), "studentCode": self.number,
            "electiveBatchCode": self.batch["code"]})
        if response.get("code") != "1":
            raise RuntimeError(str(response.get("msg") or '\u67e5\u8be2\u9000\u9009\u65e5\u5fd7\u5931\u8d25'))
        return response.get("dataList") or []

    def student_status(self) -> dict[str, Any]:
        return self._json("POST", "/elective/studentstatus.do", data={"studentCode": self.number})

    def submit(self, item: dict[str, Any]) -> dict[str, Any]:
        category = item.get("category")
        class_id = item.get("class_id")
        if category not in COURSE_ENDPOINT or category == "QXKC" or not class_id:
            raise ValueError('\u5fc5\u987b\u6307\u5b9a\u5f53\u524d\u8f6e\u6b21\u53ef\u9009\u6559\u5b66\u73ed')
        if item.get("has_test") == "1" and not item.get("test_class_id"):
            raise ValueError('\u5b9e\u9a8c\u8bfe\u9700\u8981\u5b9e\u9a8c\u6559\u5b66\u73ed ID')
        data = {"operationType": "1", "studentCode": self.number,
                "electiveBatchCode": self.batch["code"], "teachingClassId": class_id,
                "isMajor": "1",
                "campus": str(self.student.get("campus") or ""),
                "teachingClassType": category, "chooseVolunteer": str(item.get("volunteer") or "1")}
        if item.get("test_class_id"):
            data["testTeachingClassID"] = item["test_class_id"]
        if item.get("need_book") is not None:
            data["needBook"] = str(item["need_book"])
        return self._json("POST", "/elective/volunteer.do", data={"addParam": _compact({"data": data})})

    def delete(self, class_id: str) -> dict[str, Any]:
        data = {"operationType": "2", "studentCode": self.number,
                "electiveBatchCode": self.batch["code"], "teachingClassId": class_id,
                "isMajor": "1"}
        return self._json("GET", "/elective/deleteVolunteer.do", params={
            "timestamp": int(time.time() * 1000), "deleteParam": _compact({"data": data})})


def flatten_courses(category: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for course in rows:
        for section in course.get("tcList") or ([course] if course.get("teachingClassID") else []):
            result.append({
                "category": category, "course_number": course.get("courseNumber"),
                "course_name": course.get("courseName"), "class_id": section.get("teachingClassID"),
                "class_index": section.get("courseIndex"), "teacher": section.get("teacherName"),
                "credit": course.get("credit") or section.get("credit"),
                "department": course.get("departmentName") or section.get("departmentName"),
                "nature": course.get("courseNatureName") or section.get("courseNatureName"),
                "course_kind": course.get("courseTypeName") or section.get("courseTypeName"),
                "hours": course.get("hours") or section.get("hours"),
                "place": section.get("teachingPlace"), "capacity": section.get("classCapacity"),
                "selected": section.get("numberOfSelected"), "is_full": section.get("isFull"),
                "is_conflict": section.get("isConflict"), "is_chosen": section.get("isChoose"),
                "need_book": section.get("needBook"), "has_test": section.get("hasTest"),
                "raw_course": course, "raw_class": section,
            })
    return result
