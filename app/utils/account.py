import json
import os.path
import secrets
import hashlib
from enum import Enum
from uuid import uuid4

import keyring
import keyring.errors
from Crypto.Cipher import AES
from PyQt5.QtCore import pyqtSignal, QObject

from .session_manager import SessionManager
from .config import cfg
from .migrate_data import DATA_DIRECTORY

#
from .linux_compat import apply_linux_keyring_patches
apply_linux_keyring_patches()

def pad(text):
    text_length = len(text)
    if text_length % AES.block_size == 0:
        return text
    amount_to_pad = AES.block_size - (text_length % AES.block_size)
    padding = b'\0'
    return text + padding * amount_to_pad


def depad(text):
    return text.rstrip(b'\0')


class Account(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    class AccountType(Enum):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        UNDERGRADUATE = 0
        POSTGRADUATE = 1

    #
    UNDERGRADUATE = AccountType.UNDERGRADUATE
    POSTGRADUATE = AccountType.POSTGRADUATE

    #
    MFASignal = pyqtSignal(bool)

    def __init__(self, username: str, password: str, nickname: str = None, uuid=None, type=None, avatar_path="avatar.png", origin_avatar_path="origin_avatar.png"):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__()

        self.username = username
        self.password = password
        self.nickname = nickname
        self.uuid = uuid or str(uuid4())
        try:
            self.type = self.AccountType(type) or self.AccountType.UNDERGRADUATE
        except ValueError:
            self.type = self.AccountType.UNDERGRADUATE
        #
        self.avatar_path = avatar_path  #
        self.origin_avatar_path = origin_avatar_path  #
        #
        self.session_manager = SessionManager()
        #
        from .cache import AccountDataManager
        self.data_manager = AccountDataManager(self)

    def avatar_exists(self):
        return os.path.exists(self.data_manager.path(self.avatar_path)) and os.path.isfile(self.data_manager.path(self.avatar_path))

    def remove_avatar(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        avatar_path = self.data_manager.path(self.avatar_path)
        if os.path.exists(avatar_path):
            os.remove(avatar_path)
        origin_avatar_path = self.data_manager.path(self.origin_avatar_path)
        if os.path.exists(origin_avatar_path):
            os.remove(origin_avatar_path)

    @property
    def avatar_full_path(self):
        return self.data_manager.path(self.avatar_path)

    @property
    def origin_avatar_full_path(self):
        return self.data_manager.path(self.origin_avatar_path)

    def to_diction(self):
        return {"username": self.username, "password": self.password, "nickname": self.nickname, "uuid": self.uuid,
                "type": self.type.value,"avatar_path": self.avatar_path, "origin_avatar_path": self.origin_avatar_path}

    @classmethod
    def from_diction(cls, data: dict):
        return cls(data["username"], data["password"], data["nickname"], data.get("uuid", None), data.get("type", None),
                   data.get("avatar_path", "avatar.png"), data.get("origin_avatar_path", "origin_avatar.png"))

    def save(self) -> str:
        return json.dumps(self.to_diction())

    @classmethod
    def load(cls, data: str):
        data = json.loads(data)
        return cls.from_diction(data)

    def __repr__(self):
        return f"Account(username={self.username}, password={self.password}, nickname={self.nickname})"


def request_mfa(account: Account | None) -> None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if account is not None:
        account.MFASignal.emit(True)


#
DEFAULT_ACCOUNT_PATH = os.path.join(DATA_DIRECTORY, "accounts.json")
#
KEYRING_SERVICE_NAME = "MyToolbox"


class AccountManager(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    accountAdded = pyqtSignal()
    accountDeleted = pyqtSignal()
    currentAccountChanged = pyqtSignal()
    #
    accountDecrypted = pyqtSignal()
    #
    accountEncryptStateChanged = pyqtSignal()
    #
    #
    #
    accountCleared = pyqtSignal()

    def __init__(self, *args):
        super().__init__()
        self.key = None
        #
        #
        self.encrypted = self.is_encrypted()
        if len(args) == 1:
            self.accounts = list(args[0])
        else:
            self.accounts = list(args)
        if self.accounts:
            self._current = self.accounts[0]
        else:
            self._current = None

    @property
    def current(self):
        return self._current

    @current.setter
    def current(self, value):
        if value not in self.accounts and value is not None:
            raise ValueError('\u5f85\u8bbe\u7f6e\u7684\u503c\u4e0d\u5b58\u5728\u4e8e\u8d26\u6237\u5217\u8868\u4e2d')
        self._current = value
        self.currentAccountChanged.emit()

    def __iter__(self):
        return iter(self.accounts)

    def __len__(self):
        return len(self.accounts)

    def append(self, account: Account):
        self.accounts.append(account)
        data_dir = os.path.join(DATA_DIRECTORY, "data", account.uuid)
        if not os.path.exists(data_dir):
            os.makedirs(data_dir)
        self.accountAdded.emit()

    def remove(self, account: Account):
        self.accounts.remove(account)
        if self.current not in self.accounts:
            self.current = None
        self.accountDeleted.emit()

    def __getitem__(self, item):
        return self.accounts[item]

    def save(self) -> str:
        list_ = [one.to_diction() for one in self]
        if self.current is None:
            current = -1
        else:
            current = self.accounts.index(self.current)
        return json.dumps({"data": list_, "encrypted": False, "current": current}, indent=4)

    def save_to(self, file=DEFAULT_ACCOUNT_PATH):
        with open(file, "w", encoding="utf-8") as f:
            f.write(self.save())

    def save_suitable(self, file=DEFAULT_ACCOUNT_PATH):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.encrypted:
            self.encrypted_save_to(file=file)
        else:
            self.save_to(file)

    def save_to_keyring(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.encrypted and not self.key:
            raise ValueError('\u65e0\u5bc6\u94a5\uff0c\u65e0\u6cd5\u4fdd\u5b58')

        if self.encrypted:
            data = self.encrypt_save(self.key)
        else:
            data = self.save()
        keyring.set_password(KEYRING_SERVICE_NAME, "accounts", data)

    def encrypted_save_to(self, key: bytes = None, file=DEFAULT_ACCOUNT_PATH):
        key = key or self.key
        with open(file, "w", encoding="utf-8") as f:
            f.write(self.encrypt_save(key))

    def clear(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.clear_all_session_state(include_persisted=True)
        #
        self.accounts.clear()
        #
        self.current = None
        #
        self.setEncrypted(False, use_keyring=cfg.useKeyring.value)
        self.accountCleared.emit()
        #
        from app.utils.cache import remove_all_cache
        remove_all_cache()

    def setEncrypted(self, status, key=None, use_keyring=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if status:
            self.key = key
            self.encrypted = True
            self.accountEncryptStateChanged.emit()
            if use_keyring:
                self.save_to_keyring()
            else:
                self.encrypted_save_to(key=key)
        else:
            self.encrypted = False
            self.accountEncryptStateChanged.emit()
            self.key = None
            if use_keyring:
                self.save_to_keyring()
            else:
                self.save_to()

    @classmethod
    def exists(cls, path: str = DEFAULT_ACCOUNT_PATH):
        try:
            with open(path, "r", encoding="utf-8") as f:
                json.load(f)
            return True
        except (json.JSONDecodeError, FileNotFoundError):
            try:
                data = keyring.get_password(KEYRING_SERVICE_NAME, "accounts")
            except keyring.errors.KeyringError:
                return False
            if data is not None:
                return True
            return False

    @classmethod
    def empty(cls, path: str = DEFAULT_ACCOUNT_PATH):
        if not cls.exists(path):
            return True

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            try:
                data = keyring.get_password(KEYRING_SERVICE_NAME, "accounts")
            except keyring.errors.KeyringError:
                return True
            if data is None:
                return True
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return True
            else:
                return len(data["data"]) == 0
        else:
            return len(data["data"]) == 0

    @classmethod
    def is_encrypted(cls, path: str = DEFAULT_ACCOUNT_PATH):
        #
        if not os.path.exists(path):
            try:
                data = keyring.get_password(KEYRING_SERVICE_NAME, "accounts")
            except keyring.errors.KeyringError:
                return False
            if data is None:
                return False
            else:
                try:
                    data = json.loads(data)
                    return data.get("encrypted", False)
                except (json.JSONDecodeError, KeyError):
                    return False
        else:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data.get("encrypted", False)
            except (json.JSONDecodeError, KeyError):
                return False

    def encrypt_save(self, key: bytes) -> str:
        key = pad(key)
        list_ = [one.to_diction() for one in self]
        data = json.dumps(list_)
        cipher = AES.new(key, AES.MODE_ECB)
        salt = secrets.token_hex(16)
        md5 = hashlib.md5(salt.encode() + key)
        return json.dumps({"data": cipher.encrypt(pad(data.encode())).hex(), "encrypted": True,
                           "salt": salt, "md5": md5.hexdigest(),
                           "current": self.accounts.index(self.current) if self.current else -1}, indent=4)

    @classmethod
    def load(cls, data: str, key: bytes = None):
        data = json.loads(data)
        current = data["current"]
        if data["encrypted"]:
            if key is None:
                raise ValueError('\u5fc5\u987b\u63d0\u4f9b\u5bc6\u94a5\u4ee5\u89e3\u5bc6\u6570\u636e\u3002')
            key = pad(key)
            cipher = AES.new(key, AES.MODE_ECB)
            salt = data["salt"]
            md5_verify = hashlib.md5(salt.encode() + key).hexdigest()
            if md5_verify != data["md5"]:
                raise ValueError('\u89e3\u5bc6\u5bc6\u94a5\u9519\u8bef\u3002')
            data = json.loads(depad(cipher.decrypt(bytes.fromhex(data["data"]))).decode())
        else:
            data = data["data"]
        self = cls([Account.from_diction(one) for one in data])
        if current == -1:
            self.current = None
        else:
            self.current = self.accounts[current]
        return self

    def extend_from(self, file=DEFAULT_ACCOUNT_PATH, key: bytes = None):
        new = self.load_from(file, key)
        self.accounts.extend(new)
        if self._current is None:
            self._current = new._current
            self.currentAccountChanged.emit()
        if key is not None:
            self.accountDecrypted.emit()
        self.accountAdded.emit()

    def remove_from_keyring(self):
        keyring.delete_password(KEYRING_SERVICE_NAME, "accounts")

    def extend_from_keyring(self, key: bytes = None):
        new = self.load_from_keyring(key)
        self.accounts.extend(new)
        if self._current is None:
            self._current = new._current
            self.currentAccountChanged.emit()
        if key is not None:
            self.accountDecrypted.emit()
        self.accountAdded.emit()

    @classmethod
    def load_from(cls, file=DEFAULT_ACCOUNT_PATH, key: bytes = None):
        with open(file, "r", encoding="utf-8") as f:
            return cls.load(f.read(), key)

    @classmethod
    def load_from_keyring(cls, key: bytes = None):
        data = keyring.get_password(KEYRING_SERVICE_NAME, "accounts")
        if data is None:
            raise ValueError('\u94a5\u5319\u4e32\u4e2d\u4e0d\u5b58\u5728\u8d26\u6237\u6570\u636e')
        return cls.load(data, key)

    def restore_all_session_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for account in self.accounts:
            account.session_manager.restore_persisted_state(account)

    def save_all_session_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for account in self.accounts:
            account.session_manager.save_persisted_state(account)

    def clear_all_session_state(self, *, include_persisted: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for account in self.accounts:
            account.session_manager.clear_all_session_state(account, include_persisted=False)
        if include_persisted:
            self.clear_all_persisted_session_state()

    def clear_all_persisted_session_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.session_persistence import SessionPersistenceStore

        SessionPersistenceStore().delete_all_snapshots(self)

    def migrate_all_persisted_session_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.session_persistence import SessionPersistenceStore

        SessionPersistenceStore().migrate_all_snapshots(self)


accounts = AccountManager()
if accounts.exists() and not accounts.is_encrypted():
    in_original_file = True
    try:
        accounts = AccountManager.load_from()
    except FileNotFoundError:
        try:
            accounts = AccountManager.load_from_keyring()
            in_original_file = False
        except ValueError:
            accounts = AccountManager()
        except keyring.errors.KeyringError:
            accounts = AccountManager()

    if in_original_file and cfg.useKeyring.value:
        #
        #
        accounts.save_to_keyring()
        try:
            os.remove(DEFAULT_ACCOUNT_PATH)
        except OSError:
            pass
    
    #
    #
    if accounts.accounts and os.name == "nt":
        for dir in os.listdir(os.path.join(DATA_DIRECTORY, "data")):
            #
            if os.path.isdir(os.path.join(DATA_DIRECTORY, "data", dir)) and dir not in [one.uuid for one in accounts]:
                #
                if os.path.exists(os.path.join(DATA_DIRECTORY, "data", dir, "schedule.db")) or not os.listdir(os.path.join(DATA_DIRECTORY, "data", dir)):
                    try:
                       os.remove(os.path.join(DATA_DIRECTORY, "data", dir, "schedule.db"))
                    except OSError:
                       pass
                    try:
                        os.rmdir(os.path.join(DATA_DIRECTORY, "data", dir))
                    except OSError:
                        pass










