from PyQt5.QtCore import QThread, pyqtSignal

from app.utils import logger
from auth import get_session
from schedule.holiday import get_holiday_days


class HolidayThread(QThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    result = pyqtSignal(list)
    error = pyqtSignal(str, str)

    def run(self):
        try:
            data = get_holiday_days(get_session())
            self.result.emit(data)
        except Exception:
            logger.error('\u8bf7\u6c42\u8282\u5047\u65e5\u4fe1\u606f\u5931\u8d25\uff1a', exc_info=True)
            self.error.emit("", self.tr('\u83b7\u53d6\u8282\u5047\u65e5\u4fe1\u606f\u5931\u8d25\uff0c\u8bf7\u7a0d\u540e\u91cd\u8bd5'))
