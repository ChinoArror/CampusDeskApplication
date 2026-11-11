# migrate_data.py
#
#
#
#
#

#
#
#

#
import platformdirs
import os
import shutil


APP_NAME = "MyToolbox"
offline_root = os.environ.get("CAMPUS_DESK_OFFLINE_ROOT")
if offline_root:
    LOG_DIRECTORY = os.path.join(offline_root, "logs")
    DATA_DIRECTORY = os.path.join(offline_root, "data")
    CACHE_DIRECTORY = os.path.join(offline_root, "cache")
    for directory in (LOG_DIRECTORY, DATA_DIRECTORY, CACHE_DIRECTORY):
        os.makedirs(directory, exist_ok=True)
else:
    LOG_DIRECTORY = platformdirs.user_log_dir(APP_NAME, ensure_exists=True)
    DATA_DIRECTORY = platformdirs.user_data_dir(APP_NAME, ensure_exists=True)
    CACHE_DIRECTORY = platformdirs.user_cache_dir(APP_NAME, ensure_exists=True)


def account_data_directory(account, ensure_exists: bool = True) -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    db_dir = os.path.join(DATA_DIRECTORY, "data", account.uuid)
    
    if ensure_exists:
        os.makedirs(db_dir, exist_ok=True)
        
    return db_dir


def migrate_log(old_path: str = "config/logs", new_path: str = LOG_DIRECTORY) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if os.path.exists(old_path):
        os.makedirs(new_path, exist_ok=True)
        for file in os.listdir(old_path):
            if file.endswith(".log"):
                shutil.copy(os.path.join(old_path, file), new_path)
        shutil.rmtree(old_path)
        return True
    return False


def migrate_data(old_path: str = "config/cache", new_path: str = os.path.join(DATA_DIRECTORY, "data")) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if os.path.exists(old_path):
        shutil.copytree(old_path, new_path, dirs_exist_ok=True)
        shutil.rmtree(old_path)
        return True
    return False


def migrate_account(old_path: str = "config/accounts.json", new_path: str = DATA_DIRECTORY) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if os.path.exists(old_path):
        os.makedirs(new_path, exist_ok=True)
        shutil.copy(old_path, new_path)
        os.remove(old_path)
        return True
    return False


def migrate_config(old_path: str = "config/config.json", new_path: str = DATA_DIRECTORY) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if os.path.exists(old_path):
        os.makedirs(new_path, exist_ok=True)
        shutil.copy(old_path, new_path)
        os.remove(old_path)
        return True
    return False


def migrate_all(old_path: str = "config", new_data_path: str = DATA_DIRECTORY, new_log_path: str = LOG_DIRECTORY) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if os.path.exists(old_path):
        result = migrate_log(old_path=os.path.join(old_path, "logs"), new_path=new_log_path) and \
               migrate_data(old_path=os.path.join(old_path, "cache"), new_path=os.path.join(DATA_DIRECTORY, "data")) and \
               migrate_account(old_path=os.path.join(old_path, "accounts.json"), new_path=new_data_path) and \
               migrate_config(old_path=os.path.join(old_path, "config.json"), new_path=new_data_path)
        if result:
            #
            try:
                os.removedirs(old_path)
            except OSError:
                pass
        return result
    return False
