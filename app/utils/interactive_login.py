from __future__ import annotations

from auth import ServerError
from auth.new_login import LoginState, NewLogin
from auth.new_qrcode_login import QRCodeLoginMixin

from app.utils.account import Account
from app.utils.mfa import MFAProvider, MFARequest, MFAUnavailableError
from app.utils.qrcode_login import QRCodeLoginProvider, QRCodeLoginRequest, QRCodeLoginUnavailableError


def login_with_optional_mfa(
        login_util: NewLogin,
        username: str,
        password: str,
        account: Account | None,
        mfa_provider: MFAProvider | None,
        account_type: NewLogin.AccountType = NewLogin.POSTGRADUATE,
        site_key: str = "",
        site_name: str = "",
        jcaptcha: str = "",
        trust_agent: bool = True) -> None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    current_trust_agent = trust_agent
    captcha_attempts = 0
    status, info = login_util.login(
        username,
        password,
        jcaptcha,
        account_type=account_type,
        trust_agent=current_trust_agent,
    )

    while True:
        if status == LoginState.SUCCESS:
            return

        if status == LoginState.FAIL:
            raise ServerError(100, f"\u767b\u5f55\u5931\u8d25: {info}")

        if status == LoginState.REQUIRE_CAPTCHA:
            solve_captcha = getattr(mfa_provider, "solve_captcha", None)
            if not callable(solve_captcha) or captcha_attempts >= 3:
                raise ServerError(101, '\u767b\u5f55\u9700\u8981\u9a8c\u8bc1\u7801\u3002')
            captcha_attempts += 1
            jcaptcha = solve_captcha(login_util.getJCaptchaCode(), site_key)
            status, info = login_util.login(username, password, jcaptcha, account_type=account_type,
                                            trust_agent=current_trust_agent)
            continue

        if status == LoginState.REQUIRE_ACCOUNT_CHOICE:
            status, info = login_util.login(account_type=account_type, trust_agent=current_trust_agent)
            continue

        if status == LoginState.REQUIRE_MFA:
            if not isinstance(info, NewLogin.MFAContext):
                raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u65e0\u6cd5\u8bc6\u522b\u7684 MFA \u4e0a\u4e0b\u6587\u3002')
            if mfa_provider is None:
                raise MFAUnavailableError('\u767b\u5f55\u9700\u8981 MFA \u9a8c\u8bc1\uff0c\u4f46\u5f53\u524d\u6ca1\u6709\u53ef\u7528\u7684 MFA \u4ea4\u4e92\u63d0\u4f9b\u8005\u3002')

            phone_number = info.get_phone_number()
            request = _build_mfa_request(account, username, site_key, site_name, phone_number)
            current_trust_agent = mfa_provider.handle(info, request)
            status, info = login_util.login(trust_agent=current_trust_agent)
            continue

        raise ServerError(500, '\u672a\u77e5\u7684\u767b\u5f55\u72b6\u6001\u3002')


def login_with_qrcode(
        login_util: QRCodeLoginMixin,
        account: Account | None,
        qrcode_provider: QRCodeLoginProvider | None,
        mfa_provider: MFAProvider | None,
        account_type: NewLogin.AccountType = NewLogin.POSTGRADUATE,
        site_key: str = "",
        site_name: str = "",
        trust_agent: bool = True) -> None:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    current_trust_agent = trust_agent
    request = _build_qrcode_request(account, site_key, site_name)
    if _can_continue_qrcode_login_without_scan(login_util):
        status, info = login_util.login_qrcode(
            account_type=account_type,
            trust_agent=current_trust_agent,
        )
    else:
        if qrcode_provider is None:
            raise QRCodeLoginUnavailableError('\u767b\u5f55\u9700\u8981\u626b\u7801\u786e\u8ba4\uff0c\u4f46\u5f53\u524d\u6ca1\u6709\u53ef\u7528\u7684\u4e8c\u7ef4\u7801\u767b\u5f55\u4ea4\u4e92\u63d0\u4f9b\u8005\u3002')
        result = qrcode_provider.handle(login_util, request)
        status, info = login_util.login_qrcode(
            result.user_id,
            result.state_key,
            account_type=account_type,
            trust_agent=current_trust_agent,
        )

    while True:
        if status == LoginState.SUCCESS:
            return

        if status == LoginState.FAIL:
            raise ServerError(100, f"\u767b\u5f55\u5931\u8d25: {info}")

        if status == LoginState.REQUIRE_CAPTCHA:
            raise ServerError(101, '\u4e8c\u7ef4\u7801\u767b\u5f55\u4e0d\u5e94\u8981\u6c42\u9a8c\u8bc1\u7801\uff0c\u8bf7\u5237\u65b0\u4e8c\u7ef4\u7801\u540e\u91cd\u8bd5\u3002')

        if status == LoginState.REQUIRE_ACCOUNT_CHOICE:
            status, info = login_util.login_qrcode(account_type=account_type, trust_agent=current_trust_agent)
            continue

        if status == LoginState.REQUIRE_MFA:
            if not isinstance(info, NewLogin.MFAContext):
                raise ServerError(500, '\u670d\u52a1\u5668\u8fd4\u56de\u4e86\u65e0\u6cd5\u8bc6\u522b\u7684 MFA \u4e0a\u4e0b\u6587\u3002')
            if mfa_provider is None:
                raise MFAUnavailableError('\u767b\u5f55\u9700\u8981 MFA \u9a8c\u8bc1\uff0c\u4f46\u5f53\u524d\u6ca1\u6709\u53ef\u7528\u7684 MFA \u4ea4\u4e92\u63d0\u4f9b\u8005\u3002')

            phone_number = info.get_phone_number()
            mfa_request = _build_mfa_request(account, request.account_name, site_key, site_name, phone_number)
            current_trust_agent = mfa_provider.handle(info, mfa_request)
            status, info = login_util.login_qrcode(account_type=account_type, trust_agent=current_trust_agent)
            continue

        raise ServerError(500, '\u672a\u77e5\u7684\u767b\u5f55\u72b6\u6001\u3002')


def _can_continue_qrcode_login_without_scan(login_util: QRCodeLoginMixin) -> bool:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return (
        getattr(login_util, "_already_authenticated_response", None) is not None
        or getattr(login_util, "_choose_account_response", None) is not None
        or getattr(login_util, "_safety_verify_response", None) is not None
    )


def _build_mfa_request(
        account: Account | None,
        fallback_account_name: str,
        site_key: str,
        site_name: str,
        phone_number: str) -> MFARequest:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    if account is None:
        account_uuid = "login-draft"
        account_name = fallback_account_name
    else:
        account_uuid = account.uuid
        account_name = account.nickname or account.username

    return MFARequest(
        account_uuid=account_uuid,
        account_name=account_name,
        site_key=site_key,
        site_name=site_name or site_key or '\u7edf\u4e00\u8eab\u4efd\u8ba4\u8bc1',
        phone_number=phone_number,
    )


def _build_qrcode_request(
        account: Account | None,
        site_key: str,
        site_name: str) -> QRCodeLoginRequest:
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if account is None:
        account_uuid = "login-draft"
        account_name = '\u5f53\u524d\u8d26\u6237'
    else:
        account_uuid = account.uuid
        account_name = account.nickname or account.username

    return QRCodeLoginRequest(
        account_uuid=account_uuid,
        account_name=account_name,
        site_key=site_key,
        site_name=site_name or site_key or '\u7edf\u4e00\u8eab\u4efd\u8ba4\u8bc1',
    )
