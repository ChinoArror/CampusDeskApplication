import requests

from jwxt.util import JWXTUtil

CAMPUS_BUILDING_DICT = {
    '\u5174\u5e86\u6821\u533a': [
        '\u4e3b\u697cA', '\u4e3b\u697cB', '\u4e3b\u697cC', '\u4e3b\u697cD', '\u4e2d2', '\u4e2d3', '\u897f2\u4e1c', '\u897f2\u897f', '\u5916\u6587\u697cA', '\u5916\u6587\u697cB', '\u4e1c1\u4e1c', '\u4e1c2', '\u4ef2\u82f1\u697c', '\u4e1c1\u897f', '\u65592\u897f', '\u65592\u697c', '\u4e2d1', '\u4e3b\u697cE\u5ea7', '\u5de5\u7a0b\u9986', '\u5de5\u7a0b\u574aA\u533a', '\u6587\u7ba1', '\u8ba1\u6559\u4e2d\u5fc3', '\u7530\u5bb6\u70b3'
    ],
    '\u96c1\u5854\u6821\u533a': [
        '\u4e1c\u914d\u697c', '\u5fae\u514d\u697c', '\u7efc\u5408\u697c', '\u6559\u5b66\u697c', '\u836f\u5b66\u697c', '\u89e3\u5256\u697c', '\u751f\u5316\u697c', '\u75c5\u7406\u697c', '\u897f\u914d\u697c', '\u4e00\u9644\u9662\u79d1\u6559\u697c', '\u4e8c\u9662\u6559\u5b66\u697c', '\u62a4\u7406\u697c', '\u536b\u6cd5\u697c'
    ],
    '\u66f2\u6c5f\u6821\u533a': [
        '\u897f\u4e00\u697c', '\u897f\u4e94\u697c', '\u897f\u56db\u697c', '\u897f\u516d\u697c'
    ],
    '\u521b\u65b0\u6e2f\u6821\u533a': [
        '1\u53f7\u5de8\u6784', '2\u53f7\u5de8\u6784', '3\u53f7\u5de8\u6784', '4\u53f7\u5de8\u6784', '5\u53f7\u5de8\u6784', '9\u53f7\u5de8\u6784', '18\u53f7\u5de8\u6784', '19\u53f7\u5de8\u6784', '20\u53f7\u5de8\u6784', '21\u53f7\u5de8\u6784', '\u56fe\u4e66\u9986', '2\u53f7\u7eff\u6954', '3\u53f7\u7eff\u6954', '\u4e3b\u697c\u8fd0\u52a8\u573a', '\u5de5\u7a0b\u535a\u7269\u9986-\u521b\u65b0\u6e2f'
    ],
    '\u82cf\u5dde\u6821\u533a': [
        '\u516c\u5171\u5b66\u96625\u53f7\u697c'
    ]
}


class EmptyRoom:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.session = session

        #
        self._utils = JWXTUtil(session)
        self._utils.setRoleToStudent()

    def getCampusCode(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/code/83a986fc-e677-400e-99a4-c7bb39c2ca35.do",
                                     headers={
                                         "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                                         "Referer": "https://jwxt.xjtu.edu.cn/jwapp/sys/kxjas/*default/index.do"
                                     })
        data = response.json()
        diction = {}
        for one in data["datas"]["code"]["rows"]:
            diction[one["name"]] = one["id"]
        return diction

    def getBuildingCode(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/code/551fbcc3-cf07-4566-af1e-fc7ce272ddc1.do",
                                     headers={
                                         "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                                         "Referer": "https://jwxt.xjtu.edu.cn/jwapp/sys/kxjas/*default/index.do"
                                     })
        data = response.json()
        diction = {}
        for one in data["datas"]["code"]["rows"]:
            diction[one["name"]] = one["id"]
        return diction

    def getEmptyRoom(self, campusCode, buildingCode, date, startTime, endTime):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post(
            "https://jwxt.xjtu.edu.cn/jwapp/sys/kxjas/modules/kxjscx/cxkxjs.do",
            data={
                "XXXQDM": campusCode,
                "JXLDM": buildingCode,
                "KXRQ": date,
                "KSJC": startTime,
                "JSJC": endTime,
                "pageSize": 500,
                "pageNumber": 1
            }
        )
        data = response.json()
        result = []
        for one in data['datas']['cxkxjs']['rows']:
            #
            #
            if one["JASLXDM"] is None:
                continue
            #
            #
            if '\u6d4b\u8bd5\u4e13\u7528' in one["JASMC"]:
                continue
            result.append({
                "name": one["JASMC"],
                "buildingName": one["JXLDM_DISPLAY"],
                "type": one["JASLXDM_DISPLAY"],
                "capacity": one["SKZWS"],
                "exam_capacity": one["KSZWS"],
                "campusName": one["XXXQDM_DISPLAY"]
            })
        return result

    def getEmptyRoomInDay(self, campusCode, buildingCode, date):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        result = {}
        for i in range(1, 12):
            emptyRooms = self.getEmptyRoom(campusCode, buildingCode, date, i, i)
            result[i] = emptyRooms
        return result
