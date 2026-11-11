"""Targeted offline evidence for UI-01 to UI-12 and VPN-01, with synthetic data only.

Usage: python -B english_ui/tools/capture_ui_fixes.py OUTPUT_DIRECTORY [--modes light,dark] [--sizes desktop,compact]

Set QT_SCALE_FACTOR (for example 1.5) before running to capture the catalog
filters at elevated display scaling; file names then carry the factor.
"""

import argparse
import enum
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from handoff_guard import install  # noqa: E402

SIZES = {"desktop": (1280, 820), "compact": (760, 600)}


def main(directory: Path, modes, sizes):
    from PyQt5.QtCore import QRect, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication

    from app.selection.store import SelectionStore
    from desktop_ui import views
    from desktop_ui.appearance import Appearance
    from desktop_ui.gateway import Gateway
    from desktop_ui.i18n import Translator
    from desktop_ui.window import Workspace
    from registration_contract import register_registration_extension
    from registration_fixture import FixtureRegistrationRouter, RecordingPower

    register_registration_extension()
    app = QApplication.instance() or QApplication([])  # noqa: F841 - must stay referenced
    tr = Translator.from_file("en", ROOT / "locale.en.json")
    directory.mkdir(parents=True, exist_ok=True)
    scale = os.environ.get("QT_SCALE_FACTOR")
    suffix = f"-scale{scale.replace('.', '_')}" if scale else ""

    def settle(window, extra=250):
        for _ in range(500):
            QTest.qWait(15)
            if not window.pending:
                QTest.qWait(extra)
                if not window.pending:
                    return

    def save(widget, name, rect=None, zoom=1):
        QTest.qWait(120)
        image = widget.grab(rect) if rect is not None else widget.grab()
        if zoom != 1:
            image = image.scaled(image.width() * zoom, image.height() * zoom, Qt.KeepAspectRatio,
                                 Qt.FastTransformation)
        if not image.save(str(directory / f"{name}.png")):
            raise RuntimeError(name)

    for mode in modes:
        for size_name in sizes:
            prefix = f"{mode}-{size_name}{suffix}-"
            folder = tempfile.TemporaryDirectory()
            router = FixtureRegistrationRouter(store=SelectionStore(Path(folder.name) / "s.sqlite"),
                                               power=RecordingPower())
            router.provider.registration.poll_interval = 0.05
            opener = Mock()
            window = Workspace(Gateway(router), tr, Appearance(mode=mode, animations=False),
                               active_account_id="acct-1", link_opener=opener)
            window.resize(*SIZES[size_name])
            window.show()
            settle(window)
            window.show_route("catalog")
            settle(window)
            catalog = window.pages["catalog"]
            catalog.filters_button.setChecked(True)
            settle(window)
            save(window, prefix + "ui01-filters-all-categories")
            combo = catalog.filter_inputs["category"].input
            combo.setCurrentIndex(combo.findData("XGXK"))
            settle(window)
            save(window, prefix + "ui02-general-education-pending")
            catalog.apply_filters()
            settle(window)
            save(window, prefix + "ui02-general-education-applied")
            combo.setCurrentIndex(combo.findData("FAWKC"))
            settle(window)
            save(window, prefix + "ui01-outside-program-five-filters")
            catalog.reset_filters()
            settle(window)
            if scale:
                folder.cleanup()
                window.close()
                continue
            catalog.reset_filters()
            settle(window)
            catalog.set_filters(open_only=True, hide_conflicts=True)
            settle(window)
            save(window, prefix + "ui02-reset-all-open-no-conflicts")

            # UI-03: keyboard focus on a checkbox at the left edge of the filter panel, checked and unchecked.
            box = catalog.filter_inputs["open_only"].input
            for checked in (True, False):
                box.setChecked(checked)
                box.setFocus(Qt.TabFocusReason)
                QTest.qWait(80)
                area = box.geometry().adjusted(-12, -6, 12, 6)
                save(box.parentWidget(), prefix + f"ui03-checkbox-focus-{'checked' if checked else 'unchecked'}",
                     area, zoom=3)

            # UI-12 and UI-09: grouped counts and the details tags for a long title with two meetings.
            catalog.reset_filters()
            settle(window)
            catalog.set_filters(category="TJKC")
            settle(window)
            catalog._reselect("cs201-1")
            settle(window)
            save(window, prefix + "ui09-ui12-groups-and-details")
            catalog._reselect("ma210-1")
            save(window, prefix + "ui12-flag-over-counts")

            # UI-07: the closed minor-program response and an unexpected read failure.
            client = router.client("acct-1")
            client.summary.append({"type": "FXKC", "typeName": "Minor program courses"})
            original = client.list_courses

            def list_courses(category, **options):
                from app.selection.client import SelectionCategoryClosed
                if category == "FXKC":
                    raise SelectionCategoryClosed("Minor program courses are closed.")
                return original(category, **options)

            client.list_courses = list_courses
            catalog.set_filters(category="FXKC")
            settle(window)
            save(window, prefix + "ui07-closed-category")
            client.failing_pages.add(("TYKC", 0))
            catalog.set_filters(category="TYKC")
            settle(window)
            save(window, prefix + "ui07-read-failure-retry")
            client.failing_pages.clear()
            client.list_courses = original
            catalog.set_filters(category="")
            settle(window)

            # UI-06: success with Withdraw..., error, actionable, and a countdown recording.
            catalog.set_filters(category="TJKC")
            settle(window)
            row = next(item for item in catalog.rows if item["id"] == "math101-b")
            action = next(item for item in catalog.spec["actions"] if item["id"] == "registration.submit")
            with patch.dict(views.DEFERRED_ACTIONS, {}, clear=True):
                catalog.send_action(action, {"section_id": "math101-b"}, row, "Submit enrollment")
                settle(window)
            for notice in window.notices.visible_notices():
                notice.timer.stop()
            save(window, prefix + "ui06-notice-enrollment-confirmed")
            for notice in window.notices.visible_notices():
                notice.dismiss()
            error = window.toast("Submit enrollment failed", "Time conflict with Linear algebra (Tuesday, periods "
                                 "1–2). Nothing was enrolled.", "error")
            error.timer.stop()
            save(window, prefix + "ui06-notice-error")
            error.dismiss()
            undo = window.toast("Removed from favorites", "Data structures · Section 02", "success",
                                actions=[("Undo", lambda: None)])
            undo.timer.stop()
            save(window, prefix + "ui06-notice-actionable")
            undo.dismiss()
            if mode == "light" and size_name == "desktop":
                from PIL import Image
                recording = window.toast("Saved to the preselection pool", "MATH-101 Calculus I · Section B",
                                         "success", timeout_ms=2400)
                frames, stamps = [], []
                timer = recording.clock
                while not recording.closed and len(frames) < 80:
                    QTest.qWait(40)
                    if recording.closed:
                        break
                    stamps.append((timer.elapsed(), recording.remaining_ms, recording.progress.value()))
                    image = recording.grab().toImage()
                    path = directory / "_frame.png"
                    image.save(str(path))
                    frames.append(Image.open(path).convert("RGB").copy())
                if frames:
                    frames[0].save(directory / "ui06-countdown.gif", save_all=True, append_images=frames[1:],
                                   duration=40, loop=0)
                    (directory / "_frame.png").unlink(missing_ok=True)
                with open(directory / "ui06-countdown-timing.txt", "w", encoding="utf-8") as handle:
                    handle.write("elapsed_ms remaining_ms progress_of_10000\n")
                    for stamp in stamps:
                        handle.write(" ".join(str(value) for value in stamp) + "\n")

            # UI-04 and UI-11: switches without state words; keep-alive interval under its switch.
            class Interval(enum.Enum):
                FIVE = 5
                FIFTEEN = 15

            cfg = SimpleNamespace(keepSessionOnExit=SimpleNamespace(value=True),
                                  sessionKeepAliveEnabled=SimpleNamespace(value=True),
                                  sessionKeepAliveInterval=SimpleNamespace(value=Interval.FIFTEEN), set=Mock())
            window.settings.add_session_settings(cfg, SimpleNamespace(value=lambda *a, **k: False, setValue=Mock()),
                                                 Mock(), Mock())
            window.show_route("settings")
            settle(window)
            from PyQt5.QtWidgets import QScrollArea
            scroll = window.settings.findChild(QScrollArea)
            if scroll is not None:
                scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
            save(window, prefix + "ui04-ui11-settings-session")

            # UI-10: sidebar toggle in both states (title bar exists on the native platform only).
            toggle = getattr(window, "sidebar_toggle", None)
            if toggle is not None:
                bar = toggle.parentWidget()
                save(bar, prefix + "ui10-toggle-expanded", QRect(0, 0, 140, bar.height()), zoom=3)
                window.toggle_sidebar()
                QTest.qWait(150)
                save(window, prefix + "ui10-sidebar-collapsed")
                save(bar, prefix + "ui10-toggle-collapsed", QRect(0, 0, 140, bar.height()), zoom=3)
                window.toggle_sidebar()

            # VPN-01: the WebVPN page with a converted address.
            window.show_route("webvpn")
            page = window.pages["webvpn"]
            page.direct.edit.setPlainText("http://library.example.test:8080/search?q=linear%20algebra"
                                          "&next=https://catalog.example.test/item?id=42#availability")
            page.encode()
            settle(window)
            page.vpn.copy.click()
            save(window, prefix + "vpn01-webvpn-converted")
            page.vpn.edit.setPlainText("https://elsewhere.example.test/https/abc/")
            page.decode()
            settle(window)
            save(window, prefix + "vpn01-webvpn-error")
            window.close()
            window.deleteLater()
            QTest.qWait(50)
            folder.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--modes", default="light,dark")
    parser.add_argument("--sizes", default="desktop,compact")
    arguments = parser.parse_args()
    with install():
        main(arguments.directory, arguments.modes.split(","), arguments.sizes.split(","))
