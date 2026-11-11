from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import threading
import time
from typing import TYPE_CHECKING

import requests

from app.sessions.common_session import KeepAliveStatus
from auth import is_safety_verify_page
from app.sessions.session_backend import AccessMode, SessionBackend
from app.utils.session_persistence import AccountSessionSnapshot, SessionPersistenceStore, SiteSnapshot

if TYPE_CHECKING:
    from app.utils.account import Account
    from app.sessions.common_session import CommonLoginSession
    from app.utils.mfa import MFAProvider
    from app.utils.qrcode_login import QRCodeLoginProvider


@dataclass(frozen=True)
class KeepAliveSiteResult:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    site_key: str
    site_name: str
    access_mode: AccessMode
    status: KeepAliveStatus


@dataclass(frozen=True)
class KeepAliveReport:
    "Legacy implementation reference. See SOURCE_GUIDE.md."

    account_uuid: str
    webvpn_status: KeepAliveStatus | None
    site_results: tuple[KeepAliveSiteResult, ...]


class WebVPNBackendUnknownError(RuntimeError):
    "Legacy implementation reference. See SOURCE_GUIDE.md."


class SessionManager:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    sessions: dict[str, type[CommonLoginSession]] = {}

    def __init__(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.sessions: dict[str, type[CommonLoginSession]] = {}
        self.instances: dict[str, CommonLoginSession | None] = {}
        self.backends = {
            AccessMode.NORMAL: SessionBackend(AccessMode.NORMAL),
            AccessMode.WEBVPN: SessionBackend(AccessMode.WEBVPN),
        }
        self._pending_site_snapshots: dict[str, SiteSnapshot] = {}
        self.mfa_provider: MFAProvider | None = None
        self.qrcode_login_provider: QRCodeLoginProvider | None = None
        self._access_probe_result: AccessMode | None = None
        self._access_probe_time = 0.0
        self._access_probe_generation = 0
        self._access_probe_lock = threading.RLock()

    def register(self, class_: type[CommonLoginSession], name: str, allow_override: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not allow_override and name in self.sessions:
            raise ValueError(f"session {name} already exists")

        self.sessions[name] = class_
        self.instances[name] = None

    @classmethod
    def global_register(cls, class_: type[CommonLoginSession], name: str, allow_override: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not allow_override and name in cls.sessions:
            raise ValueError(f"session {name} already exists")

        cls.sessions[name] = class_

    def exists(self, name: str) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return name in self.sessions or name in self.__class__.sessions

    def instance_exists(self, name: str) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return name in self.instances and self.instances[name] is not None

    def rename(self, old_name: str, new_name: str, allow_override: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if old_name not in self.sessions:
            raise ValueError(f"session {old_name} not found")
        if not allow_override and new_name in self.sessions:
            raise ValueError(f"session {new_name} already exists")

        self.sessions[new_name] = self.sessions.pop(old_name)
        self.instances[new_name] = self.instances.pop(old_name)

    def get_session(self, name: str) -> CommonLoginSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if name not in self.sessions and name not in self.__class__.sessions:
            raise ValueError(f"session {name} not found")
        #
        if name not in self.instances or self.instances[name] is None:
            if name in self.sessions:
                self.instances[name] = self._create_session(self.sessions[name])
            else:
                self.instances[name] = self._create_session(self.__class__.sessions[name])
            self._restore_pending_site_snapshot(name)
        return self.instances[name]

    def get_backend(self, access_mode: AccessMode) -> SessionBackend:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.backends[access_mode]

    def resolve_access_mode(self, *, force_refresh: bool = False,
                            preferred: AccessMode | None = None) -> AccessMode:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.config import cfg

        if preferred is not None:
            return preferred

        policy = cfg.campusAccessPolicy.value
        if policy == cfg.NetworkAccessPolicy.DIRECT:
            return AccessMode.NORMAL
        if policy == cfg.NetworkAccessPolicy.WEBVPN:
            return AccessMode.WEBVPN

        with self._access_probe_lock:
            now = time.time()
            if not force_refresh and self._access_probe_result is not None and now - self._access_probe_time < 5 * 60:
                return self._access_probe_result
            if force_refresh:
                self._access_probe_generation += 1
            generation = self._access_probe_generation

        mode = AccessMode.NORMAL if self.can_reach_campus_network() else AccessMode.WEBVPN
        with self._access_probe_lock:
            if generation != self._access_probe_generation:
                return mode
            self._access_probe_result = mode
            self._access_probe_time = time.time()
        return mode

    def resolve_access_mode_for_site(self, site: CommonLoginSession | type[CommonLoginSession], *,
                                     force_refresh: bool = False,
                                     preferred: AccessMode | None = None) -> AccessMode:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.config import cfg

        if preferred is not None:
            return self._normalize_site_access_mode(site, preferred)

        policy = cfg.campusAccessPolicy.value
        if policy == cfg.NetworkAccessPolicy.DIRECT:
            return AccessMode.NORMAL
        if policy == cfg.NetworkAccessPolicy.WEBVPN:
            return self._normalize_site_access_mode(site, AccessMode.WEBVPN)

        detected_mode = self.resolve_access_mode(force_refresh=force_refresh)
        if detected_mode == AccessMode.NORMAL:
            return AccessMode.NORMAL
        if self._site_uses_webvpn_when_off_campus(site):
            return self._normalize_site_access_mode(site, AccessMode.WEBVPN)
        return AccessMode.NORMAL

    def get_cached_access_probe_result(self) -> AccessMode | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._access_probe_lock:
            now = time.time()
            if self._access_probe_result is None or now - self._access_probe_time >= 5 * 60:
                return None
            return self._access_probe_result

    def refresh_access_probe_result(self) -> AccessMode:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return self.resolve_access_mode(force_refresh=True)

    def resolve_cached_access_mode_for_site(
            self,
            site: CommonLoginSession | type[CommonLoginSession],
            *,
            preferred: AccessMode | None = None) -> AccessMode | None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.config import cfg

        if preferred is not None:
            return self._normalize_site_access_mode(site, preferred)

        policy = cfg.campusAccessPolicy.value
        if policy == cfg.NetworkAccessPolicy.DIRECT:
            return AccessMode.NORMAL
        if policy == cfg.NetworkAccessPolicy.WEBVPN:
            return self._normalize_site_access_mode(site, AccessMode.WEBVPN)

        cached_mode = self.get_cached_access_probe_result()
        if cached_mode is None:
            return None
        if cached_mode == AccessMode.NORMAL:
            return AccessMode.NORMAL
        if self._site_uses_webvpn_when_off_campus(site):
            return self._normalize_site_access_mode(site, AccessMode.WEBVPN)
        return AccessMode.NORMAL

    def clear_access_probe_cache(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with self._access_probe_lock:
            self._access_probe_generation += 1
            self._access_probe_result = None
            self._access_probe_time = 0.0

    def handle_access_policy_changed(self, preferred: AccessMode | None = None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.clear_access_probe_cache()
        with ExitStack() as stack:
            for session in self.instances.values():
                if session is not None:
                    stack.enter_context(session.login_lock)
            for backend in self.backends.values():
                stack.enter_context(backend.login_lock)

            self._pending_site_snapshots.clear()
            for session in self.instances.values():
                if session is None:
                    continue
                if preferred is not None:
                    target_mode = preferred
                    if target_mode == AccessMode.WEBVPN and not session.supports_webvpn:
                        target_mode = AccessMode.NORMAL
                    if target_mode != session.access_mode:
                        session.set_backend(self.backends[target_mode])
                session.clear_site_state()

            webvpn_backend = self.backends[AccessMode.WEBVPN]
            if len(list(webvpn_backend.session.cookies)) > 0:
                webvpn_backend.mark_restored_candidate()
            else:
                webvpn_backend.clear_auth_state()

    @staticmethod
    def _site_supports_webvpn(site: CommonLoginSession | type[CommonLoginSession]) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return bool(getattr(site, "supports_webvpn", False))

    @staticmethod
    def _site_uses_webvpn_when_off_campus(site: CommonLoginSession | type[CommonLoginSession]) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return bool(getattr(site, "use_webvpn_when_off_campus", True))

    def _normalize_site_access_mode(self, site: CommonLoginSession | type[CommonLoginSession],
                                    access_mode: AccessMode) -> AccessMode:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if access_mode == AccessMode.WEBVPN and not self._site_supports_webvpn(site):
            return AccessMode.NORMAL
        return access_mode

    def can_reach_campus_network(self, *, timeout: float = 10.0) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from auth import ATTENDANCE_WEBVPN_URL

        try:
            response = requests.get(ATTENDANCE_WEBVPN_URL, allow_redirects=False, timeout=timeout)
            try:
                return response.status_code < 500
            finally:
                response.close()
        except requests.RequestException:
            return False

    def start_background_access_probe(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.config import cfg
        from app.utils.log import logger

        if cfg.campusAccessPolicy.value != cfg.NetworkAccessPolicy.AUTO:
            return

        def worker() -> None:
            try:
                mode = self.resolve_access_mode(force_refresh=True)
                logger.info('\u6821\u5185\u7cfb\u7edf\u8bbf\u95ee\u6a21\u5f0f\u81ea\u52a8\u63a2\u6d4b\u5b8c\u6210\uff1a%s', mode.value)
            except Exception:
                logger.exception('\u6821\u5185\u7cfb\u7edf\u8bbf\u95ee\u6a21\u5f0f\u81ea\u52a8\u63a2\u6d4b\u5931\u8d25')

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

    def ensure_webvpn_login(self, username: str, password: str, *,
                            account: Account | None = None,
                            mfa_provider: MFAProvider | None = None,
                            is_postgraduate: bool = False,
                            allow_qrcode_login: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.config import cfg
        from app.utils.interactive_login import login_with_optional_mfa, login_with_qrcode
        from auth import WEBVPN_LOGIN_URL
        from auth.new_login import NewLogin
        from auth.new_qrcode_login import NewQRCodeLogin

        webvpn_backend = self.backends[AccessMode.WEBVPN]
        with webvpn_backend.login_lock:
            if webvpn_backend.webvpn_has_login:
                if not webvpn_backend.restored_auth_candidate:
                    return
                try:
                    if self.validate_webvpn_backend():
                        webvpn_backend.mark_login_validated()
                        return
                except WebVPNBackendUnknownError:
                    pass
                else:
                    webvpn_backend.clear_auth_state()
            elif webvpn_backend.has_login:
                try:
                    if self.validate_webvpn_backend():
                        webvpn_backend.mark_login_validated()
                        return
                except WebVPNBackendUnknownError:
                    pass
                else:
                    webvpn_backend.clear_auth_state()

            webvpn_backend.clear_auth_state()

            account_type = (
                NewLogin.POSTGRADUATE
                if self._is_postgraduate_account(account, is_postgraduate)
                else NewLogin.UNDERGRADUATE
            )
            if cfg.enableQRCodeLogin.value and allow_qrcode_login:
                login_with_qrcode(
                    NewQRCodeLogin(WEBVPN_LOGIN_URL, session=webvpn_backend.session, visitor_id=str(cfg.loginId.value)),
                    account,
                    self.qrcode_login_provider,
                    mfa_provider or self.mfa_provider,
                    account_type=account_type,
                    site_key="webvpn",
                    site_name="WebVPN",
                )
            else:
                login_util = NewLogin(WEBVPN_LOGIN_URL, session=webvpn_backend.session, visitor_id=str(cfg.loginId.value))
                login_with_optional_mfa(
                    login_util,
                    username,
                    password,
                    account,
                    mfa_provider or self.mfa_provider,
                    account_type=account_type,
                    site_key="webvpn",
                    site_name="WebVPN",
                )
            webvpn_backend.mark_login_validated()

    def validate_webvpn_backend(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from auth import WEBVPN_LOGIN_URL

        webvpn_backend = self.backends[AccessMode.WEBVPN]
        response = webvpn_backend.session.get(WEBVPN_LOGIN_URL, allow_redirects=True, timeout=10)
        try:
            page = response.text
        finally:
            response.close()

        if self._is_unified_or_safety_verify_page(page):
            webvpn_backend.webvpn_has_login = False
            return False

        if '\u897f\u5b89\u4ea4\u901a\u5927\u5b66WebVPN - \u8d44\u6e90\u7ad9\u70b9' in page:
            webvpn_backend.webvpn_has_login = True
            return True

        raise WebVPNBackendUnknownError('\u65e0\u6cd5\u8bc6\u522b WebVPN \u540e\u7aef\u9a8c\u8bc1\u9875\u9762')

    def keep_alive_webvpn_backend(self) -> KeepAliveStatus:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.log import logger

        webvpn_backend = self.backends[AccessMode.WEBVPN]
        if not webvpn_backend.login_lock.acquire(blocking=False):
            return KeepAliveStatus.BUSY

        try:
            try:
                if self.validate_webvpn_backend():
                    webvpn_backend.mark_login_validated()
                    return KeepAliveStatus.VALID

                webvpn_backend.clear_auth_state()
                return KeepAliveStatus.AUTH_INVALID
            except requests.RequestException:
                return KeepAliveStatus.NETWORK_ERROR
            except WebVPNBackendUnknownError:
                logger.warning('WebVPN \u540e\u7aef\u4fdd\u6d3b\u9875\u9762\u65e0\u6cd5\u8bc6\u522b\uff0c\u4fdd\u7559\u73b0\u6709\u767b\u5f55\u6001')
                return KeepAliveStatus.ERROR
            except Exception:
                logger.exception('WebVPN \u540e\u7aef\u4fdd\u6d3b\u9a8c\u8bc1\u5931\u8d25')
                return KeepAliveStatus.ERROR
        finally:
            webvpn_backend.login_lock.release()

    def keep_alive_logged_in_sessions(self, account_uuid: str = "") -> KeepAliveReport:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        from app.utils.log import logger

        normal_sessions: list[tuple[str, CommonLoginSession]] = []
        webvpn_sessions: list[tuple[str, CommonLoginSession]] = []
        for key, session in tuple(self.instances.items()):
            if session is None or not session.has_login:
                continue
            if session.access_mode == AccessMode.WEBVPN:
                webvpn_sessions.append((key, session))
            else:
                normal_sessions.append((key, session))

        site_results: list[KeepAliveSiteResult] = []
        webvpn_status: KeepAliveStatus | None = None
        if webvpn_sessions:
            webvpn_status = self.keep_alive_webvpn_backend()
            if webvpn_status == KeepAliveStatus.VALID:
                for key, session in webvpn_sessions:
                    site_results.append(self._keep_alive_site(key, session))
            elif webvpn_status == KeepAliveStatus.AUTH_INVALID:
                for key, session in webvpn_sessions:
                    session.invalidate_login()
                    site_results.append(self._site_keep_alive_result(key, session, KeepAliveStatus.AUTH_INVALID))
            else:
                for key, session in webvpn_sessions:
                    site_results.append(self._site_keep_alive_result(key, session, webvpn_status))

        for key, session in normal_sessions:
            site_results.append(self._keep_alive_site(key, session))

        report = KeepAliveReport(
            account_uuid=account_uuid,
            webvpn_status=webvpn_status,
            site_results=tuple(site_results),
        )
        logger.debug('\u540e\u53f0 Session \u4fdd\u6d3b\u5b8c\u6210\uff1a%s', report)
        return report

    def _keep_alive_site(self, key: str, session: CommonLoginSession) -> KeepAliveSiteResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        status = session.keep_alive()
        return self._site_keep_alive_result(key, session, status)

    @staticmethod
    def _site_keep_alive_result(
            key: str,
            session: CommonLoginSession,
            status: KeepAliveStatus) -> KeepAliveSiteResult:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return KeepAliveSiteResult(
            site_key=key,
            site_name=session.site_name or session.site_key,
            access_mode=session.access_mode,
            status=status,
        )

    @staticmethod
    def _is_postgraduate_account(account: Account | None, is_postgraduate: bool) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if is_postgraduate:
            return True
        if account is None:
            return False
        return getattr(account, "type", None) == getattr(account, "POSTGRADUATE", None)

    def set_mfa_provider(self, provider: MFAProvider | None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.mfa_provider = provider

    def set_qrcode_login_provider(self, provider: QRCodeLoginProvider | None) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.qrcode_login_provider = provider

    def restore_persisted_state(self, account: Account) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        store = SessionPersistenceStore()
        snapshot = store.load_account_snapshot(account)
        if snapshot is None or snapshot.account_uuid != account.uuid:
            return

        if not self._restore_snapshot_backends(snapshot):
            self.clear_runtime_session_state()
            store.delete_account_snapshot(account)
            return

        self._pending_site_snapshots = self._restorable_site_snapshots(snapshot)

    def save_persisted_state(self, account: Account) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        backends = {mode.value: backend.to_snapshot() for mode, backend in self.backends.items()}
        sites = dict(self._pending_site_snapshots)
        sites.update({
            key: session.to_site_snapshot()
            for key, session in self.instances.items()
            if session is not None and session.has_login
        })
        snapshot = AccountSessionSnapshot(
            version=SessionPersistenceStore.VERSION,
            account_uuid=account.uuid,
            saved_at=time.time(),
            backends=backends,
            sites=sites,
        )
        SessionPersistenceStore().save_account_snapshot(account, snapshot)

    def clear_runtime_session_state(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        with ExitStack() as stack:
            for session in self.instances.values():
                if session is not None:
                    stack.enter_context(session.login_lock)
            for backend in self.backends.values():
                stack.enter_context(backend.login_lock)
            for backend in self.backends.values():
                backend.clear_auth_state()
            for session in self.instances.values():
                if session is not None:
                    session.clear_site_state()
            self._pending_site_snapshots.clear()

    def clear_persisted_session_state(self, account: Account) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        SessionPersistenceStore().delete_account_snapshot(account)

    def clear_persisted_session_state_only(self, account: Account) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.clear_persisted_session_state(account)

    def clear_all_session_state(self, account: Account, *, include_persisted: bool = True) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.clear_runtime_session_state()
        if include_persisted:
            self.clear_persisted_session_state(account)

    def _create_session(self, class_: type[CommonLoginSession]) -> CommonLoginSession:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        backend = self.backends[class_.default_access_mode]
        session = class_(backend=backend)
        session.session_manager = self
        return session

    def _restore_pending_site_snapshot(self, name: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        snapshot = self._pending_site_snapshots.pop(name, None)
        session = self.instances.get(name)
        if snapshot is not None and session is not None:
            session.restore_site_snapshot(snapshot)

    def _restore_snapshot_backends(self, snapshot: AccountSessionSnapshot) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        expected_modes = {mode.value for mode in self.backends}
        if set(snapshot.backends) != expected_modes:
            return False

        for mode, backend_snapshot in snapshot.backends.items():
            try:
                access_mode = AccessMode(backend_snapshot.access_mode)
            except ValueError:
                return False
            if mode != access_mode.value or access_mode not in self.backends:
                return False
            if not self.backends[access_mode].restore_snapshot(backend_snapshot):
                return False
        return True

    @staticmethod
    def _restorable_site_snapshots(snapshot: AccountSessionSnapshot) -> dict[str, SiteSnapshot]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        sites: dict[str, SiteSnapshot] = {}
        for key, site_snapshot in snapshot.sites.items():
            try:
                AccessMode(site_snapshot.access_mode)
            except ValueError:
                continue
            sites[key] = site_snapshot
        return sites

    @staticmethod
    def _is_unified_or_safety_verify_page(html_content: str) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        has_login_form = 'id="fm1"' in html_content and 'name="execution"' in html_content
        has_login_marker = (
            "login.xjtu.edu.cn" in html_content
            or "cas/login" in html_content
            or '\u7edf\u4e00\u8eab\u4efd\u8ba4\u8bc1' in html_content
        )
        return is_safety_verify_page(html_content) or (has_login_form and has_login_marker)
