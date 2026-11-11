from __future__ import annotations

import datetime
import math
from enum import Enum
from urllib.parse import parse_qs, urlparse

from auth import ATTENDANCE_URL, ATTENDANCE_WEBVPN_URL, POSTGRADUATE_ATTENDANCE_URL, POSTGRADUATE_ATTENDANCE_WEBVPN_URL, ServerError
from auth.new_login import NewLogin, NewWebVPNLogin
from auth.new_qrcode_login import QRCodeLoginMixin
from schedule.schedule_service import ScheduleService


def attendance_domain(is_postgraduate: bool) -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return "yjs-kq.xjtu.edu.cn" if is_postgraduate else "bk-kq.xjtu.edu.cn"


class FlowRecordType(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    INVALID = 0  #
    VALID = 1  #
    UNKNOWN = 9  #


class WaterType(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    NORMAL = 1  #
    LATE = 2  #
    ABSENCE = 3  #
    LEAVE = 5  #
    PENDING = 6  #
    NOT_REQUIRED = 7  #
    UNKNOWN = 9  #


#
_ATTENDANCE_STATUS = {
    "PENDING": WaterType.PENDING,
    "NORMAL": WaterType.NORMAL,
    "LATE": WaterType.LATE,
    "ABSENT": WaterType.ABSENCE,
    "LEAVE": WaterType.LEAVE,
    "NOT_REQUIRED": WaterType.NOT_REQUIRED,
}

#
_SEMESTER_ORDINALS = {
    '\u7b2c\u4e00\u5b66\u671f': 1,
    '\u7b2c\u4e8c\u5b66\u671f': 2,
    '\u7b2c\u4e09\u5b66\u671f': 3,
    '\u7b2c\u56db\u5b66\u671f': 4,
}


class AttendanceFlow:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, sbh: str, place: str, water_time: str, type_: FlowRecordType):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.sbh = sbh
        self.place = place
        self.water_time = water_time
        self.type_ = type_

    def __repr__(self):
        return f"{self.__class__.__name__}(sbh={self.sbh}, place={self.place}, water_time={self.water_time}, type_={self.type_})"

    @classmethod
    def from_json(cls, json):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            type_ = FlowRecordType(int(json["isdone"]))
        except ValueError:
            type_ = FlowRecordType.UNKNOWN
        return cls(json["sBh"], json["eqno"], json["watertime"], type_)

    @classmethod
    def from_response_json(cls, json):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(json["id"], json["classroomName"], json["collectTime"],
                   FlowRecordType.VALID if json["effective"] else FlowRecordType.INVALID)

    def json(self):
        return {"sBh": self.sbh, "eqno": self.place, "watertime": self.water_time, "isdone": self.type_.value}


class AttendanceWaterRecord:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, sbh: str, term_string: str, start_time: int, end_time: int, week: int, location: str, teacher: str, status: WaterType, date: datetime.date):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.sbh = sbh
        self.term_string = term_string
        self.start_time = start_time
        self.end_time = end_time
        self.week = week
        self.location = location
        self.teacher = teacher
        self.status = status
        self.date = date

    def __repr__(self):
        return f"{self.__class__.__name__}(sbh={self.sbh}, term_string={self.term_string}, start_time={self.start_time}, end_time={self.end_time}, week={self.week}, location={self.location}, teacher={self.teacher}, status={self.status}, date={self.date})"

    @classmethod
    def from_response_json(cls, json, term_string: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(str(json["resultId"]), term_string, json["startSection"], json["endSection"], json["courseWeek"],
                   json["classroomName"], json["teacherName"],
                   _ATTENDANCE_STATUS.get(json["attendanceStatus"], WaterType.UNKNOWN),
                   datetime.datetime.strptime(json["attendanceDate"], "%Y-%m-%d").date())


class _AttendanceTokenMixin:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    is_postgraduate: bool

    def postLogin(self, login_response) -> None:
        query = parse_qs(urlparse(login_response.url).query)
        response = self._post(
            f"https://{attendance_domain(self.is_postgraduate)}/sa/auth/cas/exchange",
            json={"loginRequestId": query["loginRequestId"][0], "ticket": query["ticket"][0]},
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        result = response.json()
        if result["code"] != 0:
            raise ServerError(result["code"], result["message"])
        self.session.headers.update({"X-Business-Token": result["data"]["tokenValue"]})


class AttendanceNewLogin(_AttendanceTokenMixin, NewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session=None, is_postgraduate=False, visitor_id=None):
        super().__init__(POSTGRADUATE_ATTENDANCE_URL if is_postgraduate else ATTENDANCE_URL, session, visitor_id=visitor_id)
        self.is_postgraduate = is_postgraduate


class AttendanceNewWebVPNLogin(_AttendanceTokenMixin, NewWebVPNLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session=None, is_postgraduate=False, visitor_id=None):
        super().__init__(POSTGRADUATE_ATTENDANCE_WEBVPN_URL if is_postgraduate else ATTENDANCE_WEBVPN_URL, session=session,
                         visitor_id=visitor_id)
        self.is_postgraduate = is_postgraduate


class AttendanceNewQRCodeLogin(QRCodeLoginMixin, AttendanceNewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session: object | None = None, is_postgraduate: bool = False,
                 visitor_id: str | None = None) -> None:
        super().__init__(session=session, is_postgraduate=is_postgraduate, visitor_id=visitor_id)


class AttendanceNewWebVPNQRCodeLogin(QRCodeLoginMixin, AttendanceNewWebVPNLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, session: object | None = None, is_postgraduate: bool = False,
                 visitor_id: str | None = None) -> None:
        super().__init__(session=session, is_postgraduate=is_postgraduate, visitor_id=visitor_id)


class Attendance:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session, is_postgraduate=False, timeout=15):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session
        #
        self._semesters = None
        #
        self.is_postgraduate = is_postgraduate
        #
        self.timeout = timeout

    def _request(self, method: str, path: str, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        url = f"https://{attendance_domain(self.is_postgraduate)}/sa{path}"
        response = self.session.request(method, url, timeout=self.timeout, **kwargs)
        response.raise_for_status()
        result = response.json()
        if result["code"] != 0:
            raise ServerError(result["code"], result["message"])
        return result["data"]

    def _get(self, path: str, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self._request("GET", path, **kwargs)

    def _post(self, path: str, **kwargs):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self._request("POST", path, **kwargs)

    @property
    def semesters(self) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._semesters is None:
            self._semesters = self._get("/student/service/timetable/semesters")
        return self._semesters

    @staticmethod
    def _term_name(semester: dict) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return f"{semester['academicYear']}-{_SEMESTER_ORDINALS[semester['semesterName']]}"

    def _find_semester(self, term_name: str = None) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_name is None:
            return self.semesters[0]
        for semester in self.semesters:
            if self._term_name(semester) == term_name:
                return semester
        raise ValueError(f"\u672a\u627e\u5230\u5b66\u671f {term_name}")

    def getNearTerm(self) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        semester = self.semesters[0]
        return {**semester, "name": self._term_name(semester)}

    def getScheduleLessons(self, term_name: str = None) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        semester = self._find_semester(term_name)
        courses = self._get("/student/service/timetable/weekly",
                            params={"semesterId": semester["semesterId"]})["courses"]

        #
        groups = {}
        for course in courses:
            key = (course["courseName"], course["teacherName"], course["classroomName"],
                   course["dayOfWeek"], course["startSection"], course["endSection"])
            groups.setdefault(key, set()).update(ScheduleService.parse_weeks_string(course["weekRanges"]))

        lessons = []
        for (name, teacher, location, day, start_time, end_time), weeks in groups.items():
            if not weeks:
                continue
            skzc = "".join("1" if week in weeks else "0" for week in range(1, max(weeks) + 1))
            lessons.append({
                "KCM": name,
                "SKJS": teacher,
                "JASMC": location,
                "SKXQ": str(day),
                "KSJC": str(start_time),
                "JSJC": str(end_time),
                "SKZC": skzc,
                "XNXQDM": self._term_name(semester),
            })
        return lessons

    def getFlowRecordWithPage(self, current=1, page_size=10) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = self._post("/student/pc/attendance-streams/page",
                          json={"pageNum": current, "pageSize": page_size, "data": {}})
        return {
            "data": [AttendanceFlow.from_response_json(one) for one in data["rows"]],
            "total_pages": math.ceil(data["total"] / page_size),
            "total_count": data["total"],
            "current_page": current,
        }

    def getFlowRecordByTime(self, start_date: str, end_date: str = None) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if end_date is None:
            end_date = datetime.date.today().isoformat()
        data = self._post("/student/pc/attendance-streams/page",
                          json={"pageNum": 1, "pageSize": 50,
                                "data": {"startDate": start_date, "endDate": end_date}})
        return [AttendanceFlow.from_response_json(one) for one in data["rows"]]

    def attendanceDetailByTime(self, start_date: str, end_date: str, current: int = 1, page_size: int = 10) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = self._post("/student/pc/attendance-records/page",
                          json={"pageNum": current, "pageSize": page_size,
                                "data": {"startDate": start_date, "endDate": end_date}})
        term_names = {semester["semesterId"]: self._term_name(semester) for semester in self.semesters}
        return [AttendanceWaterRecord.from_response_json(one, term_names[one["semesterId"]])
                for one in data["rows"]]
