import datetime
import os.path
from typing import List

from peewee import SqliteDatabase, DoesNotExist, fn

from .schedule_database import Course, Exam, CourseInstance, create_tables, set_database, set_config, get_config, \
    DATABASE_VERSION, upgrade, downgrade, Term

weekday_map = {
    '\u661f\u671f\u4e00': 1,
    '\u661f\u671f\u4e8c': 2,
    '\u661f\u671f\u4e09': 3,
    '\u661f\u671f\u56db': 4,
    '\u661f\u671f\u4e94': 5,
    '\u661f\u671f\u516d': 6,
    '\u661f\u671f\u65e5': 7,
    '\u661f\u671f\u5929': 7,  #
}


class ScheduleService:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, database_path: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.database = SqliteDatabase(database_path)
        set_database(self.database)
        if not os.path.exists(database_path):
            create_tables(self.database)
        else:
            #
            try:
                current_version = int(get_config("database_version"))
            except (DoesNotExist, ValueError):
                current_version = 1
            if current_version < DATABASE_VERSION:
                upgrade(current_version, DATABASE_VERSION)
            elif current_version > DATABASE_VERSION:
                downgrade(current_version, DATABASE_VERSION)

    @staticmethod
    def parse_weeks_string(weeks_str: str) -> List[int]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not weeks_str:
            return []
        s = str(weeks_str).strip()
        #
        s = s.replace('\u7b2c', '').replace('\u5468', '')
        #
        for sep in ('\uff0c', '\u3001', ';', '\uff1b', ' '):
            s = s.replace(sep, ',')
        parts = [p for p in s.split(',') if p]
        weeks = set()
        for p in parts:
            p = p.strip()
            if not p:
                continue
            if '-' in p:
                try:
                    start_str, end_str = p.split('-', 1)
                    start = int(start_str)
                    end = int(end_str)
                    if start > end:
                        start, end = end, start
                    weeks.update(range(start, end + 1))
                except ValueError:
                    #
                    continue
            else:
                try:
                    weeks.add(int(p))
                except ValueError:
                    continue
        return sorted(weeks)

    def clearNonManualCourses(self, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        CourseInstance.delete().where(CourseInstance.manual == 0, CourseInstance.term_number == term_number).execute()

    def clearAllCourses(self, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        CourseInstance.delete().where(CourseInstance.term_number == term_number).execute()

    def selectCourse(self, *args):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return CourseInstance.select().where(*args)

    def getCurrentTerm(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            return get_config("current_term")
        except DoesNotExist:
            return None

    def setCurrentTerm(self, term_number: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        set_config("current_term", term_number)

    def setTermInfo(self, term_number: str, start_date: str, current: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        term = Term.get_or_none(Term.term_number == term_number)
        if term is not None:
            term.start_date = start_date
            term.save()
        else:
            Term.create(term_number=term_number, start_date=start_date)

        if current:
            set_config("current_term", term_number)

    @staticmethod
    def _parse_start_date(day_string: str) -> datetime.date:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        year, month, day = map(int, day_string.split("-"))
        return datetime.date(year, month, day)

    def getStartOfTerm(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            current_term = self.getCurrentTerm()
            if current_term is None:
                return None
            return self._parse_start_date(Term.get(Term.term_number == current_term).start_date)
        except DoesNotExist:
            return None

    def getExamInTerm(self, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return Exam.select().where(Exam.term_number == term_number)

    def getCourseInTerm(self, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return CourseInstance.select().where(CourseInstance.term_number == term_number)

    def getExamInWeek(self, week_number: int, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return Exam.select().where(Exam.week_number == week_number, Exam.term_number == term_number)

    def getCourseInWeek(self, week_number: int, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return CourseInstance.select().where(CourseInstance.week_number == week_number, CourseInstance.term_number == term_number)

    def getSameCourseInOtherWeek(self, course: CourseInstance):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return CourseInstance.select().where(CourseInstance.day_of_week == course.day_of_week,
                                             CourseInstance.start_time == course.start_time, CourseInstance.end_time == course.end_time,
                                             CourseInstance.course == course.course, CourseInstance.term_number == course.term_number)

    def getOtherCourseInSameTime(self, course: CourseInstance):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return CourseInstance.select(
            CourseInstance.course,
            CourseInstance.name,
            fn.GROUP_CONCAT(CourseInstance.week_number).alias('week_numbers'),
            CourseInstance.day_of_week,
            CourseInstance.start_time,
            CourseInstance.end_time,
            CourseInstance.term_number,
            CourseInstance.location,
            CourseInstance.manual,
            CourseInstance.teacher
        ).where(
            CourseInstance.start_time == course.start_time,
            CourseInstance.end_time == course.end_time,
            CourseInstance.course != course.course,
            CourseInstance.term_number == course.term_number,
            CourseInstance.day_of_week == course.day_of_week
        ).group_by(
            CourseInstance.course
        )

    def getOneCourseInCertainTime(self, day_of_week: int, start_time: int, end_time: int, week: int, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return CourseInstance.select().where(
            CourseInstance.day_of_week == day_of_week,
            CourseInstance.start_time == start_time,
            CourseInstance.end_time == end_time,
            CourseInstance.week_number == week,
            CourseInstance.term_number == term_number
        )

    def getCourseInCertainTime(self, day_of_week: int, start_time: int, end_time: int, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return CourseInstance.select().where(
            CourseInstance.day_of_week == day_of_week,
            CourseInstance.start_time == start_time,
            CourseInstance.end_time == end_time,
            CourseInstance.term_number == term_number
        )

    def getCourseGroupInCertainTime(self, day_of_week: int, start_time: int, end_time: int, term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        return CourseInstance.select(
            CourseInstance.course,
            CourseInstance.name,
            fn.GROUP_CONCAT(CourseInstance.week_number).alias('week_numbers'),
            CourseInstance.day_of_week,
            CourseInstance.start_time,
            CourseInstance.end_time,
            CourseInstance.term_number,
            CourseInstance.location,
            CourseInstance.manual,
            CourseInstance.teacher
        ).where(
            CourseInstance.day_of_week == day_of_week,
            CourseInstance.start_time == start_time,
            CourseInstance.end_time == end_time,
            CourseInstance.term_number == term_number
        ).group_by(
            CourseInstance.course
        )

    def deleteCourseInWeeks(self, course: CourseInstance, weeks: list[int]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        CourseInstance.delete().where(CourseInstance.course == course.course, CourseInstance.week_number.in_(weeks),
                                      CourseInstance.term_number == course.term_number, CourseInstance.day_of_week == course.day_of_week,
                                      CourseInstance.start_time == course.start_time, CourseInstance.end_time == course.end_time).execute()

    def addCourseInWeeks(self, course: CourseInstance, weeks: list[int]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        insertion = []
        for week in weeks:
            insertion.append({
                "course": course.course,
                "name": course.name,
                "day_of_week": course.day_of_week,
                "start_time": course.start_time,
                "end_time": course.end_time,
                "location": course.location,
                "teacher": course.teacher,
                "week_number": week,
                "manual": course.manual,
                "status": 7 if course.manual else 1,
                "term_number": course.term_number
            })
        CourseInstance.insert_many(insertion).execute()

    def editExam(self, exam: Exam, new_name: str, new_location: str, new_seat_number: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        exam.name = new_name
        exam.location = new_location
        exam.seat_number = new_seat_number
        exam.save()

    def deleteExam(self, exam: Exam):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        exam.delete_instance()

    def editSingleCourse(self, course: CourseInstance, new_name: str, new_location: str, new_teacher: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        course.name = new_name
        course.location = new_location
        course.teacher = new_teacher
        course.save()

    def editMultiWeekCourse(self, course: CourseInstance, new_name: str, new_location: str, new_teacher: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        CourseInstance.update(name=new_name, location=new_location, teacher=new_teacher).where(
            CourseInstance.course == course.course, CourseInstance.term_number == course.term_number,
            CourseInstance.start_time == course.start_time, CourseInstance.end_time == course.end_time,
            CourseInstance.name == course.name, CourseInstance.day_of_week == course.day_of_week).execute()

    def addCourse(self, course_name: str, day_of_week: int, start_time: int, end_time: int, location: str, teacher: str, week_numbers: List[int], term_number: str = None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if term_number is None:
            term_number = self.getCurrentTerm()
        course = Course.get_or_create(name=course_name)[0]
        insertion = []
        for week in week_numbers:
            insertion.append({
                "course": course,
                "name": course_name,
                "day_of_week": day_of_week,
                "start_time": start_time,
                "end_time": end_time,
                "location": location,
                "teacher": teacher,
                "week_number": week,
                "manual": 1,
                "status": 7,   #
                "term_number": term_number
            })
        CourseInstance.insert_many(insertion).execute()

    def getCourseGroupFromJson(self, course_json: dict, manual: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        weeks = []
        teacher = course_json.get("SKJS", None)
        location = course_json.get("JASMC", None)
        day = int(course_json["SKXQ"])
        start_time = int(course_json["KSJC"])
        end_time = int(course_json["JSJC"])
        for week_no, single in enumerate(course_json["SKZC"]):
            if single == "1":
                weeks.append(week_no + 1)
        result = CourseInstance(course=None,
                                name=course_json["KCM"],
                                day_of_week=day,
                                start_time=start_time,
                                end_time=end_time,
                                location=location,
                                teacher=teacher,
                                week_number=None,
                                manual=1 if manual else 0,
                                term_number=course_json["XNXQDM"],
                                week_numbers=weeks)
        return result

    def getGraduateCourseGroupFromJson(self, course_json: dict, term_number, manual: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        teacher = course_json.get("teacher", None)
        location = course_json.get("classroom", None)
        day = course_json["day_of_week"]
        start_time = int(course_json["period_start"])
        end_time = int(course_json["period_end"])
        #
        weeks = self.parse_weeks_string(course_json.get("weeks", ""))
        result = CourseInstance(course=None,
                                name=course_json["name"],
                                day_of_week=day,
                                start_time=start_time,
                                end_time=end_time,
                                location=location,
                                teacher=teacher,
                                week_number=None,
                                manual=1 if manual else 0,
                                term_number=term_number,
                                week_numbers=weeks)
        return result

    def getCourseFromJson(self, course_json: dict, manual: bool = False) -> List[CourseInstance]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        result = []
        teacher = course_json.get("SKJS", None)
        location = course_json.get("JASMC", None)
        day = int(course_json["SKXQ"])
        start_time = int(course_json["KSJC"])
        end_time = int(course_json["JSJC"])
        for week_no, single in enumerate(course_json["SKZC"]):
            if single == "1":
                result.append(
                    CourseInstance(course=None,
                                   name=course_json["KCM"],
                                   day_of_week=day,
                                   start_time=start_time,
                                   end_time=end_time,
                                   location=location,
                                   teacher=teacher,
                                   week_number=week_no + 1,
                                   manual=1 if manual else 0,
                                   term_number=course_json["XNXQDM"]))

        return result

    def getGraduateCourseFromJson(self, course_json: dict, term_number, manual: bool = False) -> List[CourseInstance]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        result = []
        teacher = course_json.get("teacher", None)
        location = course_json.get("classroom", None)
        day = course_json["day_of_week"]
        start_time = int(course_json["period_start"])
        end_time = int(course_json["period_end"])
        #
        for week in self.parse_weeks_string(course_json.get("weeks", "")):
            result.append(
                CourseInstance(course=None,
                               name=course_json["name"],
                               day_of_week=day,
                               start_time=start_time,
                               end_time=end_time,
                               location=location,
                               teacher=teacher,
                               week_number=week,
                               manual=1 if manual else 0,
                               term_number=term_number))

        return result

    def addExamFromJson(self, exam_json: dict) -> int:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        exams = exam_json["exams"]
        term_number = exam_json["term_number"]

        #
        term = Term.get_or_none(Term.term_number == term_number)
        if term is None:
            return len(exams)
        start_of_term = self._parse_start_date(term.start_date)

        result = []

        for one in exams:
            time_string = one.get("KSSJMS", "")
            date_part, time_part = time_string.split(' ')
            time_range = time_part.split('(')[0]  #
            #
            #
            try:
                start_str, end_str = time_range.split('-')
            except ValueError:
                #
                start_str, end_str = time_range.split('\u2014')

            location = one.get("JASMC", "")
            seat_number = one.get("ZWH", "")

            course = Course.get_or_create(name=one["KCM"])[0]

            #
            start_dt = datetime.datetime.fromisoformat(f"{date_part}T{start_str}")
            end_dt = datetime.datetime.fromisoformat(f"{date_part}T{end_str}")

            if Exam.select().where(Exam.course == course).count() != 0:
                #
                Exam.delete().where(Exam.course == course).execute()

            '\n            \u8fd9\u91cc\u7684\u65f6\u95f4\u662f\u7c97\u7565\u7684\uff0c\u6bd5\u7adf\u8003\u8bd5\u7684\u65f6\u95f4\u5e76\u4e0d\u603b\u662f\u4e25\u683c\u4e0e\u8bfe\u7a0b\u8282\u6b21\u91cd\u5408\n            \u7531\u4e8e\u8bfe\u8868\u672c\u8eab\u8bbe\u8ba1\u5c31\u4e0d\u662f\u7528\u6765\u5c55\u793a\u4efb\u610f\u65f6\u95f4\u7684\u65e5\u7a0b\u7684\uff0c\u5176\u5b9e\u6ca1\u529e\u6cd5\u7cbe\u786e\u5c55\u793a\u3002\n            '
            if 8 < start_dt.hour < 12:
                start_time = start_dt.hour - 7
            elif 12 <= start_dt.hour < 18:
                start_time = start_dt.hour - 9
            elif 18 <= start_dt.hour < 24:
                start_time = start_dt.hour - 10
            else:
                start_time = 1

            end_time = start_time + 1

            week = (start_dt.date() - start_of_term).days // 7 + 1
            day_of_week = start_dt.isoweekday()  #

            exam = Exam(name=one["KCM"] + '\u8003\u8bd5',
                        week_number=week,
                        course=course,
                        location=location,
                        seat_number=seat_number,
                        day_of_week=day_of_week,
                        start_time=start_time,
                        end_time=end_time,
                        term_number=term_number,
                        start_exact_time=start_dt.time(),
                        end_exact_time=end_dt.time())
            result.append(exam)

        with self.database.atomic():
            Exam.bulk_create(result)
        return 0

    def addCourseFromGroup(self, course_group, merge_with_existing: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        if merge_with_existing:
            course = Course.get_or_create(name=course_group.name)[0]
        else:
            course = Course.create(name=course_group.name)
        #
        insertion = []
        for week in course_group.week_numbers:
            insertion.append(
                CourseInstance(course=course,
                               name=course_group.name,
                               day_of_week=course_group.day_of_week,
                               start_time=course_group.start_time,
                               end_time=course_group.end_time,
                               location=course_group.location,
                               teacher=course_group.teacher,
                               week_number=week,
                               manual=course_group.manual,
                               term_number=course_group.term_number))
        with self.database.atomic():
            CourseInstance.bulk_create(insertion)

    def deleteCourseFromGroup(self, course_group):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        CourseInstance.delete().where(
            CourseInstance.course == course_group.course,
            CourseInstance.term_number == course_group.term_number,
            CourseInstance.start_time == course_group.start_time,
            CourseInstance.end_time == course_group.end_time,
            CourseInstance.name == course_group.name,
            CourseInstance.day_of_week == course_group.day_of_week,
            CourseInstance.week_number.in_(
                course_group.week_numbers)).execute()

    def addCourseFromJson(self,
                          course_json: dict,
                          merge_with_existing: bool = False,
                          manual: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        if merge_with_existing:
            course = Course.get_or_create(name=course_json["KCM"])[0]
        else:
            course = Course.create(name=course_json["KCM"])
        #
        insertion = self.getCourseFromJson(course_json, manual)
        if insertion is None:
            return
        for item in insertion:
            item.course = course
        with self.database.atomic():
            CourseInstance.bulk_create(insertion)

    def addGraduateCourseFromJson(self,
                          course_json: dict,
                          term_number: str,
                          merge_with_existing: bool = False,
                          manual: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        if merge_with_existing:
            course = Course.get_or_create(name=course_json["name"])[0]
        else:
            course = Course.create(name=course_json["name"])
        #
        insertion = self.getGraduateCourseFromJson(course_json, term_number, manual)
        if insertion is None:
            return
        for item in insertion:
            item.course = course
        with self.database.atomic():
            CourseInstance.bulk_create(insertion)

    def deleteMultiWeekCourse(self, course: CourseInstance):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        CourseInstance.delete().where(
            CourseInstance.course == course.course,
            CourseInstance.term_number == course.term_number,
            CourseInstance.start_time == course.start_time,
            CourseInstance.end_time == course.end_time,
            CourseInstance.name == course.name,
            CourseInstance.day_of_week == course.day_of_week).execute()
