import datetime
import os.path
import json
import shutil
from json import JSONDecodeError

from .account import Account
from .migrate_data import DATA_DIRECTORY, CACHE_DIRECTORY

DEFAULT_DATA_DIRECTORY = os.path.join(DATA_DIRECTORY, "data")


class CacheManager:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def _makesure_exists(self):
        os.makedirs(CACHE_DIRECTORY, exist_ok=True)

    def path(self, filename: str) -> str:
        return os.path.join(CACHE_DIRECTORY, filename)

    def read_json(self, file: str):
        with open(self.path(file), "r", encoding="utf-8") as f:
            return json.load(f)

    def read_expire_json(self, file: str, expire_day: int):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            with open(self.path(file), "r", encoding="utf-8") as f:
                content = json.load(f)
                if datetime.datetime.fromtimestamp(content.get("timestamp", 0)) + \
                        datetime.timedelta(days=expire_day) > datetime.datetime.now():
                    return content["data"]

            self.remove(file, True)
            return None
        except (FileNotFoundError, JSONDecodeError, KeyError, AttributeError):
            return None

    def write_json(self, file, content, allow_overwrite: bool = False):
        if os.path.exists(self.path(file)) and not allow_overwrite:
            raise FileExistsError(f"File {file} exists and allow_overwrite is False.")
        self._makesure_exists()
        with open(self.path(file), "w", encoding="utf-8") as f:
            f.write(json.dumps(content))

    def write_expire_json(self, file, content, allow_overwrite: bool = False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if os.path.exists(self.path(file)) and not allow_overwrite:
            raise FileExistsError(f"File {file} exists and allow_overwrite is False.")
        self._makesure_exists()
        with open(self.path(file), "w", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": datetime.datetime.now().timestamp(),
                "data": content
            }))

    def read(self, filename: str, is_binary=False):
        with open(self.path(filename), "rb" if is_binary else "r") as f:
            return f.read()

    def remove(self, filename: str, ignore_error=False):
        try:
            os.remove(self.path(filename))
        except FileNotFoundError:
            if not ignore_error:
                raise

    def write(self, filename: str, content, allow_overwrite: bool = False, is_binary=False):
        if os.path.exists(self.path(filename)) and not allow_overwrite:
            raise FileExistsError(f"File {filename} exists and allow_overwrite is False.")
        self._makesure_exists()
        with open(self.path(filename), "wb" if is_binary else "w") as f:
            f.write(content)


cacheManager = CacheManager()


#
class DataManager:
    def __init__(self):
        pass

    def _makesure_exists(self):
        #
        os.makedirs(DEFAULT_DATA_DIRECTORY, exist_ok=True)

    def path(self, filename: str) -> str:
        return os.path.join(DEFAULT_DATA_DIRECTORY, filename)

    def read_json(self, file: str):
        with open(self.path(file), "r", encoding="utf-8") as f:
            return json.load(f)

    def write_json(self, file, content, allow_overwrite: bool = False):
        if os.path.exists(self.path(file)) and not allow_overwrite:
            raise FileExistsError(f"File {file} exists and allow_overwrite is False.")
        self._makesure_exists()
        with open(self.path(file), "w", encoding="utf-8") as f:
            f.write(json.dumps(content))

    def read(self, filename: str, is_binary=False):
        with open(self.path(filename), "rb" if is_binary else "r") as f:
            return f.read()

    def remove(self, filename: str, ignore_error=False):
        try:
            os.remove(self.path(filename))
        except FileNotFoundError:
            if not ignore_error:
                raise

    def write(self, filename: str, content, allow_overwrite: bool = False, is_binary=False):
        if os.path.exists(self.path(filename)) and not allow_overwrite:
            raise FileExistsError(f"File {filename} exists and allow_overwrite is False.")
        self._makesure_exists()
        with open(self.path(filename), "wb" if is_binary else "w") as f:
            f.write(content)


dataManager = DataManager()


class AccountDataManager(DataManager):
    def __init__(self, account: Account):
        super().__init__()
        self.account_id = account.uuid

    def _makesure_exists(self):
        path = os.path.join(DEFAULT_DATA_DIRECTORY, self.account_id)
        if not os.path.exists(path):
            os.makedirs(path)

    def path(self, filename: str):
        return os.path.join(DEFAULT_DATA_DIRECTORY, self.account_id, filename)

    def remove_all(self):
        try:
            shutil.rmtree(os.path.join(DEFAULT_DATA_DIRECTORY, self.account_id))
        except (FileNotFoundError, OSError):
            pass


def remove_all_cache():
    try:
        shutil.rmtree(DEFAULT_DATA_DIRECTORY)
    except (FileNotFoundError, OSError ):
        pass
