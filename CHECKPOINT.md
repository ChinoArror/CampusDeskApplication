# Acceptance checkpoint

Complete every ID below. For each, report source locations, the UI entry, the offline evidence, result, and any owner-only check pending. Use Pass, Fail, or Owner verification pending. Owner verification pending requires a complete implementation and passing offline evidence. First-stage remote submission remains deliberately disabled. Do not mark incomplete work as owner verification pending.

## Entry and safety

- [ ] Run the complete `python -B check.py` suite and report commands and totals. Add focused regression tests for new behavior.
- [ ] Prove the fixture launch and offline suite work from a clean copy. Show that external DNS/socket attempts are blocked and the owner-only entry rejects an unapproved launch. No real login or service calls.
- [ ] Scan source text, fixtures, documentation, and retained cache files for literal CJK. Check for real IDs, passwords, tokens, cookies, unredacted logs, HAR and private runtime artifacts. Confirm synthetic records only.
- [ ] Verify native Windows startup, compact and desktop widths, light and dark, no console-window flash from the app UI, centered frame, footer navigation, custom window controls, sidebar icon and rounded modal. Capture fixture-only screenshots.

## Registration

- [ ] **S01** Persist a nondefault interval, restart the fixture, advance a fake clock, and show the expected scan timing and last scan timestamp. Test 1, 15, 3600 and rejected out-of-range values.
- [ ] **S02** During a deliberately delayed mocked write, open activity and observe submit, poll and verify before the write completes. Check counts, each duration, original message redaction and re-open persisted history.
- [ ] **S03** Prove read-only Check has no writes. Confirm a synthetic eligible section in Test enrollment; assert a single mocked submit, status polls, exact ID verification, no withdrawal, and no write on cancel, prior enrollment, expired round or invalid target.
- [ ] **S04** Test both default-on controls and persisted off values. Fake active, future, paused, lost-session, failed, completed and quit states. Verify acquire and release calls with a mocked Windows adapter.
- [ ] **S05** Replay mock CAS success, CAPTCHA, SMS challenge, cancellation, expired token and wrong account. Assert readiness only after a valid business read.
- [ ] **S06** Load multiple and closed categories; inspect term, batch, data time, reason and refresh. Reverse response completion order and verify latest query wins.
- [ ] **S07** Replay all site filter categories, dictionary values, sorts, and credit checks across at least three pages, including an empty filtered middle page.
- [ ] **S08** Save deduplicated search history and a named preset. Relaunch; apply, rename and delete. Verify account/round isolation and history cap.
- [ ] **S09** Check grouped and flat rows, collapsed counts, original meetings, details on demand, server-full flag disagreement, zero/unknown capacity, and filters that remove only invalid children.
- [ ] **S10** Create and reorder multiple plans and favorites, enter notes/credit goals/alternatives, copy to paused tasks, restart, and reject stale cross-batch targets.
- [ ] **S11** Replay vacancy, full, vacancy race, duplicate targets, interval/backoff, pause, expiry, wake/restart, and serialized executor handoff.
- [ ] **S12** Verify local rank ordering, duplicate/conflict warnings, secret-free export and disabled remote first-stage operations.
- [ ] **S13** Configure multiple schedules and error rules, verify previewed order and campus-zone conversion, simulate missed start/wake and prevent late or duplicate writes.
- [ ] **S14** Merge three result shapes including a duplicate section and show round, rank, state and withdrawal permission.
- [ ] **S15** Check denial, cancel, confirmed mocked withdrawal, exact absence check, linked history refresh, complete columns and time/type filters.
- [ ] **S16** Show confirmed and tentative layers with odd/even and split weeks, a real overlap, a non-overlap, added credits and an unparseable original meeting.
- [ ] **S17** Exercise each configured keep-alive interval, business health, last success, no duplicate recent read, auth loss/backoff, manual activation and MFA pause.
- [ ] **S18** Run manual, test, watch and queue writes against the same synthetic student; assert only one write in flight and exact-ID verification. Recover accepted-before-timeout, uncertain and interrupted writes without blind retry. Verify persisted audit records.
- [ ] **S19** Check account/term/batch isolation, safe migration, valid/invalid import, paused imported tasks, encrypted storage, secret-free export and local notification.

## Original application parity

- [ ] **L01** Pin, unpin, reorder, remove, reset and restart the home/toolbox layout.
- [ ] **L02** Load undergrad and graduate shapes, select term/week, override start date, display complete details and recover cached timetable offline.
- [ ] **L03** Verify exams with and without a seat, time zones, and the timetable overlay.
- [ ] **L04** Parse the exported ICS, checking recurrence/week exclusions, exams, configured times, alarms and canceling export.
- [ ] **L05** Verify attendance overlays and check-in date windows, pagination, caching and status/empty states.
- [ ] **L06** Verify list and component grades, report source, scheduled comparison, change notifications and explicitly enabled mocked callback.
- [ ] **L07** Navigate course/activity/submission; verify attachment permission, preview/marks, downloads and progress, cancel/partial failure, cached reopen and replay fixture.
- [ ] **L08** Filter the university directory with server dictionary choices, verify paging and class/time/capacity fields.
- [ ] **L09** Verify registration readiness and all S01-S19 checkpoints.
- [ ] **L10** Exercise pending/completed evaluation, draft edit, batch results, confirmed submit and permitted/denied recall using mocks.
- [ ] **L11** Verify original profile fields, portrait missing/available, and account switch without cached identity leakage.
- [ ] **L12** Select years, load/zoom an image, retry a failure, open original and show legitimate term dates.
- [ ] **L13** Verify balance, currency, card metadata, blocked state, signed transactions, empty/missing values and paging.
- [ ] **L14** Mock available/locked slots, multi-slot confirm, existing-order payment and cancellation, price/state/error handling, and refresh after writes.
- [ ] **L15** Verify map and list, floor/campus transitions and permission-bound reserve/swap/cancel/check-in/leave/return using synthetic seats.
- [ ] **L16** Verify direct and alternate-provider fixture modes, multi-building, exact range and full day, zero/unknown seats, cached options and image export.
- [ ] **L17** Verify year selection, fractional score, missing score, total/rating and report status.
- [ ] **L18** Verify multiple subscriptions, include/exclude rules, original article link, persisted unread/read and bulk state, scheduled check and deduplication.
- [ ] **L19** Round-trip ordinary and gateway URLs, verify copy, supported external HTTP(S) destinations and rejection of unsafe inputs.
- [ ] **L20** Verify add/switch/rename/avatar/password editing, removal, QR, image challenge, SMS, canceled challenge and stale result isolation with mocked account data.
- [ ] **L21** Verify keyring/vault, encrypted sessions, restart restoration, disabled keep and explicit clearing with a temporary vault. Real owner credentials stay outside tests.
- [ ] **L22** Verify theme persistence, tray close/reopen/quit, singleton behavior, simulated startup setting, strategy selection, visitor reset and cached/diagnostic settings.

## Additional UI and regression checkpoints

- [ ] **U01** Trigger synthetic success, server error, completion and cancellation from normal entry points. Verify one lower-right notice per outcome, countdown, pause on interaction, keyboard dismissal and readable long details in both themes. Undo a local change and verify restored data. Prove a delayed sensitive action canceled before dispatch makes zero provider writes, including a deadline race. Prove a sent or uncertain write never offers unsupported Undo. When a mocked compensating operation is allowed, verify confirmation, exact target and result.
- [ ] **U02** Verify the custom calendar in light/dark and compact layouts. Choose a future date and exact time such as 15:00:07 in Asia/Shanghai, save, reopen and assert the persisted instant and scheduler match. Verify optional end, invalid end, keyboard navigation and Cancel. Use dynamic category/nature/classification choices, disabled categories and account/batch changes. A user must be able to choose all supported options without guessing text or codes.
- [ ] **U03** With All available categories, turn on Open seats only and Hide conflicts simultaneously. Fixture data must include zero matches in the default category and first pages and valid matches in another category or later page. Assert exact section IDs, deduplication, surviving parents, flag precedence, no false zero when a page fails, and correct results with each filter by itself. Report root cause and regression evidence.
- [ ] **U04** Measure input-to-visible-update and completion before/after for light/dark, accent, and both sidebar directions. Use many catalog rows and several loaded pages. Verify next-paint sidebar feedback, no wait for an old-theme overlay, unchanged selection/scroll/filter values, no new service fetch, persisted final setting after rapid toggles, and correct behavior with reduced motion.

## Owner-only verification

- [ ] Leave an explicit owner checklist for authenticated reads across relevant sites, session restoration, scheduled keep-alive, current batch support, server error wording, and any deliberately authorized test write. Report pending live checks separately from the offline result.
