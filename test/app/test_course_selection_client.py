import json
import unittest

from app.selection.client import SelectionAuthRequired, SelectionCategoryClosed, SelectionClient, flatten_courses


class Response:
    def __init__(self, payload, *, text=None, status_code=200):
        self.content = json.dumps(payload, ensure_ascii=False).encode("utf-8") if text is None else text.encode("utf-8")
        self.text = self.content.decode("utf-8")
        self.headers = {}
        self.status_code = status_code

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self):
        self.calls = []
        self.responses = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.responses.pop(0)


class SelectionClientContractTest(unittest.TestCase):
    def test_bootstrap_establishes_memory_token_and_batch(self):
        session = FakeSession()
        session.responses = [
            Response({}, text="var uid='student';"),
            Response({"code": "1", "data": {"token": "memory-token", "number": "student"}}),
            Response({"code": "1", "data": {"campus": "1", "electiveBatchList": [
                {"code": "batch", "canSelect": "1", "schoolTerm": "2026-2027-1"}]}}),
        ]
        client = SelectionClient(session)
        self.assertEqual(client.bootstrap()["batch"], "batch")
        self.assertEqual(client.token, "memory-token")
        self.assertTrue(all(call[2]["_skip_auth_check"] for call in session.calls))
        self.assertEqual(session.calls[2][2]["headers"]["token"], "memory-token")

    def test_only_known_minor_program_closure_has_a_distinct_error(self):
        session = FakeSession()
        session.responses = [
            Response({"code": "2", "msg": "\u67e5\u8be2\u7ed3\u679c:\u8f85\u4fee\u8bfe\u7a0b\u672a\u5f00\u653e"}),
            Response({"code": "2", "msg": "Synthetic unrelated error"}),
        ]
        client = SelectionClient(session)
        client.token, client.number, client.batch = "token", "student", {"code": "batch"}
        with self.assertRaises(SelectionCategoryClosed):
            client.list_courses("FXKC")
        with self.assertRaisesRegex(RuntimeError, "Synthetic unrelated error") as raised:
            client.list_courses("FXKC")
        self.assertIs(type(raised.exception), RuntimeError)

    def test_selected_rows_deduplicate_exact_teaching_class_id(self):
        session = FakeSession()
        session.responses = [
            Response({"code": "1", "dataList": [{"courseName": '\u8bfe\u7a0b\u7532', "tcList": [
                {"teachingClassID": "C1", "teacherName": '\u6559\u5e08\u7532'}]}]}),
            Response({"code": "1", "dataList": [{"teachingClassID": "C1", "courseName": '\u8bfe\u7a0b\u7532'}]}),
            Response({"code": "1", "dataList": [{"teachingClassID": "C2", "courseName": '\u8bfe\u7a0b\u4e59'}]}),
        ]
        client = SelectionClient(session)
        client.token, client.number, client.batch = "token", "student", {"code": "batch"}
        self.assertEqual(client.selected_ids(), {"C1", "C2"})

    def test_write_request_is_single_shot_and_uses_exact_class_id(self):
        session = FakeSession()
        session.responses = [Response({"code": "1", "msg": '\u5df2\u63a5\u6536'})]
        client = SelectionClient(session)
        client.token, client.number = "token", "student"
        client.batch, client.student = {"code": "batch"}, {"campus": "1"}
        self.assertEqual(client.submit({"category": "FAWKC", "class_id": "C1"})["code"], "1")
        self.assertEqual(len(session.calls), 1)
        method, url, kwargs = session.calls[0]
        self.assertEqual(method, "POST")
        self.assertTrue(url.endswith("/elective/volunteer.do"))
        self.assertTrue(kwargs["_skip_auth_check"])
        self.assertEqual(json.loads(kwargs["data"]["addParam"])["data"]["teachingClassId"], "C1")

    def test_non_json_login_page_requires_auth(self):
        session = FakeSession()
        session.responses = [Response({}, text="<html>login</html>")]
        client = SelectionClient(session)
        client.token = "token"
        with self.assertRaises(SelectionAuthRequired):
            client.student_status()

    def test_http_unauthorized_triggers_relogin(self):
        session = FakeSession()
        session.responses = [Response({}, status_code=401)]
        client = SelectionClient(session)
        client.token = "token"
        with self.assertRaises(SelectionAuthRequired):
            client.student_status()

    def test_flatten_both_program_and_public_courses(self):
        program = {"courseNumber": "MATH1", "courseName": '\u6570\u5b66', "credit": "2",
                   "departmentName": '\u5b66\u9662', "courseNatureName": '\u5fc5\u4fee', "hours": "32",
                   "tcList": [{"teachingClassID": "C1", "teacherName": '\u6559\u5e08\u7532', "isFull": "0"}]}
        public = {**program, "teachingClassID": "C2", "tcList": None}
        self.assertEqual(flatten_courses("FAWKC", [program])[0]["class_id"], "C1")
        self.assertEqual(flatten_courses("XGXK", [public])[0]["class_id"], "C2")




