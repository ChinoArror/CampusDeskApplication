"""Register the campus session adapters for either desktop shell."""

from .attendance_session import AttendanceSession
from .campus_card_session import CampusCardSession
from .course_selection_session import CourseSelectionSession
from .fitness_session import FitnessSession
from .gmis_session import GMISSession
from .gste_session import GSTESession
from .hello_session import HelloSession
from .js_session import JsSession
from .jwapp_session import JwappSession
from .jwxt_session import JWXTSession
from .library_session import LibrarySession
from .lms_session import LMSSession
from .qms_session import QMSSession
from .venue_session import VenueSession
from ..utils.session_manager import SessionManager


def registerSession():
    for key, adapter in (
        ("jwxt", JWXTSession), ("attendance", AttendanceSession), ("js", JsSession),
        ("jwapp", JwappSession), ("gmis", GMISSession), ("gste", GSTESession),
        ("qms", QMSSession), ("course_selection", CourseSelectionSession),
        ("lms", LMSSession), ("venue", VenueSession), ("campus_card", CampusCardSession),
        ("library", LibrarySession), ("hello", HelloSession), ("fitness", FitnessSession),
    ):
        SessionManager.global_register(adapter, key)
