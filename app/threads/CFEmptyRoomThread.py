import datetime
from typing import Optional, List

import requests
from PyQt5.QtCore import pyqtSignal

from ..threads.ProcessWidget import ProcessThread
from ..utils import logger
from ..utils.cache import CacheManager


class CFEmptyRoomThread(ProcessThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    result = pyqtSignal(dict)
    success = pyqtSignal(str, str)

    def __init__(self, campus_name=None, building_names: Optional[List[str]] = None, date: datetime.date=None, parent=None):
        super().__init__(parent)

        self.campus_name = campus_name
        self.building_names = building_names
        self.date = date
        self.util = None

    def run(self):
        #
        self.can_run = True
        self.messageChanged.emit(self.tr('\u6b63\u5728\u4ece Cloudflare CDN \u83b7\u53d6\u6570\u636e...'))
        self.progressChanged.emit(10)
        try:
            cache_manager = CacheManager()
            data = cache_manager.read_expire_json(f"empty_room_cloudflare_{self.date}.json", 1)
            if data is None:
                response = requests.get("https://gh-release.xjtutoolbox.com/",
                                    params={"file": f"static/empty_room/{self.date.isoformat()}.json"})
                if response.status_code == 404:
                    self.error.emit('\u65e0\u6570\u636e', self.tr('\u5f53\u5929\u6682\u65e0\u7a7a\u95f2\u6559\u5ba4\u6570\u636e\uff0c\u8bf7\u7a0d\u540e\u518d\u8bd5\u3002'))
                    self.canceled.emit()
                    return
                response.raise_for_status()
                data = response.json()

            self.progressChanged.emit(80)
            self.messageChanged.emit(self.tr('\u6b63\u5728\u751f\u6210\u7ed3\u679c...'))
            cache_manager.write_expire_json(f"empty_room_cloudflare_{self.date}.json", data, True)

            result = {}
            for name in self.building_names:
                if name not in data.get(self.campus_name, {}):
                    self.error.emit('\u65e0\u6570\u636e', self.tr(f"\u5f53\u5929\u6682\u65e0 {self.campus_name} - {name} \u7684\u7a7a\u95f2\u6559\u5ba4\u6570\u636e\uff0c\u8bf7\u7a0d\u540e\u518d\u8bd5\u3002"))
                    self.canceled.emit()
                    return

                for one_classroom in data[self.campus_name][name]:
                    result[one_classroom] = data[self.campus_name][name][one_classroom]

            self.progressChanged.emit(100)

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
            self.success.emit("", self.tr('\u67e5\u8be2\u6210\u529f'))
            self.result.emit(result)
            self.hasFinished.emit()
