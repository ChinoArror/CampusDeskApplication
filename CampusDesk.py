"""Windows distribution entry point. Use --demo for isolated offline testing."""

import os
from pathlib import Path
import sys
import traceback


def main():
    sys.dont_write_bytecode = True
    root = Path(sys.executable).resolve().parent if "__compiled__" in globals() else Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "english_ui"))
    os.chdir(root)
    if "--demo" in sys.argv:
        sys.argv.remove("--demo")
        from handoff_guard import install
        with install():
            from run_fixture import main as offline_main
            return offline_main()
    # An explicit owner launch of the production executable enables its existing gate.
    # Offline development and automated verification must always pass --demo.
    os.environ["CAMPUS_DESK_OWNER_LIVE"] = "1"
    if "--owner-live" not in sys.argv:
        sys.argv.append("--owner-live")
    from run_live import main as owner_main
    return owner_main()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        location = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CampusDesk" / "logs"
        location.mkdir(parents=True, exist_ok=True)
        # Do not dump local variables, account state, or request payloads.
        (location / "startup-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
