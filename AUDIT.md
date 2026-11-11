# Feature audit at handoff

Baseline A is the full registration design and its four addenda. Baseline B is the earlier Windows distribution. The distribution's registration page only connects and signs in. A later source implementation contains the expanded registration design. Compare the new English workspace separately against both baselines.

**Status vocabulary**: implemented means the feature is wired in the current English application; partial means the listed gap remains; missing means the current application has no usable implementation. Live reads below were verified in the previous private workspace. They are historical evidence for the baseline, never test inputs for this handoff. Current tests are offline.

## A. Registration design

| ID | Feature | Current status | Remaining work |
|---|---|---|---|
| S01 | Configurable vacancy interval | Implemented | Preserve 15-second default and 1-3600 second range. Show observed interval and last scan. |
| S02 | Live executor progress and stage timing | Partial | Current activity reads wait for the execution lock. Stream events during a running task, show completed and total counts, and persist expandable per-run history. |
| S03 | Explicit live enrollment-path test | Missing | Queue Test checks processing state and selected results only. Keep that as connection check. Add an independently confirmed, single real submission for the owner's use through the common executor. |
| S04 | Keep awake | Partial | Controls default on for both task types. Armed future tasks currently acquire the Windows sleep inhibitor too soon. Scope acquisition and release to eligible active work. |
| S05 | Business authentication | Implemented, live read verified | Preserve CAS, CAPTCHA, SMS, business token bootstrap, exact account identity and active batch. |
| S06 | Catalog navigation and freshness | Partial | Dynamic server categories and manual refresh exist. Add visible category choices, round availability and reasons, account, term, batch, data timestamp and stale-response protection. |
| S07 | Catalog filters and pagination | Partial | Keyword, category, credit range, open seats and conflicts exist. Restore original per-category options and sorting. Apply local credit predicates across the complete paginated result. |
| S08 | Search history and named presets | Missing | Persist recent successful queries, deduplicate them, scope by account and batch, and support named filter presets. |
| S09 | Course information, sections and capacity | Partial | Restore department, nature, classification, hours, book and lab requirements, section details, remaining seats and authoritative full status. Support grouped regular courses and flat general education sections. |
| S10 | Favorites and multiple plans | Partial | Add course-level favorites, ordering, alternative sections, capacity changes and copy-to-task. Isolate by account, term and batch. |
| S11 | Vacancy watch | Partial | Single-section monitoring and executor are wired. Add ordered alternatives, deduplicated queries, rate limits, success/failure continuation and reconciling state after wake or interruption. |
| S12 | First-stage preferences | Partial | Local rank drafts exist. Add duplicate and conflict checks, ordering and export. Keep remote submission and exchange gated pending first-stage verification. |
| S13 | Scheduled registration queue | Partial | One queue with priority, automatic same-course alternatives and limits exists. Add multiple plans, editable groups, per-error actions, preflight and effective ordering. |
| S14 | Enrolled courses | Implemented, live read verified | Preserve aggregation and exact class-ID deduplication. Complete round, rank and selection status columns. |
| S15 | Withdrawal and history | Partial, history live read verified | Respect permission and confirm the exact section. Add time and operation filters, complete historical fields and linked refresh after confirmed removal. |
| S16 | Schedule preview | Partial | Currently shows either confirmed courses or one plan. Add combined layers, candidate sources, conflict reasons, added credits and original text for unparseable meetings. |
| S17 | Session health and reconnection | Partial | Restore and general keep-alive exist. Add business-level status, last success, duplicate suppression, manual registration activation and bounded opt-in recovery. |
| S18 | Student-level execution and recovery | Partial | Submission, polling and exact membership verification exist. Add persistent operation identity, crash reconciliation and structured audit history without blind replay. |
| S19 | Storage, portability and notifications | Partial | Task scope is account and batch; other lists are account only. Add scoped migration, secret-free import/export with imported tasks paused, system notices and no plaintext credentials in the new workflow. |

## Additional user findings

| ID | Feature | Current status | Required change |
|---|---|---|---|
| U01 | Lower-right countdown feedback and safe undo | Missing as a unified workflow | Move transient result banners and errors to the notification host. Add real Undo or Cancel only where safe and track actual outcomes. |
| U02 | Themed date/time picker and category selectors | Partial | Current stock calendar has limited precision and category is free text. Add themed date/time controls with seconds and provider-driven selectors. |
| U03 | False-empty catalog with both availability filters | Reported by the user | Reproduce and fix All available categories with Open seats only and Hide conflicts. The current blank-category fallback and single-page filtering need specific regression tests. |
| U04 | Delayed appearance and sidebar feedback | Reported by the user | Profile and fix theme/accent and sidebar updates. The current appearance path captures a crossfade snapshot and refreshes all loaded views. |

## B. Original application parity

| ID | Original feature | Current status | Remaining work |
|---|---|---|---|
| L01 | Home, toolbox and navigation | Partial | Restore custom cards, add/remove/reset, drag ordering, pinned features and persisted layout. |
| L02 | Undergraduate and graduate timetable | Partial, undergraduate live read verified | Restore term switching, term start override, lesson details, linked sessions and offline cache. Verify graduate shape offline. |
| L03 | Exams | Core implemented, live read verified | Preserve exam list and restore exam blocks in the timetable and export. Graduate support follows official capability. |
| L04 | Calendar export | Missing | Restore ICS export for classes and exams, optional reminders and calendar time settings. |
| L05 | Attendance and check-in streams | Partial, both live reads verified | Restore attendance within timetable, date filters for streams, status mapping and offline cache. |
| L06 | Grades | Partial | Restore component detail, report-source option, scheduled checks, change notification and configurable callback. |
| L07 | Learning portal | Partial | Restore course navigation, activity details, homework submissions, marks and attachment preview, single and batch downloads, playback/replay and cache. |
| L08 | University course directory | Partial | Restore full term, department, campus, weekday, periods and course-type selectors and complete result fields. |
| L09 | Registration connection | Implemented, live read verified | Preserve actual registration service integration. Full registration scope is S01-S19. |
| L10 | Evaluations | Partial | Restore draft editing, batch operation, completed list, recall where allowed and confirmed write results. |
| L11 | Student profile | Partial | Restore portrait, residential college, program/class, advisor and counselor fields as authorized. |
| L12 | Academic calendar | Partial | Restore native year selector, in-app images, loading, retry and original resource opening. |
| L13 | Campus card | Core implemented | Restore remaining card metadata, transaction types and original details. Test failures, reversals, frozen status and missing fields. |
| L14 | Sports venue | Partial | Restore locked slots, multi-slot reservation, cancellation, existing-order payment, venue caching and payment states. |
| L15 | Library | Partial | Restore campus/floor/area navigation, visual seat maps, reservation, cancellation, check-in, seat swap and mid-visit actions. |
| L16 | Empty rooms | Partial, direct live read verified | Restore campus and multi-building selectors, full-day mode, image export, cache, and the optional alternate data-provider mode. |
| L17 | Fitness | Partial | Restore academic-year options, raw fractional scores, total, rating and report status. |
| L18 | Notices | Partial | Restore multiple subscriptions, include/exclude rules, article opening, persisted read state, bulk marking, scheduled checks and desktop notification. |
| L19 | WebVPN links | Partial | Restore both conversion directions, copy, validation and externally hosted resources supported by the original converter. |
| L20 | Accounts and authentication | Partial | Restore avatar, rename, password editing, QR login, cancellation and account-specific authorization status. |
| L21 | Credential storage and session lifecycle | Core implemented, restart restore verified | Preserve vault and system storage, encrypted session snapshots and keep-alive. Restore safe storage migration, clear session actions and account-cache cleanup. |
| L22 | Desktop and advanced settings | Partial | Preserve theme, accent, tray and single instance. Restore startup toggle, access strategy and diagnostics, cache settings, visitor identity reset and original advanced controls. |
