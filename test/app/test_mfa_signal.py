import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

TEST_DOMAIN = "qt-ui"
TEST_REGRESSION = True

from app.threads.EmptyRoomThread import EmptyRoomThread
from app.threads.ExamScheduleThread import ExamScheduleThread
from app.threads.GraduateScheduleThread import GraduateScheduleThread
from app.threads.GraduateScoreThread import GraduateScoreThread
from app.threads.JudgeThread import JudgeChoice, JudgeThread
from app.threads.LMSThread import LMSThread
from app.threads.ScheduleAttendanceThread import ScheduleAttendanceThread
from app.threads.ScheduleThread import ScheduleThread
from app.threads.ScoreThread import ScoreThread
from app.threads.VenueThread import VenueThread
from app.utils.account import request_mfa
from auth import ServerError


def _switch_and_raise(error, holder, new_current):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def side_effect(*args, **kwargs):
        holder.current = new_current
        raise error

    return side_effect


class _SnapshotThenSwitch:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    def __init__(self, first, second):
        self.first = first
        self.second = second
        self.reads = 0

    @property
    def current(self):
        self.reads += 1
        return self.first if self.reads == 1 else self.second


def _fake_account(username, password):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    session = Mock()
    session.has_login = False
    account = SimpleNamespace(
        username=username,
        password=password,
        type=None,
        POSTGRADUATE=None,
        MFASignal=Mock(),
        session_manager=Mock(),
    )
    account.session_manager.get_session.return_value = session
    return account, session


class RequestMFATest(unittest.TestCase):
    def test_none_account_is_ignored(self):
        request_mfa(None)  #

    def test_account_is_notified(self):
        account = SimpleNamespace(MFASignal=Mock())
        request_mfa(account)
        account.MFASignal.emit.assert_called_once_with(True)


class MFA102TargetTest(unittest.TestCase):
    def test_account_removed_mid_login_still_reports_failure(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        thread = ExamScheduleThread()
        errors, canceled = [], []
        thread.error.connect(lambda title, detail: errors.append((title, detail)))
        thread.canceled.connect(lambda: canceled.append(True))

        account = SimpleNamespace(
            username="u", password="p", MFASignal=Mock(), session_manager=Mock()
        )
        holder = SimpleNamespace(current=account)
        account.session_manager.get_session.return_value.ensure_login.side_effect = (
            _switch_and_raise(ServerError(102, "mfa"), holder, None)
        )

        with patch("app.threads.ExamScheduleThread.accounts", holder):
            thread.run()

        self.assertEqual(1, len(errors))
        self.assertEqual('\u767b\u5f55\u95ee\u9898', errors[0][0])
        self.assertEqual([True], canceled)
        account.MFASignal.emit.assert_called_once_with(True)

    def test_switch_mid_login_notifies_owning_account(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        first = SimpleNamespace(
            username="a", password="ap", MFASignal=Mock(), session_manager=Mock()
        )
        second = SimpleNamespace(
            username="b", password="bp", MFASignal=Mock(), session_manager=Mock()
        )
        holder = SimpleNamespace(current=first)
        first.session_manager.get_session.return_value.ensure_login.side_effect = (
            _switch_and_raise(ServerError(102, "mfa"), holder, second)
        )

        thread = JudgeThread(first, JudgeChoice.GET_COURSES)
        canceled = []
        thread.canceled.connect(lambda: canceled.append(True))

        #
        with patch("app.threads.JudgeThread.accounts", holder, create=True):
            thread.run()

        first.MFASignal.emit.assert_called_once_with(True)
        second.MFASignal.emit.assert_not_called()
        self.assertEqual([True], canceled)


class LoginUsesSnapshotTest(unittest.TestCase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    @staticmethod
    def _run_with_switch(thread, module, first, second, first_session):
        holder = _SnapshotThenSwitch(first, second)
        first_session.ensure_login.side_effect = ServerError(102, "mfa")
        errors, canceled = [], []
        thread.error.connect(lambda title, detail: errors.append((title, detail)))
        thread.canceled.connect(lambda: canceled.append(True))
        with patch(f"{module}.accounts", holder):
            thread.run()
        return errors, canceled, holder

    def _assert_snapshot_used(self, module, factory):
        first, first_session = _fake_account("a", "ap")
        second, _ = _fake_account("b", "bp")
        thread = factory()
        errors, canceled, holder = self._run_with_switch(
            thread, module, first, second, first_session
        )
        #
        first_session.ensure_login.assert_called_once()
        self.assertEqual("a", first_session.ensure_login.call_args.args[0])
        #
        second.session_manager.get_session.assert_not_called()
        #
        first.MFASignal.emit.assert_called_once_with(True)
        second.MFASignal.emit.assert_not_called()
        self.assertEqual(1, len(errors))
        self.assertEqual([True], canceled)
        #
        self.assertEqual(1, holder.reads)

    def test_exam_schedule_thread(self):
        self._assert_snapshot_used("app.threads.ExamScheduleThread", ExamScheduleThread)

    def test_empty_room_thread(self):
        self._assert_snapshot_used("app.threads.EmptyRoomThread", EmptyRoomThread)

    def test_graduate_schedule_thread(self):
        self._assert_snapshot_used(
            "app.threads.GraduateScheduleThread", GraduateScheduleThread
        )

    def test_graduate_score_thread(self):
        self._assert_snapshot_used(
            "app.threads.GraduateScoreThread", GraduateScoreThread
        )

    def test_lms_thread(self):
        self._assert_snapshot_used("app.threads.LMSThread", LMSThread)

    def test_score_thread(self):
        self._assert_snapshot_used("app.threads.ScoreThread", ScoreThread)

    def test_schedule_attendance_thread(self):
        def factory():
            thread = ScheduleAttendanceThread()
            #
            thread.start_date = "2026-01-01"
            thread.end_date = "2026-01-01"
            return thread

        self._assert_snapshot_used(
            "app.threads.ScheduleAttendanceThread", factory
        )

    def test_schedule_thread_login_uses_snapshot(self):
        #
        self._assert_snapshot_used("app.threads.ScheduleThread", ScheduleThread)

    def test_venue_thread_session_uses_snapshot(self):
        first, first_session = _fake_account("a", "ap")
        second, _ = _fake_account("b", "bp")
        thread = VenueThread()
        holder = _SnapshotThenSwitch(first, second)
        first_session.ensure_login.side_effect = ServerError(102, "mfa")
        errors, canceled = [], []
        thread.error.connect(lambda title, detail: errors.append((title, detail)))
        thread.canceled.connect(lambda: canceled.append(True))
        with patch("app.threads.VenueThread.accounts", holder):
            thread.run()
        #
        first.session_manager.get_session.assert_called_once_with("venue")
        second.session_manager.get_session.assert_not_called()
        self.assertEqual([True], canceled)
        self.assertEqual(1, holder.reads)




