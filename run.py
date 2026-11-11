"""Launch the offline Campus Desk workspace."""

from pathlib import Path
import runpy
import sys

sys.dont_write_bytecode = True

from handoff_guard import install


if __name__ == "__main__":
    source = Path(__file__).resolve().parent / "english_ui"
    sys.path.insert(0, str(source))
    with install():
        runpy.run_path(str(source / "run_fixture.py"), run_name="__main__")
