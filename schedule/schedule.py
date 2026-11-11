from .lesson import Lesson, _LessonEncoder, _lesson_object_hook
from typing import Optional, Union
import json


class _ScheduleContainer:
    def __init__(self, weeks=22, days=7, periods=11, lessons=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.weeks = weeks
        self.days = days
        self.periods = periods
        self.lessons = lessons or {}

    def __getitem__(self, item) -> Union["WeekSchedule", None, Lesson]:
        pass

    def __eq__(self, other):
        if not isinstance(other, _ScheduleContainer):
            return False
        return self.weeks == other.weeks and self.days == other.days and self.periods == other.periods and \
            self.lessons == other.lessons

    def dumps(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        diction = {"weeks": self.weeks, "days": self.days, "periods": self.periods,
                   "lessons": self.lessons}
        return json.dumps(diction, cls=_LessonEncoder)

    @classmethod
    def loads(cls, diction):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = json.loads(diction, object_hook=_lesson_object_hook)
        return cls(data["weeks"], data["days"], data["periods"], data["lessons"])


class Schedule(_ScheduleContainer):
    def set(self, week: int, day: int, period: int, lesson: Lesson):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        week = str(week)
        day = str(day)
        period = str(period)

        if week not in self.lessons:
            self.lessons[week] = {}
        if day not in self.lessons[week]:
            self.lessons[week][day] = {}
        self.lessons[week][day][period] = lesson

    def set_week_lessons(self, week: int, lessons: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        week = str(week)
        self.lessons[week] = lessons

    def get(self, week: int, day: int, period: int) -> Optional[Lesson]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        week = self.lessons.get(str(week))
        if week is None:
            return None
        else:
            day = week.get(str(day))
            if day is None:
                return None
            else:
                return day.get(str(period))

    def __getitem__(self, item) -> Union["WeekSchedule", None, Lesson, "DaySchedule"]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if isinstance(item, int):  #
            if item < 1 or item > self.weeks:
                raise KeyError('\u5468\u6570\u8d85\u51fa\u8303\u56f4')
            return WeekSchedule(self.days, self.periods, self.lessons.get(str(item)))
        elif len(item) == 2:  #
            if isinstance(item[0], slice) or isinstance(item[1], slice):
                raise KeyError('\u5468\u6570\u4e0e\u5929\u6570\u4e0d\u80fd\u4e3a\u8303\u56f4')
            if item[0] < 1 or item[0] > self.weeks or item[1] < 1 or item[1] > self.days:
                raise KeyError('\u5468\u6570\u6216\u5929\u6570\u8d85\u51fa\u8303\u56f4')
            return DaySchedule(self.periods, self.lessons.get(str(item[0]), {}).get(str(item[1])))
        elif len(item) == 3:
            if isinstance(item[0], slice) or isinstance(item[1], slice):  #
                raise KeyError('\u5468\u6570\u4e0e\u5929\u6570\u4e0d\u80fd\u4e3a\u8303\u56f4')
            if isinstance(item[2], slice):  #
                start = item[2].start or 1
                stop = item[2].stop or self.periods
                step = item[2].step or 1
                if start < 1 or stop > self.periods or step < 1:
                    raise KeyError('\u65f6\u95f4\u6bb5\u8d85\u51fa\u8303\u56f4')
                return DaySchedule(self.periods, {k: v for k, v in self.lessons.get(str(item[0]), {}).get(str(item[1]), {}).items() if
                                                  start <= int(k) <= stop and (int(k) - start) % step == 0})
            elif isinstance(item[2], int):  #
                return self.get(item[0], item[1], item[2])
        else:
            raise KeyError(f"\u65e0\u6cd5\u8bc6\u522b Key: {item}")

    @classmethod
    def loads(cls, diction):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = json.loads(diction, object_hook=_lesson_object_hook)
        return cls(data["weeks"], data["days"], data["periods"], data["lessons"])


class WeekSchedule(_ScheduleContainer):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, days=7, periods=11, lessons=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(1, days, periods, lessons)

    def get(self, day: int, period: int) -> Optional[Lesson]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        day = str(day)
        period = str(period)

        day = self.lessons.get(day)
        if day is None:
            return None
        else:
            return day.get(period)

    def set(self, day: int, period: int, lesson: Lesson):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        day = str(day)
        period = str(period)

        if day not in self.lessons:
            self.lessons[day] = {}
        self.lessons[day][period] = lesson

    def __getitem__(self, item):
        if isinstance(item, int):
            if item < 1 or item > self.days:
                raise KeyError('\u661f\u671f\u6570\u8d85\u51fa\u8303\u56f4')
            return DaySchedule(self.periods, self.lessons.get(str(item)))
        elif len(item) == 2:
            if isinstance(item[0], int) and isinstance(item[1], int):
                if item[0] < 1 or item[0] > self.days or item[1] < 1 or item[1] > self.periods:
                    raise KeyError('\u661f\u671f\u6570\u6216\u65f6\u95f4\u6bb5\u8d85\u51fa\u8303\u56f4')
                return self.get(item[0], item[1])
            elif isinstance(item[0], int) and isinstance(item[1], slice):
                start = item[1].start or 1
                stop = item[1].stop or self.periods
                step = item[1].step or 1
                if start < 1 or stop > self.periods or step < 1:
                    raise KeyError('\u65f6\u95f4\u6bb5\u8d85\u51fa\u8303\u56f4')
                return DaySchedule(self.periods, {k: v for k, v in self.lessons.get(str(item[0]), {}).items() if
                                                  start <= int(k) <= stop and (int(k) - start) % step == 0})
            else:
                raise KeyError('\u661f\u671f\u6570\u8d85\u51fa\u8303\u56f4')
        else:
            raise KeyError('\u661f\u671f\u6570\u8d85\u51fa\u8303\u56f4')

    @classmethod
    def loads(cls, diction):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = json.loads(diction, object_hook=_lesson_object_hook)
        return cls(data["days"], data["periods"], data["lessons"])


class DaySchedule(_ScheduleContainer):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, periods=11, lessons=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(1, 1, periods, lessons)

    def get(self, period: int) -> Optional[Lesson]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.lessons.get(str(period))

    def set(self, period: int, lesson: Lesson):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.lessons[str(period)] = lesson

    def __getitem__(self, item):
        if isinstance(item, int):
            if item < 1 or item > self.periods:
                raise KeyError('\u65f6\u95f4\u6bb5\u8d85\u51fa\u8303\u56f4')
            return self.get(item)
        elif isinstance(item, slice):
            start = item.start or 1
            stop = item.stop or self.periods
            step = item.step or 1
            if start < 1 or stop > self.periods or step < 1:
                raise KeyError('\u65f6\u95f4\u6bb5\u8d85\u51fa\u8303\u56f4')
            return DaySchedule(self.periods, {k: v for k, v in self.lessons.items() if
                                              start <= int(k) <= stop and (int(k) - start) % step == 0})
        else:
            raise KeyError('\u65f6\u95f4\u6bb5\u8d85\u51fa\u8303\u56f4')

    @classmethod
    def loads(cls, diction):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = json.loads(diction, object_hook=_lesson_object_hook)
        return cls(data["periods"], data["lessons"])








