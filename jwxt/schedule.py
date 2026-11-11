from datetime import datetime

import requests


class Schedule:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

        #
        self._termString = None

    @property
    def termString(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._termString is None:
            self._termString = self.getCurrentTerm()
        return self._termString

    def getCurrentTerm(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wdkb/modules/jshkcb/dqxnxq.do",
                                     headers={
                                         'Accept': 'application/json, text/javascript, */*; q=0.01'
                                     })
        data = response.json()
        return data["datas"]["dqxnxq"]["rows"][0]["DM"]

    def getExamSchedule(self, timestamp=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if timestamp is None:
            if self._termString is None:
                self._termString = self.getCurrentTerm()
            timestamp = self._termString

        response = self.session.post(
            'https://jwxt.xjtu.edu.cn/jwapp/sys/studentWdksapApp/modules/wdksap/wdksap.do',
            data={
                "XNXQDM": timestamp,
                "*order": "-KSRQ,-KSSJMS"
            }
        )
        data = response.json()
        return data['datas']['wdksap']['rows']

    def getSchedule(self, timestamp=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if timestamp is None:
            if self._termString is None:
                self._termString = self.getCurrentTerm()
            timestamp = self._termString

        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/wdkb/modules/xskcb/xskcb.do",
                                     data={
                                         "XNXQDM": timestamp
                                     })
        data = response.json()

        return data["datas"]["xskcb"]["rows"]

    def getStartOfTerm(self, timestamp=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if timestamp is None:
            if self._termString is None:
                self._termString = self.getCurrentTerm()
            timestamp = self._termString

        response = self.session.post(
            'https://jwxt.xjtu.edu.cn/jwapp/sys/wdkb/modules/jshkcb/cxjcs.do',
            data={
                'XN': timestamp.split('-')[0] + '-' + timestamp.split('-')[1],
                'XQ': timestamp.split('-')[2]
            }
        )
        data = response.json()
        return datetime.strptime(data['datas']['cxjcs']['rows'][0]["XQKSRQ"].split(' ')[0], '%Y-%m-%d').date()
