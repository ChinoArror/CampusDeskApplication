# Owner review — vacancy watch, activity, and student services

Status: requirements and gap audit for approval. Date: 2026-11-11. Target: C:/Users/Qwer/Desktop/application. Reference executable: C:/Users/Qwer/Desktop/Rea/mytoolbox/dist/MyToolbox/MyToolbox.exe.

## Evidence and limits

All eight supplied screenshots were reviewed. Both running desktop applications were restored and brought into view. Window capture was affected by display scaling and foreground overlap, so the captured window images are excluded from the evidence set. Functional comparisons below use the supplied screenshots and the corresponding legacy UI, service clients, current provider handlers, page definitions, and contracts. A complete authenticated traversal of every legacy service was not completed. Live endpoint availability and successful reservations remain owner-validation items. Source-confirmed gaps and proposed interfaces are identified separately below. Application implementation files were not changed in this audit.

## A. Vacancy watch

The supplied watch screenshot shows configured interval 15 seconds, status Armed, no observed interval, and an old last-check timestamp. A single screenshot cannot establish whether the scheduler stopped or the page stopped updating. The owner's three-minute observation is the incident to reproduce.

Confirmed source findings:
- app/selection/scheduler.py writes last_scan_at and observed_interval_seconds BEFORE the capacity request, so last checked currently represents an attempted scan rather than confirmed completion.
- english_ui/registration.py IGNORED_PHASES explicitly includes watch_scan. Repeated full-capacity scans consequently disappear from Execution activity.
- english_ui/desktop_ui/views.py schedules live refresh only for a live page with meta.running. The watch list does not publish a complete live scheduler heartbeat/status envelope.
- english_ui/automation.py _start returns early for an existing scheduler with the same scope. Investigation must check thread liveness, stop_event, retry_after, authentication pauses, provider-lock delays, and restart restoration before declaring the watcher healthy.
- The watch capacity query can use an old business client. Compare its lifecycle with the previously repaired workflow token-rotation path.
- Current vacancy detection treats isFull values other than string 1 as open. Unknown capacity and non-string flags require a conservative, shared availability normalization rule.

Required behavior:
1. Show configured interval, last attempt, last successful capacity read, next due time, observed interval, latest seat counts, last error, and scheduler heartbeat.
2. Distinguish waiting for start, scanning, waiting for interval, full, vacancy found, submitting, verified, authorization required, retry/backoff, paused, stopped, expired, and unknown result.
3. Refresh while this page is visible without resetting selection, filters, scroll, or task inputs. Background execution continues across navigation and tray close according to existing settings.
4. Diagnose a stalled scheduler and show its reason. Restart/resume must coordinate with any pending write. Keep one student-level enrollment write in flight.
5. Record every capacity scan, including full/no vacancy, failures and skipped scans with reasons. Record successful enrollment only after exact-section verification.
6. Preserve account/term/round scope, start/end windows, opt-in reconnect policy, keep-awake release, and shared query limits.

Acceptance: run a 15-second full-course watch for 180 seconds under a controlled service. With immediate first scan and no delays, accept scans at t=0,15,...,165 (12 scans before t=180). Document the boundary policy if a t=180 scan is included. Each scheduled scan must have a corresponding outcome, timestamps and visible state. Inject slow requests, authentication loss, held provider lock, navigation, tray operation, restart and vacancy races. Explain any observed interval exceeding the configured interval. Use fake time for deterministic boundaries and a separate wall-clock UI observation for responsiveness.

## B. Unified Execution activity

Current activity_rows supports keyword search over the registration journal. It does not provide the requested feature/time filters or an all-history top-level window. The persisted journal is registration-specific and omits watch_scan. Existing run retention limits mean 'all logs' needs an explicit definition of retained history.

Required feature sources include vacancy scans and writes, workflow runs, manual/test enrollment, withdrawals, session activation/keep-alive, queries, student-profile refresh, card/wallet reads, venue and library operations, room searches/exports, fitness queries, notices, and import/export where applicable. Use a source registry so every existing action can declare its feature and operation. High-frequency state polling is a child phase of a run; it should remain inspectable without producing duplicate top-level operations.

The main page shows the latest 50 matching operation records by default. Each row includes time, feature, operation, target, status, elapsed time, and a concise redacted result. The detail panel repeats the feature and shows operation/run IDs, scope, timestamps, transport/business outcome, original redacted message, stage timings, and parent/child links. Preserve scan outcomes even when no seat opens.

Provide feature multiselect, time range, keyword search, refresh, and filter reset. Apply filtering before the 50-row limit. Use a stable timestamp+record-ID cursor. Search retained records, not only the currently displayed rows.

An 'All logs' button opens a separate top-level frameless window in the current design. It has independent search, filters and pagination, displays retained history on demand, and can stay open while the main page changes. Closing it leaves the scheduler running. Account scope and authorized data visibility apply to both windows. Define retention policy and show the earliest retained date. Credentials, tokens, cookies, OTP values, and signed private links must be excluded from log persistence and export.

## C. Student services parity

| Feature | Legacy evidence | Current integration | Required additions / completion standard |
| --- | --- | --- | --- |
| Student profile | Screenshot 150715 and app/ProfileInterface.py | live.py profile maps only name/program/cohort/adviser/status | Photo, student number, sex, grade, campus, academy, department, major, class, schooling length, enrollment date, class teacher and phone, counselor and phone/office. Preserve separate adviser roles, provide refresh and valid missing-value states. Contact actions should use the corresponding displayed contact. |
| Campus wallet | Screenshot 150613 and app/CampusCardInterface.py | Date-range transactions exist; card_details separately exposes balance and pending amount | A coherent card summary plus transactions: identity label, balance, unsettled amount, server transaction count, date range and paging. Reuse card_details instead of inventing a new upstream balance endpoint. Preserve cents/signs, transaction time, merchant/type, balance-after and full raw business descriptions as appropriate. Search all requested pages or state its scope. |
| Campus card details | Current live.py card_details | Balance, pending amount, expiry, status already supported | Link clearly with wallet and share refresh/account state. Preserve card status, type and expiry where legacy client provides them. Missing display integration is distinct from missing HTTP support. |
| Facilities | app/VenueInterface.py and app/venues/venue.py | Flat slot rows, single-slot reserve/cancel adapters | Full venue directory with names, addresses, rules; date selection; available/locked court-time matrix; multi-slot selection and amount/limit summary; booking/CAPTCHA handling where required; separate My orders list/detail/cancel, and explicit payment handoff from returned order. List every venue through pagination, not just the first default venue. |
| Library | Screenshots 150958,151008,151019; app/LibraryInterface.py | Flat seat rows, default first floor, current booking/cancel/check-in; reserve explicitly refuses an existing booking | Campus/floor/area hierarchy, floor overview image and seat image layers, zoom/pan, transformed clickable seat positions, all seat states, area availability counts, breadcrumbs/back. My booking with server-allowed cancel/check-in/temporary leave/return. Support explicit change seat, verify resulting seat and refresh status. Existing book_seat supports swap internally but current reserve handler blocks that path. |
| Room finder | Screenshots 151044,151059; app/sub_interfaces/EmptyRoomInterface.py | One text location, date and period-range result list | Campus selector and multi-building selector from dictionaries, single-date entire-day room-by-period matrix (1–11 with break labels), seat count and availability/occupied/unknown states. Preserve range query, last query settings, cached data with timestamp, and full-table image export. Direct query and legacy proxy mode need separately scoped assessment/configuration; source-only proxy endpoints must be verified before wiring. |
| Fitness | app/FitnessInterface.py and fitness/score.py | Free-text term; adapter keeps only integer item.score and uses it as both value and score | Academic-year selector from available years; complete report summary, measured values and units, scores including fractions, grade/assessment, item-specific detail and untested/missing status. Reproduce 89.5 and non-numeric measurements being dropped by current integer-only adapter. Show the original report fields supported by the client. |
| Notices | app/sub_interfaces/NoticeInterface.py, NoticeSettingInterface.py and notification manager | Source text/date search; default first source; mark-read in memory | Source picker and legacy subscription/rule management, all enabled sources, detail/open original, persistent read state, manual refresh, background polling and desktop notification settings. Carry source ID/link across provider mapping so a row can open its original notice. Mark source availability and fetched timestamps. |

## Screenshot coverage

145333 — interval 15s, Armed, observed interval missing, stale check time. 150613 — card summary, unsettled balance, count, date controls. 150715 — portrait and full profile/contact fields. 150958 — campus-grouped library floor cards. 151008 — floor overview map. 151019 — area image, individual seat positions, states and breadcrumb path. 151044 — room-day matrix and image export. 151059 — multiple buildings selected together. Redacted regions were treated as redacted; no identity values were inferred.

## Approval scope

Review CHECKLIST.md and API_AND_DATA_CONTRACT.md together. Existing service clients should be reused. Proposed provider operation names are an implementation contract for review, not claims that a new school endpoint exists. Complete authenticated parity checks and any unresolved response schemas during implementation, with source/response evidence and explicit uncertainty.

## Updated owner instruction

The account owner authorized this assistant to collect read-only structural observations from their account. Only field/type structures are retained. ANONYMIZED_FIXTURES.json provides independently generated English values. The implementation agent uses local fixtures, applies the same revised UI to both fixture and production adapters, and returns the implementation before the owner requests live integration testing. See AGENT_HANDOFF.md.
