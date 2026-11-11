"""Launch the offline workspace or capture a named route.

This file is the composition root: the fixture provider is created here and
injected. The presentation code only ever sees the Gateway. Registration
operations run through the production registration adapter over a synthetic
selection client (see registration_fixture.py); nothing leaves the process.
"""

import argparse
from dataclasses import replace
from pathlib import Path
import os
import sys

from PyQt5.QtCore import QStandardPaths, Qt, QTimer
from PyQt5.QtWidgets import QApplication

from desktop_ui.appearance import ACCENT_PRESETS, Appearance, load_appearance
from desktop_ui.gateway import PAGES, Gateway
from desktop_ui.i18n import Translator
from desktop_ui.window import Workspace, place_on_screen
from registration_contract import register_registration_extension
from registration_fixture import FixtureRegistrationRouter


def main():
    register_registration_extension()
    routes = ("home", "registration", *PAGES, "webvpn", "settings")
    parser = argparse.ArgumentParser(description="Launch the fictional Campus Desk workspace")
    parser.add_argument("--page", default="home", choices=routes, metavar="PAGE",
                        help="route to open first: " + ", ".join(routes))
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=820)
    parser.add_argument("--theme", choices=("light", "dark"), help="start in this theme")
    parser.add_argument("--accent", choices=list(ACCENT_PRESETS), help="start with this accent preset")
    parser.add_argument("--no-saved-appearance", action="store_true",
                        help="ignore and do not write the saved appearance file")
    parser.add_argument("--screenshot", type=Path, help="save a capture of the window and exit")
    args = parser.parse_args()
    if not args.screenshot:
        # Captures stay at one image pixel per logical pixel; interactive runs follow display scaling.
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("CampusDeskDemo")
    translator = Translator.from_file("en", Path(__file__).with_name("locale.en.json"))

    # Appearance preferences are the only thing this package stores on disk.
    appearance_path = None
    if not (args.screenshot or args.no_saved_appearance):
        location = os.environ.get("CAMPUS_DESK_OFFLINE_ROOT") or QStandardPaths.writableLocation(
            QStandardPaths.AppConfigLocation)
        appearance_path = Path(location) / "appearance.json"
    appearance = load_appearance(appearance_path)
    if args.screenshot:
        appearance = replace(appearance, animations=False)
    if args.theme:
        appearance = replace(appearance, mode=args.theme)
    if args.accent:
        appearance = replace(appearance, accent=ACCENT_PRESETS[args.accent])
    window = Workspace(Gateway(FixtureRegistrationRouter()), translator, appearance, appearance_path=appearance_path)
    if args.screenshot:
        window.resize(args.width, args.height)
    else:
        place_on_screen(window, args.width, args.height)
    window.show_route(args.page)
    window.show()
    if args.screenshot:
        def capture():
            if window.pending:
                QTimer.singleShot(50, capture)
                return
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            app.exit(0 if window.grab().save(str(args.screenshot)) else 1)
        QTimer.singleShot(450, capture)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
