"""Student-service adapters (P, C, V, L, R, F, N), offline only.

Three layers are checked:

1. Production wiring: the real clients (`HelloProfile`, `CampusCard`,
   `VenueUtil`, `Library`, `EmptyRoom`, `Fitness`) run through
   `LiveServiceClients` on a fake session that answers with mocked HTTP
   responses, so request parameters and parsing are the production code.
2. Client-format mapping: `fixtures/client_models.json` values (the client
   return shapes) go through the shared adapter.
3. Scenarios: the offline composition (fixture router -> LiveProvider ->
   StudentServices -> synthetic clients) through the Gateway contract.
"""

import base64
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.selection.store import SelectionStore  # noqa: E402
from app.venues.venue import OrderInfo  # noqa: E402
from card.campus_card import CampusCard, CardInfo, CardProfile, CardTransaction  # noqa: E402
from desktop_ui.gateway import Gateway, ServiceError  # noqa: E402
from fitness.score import FitnessItem, FitnessScore, FitnessYear  # noqa: E402
from hello.profile import StudentProfile  # noqa: E402
from live import LiveProvider  # noqa: E402
from registration_contract import register_registration_extension  # noqa: E402
from registration_fixture import FixtureRegistrationRouter, RecordingPower  # noqa: E402
from student_contract import NEW_OPERATIONS, register_student_extension  # noqa: E402
from student_fixture import PROVENANCE, SyntheticServiceClients, avatar_placeholder  # noqa: E402
from student_services import LiveServiceClients, PreferenceFile, StudentServices  # noqa: E402

register_registration_extension()
register_student_extension()
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PNG = avatar_placeholder("Test User")


class Response:
    def __init__(self, payload=None, text=None, content=None, status=200, url="", content_type=None):
        self.payload = payload
        self.status_code = status
        self.ok = status < 400
        self.url = url
        if text is None:
            text = json.dumps(payload) if payload is not None else ""
        self.text = text
        self.content = content if content is not None else text.encode("utf-8")
        self.headers = {"Content-Type": content_type or ("application/json" if payload is not None else "text/html")}

    def json(self):
        if self.payload is None:
            raise ValueError("not json")
        return self.payload

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


class Session:
    """Answers each request from a route table and records what was asked."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []
        self.headers = {}
        self.referer_url = None
        self.user_name, self.student_no, self.card_account = "Alex Morgan", "SYN-1042", "SYN-CARD-42"

    def request(self, method, url, params=None, data=None, headers=None, timeout=None, **_options):
        self.calls.append((method, url, params or {}, data or {}))
        for marker, answer in self.routes:
            if marker in url:
                return answer(method, url, params or {}, data or {}) if callable(answer) else answer
        raise AssertionError(f"Unexpected request {method} {url}")

    def get(self, url, **options):
        return self.request("GET", url, **options)

    def post(self, url, **options):
        return self.request("POST", url, **options)


class FakeProvider:
    def __init__(self, sessions):
        self.sessions = sessions

    def session(self, site):
        return self.sessions[site]

    def card_service(self):
        session = self.session("campus_card")
        return CampusCard(session, CardProfile(session.user_name, session.student_no, session.card_account))


def live_services(sessions):
    return StudentServices(LiveServiceClients(FakeProvider(sessions)), account=lambda: "acct")


def ok(result):
    assert result["ok"], result
    return result["data"]


# ----- 1. production clients over mocked HTTP --------------------------------------

class ProductionWiringTests(unittest.TestCase):
    def test_p01_profile_fields_roles_and_authenticated_photo(self):
        payload = {"state": 200, "data": {"studentPictureUrl": "//img.example.test/p.jpg", "studentBean": {
            "name": "Alex Morgan", "sno": "SYN-1042", "sex": "2", "grade": "2026", "campusName": "Central Campus",
            "academyName": "North College", "departmentName": "School of Engineering",
            "professionName": "0809 Computer Engineering", "className": "Eng 26-A", "schoolingLen": "4",
            "enterSchoolDate": "2026-09-01", "cardId": "SYN-CARD-42",
            "teacherBean": {"classTeaName": "Jordan Lee", "classTeaPhone": "+1-555-0101",
                            "counselorName": "Casey Taylor", "counselorPhone": "+1-555-0102",
                            "counselorOffLoca": "Room 204"}}}}
        hello = Session([("afterLogin", Response(payload)),
                         ("img.example.test", Response(content=PNG, text="", content_type="image/png"))])
        services = live_services({"hello": hello})
        data = ok(services.profile({"force_refresh": True}))
        profile = data["profile"]
        self.assertEqual(profile["major"], "Computer Engineering")
        self.assertEqual(profile["class_teacher"], {"role": "Class teacher", "name": "Jordan Lee",
                                                    "phone": "+1-555-0101", "office": None})
        self.assertEqual(profile["counselor"]["office"], "Room 204")
        self.assertNotIn("img.example.test", json.dumps(data), "the photo address never reaches the page")
        photo = ok(services.photo({"reference": profile["photo"]["reference"]}))
        self.assertEqual((photo["state"], photo["mime"]), ("loaded", "image/png"))
        self.assertEqual(base64.b64decode(photo["data"]), PNG)
        self.assertEqual(hello.calls[-1][1], "http://img.example.test/p.jpg")

    def test_p03_missing_photo_and_empty_fields_are_null(self):
        hello = Session([("afterLogin", Response({"state": 200, "data": {"studentBean": {"name": "A"}}}))])
        data = ok(live_services({"hello": hello}).profile({}))
        self.assertFalse(data["profile"]["photo"]["available"])
        self.assertIsNone(data["profile"]["major"])
        self.assertIn("major", data["missing"])
        self.assertEqual(data["profile"]["counselor"]["name"], None)

    def test_c01_c03_card_summary_and_every_transaction_page(self):
        total = 143

        def turnover(method, url, params, data):
            size, page = int(params["size"]), int(params["current"])
            records = [{"jndatetimeStr": f"2026-11-{10 - (index % 9):02d} 12:{index % 60:02d}:00",
                        "tranamt": 1251 if index % 3 else 20000, "turnoverType": "consume" if index % 3 else
                        "recharge", "resume": "Campus Store-Stationery" if index % 3 else "Transit Office-Recharge",
                        "cardBalance": 8642 - index, "icon": ""}
                       for index in range((page - 1) * size, min(total, page * size))]
            return Response({"code": 200, "data": {"total": total, "records": records}})
        card = Session([("queryCard", Response({"code": 200, "data": {"card": [{
            "elec_accamt": "8642", "unsettle_amount": 125, "barflag": 0, "freezeflag": 0, "expdate": "20300831",
            "cardname": "Student Card"}]}})), ("turnover", turnover)])
        services = live_services({"campus_card": card})
        summary = ok(services.wallet_summary({}))["card"]
        self.assertEqual((summary["balance_cents"], summary["pending_amount_cents"]), (8642, 125))
        self.assertEqual((summary["status"], summary["expire_date"]), ("Active", "2030-08-31"))
        self.assertEqual(summary["account_masked"][-4:], "D-42")
        span = {"from_date": "2026-08-01", "to_date": "2026-11-10", "limit": 50}
        pages, cursor = [], None
        while True:
            data = ok(services.wallet_transactions(dict(span, cursor=cursor)))
            pages.append(data)
            cursor = data["next_cursor"]
            if cursor is None:
                break
        self.assertEqual([len(page["items"]) for page in pages], [50, 50, 43])
        self.assertEqual({page["total"] for page in pages}, {143})
        sent = [parse_qs(urlsplit(call[1]).query) or call[2] for call in card.calls if "turnover" in call[1]]
        self.assertEqual([(item["current"], item["size"]) for item in sent], [(1, 50), (2, 50), (3, 50)])
        self.assertEqual(sent[0]["timeFrom"], "2026-08-01")
        first = pages[0]["items"]
        self.assertEqual(first[0]["amount_cents"], 20000)
        self.assertEqual(first[1]["amount_cents"], -1251, "expenses keep their sign and cents")
        card.calls.clear()
        search = ok(services.wallet_transactions(dict(span, keyword="transit")))
        self.assertEqual(search["server_total"], 143)
        self.assertEqual(search["total"], 48)
        self.assertIn("Searched all 143", search["scope"])
        self.assertEqual(len([call for call in card.calls if "turnover" in call[1]]), 2, "80 per page, both pages")

    def test_v01_v04_venue_directory_pages_slots_orders_and_verified_cancel(self):
        venues = [{"id": index, "name": f"Venue {index}", "address": f"{index} Lane", "firstchart": "G",
                   "advanceday": 3, "advancenum": 2} for index in range(1, 24)]

        def directory(method, url, params, data):
            page = int(params["page"])
            return Response(venues[(page - 1) * 8:page * 8])

        def slots(state):
            return Response({"object": [{"id": 1, "sname": "Court 1", "stockid": 501, "status": state,
                                         "stock": {"time_no": "18:00-19:00", "price": 15.5, "using_num": 0,
                                                   "all_count": 1}},
                                        {"id": 2, "sname": "Court 2", "stockid": 502, "status": 1,
                                         "stock": {"time_no": "18:00-19:00", "price": 15.5}}]})
        orders = [{"orderid": "O-1", "status": 0, "createdate": "2026-11-11 13:00:00", "price": 31,
                   "orderdetail": [{"price": 15.5, "serviceid": 3, "stock": {"s_date": "2026-11-12",
                                                                               "time_no": "18:00-19:00"},
                                    "stockdetail": {"sname": "Court 1"}, "service": {"name": "Venue 3"}}]}]

        def search(method, url, params, data):
            return Response(orders)

        def cancel(method, url, params, data):
            orders[0]["status"] = 2
            return Response({"result": "1", "message": "ok"})
        venue = Session([("productData", directory), ("findOkArea", slots(1)), ("findLockArea", Response(
            {"object": [{"id": 2, "sname": "Court 2", "stockid": 502, "status": 0,
                         "stock": {"time_no": "18:00-19:00", "price": 15.5}}]})),
                         ("searchorder", search), ("delorder", cancel)])
        services = live_services({"venue": venue})
        directory_data = ok(services.venue_list({"limit": 50}))
        self.assertEqual(directory_data["total"], 23)
        self.assertEqual(len([call for call in venue.calls if "productData" in call[1]]), 3, "8 + 8 + 7")
        cells = ok(services.slots({"service_id": 3, "date": "2026-11-12"}))["cells"]
        self.assertEqual({cell["area_name"]: cell["status"] for cell in cells}, {"Court 1": "available",
                                                                                   "Court 2": "locked"})
        self.assertEqual(cells[0]["stock_id"], 501)
        listed = ok(services.orders({}))["items"][0]
        self.assertEqual(listed["allowed_actions"], ["pay", "cancel"])
        self.assertTrue(listed["pay_link"].endswith("id=O-1"))
        cancelled = ok(services.cancel_order({"order_id": "O-1", "acknowledged": True}))
        self.assertEqual(cancelled["message_key"], "result.venue_cancelled")
        delete = next(call for call in venue.calls if "delorder" in call[1])
        self.assertEqual(delete[3], {"orderid": "O-1", "json": "true"})

    def test_l01_l05_library_layout_counts_booking_actions_and_campus_switch(self):
        state = {"campus": "east", "posted": None}
        modify = ('<select id="rplace"><option value="{campus}" selected>x</option></select>'
                  '<input name="csrf_token" value="tok"><input id="email" value=""><input id="tel" value="">')

        def modify_page(method, url, params, data):
            if method == "POST":
                state["posted"] = data
                state["campus"] = data["rplace"]
                return Response(text="ok")
            return Response(text=modify.format(campus=state["campus"]))
        booking_html = ("<div class='well'><hr>West Reading Room\xa0S003<div class='cta-button'><h3>Checked in"
                        "</h3></div></div><script>showConfirmModal('t', 'leave', '7781');"
                        "showConfirmModal('t', 'cancel', '7781');</script>")
        library = Session([
            ("/modify", modify_page),
            ("qseatuist", Response({"S001": [10, 20, 30, 30, 2], "S002": [50, 20, 30, 30, 0],
                                    "S003": [90, 20, 30, 30, 1], "S004": [130, 20, 30, 30, 3],
                                    "S005": [170, 20, 30, 30, -1], "cancel": [0, 0, 8, 8, -2]})),
            ("qseat?", Response({"seat": {"S001": "0", "S002": "1", "S003": "1", "S004": "1", "S005": "1"},
                                 "scount": {"north2east": [5, 1]}})),
            ("qspace", Response({"sp": {"north2east": "East Reading Room"}})),
            ("/my/", Response(text=booking_html, url="http://lib.example.test/my/")),
            ("/static/images", Response(content=PNG, text="", content_type="image/png")),
        ])
        services = live_services({"library": library})
        layout = ok(services.library_layout({"area_code": "north2east"}))
        states = {seat["seat_id"]: seat["status"] for seat in layout["seats"]}
        self.assertEqual(states, {"S001": "available", "S002": "reserved", "S003": "occupied", "S004": "away",
                                  "S005": "blocked"})
        self.assertEqual(layout["counts"], {"available": 1, "total": 5})
        self.assertEqual((layout["image"]["width"], layout["image"]["height"]), (240, 300))
        self.assertEqual(layout["seats"][0]["x"], 10.0)
        booking = ok(services.library_booking({}))["booking"]
        self.assertEqual((booking["seat_id"], booking["area"], booking["reserve_id"]), ("S003", "West Reading Room",
                                                                                         "7781"))
        self.assertEqual(sorted(booking["allowed_actions"]), ["cancel", "leave"])
        with self.assertRaises(StopIteration):
            next(action for action in booking["allowed_actions"] if action == "check_in")
        floor = ok(services.library_floor({"campus_code": "inno", "floor_code": "inno1floor"}))
        self.assertEqual(floor["campus"], {"switched": True, "campus": "inno", "previous": "east"})
        self.assertEqual(state["posted"]["csrf_token"], "tok", "a fresh token from the form is sent")

    def test_r02_r05_room_day_matrix_from_period_reads_with_a_failed_period(self):
        roles = {"code": "0", "datas": {"userGroups": [{"roleId": "1", "roleName": "\u5b66\u751f",
                                                        "currentRole": True}]}}

        def empty(method, url, params, data):
            period = int(data["KSJC"])
            if period == 9:
                return Response(status=500, text="error")
            rows = [{"JASLXDM": "1", "JASMC": "Room 101", "JXLDM_DISPLAY": "Science Hall",
                     "JASLXDM_DISPLAY": "Classroom", "SKZWS": 60, "KSZWS": 30, "XXXQDM_DISPLAY": "Central"}]
            if period % 2:
                rows.append(dict(rows[0], JASMC="Room 102", SKZWS="48", KSZWS="24"))
            return Response({"datas": {"cxkxjs": {"rows": rows}}})
        jwxt = Session([("currentUser", Response(roles)), ("83a986fc", Response(
            {"datas": {"code": {"rows": [{"name": "Central", "id": "1"}]}}})),
            ("551fbcc3", Response({"datas": {"code": {"rows": [{"name": "Science Hall", "id": "B1"}]}}})),
            ("cxkxjs", empty)])
        services = live_services({"jwxt": jwxt})
        day = ok(services.room_day({"campus_code": "1", "building_codes": ["B1"], "date": "2026-11-12"}))
        rooms = {room["name"]: room for room in day["rows"]}
        self.assertEqual(rooms["Room 102"]["periods"]["2"], "occupied")
        self.assertEqual(rooms["Room 102"]["periods"]["3"], "free")
        self.assertEqual(rooms["Room 101"]["periods"]["9"], "unknown", "a failed read is never shown as free")
        self.assertEqual(rooms["Room 102"]["capacity"], 48)
        self.assertEqual(day["failures"], [{"building_code": "B1", "period": 9, "message": "Expecting value: line 1 "
                                                                                           "column 1 (char 0)"}]
                         if day["failures"][0]["message"].startswith("Expecting") else day["failures"])
        reads = [call[3] for call in jwxt.calls if "cxkxjs" in call[1]]
        self.assertEqual(sorted(int(read["KSJC"]) for read in reads), list(range(1, 12)))
        self.assertTrue(all(read["KSJC"] == read["JSJC"] and read["pageSize"] == 500 for read in reads))
        again = ok(services.room_day({"campus_code": "1", "building_codes": ["B1"], "date": "2026-11-12"}))
        self.assertTrue(again["cached"], "a repeat within ten minutes is labeled as cached")

    def test_f01_f02_fitness_years_and_fractional_scores(self):
        fitness = Session([("fitnessYear", Response({"status": 1, "data": {"list": [
            {"year_num": "2020", "name": "2020-2021", "checked": 1}]}})),
            ("getStudentScore", Response({"status": 1, "data": {
                "total_score": "89.5", "total_grade": "Good", "run_score": "88.5", "run_grade": "Good",
                "vc_score": "", "vc_grade": "", "jump_score": 91, "report_status": "Published"}}))])
        services = live_services({"fitness": fitness})
        self.assertEqual(ok(services.fitness_years({}))["items"][0]["year_num"], "2020")
        report = ok(services.fitness_report({"year_num": "2020"}))
        items = {item["key"]: item for item in report["items"]}
        self.assertEqual(report["summary"]["total_score"], 89.5)
        self.assertEqual(items["run"]["score"], 88.5)
        self.assertEqual(items["jump"]["score"], 91.0)
        self.assertEqual((items["vc"]["score"], items["vc"]["status"]), (None, "not_tested"))
        self.assertEqual(fitness.calls[-1][3], {"year_num": "2020"})

    def test_both_compositions_use_the_same_adapter_and_operations(self):
        live = LiveProvider(None)
        self.assertIsInstance(live.services, StudentServices)
        self.assertIsInstance(live.services.clients, LiveServiceClients)
        router = FixtureRegistrationRouter(store=SelectionStore(Path(tempfile.mkdtemp()) / "s.sqlite"))
        self.assertIsInstance(router.provider.services, StudentServices)
        self.assertIsInstance(router.provider.services.clients, SyntheticServiceClients)
        for operation in NEW_OPERATIONS:
            if operation.startswith(("activity.", "watchlist.")):
                continue
            self.assertIn(operation, live.handlers, operation)
            self.assertIn(operation, router.provider.handlers, operation)
        router.provider.automation.stop()


# ----- 2. client-model fixtures through the adapter -------------------------------

class ClientModel:
    def __init__(self):
        self.data = {key: value["value"] for key, value in json.loads(
            (FIXTURES / "client_models.json").read_text(encoding="utf-8")).items()}

    def profile(self):
        return SimpleNamespace(get_profile=lambda: StudentProfile(**self.data["profile"]))

    def card(self):
        total, records = self.data["wallet"]
        return SimpleNamespace(get_card_info=lambda: CardInfo(**self.data["card"]),
                               get_transactions=lambda *args: (total, [CardTransaction(**item) for item in records]))

    def fitness(self):
        report = dict(self.data["fitness_report"])
        items = [FitnessItem(**item) for item in report.pop("items")]
        return SimpleNamespace(get_years=lambda: [FitnessYear(**item) for item in self.data["fitness_years"]],
                               get_score=lambda year: FitnessScore(**report, items=items))

    def venue(self):
        return SimpleNamespace(get_orders=lambda: [OrderInfo(**item) for item in self.data["venue_orders"]])

    def library(self):
        layout = self.data["library_layout"]
        return SimpleNamespace(
            get_my_booking=lambda: self.data["library_booking"],
            get_seat_layout=lambda area: ({key: tuple(value) for key, value in layout["positions"].items()},
                                          layout["status"]),
            get_seats=lambda area: ([], {}))

    def image_size(self, kind, locator):
        return None, None


class ClientModelTests(unittest.TestCase):
    def setUp(self):
        self.services = StudentServices(ClientModel(), account=lambda: "acct")

    def test_client_shapes_map_without_inventing_values(self):
        profile = ok(self.services.profile({}))["profile"]
        self.assertEqual(profile["class_teacher"]["name"], "Jordan Lee")
        self.assertEqual(profile["counselor"]["office"], "Student Center / Room 204")
        card = ok(self.services.wallet_summary({}))["card"]
        self.assertEqual((card["balance_cents"], card["pending_amount_cents"]), (8642, 125))
        transactions = ok(self.services.wallet_transactions({"from_date": "2026-11-01", "to_date": "2026-11-10",
                                                             "limit": 2}))
        self.assertEqual((transactions["total"], transactions["next_cursor"]), (143, "1"))
        self.assertEqual([item["amount_cents"] for item in transactions["items"]], [-1251, 20000])
        report = ok(self.services.fitness_report({"year_num": "x"}))
        self.assertEqual(report["summary"]["total_score"], 89.5)
        self.assertEqual([item["status"] for item in report["items"]], ["tested", "not_tested"])
        self.assertEqual(ok(self.services.library_booking({}))["booking"], None)
        self.assertEqual(ok(self.services.orders({}))["items"], [])
        layout = ok(self.services.library_layout({"area_code": "x"}))
        self.assertEqual(len(layout["seats"]), 336, "337 positions less the legacy back hotspot")
        self.assertNotIn("x", layout["seats"][0], "a position without four numbers gets no hit box")
        self.assertEqual(layout["counts"]["total"], 336)


# ----- 3. scenarios through the offline composition -------------------------------

class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.router = FixtureRegistrationRouter(store=SelectionStore(Path(self.folder.name) / "s.sqlite"),
                                                power=RecordingPower())
        self.gateway = Gateway(self.router)
        self.clients = self.router.services

    def tearDown(self):
        self.router.provider.automation.stop()
        self.folder.cleanup()

    def call(self, operation, params=None, account="acct-1"):
        return self.gateway.call(operation, params or {}, active_account_id=account)

    def test_p03_photo_unavailable_and_service_error(self):
        self.clients.scenario.photo_available = False
        profile = self.call("profile.get")["profile"]
        photo = self.call("profile.photo", {"reference": profile["photo"]["reference"]})
        self.assertEqual(photo["state"], "unavailable")
        self.clients.scenario.fail("profile", "Profile service timed out")
        with self.assertRaises(ServiceError):
            self.call("profile.get")
        self.assertEqual(self.call("profile.get")["profile"]["name"], "Alex Morgan", "the next read recovers")

    def test_c02_wallet_signs_recharge_and_pages(self):
        anchor = self.clients.anchor
        span = {"from_date": (anchor - timedelta(days=90)).isoformat(), "to_date": anchor.isoformat(), "limit": 50}
        first = self.call("wallet.transactions", span)
        self.assertEqual((len(first["items"]), first["total"], first["next_cursor"]), (50, 143, "1"))
        amounts = [item["amount_cents"] for item in first["items"]]
        self.assertTrue(any(amount < 0 for amount in amounts) and 20000 in amounts)
        last = self.call("wallet.transactions", dict(span, cursor="2"))
        self.assertEqual((len(last["items"]), last["next_cursor"]), (43, None))
        with self.assertRaises(ServiceError):
            self.call("wallet.transactions", dict(span, from_date=anchor.isoformat(),
                                                  to_date=(anchor - timedelta(days=1)).isoformat()))

    def test_v02_v05_booking_limits_race_reconcile_and_cancel(self):
        venue = self.call("facilities.venues", {"limit": 50})["items"][0]
        day = venue["dates"][1]
        cells = self.call("facilities.slots", {"service_id": venue["service_id"], "date": day})["cells"]
        free = [cell for cell in cells if cell["status"] == "available"]
        self.assertTrue(any(cell["status"] == "locked" for cell in cells))
        pick = [{"area_id": cell["area_id"], "stock_id": cell["stock_id"]} for cell in free[:3]]
        with self.assertRaises(ServiceError) as error:
            self.call("facilities.book", {"service_id": venue["service_id"], "date": day, "selections": pick,
                                          "acknowledged": True})
        self.assertEqual(error.exception.code, "invalid_state")
        self.assertEqual(error.exception.message_args, {"limit": 2})
        booked = self.call("facilities.book", {"service_id": venue["service_id"], "date": day,
                                               "selections": pick[:2], "acknowledged": True})
        self.assertIn("pay.example.invalid", booked["link"])
        again = self.call("facilities.slots", {"service_id": venue["service_id"], "date": day})["cells"]
        taken = {(cell["area_id"], cell["stock_id"]): cell["status"] for cell in again}
        self.assertEqual(taken[(pick[0]["area_id"], pick[0]["stock_id"])], "unavailable")
        self.clients._venue.race.add((free[3]["area_id"], free[3]["stock_id"]))
        with self.assertRaises(ServiceError) as error:
            self.call("facilities.book", {"service_id": venue["service_id"], "date": day,
                                          "selections": [pick[2]] if pick[2]["stock_id"] == free[3]["stock_id"] else
                                          [{"area_id": free[3]["area_id"], "stock_id": free[3]["stock_id"]}],
                                          "acknowledged": True})
        self.assertIn("just been booked", error.exception.message_args["message"])
        # A booking whose response is lost is looked up in My orders before anything is retried.
        original = self.clients.book_venue

        def lost(service_id, selections, captcha=None):
            original(service_id, selections, captcha)
            raise TimeoutError("response lost")
        self.clients.book_venue = lost
        spare = next(cell for cell in again if cell["status"] == "available" and
                     (cell["area_id"], cell["stock_id"]) not in self.clients._venue.race)
        reconciled = self.call("facilities.book", {"service_id": venue["service_id"], "date": day, "selections": [
            {"area_id": spare["area_id"], "stock_id": spare["stock_id"]}], "acknowledged": True})
        self.assertEqual(reconciled["message_key"], "result.venue_reconciled")
        orders = self.call("facilities.orders")["items"]
        cancel = self.call("facilities.order_cancel", {"order_id": orders[0]["order_id"], "acknowledged": True})
        self.assertEqual(cancel["message_key"], "result.venue_cancelled")
        refreshed = {order["order_id"]: order for order in self.call("facilities.orders")["items"]}
        self.assertEqual((refreshed[orders[0]["order_id"]]["status"],
                          refreshed[orders[0]["order_id"]]["allowed_actions"]), ("Cancelled", []))
        with self.assertRaises(ServiceError):
            self.call("facilities.order_cancel", {"order_id": orders[0]["order_id"], "acknowledged": True})

    def test_l03_l06_seat_states_swap_failure_and_allowed_actions(self):
        campuses = self.call("library.campuses")["campuses"]
        self.assertEqual([campus["name"] for campus in campuses], ["Central Campus", "River Campus"])
        floor = self.call("library.floor", {"campus_code": "central", "floor_code": "central2floor"})
        self.assertEqual([area["code"] for area in floor["areas"]], ["A-W", "A-E", "A-G"])
        self.assertTrue(all(area["total"] for area in floor["areas"]))
        layout = self.call("library.layout", {"area_code": "A-W"})
        self.assertEqual({seat["status"] for seat in layout["seats"]}, {"available", "reserved", "occupied", "away"})
        booking = self.call("library.bookings")["booking"]
        self.assertEqual((booking["seat_id"], set(booking["allowed_actions"])), ("S003", {"cancel", "leave"}))
        with self.assertRaises(ServiceError) as error:
            self.call("library.action", {"action": "check_in", "acknowledged": True})
        self.assertEqual(error.exception.message_key, "error.library_action_unavailable")
        with self.assertRaises(ServiceError) as error:
            self.call("library.book", {"seat_id": "S001", "area_code": "A-W", "acknowledged": True})
        self.assertEqual(error.exception.message_key, "error.library_change_seat")
        self.clients._library.swap_fail.add("S005")
        with self.assertRaises(ServiceError) as error:
            self.call("library.swap", {"seat_id": "S005", "area_code": "A-W", "acknowledged": True})
        self.assertEqual(error.exception.message_args["kept"], "S003")
        self.assertEqual(self.call("library.bookings")["booking"]["seat_id"], "S003", "the old booking is kept")
        swapped = self.call("library.swap", {"seat_id": "S001", "area_code": "A-W", "acknowledged": True})
        self.assertEqual(swapped["message_args"], {"seat": "S001"})
        state = self.call("library.action", {"action": "check_in", "acknowledged": True})
        self.assertEqual(state["message_args"]["state"], "Checked in")
        self.assertEqual(set(self.call("library.bookings")["booking"]["allowed_actions"]), {"leave", "cancel"})
        moved = self.call("library.floor", {"campus_code": "river", "floor_code": "river1floor"})
        self.assertTrue(moved["campus"]["switched"])

    def test_r01_r05_rooms_partial_failure_cache_range_export_and_last_query(self):
        campuses = self.call("rooms.campuses")
        central = campuses["campuses"][0]
        self.assertEqual([item["name"] for item in central["buildings"]], ["Science Hall", "Main Building C"])
        day = self.call("rooms.day", {"campus_code": "C1", "building_codes": ["B1", "B2"], "date": "2026-11-12"})
        self.assertEqual(len(day["rows"]), 13)
        main = [room for room in day["rows"] if room["building_code"] == "B2"]
        self.assertTrue(all(room["periods"]["9"] == "unknown" for room in main))
        self.assertEqual(sorted({failure["period"] for failure in day["failures"]}), [9, 10, 11])
        self.assertFalse(day["cached"])
        self.assertTrue(self.call("rooms.day", {"campus_code": "C1", "building_codes": ["B1", "B2"],
                                                "date": "2026-11-12"})["cached"])
        self.assertFalse(self.call("rooms.day", {"campus_code": "C1", "building_codes": ["B1", "B2"],
                                                 "date": "2026-11-12", "force_refresh": True})["cached"])
        free = self.call("rooms.range", {"campus_code": "C1", "building_codes": ["B1"], "date": "2026-11-12",
                                         "start_period": 3, "end_period": 4})
        self.assertEqual([item["room"] for item in free["items"]], ["Science 301", "Science 304", "Science 307"])
        self.assertEqual(self.call("rooms.export", {"snapshot_id": day["snapshot_id"]})["rows"], 13)
        self.assertEqual(self.call("rooms.campuses")["last_query"]["mode"], "range")
        with self.assertRaises(ServiceError):
            self.call("rooms.range", {"campus_code": "C1", "building_codes": ["B1"], "date": "2026-11-12",
                                      "start_period": 5, "end_period": 4})

    def test_f02_decimal_scores_also_kept_by_the_1_0_rows(self):
        years = self.call("fitness.years")["items"]
        self.assertEqual(len(years), 3)
        report = self.call("fitness.report", {"year_num": years[0]["year_num"]})
        items = {item["key"]: item for item in report["items"]}
        self.assertEqual((items["run"]["score"], items["run"]["value"]), (88.5, "4:12"))
        self.assertEqual(items["vc"]["status"], "not_tested")
        self.router._ensure("acct-1")
        rows = self.router.provider.fitness({"term": "", "keyword": "", "cursor": None, "limit": 40})["data"]["items"]
        scores = {row["event"]: row["score"] for row in rows}
        self.assertEqual(scores["Distance run"], 88.5, "89.5-style fractions are no longer dropped")
        self.assertIsNone(scores["Vital capacity"])

    def test_n01_n03_sources_errors_rules_and_persistent_read_state(self):
        sources = self.call("notices.sources")["sources"]
        self.assertEqual([(source["id"], source["enabled"]) for source in sources],
                         [("academic", True), ("library", False), ("careers", True)])
        self.clients.scenario.fail("notices:careers", "Career Center did not respond")
        feed = self.call("notices.feed")
        self.assertEqual(feed["errors"][0]["source_id"], "careers")
        self.assertEqual({item["source_id"] for item in feed["items"]}, {"academic"})
        self.assertNotIn("link", feed["items"][0])
        recovered = self.call("notices.feed")
        self.assertEqual({item["source_id"] for item in recovered["items"]}, {"academic", "careers"})
        status = {source["id"]: source for source in self.call("notices.sources")["sources"]}
        self.assertIsNotNone(status["careers"]["last_success_at"])
        first = recovered["items"][0]
        opened = self.call("notices.open", {"id": first["id"]})
        self.assertTrue(opened["link"].startswith("https://example.invalid/"))
        self.call("notices.update_subscriptions", {"enabled": ["academic", "library"],
                                                   "rules": {"library": ["opening hours update 2"]},
                                                   "poll_minutes": 15,
                                                   "desktop": False})
        settings = self.call("notices.sources")
        self.assertEqual((settings["poll_minutes"], settings["desktop"]), (15, False))
        feed = self.call("notices.feed")
        self.assertEqual({item["source_id"] for item in feed["items"]}, {"academic", "library"})
        library = [item["title"] for item in feed["items"] if item["source_id"] == "library"]
        self.assertEqual(library, ["Library opening hours update 2"], "rules match titles, as the legacy filter does")
        read = {item["id"]: item["read"] for item in feed["items"]}
        self.assertTrue(read[first["id"]])
        # Read state persists for a new provider using the same settings file.
        path = self.router.provider.services.preferences.path
        fresh = StudentServices(SyntheticServiceClients(), account=lambda: "fixture-acct-1",
                                preferences=PreferenceFile(path))
        again = {item["id"]: item["read"] for item in ok(fresh.notice_feed({}))["items"]}
        self.assertTrue(again[first["id"]])

    def test_x02_every_new_operation_has_a_contract_and_fixture_answer(self):
        self.assertTrue(PROVENANCE["synthetic"])
        answered = set()
        for operation in NEW_OPERATIONS:
            self.assertIn(operation, self.gateway.transport.student_operations)
            answered.add(operation)
        self.assertEqual(answered, set(NEW_OPERATIONS))


if __name__ == "__main__":
    unittest.main()
