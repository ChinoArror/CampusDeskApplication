from __future__ import annotations

import threading
import time
import enum
from urllib.parse import urlparse
from abc import ABCMeta, abstractmethod
from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from http.cookiejar import CookieJar
from typing import TYPE_CHECKING, cast

import requests
import requests.structures

from auth import NewLogin, QRCodeLoginMixin, ServerError, is_safety_verify_page
from .session_backend import AccessMode, SessionBackend

if TYPE_CHECKING:
    from app.utils.account import Account
    from app.utils.mfa import MFAProvider
    from app.utils.qrcode_login import QRCodeLoginProvider
    from app.utils.session_manager import SessionManager
    from app.utils.session_persistence import SiteSnapshot


@dataclass(frozen=True)
class LoginContext:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    username: str
    password: str
    account_uuid: str | None
    allow_qrcode_login: bool
    kwargs: Mapping[str, object]


class KeepAliveStatus(enum.Enum):
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    VALID = "valid"
    AUTH_INVALID = "auth_invalid"
    NETWORK_ERROR = "network_error"
    BUSY = "busy"
    ERROR = "error"
    SKIPPED = "skipped"


class CommonLoginSession(metaclass=ABCMeta):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    site_key = ""
    #
    site_name = ""
    #
    default_access_mode = AccessMode.NORMAL
    #
    supports_webvpn = False
    #
    use_webvpn_when_off_campus = True
    #
    user_agent = ""

    def __init__(self, backend: SessionBackend | None = None, site_key: str | None = None,
                 timeout: int = 15 * 60) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.backend = backend or SessionBackend(self.default_access_mode, timeout=timeout)
        self.site_key = site_key or self.site_key or self.__class__.__name__
        #
        self.headers = requests.structures.CaseInsensitiveDict()
        #
        self._timeout = timeout
        #
        self._last_request_time = 0.0
        #
        self._has_login = False
        self._restored_auth_candidate = False
        self._login_context: LoginContext | None = None
        self._login_depth = 0
        self.session_manager: SessionManager | None = None
        #
        self.login_lock = threading.RLock()

    @property
    def access_mode(self) -> AccessMode:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.backend.access_mode

    @property
    def cookies(self) -> CookieJar:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.backend.session.cookies

    @property
    def has_login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self._has_login

    @has_login.setter
    def has_login(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise ValueError("has_login should be bool ")

        self._has_login = value
        if value:
            self.backend.has_login = True

    def login(self, username: str, password: str, preferred_access_mode: AccessMode | None = None,
              allow_qrcode_login: bool = True, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self.login_lock:
            self._remember_login_context(username, password, kwargs, allow_qrcode_login)
            self.choose_backend(preferred=preferred_access_mode, **kwargs)
            self._ensure_webvpn_backend_login(username, password, allow_qrcode_login=allow_qrcode_login, **kwargs)
            self.clear_site_state()
            self._run_login(username, password, allow_qrcode_login=allow_qrcode_login, **kwargs)

    def ensure_login(self, username: str, password: str, force: bool = False,
                     preferred_access_mode: AccessMode | None = None,
                     allow_qrcode_login: bool = True, **kwargs: object) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self.login_lock:
            self._remember_login_context(username, password, kwargs, allow_qrcode_login)
            self.choose_backend(preferred=preferred_access_mode, **kwargs)
            if not force and self.has_login and self.validate_login():
                self.mark_login_validated()
                return False

            self.invalidate_login()
            self._ensure_webvpn_backend_login(username, password, allow_qrcode_login=allow_qrcode_login, **kwargs)
            self._run_login(username, password, allow_qrcode_login=allow_qrcode_login, **kwargs)
            return True

    @abstractmethod
    def _login(self, username: str, password: str, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    def re_login(self, username: str, password: str, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self.login_lock:
            self._remember_login_context(username, password, kwargs, True)
            self.clear_site_state()
            self._run_re_login(username, password, **kwargs)

    @abstractmethod
    def _re_login(self, username: str, password: str, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."

    def request(self, method: str, url: str, **kwargs: object) -> requests.Response:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.reset_timeout()
        self.backend.reset_timeout()

        request_headers = kwargs.pop("headers", None)
        if request_headers is not None and not isinstance(request_headers, Mapping):
            raise TypeError("headers should be a mapping")
        skip_auth_check = kwargs.pop("_skip_auth_check", False) is True
        skip_webvpn_rewrite = kwargs.pop("_skip_webvpn_rewrite", False) is True
        headers = requests.structures.CaseInsensitiveDict()
        #
        headers.update(self.backend.session.headers)
        #
        headers.update(self.headers)
        #
        if self.user_agent:
            headers["User-Agent"] = self.user_agent
        if request_headers is not None:
            for key, value in request_headers.items():
                headers[str(key)] = str(value)

        prepared_url = self.prepare_url_for_access_mode(url, skip_webvpn_rewrite=skip_webvpn_rewrite)
        prepared_headers = self.prepare_headers_for_access_mode(
            headers, skip_webvpn_rewrite=skip_webvpn_rewrite
        )
        response = self.backend.session.request(method, prepared_url, headers=prepared_headers, **kwargs)
        #
        content_type = response.headers.get("Content-Type", "").lower()
        skip_stream_body = (
            kwargs.get("stream") and "html" not in content_type and "text" not in content_type
        )
        if (skip_auth_check or self._login_depth > 0 or skip_stream_body
                or not self.is_auth_failure_response(response)):
            return response

        self.invalidate_login()
        return self._retry_request_after_auth_failure(method, url, request_headers, kwargs)

    def get(self, url: str, **kwargs: object) -> requests.Response:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: object) -> requests.Response:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.request("POST", url, **kwargs)

    def set_backend(self, backend: SessionBackend) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.backend = backend

    def choose_backend(self, *, preferred: AccessMode | None = None, **kwargs: object) -> AccessMode:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.session_manager is None:
            return self.access_mode

        target_mode = self.session_manager.resolve_access_mode_for_site(self, preferred=preferred)

        if target_mode != self.access_mode:
            self.set_backend(self.session_manager.get_backend(target_mode))
            self.clear_site_state()
        return target_mode

    def prepare_url_for_access_mode(self, url: str, *, skip_webvpn_rewrite: bool = False) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if skip_webvpn_rewrite or self.access_mode != AccessMode.WEBVPN:
            return url
        if not self._should_rewrite_to_webvpn(url):
            return url

        from auth import getVPNUrl

        return getVPNUrl(url)

    def prepare_headers_for_access_mode(self, headers: dict[str, str], *,
                                        skip_webvpn_rewrite: bool = False) -> dict[str, str]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if skip_webvpn_rewrite or self.access_mode != AccessMode.WEBVPN:
            return headers

        prepared = dict(headers)
        referer = prepared.get("Referer") or prepared.get("referer")
        if referer is not None and self._should_rewrite_to_webvpn(referer):
            from auth import getVPNUrl

            rewritten = getVPNUrl(referer)
            if "Referer" in prepared:
                prepared["Referer"] = rewritten
            else:
                prepared["referer"] = rewritten
        return prepared

    def clear_site_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._has_login = False
        self._restored_auth_candidate = False
        self.headers.clear()

    def invalidate_login(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.clear_site_state()

    def validate_login(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return False

    def keep_alive(self) -> KeepAliveStatus:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not self.login_lock.acquire(blocking=False):
            return KeepAliveStatus.BUSY

        try:
            if not self.has_login:
                return KeepAliveStatus.SKIPPED
            try:
                if self.validate_login():
                    self.mark_login_validated()
                    return KeepAliveStatus.VALID

                self.invalidate_login()
                return KeepAliveStatus.AUTH_INVALID
            except requests.RequestException:
                return KeepAliveStatus.NETWORK_ERROR
            except Exception:
                from app.utils.log import logger

                logger.exception('\u7ad9\u70b9\u540e\u53f0\u4fdd\u6d3b\u5931\u8d25\uff1a%s', self.site_key)
                return KeepAliveStatus.ERROR
        finally:
            self.login_lock.release()

    def clear_backend_cookies(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.backend.clear_auth_state()
        self.clear_site_state()

    def to_site_snapshot(self) -> SiteSnapshot:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.session_persistence import SiteSnapshot

        return SiteSnapshot(
            site_key=self.site_key,
            access_mode=self.access_mode.value,
            headers={str(key): str(value) for key, value in self.headers.items()},
            saved_at=time.time(),
        )

    def restore_site_snapshot(self, snapshot: SiteSnapshot) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            access_mode = AccessMode(snapshot.access_mode)
        except ValueError:
            return

        if self.session_manager is not None and access_mode != self.access_mode:
            self.set_backend(self.session_manager.get_backend(access_mode))

        self.headers.clear()
        self.headers.update(snapshot.headers)
        self._has_login = True
        self._restored_auth_candidate = True
        self.reset_timeout()

    def mark_login_validated(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._has_login = True
        self._restored_auth_candidate = False
        self.reset_timeout()
        self.backend.mark_login_validated()

    def _ensure_webvpn_backend_login(self, username: str, password: str, *,
                                     allow_qrcode_login: bool = True, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.access_mode != AccessMode.WEBVPN or self.session_manager is None:
            return
        account, mfa_provider = self.get_login_context(kwargs)
        self.session_manager.ensure_webvpn_login(
            username,
            password,
            account=account,
            mfa_provider=mfa_provider,
            is_postgraduate=kwargs.get("is_postgraduate") is True,
            allow_qrcode_login=allow_qrcode_login,
        )

    @staticmethod
    def _should_rewrite_to_webvpn(url: str) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        hostname = parsed.hostname or ""
        if hostname == "webvpn.xjtu.edu.cn":
            return False
        return hostname == "xjtu.edu.cn" or hostname.endswith(".xjtu.edu.cn")

    def get_login_context(self, kwargs: dict[str, object]) -> tuple[Account | None, MFAProvider | None]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.account import Account

        account_value = kwargs.get("account")
        account = account_value if isinstance(account_value, Account) else None
        provider_value = kwargs.get("mfa_provider")
        provider = cast("MFAProvider | None", provider_value)
        if provider is None and account is not None:
            provider = account.session_manager.mfa_provider
        return account, provider

    def get_qrcode_login_provider(self, kwargs: dict[str, object]) -> QRCodeLoginProvider | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        provider_value = kwargs.get("qrcode_login_provider")
        provider = cast("QRCodeLoginProvider | None", provider_value)
        if provider is not None:
            return provider

        account_value = kwargs.get("account")
        from app.utils.account import Account

        if isinstance(account_value, Account):
            return account_value.session_manager.qrcode_login_provider
        if self.session_manager is not None:
            return self.session_manager.qrcode_login_provider
        return None

    def perform_cas_login(
            self,
            username: str,
            password: str,
            *,
            kwargs: dict[str, object],
            password_login_factory: Callable[[], NewLogin],
            qrcode_login_factory: Callable[[], QRCodeLoginMixin] | None = None,
            account_type: NewLogin.AccountType = NewLogin.POSTGRADUATE,
            allow_qrcode_login: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.config import cfg
        from app.utils.interactive_login import login_with_optional_mfa, login_with_qrcode

        account, mfa_provider = self.get_login_context(kwargs)
        if cfg.enableQRCodeLogin.value and allow_qrcode_login:
            if qrcode_login_factory is None:
                raise ServerError(102, f"{self.site_name or self.site_key} \u6682\u4e0d\u652f\u6301\u4e8c\u7ef4\u7801\u767b\u5f55\u3002")
            login_with_qrcode(
                qrcode_login_factory(),
                account,
                self.get_qrcode_login_provider(kwargs),
                mfa_provider,
                account_type=account_type,
                site_key=self.site_key,
                site_name=self.site_name,
            )
            return

        login_with_optional_mfa(
            password_login_factory(),
            username,
            password,
            account,
            mfa_provider,
            account_type=account_type,
            site_key=self.site_key,
            site_name=self.site_name,
        )

    def is_auth_failure_response(self, response: requests.Response) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        content_type = response.headers.get("Content-Type", "").lower()
        if "html" not in content_type and "text" not in content_type:
            stripped_text = response.text.lstrip()
            if not stripped_text.startswith("<"):
                return False

        page = response.text
        return is_safety_verify_page(page) or self._is_unified_login_page(page)

    def _remember_login_context(self, username: str, password: str, kwargs: Mapping[str, object],
                                allow_qrcode_login: bool) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._login_context = LoginContext(
            username=username,
            password=password,
            account_uuid=self._extract_account_uuid(kwargs),
            allow_qrcode_login=allow_qrcode_login,
            kwargs=dict(kwargs),
        )

    def _extract_account_uuid(self, kwargs: Mapping[str, object]) -> str | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.account import Account

        account_value = kwargs.get("account")
        if isinstance(account_value, Account):
            return account_value.uuid
        return None

    def _current_account_uuid(self) -> str | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.account import accounts

        if accounts.current is None:
            return None
        return accounts.current.uuid

    def _ensure_login_context_matches_current_account(self, context: LoginContext) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        current_account_uuid = self._current_account_uuid()
        if context.account_uuid is None or current_account_uuid is None:
            return
        if context.account_uuid == current_account_uuid:
            return

        self.invalidate_login()
        raise ServerError(102, '\u5f53\u524d\u4e1a\u52a1\u7cfb\u7edf\u767b\u5f55\u6001\u5c5e\u4e8e\u6b64\u524d\u9009\u4e2d\u7684\u8d26\u53f7\uff0c\u8bf7\u91cd\u65b0\u767b\u5f55\u5f53\u524d\u8d26\u53f7\u3002')

    def _is_unified_login_page(self, html_content: str) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        has_login_form = 'id="fm1"' in html_content and 'name="execution"' in html_content
        has_login_marker = (
            "login.xjtu.edu.cn" in html_content
            or "cas/login" in html_content
            or '\u7edf\u4e00\u8eab\u4efd\u8ba4\u8bc1' in html_content
        )
        return has_login_form and has_login_marker

    def _run_login(self, username: str, password: str, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._login_depth += 1
        try:
            self._login(username, password, **kwargs)
        finally:
            self._login_depth -= 1

    def _run_re_login(self, username: str, password: str, **kwargs: object) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._login_depth += 1
        try:
            self._re_login(username, password, **kwargs)
        finally:
            self._login_depth -= 1

    def _retry_request_after_auth_failure(
            self,
            method: str,
            url: str,
            request_headers: object,
            request_kwargs: dict[str, object]) -> requests.Response:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._login_context is None:
            raise ServerError(102, '\u5f53\u524d\u4e1a\u52a1\u7cfb\u7edf\u767b\u5f55\u6001\u5df2\u5931\u6548\uff0c\u9700\u8981\u91cd\u65b0\u767b\u5f55\u3002')

        context = self._login_context
        #
        #
        #
        self._ensure_login_context_matches_current_account(context)
        #
        self.ensure_login(
            context.username,
            context.password,
            force=True,
            allow_qrcode_login=context.allow_qrcode_login,
            **dict(context.kwargs),
        )

        retry_kwargs = dict(request_kwargs)
        if request_headers is not None:
            retry_kwargs["headers"] = request_headers
        retry_kwargs["_skip_auth_check"] = True
        retry_response = self.request(method, url, **retry_kwargs)
        #
        content_type = retry_response.headers.get("Content-Type", "").lower()
        skip_stream_body = (
            request_kwargs.get("stream") and "html" not in content_type and "text" not in content_type
        )
        if not skip_stream_body and self.is_auth_failure_response(retry_response):
            self.invalidate_login()
            raise ServerError(102, '\u5f53\u524d\u4e1a\u52a1\u7cfb\u7edf\u767b\u5f55\u6001\u5df2\u5931\u6548\uff0c\u9700\u8981\u91cd\u65b0\u8fdb\u884c\u5b89\u5168\u9a8c\u8bc1\u3002')
        return retry_response

    def close(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.backend.close()

    def has_timeout(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return time.time() - self._last_request_time > self._timeout

    def reset_timeout(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._last_request_time = time.time()
