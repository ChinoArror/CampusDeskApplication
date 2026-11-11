"""Run the copied UI and selection tests with the offline guard enabled."""

from pathlib import Path
import os
import sys
import unittest

sys.dont_write_bytecode = True

from handoff_guard import install


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.chdir(root)
    sys.path.insert(0, str(root / "english_ui"))
    with install():
        suite = unittest.defaultTestLoader.discover(str(root / "english_ui" / "tests"))
        suite.addTests(unittest.TestLoader().discover(str(root / "test" / "app")))
        result = unittest.TextTestRunner(verbosity=int(os.environ.get("CAMPUS_DESK_TEST_VERBOSITY", "1"))).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
