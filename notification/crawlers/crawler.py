#
import platform
import random
import re
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from http.cookiejar import Cookie, CookieJar
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import requests
try:
    from fake_useragent import UserAgent
except ImportError:  # keep source-registry tooling usable in a minimal environment
    UserAgent = None
from lxml import etree

from notification.notification import Notification


@dataclass(frozen=True)
class WebsiteChallenge:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    challenge_id: str
    answer: Optional[int]
    requires_hash: bool


def _extract_website_challenge(html: str) -> Optional[WebsiteChallenge]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if not html:
        return None

    try:
        root = etree.HTML(html)
    except Exception:
        return None

    if root is None:
        return None

    challenge_id_pattern = re.compile(
        r"\b(?:var|let|const)?\s*challengeId\s*=\s*(['\"])(?P<id>[^'\"]+)\1",
        re.MULTILINE,
    )
    answer_pattern = re.compile(
        r"\b(?:var|let|const)?\s*answer\s*=\s*(?P<answer>-?\d+)\b",
        re.MULTILINE,
    )
    operand_patterns = {
        name: re.compile(
            rf"\b(?:var|let|const)?\s*{name}\s*=\s*(?P<value>-?\d+)\b",
            re.MULTILINE,
        )
        for name in ("a", "b")
    }
    operator_pattern = re.compile(
        r"\b(?:var|let|const)?\s*operator\s*=\s*(['\"])(?P<operator>[+\-*])\1",
        re.MULTILINE,
    )

    script_texts = [
        script_text
        for script_text in root.xpath("//script/text()")
        if script_text
    ]
    for script_text in script_texts:
        challenge_id_match = challenge_id_pattern.search(script_text)
        if challenge_id_match is None:
            continue

        challenge_id = challenge_id_match.group("id")
        operand_matches = {
            name: pattern.search(script_text)
            for name, pattern in operand_patterns.items()
        }
        operator_match = operator_pattern.search(script_text)
        if (
            operand_matches["a"] is not None
            and operand_matches["b"] is not None
            and operator_match is not None
        ):
            a = int(operand_matches["a"].group("value"))
            b = int(operand_matches["b"].group("value"))
            operator = operator_match.group("operator")

            #
            #
            if operator == "+":
                answer = a + b
            elif operator == "-":
                answer = a - b
            else:
                answer = a * b

            return WebsiteChallenge(
                challenge_id=challenge_id,
                answer=answer,
                requires_hash=True,
            )

        #
        #
        for candidate_script in script_texts:
            answer_match = answer_pattern.search(candidate_script)
            if answer_match is not None:
                return WebsiteChallenge(
                    challenge_id=challenge_id,
                    answer=int(answer_match.group("answer")),
                    requires_hash=False,
                )

        return WebsiteChallenge(
            challenge_id=challenge_id,
            answer=None,
            requires_hash=False,
        )

    return None


def extract_challenge_id_from_html(html: str) -> Tuple[Optional[str], Optional[int]]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    challenge = _extract_website_challenge(html)
    if challenge is None:
        return None, None
    return challenge.challenge_id, challenge.answer


def javascript_simple_hash(value: str) -> int:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    hash_value = 0

    #
    #
    utf16 = value.encode("utf-16-le")
    for index in range(0, len(utf16), 2):
        code_unit = utf16[index] | (utf16[index + 1] << 8)

        #
        #
        hash_value = (hash_value * 31 + code_unit) & 0xFFFFFFFF

    if hash_value & 0x80000000:
        hash_value -= 0x100000000

    return abs(hash_value)


def _build_legacy_browser_info(user_agent: str) -> dict[str, object]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return {
        "cookieEnabled": True,
        "deviceMemory": random.choice([4, 8, 16, 32]),
        "hardwareConcurrency": random.choice([4, 8, 16]),
        "language": "zh-CN",
        "platform": get_system_platform(),
        "timezone": "Asia/Shanghai",
        "userAgent": user_agent,
    }


def _build_dynamic_browser_info(user_agent: str) -> dict[str, object]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return {
        "userAgent": user_agent,
        "language": "zh-CN",
        "platform": get_system_platform(),
        "screen": {
            "width": 1920,
            "height": 1080,
            "colorDepth": 24,
        },
        #
        "timezoneOffset": -480,
        "hasTouchEvents": False,
    }


def generate_user_agent() -> str:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    os_name = platform.system()
    if UserAgent is None:
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
        )
    if not os_name:
        #
        return UserAgent(os=["Windows"]).random
    elif os_name == 'Darwin':
        os_name = "Mac OS X"

    return UserAgent(os=[os_name], browsers=['Chrome', 'Firefox', 'Edge']).random


def make_cookie(name: str, value: str, domain: str, path: str = "/") -> Cookie:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return Cookie(
        version=0,
        name=name,
        value=value,
        port=None,
        port_specified=False,
        domain=domain,
        domain_specified=True,
        domain_initial_dot=domain.startswith("."),
        path=path,
        path_specified=True,
        secure=False,
        expires=None,
        discard=True,
        comment=None,
        comment_url=None,
        rest={},
        rfc2109=False,
    )


def set_cookie(cookie_jar: CookieJar, name: str, value: str, domain: str, path: str = "/") -> None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    cookie_jar.set_cookie(make_cookie(name, value, domain, path))


def get_cookie_value(cookie_jar: CookieJar, name: str, domain: Optional[str] = None) -> Optional[str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    for cookie in cookie_jar:
        if cookie.name == name and (domain is None or cookie.domain == domain):
            return cookie.value
    return None


def get_system_platform():
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    os_name = platform.system()
    if os_name == "Windows":
        os_name = "Win32"
    elif os_name == "Darwin":
        os_name = "MacIntel"
    elif os_name == "Linux":
        os_name = "Linux x86_64"
    else:
        os_name = "Win32"
    return os_name


def get_session() -> requests.Session:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    session = requests.Session()
    session.headers.update({
        "User-Agent": generate_user_agent()
    })
    return session


def load_client_id() -> dict:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    try:
        from app.utils.cache import cacheManager
        data = cacheManager.read_expire_json("client_id.json", expire_day=1)
        return data or {}
    except (ImportError, OSError, ValueError, TypeError):
        # Crawler unit tests and command-line smoke checks do not need the GUI
        # cache layer.  The challenge still works; only cookie reuse is skipped.
        return {}


#
client_id_dictionary = load_client_id()
_client_id_lock = threading.RLock()


def get_client_id(website_url: str, diction: Optional[dict] = None) -> Optional[str]:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if diction is None:
        diction = client_id_dictionary
    data = diction.get(website_url)
    if data is not None:
        if time.time() - data.get("expire_time", 0) < 86400:
            return data.get("client_id")
    return None


def set_client_id(website_url: str, client_id: str, diction: Optional[dict] = None):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if diction is None:
        diction = client_id_dictionary
    with _client_id_lock:
        diction[website_url] = {
            "client_id": client_id,
            "expire_time": time.time()
        }
        write_client_id(diction)


def write_client_id(client_id_dict: dict):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    with _client_id_lock:
        try:
            from app.utils.cache import cacheManager
            cacheManager.write_expire_json("client_id.json", client_id_dict, allow_overwrite=True)
        except (ImportError, OSError, ValueError, TypeError):
            pass


def pass_challenge_for_website(website_url: str, challenge_url: str) -> requests.Session:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    session = get_session()
    website_domain = urlparse(website_url).hostname
    if website_domain is None:
        raise ValueError('\u7f51\u7ad9\u5730\u5740\u65e0\u6548\uff0c\u65e0\u6cd5\u8bbe\u7f6e\u9a8c\u8bc1 cookie\u3002')
    #
    cached_client_id = get_client_id(website_url)
    if cached_client_id is not None:
        set_cookie(session.cookies, "client_id", cached_client_id, website_domain)

    response = session.get(website_url)
    challenge = _extract_website_challenge(response.text)
    if challenge is None:
        return session
    if challenge.answer is None:
        raise ValueError('\u7f51\u7ad9\u8fd4\u56de\u4e86\u65e0\u6cd5\u8bc6\u522b\u7684\u4eba\u673a\u9a8c\u8bc1\uff0c\u8bf7\u66f4\u65b0\u8f6f\u4ef6\u540e\u518d\u5c1d\u8bd5\u3002')

    user_agent = session.headers["User-Agent"]
    request_data: dict[str, object] = {
        "answer": challenge.answer,
        "challenge_id": challenge.challenge_id,
    }
    if challenge.requires_hash:
        request_data["browser_info"] = _build_dynamic_browser_info(user_agent)
        hash_input = f"{challenge.challenge_id}{challenge.answer}{user_agent[:10]}"
        request_data["hash"] = javascript_simple_hash(hash_input)
    else:
        request_data["browser_info"] = _build_legacy_browser_info(user_agent)

    response = session.post(
        challenge_url,
        headers={"Referer": website_url},
        json=request_data,
    )
    if response.status_code != 200:
        raise ValueError('\u65e0\u6cd5\u901a\u8fc7\u6559\u52a1\u5904\u7f51\u7ad9\u7684\u4eba\u673a\u9a8c\u8bc1\uff0c\u8bf7\u7a0d\u540e\u518d\u5c1d\u8bd5\u3002\u5982\u679c\u95ee\u9898\u4e00\u76f4\u5b58\u5728\uff0c\u8bf7\u8054\u7cfb\u5f00\u53d1\u8005\u3002')

    try:
        response_data = response.json()
    except ValueError:
        response_data = None

    client_id: Optional[str] = None
    if isinstance(response_data, dict):
        if response_data.get("success") is False:
            raise ValueError('\u7f51\u7ad9\u62d2\u7edd\u4e86\u4eba\u673a\u9a8c\u8bc1\uff0c\u8bf7\u7a0d\u540e\u518d\u5c1d\u8bd5\u3002')
        response_client_id = response_data.get("client_id")
        if response_client_id is not None:
            client_id = str(response_client_id)

    if client_id is None:
        #
        #
        client_id = get_cookie_value(response.cookies, "client_id")

    if client_id is None:
        raise ValueError('\u65e0\u6cd5\u901a\u8fc7\u6559\u52a1\u5904\u7f51\u7ad9\u7684\u4eba\u673a\u9a8c\u8bc1\uff0c\u8bf7\u7a0d\u540e\u518d\u5c1d\u8bd5\u3002\u5982\u679c\u95ee\u9898\u4e00\u76f4\u5b58\u5728\uff0c\u8bf7\u8054\u7cfb\u5f00\u53d1\u8005\u3002')

    set_cookie(session.cookies, "client_id", client_id, website_domain)
    set_client_id(website_url, client_id)

    return session


class Crawler(ABC):
    def __init__(self, pages=1):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.pages = pages

    @abstractmethod
    def get_notifications(self, clear_repeat=True) -> List[Notification]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
