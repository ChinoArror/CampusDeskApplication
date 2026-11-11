#
#
#
#

import concurrent.futures
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from packaging.version import parse
from tqdm import tqdm
import requests
import psutil
from console_logger import Logger, green, red
from urllib.request import urlopen
from urllib.error import URLError


class Updater:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, logger: Logger = None, download_file_path=None):
        if logger is None:
            logger = Logger()

        self.logger = logger
        self.process_names = ["XJTUToolbox.exe"]
        self.api_urls = [
            "https://api.github.com/repos/yan-xiaoo/XJTUToolbox/releases",
        ]

        self.logger.info(f"\u66f4\u65b0\u7a0b\u5e8f\u5728 {platform.machine()} \u67b6\u6784\u4e0b\u7684 {platform.system()} \u7cfb\u7edf\u4e0b\u8fd0\u884c")

        self.temp_path = os.path.abspath("./temp")
        os.makedirs(self.temp_path, exist_ok=True)
        #
        self.download_file_path = download_file_path
        self.cover_folder_path = os.path.abspath("./")

        self.logger.hr('\u83b7\u53d6\u4e0b\u8f7d\u94fe\u63a5', 0)
        if download_file_path is None:
            self.download_url = self.get_download_url()
            self.logger.info(f"\u4e0b\u8f7d\u94fe\u63a5: {green(self.download_url)}")
            self.logger.hr('\u5b8c\u6210', 2)
            input('\u6309\u56de\u8f66\u952e\u5f00\u59cb\u66f4\u65b0')
        else:
            self.download_url = None
            self.logger.info(f"\u5f85\u66f4\u65b0\u6587\u4ef6: {green(self.download_file_path)}")
            self.logger.hr('\u5b8c\u6210', 2)

        if platform.system() == "Windows":
            self.extract_folder_path = os.path.join(self.temp_path, "XJTUToolbox")
        elif platform.system() == "Darwin":
            self.extract_folder_path = os.path.join(self.temp_path, "XJTUToolbox.app")

    def get_download_url(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.info('\u5f00\u59cb\u68c0\u6d4b\u66f4\u65b0')
        fastest_mirror = self.api_urls[0]
        try:
            with urlopen(fastest_mirror, timeout=10) as response:
                if response.getcode() == 200:
                    data = json.loads(response.read().decode('utf-8'))
                    return self.process_release_data(data)
        except URLError as e:
            self.logger.error(f"\u68c0\u6d4b\u66f4\u65b0\u5931\u8d25: {red(e)}")
            input('\u6309\u56de\u8f66\u952e\u91cd\u8bd5...')
            return self.get_download_url()

    def process_release_data(self, data):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = data[0]
        version = data["tag_name"]
        download_url = None
        system = platform.system()
        assets = data["assets"]
        if system == "Windows":
            for asset in assets:
                if "windows" in asset["name"]:
                    download_url = asset["browser_download_url"]
        elif system == "Darwin":
            arc = platform.machine()
            if arc == "arm64":
                for asset in assets:
                    if "arm64" in asset["name"]:
                        download_url = asset["browser_download_url"]
            elif arc == "x86_64":
                for asset in assets:
                    if "x86_64" in asset["name"]:
                        download_url = asset["browser_download_url"]

        if download_url is None:
            raise Exception('\u6ca1\u6709\u627e\u5230\u5408\u9002\u7684\u4e0b\u8f7dURL')

        self.compare_versions(version)
        return download_url

    def compare_versions(self, version):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if platform.system() == "Windows":
            version_path = "_internal/assets/version.txt"
        elif platform.system() == "Darwin":
            version_path = "_internal/assets/version.txt"
        else:
            version_path = "_internal/assets/version.txt"
        try:
            with open(version_path, 'r', encoding='utf-8') as file:
                current_version = file.read().strip()
            if parse(version) > parse(current_version):
                self.logger.info(f"\u53d1\u73b0\u65b0\u7248\u672c: {current_version} \u2014\u2014> {version}")
            else:
                self.logger.info(f"\u672c\u5730\u7248\u672c: {current_version}")
                self.logger.info(f"\u8fdc\u7a0b\u7248\u672c: {version}")
                self.logger.info(f"\u5f53\u524d\u5df2\u662f\u6700\u65b0\u7248\u672c")
        except Exception as e:
            self.logger.info(f"\u672c\u5730\u7248\u672c\u83b7\u53d6\u5931\u8d25: {e}")
            self.logger.info(f"\u6700\u65b0\u7248\u672c: {version}")

    def find_fastest_mirror(self, mirror_urls, timeout=5):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        def check_mirror(mirror_url):
            try:
                start_time = time.time()
                response = requests.head(mirror_url, timeout=timeout, allow_redirects=True)
                end_time = time.time()
                if response.status_code == 200:
                    return mirror_url, end_time - start_time
            except Exception:
                pass
            return None, None

        with concurrent.futures.ThreadPoolExecutor() as executor:
            futures = [executor.submit(check_mirror, url) for url in mirror_urls]
            fastest_mirror, _ = min((future.result() for future in concurrent.futures.as_completed(futures)), key=lambda x: (x[1] is not None, x[1]), default=(None, None))

        return fastest_mirror if fastest_mirror else mirror_urls[0]

    def download_with_progress(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.hr('\u4e0b\u8f7d', 0)
        self.download_file_path = os.path.join(self.temp_path, os.path.basename(self.download_url))
        while True:
            try:
                self.logger.info('\u5f00\u59cb\u4e0b\u8f7d...')
                response = requests.head(self.download_url)
                file_size = int(response.headers.get('Content-Length', 0))

                with tqdm(total=file_size, unit='B', unit_scale=True, unit_divisor=1024) as pbar:
                    with requests.get(self.download_url, stream=True) as r:
                        with open(self.download_file_path, 'wb') as f:
                            for chunk in r.iter_content(chunk_size=1024):
                                if chunk:
                                    f.write(chunk)
                                    pbar.update(len(chunk))
                self.logger.info(f"\u4e0b\u8f7d\u5b8c\u6210: {green(self.download_file_path)}")
                break
            except Exception as e:
                self.logger.error(f"\u4e0b\u8f7d\u5931\u8d25: {red(e)}")
                input('\u6309\u56de\u8f66\u952e\u91cd\u8bd5. . .')
                if os.path.exists(self.download_file_path):
                    os.remove(self.download_file_path)
        self.logger.hr('\u5b8c\u6210', 2)

    def extract_file(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.hr('\u89e3\u538b', 0)
        while True:
            try:
                self.logger.info('\u5f00\u59cb\u89e3\u538b...')
                shutil.unpack_archive(self.download_file_path, self.temp_path)
                self.logger.info(f"\u89e3\u538b\u5b8c\u6210: {green(self.extract_folder_path)}")
                self.logger.hr('\u5b8c\u6210', 2)
                return True
            except Exception as e:
                self.logger.error(f"\u89e3\u538b\u5931\u8d25: {red(e)}")
                self.logger.hr('\u5b8c\u6210', 2)
                input('\u6309\u56de\u8f66\u952e\u91cd\u65b0\u4e0b\u8f7d. . .')
                if os.path.exists(self.download_file_path):
                    os.remove(self.download_file_path)
                return False

    def cover_folder(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.hr('\u8986\u76d6', 0)
        while True:
            try:
                self.logger.info('\u5f00\u59cb\u8986\u76d6...')
                shutil.copytree(self.extract_folder_path, self.cover_folder_path, dirs_exist_ok=True)
                self.logger.info(f"\u8986\u76d6\u5b8c\u6210: {green(self.cover_folder_path)}")
                break
            except Exception as e:
                self.logger.error(f"\u8986\u76d6\u5931\u8d25: {red(e)}")
                input('\u6309\u56de\u8f66\u952e\u91cd\u8bd5. . .')
        self.logger.hr('\u5b8c\u6210', 2)

    def terminate_processes(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.hr('\u7ec8\u6b62\u8fdb\u7a0b', 0)
        self.logger.info('\u5f00\u59cb\u7ec8\u6b62\u8fdb\u7a0b...')
        for proc in psutil.process_iter(attrs=['pid', 'name']):
            if proc.info['name'] in self.process_names:
                try:
                    proc.terminate()
                    proc.wait(10)
                except (psutil.NoSuchProcess, psutil.TimeoutExpired, psutil.AccessDenied):
                    pass
        self.logger.info(green('\u7ec8\u6b62\u8fdb\u7a0b\u5b8c\u6210'))
        self.logger.hr('\u5b8c\u6210', 2)

    def cleanup(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.logger.hr('\u6e05\u7406', 0)
        self.logger.info('\u5f00\u59cb\u6e05\u7406...')
        try:
            os.remove(self.download_file_path)
            self.logger.info(f"\u6e05\u7406\u5b8c\u6210: {green(self.download_file_path)}")
            shutil.rmtree(self.extract_folder_path)
            self.logger.info(f"\u6e05\u7406\u5b8c\u6210: {green(self.extract_folder_path)}")
        except Exception as e:
            self.logger.error(f"\u6e05\u7406\u5931\u8d25: {e}")
        self.logger.hr('\u5b8c\u6210', 2)

    def run(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if platform.system() == "Windows":
            self.terminate_processes()
        while True:
            if self.download_file_path is None or not os.path.exists(self.download_file_path):
                self.download_with_progress()
            if self.extract_file():
                break
        self.cover_folder()
        self.cleanup()
        input('\u6309\u56de\u8f66\u952e\u9000\u51fa')
        if platform.system() == "Windows":
            #
            try:
                subprocess.Popen(["./XJTUToolbox.exe"], creationflags=subprocess.DETACHED_PROCESS)
            except OSError:
                pass


def check_temp_dir_and_run():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if not getattr(sys, 'frozen', False):
        print('\u66f4\u65b0\u7a0b\u5e8f\u53ea\u652f\u6301\u6253\u5305\u540e\u8fd0\u884c')
        sys.exit(1)

    system = platform.system()
    if system != "Windows":
        print('\u66f4\u65b0\u7a0b\u5e8f\u4ec5\u652f\u6301 Windows \u7cfb\u7edf')
        sys.exit(1)

    temp_path = os.path.abspath("./temp")
    file_path = sys.argv[0]
    destination_path = os.path.join(temp_path, os.path.basename(file_path))

    if platform.system() == "Windows" and file_path != destination_path:
        if os.path.exists(temp_path):
            shutil.rmtree(temp_path)
        if os.path.exists("./Update.exe"):
            os.remove("./Update.exe")
        os.makedirs(temp_path, exist_ok=True)
        shutil.copy(file_path, destination_path)
        args = [destination_path] + sys.argv[1:]
        subprocess.Popen(args, creationflags=subprocess.DETACHED_PROCESS)
        sys.exit(0)

    download_path = sys.argv[1] if len(sys.argv) == 2 else None
    logger = Logger()
    updater = Updater(logger, download_path)
    updater.run()




