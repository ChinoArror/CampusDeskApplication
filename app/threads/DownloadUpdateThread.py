import os
import platform
import time
from typing import List, Optional

import requests
from PyQt5.QtCore import QStandardPaths

from app.components.ProgressInfoBar import ProgressBarThread
from app.utils import CACHE_DIRECTORY, logger


class DownloadUpdateThread(ProgressBarThread):
    def __init__(self, download_url: List[str], download_file_path: Optional[str] = None, total_size: Optional[int] = None, parent=None):
        super().__init__(parent)
        if download_file_path is None:
            #
            #
            if platform.system() == "Darwin":
                #
                random_bytes = os.urandom(2).hex()
                download_file_path = os.path.join(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation), f"XJTUToolBox_{random_bytes}.dmg")
            else:
                download_file_path = os.path.join(CACHE_DIRECTORY, "update.zip")

        self.download_file_path = download_file_path
        self.download_urls = download_url
        self.best_url: Optional[str] = None
        self.progress = 0
        self.file_size = total_size

    def test_download_speed(self, url: str, test_size: int = 1024 * 1024) -> float:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            start_time = time.perf_counter()
            headers = {'Range': f'bytes=0-{test_size-1}'}
            response = requests.get(url, headers=headers, stream=True, timeout=10)
            response.raise_for_status()
            
            downloaded = 0
            for chunk in response.iter_content(chunk_size=8192):
                downloaded += len(chunk)
                #
                if downloaded >= test_size:
                    break
            
            end_time = time.perf_counter()
            elapsed_time = end_time - start_time
            
            if elapsed_time > 0:
                speed = downloaded / elapsed_time
                logger.warning(f"\u6d4b\u8bd5URL {url[:50]}... \u901f\u5ea6: {speed / 1024 / 1024:.2f} MB/s")
                return speed
            
        except Exception as e:
            logger.warning(f"\u6d4b\u8bd5URL {url[:50]}... \u5931\u8d25: {e}")
        
        return 0.0
    
    def select_best_url(self) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        logger.info(f"\u6b63\u5728\u6d4b\u8bd5 {len(self.download_urls)} \u4e2a\u4e0b\u8f7d\u6e90\u7684\u901f\u5ea6...")
        
        best_url = self.download_urls[0]  #
        best_speed = 0.0
        
        for url in self.download_urls:
            speed = self.test_download_speed(url)
            if speed > best_speed:
                best_speed = speed
                best_url = url
        
        logger.warning(f"\u9009\u62e9\u6700\u4f73\u4e0b\u8f7d\u6e90: {best_url[:50]}... (\u901f\u5ea6: {best_speed / 1024 / 1024:.2f} MB/s)")
        return best_url

    def run(self):
        self.can_run = True
        self.progress = 0

        try:
            #
            self.best_url = self.select_best_url()
            
            if self.file_size is None:
                response = requests.head(self.best_url)
                self.file_size = int(response.headers.get('Content-Length', 0))
            self.titleChanged.emit("")
            self.messageChanged.emit(self.tr('\u6b63\u5728\u4e0b\u8f7d\u66f4\u65b0...'))

            with requests.get(self.best_url, stream=True) as r:
                with open(self.download_file_path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=1024):
                        if chunk:
                            f.write(chunk)
                            self.progress += len(chunk)
                            self.progressChanged.emit(int(self.progress / self.file_size * 100))
                        if not self.can_run:
                            break

            if not self.can_run:
                if os.path.exists(self.download_file_path):
                    os.remove(self.download_file_path)
                self.canceled.emit()
            else:
                self.hasFinished.emit()
        except Exception:
            logger.error(self.tr('\u4e0b\u8f7d\u66f4\u65b0\u5931\u8d25\uff1a'), exc_info=True)
            self.error.emit("", self.tr('\u4e0b\u8f7d\u66f4\u65b0\u5931\u8d25'))
            self.canceled.emit()
