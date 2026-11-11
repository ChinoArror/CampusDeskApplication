"""Capture the S13 registration workflow editor with synthetic data only.

Usage: python -B english_ui/tools/capture_workflow.py OUTPUT_DIRECTORY [--sizes desktop,compact] [--modes light,dark]

For each theme and window size this builds the example graph on the real
canvas (pool -> Try MATH-101 / Section A -> Full -> Section B -> HIST-205),
captures the pool and graph, a validation state, the dry-run path, a run in
progress and the finished fallback run. Everything runs offline through the
fixture provider and a temporary store.
"""

import argparse
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from handoff_guard import install  # noqa: E402

SIZES = {"desktop": (1440, 900), "compact": (860, 640)}


def build_example(page, settle):
    """Build the prompt's example graph with the canvas API used by mouse and keyboard edits."""
    from PyQt5.QtCore import QPointF

    start = next(node for node in page.graph["nodes"] if node["type"] == "start")
    page.items[start["id"]].setPos(0, 150)
    page.nodes_moved()
    a = page.add_try("math101-a", QPointF(270, 0))
    h = page.add_try("hist205-01", QPointF(560, 0))
    page.connect_ports(start["id"], "next", a)
    page.connect_ports(a, "verified", h)
    b = page.add_alternative(a, "math101-b")
    page.items[b].setPos(270, 330)
    page.nodes_moved()
    done = page.add_node("end", QPointF(850, 0), kind="completed")
    exhausted = page.add_node("end", QPointF(560, 330), kind="exhausted")
    review = page.add_node("end", QPointF(560, 500), kind="review", label="Review schedule")
    page.connect_ports(h, "verified", done)
    page.connect_ports(b, "full", exhausted)
    page.connect_ports(a, "conflict", review)
    settle()
    return {"start": start["id"], "a": a, "b": b, "h": h, "done": done, "exhausted": exhausted, "review": review}


def schedule(page, start_id, seconds):
    from desktop_ui.datetime_picker import CAMPUS_TIMEZONE
    when = (datetime.now(CAMPUS_TIMEZONE) + timedelta(seconds=seconds)).replace(microsecond=0)
    page._set_soon(start_id, "start_at", when.isoformat())
    page._set_soon(start_id, "deadline", (when + timedelta(minutes=15)).isoformat())
    page.items[start_id].layout_rows()
    return when


def main(directory: Path, sizes, modes):
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication

    from app.selection.store import SelectionStore
    from desktop_ui.appearance import Appearance
    from desktop_ui.gateway import Gateway
    from desktop_ui.i18n import Translator
    from desktop_ui.window import Workspace
    from registration_contract import register_registration_extension
    from registration_fixture import FixtureRegistrationRouter, RecordingPower

    register_registration_extension()
    app = QApplication.instance() or QApplication([])
    tr = Translator.from_file("en", ROOT / "locale.en.json")
    directory.mkdir(parents=True, exist_ok=True)

    def settle(window, extra=250):
        def busy():
            page = window.pages.get("queue")
            return bool(window.pending) or (page is not None and (page.save_timer.isActive() or page.saving))
        for _ in range(600):
            QTest.qWait(15)
            if not busy():
                QTest.qWait(extra)
                if not busy():
                    return

    def save(window, name):
        QTest.qWait(120)
        if not window.grab().save(str(directory / f"{name}.png")):
            raise RuntimeError(f"Cannot write {name}.png")

    for mode in modes:
        for size_name in sizes:
            prefix = f"workflow-{mode}-{size_name}-"
            folder = tempfile.TemporaryDirectory()
            router = FixtureRegistrationRouter(store=SelectionStore(Path(folder.name) / "s.sqlite"),
                                               power=RecordingPower())
            router.provider.registration.poll_interval = 0.05
            window = Workspace(Gateway(router), tr, Appearance(mode=mode, animations=False),
                               active_account_id="acct-1")
            window.resize(*SIZES[size_name])
            window.show()
            window.show_route("catalog")
            settle(window)
            for section in ("math101-a", "math101-b", "hist205-01", "pe120-1", "ma210-1"):
                window.gateway.call("pool.add", {"section_id": section}, active_account_id="acct-1")
            window.show_route("queue")
            page = window.pages["queue"]
            settle(window)
            if size_name == "compact":
                page.pool_toggle.setChecked(True)
            ids = build_example(page, lambda: settle(window))
            when = schedule(page, ids["start"], 3600)
            settle(window)
            page.view.fit()
            page.select_node(ids["a"])
            settle(window)
            save(window, prefix + "pool-and-graph")
            # The retry switch on a connected Try node, clicked with real mouse events (it used to crash).
            from PyQt5.QtCore import QPoint, Qt as QtFlags
            from desktop_ui.widgets import Switch
            for _ in range(2):
                switch = page.node_scroll.widget().findChildren(Switch)[0]
                QTest.mouseClick(switch, QtFlags.LeftButton, QtFlags.NoModifier, QPoint(12, switch.height() // 2))
                settle(window)
            save(window, prefix + "connected-node-retry-toggled")
            if size_name == "compact":
                page.pool_toggle.setChecked(False)
                QTest.qWait(100)
                page.view.fit()
            # Validation: a Try node without a section and an unconnected required port.
            loose = page.add_node("try")
            settle(window)
            page.tabs.setCurrentIndex(1)
            page.select_node(loose)
            page.tabs.setCurrentIndex(1)
            settle(window)
            save(window, prefix + "validation")
            page.undo()
            settle(window)
            page.select_node(ids["b"])
            page.dry_run({})
            settle(window)
            save(window, prefix + "dry-run")
            page._clear_dry()
            settle(window)
            # Active run: slow synthetic responses so progress is visible while a request is in flight.
            client = router.client("acct-1")
            client.submit_delay = 0.6
            client.polls_before_done = 3
            when = schedule(page, ids["start"], 2)
            settle(window)
            window.gateway.call("workflow.arm", {"id": page.graph["id"], "revision": page.graph["revision"]},
                                active_account_id="acct-1")
            page.load_workflow(page.graph["id"], keep_view=True)
            settle(window)
            page.tabs.setCurrentIndex(2)
            for _ in range(400):
                QTest.qWait(25)
                run = page.run or {}
                if run.get("active") == ids["b"] and run["nodes"][ids["b"]]["state"] in ("submitted", "processing"):
                    break
            QTest.qWait(250)
            save(window, prefix + "active-run")
            for _ in range(400):
                QTest.qWait(25)
                if (page.run or {}).get("state") in ("completed", "exhausted", "review", "paused"):
                    break
            settle(window)
            page.select_node(ids["h"])
            page.tabs.setCurrentIndex(2)
            QTest.qWait(500)
            save(window, prefix + "finished-fallback-run")
            if router.provider.automation.scheduler:
                router.provider.automation.stop()
            window.close()
            del when
            folder.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--sizes", default="desktop,compact")
    parser.add_argument("--modes", default="light,dark")
    arguments = parser.parse_args()
    with install():
        main(arguments.directory, arguments.sizes.split(","), arguments.modes.split(","))
