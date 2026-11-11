"""Test preserved wire keys and private URL binding without network I/O."""

import unittest
from urllib.parse import urlsplit, urlunsplit

from desktop_ui.bindings import EndpointBindings, PLACEHOLDER_HOST, ROUTES
from desktop_ui.gateway import CONTRACT, read_json, validate
from desktop_ui.wire_response import catalog_page, room_page, weekly_page


class WireResponseTest(unittest.TestCase):
    def test_raw_fixtures_normalize_to_ui_schemas(self):
        fixtures = read_json("wire_fixtures.json")
        examples = {
            "catalog.list": catalog_page(fixtures["registration"], category_code="XGXK"),
            "rooms.list": room_page(fixtures["rooms"], date="2030-10-18", start_period=3, end_period=4),
            "weekly.list": weekly_page(fixtures["weekly"], week=7),
        }
        for operation, page in examples.items():
            with self.subTest(operation=operation):
                self.assertTrue(page["items"])
                validate(CONTRACT["operations"][operation]["response"], page)
        self.assertEqual(examples["rooms.list"]["items"][0]["seats"], 48)
        self.assertEqual(examples["catalog.list"]["items"][0]["category"], "General education courses")

    def test_all_route_references_use_the_inert_host(self):
        for route in ROUTES.values():
            self.assertEqual(urlsplit(route["url"]).hostname, PLACEHOLDER_HOST)
            self.assertTrue(set(route["operations"]) <= CONTRACT["operations"].keys())

    def test_placeholder_cannot_be_bound_as_a_private_url(self):
        key = "rooms.rows"
        with self.assertRaises(ValueError):
            EndpointBindings({key: ROUTES[key]["url"]}).url(key)
        with self.assertRaises(ValueError):
            EndpointBindings({}).url(key)

    def test_template_variables_are_escaped_without_network_access(self):
        key = "learning.activities"
        template = urlunsplit(("https", "private.invalid", "/activities/{course_id}", "", ""))
        url = EndpointBindings({key: template}).url(key, course_id="demo/section")
        self.assertEqual(urlsplit(url).path, "/activities/demo%2Fsection")


if __name__ == "__main__":
    unittest.main()
