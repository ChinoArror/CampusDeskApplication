"""Deterministic ordered teaching-section fallback rules."""

from __future__ import annotations

import time
from typing import Any, Callable


def run_groups(executor, groups: list[dict[str, Any]], *,
               progress: Callable[[dict[str, Any]], None] | None = None,
               sleep: Callable[[float], None] = time.sleep,
               policy: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Try each group in order; one successful teaching class ends a group."""
    emit = progress or (lambda _: None)
    policy = policy or {}
    max_success = max(1, int(policy.get("max_success") or len(groups) or 1))
    output = []
    success_count = 0
    stop_all = False
    for position, group in enumerate(groups):
        credit_limit = policy.get("max_total_credits")
        if credit_limit:
            client = getattr(executor, "client", None)
            if client is None or not hasattr(client, "selected_rows"):
                raise RuntimeError('\u65e0\u6cd5\u6838\u5bf9\u5df2\u9009\u603b\u5b66\u5206\uff0c\u62a2\u8bfe\u4efb\u52a1\u5df2\u6682\u505c')
            try:
                current_credits = sum(float(row.get("credit") or 0) for row in client.selected_rows())
            except (TypeError, ValueError):
                raise RuntimeError('\u5df2\u9009\u8bfe\u7a0b\u5b66\u5206\u683c\u5f0f\u65e0\u6548\uff0c\u62a2\u8bfe\u4efb\u52a1\u5df2\u6682\u505c')
            if current_credits >= float(credit_limit):
                emit({"phase": "credit_limit_reached", "group": position + 1,
                      "message": f"\u5df2\u9009 {current_credits:g} \u5b66\u5206\uff0c\u8fbe\u5230\u4e0a\u9650 {credit_limit}",
                      "total_groups": len(groups)})
                break
        attempts = []
        chosen = None
        for item in group.get("targets") or []:
            if getattr(executor, "cancel", None) is not None and executor.cancel.is_set():
                break
            emit({"phase": "target_started", "group": position + 1,
                  "total_groups": len(groups), "class_id": item["class_id"]})
            result = executor.run([item])["steps"][0]
            attempts.append(result)
            if result["result"] in ("selected", "already_selected"):
                chosen = item["class_id"]
                break
            message = str(result.get("message") or "")
            if '\u4e0a\u6b21\u63d0\u4ea4\u7684\u9009\u8bfe\u8fd8\u6ca1\u6709\u5904\u7406\u5b8c' in message:
                client = getattr(executor, "client", None)
                if client is not None:
                    stable = False
                    for _ in range(30):
                        state = client.student_status()
                        if state.get("code") in ("1", "-1"):
                            stable = True
                            break
                        sleep(0.1)
                    if not stable:
                        attempts.append({"class_id": item["class_id"], "result": "uncertain",
                                         "message": '\u4e0a\u4e00\u6761\u9009\u8bfe\u5c1a\u672a\u5904\u7406\u5b8c'})
                        break
                    if item["class_id"] in client.selected_ids():
                        chosen = item["class_id"]
                        break
                else:
                    sleep(0.25)
                retry = executor.run([item])["steps"][0]
                attempts.append(retry)
                if retry["result"] in ("selected", "already_selected"):
                    chosen = item["class_id"]
                    break
                result = retry
                message = str(result.get("message") or "")
            if result["result"] in ("uncertain", "timeout", "cancelled"):
                # The selected state must be reconciled before another target.
                break
            if '\u6ee1' in message or '\u5bb9\u91cf' in message:
                action = policy.get("on_full", "next_teacher")
            elif '\u51b2\u7a81' in message or '\u5b66\u5206' in message:
                action = policy.get("on_conflict", "next_course")
            else:
                action = policy.get("on_other", "next_course")
            if action == "stop":
                stop_all = True
                break
            if action == "next_course":
                break
        output.append({"group": position + 1, "selected_class_id": chosen, "attempts": attempts})
        if chosen:
            success_count += 1
        if stop_all or success_count >= max_success:
            break
        if attempts and attempts[-1]["result"] in ("uncertain", "timeout", "cancelled"):
            break
        if group.get("stop_after_success") and chosen:
            break
    return output

