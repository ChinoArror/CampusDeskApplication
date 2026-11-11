"""Validate the live adapter with bounded, offline service responses."""

from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import os
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.selection.store import SelectionStore
from automation import SelectionAutomation
from desktop_ui.gateway import Gateway
from desktop_ui.views import default_query
from live import LiveProvider, page


class LiveRegressionTest(TestCase):
    def setUp(self):
        self.provider = LiveProvider(None)
        self.provider.account = SimpleNamespace(uuid="fixture-account")
        self.provider.session = Mock()
        self.gateway = Gateway(self.provider)

    def call(self, operation, params):
        return self.gateway.call(operation, params, active_account_id="campus")

    def test_room_zero_and_unknown_capacity_do_not_reject_results(self):
        rows = [{"campusName": "Sample campus", "buildingName": "Main", "name": str(index), "capacity": capacity}
                for index, capacity in enumerate((0, None, "-1", "32"))]
        with patch("live.EmptyRoom") as room_class:
            room = room_class.return_value
            room.getCampusCode.return_value = {"Sample campus": "c1"}
            room.getBuildingCode.return_value = {"Main": "b1"}
            room.getEmptyRoom.return_value = rows
            result = self.call("rooms.list", dict(default_query("rooms"), location="Sample campus/Main",
                               date="2026-11-20", period=3, end_period=4))
        self.assertEqual([row["seats"] for row in result["items"]], [0, None, None, 32])
        room.getEmptyRoom.assert_called_once_with("c1", "b1", "2026-11-20", 3, 4)

    def test_queue_groups_alternatives_and_persists_a_draft_before_enable(self):
        selection = Mock()
        selection.batch = {"code": "sample-batch"}
        selection.student_status.return_value = {"code": "1"}
        self.provider.selection = Mock(return_value=selection)
        for section, course in (("section-1", "A"), ("section-2", "B"), ("section-3", "A")):
            self.provider.section_cache[section] = ("sample-batch", {
                "class_id": section, "category": "XGXK", "course_number": course, "course_name": course, "credit": 1,
            })
        with tempfile.TemporaryDirectory() as folder, patch("automation.SelectionStore") as make_store:
            make_store.return_value = SelectionStore(Path(folder) / "selection.sqlite")
            automation = SelectionAutomation(self.provider, page)
            self.provider.automation = automation
            automation._start = Mock()
            for section, priority in (("section-1", 2), ("section-2", 3), ("section-3", 1)):
                self.call("queue.add", {"section_id": section, "priority": priority})
            self.assertEqual([row["id"] for row in self.call("queue.list", default_query("queue"))["items"]],
                             ["section-3", "section-1", "section-2"])
            automation._start.assert_not_called()
            self.call("queue.configure", {"id": "section-3", "starts_at": "2099-12-01T15:00:00+08:00",
                      "enabled": True, "ends_at": None, "keep_awake": True, "max_enrollments": 2,
                      "credit_limit": None, "stop_on_failure": False})
            job = make_store.return_value.get("fixture-account", "sample-batch", "rush", automation.QUEUE)
            self.assertEqual([[row["class_id"] for row in group["targets"]] for group in job["groups"]],
                             [["section-3", "section-1"], ["section-2"]])
            self.assertTrue(job["prevent_sleep"])
            self.call("queue.test", {"id": "section-3"})
            selection.student_status.assert_called_once()
            selection.submit.assert_not_called()

    def test_venue_reservation_passes_exact_slot_to_original_client(self):
        slot = SimpleNamespace(area_id=10, stock_id=20, date="2026-11-20", is_available=True)
        self.provider.venue_slots["sample-slot"] = (42, slot)
        solver = SimpleNamespace(fetch_captcha=Mock(return_value=("cid", b"bg", b"slider")),
                                 detect_gap=Mock(return_value=(19, .9)), gen_track=Mock(return_value=[]),
                                 build_yzm=Mock(return_value="proof"))
        with patch.dict(sys.modules, {"captcha_solver": solver}), patch("live.VenueUtil") as venue_class:
            venue = venue_class.return_value
            venue.get_available_slots.return_value = [slot]
            venue.book.return_value = {"result": "2", "object": {"orderid": "sample-order", "price": 0}}
            response = self.call("facilities.reserve", {"id": "sample-slot"})
        self.assertEqual(response["id"], "sample-slot")
        venue.book.assert_called_once_with(42, [(10, 20)], "proof")
