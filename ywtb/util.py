import random
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timedelta

import jwt

from auth import ServerError, YWTB_LOGIN_URL
from auth.new_login import NewLogin


class YWTBLogin(NewLogin):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session=None, visitor_id=None):
        super().__init__(YWTB_LOGIN_URL, session, visitor_id=visitor_id)

    def postLogin(self, login_response):
        parse_result = urlparse(login_response.url)
        #
        try:
            x_token_id = parse_qs(parse_result.query)['ticket'][0]
        except (KeyError, IndexError):
            raise ServerError(500, '\u7531\u4e8e\u670d\u52a1\u5668\u95ee\u9898\uff0c\u767b\u5f55\u5931\u8d25\u3002')
        #
        #
        #
        # {
        #     "identityTypeCode": "S01",
        #     "aud": "https://ywtb.xjtu.edu.cn/?path=https%3A%2F%2Fywtb.xjtu.edu.cn%2Fmain.html%23%2F",
        #
        #     "organizationCode": "...",
        #     "iss": "https://login.xjtu.edu.cn/cas",
        #
        #     "lang": "zh",
        #     "exp": 1756260247,
        #     "iat": 1756202647,
        #     "jti": "..."
        # }
        #
        #
        #
        decoded = jwt.decode(x_token_id, "", algorithms="HS512", options={"verify_signature": False})
        #
        self.session.headers.update({
            "x-device-info": "PC",
            "x-terminal-info": "PC",
            "x-id-token": decoded['idToken']
        })


class YWTBUtil:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session):
        self.session = session

    def getUserInfo(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.get("https://authx-service.xjtu.edu.cn/personal/api/v1/personal/me/user",
                                    headers={"Referer": "https://ywtb.xjtu.edu.cn/main.html"})
        try:
            data = response.json()
        except Exception as e:
            raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u65e0\u6cd5\u89e3\u6790\u7684\u6570\u636e\u3002') from e
        if response.status_code != 200:
            raise ServerError(response.status_code, data.get("message", '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u9519\u8bef\u4fe1\u606f\u3002'))
        return data["data"]

    def getStartOfTerm(self, timestamp):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        #
        #
        #
        year_start, year_end, term = timestamp.split('-')
        if term == '1':
            #
            possible_starts = [f"{year_start}-08-{day:02d}" for day in range(1, 36, 7)] + \
                             [f"{year_start}-09-{day:02d}" for day in range(1, 36, 7)]
            right_semester = '\u7b2c\u4e00\u5b66\u671f'
        elif term == '2':
            #
            possible_starts = [f"{year_end}-02-{day:02d}" for day in range(1, 36, 7)] + \
                             [f"{year_end}-03-{day:02d}" for day in range(1, 36, 7)]
            right_semester = '\u7b2c\u4e8c\u5b66\u671f'
        else:
            raise ValueError('\u53ea\u652f\u6301\u6625\u5b63/\u79cb\u5b63\u5b66\u671f\u7684\u67e5\u8be2\uff08\u672b\u5c3e\u4e3a 1/2\uff09')

        response = self.session.get("https://ywtb.xjtu.edu.cn/portal-api/v1/calendar/share/schedule/getWeekOfTeaching",
                                    params={"today": ','.join(possible_starts), "random_number": random.randint(100, 999)})
        data = response.json()
        cleaned_list = []
        for i in range(len(data['data']['data']['date'])):
            #
            cleaned_list.append((data['data']['data']['date'][i], data['data']['data']['semesterAlilist'][i], data['data']['data']['semesterlist'][i],
                                 possible_starts[i]))

        for week_str, semester_name, semester_id, date in cleaned_list:
            if semester_id == f"{year_start}-{year_end}" and semester_name == right_semester and week_str == '1':
                #
                date_obj = datetime.strptime(date, "%Y-%m-%d")
                start_of_term = date_obj - timedelta(days=date_obj.weekday())
                return start_of_term.strftime("%Y-%m-%d")

        raise ServerError(500, '\u65e0\u6cd5\u786e\u5b9a\u5b66\u671f\u5f00\u59cb\u65f6\u95f4')
