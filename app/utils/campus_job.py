"""Shared login + error handling for campus feature worker threads."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import requests

from auth import ServerError
from app.threads.ProcessWidget import ProcessThread
from app.utils import accounts, logger, request_mfa
from app.utils.mfa import MFACancelledError, MFAUnavailableError
from app.utils.qrcode_login import QRCodeLoginCancelledError, QRCodeLoginUnavailableError

# Distinguishes a failed/canceled job from a worker that legitimately returned None.
JOB_FAILED = object()


def run_campus_job(
        thread: ProcessThread,
        *,
        site_key: str,
        login_message: str,
        worker: Callable[[Any], Any],
        need_login: bool = True) -> Any:
    """Login a captured account into ``site_key`` (optional) and run ``worker``.

    The current account is snapshotted at start so a mid-job account switch cannot
    mix credentials. ``worker`` receives the site session (or ``None`` when
    ``need_login`` is false). Failure paths return ``JOB_FAILED``; a successful
    worker may still return ``None``.
    """
    thread.can_run = True
    account = accounts.current
    if need_login and account is None:
        thread.error.emit(thread.tr('\u672a\u767b\u5f55'), thread.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'))
        thread.canceled.emit()
        thread.can_run = False
        return JOB_FAILED

    try:
        session = None
        if need_login:
            session = account.session_manager.get_session(site_key)
            thread.setIndeterminate.emit(True)
            thread.messageChanged.emit(login_message)
            session.ensure_login(
                account.username,
                account.password,
                account=account,
                mfa_provider=account.session_manager.mfa_provider,
            )
            if not thread.can_run:
                thread.canceled.emit()
                return JOB_FAILED
        result = worker(session)
        if not thread.can_run:
            thread.canceled.emit()
            return JOB_FAILED
        return result
    except QRCodeLoginCancelledError as e:
        logger.info('\u4e8c\u7ef4\u7801\u767b\u5f55\u5df2\u53d6\u6d88\uff1a%s', e)
        thread.error.emit(thread.tr('\u626b\u7801\u767b\u5f55\u5df2\u53d6\u6d88'), thread.tr('\u5df2\u53d6\u6d88\u626b\u7801\u767b\u5f55\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
        thread.canceled.emit()
    except QRCodeLoginUnavailableError as e:
        logger.error('\u4e8c\u7ef4\u7801\u767b\u5f55\u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
        thread.error.emit(thread.tr('\u767b\u5f55\u95ee\u9898'), str(e))
        thread.canceled.emit()
    except MFACancelledError as e:
        logger.info('MFA \u9a8c\u8bc1\u5df2\u53d6\u6d88\uff1a%s', e)
        thread.error.emit(thread.tr('\u5b89\u5168\u9a8c\u8bc1\u5df2\u53d6\u6d88'), thread.tr('\u5df2\u53d6\u6d88\u5b89\u5168\u9a8c\u8bc1\uff0c\u672c\u6b21\u64cd\u4f5c\u672a\u5b8c\u6210\u3002'))
        thread.canceled.emit()
    except MFAUnavailableError as e:
        logger.error('MFA \u4ea4\u4e92\u4e0d\u53ef\u7528', exc_info=True)
        thread.error.emit(thread.tr('\u767b\u5f55\u95ee\u9898'), str(e))
        thread.canceled.emit()
    except ServerError as e:
        logger.error('\u670d\u52a1\u5668\u9519\u8bef', exc_info=True)
        if e.code == 102:
            thread.error.emit(
                thread.tr('\u767b\u5f55\u95ee\u9898'),
                thread.tr('\u9700\u8981\u8fdb\u884c\u4e24\u6b65\u9a8c\u8bc1\uff0c\u8bf7\u524d\u5f80\u8d26\u6237\u754c\u9762\uff0c\u9009\u62e9\u5bf9\u5e94\u8d26\u6237\u8fdb\u884c\u9a8c\u8bc1\u3002'),
            )
            request_mfa(account)
        else:
            thread.error.emit(thread.tr('\u670d\u52a1\u5668\u9519\u8bef'), e.message)
        thread.canceled.emit()
    except requests.ConnectionError:
        logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
        thread.error.emit(thread.tr('\u65e0\u7f51\u7edc\u8fde\u63a5'), thread.tr('\u8bf7\u68c0\u67e5\u7f51\u7edc\u8fde\u63a5\uff0c\u7136\u540e\u91cd\u8bd5\u3002'))
        thread.canceled.emit()
    except requests.RequestException as e:
        logger.error('\u7f51\u7edc\u9519\u8bef', exc_info=True)
        thread.error.emit(thread.tr('\u7f51\u7edc\u9519\u8bef'), str(e))
        thread.canceled.emit()
    except Exception as e:
        logger.error('\u5176\u4ed6\u9519\u8bef', exc_info=True)
        thread.error.emit(thread.tr('\u5176\u4ed6\u9519\u8bef'), str(e))
        thread.canceled.emit()
    thread.can_run = False
    return JOB_FAILED
