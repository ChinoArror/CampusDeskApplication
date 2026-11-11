from typing import Optional, List

import requests
from PyQt5.QtCore import pyqtSignal

from auth import ServerError
from jwxt.empty_room import EmptyRoom
from ..sessions.jwxt_session import JWXTSession
from ..threads.ProcessWidget import ProcessThread
from ..utils import accounts, logger, cfg, request_mfa
from ..utils.cache import CacheManager
from ..utils.mfa import MFACancelledError, MFAUnavailableError
from ..utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError


class EmptyRoomThread(ProcessThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    result = pyqtSignal(dict)
    success = pyqtSignal(str, str)

    def __init__(self, campus_name=None, building_names: Optional[List[str]] = None, date=None, parent=None):
        super().__init__(parent)

        self.campus_name = campus_name
        self.building_names = building_names
        self.date = date
        self.util = None
        #
        self.account = None

    @property
    def session(self) -> JWXTSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.account.session_manager.get_session("jwxt")

    def login(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.setIndeterminate.emit(True)
        self.messageChanged.emit(self.tr('\u6b63\u5728\u767b\u5f55\u6559\u52a1\u7cfb\u7edf...'))
        self.session.ensure_login(
            self.account.username,
            self.account.password,
            account=self.account,
            mfa_provider=self.account.session_manager.mfa_provider,
        )
        if not self.can_run:
            return False
        #
        self.util = EmptyRoom(self.session)
        self.setIndeterminate.emit(False)
        self.progressChanged.emit(90)

        return True

    def run(self):
        #
        self.can_run = True
        #
        self.account = accounts.current
        #
        if self.account is None:
            self.error.emit(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
            self.canceled.emit()
            return

        try:
            result = self.login()
            if not result:
                self.canceled.emit()
                return

            cache_manager = CacheManager()

            self.progressChanged.emit(95)
            self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97\u6821\u533a\u4ee3\u7801'))
            campus_cache = cache_manager.read_expire_json("empty_room_campus_code.json", 7)
            if campus_cache is not None:
                #
                campus_code_dict = campus_cache
            else:
                campus_code_dict = self.util.getCampusCode()
                cache_manager.write_expire_json("empty_room_campus_code.json", campus_code_dict, True)
            try:
                campus_code = campus_code_dict[self.campus_name]
            except KeyError:
                self.error.emit("", self.tr('\u672a\u77e5\u6821\u533a\uff1a') + self.campus_name)
                self.canceled.emit()
                return
            if not self.can_run:
                self.canceled.emit()
                return

            self.progressChanged.emit(100)
            self.messageChanged.emit(self.tr('\u6b63\u5728\u83b7\u5f97\u6559\u5b66\u697c\u4ee3\u7801'))
            #
            building_cache = cache_manager.read_expire_json("empty_room_building_code.json", 7)
            if building_cache is not None:
                #
                building_code_dict = building_cache
            else:
                building_code_dict = self.util.getBuildingCode()
                cache_manager.write_expire_json("empty_room_building_code.json", building_code_dict, True)
            building_codes = []
            for building in self.building_names:
                try:
                    building_codes.append(building_code_dict[building])
                except KeyError:
                    self.error.emit("", self.tr('\u672a\u77e5\u6559\u5b66\u697c\uff1a') + self.campus_name)
                    self.canceled.emit()
                    return
            if not self.can_run:
                self.canceled.emit()
                return

            #
            data_diction = cache_manager.read_expire_json(f"empty_room_result_{self.date}.json", 7)
            if data_diction is not None:
                pass

            result_diction = {}
            total_progress = 11 * len(building_codes)

            cache_diction = {}

            for i, building_code in enumerate(building_codes):
                #
                if not self.can_run:
                    self.canceled.emit()
                    return
                cache_diction[building_code] = {}
                if data_diction is not None and building_code in data_diction:
                    #
                    cache_diction[building_code] = data_diction[building_code]
                    all_classroom = cache_diction[building_code]['0']
                else:
                    all_classroom = self.util.getEmptyRoom(campus_code, building_code, self.date, 0, 0)

                for one_classroom in all_classroom:
                    result_diction[one_classroom["name"]] = {"status": [1 for _ in range(11)], "size": one_classroom["capacity"]}

                cache_diction[building_code]['0'] = all_classroom

                for period in range(1, 12):
                    self.progressChanged.emit(int((i * 12 + period) / total_progress * 100))
                    self.messageChanged.emit(self.tr(self.tr('\u6b63\u5728\u83b7\u53d6 ') + self.building_names[i] + self.tr(' \u6559\u5b66\u697c\u7b2c ') + str(period) + ' \u8282\u7684\u7a7a\u95f2\u4fe1\u606f'))
                    if data_diction is not None and building_code in data_diction and str(period) in data_diction[building_code]:
                        #
                        single_result = data_diction[building_code][str(period)]
                    else:
                        single_result = self.util.getEmptyRoom(campus_code, building_code, self.date, period, period)
                    if not self.can_run:
                        self.canceled.emit()
                        return
                    cache_diction[building_code][str(period)] = single_result

                    for single in single_result:
                        if single["name"] in result_diction:
                            result_diction[single["name"]]["status"][period - 1] = 0

        except QRCodeLoginCancelledError as e:
            logger.info('\u4e8c\u7ef4\u7801\u767b\u5f55\u5df2\u53d6\u6d88\uff1a%s', e)
            self.error.emit(self.tr('\u626b\u7801\u767b\u5f55\u5df2\u53d6\u6d88'), self.tr('\u5df2\u53d6\u6d88\u626b\u7801\u767b\u5f55\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
            self.canceled.emit()
        except QRCodeLoginUnavailableError as e:
            logger.error('\u4e8c\u7ef4\u7801\u767b\u5f55\u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
            self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), str(e))
            self.canceled.emit()
        except MFACancelledError as e:
            logger.info('MFA \u9a8c\u8bc1\u5df2\u53d6\u6d88\uff1a%s', e)
            self.error.emit(self.tr('\u5b89\u5168\u9a8c\u8bc1\u5df2\u53d6\u6d88'), self.tr('\u5df2\u53d6\u6d88\u5b89\u5168\u9a8c\u8bc1\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
            self.canceled.emit()
        except MFAUnavailableError as e:
            logger.error('MFA \u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
            self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), str(e))
            self.canceled.emit()
        except ServerError as e:
            logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
            if e.code == 102:
                self.error.emit(self.tr('\u767b\u5f55\u95ee\u9898'), self.tr('\u9700\u8981\u8fdb\u884c\u4e24\u6b65\u9a8c\u8bc1\uff0c\u8bf7\u524d\u5f80\u8d26\u6237\u754c\u9762\uff0c\u9009\u62e9\u5bf9\u5e94\u8d26\u6237\u8fdb\u884c\u9a8c\u8bc1\u3002'))
                request_mfa(self.account)
            else:
                self.error.emit(self.tr('\u670d\u52a1\u5668\u9519\u8bef'), e.message)
            self.canceled.emit()
        except requests.ConnectionError:
            logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u65e0\u7f51\u7edc\u8fde\u63a5'), self.tr('\u8bf7\u68c0\u67e5\u7f51\u7edc\u8fde\u63a5\uff0c\u7136\u540e\u91cd\u8bd5\u3002'))
            self.canceled.emit()
        except requests.RequestException as e:
            logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u7f51\u7edc\u9519\u8bef'), str(e))
            self.canceled.emit()
        except Exception as e:
            logger.error('\u5176\u4ed6\u9519\u8bef', exc_info=True)
            self.error.emit(self.tr('\u5176\u4ed6\u9519\u8bef'), str(e))
            self.canceled.emit()
        else:
            cache_manager.write_expire_json(f"empty_room_result_{self.date}.json", cache_diction, True)
            self.success.emit("", self.tr('\u67e5\u8be2\u6210\u529f'))
            self.result.emit(result_diction)
            self.hasFinished.emit()
