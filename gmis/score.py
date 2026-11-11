import requests
from lxml import etree


def parse_score_html(html: str) -> list:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    result = []
    tree = etree.HTML(html)

    #
    tables = tree.xpath('//table[@id="sample-table-1"]')

    #
    table_types = ['\u5b66\u4f4d\u8bfe\u7a0b', '\u9009\u4fee\u8bfe\u7a0b', '\u5fc5\u4fee\u73af\u8282']

    for idx, table in enumerate(tables):
        type_name = table_types[idx] if idx < len(table_types) else '\u672a\u77e5'
        rows = table.xpath('.//tr')[1:]  #

        for row in rows:
            tds = row.xpath('./td')
            if not tds:
                continue

            #
            if type_name == '\u5fc5\u4fee\u73af\u8282':
                #
                course_name = ''.join(tds[0].xpath('.//text()')).strip()
                course_point = tds[1].text.strip() if tds[1].text else ''
                score = ''.join(tds[2].xpath('.//text()')).strip()
                exam_date = tds[3].text.strip() if tds[3].text else ''
            else:
                #
                course_name = ''.join(tds[0].xpath('.//text()')).strip()
                course_point = tds[1].text.strip() if tds[1].text else ''
                score = ''.join(tds[3].xpath('.//text()')).strip()
                exam_date = tds[4].text.strip() if tds[4].text else ''

            #
            if course_name:
                #
                try:
                    course_point = float(course_point)
                except Exception:
                    pass
                try:
                    score_val = float(score)
                except Exception:
                    score_val = score

                result.append({
                    "courseName": course_name,
                    "coursePoint": course_point,
                    "score": score_val,
                    "type": type_name,
                    "examDate": exam_date
                })

    return result


def extract_scores_with_grades_only(html: str) -> list:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    result = []
    tree = etree.HTML(html)

    #
    tables = tree.xpath('//table[@id="sample-table-1"]')

    #
    table_types = ['\u5b66\u4f4d\u8bfe\u7a0b', '\u9009\u4fee\u8bfe\u7a0b', '\u5fc5\u4fee\u73af\u8282']

    for idx, table in enumerate(tables):
        type_name = table_types[idx] if idx < len(table_types) else '\u672a\u77e5'
        rows = table.xpath('.//tr')[1:]  #

        for row in rows:
            tds = row.xpath('./td')
            if not tds:
                continue

            #
            if type_name == '\u5fc5\u4fee\u73af\u8282':
                #
                course_name = ''.join(tds[0].xpath('.//text()')).strip()
                course_point_text = tds[1].text.strip() if tds[1].text else ''
                score_text = ''.join(tds[2].xpath('.//text()')).strip()
                exam_date = tds[3].text.strip() if tds[3].text else ''
            else:
                #
                course_name = ''.join(tds[0].xpath('.//text()')).strip()
                course_point_text = tds[1].text.strip() if tds[1].text else ''
                score_text = ''.join(tds[3].xpath('.//text()')).strip()
                exam_date = tds[4].text.strip() if tds[4].text else ''

            #
            if course_name and score_text and score_text.strip():
                #
                try:
                    score_val = float(score_text)

                    #
                    try:
                        course_point = float(course_point_text)
                    except Exception:
                        course_point = course_point_text

                    result.append({
                        "courseName": course_name,
                        "coursePoint": course_point,
                        "score": score_val,
                        "type": type_name,
                        "examDate": exam_date,
                        "gpa": score_to_gpa(score_val)
                    })
                except ValueError:
                    #
                    continue

    return result


#
GPA_RULES = [
    (95, 100, 4.3),
    (90, 95, 4.0),
    (85, 89, 3.7),
    (81, 84, 3.3),
    (78, 80, 3.0),
    (75, 77, 2.7),
    (72, 74, 2.3),
    (68, 71, 2.0),
    (64, 67, 1.7),
    (60, 63, 1.0),
    (0, 59, 0.0),
]

def score_to_gpa(score: float) -> float:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    for low, high, gpa in GPA_RULES:
        if low <= score <= high:
            return gpa
    return 0.0  #


class GraduateScore:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

    def grade(self) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.get("https://gmis.xjtu.edu.cn/pyxx/pygl/xscjcx/index")
        html = response.text
        return extract_scores_with_grades_only(html)

    def all_course_info(self) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.get("https://gmis.xjtu.edu.cn/pyxx/pygl/xscjcx/index")
        html = response.text
        return parse_score_html(html)
