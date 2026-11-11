import datetime
import json
import os

from packaging.version import parse
from qfluentwidgets import QConfig, qconfig, OptionsConfigItem, OptionsValidator, ConfigSerializer, Theme, \
    EnumSerializer, ConfigValidator, ConfigItem
from enum import Enum

from auth.util import old_fp_visitor_id, generate_user_agent
from .migrate_data import DATA_DIRECTORY


class BooleanSerializer(ConfigSerializer):
    def serialize(self, value):
        return value

    def deserialize(self, value):
        return bool(value)


class TimeValidator(ConfigValidator):
    def __init__(self, default=datetime.time(hour=18, minute=0)):
        super().__init__()
        self.default = default

    def validate(self, value):
        return isinstance(value, datetime.time)

    def correct(self, value):
        return value if self.validate(value) else self.default


class TimeSerializer(ConfigSerializer):
    def serialize(self, value):
        return value.strftime("%H:%M")

    def deserialize(self, value):
        try:
            hour, minute = map(int, value.split(":"))
            return datetime.time(hour=hour, minute=minute)
        except ValueError:
            return datetime.time(hour=18, minute=0)


class DateTimeValidator(ConfigValidator):
    def __init__(self, default=datetime.datetime(1970, 1, 1)):
        super().__init__()
        self.default = default

    def validate(self, value):
        return isinstance(value, datetime.datetime)

    def correct(self, value):
        return value if self.validate(value) else self.default


class DateTimeSerializer(ConfigSerializer):
    def serialize(self, value):
        return value.strftime("%Y-%m-%d %H:%M:%S")

    def deserialize(self, value):
        try:
            return datetime.datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return datetime.datetime(1970, 1, 1)


class CardValidator(ConfigValidator):
    def validate(self, value):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)

    def correct(self, value):
        if not self.validate(value):
            return []
        return value


class CardSerializer(ConfigSerializer):
    def serialize(self, value):
        if isinstance(value, list):
            return json.dumps(value)
        return ""

    def deserialize(self, value):
        if isinstance(value, str):
            return json.loads(value)
        return []


class VisitorIdValidator(ConfigValidator):
    def validate(self, value):
        return isinstance(value, str) and (len(value) == 32 or len(value) == 16) and all(c in "0123456789abcdef" for c in value)

    def correct(self, value):
        if not self.validate(value):
            return old_fp_visitor_id()
        return value


class VisitorIdSerializer(ConfigSerializer):
    def serialize(self, value):
        return value

    def deserialize(self, value):
        if isinstance(value, str):
            return value
        return old_fp_visitor_id()


class UserAgentValidator(ConfigValidator):
    def validate(self, value):
        return isinstance(value, str)

    def correct(self, value):
        if not self.validate(value):
            return generate_user_agent()
        return value


class UserAgentSerializer(ConfigSerializer):
    def serialize(self, value):
        return value

    def deserialize(self, value):
        if isinstance(value, str):
            return value
        return generate_user_agent()


class StringValidator(ConfigValidator):
    def validate(self, value):
        return isinstance(value, str)

    def correct(self, value):
        if value is None:
            return ""
        return str(value)


class StringSerializer(ConfigSerializer):
    def serialize(self, value):
        if value is None:
            return ""
        return str(value)

    def deserialize(self, value):
        if value is None:
            return ""
        return str(value)


class IntValidator(ConfigValidator):
    def __init__(self, default: int = 0, minimum: int | None = None, maximum: int | None = None):
        super().__init__()
        self.default = default
        self.minimum = minimum
        self.maximum = maximum

    def validate(self, value):
        if not isinstance(value, int):
            return False
        if self.minimum is not None and value < self.minimum:
            return False
        if self.maximum is not None and value > self.maximum:
            return False
        return True

    def correct(self, value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            return self.default

        if self.minimum is not None:
            value = max(self.minimum, value)
        if self.maximum is not None:
            value = min(self.maximum, value)
        return value


class IntSerializer(ConfigSerializer):
    def serialize(self, value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    def deserialize(self, value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0


class StrListValidator(ConfigValidator):
    def validate(self, value):
        return isinstance(value, list) and all(isinstance(v, str) for v in value)

    def correct(self, value):
        if isinstance(value, list):
            return [str(v) for v in value]
        return []


class StrListSerializer(ConfigSerializer):
    """Serialize list[str] as JSON string for compatibility with existing config style."""

    def serialize(self, value):
        if isinstance(value, list):
            return json.dumps([str(v) for v in value], ensure_ascii=False)
        return "[]"

    def deserialize(self, value):
        if isinstance(value, list):
            #
            return [str(v) for v in value]
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [str(v) for v in parsed]
            except json.JSONDecodeError:
                return []
        return []


class NetworkAccessPolicy(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    #
    AUTO = 0
    #
    WEBVPN = 1
    #
    DIRECT = 2


class SessionKeepAliveInterval(Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    MINUTES_5 = 5
    MINUTES_10 = 10
    MINUTES_15 = 15
    MINUTES_30 = 30


class TraySetting(Enum):
    #
    UNKNOWN = 0
    #
    QUIT = 1
    #
    MINIMIZE = 2


class Config(QConfig):
    NetworkAccessPolicy = NetworkAccessPolicy
    SessionKeepAliveInterval = SessionKeepAliveInterval

    hasReadLoginTip = OptionsConfigItem("one_time_notice", "read_login_tip", False,
                                        OptionsValidator([True, False]), BooleanSerializer())
    hasReadCloudflareTip = OptionsConfigItem("one_time_notice", "read_cloudflare_tip", False,
                                             OptionsValidator([True, False]), BooleanSerializer())
    campusAccessPolicy = OptionsConfigItem("Settings", "campus_access_policy",
                                           NetworkAccessPolicy.AUTO,
                                           OptionsValidator([NetworkAccessPolicy.AUTO,
                                                             NetworkAccessPolicy.WEBVPN,
                                                             NetworkAccessPolicy.DIRECT]),
                                           EnumSerializer(NetworkAccessPolicy))
    checkUpdateAtStartTime = OptionsConfigItem("Settings", "check_update_at_start_time",
                                               True, OptionsValidator([True, False]), BooleanSerializer())
    prereleaseEnable = OptionsConfigItem("Settings", "prerelease_enable",
                                         False, OptionsValidator([True, False]), BooleanSerializer())
    ignoreLateCourse = OptionsConfigItem("Settings", "ignore_late_course",
                                         True, OptionsValidator([True, False]), BooleanSerializer())
    #
    useScoreReport = OptionsConfigItem("Settings", "use_score_report",
                                       False, OptionsValidator([True, False]), BooleanSerializer())
    #
    lmsCacheEnable = OptionsConfigItem("Settings", "lms_cache_enable",
                                       True, OptionsValidator([True, False]), BooleanSerializer())
    venueCacheEnable = OptionsConfigItem("Settings", "venue_cache_enable",
                                         True, OptionsValidator([True, False]), BooleanSerializer())
    lmsBatchDownloadConcurrency = OptionsConfigItem("Settings", "lms_batch_concurrency",
                                                    4, OptionsValidator([1, 2, 3, 4, 5, 6]),
                                                    None)
    autoRetryAttendance = OptionsConfigItem("Settings", "auto_retry_attendance",
                                            True, OptionsValidator([True, False]), BooleanSerializer())
    traySetting = OptionsConfigItem("Settings", "tray_setting",
                                    TraySetting.UNKNOWN,
                                    OptionsValidator([TraySetting.UNKNOWN, TraySetting.QUIT, TraySetting.MINIMIZE]),
                                    EnumSerializer(TraySetting))
    noticeAutoSearch = OptionsConfigItem("Settings", "notice_auto_search",
                          False, OptionsValidator([True, False]), BooleanSerializer())
    noticeSearchTime = OptionsConfigItem("Settings", "notice_search_time",
                                         datetime.time(hour=18, minute=0), TimeValidator(), TimeSerializer())
    #
    scoreAutoSearch = OptionsConfigItem("Settings", "score_auto_search",
                                        False, OptionsValidator([True, False]), BooleanSerializer())
    #
    scoreSearchTime = OptionsConfigItem("Settings", "score_search_time",
                                        datetime.time(hour=8, minute=0), TimeValidator(), TimeSerializer())
    #
    lastScoreSearchTime = OptionsConfigItem("Settings", "last_score_search_time",
                                            datetime.datetime(1970, 1, 1), DateTimeValidator(),
                                            DateTimeSerializer())

    #
    scoreHookEnable = OptionsConfigItem(
        "Settings", "score_hook_enable",
        False, OptionsValidator([True, False]), BooleanSerializer()
    )
    scoreHookProgram = ConfigItem(
        "Settings", "score_hook_program",
        "", StringValidator(), StringSerializer()
    )
    #
    scoreHookArgs = ConfigItem(
        "Settings", "score_hook_args",
        ["--payload", "${payload}"], StrListValidator(), StrListSerializer()
    )
    #
    scoreHookTimeoutSec = ConfigItem(
        "Settings", "score_hook_timeout_sec",
        15, IntValidator(default=15, minimum=1, maximum=600), IntSerializer()
    )
    #
    scoreHookCooldownNewSec = ConfigItem(
        "Settings", "score_hook_cooldown_new_sec",
        300, IntValidator(default=300, minimum=0, maximum=86400), IntSerializer()
    )
    #
    scoreHookCooldownForceSec = ConfigItem(
        "Settings", "score_hook_cooldown_force_sec",
        3, IntValidator(default=3, minimum=0, maximum=3600), IntSerializer()
    )
    #
    scoreHookIncludeFullScores = OptionsConfigItem(
        "Settings", "score_hook_include_full_scores",
        False, OptionsValidator([True, False]), BooleanSerializer()
    )
    #
    scoreHookKeepPayloadFiles = OptionsConfigItem(
        "Settings", "score_hook_keep_payload_files",
        False, OptionsValidator([True, False]), BooleanSerializer()
    )

    autoStart = OptionsConfigItem("Settings", "auto_start",
                                  False, OptionsValidator([True, False]), BooleanSerializer())
    #
    lastSearchTime = OptionsConfigItem("Settings", "last_search_time",
                                         datetime.datetime(1970, 1, 1), DateTimeValidator(),
                                         DateTimeSerializer())
    showAvatarOnSideBar = OptionsConfigItem("Settings", "show_avatar_on_sidebar",
                                    True, OptionsValidator([True, False]), BooleanSerializer())
    cardLayout = ConfigItem("Settings", "card_layout", [], CardValidator(), CardSerializer())
    #
    sidebarPinnedFeatures = ConfigItem(
        "Settings", "sidebar_pinned_features",
        ["schedule", "attendance", "score", "lms"], StrListValidator(), StrListSerializer()
    )
    useKeyring = OptionsConfigItem("Settings", "use_keyring", True, OptionsValidator([True, False]),
                                   BooleanSerializer())
    keepSessionOnExit = OptionsConfigItem("Settings", "keep_session_on_exit", True,
                                          OptionsValidator([True, False]), BooleanSerializer())
    sessionKeepAliveEnabled = OptionsConfigItem("Settings", "session_keep_alive_enabled", True,
                                               OptionsValidator([True, False]), BooleanSerializer())
    sessionKeepAliveInterval = OptionsConfigItem("Settings", "session_keep_alive_interval",
                                                SessionKeepAliveInterval.MINUTES_10,
                                                OptionsValidator([SessionKeepAliveInterval.MINUTES_5,
                                                                  SessionKeepAliveInterval.MINUTES_10,
                                                                  SessionKeepAliveInterval.MINUTES_15,
                                                                  SessionKeepAliveInterval.MINUTES_30]),
                                                EnumSerializer(SessionKeepAliveInterval))
    enableQRCodeLogin = OptionsConfigItem("Settings", "enable_qrcode_login", False,
                                          OptionsValidator([True, False]), BooleanSerializer())
    #
    loginId = ConfigItem("Settings", "login_id", old_fp_visitor_id(), VisitorIdValidator(), VisitorIdSerializer())
    #
    userAgent = ConfigItem("Settings", "user_agent", generate_user_agent(), UserAgentValidator(), UserAgentSerializer())

    def __init__(self):
        super().__init__()

        try:
            with open("./assets/version.txt", "r", encoding="utf-8") as f:
                self.version = parse(f.read().strip())
        except (FileNotFoundError, ValueError):
            #
            self.version = parse("99.99.99")


DEFAULT_CONFIG_PATH = os.path.join(DATA_DIRECTORY, "config.json")


cfg = Config()
cfg.themeMode.value = Theme.AUTO
cfg.themeColor.value = "#ff1d5f4e"
qconfig.load(DEFAULT_CONFIG_PATH, cfg)
