"""Windows automatic-sleep inhibitor scoped to a running worker thread."""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _windows_apply(active: bool) -> None:
    if sys.platform != "win32":
        return
    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED if active else ES_CONTINUOUS
    result = ctypes.windll.kernel32.SetThreadExecutionState(flags)
    if not result:
        raise OSError('\u65e0\u6cd5\u66f4\u65b0 Windows \u9632\u81ea\u52a8\u7761\u7720\u72b6\u6001')


class SleepInhibitor:
    def __init__(self, enabled: bool = True, apply: Callable[[bool], None] | None = None):
        self.enabled = enabled
        self.apply = apply or _windows_apply
        self.active = False

    def __enter__(self):
        self.set_active(self.enabled)
        return self

    def __exit__(self, *_):
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        if active != self.active:
            self.apply(active)
            self.active = active
