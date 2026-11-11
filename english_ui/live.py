"""Private transport binding for the existing campus service clients."""

from datetime import date, datetime, timedelta
import hashlib
from threading import RLock
from uuid import uuid4
from zoneinfo import ZoneInfo

import requests

from app.selection.client import SelectionAuthRequired, SelectionClient
from app.venues.venue import VenueAPIError, VenueUtil
from app.sessions.session_backend import AccessMode
from app.utils.account import DEFAULT_ACCOUNT_PATH, Account
from app.utils.config import cfg
from app.utils.mfa import MFACancelledError
from app.utils.session_persistence import _write_bytes_atomically
from attendance.attendance import Attendance
from auth import ServerError, getOrdinaryUrl
from card.campus_card import CampusCard, CardProfile
from gmis.schedule import GraduateSchedule
from gmis.score import GraduateScore
from hello.profile import HelloProfile
from jwxt.calendar import SchoolCalendar
from jwxt.empty_room import EmptyRoom
from jwxt.schedule import Schedule
from jwxt.school_course import SchoolCourseQuery
from jwxt.score import Score
from library.seats import CAMPUSES, CAMPUS_FLOORS, Library
from lms.lms import LMSUtil
from notification.crawlers import create_crawler
from notification.source import source_registry
from qms.judge import QMSAutoJudge, QMSError
from schedule.schedule_service import ScheduleService
from urllib.parse import urlsplit

from desktop_ui.gateway import failure, read_json, receipt, success
from desktop_ui.wire_response import weekly_page
from automation import SelectionAutomation
from registration import RegistrationService
from activity_log import SOURCES, ActivityLog, CursorError, OperationRecorder, redact
from student_services import LiveServiceClients, PreferenceFile, StudentServices
from webvpn import WebVpnCodec, WebVpnError
from workflows import WorkflowService


TIMEZONE = ZoneInfo("Asia/Shanghai")
CATEGORIES = read_json("wire_fields.en.json")["registration.query"]["category_values"]


def today():
    return datetime.now(TIMEZONE).date()


def text(value):
    return "" if value is None else str(value)


def number(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def integer(value):
    return max(0, int(number(value)))


def flag(value):
    return value is True or str(value) == "1"


def identity(*values):
    return hashlib.sha256("|".join(map(str, values)).encode()).hexdigest()[:20]


def iso_instant(value):
    value = text(value).strip()
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        try:
            stamp = datetime.strptime(value, "%Y%m%d%H%M%S")
        except ValueError:
            return None
    return (stamp if stamp.tzinfo else stamp.replace(tzinfo=TIMEZONE)).isoformat()


def start_index(params):
    cursor = params["cursor"]
    if cursor is None:
        return 0
    if not cursor.isdecimal():
        raise ValueError("Invalid list cursor")
    return int(cursor)


def page(rows, params, *, search=True):
    keyword = params.get("keyword", "").strip().casefold()
    if keyword and search:
        rows = [row for row in rows if any(keyword in text(value).casefold() for value in row.values())]
    start = start_index(params)
    end = start + params["limit"]
    return success({"items": rows[start:end], "next_cursor": str(end) if end < len(rows) else None,
                    "total": len(rows)})


class LiveProvider:
    def __init__(self, prompts, postgraduate=False, account_manager=None, settings=None, selection_store=None,
                 power=None, webvpn=None, activity_log=None, service_clients=None, preferences=None):
        self.prompts = prompts
        self.account_manager = account_manager
        self.settings = settings
        self.signed_out = set(settings.value("signedOut", [], type=list)) if settings else set()
        self.postgraduate = postgraduate
        self.lock = RLock()
        self.profiles = {"campus": {"label": "Campus account", "account": None}}
        self.active = "campus"
        self.account = None
        self.clients = {}
        self.week = 1
        self.term = ""
        self.section_cache = {}
        self.selected_cache = {}
        self.library_seats = {}
        self.venue_slots = {}
        self.venue_orders = {}
        self.lms_entries = {}
        self.read_notices = {}
        self.local = {}
        self.account_local = {}
        self.saved_plan_sections = {}
        self.plan_sections = {}
        self.automation = (SelectionAutomation(self, page, store=selection_store, power=power)
                           if account_manager is not None or selection_store is not None else None)
        self.registration = RegistrationService(
            lambda: self.selection(), self.automation.store if self.automation else None,
            lambda: (self.account.uuid, self.profiles.get(self.active, {}).get("label", "Campus account"))
            if self.account is not None else None, notify=self.desktop_notice)
        # The automation layer reads sections cached by the catalog scan.
        self.section_cache = self.registration.section_cache
        self.lists_scope = None
        self.desktop_notices = []
        self.webvpn = webvpn or WebVpnCodec.legacy()
        self.workflows = WorkflowService(self) if self.automation else None
        # Unified Execution activity (A01-A07) and the shared student-service adapter (P, C, V, L, R, F, N).
        if activity_log is None:
            from app.utils.migrate_data import DATA_DIRECTORY
            from pathlib import Path
            if account_manager is not None:
                activity_log = ActivityLog(Path(DATA_DIRECTORY) / "campus-desk-activity.sqlite")
                preferences = preferences or PreferenceFile(Path(DATA_DIRECTORY) / "campus-desk-services.json")
            else:
                activity_log = ActivityLog()
        self.activity_log = activity_log
        self.recorder = OperationRecorder(activity_log, self.account_key, secrets=self._secrets)
        self.services = StudentServices(service_clients or LiveServiceClients(self), account=self.account_key,
                                        preferences=preferences)
        self.registration.activity.on_start = lambda run: self._journal_record(run, pending=True)
        self.registration.activity.on_finish = self._journal_record
        self.handlers = {
            "weekly.list": self.weekly, "attendance.list": self.attendance,
            "catalog.list": self.catalog, "enrolled.list": self.registration.enrolled,
            "withdrawals.list": self.registration.withdrawals, "preview.list": self.preview,
            "registration.submit": self.registration.submit, "registration.withdraw": self.withdraw,
            "registration.context": self.registration.context, "registration.options": self.registration.options,
            "registration.health": self.registration.health, "registration.reconcile": self.reconcile,
            "catalog.details": self.registration.details, "catalog.history": self.registration.history,
            "catalog.presets": self.registration.presets, "catalog.save_preset": self.registration.save_preset,
            "catalog.rename_preset": self.registration.rename_preset,
            "catalog.delete_preset": self.registration.delete_preset,
            "queue.test_enrollment": self.registration.test_enrollment,
            "preferences.list": self.preferences, "preferences.update": self.update_preference,
            "lists.restore": self.restore_record, "plans.copy_to_queue": self.copy_plan_to_queue,
            "registration.export": self.export_plans, "registration.import": self.import_plans,
            "directory.list": self.directory, "rooms.list": self.rooms, "grades.list": self.grades,
            "profile.list": self.profile, "wallet.list": self.wallet, "learning.list": self.learning,
            "learning.open": self.open_learning, "calendar.list": self.calendar,
            "evaluations.list": self.evaluations, "evaluations.submit": self.submit_evaluation,
            "links.list": self.links, "links.resolve": self.resolve_link,
            "facilities.list": self.facilities, "facilities.reserve": self.reserve_venue,
            "facilities.cancel": self.cancel_venue, "library.list": self.library,
            "library.reserve": self.reserve_seat, "library.cancel": self.cancel_seat,
            "library.check_in": self.check_in_seat,
            "notices.list": self.notices, "notices.mark_read": self.mark_notice,
            "fitness.list": self.fitness,
            "exams.list": self.exams, "checkins.list": self.checkins, "card.list": self.card_details,
            "calendar.open": self.open_calendar,
        }
        if self.workflows is not None:
            self.handlers.update(self.workflows.handlers())
        self.handlers.update(self.services.handlers())
        self.load_profiles()

    def load_profiles(self):
        if self.account_manager is None:
            return
        for account in self.account_manager:
            if cfg.keepSessionOnExit.value and account.uuid not in self.signed_out:
                account.session_manager.restore_persisted_state(account)
            account.session_manager.set_mfa_provider(self.prompts)
            self.profiles[account.uuid] = {"label": account.nickname or "Campus account", "account": account}
        current = self.account_manager.current
        if current:
            self.profiles.pop("campus", None)
            self._switch(current.uuid)

    def save_profiles(self):
        manager = self.account_manager
        if manager is None:
            return
        if cfg.useKeyring.value:
            manager.save_to_keyring()
        else:
            data = manager.encrypt_save(manager.key) if manager.encrypted else manager.save()
            _write_bytes_atomically(DEFAULT_ACCOUNT_PATH, data.encode("utf-8"))

    def save_sessions(self):
        if self.account_manager is None:
            return
        for account in self.account_manager:
            if cfg.keepSessionOnExit.value and account.uuid not in self.signed_out:
                account.session_manager.save_persisted_state(account)
            else:
                account.session_manager.clear_persisted_session_state(account)

    def keep_alive(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            if self.account is not None:
                self.account.session_manager.keep_alive_logged_in_sessions(self.account.uuid)
                if self.account_manager is not None and cfg.keepSessionOnExit.value:
                    self.account.session_manager.save_persisted_state(self.account)
        finally:
            self.lock.release()

    def _set_signed_out(self, profile_id, value):
        if value:
            self.signed_out.add(profile_id)
        else:
            self.signed_out.discard(profile_id)
        if self.settings is not None:
            self.settings.setValue("signedOut", sorted(self.signed_out))

    # ----- unified activity -----------------------------------------------------

    def account_key(self):
        return self.account.uuid if self.account is not None else None

    def _secrets(self):
        account = self.account
        client = self.registration.client
        return [value for value in (getattr(account, "username", None), getattr(account, "password", None),
                                    getattr(client, "number", None), getattr(client, "token", None)) if value]

    JOURNAL_FEATURES = {"queue": ("queue", "run"), "watch": ("watch", "write"), "workflow": ("workflow", "run"),
                        "test": ("enrollment", "test"), "withdrawal": ("withdrawal", "withdraw"),
                        "reconciliation": ("enrollment", "reconcile"), "manual": ("enrollment", "submit"),
                        "submit": ("enrollment", "submit"), "scheduler": ("watch", "status"),
                        "auth": ("session", "refresh"), "session": ("session", "refresh")}

    def _journal_record(self, run, pending=False):
        """Registration runs (manual, test, queue, watch writes, workflows) as unified records with child phases."""
        feature, operation = self.JOURNAL_FEATURES.get(run.get("kind"), ("enrollment", run.get("kind") or "write"))
        stages = [{"stage": stage.get("stage"), "phase": stage.get("phase"),
                   "at": datetime.fromtimestamp(stage["at"], TIMEZONE).isoformat() if stage.get("at") else None,
                   "elapsed_ms": stage.get("elapsed_ms"), "duration_ms": stage.get("duration_ms"),
                   "code": stage.get("code"), "message": stage.get("message"), "transport": stage.get("transport"),
                   "target": stage.get("class_id"), "verified": stage.get("verified")}
                  for stage in run.get("stages") or []]
        scope = run.get("scope") or [self.account_key(), None]
        state = "Running" if pending else run.get("state")
        if state == "Finished":
            # A run closed without an explicit result (a watch write): its stages decide the outcome.
            phases = [stage.get("phase") or "" for stage in stages]
            if any(stage.get("verified") for stage in stages):
                state = "Completed"
            elif any(phase in ("uncertain", "timeout", "cancelled") for phase in phases):
                state = "Needs review"
            elif any("reject" in phase or (phase == "submit_response" and stage.get("code") not in (None, "", "1"))
                     for phase, stage in zip(phases, stages)):
                state = "Rejected"
            else:
                state = "Completed"
        self.activity_log.append({
            "record_id": run["run_id"], "run_id": run["run_id"], "feature_id": feature, "operation": operation,
            "account_key": scope[0], "batch": scope[1], "target_id": ",".join(run.get("targets") or []) or None,
            "target_label": ", ".join(run.get("targets") or []) or run.get("kind"),
            "started": run["started"], "finished": None if pending else run.get("finished"),
            "status": state, "message": run.get("message") or (stages[-1]["message"] if stages else ""),
            "business_code": next((stage["code"] for stage in reversed(stages) if stage.get("code")), None),
            "stages": stages})

    SCAN_STATUS = {"full": "No vacancy", "vacancy": "Vacancy found", "failed": "Failed", "skipped": "Skipped",
                   "unknown": "Unknown"}

    def _scan_record(self, event):
        message = event.get("message") or ""
        if event.get("delay_reason"):
            message += f" (scan delayed: {event['delay_reason']})"
        started = event.get("started") or self.registration.clock()
        self.activity_log.append({
            "record_id": f"scan-{event.get('key')}-{int(started * 1000)}", "feature_id": "watch",
            "operation": "scan", "account_key": self.account_key(), "task_id": event.get("key"),
            "target_id": event.get("key"), "target_label": event.get("label") or event.get("key"),
            "started": started, "finished": self.registration.clock(),
            "status": self.SCAN_STATUS.get(event.get("outcome"), "Unknown"), "message": message,
            "retry_reason": event.get("delay_reason"),
            "batch": (self.registration.scope() or (None, None))[1],
            "stages": [{"stage": "Capacity read", "capacity": event.get("capacity"), "enrolled": event.get("enrolled"),
                        "observed_interval_seconds": event.get("observed_seconds"),
                        "configured_interval_seconds": event.get("interval_seconds"), "message": message}]})

    def activity_records(self, params):
        if self.account is None:
            return failure("disconnected", "error.disconnected")
        try:
            data = self.activity_log.query(self.account_key(), features=params.get("features") or [],
                                           from_at=params.get("from_at"), to_at=params.get("to_at"),
                                           keyword=params.get("keyword") or "", cursor=params.get("cursor"),
                                           limit=params.get("limit") or 50)
        except CursorError:
            return failure("invalid_cursor", "error.invalid_cursor")
        except ValueError:
            return failure("invalid_state", "error.activity_range")
        return success(data)

    def activity_detail(self, params):
        if self.account is None:
            return failure("disconnected", "error.disconnected")
        record = self.activity_log.detail(self.account_key(), params["record_id"])
        if record is None:
            return failure("not_found", "error.not_found")
        return success({"record": record})

    @staticmethod
    def activity_sources(_params):
        return success({"sources": [{"id": key, "label": value["label"], "operations": list(value["operations"])}
                                    for key, value in SOURCES.items()]})

    def watch_status(self, _params):
        """Read without the provider lock or a network bootstrap, so a busy scheduler stays observable (W02)."""
        if self.account is None:
            return failure("disconnected", "error.disconnected")
        if self.automation is None:
            return success({"items": [], "scheduler_alive": False, "heartbeat_at": None})
        scheduler = self.automation.scheduler
        if scheduler is not None and scheduler.account == self.account.uuid:
            batch = scheduler.batch
        else:
            client = self.registration.client
            batch = (client.batch or {}).get("code") if client is not None and client.batch else None
            if not batch and self.settings is not None:
                batch = self.settings.value(f"selectionBatch/{self.account.uuid}", "", type=str)
        if not batch:
            return success({"items": [], "scheduler_alive": False, "heartbeat_at": None})
        return success(self.automation.watch_status((self.account.uuid, batch)))

    def __call__(self, request):
        """Every user-visible operation is recorded once, after it returns and outside the provider lock."""
        operation, params = request["operation"], request["params"]
        if operation in ("activity.records", "activity.detail", "activity.sources", "watchlist.status"):
            handler = {"activity.records": self.activity_records, "activity.detail": self.activity_detail,
                       "activity.sources": self.activity_sources, "watchlist.status": self.watch_status}[operation]
            return handler(params)
        return self.recorder(operation, params, lambda: self._dispatch(request))

    def _dispatch(self, request):
        if request["operation"] == "activity.list":
            # Progress is read from the journal's own buffer, never behind the provider lock (S02).
            if self.account is None:
                return failure("disconnected", "error.disconnected")
            return self.registration.activity_rows(request["params"])
        if request["operation"] in ("webvpn.encode", "webvpn.decode"):
            # Local conversion only: no session, account or network request (VPN-01).
            return self.convert_webvpn(request["operation"], request["params"])
        if request["operation"] in ("workflow.run_state", "workflow.stop") and self.workflows is not None:
            # Live run state and Stop must work while a run holds the provider lock.
            if self.account is None:
                return failure("disconnected", "error.disconnected")
            handler = self.workflows.run_state if request["operation"] == "workflow.run_state" else self.workflows.stop
            return handler(request["params"])
        with self.lock:
            operation, params = request["operation"], request["params"]
            try:
                if operation.startswith(("accounts.", "session.")):
                    return self.account_operation(operation, params)
                if self.account is None:
                    return failure("disconnected", "error.disconnected")
                if request["context"]["active_account_id"] != self.active:
                    return failure("invalid_state", "error.invalid_state")
                handler = self.handlers.get(operation)
                if handler:
                    return handler(params)
                if self.automation and operation.startswith(("watchlist.", "queue.")):
                    return self.automation.call(operation, params)
                if operation in self.local:
                    return page(self.local[operation], params)
                if operation.startswith(("favorites.", "plans.", "preferences.")):
                    return self.local_action(operation, params)
                return failure("not_configured", "error.not_configured", {"operation": operation})
            except MFACancelledError:
                return failure("cancelled", "error.cancelled")
            except SelectionAuthRequired:
                self.registration.health_state = "reauthentication_required"
                return failure("reauthentication", "error.registration_auth", retryable=False)
            except requests.RequestException:
                return failure("unavailable", "error.unavailable", retryable=operation.endswith(".list"))
            except (ServerError, QMSError, VenueAPIError) as error:
                message = error.message if isinstance(error, ServerError) else str(error)
                return failure("provider_error", "error.provider", {"message": message})
            except (KeyError, TypeError, ValueError):
                return failure("provider_shape", "error.provider_shape")

    def _switch(self, profile_id):
        if self.automation and profile_id != self.active:
            self.automation.stop()
        self.active = profile_id
        self.account = self.profiles[profile_id]["account"] if profile_id not in self.signed_out else None
        if self.account is not None:
            self.postgraduate = self.account.type == Account.POSTGRADUATE
        self.clients.clear()
        self.registration.reset()
        self.lists_scope = None
        self.selected_cache.clear()
        self.library_seats.clear()
        self.venue_slots.clear()
        self.venue_orders.clear()
        self.lms_entries.clear()
        self.local = self.account_local.setdefault(profile_id, {key + ".list": [] for key in
            ("favorites", "plans", "preferences", "watchlist", "queue", "activity")})
        self.plan_sections = self.saved_plan_sections.setdefault(profile_id, {})
        if self.automation and self.account:
            data = self.automation.store.get(self.account.uuid, "workspace", "config", "lists") or {}
            for key in ("favorites.list", "plans.list", "preferences.list"):
                self.local[key] = data.get(key, [])
            self.plan_sections.clear()
            self.plan_sections.update(data.get("plan_sections", {}))
        self.week = self.profiles[profile_id].get("week", 1)
        self.term = self.profiles[profile_id].get("term", "")

    def account_operation(self, operation, params):
        manager = self.account_manager
        locked = manager is not None and manager.encrypted and manager.key is None
        if operation == "accounts.list":
            return page([{"id": key, "label": item["label"], "active": self.active == key,
                          "status": ("Locked" if locked else "Signed out" if key in self.signed_out or not item["account"]
                                     else "Connected" if any(s.has_login for s in item["account"].session_manager.instances.values() if s)
                                     else "Saved"), "expires_at": None}
                         for key, item in self.profiles.items()], params)
        if locked:
            return failure("locked", "error.vault_locked")
        if operation == "accounts.add":
            profile_id = uuid4().hex
            self.profiles[profile_id] = {"label": params["label"], "account": None}
            return success(receipt(profile_id))
        profile_id = params["account_id"]
        if profile_id not in self.profiles:
            return failure("not_found", "error.not_found")
        profile = self.profiles[profile_id]
        if operation == "accounts.activate":
            self._switch(profile_id)
            if manager is not None and profile["account"] is not None:
                manager.current = profile["account"]
                self.save_profiles()
        elif operation == "accounts.remove":
            if profile_id == self.active:
                return failure("invalid_state", "error.invalid_state")
            self.profiles.pop(profile_id)
            if manager is not None and profile["account"] is not None:
                removed = profile["account"]
                manager.remove(removed)
                self.save_profiles()
                removed.session_manager.clear_all_session_state(removed)
            self._set_signed_out(profile_id, False)
            self.account_local.pop(profile_id, None)
            self.saved_plan_sections.pop(profile_id, None)
        elif operation == "session.sign_in":
            existing = profile["account"]
            if existing is not None and existing.username != params["login"]:
                return failure("invalid_state", "error.profile_login_mismatch")
            if manager is not None:
                existing = next((one for one in manager if one.username == params["login"]), existing)
            type_ = existing.type.value if existing else int(self.postgraduate)
            account = Account(params["login"], params["secret"], nickname=profile["label"],
                              uuid=existing.uuid if existing else None, type=type_)
            site = "gmis" if type_ else "jwxt"
            session = self._ensure(account, site)
            if not session.has_login:
                return failure("disconnected", "error.disconnected")
            self._discover_term(profile, session, postgraduate=bool(type_))
            if manager is not None:
                previous = list(manager.accounts), manager.current
                if existing:
                    manager.accounts[manager.accounts.index(existing)] = account
                else:
                    manager.append(account)
                manager.current = account
                try:
                    self.save_profiles()
                except Exception:
                    manager.accounts[:], manager.current = previous
                    raise
                self.profiles.pop(profile_id)
                profile_id = account.uuid
                self.profiles[profile_id] = profile
            profile["account"] = account
            self._set_signed_out(profile_id, False)
            self._switch(profile_id)
            self.clients[site] = session
            if manager is not None and cfg.keepSessionOnExit.value:
                account.session_manager.save_persisted_state(account)
        elif operation == "session.refresh":
            if profile["account"] is None:
                return failure("disconnected", "error.disconnected")
            account = profile["account"]
            site = "gmis" if account.type == Account.POSTGRADUATE else "jwxt"
            session = self._ensure(account, site)
            self._discover_term(profile, session, postgraduate=site == "gmis")
            self._set_signed_out(profile_id, False)
            if profile_id == self.active:
                self._switch(profile_id)
                self.clients[site] = session
        elif operation == "session.sign_out":
            if self.automation and self.active == profile_id:
                self.automation.stop()
            account = profile["account"]
            if account is not None:
                account.session_manager.clear_all_session_state(account, include_persisted=self.account_manager is not None)
                self._set_signed_out(profile_id, True)
            if profile_id == self.active:
                self._switch(profile_id)
        else:
            return failure("invalid_state", "error.invalid_state")
        return success(receipt(profile_id))

    def _ensure(self, account, site):
        session = account.session_manager.get_session(site)
        session.ensure_login(account.username, account.password, account=account,
                             mfa_provider=self.prompts, allow_qrcode_login=False,
                             preferred_access_mode=AccessMode.NORMAL,
                             is_postgraduate=account.type == Account.POSTGRADUATE)
        return session

    def session(self, site):
        if site not in self.clients or not self.clients[site].has_login:
            self.clients[site] = self._ensure(self.account, site)
        return self.clients[site]

    def _discover_term(self, profile, session, *, postgraduate):
        try:
            if postgraduate:
                schedule = GraduateSchedule(session)
                term = schedule.getCurrentTerm()
                start = schedule.getStartOfTermMap().get(term)
                if isinstance(start, str):
                    start = date.fromisoformat(start[:10])
            else:
                schedule = Schedule(session)
                term = schedule.termString
                start = schedule.getStartOfTerm()
            profile["term"] = text(term)
            if isinstance(start, datetime):
                start = start.date()
            if isinstance(start, date):
                profile["week"] = max(1, min(53, (today() - start).days // 7 + 1))
                profile["start"] = start
        except (ServerError, requests.RequestException, KeyError, ValueError, TypeError):
            pass

    def prepare_current_term(self):
        with self.lock:
            if self.account is None:
                return False
            site = "gmis" if self.postgraduate else "jwxt"
            profile = self.profiles[self.active]
            self._discover_term(profile, self.session(site), postgraduate=self.postgraduate)
            self.week = profile.get("week", 1)
            self.term = profile.get("term", "")
            if self.automation:
                self.automation.restore()
            return True

    def weekly(self, params):
        week = params["week"]
        if self.postgraduate:
            raw = GraduateSchedule(self.session("gmis")).getSchedule()
            rows = [{"id": identity(index, row["name"]), "course": text(row["name"]),
                     "day": int(row["day_of_week"]), "start_period": int(row["period_start"]),
                     "end_period": int(row["period_end"]), "room": text(row.get("classroom")),
                     "teacher": text(row.get("teacher"))} for index, row in enumerate(raw)
                    if week in ScheduleService.parse_weeks_string(row.get("weeks", ""))]
        else:
            raw = Schedule(self.session("jwxt")).getSchedule(self.term or None)
            rows = weekly_page({"datas": {"xskcb": {"rows": raw}}}, week=week)["items"]
        return page(rows, params)

    def attendance(self, params):
        service = Attendance(self.session("attendance"), self.postgraduate)
        term = params["term"] or self.term
        semester = next((item for item in service.semesters if Attendance._term_name(item) == term), None)
        if semester is None and term:
            return page([], params)
        if semester is None:
            semester = service.getNearTerm()
            term = Attendance._term_name(semester)
        start = date.fromisoformat(semester["startDate"][:10])
        end = today()
        limit = min(params["limit"], 50)
        index = start_index(params)
        raw = service.attendanceDetailByTime(start.isoformat(), end.isoformat(), index + 1, limit)
        try:
            lessons = service.getScheduleLessons(term) if raw else []
        except (ServerError, requests.RequestException, KeyError, TypeError, ValueError):
            lessons = []
        rows = []
        for item in raw:
            if item.term_string != term:
                continue
            week_rows = weekly_page({"datas": {"xskcb": {"rows": lessons}}}, week=item.week)["items"]
            names = dict.fromkeys(lesson["course"] for lesson in week_rows
                                  if lesson["day"] == item.date.isoweekday()
                                  and lesson["start_period"] <= int(item.start_time) <= lesson["end_period"]
                                  and lesson["room"] == item.location)
            detail = ' \xb7 '.join(part for part in (item.location, item.teacher,
                                 f"Periods {item.start_time}\u2013{item.end_time}") if part)
            rows.append({"id": text(item.sbh), "course": " / ".join(names), "date": item.date.isoformat(),
                         "status": item.status.name.replace("_", " ").capitalize(), "method": detail})
        keyword = params["keyword"].casefold().strip()
        if keyword:
            rows = [row for row in rows if any(keyword in text(value).casefold() for value in row.values())]
        return success({"items": rows, "total": None,
                        "next_cursor": str(index + 1) if len(raw) == limit else None})

    def exams(self, params):
        if self.postgraduate:
            return failure("invalid_state", "error.graduate_exams")
        service = Schedule(self.session("jwxt"))
        term = params["term"] or self.term or service.termString
        rows = [{"id": identity(index, item.get("KCH"), term), "course": text(item.get("KCM")), "term": term,
                 "meeting": text(item.get("KSSJMS")), "room": text(item.get("JASMC")),
                 "seat": text(item.get("ZWH"))}
                for index, item in enumerate(service.getExamSchedule(term))]
        return page(rows, params)

    def checkins(self, params):
        service = Attendance(self.session("attendance"), self.postgraduate)
        index = start_index(params)
        response = service.getFlowRecordWithPage(index + 1, min(50, params["limit"]))
        keyword = params["keyword"].strip().casefold()
        rows = [{"id": text(row.sbh), "occurred_at": text(row.water_time), "location": text(row.place),
                 "status": row.type_.name.capitalize()}
                for row in response["data"] if keyword in f"{row.place} {row.water_time}".casefold()]
        return success({"items": rows, "total": None if keyword else response["total_count"],
                        "next_cursor": str(index + 1) if index + 1 < response["total_pages"] else None})

    def directory(self, params):
        service = SchoolCourseQuery(self.session("jwxt"))
        term = params["term"] or service.current_term()
        if not term:
            return failure("unavailable", "error.unavailable")
        department = params["subject"].strip()
        if department:
            department = next((code for code, name in service.departments()
                               if department.casefold() in (name.casefold(), code.casefold())), None)
            if department is None:
                return page([], params)
        index, limit = start_index(params), params["limit"]
        total, records = service.query(term, course_name=params["keyword"], department=department or "",
                                       page=index + 1, page_size=limit)
        rows = [{"id": identity(row.term, row.course_code, row.class_code), "code": row.course_code,
                 "course": row.course_name, "term": row.term or term, "subject": row.department,
                 "teacher": row.teachers, "credits": number(row.credit), "meeting": row.time_place,
                 "room": "", "capacity": integer(row.capacity), "enrolled": integer(row.selected)}
                for row in records]
        return success({"items": rows, "total": total,
                        "next_cursor": str(index + 1) if (index + 1) * limit < total else None})

    def rooms(self, params):
        service = EmptyRoom(self.session("jwxt"))
        location = params["location"].strip()
        campus_name, _, building_name = location.partition("/")
        campuses = service.getCampusCode()
        buildings = service.getBuildingCode()
        campus_name, building_name = campus_name.strip(), building_name.strip()
        if campus_name in buildings and not building_name:
            building_name, campus_name = campus_name, ""
        if (campus_name and campus_name not in campuses) or (building_name and building_name not in buildings):
            return page([], params)
        when = params["date"] or today().isoformat()
        period = params["period"] or 1
        end_period = params.get("end_period") or period
        if not 1 <= period <= end_period <= 11:
            return failure("invalid_state", "error.room_period")
        raw = service.getEmptyRoom(campuses.get(campus_name, ""), buildings.get(building_name, ""),
                                   when, period, end_period)
        rows = []
        for row in raw:
            capacity = number(row["capacity"], None)
            seats = int(capacity) if capacity is not None and capacity >= 0 and capacity.is_integer() else None
            rows.append({"id": identity(row["campusName"], row["buildingName"], row["name"]),
                         "location": " / ".join((row["campusName"], row["buildingName"])),
                         "room": row["name"], "date": when, "from_period": period, "to_period": end_period,
                         "seats": seats, "available": True})
        return page(rows, params)

    def grades(self, params):
        term = params["term"] or None
        if self.postgraduate:
            if term:
                return failure("invalid_state", "error.graduate_grade_term")
            raw = GraduateScore(self.session("gmis")).grade()
            rows = [{"id": identity(index, row["courseName"]), "course": row["courseName"],
                     "term": "", "credits": number(row["coursePoint"]), "grade": text(row["score"]),
                     "points": number(row.get("gpa"))} for index, row in enumerate(raw)]
        else:
            raw = Score(self.session("jwxt")).grade(term, jwapp_format=False)
            rows = [{"id": identity(index, row.get("KCH"), row.get("XNXQDM")), "course": text(row["KCM"]),
                     "term": text(row.get("XNXQDM")), "credits": number(row.get("XF")),
                     "grade": text(row.get("ZCJ")), "points": number(row.get("XFJD"))}
                    for index, row in enumerate(raw)]
        return page(rows, params)

    def profile(self, params):
        profile = HelloProfile(self.session("hello")).get_profile()
        return page([{"id": self.active, "name": profile.name, "program": profile.major,
                      "cohort": profile.grade, "adviser": profile.class_teacher or profile.counselor,
                      "status": ""}], params)

    def wallet(self, params):
        end = date.fromisoformat(params["to_date"]) if params["to_date"] else today()
        start = date.fromisoformat(params["from_date"]) if params["from_date"] else end - timedelta(days=30)
        if start > end:
            return failure("invalid_state", "error.invalid_state")
        service = self.card_service()
        index, limit = start_index(params), params["limit"]
        total, records = service.get_transactions(start, end, index + 1, limit)
        keyword = params["keyword"].strip().casefold()
        rows = [{"id": identity(index, position, when), "occurred_at": when,
                 "description": row.description or row.merchant or row.type_name,
                 "amount": row.amount, "balance": row.balance, "currency": "CNY"}
                for position, row in enumerate(records) if (when := iso_instant(row.time))
                and (not keyword or keyword in f"{row.description} {row.merchant} {row.type_name}".casefold())]
        return success({"items": rows, "total": None if keyword else total,
                        "next_cursor": str(index + 1) if (index + 1) * limit < total else None})

    def card_service(self):
        session = self.session("campus_card")
        return CampusCard(session, CardProfile(session.user_name, session.student_no, session.card_account))

    def card_details(self, params):
        info = self.card_service().get_card_info()
        status = "Lost" if info.lost else "Frozen" if info.frozen else "Active"
        return page([{"id": "campus-card", "name": info.name, "balance": info.balance,
                      "pending_amount": info.pending_amount, "expiry": info.expire_date, "status": status}], params)

    def learning(self, params):
        service = LMSUtil(self.session("lms"))
        courses = service.get_my_courses()
        course_filter = params["course"].strip().casefold()
        kind = params["kind"].strip().casefold()
        if not course_filter and not kind:
            rows = [{"id": f"course-{course['id']}", "course": course["name"], "title": course["name"],
                     "kind": "Course", "due_date": None, "state": ""} for course in courses]
        else:
            rows = []
            for course in courses:
                if course_filter and not any(course_filter in text(course[key]).casefold()
                                             for key in ("id", "name", "course_code")):
                    continue
                for activity in service.get_course_activities(course["id"]):
                    if not activity["id"] or kind not in text(activity["type"]).casefold():
                        continue
                    end = iso_instant(activity["end_time"])
                    rows.append({"id": f"activity-{activity['id']}", "course": course["name"],
                                 "title": text(activity["title"]), "kind": text(activity["type"]),
                                 "due_date": end[:10] if end else None,
                                 "state": "Published" if activity["published"] else ""})
        self.lms_entries = {row["id"]: row for row in rows}
        return page(rows, params)

    def open_learning(self, params):
        key = params["id"]
        if key not in self.lms_entries:
            return failure("not_found", "error.not_found")
        kind, number_ = key.split("-", 1)
        service = LMSUtil(self.session("lms"))
        if kind == "course":
            return success(receipt(key, link=f"{service.BASE_URL}/user/index"))
        item = service.get_activity_detail(int(number_))
        uploads = item.get("uploads") or []
        for upload in uploads:
            url = upload.get("download_url") if upload.get("allow_download") else upload.get("preview_url")
            if url and urlsplit(url).scheme == "https":
                return success(receipt(key, link=url))
        return failure("not_found", "error.no_learning_resource")

    def calendar(self, params):
        service = Attendance(self.session("attendance"), self.postgraduate)
        rows = []
        for semester in service.semesters:
            term = Attendance._term_name(semester)
            if params["term"] and params["term"] != term:
                continue
            start, end = semester.get("startDate"), semester.get("endDate")
            if start and end:
                rows.append({"id": term, "term": term, "title": text(semester["semesterName"]),
                             "starts_on": start[:10], "ends_on": end[:10], "category": "Academic term"})
        return page(rows, params)

    def open_calendar(self, params):
        year = params["id"].rsplit("-", 1)[0]
        with requests.Session() as session:
            images = SchoolCalendar(session).get_calendar_images()
        image = next((item for item in images if item.year == year), None)
        return success(receipt(params["id"], link=image.url if image else SchoolCalendar.PAGE_URL))

    def evaluations(self, params):
        service = QMSAutoJudge(self.session("qms"))
        pending, completed = service.get_questionnaires()
        rows = []
        for item in pending + completed:
            instance = item.task.get("plan_instance") or {}
            if params["term"] and params["term"] != text(instance.get("term")):
                continue
            when = iso_instant(instance.get("end_time") or item.task.get("end_time"))
            rows.append({"id": item.response_id, "course": item.course_name, "teacher": ", ".join(item.lecturers),
                         "due_date": when[:10] if when else None,
                         "status": "Submitted" if item.finished else "Pending"})
        return page(rows, params)

    def submit_evaluation(self, params):
        service = QMSAutoJudge(self.session("qms"))
        pending, _ = service.get_questionnaires()
        item = next((item for item in pending if item.response_id == params["id"]), None)
        if item is None:
            return failure("not_found", "error.not_found")
        ok, message = service.save_answers(item, percent=params["rating"] * 20,
                                           comment=params["comment"], submit=True)
        return success(receipt(item.response_id)) if ok else failure("provider_error", "error.provider", {"message": message})

    def convert_webvpn(self, operation, params):
        """Encode or decode with the legacy WebVPN scheme. The address is never logged or stored."""
        try:
            convert = self.webvpn.encode if operation == "webvpn.encode" else self.webvpn.decode
            return success({"url": convert(params["url"]), "gateway": self.webvpn.gateway})
        except WebVpnError as error:
            return failure("invalid_link", "error.webvpn", {"message": str(error)})

    def links(self, params):
        links = [("Academic calendar", SchoolCalendar.PAGE_URL), ("Learning portal", LMSUtil.BASE_URL),
                 ("WebVPN portal", f"https://{self.webvpn.gateway}/")]
        return page([{"id": identity(url), "label": label, "kind": "Campus website", "value": url}
                     for label, url in links], params)

    def resolve_link(self, params):
        url = params["value"].strip()
        original = urlsplit(url)
        if original.hostname == "webvpn.xjtu.edu.cn":
            url = getOrdinaryUrl(url)
        target = urlsplit(url)
        if target.scheme not in ("http", "https") or target.username or target.password or not (
            target.hostname and target.hostname.endswith(".xjtu.edu.cn")
        ):
            return failure("unsupported_link", "error.unsupported_link")
        return success(receipt(link=url))

    def facilities(self, params):
        service = VenueUtil(self.session("venue"))
        self.venue_slots.clear()
        self.venue_orders.clear()
        when = params["date"] or today().isoformat()
        venue_query = params["location"].strip().casefold()
        venues = [venue for venue in service.get_venues() if not venue_query or
                  venue_query in f"{venue.id} {venue.name} {venue.address}".casefold()]
        rows = []
        for venue in venues if venue_query else venues[:1]:
            for slot in service.get_available_slots(venue.id, when):
                start, _, end = slot.time_slot.partition("-")
                starts_at, ends_at = iso_instant(f"{when}T{start}"), iso_instant(f"{when}T{end}")
                if starts_at and ends_at:
                    key = identity(venue.id, slot.stock_id, slot.area_id, when)
                    if slot.is_available:
                        self.venue_slots[key] = (venue.id, slot)
                    rows.append({"id": key,
                                 "location": venue.name, "activity": slot.area_name,
                                 "starts_at": starts_at, "ends_at": ends_at,
                                 "status": "Available" if slot.is_available else "Unavailable"})
        orders = []
        for order in service.get_orders():
            for index, detail in enumerate(order.details):
                if params["date"] and detail.date != when:
                    continue
                if venue_query and venue_query not in f"{detail.service_id} {detail.service_name}".casefold():
                    continue
                start, _, end = detail.time_slot.partition("-")
                starts_at, ends_at = iso_instant(f"{detail.date}T{start}"), iso_instant(f"{detail.date}T{end}")
                if not starts_at or not ends_at:
                    continue
                key = "order-" + identity(order.orderid, index)
                if order.status in (0, 1):
                    self.venue_orders[key] = order.orderid
                orders.append({"id": key, "location": detail.service_name, "activity": detail.area_name,
                               "starts_at": starts_at, "ends_at": ends_at, "status": order.status_text})
        rows = orders + rows
        return page(rows, params)

    def reserve_venue(self, params):
        from captcha_solver import build_yzm, detect_gap, fetch_captcha, gen_track

        key = params["id"]
        cached = self.venue_slots.get(key)
        if not cached:
            return failure("invalid_state", "error.venue_slot")
        venue_id, target = cached
        session = self.session("venue")
        service = VenueUtil(session)
        slots = service.get_available_slots(venue_id, target.date)
        if not any(slot.area_id == target.area_id and slot.stock_id == target.stock_id and slot.is_available for slot in slots):
            return failure("invalid_state", "error.venue_slot")
        for _ in range(3):
            try:
                cid, background, slider = fetch_captcha(session.backend.session)
                offset, _confidence = detect_gap(background, slider)
                proof = build_yzm(gen_track(offset), cid)
            except (requests.RequestException, RuntimeError, ValueError):
                continue
            response = service.book(venue_id, [(target.area_id, target.stock_id)], proof)
            order = response.get("object") or {}
            order_id = order.get("orderid") if isinstance(order, dict) else None
            if order_id or str(response.get("result")) == "2":
                link = service.pay_url(order_id) if order_id and number(order.get("price")) > 0 else None
                return success(receipt(key, link=link))
            message = text(response.get("message"))
            if '\u9a8c\u8bc1\u7801' not in message and "captcha" not in message.casefold():
                return failure("provider_error", "error.provider", {"message": message or "The venue did not accept this reservation."})
        return failure("captcha_failed", "error.venue_captcha")

    def cancel_venue(self, params):
        key = params["id"]
        order_id = self.venue_orders.get(key)
        if not order_id:
            return failure("invalid_state", "error.venue_order")
        service = VenueUtil(self.session("venue"))
        result = service.cancel_order(order_id)
        if str(result.get("result")) == "1":
            return success(receipt(key))
        return failure("provider_error", "error.provider", {"message": text(result.get("message")) or "Cancellation was rejected."})

    def library(self, params):
        self.library_seats.clear()
        if params["date"] and params["date"] != today().isoformat():
            return failure("invalid_state", "error.library_live_only")
        service = Library(self.session("library"))
        campus = service.get_current_campus()
        location = CAMPUSES.get(campus, "")
        floors = CAMPUS_FLOORS.get(campus, [])
        query = params["location"].strip().casefold()
        rows = []
        booking = service.get_my_booking()
        if booking:
            rows.append({"id": "current-booking", "location": location, "room": booking.area,
                         "seat": booking.seat_id, "starts_at": None, "ends_at": None,
                         "status": booking.status_text})
        for floor in floors if query else floors[:1]:
            for code, name in service.get_area_names(floor).items():
                if query and query not in f"{floor} {name} {code} {location}".casefold():
                    continue
                seats, _ = service.get_seats(code)
                for seat in seats:
                    key = identity(campus, code, seat.seat_id)
                    if seat.available:
                        self.library_seats[key] = (code, seat.seat_id)
                    rows.append({"id": key, "location": location, "room": name,
                                 "seat": seat.seat_id, "starts_at": None, "ends_at": None,
                                 "status": "Available" if seat.available else "Unavailable"})
        return page(rows, params)

    def reserve_seat(self, params):
        match = self.library_seats.get(params["id"])
        if not match:
            return failure("not_found", "error.not_found")
        area, seat = match
        service = Library(self.session("library"))
        if service.get_my_booking():
            return failure("invalid_state", "error.library_already_booked")
        result = service.book_seat(seat, area)
        return self._seat_result(params["id"], result)

    def cancel_seat(self, params):
        return self._library_action(params, '\u53d6\u6d88\u9884\u7ea6')

    def check_in_seat(self, params):
        return self._library_action(params, '\u5165\u9986\u7b7e\u5230')

    def _library_action(self, params, action):
        if params["id"] != "current-booking":
            return failure("not_found", "error.not_found")
        service = Library(self.session("library"))
        booking = service.get_my_booking()
        url = booking.action_urls.get(action) if booking else None
        if not url:
            return failure("invalid_state", "error.invalid_state")
        return self._seat_result(params["id"], service.execute_action(url))

    @staticmethod
    def _seat_result(key, result):
        if result.success:
            return success(receipt(key))
        return failure("provider_error", "error.provider", {"message": result.message})

    def notices(self, params):
        query = params["source"].strip().casefold()
        sources = [source for source in source_registry.sources(include_unverified=False) if not query or
                   query in f"{source.id} {source.display_name}".casefold()]
        earliest = date.fromisoformat(params["from_date"]) if params["from_date"] else date.min
        read = self.read_notices.get(self.active, set())
        rows = []
        for source in sources if query else sources[:1]:
            for item in create_crawler(source.id).get_notifications():
                if item.date is None or item.date < earliest:
                    continue
                key = identity(item.link)
                rows.append({"id": key, "title": item.title, "source": source.display_name,
                             "published_at": item.date.isoformat(),
                             "summary": item.description or "", "read": key in read})
        rows.sort(key=lambda row: row["published_at"], reverse=True)
        return page(rows, params)

    def mark_notice(self, params):
        self.read_notices.setdefault(self.active, set()).add(params["id"])
        return success(receipt(params["id"]))

    def fitness(self, params):
        """1.0 rows; fractional scores (89.5) and untested items are kept instead of being dropped (F02)."""
        service = self.services.clients.fitness()
        term = params["term"].strip()
        years = service.get_years()
        chosen = [year for year in years if term in (year.name, year.year_num)] if term else years[:1]
        rows = []
        for year in chosen:
            for item in service.get_score(year.year_num).items:
                score = number(item.score, None)
                rows.append({"id": identity(year.year_num, item.key), "term": year.name, "event": item.name,
                             "value": score, "unit": "points", "score": score})
        return page(rows, params)

    # ----- local lists, scoped by account and registration round (S10) -----

    LIST_KEYS = ("favorites.list", "plans.list", "preferences.list")

    def ensure_lists(self):
        """Load favorites, plans and preferences for the current account and round."""
        if self.automation is None or self.account is None:
            return
        scope = self.registration.scope_or_connect()
        if scope is None or scope == self.lists_scope:
            return
        store = self.automation.store
        data = store.get(scope[0], scope[1], "config", "lists")
        if data is None:
            # Safe migration: copy the older account-wide lists into this round once; the source stays.
            legacy = store.get(self.account.uuid, "workspace", "config", "lists")
            data = dict(legacy or {}, migrated_from="workspace" if legacy else None)
            store.put(scope[0], scope[1], "config", "lists", data)
        for key in self.LIST_KEYS:
            self.local[key] = data.get(key, [])
        self.plan_sections.clear()
        self.plan_sections.update(data.get("plan_sections", {}))
        self.lists_scope = scope

    def save_lists(self):
        if self.automation is None or self.lists_scope is None:
            return
        self.automation.store.put(*self.lists_scope, "config", "lists", {
            **{name: self.local[name] for name in self.LIST_KEYS}, "plan_sections": self.plan_sections})

    def preferences(self, params):
        self.ensure_lists()
        rows = sorted(self.local["preferences.list"], key=lambda row: (row["rank"], row["course"]))
        warnings = self.registration.preference_warnings(rows)
        return page([dict(row, warnings=warnings.get(row["id"], "")) for row in rows], params)

    def update_preference(self, params):
        self.ensure_lists()
        row = next((row for row in self.local["preferences.list"] if row["id"] == params["id"]), None)
        if row is None:
            return failure("not_found", "error.not_found")
        row["rank"] = params["rank"]
        self.save_lists()
        return success(receipt(params["id"]))

    def restore_record(self, params):
        """Put back the exact record removed by a local action (Undo)."""
        self.ensure_lists()
        rows = self.local[params["list"] + ".list"]
        record = params["record"]
        if not isinstance(record.get("id"), str) or not record["id"]:
            return failure("invalid_state", "error.invalid_state")
        if any(row["id"] == record["id"] for row in rows):
            return failure("invalid_state", "error.undo_not_needed")
        allowed = {"favorites": {"id", "section_id", "course", "code", "teacher"},
                   "preferences": {"id", "section_id", "course", "rank", "status"}}[params["list"]]
        rows.insert(min(params["position"], len(rows)), {key: value for key, value in record.items() if key in allowed})
        self.save_lists()
        return success(receipt(record["id"]))

    def copy_plan_to_queue(self, params):
        """Copy a plan's sections into the paused queue after revalidating them in this round."""
        self.ensure_lists()
        plan = next((row for row in self.local["plans.list"] if row["id"] == params["id"]), None)
        if plan is None or self.automation is None:
            return failure("not_found", "error.not_found")
        client = self.registration.connect()
        stale = [key for key in plan["section_ids"]
                 if (self.section_cache.get(key) or (None,))[0] != client.batch.get("code")]
        if stale:
            return failure("invalid_state", "error.plan_stale", {"count": len(stale)})
        for priority, key in enumerate(plan["section_ids"], 1):
            result = self.automation.call("queue.add", {"section_id": key, "priority": priority})
            if not result["ok"]:
                return result
        return success(receipt(params["id"], message_key="result.copied_to_queue",
                               message_args={"count": len(plan["section_ids"])}))

    def export_plans(self, params):
        if self.automation is None:
            return failure("not_configured", "error.not_configured", {"operation": "registration.export"})
        self.ensure_lists()
        scope = self.lists_scope
        bundle = self.automation.store.export_bundle(*scope)
        bundle.update(format="campus-desk-registration", version=2,
                      lists={name: self.local[name] for name in self.LIST_KEYS})
        return success(bundle)

    def import_plans(self, params):
        if self.automation is None:
            return failure("not_configured", "error.not_configured", {"operation": "registration.import"})
        self.ensure_lists()
        bundle = dict(params["bundle"])
        try:
            if bundle.get("format") == "campus-desk-registration" and bundle.get("version") == 2:
                lists = bundle.pop("lists", {})
                bundle["version"] = 1
            elif bundle.get("version") == 1:
                lists = {}
            else:
                raise ValueError("Unsupported revision")
            count = self.automation.store.import_bundle(*self.lists_scope, bundle)
        except ValueError:
            return failure("invalid_state", "error.import_rejected")
        for name in self.LIST_KEYS:
            for row in lists.get(name, []):
                if isinstance(row, dict) and isinstance(row.get("id"), str) and not any(
                        existing["id"] == row["id"] for existing in self.local[name]):
                    self.local[name].append(row)
        self.save_lists()
        return success(receipt(None, message_key="result.imported_paused", message_args={"count": count}))

    def reconcile(self, params):
        return success({"resolved": [{key: record.get(key) for key in ("op_id", "class_id", "state", "flow")}
                                     for record in self.registration.reconcile()]})

    def desktop_notice(self, title, detail):
        """Actionable terminal states; the owner launcher forwards these to the system tray."""
        self.desktop_notices.append((title, detail))
        del self.desktop_notices[:-50]

    def local_action(self, operation, params):
        self.ensure_lists()
        area, action = operation.split(".")
        rows = self.local[area + ".list"]
        if operation == "plans.create":
            name = params["name"].strip()
            if not name:
                return failure("invalid_state", "error.missing_name")
            key = uuid4().hex
            rows.append({"id": key, "name": name, "target_credits": params["target_credits"],
                         "notes": params["notes"], "section_ids": []})
        elif operation == "plans.add_section":
            key = params["plan_id"]
            plan = next((row for row in rows if row["id"] == key), None)
            if plan is None or params["section_id"] not in self.section_cache:
                return failure("not_found", "error.not_found")
            section = self.section_cache[params["section_id"]][1]
            self.plan_sections[params["section_id"]] = {field: section.get(field) for field in (
                "course_name", "teacher", "place", "credit", "course_number")}
            plan["section_ids"] = list(dict.fromkeys(plan["section_ids"] + [params["section_id"]]))
        elif operation == "plans.remove_section":
            key = params["id"]
            plan = next((row for row in rows if row["id"] == key), None)
            if plan is None or params["section_id"] not in plan["section_ids"]:
                return failure("not_found", "error.not_found")
            plan["section_ids"].remove(params["section_id"])
        elif action == "remove":
            key = params["id"]
            rows[:] = [row for row in rows if row["id"] != key]
        else:
            key = params["section_id"]
            cached = self.section_cache.get(key)
            if cached is None:
                return failure("not_found", "error.not_found")
            _, section = cached
            row = {"id": key, "section_id": key, "course": text(section["course_name"])}
            if operation == "favorites.add":
                row.update(code=text(section["course_number"]), teacher=text(section["teacher"]))
            elif operation == "preferences.save":
                row.update(rank=params["rank"], status="Draft")
            rows[:] = [entry for entry in rows if entry["id"] != key]
            rows.append(row)
        self.save_lists()
        return success(receipt(key))

    def selection(self):
        client = SelectionClient(self.session("course_selection"))
        client.bootstrap()
        return client

    def catalog(self, params):
        result = self.registration.catalog(params)
        if result.get("ok") and params.get("cursor") is None and self._meaningful(params):
            self.registration.remember(params)
        return result

    @staticmethod
    def _meaningful(params):
        return bool(params["keyword"].strip() or params.get("category") or params.get("filters")
                    or params["open_only"] or params["hide_conflicts"] or params["min_credits"] is not None
                    or params["max_credits"] is not None or (params.get("sort") or "default") != "default")

    def preview(self, params):
        self.ensure_lists()
        plan_sections = {}
        if params["plan_id"]:
            plan = next((row for row in self.local["plans.list"] if row["id"] == params["plan_id"]), None)
            if plan is None:
                return failure("not_found", "error.not_found")
            plan_sections = {key: self.plan_sections[key] for key in plan["section_ids"] if key in self.plan_sections}
        layers = {}
        if params.get("include_candidates") and self.automation is not None:
            scope = self.registration.scope()
            if scope:
                watch = [entry["key"] for entry in self.automation.store.list(*scope, "watch")]
                queue = self.automation.store.get(*scope, "rush", self.automation.QUEUE) or {}
                layers = {"Watching": watch, "Queued": [item["class_id"] for item in queue.get("candidates", [])]}
        return self.registration.preview(params, plan_sections, layers)

    def _executor(self, client):
        return self.registration.executor(client, "scheduled")

    def report_selection(self, event):
        phase = event.get("phase")
        if phase == "watch_scan_result":
            self._scan_record(event)
        elif phase in ("scheduler_restarted", "watch_paused", "watch_blocked"):
            self.activity_log.append({"feature_id": "watch", "operation": "status", "account_key": self.account_key(),
                                      "target_label": event.get("key") or "Vacancy watch scheduler",
                                      "started": self.registration.clock(), "finished": self.registration.clock(),
                                      "status": "Needs review", "message": event.get("message") or phase})
        self.registration.activity.event(event)

    def withdraw(self, params):
        return self.registration.withdraw(params)
