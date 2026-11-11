import json


class Lesson:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, class_name, class_code, teachers, place=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.class_name = class_name
        self.class_code = class_code
        self.teachers = teachers
        self.place = place

    def __repr__(self):
        return f"{self.class_name} \u8bfe\u7a0b\u53f7: {self.class_code} \u6559\u5e08: {self.teachers} \u5730\u70b9: {self.place}"

    def __eq__(self, other):
        if not isinstance(other, Lesson):
            return False
        return self.class_name == other.class_name and self.class_code == other.class_code and self.teachers == other.teachers and self.place == other.place

    def dumps(self) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        result = {
            "class_name": self.class_name,
            "class_code": self.class_code,
            "teachers": self.teachers,
        }
        if self.place is not None:
            result["place"] = self.place
        return result

    @classmethod
    def loads(cls, diction) -> "Lesson":
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return cls(
            diction["class_name"],
            diction["class_code"],
            diction["teachers"],
            diction.get("place"),
        )


class _LessonEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Lesson):
            return o.dumps()
        return super().default(o)


def _lesson_object_hook(dct):
    if "class_name" in dct and "class_code" in dct and "teachers" in dct:
        return Lesson.loads(dct)
    return dct
