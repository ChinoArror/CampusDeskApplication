"""Measure appearance and sidebar responsiveness with a large synthetic catalog (U04).

Usage: python -B english_ui/tools/profile_appearance.py [--root SOURCE_ROOT] [--rows N] [--repeat K]

`--root` points at an `english_ui` folder, so the same script can measure an
unmodified copy (before) and this copy (after). The script uses only the
fixture provider, runs on the native Windows platform unless QT_QPA_PLATFORM
is set, and prints JSON.

For each action it records:
- handler_ms: time spent inside the call that handles the input;
- first_paint_ms: input to the first paint event in the window (this can be the
  old-theme snapshot overlay);
- overlay_ms: how long an old-theme snapshot overlay covered the window;
- visible_update_ms: input to the first paint with no old-theme overlay present,
  that is, when the new state is actually visible;
- complete_ms: input to the point where no overlay remains and the event queue is idle.
"""

import argparse
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--rows", type=int, default=3000)
    parser.add_argument("--repeat", type=int, default=6)
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))
    sys.path.insert(1, str(root.parent))

    from PyQt5.QtCore import QElapsedTimer, QEvent, QObject
    from PyQt5.QtWidgets import QApplication, QLabel
    from desktop_ui.appearance import ACCENT_PRESETS, Appearance
    from desktop_ui.fixtures import FixtureTransport
    from desktop_ui.gateway import Gateway
    from desktop_ui.window import Workspace

    app = QApplication.instance() or QApplication([])

    class LargeCatalog(FixtureTransport):
        def __init__(self, rows):
            super().__init__()
            template = self.rows["catalog"]
            self.rows["catalog"] = [dict(template[index % len(template)], id=f"sec-{index}",
                                         course_id=f"course-{index // 3}", code=f"SYN-{index // 3:04d}")
                                    for index in range(rows)]
            self.fetches = 0

        def __call__(self, request):
            if request["operation"].endswith(".list"):
                self.fetches += 1
            return super().__call__(request)

    class PaintWatch(QObject):
        def __init__(self):
            super().__init__()
            self.started = None
            self.first = None
            self.visible = None
            self.ready_check = lambda: False
            self.handler_done = False

        def arm(self, timer, ready_check):
            self.started, self.first, self.visible, self.ready_check = timer, None, None, ready_check
            self.handler_done = False

        def eventFilter(self, watched, event):
            try:
                self._observe(watched, event)
            except Exception:  # An exception escaping an event filter aborts Qt.
                import traceback
                traceback.print_exc()
            return False

        def _observe(self, watched, event):
            # Paints inside the handler (for example a snapshot grab) never reach the screen.
            if (event.type() == QEvent.Paint and self.started is not None and self.handler_done
                    and watched.isWidgetType() and watched.window() is window):
                now = self.started.nsecsElapsed() / 1e6
                if self.first is None:
                    self.first = now
                if self.visible is None and not self.ready_check():
                    self.visible = now

    transport = LargeCatalog(args.rows)
    window = Workspace(Gateway(transport), appearance=Appearance(animations=True))
    window.resize(1280, 820)
    window.show()

    def settle(limit=3.0):
        deadline = time.perf_counter() + limit
        while time.perf_counter() < deadline:
            app.processEvents()
            if not window.pending:
                break
        idle = time.perf_counter() + 0.05
        while time.perf_counter() < idle:
            app.processEvents()

    settle()
    for route in ("catalog", "queue", "enrolled", "activity", "weekly", "catalog"):
        window.show_route(route)
        settle()
    catalog = window.pages["catalog"]
    # Pages load 40 records per request; render the whole synthetic catalog to stress table work.
    catalog.render(transport.rows["catalog"])
    rows = len(catalog.rows)
    catalog.search.setText("SYN")
    catalog.table.setCurrentItem(catalog.table.topLevelItem(5).child(0) if catalog.table.topLevelItemCount() > 5
                                 else catalog.table.topLevelItem(0))
    catalog.table.verticalScrollBar().setValue(120)
    selection_before = catalog.selected()["id"] if catalog.selected() else None
    scroll_before = catalog.table.verticalScrollBar().value()
    fetches_before = transport.fetches

    watch = PaintWatch()
    app.installEventFilter(watch)

    def overlay_present():
        return any(isinstance(child, QLabel) and child.graphicsEffect() is not None
                   for child in window.findChildren(QLabel))

    def measure(action):
        timer = QElapsedTimer()
        timer.start()
        watch.arm(timer, overlay_present)
        action()
        handler = timer.nsecsElapsed() / 1e6
        watch.handler_done = True
        overlay_seen = overlay_present()
        overlay_end = handler if not overlay_seen else None
        deadline = time.perf_counter() + 3
        while time.perf_counter() < deadline and (watch.visible is None or overlay_present()):
            app.processEvents()
            if overlay_end is None and not overlay_present():
                overlay_end = timer.nsecsElapsed() / 1e6
                window.update()
        complete = timer.nsecsElapsed() / 1e6
        idle_until = time.perf_counter() + 0.03
        while time.perf_counter() < idle_until:
            app.processEvents()
        return {"handler_ms": round(handler, 1), "first_paint_ms": round(watch.first or -1, 1),
                "overlay_ms": round((overlay_end or complete) - handler, 1) if overlay_seen else 0.0,
                "visible_update_ms": round(watch.visible or -1, 1), "complete_ms": round(complete, 1)}

    def toggle_mode():
        mode = "dark" if window.appearance.mode == "light" else "light"
        window.set_appearance(Appearance(**{**window.appearance.__dict__, "mode": mode}))

    accents = list(ACCENT_PRESETS.values())

    def next_accent():
        current = window.appearance.accent
        accent = accents[(accents.index(current) + 1) % len(accents)] if current in accents else accents[0]
        window.set_appearance(Appearance(**{**window.appearance.__dict__, "accent": accent}))

    results = {}
    for name, action in (("theme", toggle_mode), ("accent", next_accent),
                         ("sidebar", window.toggle_sidebar)):
        samples = [measure(action) for _ in range(args.repeat)]
        results[name] = {key: {"median": statistics.median(sample[key] for sample in samples),
                               "max": max(sample[key] for sample in samples)} for key in samples[0]}
        results[name]["samples"] = samples

    after_selection = catalog.selected()["id"] if catalog.selected() else None
    report = {
        "machine": {"platform": platform.platform(), "python": platform.python_version(),
                    "qpa": os.environ.get("QT_QPA_PLATFORM", "native"),
                    "device_pixel_ratio": app.primaryScreen().devicePixelRatio(),
                    "logical_dpi": app.primaryScreen().logicalDotsPerInch()},
        "catalog_rows": rows, "loaded_pages": sorted(window.pages), "repeat": args.repeat,
        "results": results,
        "selection_kept": selection_before == after_selection,
        "scroll_kept": scroll_before == catalog.table.verticalScrollBar().value(),
        "filter_kept": catalog.search.text() == "SYN",
        "list_fetches_during_appearance_changes": transport.fetches - fetches_before,
    }
    print(json.dumps(report, indent=2))
    window.close()


if __name__ == "__main__":
    main()
