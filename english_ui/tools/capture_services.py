"""Evidence captures for the student-service, activity and watch pages, with synthetic data only.

Usage: python -B english_ui/tools/capture_services.py OUTPUT_DIRECTORY [--modes light,dark] [--sizes desktop,compact]

Run on the native platform (no QT_QPA_PLATFORM override) so text renders in the
app font. Every image is a render of the app's own window (`QWidget.grab`); the
screen is never captured.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from handoff_guard import install  # noqa: E402

SIZES = {"desktop": (1280, 820), "compact": (760, 600)}


def main(directory: Path, modes, sizes):
    from unittest.mock import patch

    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication

    from app.selection.store import SelectionStore
    from desktop_ui import service_pages
    from desktop_ui.appearance import Appearance
    from desktop_ui.gateway import Gateway
    from desktop_ui.i18n import Translator
    from desktop_ui.views import default_query
    from desktop_ui.window import Workspace
    from registration_contract import register_registration_extension
    from registration_fixture import FixtureRegistrationRouter, RecordingPower

    register_registration_extension()
    app = QApplication.instance() or QApplication([])  # noqa: F841 - must stay referenced
    tr = Translator.from_file("en", ROOT / "locale.en.json")
    directory.mkdir(parents=True, exist_ok=True)

    def settle(window, extra=300):
        for _ in range(600):
            QTest.qWait(15)
            if not window.pending:
                QTest.qWait(extra)
                if not window.pending:
                    return

    def save(widget, name):
        QTest.qWait(150)
        if not widget.grab().save(str(directory / f"{name}.png")):
            raise RuntimeError(name)

    def accept(page, title, text, action, acknowledgement, on_accept):
        on_accept()

    for mode in modes:
        for size_name in sizes:
            prefix = f"{mode}-{size_name}-"
            folder = tempfile.TemporaryDirectory()
            router = FixtureRegistrationRouter(store=SelectionStore(Path(folder.name) / "s.sqlite"),
                                               power=RecordingPower())
            router.provider.registration.poll_interval = 0.05
            window = Workspace(Gateway(router), tr, Appearance(mode=mode, animations=False),
                               active_account_id="acct-1")
            window.resize(*SIZES[size_name])
            window.show()
            settle(window)

            def show(route):
                window.show_route(route)
                settle(window)
                return window.pages[route]

            for route in ("profile", "card", "wallet", "fitness"):
                show(route)
                save(window, prefix + route)
            facilities = show("facilities")
            cells = [(row, column) for row in range(facilities.matrix.rowCount())
                     for column in range(facilities.matrix.columnCount())
                     if (facilities.matrix.item(row, column).data(Qt.UserRole) or {}).get("status") == "available"]
            for row, column in cells[:2]:
                facilities.toggle_cell(row, column)
            save(window, prefix + "facilities-selection")
            with patch.object(service_pages.ServicePage, "confirm", accept):
                facilities.book()
                settle(window)
            for notice in window.notices.visible_notices():
                notice.timer.stop()
            save(window, prefix + "facilities-booked-notice")
            for notice in window.notices.visible_notices():
                notice.dismiss()
            facilities.tabs.setCurrentIndex(1)
            settle(window)
            save(window, prefix + "facilities-orders")
            library = show("library")
            save(window, prefix + "library-floors")
            library.open_floor("central", "central2floor")
            settle(window)
            save(window, prefix + "library-floor-map")
            library.open_area("A-W")
            settle(window)
            library.seat_view.choose("S005")
            save(window, prefix + "library-area-seat-selected")
            library.seat_view.zoom(1.8)
            save(window, prefix + "library-area-zoomed")
            rooms = show("rooms")
            rooms.buildings.set_choices(rooms.buildings.choices, ["B1", "B2"])
            rooms.search()
            settle(window)
            save(window, prefix + "rooms-day-partial-failure")
            if size_name == "desktop":
                image, _heading = rooms.render_image()
                image.save(str(directory / f"{prefix}rooms-export.png"))
            rooms.mode.setCurrentIndex(1)
            rooms.start.setValue(3)
            rooms.end.setValue(4)
            rooms.search()
            settle(window)
            save(window, prefix + "rooms-range")
            router.services.scenario.fail("notices:careers", "Career Center did not respond")
            notices = show("notices")
            notices.items_list.setCurrentRow(0)
            save(window, prefix + "notices-source-error")
            activity = show("activity")
            settle(window)
            save(window, prefix + "activity")
            activity.view.table.selectRow(0)
            settle(window)
            save(window, prefix + "activity-detail")
            activity.view.features.select(["watch"])
            activity.view.search_now()
            settle(window)
            save(window, prefix + "activity-watch-filter")
            logs = activity.open_all_logs()
            logs.resize(*(SIZES[size_name][0] - 80, SIZES[size_name][1] - 60))
            settle(window)
            save(logs, prefix + "all-logs-window")
            logs.close()
            window.gateway.call("catalog.list", {**default_query("catalog"), "category": "TJKC"},
                                active_account_id="acct-1")
            window.gateway.call("watchlist.add", {"section_id": "math101-a", "interval_seconds": 15,
                                                  "starts_at": None, "ends_at": None, "keep_awake": True},
                                active_account_id="acct-1")
            rule = window.gateway.call("watchlist.list", {**default_query("watchlist")},
                                       active_account_id="acct-1")["items"][0]
            window.gateway.call("watchlist.update", {"id": rule["id"], "interval_seconds": 15, "enabled": True,
                                                     "starts_at": None, "ends_at": None, "keep_awake": True},
                                active_account_id="acct-1")
            watch = show("watchlist")
            QTest.qWait(2500)
            watch.refresh()
            settle(window)
            QTest.qWait(500)
            save(window, prefix + "watch-status")
            router.provider.automation.stop()
            for page in window.pages.values():
                for timer in ("live_timer", "status_timer"):
                    if hasattr(page, timer):
                        getattr(page, timer).stop()
            if window.notice_poller is not None:
                window.notice_poller.timer.stop()
            window.close()
            window.deleteLater()
            QTest.qWait(80)
            folder.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--modes", default="light,dark")
    parser.add_argument("--sizes", default="desktop,compact")
    arguments = parser.parse_args()
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        print("Note: offscreen rendering substitutes the font; run on the native platform for evidence.")
    with install():
        main(arguments.directory, arguments.modes.split(","), arguments.sizes.split(","))
