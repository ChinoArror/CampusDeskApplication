from typing import List, Dict

import requests

from auth import ServerError


class JWXTUtil:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, session: requests.Session):
        self.session = session

    def getUserRoles(self) -> List[Dict[str, str]]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.get(
            "https://jwxt.xjtu.edu.cn/jwapp/sys/homeapp/api/home/currentUser.do",
            headers={
                "Referer": "https://jwxt.xjtu.edu.cn/jwapp/sys/homeapp/home/index.html?av=&contextPath=/jwapp"
            }
        )
        response.raise_for_status()
        result = response.json()
        if result["code"] != '0':
            raise ServerError(message=result["msg"], code=result["code"])

        data = []
        try:
            for one in result["datas"]["userGroups"]:
                data.append({
                    "roleId": one["roleId"],
                    "roleName": one["roleName"],
                    "currentRole": one["currentRole"]
                })
        except KeyError:
            raise ServerError(message='\u670d\u52a1\u5668\u8fd4\u56de\u7684\u6570\u636e\u683c\u5f0f\u4e0d\u6b63\u786e\uff0c\u65e0\u6cd5\u89e3\u6790\u7528\u6237\u8eab\u4efd\u4fe1\u606f\u3002', code=104)

        return data

    def getCurrentUserRole(self) -> Dict[str, str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        roles = self.getUserRoles()
        for one in roles:
            if one["currentRole"]:
                return one
        raise ServerError(message='\u65e0\u6cd5\u627e\u5230\u5f53\u524d\u7528\u6237\u8eab\u4efd\u3002', code=105)

    def setUserRole(self, roleId: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = self.session.post("https://jwxt.xjtu.edu.cn/jwapp/sys/homeapp/api/home/changeAppRole.do",
                                     data={"appRole": roleId})
        response.raise_for_status()

    def setRoleToStudent(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        all_roles = self.getUserRoles()
        current_role = None
        for one in all_roles:
            if one["currentRole"]:
                current_role = one
                break
        if current_role is None:
            raise ServerError(message='\u65e0\u6cd5\u627e\u5230\u5f53\u524d\u7528\u6237\u8eab\u4efd\u3002', code=105)

        if current_role["roleName"] != '\u5b66\u751f':
            for one in all_roles:
                if one["roleName"] == '\u5b66\u751f':
                    self.setUserRole(one["roleId"])
                    return
            raise ServerError(message='\u5f53\u524d\u8d26\u6237\u4e0d\u5305\u542b\u5b66\u751f\u8eab\u4efd\uff0c\u65e0\u6cd5\u5207\u6362\u5230\u5b66\u751f\u8eab\u4efd\u3002', code=106)
