"""Exercise the contract across every list and representative mutation flows."""

import unittest

from desktop_ui.fixtures import FixtureTransport
from desktop_ui.gateway import CONTRACT, PAGES, Gateway, OperationRouter, ServiceError, success
from desktop_ui.i18n import Translator


def query(key, **overrides):
    filters = {name: (7 if name == "week" else None if kind.endswith("?") else
                      False if kind == "bool" else "") for name, kind in PAGES[key]["fields"]}
    return {**filters, "keyword": "", "cursor": None, "limit": 40, **overrides}


class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.gateway = Gateway(FixtureTransport())

    def test_every_list_validates(self):
        for page in PAGES:
            with self.subTest(page=page):
                result = self.gateway.call(page + ".list", query(page))
                self.assertGreater(len(result["items"]), 0)

    def test_filters_and_opaque_cursor(self):
        data = self.gateway.call("catalog.list", query("catalog", open_only=True, hide_conflicts=True, limit=1))
        self.assertEqual(data["items"][0]["id"], "sec-1")
        next_page = self.gateway.call("catalog.list", query("catalog", open_only=True,
                                      hide_conflicts=True, limit=1, cursor=data["next_cursor"]))
        self.assertEqual(next_page["items"][0]["id"], "sec-3")

    def test_rejected_enrollment_does_not_change_enrolled_list(self):
        with self.assertRaises(ServiceError) as raised:
            self.gateway.call("registration.submit", {"section_id": "sec-2"})
        self.assertEqual(raised.exception.code, "section_unavailable")
        self.assertEqual(len(self.gateway.call("enrolled.list", query("enrolled"))["items"]), 1)

    def test_enrollment_receipt_poll_and_withdrawal(self):
        submitted = self.gateway.call("registration.submit", {"section_id": "sec-3"})
        self.assertEqual(submitted["status"], "accepted")
        confirmed = self.gateway.call("registration.status", {"job_id": submitted["job_id"]})
        self.assertEqual(confirmed["status"], "completed")
        self.gateway.call("registration.withdraw", {"id": confirmed["id"]})
        rows = self.gateway.call("withdrawals.list", query("withdrawals"))["items"]
        self.assertIn("sec-3", {row["section_id"] for row in rows})

    def test_multistep_verification(self):
        account = {"account_id": "acct-1"}
        challenge = self.gateway.call("session.sign_in", {**account, "login": "demo", "secret": "example"})
        self.assertEqual(challenge["challenge_kind"], "image_then_code")
        payload = {**account, "challenge_id": challenge["challenge_id"]}
        code = self.gateway.call("session.send_code", {**payload, "image_answer": "DESK"})
        self.assertEqual(code["challenge_kind"], "code")
        self.gateway.call("session.verify", {**payload, "code": "123456"})
        state = self.gateway.call("accounts.list", query("accounts"))["items"][0]
        self.assertEqual(state["status"], "Connected")

    def test_queue_and_watch_options_round_trip(self):
        self.gateway.call("watchlist.update", {"id": "watch-1", "interval_seconds": 23, "enabled": True,
                          "starts_at": None, "ends_at": None, "keep_awake": True})
        row = self.gateway.call("watchlist.list", query("watchlist"))["items"][0]
        self.assertEqual(row["interval_seconds"], 23)
        result = self.gateway.call("queue.configure", {"id": "queue-1", "starts_at": "2030-10-18T12:00:00Z",
                                   "enabled": True, "ends_at": None, "keep_awake": True,
                                   "max_enrollments": 2, "credit_limit": 5, "stop_on_failure": False})
        self.assertEqual(result["status"], "completed")
        row = self.gateway.call("queue.list", query("queue"))["items"][0]
        self.assertEqual(row["max_enrollments"], 2)

    def test_private_handler_and_locale_are_independent(self):
        calls = []
        def handler(params, context):
            calls.append(context)
            return success({"items": [], "total": 0, "next_cursor": None})
        gateway = Gateway(OperationRouter({"rooms.list": handler}))
        translated = Translator("en-GB", {"page.rooms": "Teaching rooms"})
        self.assertEqual(translated("page.rooms", "Room finder"), "Teaching rooms")
        gateway.call("rooms.list", query("rooms"), locale=translated.locale, active_account_id="acct-test")
        self.assertEqual(calls, [{"locale": "en-GB", "active_account_id": "acct-test"}])

    def test_bad_provider_payload_is_rejected(self):
        gateway = Gateway(OperationRouter({"rooms.list": lambda params, context:
                         success({"items": [], "total": "0", "next_cursor": None})}))
        with self.assertRaises(ServiceError) as raised:
            gateway.call("rooms.list", query("rooms"))
        self.assertEqual(raised.exception.code, "contract_error")

    def test_every_action_has_a_registered_contract(self):
        for page in PAGES.values():
            for action in page["actions"]:
                with self.subTest(action=action["id"]):
                    spec = CONTRACT["operations"][action["id"]]
                    expected = {field[0] for field in action["fields"]}
                    if action["selected"]:
                        expected.add(action["selected"])
                    self.assertEqual(expected, set(spec["request"]["required"]))


if __name__ == "__main__":
    unittest.main()
