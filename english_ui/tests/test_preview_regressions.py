"""Preview regressions reproduced with synthetic and escaped wire-format schedules."""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication
from app.selection.meetings import parse_meetings
from desktop_ui.schedule import ScheduleGrid
from desktop_ui.views import default_query
from test_registration import RouterCase
from test_ui_extensions import UICase, settle


class MeetingRegressionTests(unittest.TestCase):
    def test_native_comma_separated_meetings_keep_each_room_and_day(self):
        text = ("1-16\u5468 \u661f\u671f\u4e00 5-6\u8282 Room 1200,"
                "1-16\u5468 \u661f\u671f\u4e09 3-4\u8282 Room 402,"
                "9-16\u5468 \u661f\u671f\u56db 7-8\u8282 Room 2")
        meetings = parse_meetings(text)
        self.assertEqual([(row["weekday"], row["room"]) for row in meetings],
                         [(1, "Room 1200"), (3, "Room 402"), (4, "Room 2")])
        self.assertEqual(meetings[2]["weeks"], list(range(9, 17)))

    def test_english_comma_separated_meetings_preserve_split_weeks(self):
        meetings = parse_meetings("1-8,10-16 weeks Thu 1-2 periods Room 2,9-16 weeks Fri 3-4 periods Room 203")
        self.assertEqual([(row["weekday"], row["room"]) for row in meetings], [(4, "Room 2"), (5, "Room 203")])
        self.assertNotIn(9, meetings[0]["weeks"])

    def test_native_ordinal_period_range_keeps_end_period(self):
        meetings = parse_meetings("14-16\u5468 \u661f\u671f\u56db \u7b2c1\u8282-\u7b2c2\u8282 Room A")
        self.assertEqual((meetings[0]["weekday"], meetings[0]["first_period"],
                          meetings[0]["last_period"], meetings[0]["room"]), (4, 1, 2, "Room A"))


class PreviewLayerRegressionTests(RouterCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_default_preview_excludes_queue_and_watch_candidates(self):
        self.ids()
        self.call("queue.add", {"section_id": "gen-43-1", "priority": 1})
        self.call("watchlist.add", {"section_id": "ma210-1", "interval_seconds": 15,
                                   "starts_at": None, "ends_at": None, "keep_awake": True})
        data = self.call("preview.list", dict(default_query("preview"), week=5))
        self.assertTrue(data["items"])
        self.assertEqual({row["state"] for row in data["items"]}, {"Confirmed"})
        data = self.call("preview.list", dict(default_query("preview"), week=5, include_candidates=True))
        self.assertTrue({"Confirmed", "Queued", "Watching"}.issubset({row["state"] for row in data["items"]}))

    def test_preview_positions_each_native_meeting_in_its_own_weekday(self):
        self.ids()
        self.client().selected["ar150-1"]["teachingPlace"] = (
            "1-16\u5468 \u661f\u671f\u4e8c 7-8\u8282 Room 3302,"
            "9-16\u5468 \u661f\u671f\u56db 7-8\u8282 Room 3302")
        first = self.call("preview.list", dict(default_query("preview"), week=8))["items"]
        ninth = self.call("preview.list", dict(default_query("preview"), week=9))["items"]
        self.assertEqual([(row["day"], row["room"]) for row in first], [(2, "Room 3302")])
        self.assertEqual([(row["day"], row["room"]) for row in ninth], [(2, "Room 3302"), (4, "Room 3302")])
        self.assertTrue(all("9-16" not in row["room"] for row in ninth))

    def test_all_candidate_layers_use_planned_block_style(self):
        grid = ScheduleGrid("Preview")
        rows = [{"id": state, "course": state, "day": 4, "start_period": index * 2 + 1,
                 "end_period": index * 2 + 2, "room": "Room A", "state": state}
                for index, state in enumerate(("Confirmed", "Planned", "Queued", "Watching"))]
        grid.set_rows(rows, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "")
        self.assertEqual({block.row["state"]: block.planned for block in grid.blocks()},
                         {"Confirmed": False, "Planned": True, "Queued": True, "Watching": True})
        grid.deleteLater()
        self.app.processEvents()


class PreviewUIRegressionTests(UICase):
    def test_candidates_are_opt_in_and_distinct_through_preview_ui(self):
        self.open("catalog")
        self.window.gateway.call("queue.add", {"section_id": "gen-43-1", "priority": 1},
                                 active_account_id="acct-1")
        page = self.open("preview")
        self.assertEqual({row["state"] for row in page.rows}, {"Confirmed"})
        page.filter_inputs["include_candidates"].input.setChecked(True)
        page.apply_filters()
        settle(self.window)
        self.assertIn("Queued", {row["state"] for row in page.rows})
        self.assertTrue(all(block.planned for block in page.grid.blocks() if block.row["state"] != "Confirmed"))
        self.window.resize(760, 600)
        self.app.processEvents()
        self.assertEqual(page.table.horizontalHeaderItem(4).text(), "State")
