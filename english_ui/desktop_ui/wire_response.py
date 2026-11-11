"""Normalize the documented raw response profiles without using a network."""

from .gateway import read_json


WIRE_FIELDS = read_json("wire_fields.en.json")


def _value(row, name, fallback=""):
    value = row.get(name)
    return fallback if value is None else value


def _page(items, total=None, next_cursor=None):
    return {"items": items, "next_cursor": next_cursor, "total": total}


def catalog_page(payload, *, category_code, page_number=0, page_size=50):
    if str(payload.get("code")) != "1":
        raise ValueError("Catalog response did not report success")
    category = WIRE_FIELDS["registration.query"]["category_values"][category_code]
    groups = payload["dataList"]
    sections = []
    for course in groups:
        children = course.get("tcList") or ([course] if course.get("teachingClassID") else [])
        for section in children:
            code = str(course["courseNumber"])
            sections.append({
                "id": str(section["teachingClassID"]), "course_id": code, "code": code,
                "course": str(course["courseName"]), "section": str(_value(section, "courseIndex")),
                "category": category, "teacher": str(_value(section, "teacherName")),
                "credits": float(_value(course, "credit", _value(section, "credit", 0))),
                "meeting": str(_value(section, "teachingPlace")), "capacity": int(section["classCapacity"]),
                "enrolled": int(section["numberOfSelected"]), "conflict": str(section.get("isConflict")) == "1",
            })
    has_more = (page_number + 1) * page_size < int(payload.get("totalCount") or 0)
    return _page(sections, next_cursor=str(page_number + 1) if has_more else None)


def room_page(payload, *, date, start_period, end_period):
    rows = payload["datas"]["cxkxjs"]["rows"]
    result = []
    for row in rows:
        if row.get("JASLXDM") is None:
            continue
        location = str(row["XXXQDM_DISPLAY"])
        building = str(row["JXLDM_DISPLAY"])
        room = str(row["JASMC"])
        result.append({
            "id": f"{location}/{building}/{room}", "location": location, "room": room,
            "date": date, "from_period": start_period, "to_period": end_period,
            "seats": int(row["SKZWS"]), "available": True,
        })
    return _page(result, len(result))


def weekly_page(payload, *, week):
    result = []
    for index, row in enumerate(payload["datas"]["xskcb"]["rows"]):
        mask = str(_value(row, "SKZC"))
        if not 1 <= week <= len(mask) or mask[week - 1] != "1":
            continue
        result.append({
            "id": f"meeting-{index}", "course": str(row["KCM"]), "day": int(row["SKXQ"]),
            "start_period": int(row["KSJC"]), "end_period": int(row["JSJC"]),
            "room": str(_value(row, "JASMC")), "teacher": str(_value(row, "SKJS")),
        })
    return _page(result, len(result))
