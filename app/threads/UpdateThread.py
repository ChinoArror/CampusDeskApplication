#
#
import os.path
import subprocess
import sys

from PyQt5.QtCore import Qt, QThread, pyqtSignal, QUrl, QStandardPaths
from PyQt5.QtGui import QDesktopServices
from qfluentwidgets import InfoBar, InfoBarPosition, MessageBox

from packaging.version import parse

from auth import get_session
from .DownloadUpdateThread import DownloadUpdateThread
from ..components.CustomMessageBox import MessageBoxUpdate
from ..components.ProgressInfoBar import ProgressInfoBar
from ..utils import logger, CACHE_DIRECTORY
from ..utils.config import cfg
from enum import Enum
import requests
import platform
import markdown

from ..utils.fastest_mirror import FastestMirror


class UpdateStatus(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    NO_UPDATE = 1
    #
    UPDATE_EXE_AVAILABLE = 2
    #
    UPDATE_AVAILABLE = 3
    #
    FAILURE = 0


class UpdateThread(QThread):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    updateSignal = pyqtSignal(UpdateStatus)

    def __init__(self, timeout=10):
        super().__init__()
        self.title = None
        self.content = None
        self.asset_urls = []
        #
        self.fail_reason = None
        self.total_size = 0
        self.timeout = timeout  #
        self.session = get_session()

    def fetch_latest_release_info(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        response = requests.get(
            FastestMirror.get_github_api_mirror("yan-xiaoo", "XJTUToolbox", not cfg.prereleaseEnable.value),
            timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()[0] if cfg.prereleaseEnable.value else response.json()

    @staticmethod
    def generate_cloudflare_service_url(version, original_download_url):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return f"https://gh-release.xjtutoolbox.com/?file=releases/{version}/{original_download_url.split('/')[-1]}"

    @staticmethod
    def get_download_url_from_assets(assets):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        system = platform.system()

        def find_asset(name_suffix):
            for asset in assets:
                name = asset.get("name", "").lower()
                if name.endswith(name_suffix):
                    return asset.get("browser_download_url"), asset.get("size")
            return None, None

        if system == "Windows":
            return find_asset("-windows.zip")
        elif system == "Darwin":
            arc = platform.machine().lower()
            if arc in ("arm64", "aarch64"):
                return find_asset("-macos-arm64.dmg")
            elif arc in ("x86_64", "amd64"):
                return find_asset("-macos-x86_64.dmg")

        return None, None

    def run(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            data = self.fetch_latest_release_info()

            version = data["tag_name"]
            content = data["body"]
            asset_url, self.total_size = self.get_download_url_from_assets(data["assets"])

            if asset_url is None:
                cloudflare_asset_url = None
            else:
                cloudflare_asset_url = self.generate_cloudflare_service_url(version, asset_url)

            if parse(version) > cfg.version:
                self.title = f"\u53d1\u73b0\u65b0\u7248\u672c\uff1a{cfg.version} \u2014\u2014> {parse(version)}\n\u66f4\u65b0\u65e5\u5fd7: "
                self.content = "<style>a {color: #f18cb9; font-weight: bold;}</style>" + markdown.markdown(content)
                self.asset_urls = [asset_url, cloudflare_asset_url]
                #
                if asset_url is not None and cloudflare_asset_url is not None and getattr(sys, 'frozen', False):
                    self.updateSignal.emit(UpdateStatus.UPDATE_EXE_AVAILABLE)
                else:
                    self.updateSignal.emit(UpdateStatus.UPDATE_AVAILABLE)
            else:
                self.updateSignal.emit(UpdateStatus.NO_UPDATE)
        except requests.HTTPError as e:
            if e.response.status_code == 404:
                self.updateSignal.emit(UpdateStatus.NO_UPDATE)
            elif e.response.status_code == 403 and "rate limit exceeded for url" in str(e):
                logger.error(self.tr('\u68c0\u67e5\u66f4\u65b0\u5931\u8d25\uff1aGitHub API \u8d85\u51fa\u8bf7\u6c42\u9650\u5236'))
                self.fail_reason = self.tr('GitHub API \u8d85\u51fa\u8bf7\u6c42\u9650\u5236\uff0c\u8bf7\u5c1d\u8bd5\u5173\u95ed\u4ee3\u7406')
                self.updateSignal.emit(UpdateStatus.FAILURE)
            else:
                logger.error(self.tr('\u68c0\u67e5\u66f4\u65b0\u5931\u8d25\uff1a'), exc_info=True)
                self.updateSignal.emit(UpdateStatus.FAILURE)
        except Exception:
            logger.error(self.tr('\u68c0\u67e5\u66f4\u65b0\u5931\u8d25\uff1a'), exc_info=True)
            self.updateSignal.emit(UpdateStatus.FAILURE)


def checkUpdate(self, timeout=5):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def handle_cover():
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if os.path.exists(self.download_thread.download_file_path):
            system = platform.system()
            if system == "Windows":
                box = MessageBox(
                    self.tr('\u66f4\u65b0\u4e0b\u8f7d\u5b8c\u6210'),
                    self.tr('\u9700\u8981\u91cd\u542f\u7a0b\u5e8f\u4ee5\u5b8c\u6210\u66f4\u65b0'),
                    parent=self.window()
                )
                box.yesButton.setText(self.tr('\u91cd\u542f'))
                box.cancelButton.setVisible(False)
                if box.exec():
                    file_path = self.download_thread.download_file_path
                    source_file = os.path.abspath("../XJTUToolbox Updater.exe")
                    subprocess.Popen([source_file, file_path], creationflags=subprocess.DETACHED_PROCESS, cwd="../")
                    sys.exit(0)
            elif system == "Darwin":
                box = MessageBox(
                    self.tr('\u66f4\u65b0\u4e0b\u8f7d\u5b8c\u6210'),
                    self.tr('\u7531\u4e8e macOS \u7cfb\u7edf\u9650\u5236\uff0c\u6211\u4eec\u65e0\u6cd5\u81ea\u52a8\u5b8c\u6210\u66f4\u65b0\u3002\u8bf7\u901a\u8fc7\u4e0b\u8f7d\u7684 dmg \u955c\u50cf\u81ea\u884c\u5b89\u88c5\u65b0\u7248\u672c\u7a0b\u5e8f\uff0c'
                            '\u7136\u540e\u91cd\u65b0\u542f\u52a8\u7a0b\u5e8f\u3002'),
                    parent=self.window()
                )
                box.yesButton.setText(self.tr('\u9000\u51fa\u7a0b\u5e8f'))
                box.cancelButton.setText(self.tr('\u6682\u4e0d\u9000\u51fa'))
                if box.exec():
                    QDesktopServices.openUrl(QUrl("file:///" + QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)))
                    sys.exit(0)
        else:
            InfoBar.error(
                title=self.tr('\u66f4\u65b0\u4e0b\u8f7d\u5931\u8d25'),
                content="",
                orient=Qt.Horizontal,
                position=InfoBarPosition.TOP_RIGHT,
                duration=1000,
                parent=self
            )

    def handle_thread_error(title, content):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        InfoBar.error(
            title=title,
            content=content,
            orient=Qt.Horizontal,
            position=InfoBarPosition.TOP_RIGHT,
            duration=3000,
            parent=self
        )

    def handle_update(status):
        if status == UpdateStatus.UPDATE_EXE_AVAILABLE:
            #
            message_box = MessageBoxUpdate(
                self.update_thread.title,
                self.update_thread.content,
                True,
                self
            )
            if message_box.exec():
                #
                self.bar_widget = ProgressInfoBar(title="", content='\u6b63\u5728\u4e0b\u8f7d\u66f4\u65b0...', parent=self, position=InfoBarPosition.BOTTOM_RIGHT)
                self.download_thread = DownloadUpdateThread(self.update_thread.asset_urls, total_size=self.update_thread.total_size)
                self.bar_widget.connectToThread(self.download_thread)
                self.download_thread.error.connect(handle_thread_error)
                self.download_thread.start()
                self.download_thread.hasFinished.connect(handle_cover)
                self.bar_widget.show()

        elif status == UpdateStatus.UPDATE_AVAILABLE:
            #
            message_box = MessageBoxUpdate(
                self.update_thread.title,
                self.update_thread.content,
                False,
                self
            )
            if message_box.exec():
                #
                QDesktopServices.openUrl(QUrl("https://github.com/yan-xiaoo/XJTUToolBox/releases"))
        elif status == UpdateStatus.NO_UPDATE:
            #
            InfoBar.success(
                title=self.tr('\u5f53\u524d\u662f\u6700\u65b0\u7248\u672c'),
                content="",
                orient=Qt.Horizontal,
                position=InfoBarPosition.TOP_RIGHT,
                duration=1000,
                parent=self
            )
        else:
            #
            InfoBar.warning(
                title=self.tr('\u68c0\u6d4b\u66f4\u65b0\u5931\u8d25'),
                content="" if self.update_thread.fail_reason is None else self.update_thread.fail_reason,
                orient=Qt.Horizontal,
                position=InfoBarPosition.TOP_RIGHT,
                duration=3000 if self.update_thread.fail_reason is not None else 1000,
                parent=self
            )

    self.update_thread = UpdateThread(timeout)
    self.update_thread.updateSignal.connect(handle_update)
    self.update_thread.start()
