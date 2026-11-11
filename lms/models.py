#
#
#
#
#
#
#
from __future__ import annotations

from enum import Enum
from typing import Any, List, TypedDict, Optional, Union

from typing_extensions import NotRequired

LMSReplayCode = Union[str, int]


class LMSDepartment(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    id: Optional[int]
    #
    name: Optional[str]
    #
    code: Optional[str]


class LMSUserInfo(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    id: Optional[int]
    #
    name: Optional[str]
    #
    userNo: Optional[str]
    #
    orgId: Optional[int]
    #
    mobile: Optional[str]
    #
    orgName: Optional[str]
    #
    orgCode: Optional[str]
    #
    role: Optional[str]
    #
    hasAiAbility: Optional[bool]
    #
    dept: Optional[LMSDepartment]


class LMSAcademicYear(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    id: int
    code: str
    name: str
    sort: Optional[int]


class LMSSemester(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    id: int
    code: str
    name: Optional[str]
    real_name: Optional[str]
    sort: Optional[int]


class LMSGrade(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    id: int
    #
    name: str


class LMSInstructor(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    id: int
    name: str
    avatar_big_url: Optional[str]


class LMSCourseAttributes(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    published: bool
    student_count: int
    teaching_class_name: Optional[str]


class LMSCourseSummary(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    id: int
    #
    name: str
    #
    course_code: str
    #
    subject_code: Optional[str]
    #
    course_type: int
    #
    credit: Optional[str]
    #
    compulsory: Optional[bool]
    #
    grade: Optional[LMSGrade]
    #
    klass: Optional[str]
    #
    is_mute: bool
    #
    start_date: Optional[str]
    #
    end_date: Optional[str]
    #
    org_id: Optional[int]
    #
    study_completeness: Any
    #
    academic_year: LMSAcademicYear
    #
    semester: LMSSemester
    #
    department: LMSDepartment
    #
    instructors: list[LMSInstructor]
    #
    course_attributes: LMSCourseAttributes


class LMSCourseDetail(LMSCourseSummary):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    display_name: str
    #
    cover: Optional[str]
    #
    public_scope: str
    #
    modules: list[dict[str, Any]]
    #
    allow_update_basic_info: Optional[bool]
    #
    allow_admin_update_basic_info: Optional[bool]
    #
    allowed_to_invite_assistant: Optional[bool]
    #
    allowed_to_invite_student: Optional[bool]
    #
    allowed_to_join_course: Optional[bool]
    #
    has_ai_ability: Optional[bool]
    #
    created_user: dict[str, Any]
    #
    updated_user: dict[str, Any]
    #
    credit_state: dict[str, Any]
    #
    classroom_schedule: Optional[Any]
    #
    course_outline: dict[str, Any]


class LMSUpload(TypedDict):
    #
    id: int
    #
    name: str
    #
    key: str
    #
    type: str
    #
    source: Optional[str]
    #
    status: Optional[str]
    #
    size: int
    #
    link: Optional[str]
    #
    reference_id: Optional[int]
    #
    created_by_id: Optional[int]
    owner_id: int
    #
    allow_download: bool
    #
    origin_allow_download: Optional[bool]
    #
    allow_aliyun_office_view: bool
    #
    allow_private_wps_office_view: bool
    #
    enable_set_h5_courseware_completion: bool
    #
    video_src_type: Optional[str]
    #
    videos: list[dict[str, Any]]
    #
    audio: list[dict[str, Any]]
    #
    thumbnail: Optional[str]
    #
    scorm: Any
    #
    is_cc_video: bool
    #
    third_part_referrer_id: Any
    #
    deleted: bool
    #
    referenced_at: Optional[str]
    #
    created_at: Optional[str]
    #
    updated_at: Optional[str]
    #
    download_url: str
    #
    preview_url: str


class ActivityType(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    HOMEWORK = "homework"
    '\u4f5c\u4e1a\u6d3b\u52a8'
    MATERIAL = "material"
    '\u8d44\u6599/\u6559\u6750\u6d3b\u52a8'
    LESSON = "lesson"
    '\u5f55\u64ad\u8bfe\u7a0b\u6d3b\u52a8'
    LECTURE_LIVE = "lecture_live"
    '\u76f4\u64ad\u8bfe\u7a0b\u6d3b\u52a8'
    UNKNOWN = "unknown"
    '\u672a\u77e5\u7c7b\u578b'


class LMSActivityBrief(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    id: Optional[int]
    course_id: Optional[int]
    type: Optional[str]
    title: Optional[str]
    module_id: Optional[int]
    start_time: Optional[str]
    end_time: Optional[str]
    submit_by_group: Optional[bool]
    published: Optional[bool]
    created_at: Optional[str]
    updated_at: Optional[str]


class LMSActivity(TypedDict, total=False):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    #
    id: int
    #
    course_id: int
    #
    type: str
    #
    title: str
    #
    module_id: Optional[int]
    #
    start_time: Optional[str]
    #
    end_time: Optional[str]
    #
    published: bool
    #
    created_at: Optional[str]
    #
    updated_at: Optional[str]
    #
    uploads: List["LMSUpload"]

    #
    #
    submit_by_group: NotRequired[bool]
    #
    group_set_id: NotRequired[Optional[int]]
    #
    group_set_name: NotRequired[Optional[str]]
    #
    user_submit_count: NotRequired[Optional[int]]
    #
    description: NotRequired[Optional[str]]
    #
    average_score: NotRequired[Optional[float]]
    #
    has_score_count: NotRequired[Optional[int]]
    #
    highest_score: NotRequired[Optional[float]]
    #
    lowest_score: NotRequired[Optional[float]]
    #
    submission_list: NotRequired["LMSSubmissionListResponse"]

    #
    #
    lesson_start: NotRequired[Optional[str]]
    #
    lesson_end: NotRequired[Optional[str]]

    #
    #
    #
    #
    replay_code: NotRequired[Optional[LMSReplayCode]]
    #
    replay_videos: NotRequired[List["LMSReplayVideo"]]
    #
    replay_download_urls: NotRequired[List[str]]
    #
    replay_video_count: NotRequired[int]

    #
    #
    #
    live_room: NotRequired[Optional[Any]]
    #
    external_live_id: NotRequired[Optional[str]]
    #
    external_live_start_time: NotRequired[Optional[str]]
    #
    external_live_end_time: NotRequired[Optional[str]]
    #
    external_live_name: NotRequired[Optional[str]]
    #
    view_live: NotRequired[Optional[bool]]
    #
    view_record: NotRequired[Optional[bool]]


class LMSSubmissionItem(TypedDict, total=False):
    id: int
    activity_id: int
    student_id: int
    group_id: int
    can_retract: bool
    comment: str
    created_at: Optional[str]
    created_by: dict[str, Any]
    instructor_comment: str
    is_latest_version: bool
    is_resubmitted: bool
    is_redo: bool
    mode: str
    rubric_id: Optional[int]
    rubric_score: list[Any]
    score: Union[float, int, None]
    score_at: Optional[str]
    status: str
    submitted_at: Optional[str]
    submit_by_instructor: bool
    submission_correct: dict[str, Any]
    updated_at: Optional[str]
    content: str
    uploads: list[LMSUpload]


class LMSSubmissionListResponse(TypedDict, total=False):
    list: List[LMSSubmissionItem]
    uploads: List[LMSUpload]


class LMSReplayError(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    code: int
    message: str
    status: str
    details: dict[str, Any]


class LMSReplayScheduleResponse(TypedDict, total=False):
    code: str
    error: LMSReplayError
    schedule: dict[str, Any]


class LMSReplayVideosResponse(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    lesson_videos: list["LMSReplayVideo"]
    error: Optional[LMSReplayError]


class LMSReplayVideo(TypedDict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    id: int
    #
    label: str
    #
    mute: bool
    #
    #
    is_best_audio: bool
    #
    play_type: str
    #
    download_url: str
    #
    play_url: str
    #
    file_key: str
    #
    size: int
