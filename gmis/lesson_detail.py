#
import datetime
from typing import Optional, Any, Dict, List

import requests
from lxml import html as lxml_html


def parse_from_html(html_text: str) -> Dict[str, Any]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    doc = lxml_html.fromstring(html_text)

    def norm(s: str) -> str:
        return " ".join((s or "").split()).strip()

    def strip_colon(s: str) -> str:
        return norm(s).rstrip('\uff1a:').strip()

    #
    captions = doc.xpath('//td[contains(@class, "tdCaption")]')
    caption_map: Dict[str, Any] = {}
    for cap in captions:
        key = strip_colon(cap.text_content())
        #
        val_td = cap.getnext()
        if val_td is not None and val_td.tag.lower() == "td":
            caption_map[key] = val_td

    def get_text(label: str) -> str:
        td = caption_map.get(label)
        if td is None:
            return ""
        return norm(td.text_content())

    def to_int_if_possible(s: str):
        t = s.strip()
        try:
            return int(t)
        except Exception:
            return t

    #
    result: Dict[str, Any] = {
        '\u8bfe\u7a0b\u7f16\u53f7': get_text('\u8bfe\u7a0b\u7f16\u53f7'),
        '\u8bfe\u7a0b\u540d\u79f0': get_text('\u8bfe\u7a0b\u540d\u79f0'),
        '\u5b66\u6821\u7edf\u4e00\u8bfe\u7a0b\u7f16\u53f7': get_text('\u5b66\u6821\u7edf\u4e00\u8bfe\u7a0b\u7f16\u53f7'),
        '\u5f00\u8bfe\u5b63\u8282': get_text('\u5f00\u8bfe\u5b63\u8282'),
        '\u8bfe\u7a0b\u7ea7\u522b': get_text('\u8bfe\u7a0b\u7ea7\u522b'),
        '\u8bfe\u7a0b\u7c7b\u522b': get_text('\u8bfe\u7a0b\u7c7b\u522b'),
        '\u662f\u5426\u516c\u5171\u8bfe': get_text('\u662f\u5426\u516c\u5171\u8bfe'),
        '\u8003\u8bd5\u65b9\u5f0f': get_text('\u8003\u8bd5\u65b9\u5f0f'),
        '\u4f53\u7f8e\u80b2\u8bfe\u7a0b': get_text('\u4f53\u7f8e\u80b2\u8bfe\u7a0b'),
        '\u662f\u5426\u901a\u9009\u8bfe': get_text('\u662f\u5426\u901a\u9009\u8bfe'),
        '\u5b66\u5206': to_int_if_possible(get_text('\u5b66\u5206')),
        '\u603b\u5b66\u65f6': to_int_if_possible(get_text('\u603b\u5b66\u65f6')),
        '\u7406\u8bba\u5b66\u65f6': to_int_if_possible(get_text('\u7406\u8bba\u5b66\u65f6')),
        '\u4e0a\u673a\u5b66\u65f6': to_int_if_possible(get_text('\u4e0a\u673a\u5b66\u65f6')),
        '\u5b9e\u8df5\u5b66\u65f6': to_int_if_possible(get_text('\u5b9e\u8df5\u5b66\u65f6')),
        '\u5b9e\u9a8c\u5b66\u65f6': to_int_if_possible(get_text('\u5b9e\u9a8c\u5b66\u65f6')),
        '\u8bfe\u7a0b\u8d1f\u8d23\u4eba': get_text('\u8bfe\u7a0b\u8d1f\u8d23\u4eba'),
        '\u6388\u8bfe\u65b9\u5f0f': get_text('\u6388\u8bfe\u65b9\u5f0f'),
        '\u6388\u8bfe\u8bed\u8a00': get_text('\u6388\u8bfe\u8bed\u8a00'),
        '\u82f1\u6587\u8bd1\u540d': get_text('\u82f1\u6587\u8bd1\u540d'),
        '\u8bfe\u7a0b\u7b80\u4ecb': get_text('\u8bfe\u7a0b\u7b80\u4ecb'),
    }

    #
    team_list: List[Dict[str, str]] = []
    team_td = caption_map.get('\u6559\u5b66\u56e2\u961f')
    if team_td is not None:
        for a in team_td.xpath(".//a"):
            name = norm(a.text_content())
            href = a.get("href") or ""
            if name:
                team_list.append({"name": name, "link": href})
    result['\u6559\u5b66\u56e2\u961f'] = team_list

    #
    def parse_table_by_id(table_id: str) -> List[Dict[str, str]]:
        tables = doc.xpath(f'//table[@id="{table_id}"]')
        if not tables:
            return []
        table = tables[0]

        #
        no_data = table.xpath('.//tbody//tr[.//td[contains(normalize-space(.), "\u6ca1\u6709\u76f8\u5173\u6570\u636e")]]')
        if no_data:
            return []

        headers = [norm(h.text_content()) for h in table.xpath("./thead//th|./thead//td")]
        rows = []
        for tr in table.xpath("./tbody/tr"):
            tds = tr.xpath("./td")
            if not tds:
                continue
            row = {}
            for i, td in enumerate(tds):
                if i < len(headers):
                    row[headers[i]] = norm(td.text_content())
            #
            if any(v for v in row.values()):
                rows.append(row)
        return rows

    result['\u8bfe\u7a0b\u6559\u6750'] = parse_table_by_id("jcxx")
    result['\u4e3b\u8981\u53c2\u8003\u4e66'] = parse_table_by_id("cksxx")
    result['\u6559\u5b66\u65e5\u5386'] = parse_table_by_id("jxrltab")

    return result


class GraduateLessonDetail:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

    def lesson_detail(self, lesson_id: str, year: Optional[int] = None) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if year is None:
            #
            today = datetime.date.today()
            if today.month >= 9:
                year = today.year
            else:
                year = today.year - 1

        response = self.session.get(f"https://gmis.xjtu.edu.cn/pyxx/pygl/kckk/view/new/{lesson_id}/{year}")
        response.raise_for_status()

        return parse_from_html(response.text)
