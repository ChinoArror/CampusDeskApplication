"""Capture representative fixture-only pages at desktop and compact sizes in both themes.

Usage: python -B english_ui/tools/capture_registration.py OUTPUT_DIRECTORY

Runs the real window on the native platform with the offline guard, the
synthetic registration service and a temporary store. Every image shows only
invented data.
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from handoff_guard import install  # noqa: E402

SIZES = {"desktop": (1280, 820), "compact": (760, 600)}


def main(directory: Path):
    from PyQt5.QtCore import QDate, QPoint
    from PyQt5.QtGui import QPainter
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QComboBox

    from app.selection.store import SelectionStore
    from desktop_ui.appearance import Appearance
    from desktop_ui.datetime_picker import DateTimePanel
    from desktop_ui.gateway import Gateway
    from desktop_ui.i18n import Translator
    from desktop_ui.window import Workspace
    from registration_contract import register_registration_extension
    from registration_fixture import FixtureRegistrationRouter, RecordingPower

    register_registration_extension()
    app = QApplication.instance() or QApplication([])
    tr = Translator.from_file("en", ROOT / "locale.en.json")
    directory.mkdir(parents=True, exist_ok=True)

    def settle(window, extra=300):
        for _ in range(400):
            QTest.qWait(15)
            if not window.pending:
                QTest.qWait(extra)
                if not window.pending:
                    return

    def save(widget, name):
        QTest.qWait(150)
        if not widget.grab().save(str(directory / f"{name}.png")):
            raise RuntimeError(f"Cannot write {name}.png")

    def spec(page, action_id):
        return next(item for item in page.spec["actions"] if item["id"] == action_id)

    for mode in ("light", "dark"):
        for size_name, size in SIZES.items():
            prefix = f"{mode}-{size_name}-"
            folder = tempfile.TemporaryDirectory()
            router = FixtureRegistrationRouter(store=SelectionStore(Path(folder.name) / "s.sqlite"),
                                               power=RecordingPower())
            router.provider.registration.poll_interval = 0.05
            window = Workspace(Gateway(router), tr, Appearance(mode=mode, animations=False),
                               active_account_id="acct-1")
            window.resize(*size)
            window.show()
            settle(window)
            save(window, prefix + "overview")

            catalog = window.pages.get("catalog") or (window.show_route("catalog"), window.pages["catalog"])[1]
            window.show_route("catalog")
            settle(window)
            catalog.filters_button.setChecked(True)
            catalog.set_filters(open_only=True, hide_conflicts=True)
            settle(window)
            catalog._reselect("gen-43-1")
            save(window, prefix + "catalog-all-categories-open-no-conflicts")
            combo = catalog.filter_inputs["category"].input
            combo.setCurrentIndex(combo.findData("TJKC"))
            settle(window)
            catalog.set_filters(open_only=False, hide_conflicts=False)
            settle(window)
            catalog._reselect("ph110-1")
            save(window, prefix + "catalog-category-filters")
            catalog.filters_button.setChecked(False)

            catalog._reselect("ma210-1")
            catalog.send_action(spec(catalog, "favorites.add"), {"section_id": "ma210-1"}, catalog.selected(),
                                "Add to favorites")
            settle(window)
            favorites = (window.show_route("favorites"), window.pages["favorites"])[1]
            settle(window)
            favorites._reselect("ma210-1")
            favorites.send_action(spec(favorites, "favorites.remove"), {"id": "ma210-1"}, favorites.selected(),
                                  "Remove favorite")
            settle(window)
            save(window, prefix + "notice-undo")
            for notice in window.notices.visible_notices():
                notice.dismiss()

            window.show_route("catalog")
            settle(window)
            catalog._reselect("ma210-1")
            deferred = catalog.send_action(spec(catalog, "registration.submit"), {"section_id": "ma210-1"},
                                           catalog.selected(), "Submit enrollment")
            QTest.qWait(200)
            save(window, prefix + "notice-cancel-window")
            router.client("acct-1").submit_delay = 1.2
            if deferred is not None:
                deferred.fire()
            window.show_route("activity")
            QTest.qWait(700)
            save(window, prefix + "activity-live")
            settle(window, 1500)
            QTest.qWait(800)
            save(window, prefix + "activity-history")
            for notice in window.notices.visible_notices():
                notice.dismiss()

            window.show_route("catalog")
            settle(window)
            catalog.send_action(spec(catalog, "pool.add"), {"section_id": "cs201-3"}, catalog.rows[0],
                                "Add to registration queue")
            settle(window)
            queue = (window.show_route("queue"), window.pages["queue"])[1]
            settle(window)
            save(window, prefix + "queue")
            legacy = queue._queue_actions()
            row = dict(queue.pool_row("cs201-3"), id="cs201-3", section_id="cs201-3")
            options = [("", "Choose the exact section")] + [(item["id"], item["label"]) for item in queue.pool]
            dialog = legacy.build_dialog(spec(legacy, "queue.test_enrollment"), row, "Test enrollment",
                                         choices={"confirm_section_id": options})
            dialog.show()
            QTest.qWait(250)
            save(dialog, prefix + "dialog-test-enrollment")
            dialog.close()
            dialog.deleteLater()
            window.show_route("catalog")
            settle(window)
            catalog._reselect("cs201-2")
            configure = catalog.build_dialog(spec(catalog, "watchlist.add"), catalog.selected())
            configure.show()
            QTest.qWait(250)
            save(configure, prefix + "dialog-schedule")
            field = configure.fields["starts_at"].input
            if field.__class__.__name__ != "DateTimeField":
                field = next(item.input for item in configure.fields.values()
                             if item.input.__class__.__name__ == "DateTimeField")
            panel = DateTimePanel(field, field.campus_value())
            panel.calendar.setSelectedDate(QDate(2030, 9, 9))
            panel.hour.setValue(15)
            panel.minute.setValue(0)
            panel.second.setValue(7)
            panel.show()
            QTest.qWait(300)
            save(panel, prefix + "datetime-picker")
            # UI-08: the picker nested over the scheduling dialog. Both are app windows, so they are composed
            # from their own renders (never a screen grab, which could include other windows).
            def nested(name, popup=None):
                base = configure.grab()
                painter = QPainter(base)
                offset = panel.mapToGlobal(QPoint(0, 0)) - configure.mapToGlobal(QPoint(0, 0))
                painter.drawPixmap(offset, panel.grab())
                if popup is not None:
                    painter.drawPixmap(popup.mapToGlobal(QPoint(0, 0)) - configure.mapToGlobal(QPoint(0, 0)),
                                       popup.grab())
                painter.end()
                base.save(str(directory / f"{prefix}{name}.png"))
            nested("datetime-picker-nested")
            panel.calendar.years.open_for(panel.calendar.year_button)
            QTest.qWait(200)
            nested("datetime-picker-year-list", panel.calendar.years)
            panel.calendar.years.hide()
            panel.close()
            panel.deleteLater()
            configure.close()
            configure.deleteLater()

            for section, rank in (("cs201-2", 1), ("cs201-3", 1), ("ma210-1", 2)):
                router.provider.registration.section_cache.setdefault(section, router.provider.section_cache.get(section))
                window.request("preferences.save", {"section_id": section, "rank": rank}, lambda *_: None)
            settle(window)
            window.show_route("preferences")
            settle(window)
            save(window, prefix + "preferences")
            plan = {}
            window.request("plans.create", {"name": "Spring draft", "target_credits": 12, "notes": ""},
                           lambda data, error: plan.update(id=data["id"]))
            settle(window)
            for section in ("ec301-1", "cs201-3", "ph110-1"):
                window.request("plans.add_section", {"plan_id": plan["id"], "section_id": section}, lambda *_: None)
            settle(window)
            preview = (window.show_route("preview"), window.pages["preview"])[1]
            settle(window)
            preview.week.setValue(5)
            preview.set_filters(plan_id=plan["id"])
            settle(window)
            save(window, prefix + "schedule-preview")
            for key in ("enrolled", "withdrawals", "settings"):
                window.show_route(key)
                settle(window)
                save(window, prefix + key)
            window.close()
            window.deleteLater()
            router.provider.automation.stop()
            folder.cleanup()
    print(f"Saved {len(list(directory.glob('*.png')))} screenshots to {directory}")


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT.parent / "outputs" / "screenshots"
    with install():
        main(target)
