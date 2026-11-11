import re
import time
from typing import Any, Dict, List, Optional, Tuple, Union

import requests
from lxml import html as lxml_html
import json

from gmis.score import score_to_gpa


#
#
#
#
#
# {
#    "code": 200,
#
#    "data": {
#
#       "coursePoint": 3,
#
#
#
#       "replaceFlag": false,
#       "score": 100,
#       "gpa": 4.3,
#       "passFlag": true,
#       "specificReason": null,
#       "itemList": [{
#
#          "itemPercent": 0.3,
#          "itemScore": 100
#       }, {
#
#          "itemPercent": 0,
#          "itemScore": 100
#       }, {
#
#          "itemPercent": 0.6,
#          "itemScore": 100
#       }, {
#
#          "itemPercent": 0,
#          "itemScore": 100
#       }],
#       "courseList": null,
#       "statusCode": 0
#    }
# }
#
#
#
#
class Score:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

    def grade(self, term: Union[List[str], str] = None, jwapp_format=True) -> List:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        query_setting = [{
                             "name": "SFYX",
                             "caption": '\u662f\u5426\u6709\u6548',
                             "linkOpt": "AND",
                             "builderList": "cbl_m_List",
                             "builder": "m_value_equal",
                             "value": "1",
                             "value_display": '\u662f',
                         }]
        #
        #
        if term is not None:
            if isinstance(term, str):
                term = [term]
            terms = [{
                "name": "XNXQDM",
                "value": x,
                "builder": "equal",
                "linkOpt": "or"
            } for x in term]
            terms[0]["linkOpt"] = "and"
            query_setting.append(terms)

        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/cjcx/modules/cjcx/xscjcx.do",
                                     data={
                                         "pageSize": 1000,
                                         "pageNumber": 1,
                                         "querySetting": json.dumps(query_setting)
                                     })
        data = response.json()
        if jwapp_format:
            data = data["datas"]["xscjcx"]["rows"]
            new_format_list = []
            for one_data in data:
                items = []
                if one_data["PSCJ"] is not None:
                    items.append(
                        {
                            "itemName": '\u5e73\u65f6\u6210\u7ee9',
                            "itemPercent": int(one_data["PSCJXS"]) / 100,
                            "itemScore": float(one_data["PSCJ"])
                        }
                    )
                if one_data["SYCJ"] is not None:
                    items.append(
                        {
                            "itemName": '\u5b9e\u9a8c\u6210\u7ee9',
                            "itemPercent": 0,
                            "itemScore": float(one_data["SYCJ"])
                        }
                    )
                if one_data["QMCJ"] is not None:
                    items.append(
                        {
                            "itemName": '\u671f\u672b\u6210\u7ee9',
                            "itemPercent": int(one_data["QMCJXS"]) / 100,
                            "itemScore": float(one_data["QMCJ"])
                        }
                    )
                if one_data["QZCJ"] is not None:
                    items.append(
                        {
                            "itemName": '\u671f\u4e2d\u6210\u7ee9',
                            "itemPercent": int(one_data["QZCJXS"]) / 100,
                            "itemScore": float(one_data["QZCJ"])
                        }
                    )
                for i in range(1, 11):
                    if one_data[f"QTCJ{i}"] is not None:
                        items.append(
                            {
                                "itemName": f"\u5176\u4ed6{i}",
                                "itemPercent": 0,
                                "itemScore": float(one_data[f"QTCJ{i}"])
                            }
                        )
                #
                missing_count = 0
                for one_item in items:
                    if one_item["itemPercent"] == 0:
                        missing_count += 1
                if missing_count == 1:
                    for one_item in items:
                        if one_item["itemPercent"] == 0:
                            one_item["itemPercent"] = 1 - sum([x["itemPercent"] for x in items])
                            break
                #
                #
                #
                if len(items) == 1 and items[0]["itemScore"] < 0:
                    items[0]["itemScore"] = one_data["ZCJ"]

                new_format_list.append(
                    {
                        "courseName": one_data["KCM"],
                        "coursePoint": float(one_data["XF"]),
                        "examType": one_data["KSLXDM_DISPLAY"],
                        "majorFlag": one_data["KCXZDM_DISPLAY"],
                        "examProp": one_data["CXCKDM_DISPLAY"],
                        "replaceFlag": False,
                        "score": one_data["ZCJ"],
                        "gpa": one_data["XFJD"],
                        "passFlag": bool(int(one_data["SFJG"])),
                        "specificReason": one_data["TSYYDM_DISPLAY"],
                        "itemList": items,
                        "courseList": None,
                        "statusCode": 0
                    }
                )
            return new_format_list
        else:
            return data["datas"]["xscjcx"]["rows"]

    @staticmethod
    def extract_fr_session_id_from_html(html: str) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not html:
            raise ValueError("empty html")

        scripts_text: list[str]

        # 1) lxml-first: parse DOM and pull all <script> texts
        try:
            doc = lxml_html.fromstring(html)
            scripts_text = [t for t in doc.xpath('//script/text()') if isinstance(t, str) and t.strip()]
        except Exception:
            # If lxml isn't available or HTML is malformed, we'll fall back to regex over raw HTML.
            scripts_text = []

        haystacks = scripts_text if scripts_text else [html]

        # 2) Minimal regex capture (only where necessary)
        # Primary: FR.SessionMgr.register('84207', ...) or with double quotes
        register_re = re.compile(
            r"FR\.SessionMgr\.register\(\s*['\"](?P<sid>\d+)['\"]",
            re.IGNORECASE,
        )
        for text in haystacks:
            m = register_re.search(text)
            if m:
                return m.group("sid")

        # Secondary: widgetUrl contains sessionID=84207 (escaped or not)
        session_id_re = re.compile(r"sessionID=(?P<sid>\d+)", re.IGNORECASE)
        for text in haystacks:
            m = session_id_re.search(text)
            if m:
                return m.group("sid")

        raise ValueError("FR session id not found in html")

    @staticmethod
    def extract_fr_report_total_page_from_html(html: str) -> int:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not html:
            raise ValueError("empty html")

        scripts_text: list[str]
        try:
            doc = lxml_html.fromstring(html)
            scripts_text = [t for t in doc.xpath('//script/text()') if isinstance(t, str) and t.strip()]
        except Exception:
            scripts_text = []

        haystacks = scripts_text if scripts_text else [html]

        total_page_re = re.compile(r"FR\._p\.reportTotalPage\s*=\s*(?P<total>\d+)")
        for text in haystacks:
            m = total_page_re.search(text)
            if m:
                return int(m.group("total"))

        raise ValueError("FR reportTotalPage not found in html")

    @staticmethod
    def extract_course_scores_from_fr_form_html(html: str) -> Tuple[List[Dict[str, Any]], str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not html:
            raise ValueError("empty html")

        try:
            doc = lxml_html.fromstring(html)
        except Exception as e:
            raise ValueError(f"invalid html: {e}")

        def norm_text(s: str) -> str:
            s = s.replace("\u3000", " ")
            s = " ".join(s.split())
            return s

        def normalize_grade_text(s: str) -> str:
            #
            s = norm_text(s)
            return (
                s.replace('\uff0b', "+")
                .replace('\uff0d', "-")
                .replace('\u2014', "-")
            )

        cn_num_map = {'\u4e00': 1, '\u4e8c': 2, '\u4e09': 3, '\u56db': 4, '\u4e94': 5, '\u516d': 6}

        def parse_term_display(text: str) -> Optional[str]:
            text = norm_text(text)
            if not text or '\u5b66\u5e74' not in text or '\u5b66\u671f' not in text:
                return None

            #
            m = re.search(
                '(?P<y1>\\d{4})\\s*-\\s*(?P<y2>\\d{4})\\s*\u5b66\u5e74\\s*(?P<term>[^\\s]+)\\s*\u5b66\u671f',
                text,
            )
            if not m:
                return None

            y1 = m.group("y1")
            y2 = m.group("y2")
            term_display = m.group("term")

            #
            term_no: Optional[int] = None
            if term_display.isdigit():
                term_no = int(term_display)
            else:
                #
                m2 = re.match('\u7b2c(?P<cn>[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d])', term_display)
                if m2:
                    term_no = cn_num_map.get(m2.group("cn"))

            if term_no is None:
                return None

            return f"{y1}-{y2}-{term_no}"

        #
        tbody_nodes = doc.xpath('//tbody[contains(concat(" ", normalize-space(@class), " "), " rows-height-counter ")]')
        if not tbody_nodes:
            tbody_nodes = doc.xpath('//tbody')
        tbody = tbody_nodes[0] if tbody_nodes else None
        if tbody is None:
            raise ValueError("no tbody found in html")

        rows = tbody.xpath('./tr')
        courses: List[Dict[str, Any]] = []
        current_term: Optional[str] = None
        last_term: Optional[str] = None

        for tr in rows:
            tds = tr.xpath('./td')
            if not tds:
                continue

            #
            if len(tds) == 1:
                term_text = norm_text(tds[0].text_content())
                parsed_term = parse_term_display(term_text)
                if parsed_term:
                    current_term = parsed_term
                    last_term = parsed_term
                continue

            #
            if len(tds) < 3:
                continue

            course_name = norm_text(tds[0].text_content())
            credit_text = norm_text(tds[1].text_content())
            score_text = normalize_grade_text(tds[2].text_content())

            if not course_name or course_name in {'\u8bfe\u7a0b', '\u5b66\u5206', '\u6210\u7ee9'}:
                continue
            if course_name == '\u8bfe\u7a0b' and credit_text == '\u5b66\u5206' and score_text == '\u6210\u7ee9':
                continue
            if current_term is None:
                #
                continue

            try:
                course_credit = float(credit_text)
            except Exception:
                #
                continue

            #
            course_score: Union[float, str]
            if re.fullmatch(r"\d+", score_text):
                course_score = float(score_text)
            elif re.fullmatch(r"\d+\.\d+", score_text):
                course_score = float(score_text)
            else:
                course_score = score_text

            try:
                gpa = score_to_gpa(course_score)
            except (ValueError, TypeError):
                #
                gpa = None

            courses.append(
                {
                    "courseName": course_name,
                    "coursePoint": course_credit,
                    "score": course_score,
                    "term": current_term,
                    "gpa": gpa,
                }
            )

        if last_term is None:
            raise ValueError("no term found in html")

        return courses, last_term

    def reported_grade(self, student_id: str, term: Union[List[str], str, None] = None) -> List:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        response = self.session.get("https://jwxt.xjtu.edu.cn/jwapp/sys/frReport2/show.do",
                                    params={"reportlet": "bkdsglxjtu/XAJTDX_BDS_CJ.cpt",
                                            "xh": student_id})
        html = response.text
        #
        session_id = self.extract_fr_session_id_from_html(html)
        #
        first_page = (self.session.get("https://jwxt.xjtu.edu.cn/jwapp/sys/frReport2/show.do",
                                      params={"_": int(time.time() * 1000),
                                              "__boxModel__": "true",
                                              "op": "page_content",
                                              "sessionID": session_id,
                                              "pn": 1})
                      .text)
        total_page = self.extract_fr_report_total_page_from_html(first_page)
        all_courses: List[Dict[str, Any]] = []
        #
        page_courses, last_term = self.extract_course_scores_from_fr_form_html(first_page)
        all_courses.extend(page_courses)
        #
        for pn in range(2, total_page + 1):
            page_html = (self.session.get("https://jwxt.xjtu.edu.cn/jwapp/sys/frReport2/show.do",
                                          params={"_": int(time.time() * 1000),
                                                  "__boxModel__": "true",
                                                  "op": "page_content",
                                                  "sessionID": session_id,
                                                  "pn": pn})
                         .text)
            page_courses, _ = self.extract_course_scores_from_fr_form_html(page_html)
            all_courses.extend(page_courses)
        #
        if term is not None:
            if isinstance(term, str):
                term = [term]
            all_courses = [x for x in all_courses if x["term"] in term]
        return all_courses
