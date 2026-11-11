# app/utils/linux_compat.py
import os
import sys
import sqlite3

def apply_linux_env_patches():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if not sys.platform.startswith("linux"):
        return

    #
    if getattr(sys, "frozen", False):
        if "LD_LIBRARY_PATH" in os.environ:
            os.environ["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH_ORIG", "")

    #
    _orig_connect = sqlite3.connect
    def _linux_safe_connect(database, *args, **kwargs):
        try:
            db_str = str(database)
            if db_str and db_str != ":memory:" and not db_str.startswith("file:"):
                user_dir = os.path.expanduser("~/.config/MyToolbox")
                os.makedirs(user_dir, exist_ok=True)
                database = os.path.join(user_dir, os.path.basename(db_str))
        except Exception:
            pass
        return _orig_connect(database, *args, **kwargs)
    
    sqlite3.connect = _linux_safe_connect

    #
    sys.argv[0] = "xjtutoolbox"


def apply_linux_keyring_patches():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if not sys.platform.startswith("linux"):
        return
        
    try:
        import keyring
        import keyring.core
    except ImportError:
        return

    _orig_get_password = keyring.core.get_password
    _orig_set_password = keyring.core.set_password
    _orig_delete_password = keyring.core.delete_password
    
    def _linux_safe_get_password(*args, **kwargs):
        try:
            return _orig_get_password(*args, **kwargs)
        except Exception as e:
            print(f"Warning: Linux keyring get unavailable. {e}")
            return None
            
    def _linux_safe_set_password(*args, **kwargs):
        try:
            return _orig_set_password(*args, **kwargs)
        except Exception as e:
            print(f"Warning: Linux keyring set unavailable. {e}")
            
    def _linux_safe_delete_password(*args, **kwargs):
        try:
            return _orig_delete_password(*args, **kwargs)
        except Exception as e:
            print(f"Warning: Linux keyring delete unavailable. {e}")

    keyring.core.get_password = keyring.get_password = _linux_safe_get_password
    keyring.core.set_password = keyring.set_password = _linux_safe_set_password
    keyring.core.delete_password = keyring.delete_password = _linux_safe_delete_password


#
# apply_linux_env_patches()
# apply_linux_keyring_patches()
