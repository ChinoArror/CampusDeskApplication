# Source guide

Use the relative paths in this folder. No private captures or original account artifacts are needed.

| Area | Current integration | Reference and reuse targets |
|---|---|---|
| UI shell, appearance, navigation | `english_ui/desktop_ui/window.py`, `chrome.py`, `shell_pages.py`, `theme.py`, `icons.py` | `app/HomeInterface.py`, `app/ToolBoxInterface.py`, `app/components/feature_navigation.py`, `app/SettingInterface.py` |
| Provider contract and schema | `english_ui/desktop_ui/gateway.py`, `contract.json`, `pages.json`, `wire_response.py`, `wire_fields.en.json`, `english_ui/live_pages.py` | `english_ui/desktop_ui/fixtures.py` and synthetic JSON fixtures. Treat route examples as documentation; fixture calls never use them. |
| Registration | `english_ui/live.py`, `english_ui/automation.py`, `english_ui/desktop_ui/views.py` | `app/CourseSelectionInterface.py`, `app/selection/client.py`, `executor.py`, `scheduler.py`, `rules.py`, `meetings.py`, `store.py`, `power.py`, `app/sessions/course_selection_session.py` |
| Timetable, exams and attendance | `english_ui/live.py`, `english_ui/live_pages.py` | `app/ScheduleInterface.py`, `app/AttendanceInterface.py`, `app/sub_interfaces/ExportCalendarDialog.py`, `schedule/schedule_service.py`, `jwxt/schedule.py`, `gmis/schedule.py`, `attendance/attendance.py` |
| Grades, course directory and rooms | `english_ui/live.py` | `app/ScoreInterface.py`, `app/SchoolCourseInterface.py`, `app/sub_interfaces/EmptyRoomInterface.py`, `jwxt/score.py`, `gmis/score.py`, `jwxt/school_course.py`, `jwxt/empty_room.py`, `app/threads/CFEmptyRoomThread.py` |
| Learning | `english_ui/live.py` | `lms/lms.py`, `lms/models.py`, `app/LMSInterface.py`, `app/sub_interfaces/lms/`, `app/threads/LMSFileDownloadThread.py`, `app/threads/LMSBatchDownloadThread.py` |
| Evaluations, profile and calendar | `english_ui/live.py` | `qms/judge.py`, `app/sub_interfaces/AutoJudgeInterface.py`, `hello/profile.py`, `app/ProfileInterface.py`, `jwxt/calendar.py`, `app/SchoolCalendarInterface.py` |
| Card, venues, library and fitness | `english_ui/live.py` | `card/campus_card.py`, `app/CampusCardInterface.py`, `app/venues/venue.py`, `app/threads/VenueThread.py`, `app/VenueInterface.py`, `library/seats.py`, `app/LibraryInterface.py`, `fitness/score.py`, `app/FitnessInterface.py` |
| Notices and links | `english_ui/live.py` | `notification/source.py`, `notification/notification_manager.py`, `app/sub_interfaces/NoticeInterface.py`, `app/sub_interfaces/NoticeSettingInterface.py`, `app/sub_interfaces/WebVPNConvertInterface.py`, `auth/util.py` |
| Authentication and settings | `english_ui/prompts.py`, `english_ui/run_live.py`, `english_ui/live.py` | `app/utils/account.py`, `app/utils/interactive_login.py`, `app/utils/qt_qrcode_login.py`, `app/utils/session_manager.py`, `app/utils/session_persistence.py`, `app/utils/config.py`, `app/sessions/registry.py` |
| Offline verification | `run.py`, `check.py`, `handoff_guard.py`, `english_ui/tests/`, `test/app/` | Use contract-shaped mocks and a temporary profile. Keep production wire adapters and offline providers distinct. |

The copied legacy UI files describe former workflows. Keep the current English presentation. Legacy comments and docstrings in native text were removed or neutralized, while protocol string values remain executable through Unicode escapes. The user-owned original installation, application data and captures stay outside this folder. The Campus Card mobile-client authorization constant is supplied by the owner at runtime, never copied into the handoff.
