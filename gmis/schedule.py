import time

import requests

from .schedule_parser import parse_html_to_json, parse_current_semester, parse_semester_options


class GraduateSchedule:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session
        #
        self._schedule_page_cache = None
        #
        self._last_modified = None
        #
        self._term_value_map = None

    @staticmethod
    def timestampToTerm(timestamp: str) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        parts = timestamp.split('-')
        if len(parts) != 3:
            raise ValueError("Invalid timestamp format. Expected format: 'YYYY-YYYY-S', e.g., '2020-2021-1'")

        start_year = parts[0]
        semester = parts[2]

        if semester not in ['1', '2']:
            raise ValueError("Semester must be '1' or '2'")

        if semester == '1':
            term_code = f"{start_year}\u79cb"
        else:
            term_code = f"{int(start_year) + 1}\u6625"

        return term_code

    @staticmethod
    def termToTimestamp(term: str) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if len(term) < 5:
            raise ValueError("Invalid term format. Expected format: 'YYYY\u6625' or 'YYYY\u79cb', e.g., '2020\u6625'")

        year_part = term[:-1]
        semester_part = term[-1]

        if not year_part.isdigit() or len(year_part) != 4:
            raise ValueError("Year part must be a four-digit number")

        if semester_part not in ['\u6625', '\u79cb']:
            raise ValueError("Semester part must be '\u6625' or '\u79cb'")

        start_year = int(year_part)
        if semester_part == '\u79cb':
            timestamp = f"{start_year}-{start_year + 1}-1"
        else:
            timestamp = f"{start_year - 1}-{start_year}-2"

        return timestamp

    def getCurrentTerm(self, use_cache=True) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if use_cache and self._schedule_page_cache is not None and time.time() - self._last_modified < 600:
            #
            data = self._schedule_page_cache
        else:
            response = self.session.get('https://gmis.xjtu.edu.cn/pyxx/pygl/xskbcx')
            data = response.text
            #
            self._schedule_page_cache = data
            self._last_modified = time.time()

        #
        if self._term_value_map is None:
            self._term_value_map = parse_semester_options(data)

        return self.termToTimestamp(parse_current_semester(data))

    def getSchedule(self, timestamp=None, use_cache=True) -> list:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if timestamp is None:
            #
            if use_cache and self._schedule_page_cache is not None and time.time() - self._last_modified < 600:
                #
                data = self._schedule_page_cache
            else:
                response = self.session.get('https://gmis.xjtu.edu.cn/pyxx/pygl/xskbcx')
                data = response.text
                #
                self._schedule_page_cache = data
                self._last_modified = time.time()

            json_result = parse_html_to_json(data)
        else:
            #
            term_code = self.timestampToTerm(timestamp)
            if self._term_value_map is None:
                #
                response = self.session.get('https://gmis.xjtu.edu.cn/pyxx/pygl/xskbcx')
                data = response.text
                self._term_value_map = parse_semester_options(data)

            response = self.session.get('https://gmis.xjtu.edu.cn/pyxx/pygl/xskbcx/index/' + self._term_value_map[term_code])
            data = response.text
            json_result = parse_html_to_json(data)

        if self._term_value_map is None:
            self._term_value_map = parse_semester_options(data)

        return json_result

    def getStartOfTermMap(self) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        response = self.session.post('http://one2020.xjtu.edu.cn/EIP/schoolcalendar/terms.htm',
                                     headers={"Referer": "http://one2020.xjtu.edu.cn/EIP/edu/education/schoolcalendar/showCalendar.htm"})
        data = response.json()
        result = {}
        for one in data['data']:
            if '\u7b2c\u4e00\u5b66\u671f' in one['term_num']:
                semester_code = one['year_num'] + '-1'
            elif '\u7b2c\u4e8c\u5b66\u671f' in one['term_num']:
                semester_code = one['year_num'] + '-2'
            else:
                continue
            result[semester_code] = one['start_date']
        return result
