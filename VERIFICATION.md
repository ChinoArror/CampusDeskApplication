# Verification report

This report covers every ID in CHECKPOINT.md. All evidence is offline: synthetic data, the synthetic selection client and temporary stores, with the process guard blocking external DNS and sockets. No live session, real profile, OTP or real write was used.

Result values follow CHECKPOINT.md:

- **Pass** means the feature is implemented and the listed offline evidence passes.
- **Owner verification pending** means the implementation is complete, offline evidence passes, and only a live check by the account owner remains.
- **Fail** means part of the checkpoint is not implemented or not evidenced. The remaining work is listed.

In fixture mode every write is a **mocked write** to `SyntheticSelectionClient`. A **production write** happens only in the owner's live launcher, through the same `RegistrationService` and executor code.

## Follow-up of 2026-11-11: owner feedback on the delivery

All of this was tested offline with synthetic data. No live session was started, and the owner entry point was not run.

| Report | Cause | Fix | Evidence |
|---|---|---|---|
| Owner-live window does not show the changes | Owner-live and `run.py` share the same window and pages, and the offline registration path already runs `LiveProvider`. Until now, no offline test built the owner window itself. | The owner window is now built by `run_live.compose_window()`: translations, `Workspace`, prompts window, week and screen placement. `main()` calls it after the unchanged owner gate. `--page webvpn` is accepted. | `test_live_window_has_the_new_pages_and_layout_fixes` builds the window through `compose_window` around the synthetic provider. It checks: the owner's wording, the first frame inside the screen, no status bar, Registration queue as the workflow editor, Tools → WebVPN, and catalog filters shown in full. |
| Window opens partly off screen | `run.py` sized the window to 1280×820 and never placed it, so with display scaling the window could reach past the screen or under the taskbar. | `window.place_on_screen()` fits the size to the available area of the screen under the cursor (24 px margin, native frame included) and centers it. `run.py` and owner-live both use it. `--screenshot` still uses the exact size. | `test_first_frame_fits_the_available_screen` (three screen sizes, including a second monitor at an offset) |
| Extra horizontal bar at the bottom | `QMainWindow.statusBar()` was always created, and was empty, because page messages appear as notices. It drew a strip with a top border in windowed and full-screen modes. | The status bar is no longer created. | `test_no_empty_status_bar_strip_at_the_bottom`, and every recaptured window image |
| Crash when the retry switch on a connected Try node is toggled | Every inspector change rebuilt the inspector at once. `QScrollArea.setWidget` deleted the old content, including the switch, while the switch's mouse handler was still running (use after free). With connections present, the freed memory was reused and the app crashed with an access violation. Graph items had the same risk when a port drag rebuilt the scene. | The inspector swaps content with `takeWidget()`, then hides and `deleteLater()`s the old content. It keeps the scroll position for the same node. Scene rebuilds detach the old items and drop them after the current event. | Reproduced before the fix (access violation in `QTest.mouseClick` on a connected node only). `test_s13_inspector_controls_survive_real_clicks_on_connected_nodes` clicks the retry and keep-awake switches twice on three connected nodes and uses a connection combo, with undo. Captures: `outputs/evidence/workflow/workflow-*-connected-node-retry-toggled.png` |
| Catalog filters need a scroll bar | The filter panel sat in a `QScrollArea` whose height came from `sizeHint()`. At 150 % scaling that estimate was short, so a scroll bar appeared and rows were clipped. | The scroll area is removed. The panel is laid out at its full height (fixed vertical policy), and the results list takes the remaining space and scrolls instead. In a compact window: three option filters per row become two; Sort shares the category row; page spacing is tighter; and the details band gives way while the filters are open, if it only holds the selection hint or the window is too short for both. It returns when Filters closes. The category box shows its full name as a tooltip. | `test_ui01_filters_are_fully_shown_without_a_scroll_bar`. It checks no scrolling ancestor, panel height ≥ size hint, every field inside the panel, Apply not overlapped, and the results list kept. It runs at 1280×820, 760×600 and 740×560, with a selected row, and with the five-filter "Courses outside the program". Captures: `outputs/evidence/ui/*-ui01-outside-program-five-filters.png` and `outputs/evidence/ui/scale1_5/` |

**Visual review of the follow-up.** The first pass, an offscreen check at 740×560, showed the five-filter category 2 px short. Moving Sort onto the category row fixed it. The second pass, at native scale and 150 % in both themes, found no clipped rows and no scroll bar on the filter panel. It also found no bottom strip on any page. The retry switch shows its new state after two clicks, and the workflow saved its revision.

This section reports the work from `REGISTRATION_WORKFLOW_PROMPT.md` and `CAMPUS_DESK_UI_WEBVPN_PROMPT_2026-11-11-022545_KST.md`. Each ID below is reported separately. All evidence is offline and uses synthetic data. Fixture writes go to `SyntheticSelectionClient`, and every page was captured from the real window on the native Windows platform.

```powershell
python -B check.py
python -B english_ui\tools\capture_workflow.py outputs\evidence\workflow
python -B english_ui\tools\capture_ui_fixes.py outputs\evidence\ui
$env:QT_SCALE_FACTOR = "1.5"; python -B english_ui\tools\capture_ui_fixes.py outputs\evidence\ui\scale1_5; Remove-Item Env:QT_SCALE_FACTOR
python -B english_ui\tools\capture_registration.py outputs\screenshots
```

**Suite:** `python -B check.py` runs **175 tests, all passing** (about 64 s), with output in `outputs/check-run.txt`. Log lines from an existing original-app test are written in the service's native language; the retained log replaces that text with "[native log text omitted]". The new modules are:

- `english_ui/tests/test_workflow.py`: 26 tests (S13 service, scheduling and execution).
- `english_ui/tests/test_ui_fixes.py`: 24 tests (UI-01 to UI-12, VPN-01, S13 canvas, window frame, owner-window composition).

Five existing assertions changed. Four reflect the new example courses in the catalog fixture. One reflects UI-02: a draft category no longer changes the applied query.

**Icons:** The installed QtAwesome 1.4.2 has no Lucide or Tabler font, so `english_ui/desktop_ui/lucide.py` embeds the Lucide outlines this delivery needs (ISC licence) and renders them with QtSvg in theme colors. Through `icons.LUCIDE`, these new controls use Lucide:

- the sidebar toggle;
- the workflow node types and canvas tools;
- Copy and Open;
- the WebVPN entry.

No Tabler icon was needed. Existing icons elsewhere stay on the Phosphor set already in the app; they were not converted.

### S13: registration workflow — **Pass** offline, owner verification pending

UI entry: **Registration → Registration queue**, which is now the workflow editor. In the catalog, **Add to registration queue** adds the exact section to the preselection pool.

Source files:

- `app/selection/workflow.py`: model, validation, deterministic compiler, plan preview and queue migration.
- `app/selection/workflow_runner.py`: execution, outcome routing, recovery and live node state.
- `english_ui/workflows.py`: the pool, workflow records, arming and the scheduler hook.
- `english_ui/desktop_ui/workflow_editor.py`: pool panel, canvas, inspector and run view.
- `registration_contract.py`: the `pool.*` and `workflow.*` operations.
- Changed files:
  - `scheduler.py`: `tick_hooks` and `awake_hooks`;
  - `automation.py`: the hooks are attached for the scheduler's round;
  - `registration.py`: the executor listener, and test enrollment now accepts pool sections;
  - `registration_fixture.py`: MATH-101 sections A and B, HIST-205 section 01, and per-section outcomes.

| Acceptance checkpoint | Result | Offline evidence |
|---|---|---|
| The pool is a local save before the round opens. Duplicates collapse, and other accounts and rounds are handled. | Pass | `PoolTests`: with `canSelect=0`, adding sections sends no write and a duplicate collapses. A second account sees an empty pool. After a round change, entries show **Other round**, the canvas reports "saved in round …" at the node, and arming is refused. |
| Create, rename, switch, save and reopen two workflows; migrate the old queue unarmed | Pass | `test_two_workflows_create_rename_switch_save_and_reopen` reopens the workflows through a new provider over the same store. `test_existing_queue_migrates_to_unarmed_workflow` keeps the order A, B, HIST-205 and migrates once. Each record stores format, version, account, term, round, revision, nodes with positions, edges and schedule. |
| The example is built on the canvas, edits survive a reopen, and invalid graphs are caught before arming | Pass | `CanvasTests.test_s13_example_is_built_on_the_canvas_and_survives_reopen` uses the same page calls as mouse, keyboard and drag-and-drop editing: add from the pool, connect ports, **Add alternative section**, undo and redo, keyboard Delete, and a node move that is saved. `test_validation_catches_ports_branches_sections_and_cycles` covers an invalid port, a missing required branch, a missing section and a cycle. `test_s13_blocking_checks_disable_arm` shows the checks in the Plan tab and on the node badge, with Arm disabled. |
| Fake clock: second-level campus time on a device in another zone; early arming, changed round, missed start, wake, deadline, Stop and keep-awake release | Pass | `SchedulingTests` covers: armed one hour early; nothing at 09:00:06; the run at 09:00:07 Asia/Shanghai, stored as 01:00:07 UTC, with `TZ=America/New_York`; a closed round waits and then expires; a changed round pauses; a start missed by 300 s needs **Start late**; keep-awake is off 20 min before, on inside the 10-minute lead window, released on disarm and on completion, and the scheduler stop leaves power off. The wake case is in `test_restart_recovers_without_resending`. |
| A full → B verified → next course; A verified → B skipped; conflict, credit, busy, session loss, uncertain; at most one request in flight | Pass | `ExecutionTests`: path `a, b, h, done` with `max_in_flight == 1`, and path `a, h, done` with B skipped. A conflict follows its edge to End: review schedule. An unconnected credit rejection pauses. Busy waits, reconciles and retries once. Session loss pauses with no write. An uncertain result pauses, then Resume reconciles without resending. Stop lets the in-flight request finish and verify, and sends nothing new. |
| Restart recovery does not resend, progress is visible while a request runs, and Dry Run never writes | Pass | `test_restart_recovers_without_resending`: after a crash with A in flight, recovery reads the processing state and the enrolled list, marks A verified and pauses with no write. Resume sends only HIST-205. `test_stop_blocks_new_submissions_but_verifies_the_one_in_flight` reads `workflow.run_state` without the provider lock while A is submitted. `test_dry_run_never_writes` uses the last observed seats, so A is full and the path goes to B, with no writes. |
| Full suite and captures of pool, graph, validation and active run at desktop and compact in both themes | Pass | `outputs/evidence/workflow/workflow-{light,dark}-{desktop,compact}-{pool-and-graph,validation,dry-run,active-run,finished-fallback-run}.png` (20 images). |

**How the UI maps to the executor.** Each Try Section node gets its own executor listener. The executor's recorded phases set the node state and timings:

| Executor phase | Node state | Timing |
|---|---|---|
| `submit_started` | **Submitted** (the run is saved before the request is sent) | — |
| `submit_response` with code 1 | **Processing** | adds `duration_ms` to Submit |
| each `status` | **Processing** | adds `duration_ms` to Poll |
| `verify` | — | adds `duration_ms` to Verify |
| final step result | **Verified**, **Rejected** with its outcome port, or **Uncertain** | Total is the executor's `total_ms` |

The canvas shows the active node with a glow and the taken edges in the accent color. Each node card shows its state and total. The Run tab lists "Submit · Poll · Verify · Total" per node. The same events reach Execution activity through the shared activity journal, which `test_full_first_section_takes_the_fallback_and_verifies_the_exact_id` checks with the "Exact verification" stage for `math101-b`. The existing **Test enrollment** and **Check connection (read-only)** actions are under **Checks** in the editor.

**Owner-only checks:**

- Classify the live full, conflict and credit messages. They use the existing escaped native constants.
- Arm one real workflow in an open round and compare its timings with the activity view.
- Confirm Windows keep-awake around a real start time.

**Visual review.** Two passes over the captures found four problems, all fixed before the final set:

1. The first nested-picker capture used a screen grab, which picked up content outside the app. Those images were deleted, and the picker is now composed from the app's own window renders.
2. In the compact catalog, the filter body overlapped the new Apply/Reset row once the general-education filters loaded. The body now shrinks first, and `test_ui01` asserts there is no overlap.
3. The run timeline cut off the node timings in the narrow inspector. Timings are now two lines under each node.
4. The pending-filter note was cut off at compact width. It is now shorter.

### UI-01: catalog filter layout — **Pass**

- **Entry:** Catalog → Filters.
- **Source:** `views.py` `_build_filters`, `_toggle_filters`, `_layout_options` and `_fit_body`. Apply and Reset sit in `filter_footer` below the panel. After the follow-up, the panel has no scroll area and is always shown in full.
- **Evidence:** `test_ui01_filters_are_fully_shown_without_a_scroll_bar`, plus captures at desktop and compact in both themes:
  - `outputs/evidence/ui/*-ui01-filters-all-categories.png`;
  - `outputs/evidence/ui/*-ui01-outside-program-five-filters.png`;
  - `outputs/evidence/ui/*-ui02-general-education-*.png`;
  - the same at 150 % scaling in `outputs/evidence/ui/scale1_5/`.

### UI-02: draft versus applied filters — **Pass**

- **Entry:** Catalog → Filters.
- **Source:** `views.py`:
  - `draft_query`, `applied_query`, `has_pending_filters` and `_sync_pending`;
  - `_category_changed` no longer edits the applied query;
  - dependent filters and sort are restored from the applied query.
- **Behavior:** pending edits show "Changes not applied yet. Choose Apply." and a primary Apply button. Rows, pages, count and the context summary all come from the applied response. Older responses are dropped by the request generation check.
- **Evidence:** `test_ui02_draft_differs_from_applied_until_apply` reproduces the old mismatch with the multi-category fixture. Selecting General education changes nothing until Apply. After Apply, the request carries `XGXK`, every row is `XGXK` and the meta scope is `["XGXK"]`. Reset followed by both availability filters keeps `gen-43-1` (a later general-education page) and `pe120-1` (another category). Groups are built only from matching rows, so a group is never empty. The dependent-reset test now asserts the draft and applied semantics.

### UI-03: checkbox focus ring — **Pass**

- **Source:** `widgets.py` `CheckBox`. The `INSET` of 3.5 px moves the box so the 1.5 px ring, drawn 2.5 px outside it, stays inside the widget.
- **Evidence:** `test_ui03_checkbox_ring_fits_at_the_left_edge` checks a box at x = 0, focused with Tab and toggled with Space, checked and unchecked. Captures: `*-ui03-checkbox-focus-{checked,unchecked}.png` (3× zoom, both themes).

### UI-04: switch labels and alignment — **Pass**

- **Source:** `widgets.py` `Switch`. The On and Off words are no longer drawn, and the track is always followed by its label. `on_text` and `off_text` stay accepted for compatibility.
- **Accessibility:** the native check box role, name, checked state and Space key are unchanged.
- **Evidence:** `test_ui04_switch_has_no_state_words_and_stays_accessible` and `*-ui04-ui11-settings-session.png`.

### UI-05: main display focus styling — **Pass**

- **Source:** `theme.py`. The outer focus border of trees, tables and pickers stays neutral. The current item gets a hover tint, and a selected focused item gets an accent underline. `schedule.py` no longer draws an accent frame on focus.
- **Evidence:** `test_ui05_no_outer_focus_ring_on_content_views`.

### UI-06: compact notifications — **Pass**

- **Source:** `notifications.py`:
  - width 320 px, tighter margins and a stronger shadow;
  - the countdown takes elapsed time from `QElapsedTimer`, repainted every 16 ms on a 0–10000 scale.
- **Source:** `views.py`: a verified enrollment shows **Enrollment confirmed** with "MATH-101 Calculus I · Section B" and a secondary **Withdraw…** that opens the existing confirmation.
- **Evidence:**
  - `test_ui06_compact_notice_counts_down_continuously`: a 37 ms step moves the bar by exactly 37 ms.
  - `test_ui06_verified_enrollment_title_course_and_secondary_withdraw`.
  - Recording `outputs/evidence/ui/ui06-countdown.gif`, with per-frame timing in `ui06-countdown-timing.txt`.
  - `*-ui06-notice-{enrollment-confirmed,error,actionable}.png`.

### UI-07: catalog load feedback — **Pass**

- **Source:** `views.py` `fetch` and `_empty_text`. The banner is the only place that shows the cause; the duplicate toast is gone. An unexpected failure shows an error with one **Try again**. A closed category shows a warning with no retry, and the empty state is concise.
- **Evidence:**
  - `test_ui07_closed_category_is_one_quiet_message` replays the closed minor-program response. All categories then return rows again, and the existing service test `test_closed_minor_program_preserves_other_categories` still passes.
  - `test_ui07_unexpected_read_failure_is_an_error_with_one_retry`.
  - `*-ui07-closed-category.png` and `*-ui07-read-failure-retry.png`.

### UI-08: date and time picker — **Pass**

- **Source:**
  - `chrome.py` `ModalPanel.showEvent`: a panel nested over another panel adds no shade and centers on the outer card.
  - `datetime_picker.py`: `YearList` replaces the editable year box, and `DateTimePanel.select_today` keeps the hour, minute and second.
- **Evidence:** `test_ui08_nested_picker_has_no_shade_year_list_today_and_cancel` covers the year list (2032), Today in Asia/Shanghai with 10:11:12 kept, the +08:00 offset, and Cancel keeping the previous value. Screen captures from `capture_registration.py`:
  - `outputs/screenshots/*-datetime-picker-nested.png`;
  - `outputs/screenshots/*-datetime-picker-year-list.png`.

### UI-09: course, timetable and registration details — **Pass**

- **Source:** `english_ui/desktop_ui/details.py` (`detail_tags`, `meeting_tags`, `FlowLayout`) and `views.py` `DetailBand`. Tags are a title and short items such as "MATH-101 · Section A", "Monday · Periods 3–4 · Room 301 · Weeks 1–16" and "4 credits". IDs, raw round codes, field prefixes and "Not set" are omitted, and rows keep every identifier.
- **Evidence:** `test_ui09_tags_replace_key_value_dumps` covers two meetings and checks that hidden values are absent. Capture: `*-ui09-ui12-groups-and-details.png`.

### UI-10: sidebar toggle — **Pass**

- **Source:** `chrome.py` `sync_sidebar_toggle` and the title-bar style. It uses Lucide panel-left-close or panel-left-open, a rounded 32×24 hit area with hover, press and focus states, and the names "Collapse sidebar" and "Expand sidebar" with Ctrl+B in the tooltip.
- **Evidence:** `test_ui10_sidebar_toggle_states` and `*-ui10-toggle-{expanded,collapsed}.png`.

### UI-11: account and session settings — **Pass** offline, owner verification pending

- **Source:** `shell_pages.py` `add_session_settings`. The credentials explanation is full and wraps. A labeled **Keep-alive interval** row sits directly under "Keep sessions active in the background" and is enabled with it. The configured value is preserved.
- **Evidence:** `test_ui11_keep_alive_interval_sits_under_its_switch` and `*-ui04-ui11-settings-session.png`. The owner launcher builds this section with the real configuration.

### UI-12: course group summaries and availability — **Pass**

- **Source:** `views.py`:
  - `section_state`, `group_counts`, `group_summary` and `flag_overrides_counts`;
  - the group row spans the table, so its counts are never cut off.
- **Precedence:**
  - Each section is counted once, in the order full, conflicting, unknown, available.
  - The service's `isFull` flag wins over the seat counts.
  - The counts are used only when the flag is missing.
- **Seat numbers:** the numerator is `numberOfSelected` and the denominator is `classCapacity`. The flag is not changed, because there is no evidence of a defect. The service may report open seats while those counts are equal. That row now says so in a tooltip, and the details read "80 of 80 seats taken".
- **Evidence:**
  - `test_ui12_counts_plurals_precedence_and_flag_over_counts` covers the fixtures for `ma210-1` (flag 0 at 80/80), unknown counts and full plus conflicting.
  - `test_ui12_group_row_spans_and_explains_the_flag`.
  - `*-ui12-flag-over-counts.png`.
- **Owner-only:** confirm on the live site how often `isFull` is refreshed compared with the counts.

### VPN-01: Tools → WebVPN — **Pass** offline, owner verification pending

- **UI entry:** Tools → WebVPN. Access links stays the resource directory and now lists the WebVPN portal.
- **Source:**
  - `english_ui/webvpn.py`: `WebVpnCodec`. It uses the legacy `getCiphertext` and `getPlaintext` helpers and the same URL layout as `getVPNUrl` and `getOrdinaryUrl`.
  - `english_ui/desktop_ui/webvpn_page.py`.
  - The `webvpn.encode` and `webvpn.decode` operations: `live.py` `convert_webvpn` and the contract.
- **Behavior:**
  - Scheme, port, path, query and fragment are kept, including nested URLs in query values.
  - Errors are clear and never repeat the pasted text. They cover an empty input, a missing scheme, an unsupported scheme, user info, a bad port, the wrong gateway and a damaged encoded host.
  - Failed conversions clear the stale output.
  - Each field has a Copy button with a "Copied" confirmation.
  - Open is enabled only for an unedited result and calls the opener only on click.
  - Nothing is stored or logged, and the fixture uses the synthetic gateway `webvpn.campus.test`.
  - The converter help from the legacy tool is restored in English, including its pointer to the webvpn-dlut project.
- **Evidence:**
  - `test_vpn01_legacy_compatibility` shows byte-for-byte equality with `getVPNUrl` and `getOrdinaryUrl`, and round trips.
  - `test_vpn01_generate_decode_copy_and_explicit_open` covers both clipboards and a mocked opener.
  - `test_vpn01_invalid_input_clears_stale_output`.
  - `*-vpn01-webvpn-{converted,error}.png` at desktop and compact in both themes.
- **Owner-only:** open one generated address through the real gateway.

## How to reproduce

```powershell
python -B check.py
python -B run.py
python -B english_ui\tools\capture_registration.py outputs\screenshots
python -B english_ui\tools\profile_appearance.py --rows 3000 --repeat 5
```

`check.py` and `run.py` run inside `handoff_guard.install()`: a temporary profile, an empty keyring, and an audit hook that refuses non-loopback DNS and sockets. Set `CAMPUS_DESK_TEST_VERBOSITY=2` to list each test.

## Architecture of this delivery

Registration now has one implementation used by both entry points:

- `english_ui/registration.py`: `RegistrationService` (catalog scan, context and dictionaries, history and presets, activity journal, write journal, test enrollment, results, preview, health). `LiveProvider` delegates registration operations to it.
- `english_ui/registration_fixture.py`: `SyntheticSelectionClient`, with the production `SelectionClient` method names, raw wire keys and codes, plus delay and outcome injection. `FixtureRegistrationRouter` sends registration operations through the real `LiveProvider` → `RegistrationService` → `SelectionAutomation` → scheduler → executor path, and everything else to the generic fixtures. `run.py` uses this router.
- `english_ui/registration_contract.py`: contract extension `registration-1.1`. It adds operations and optional fields only. One deliberate widening: catalog `capacity`, `enrolled` and `credits`, and enrolled/withdrawal `credits`, accept null, so a missing number stays unknown instead of becoming zero.
- `app/selection/scheduler.py`: keep-awake eligibility, a shared query rate limit, per-tick query deduplication, observed interval, and wake-gap handling.
- `app/selection/meetings.py`: structured meetings with exact week sets (odd, even and lists), rooms and source text, plus `overlaps()` and `unreadable_parts()`. It keeps the legacy keys.
- `english_ui/desktop_ui/notifications.py`: lower-right notices and `DeferredDispatch`.
- `english_ui/desktop_ui/datetime_picker.py`: `ThemedCalendar` and `DateTimeField` / `DateTimePanel`.

## Test totals

`python -B check.py`: **123 tests, all passing** (about 58 s), from a clean copy as well. This was the total for the earlier delivery; the current total is in the 2026-11-11 section above.

| Module | Tests | Scope |
|---|---|---|
| Existing suite (`test_gateway`, `test_live_regressions`, `test_wire_response`, `test_workspace`, `test/app/*`) | 76 | Unchanged except four `test_workspace` assertions moved from the inline banner to the notice (U01 changes where outcomes appear), and two submissions that now call `.fire()` on the Cancel window |
| `english_ui/tests/test_registration.py` | 28 | U03, S01-S19 service behavior |
| `english_ui/tests/test_ui_extensions.py` | 15 | U01, U02, U03 page, U04, live activity, stale responses |
| `english_ui/tests/test_offline_guard.py` | 4 | Network guard, sandbox and owner gate |

## Entry and safety

| Checkpoint | Result | Evidence |
|---|---|---|
| Full suite | **Pass** | 123/123 tests. Output in `outputs/check-run.txt`. |
| Clean copy, blocked network, owner gate | **Pass** | A copy without `.venv`, `outputs` or caches ran `check.py` (123 OK) and `run.py --screenshot`. `test_offline_guard`: external DNS and socket raise `PermissionError`; loopback works; the profile is a temporary sandbox with the null keyring; `run_live.main()` exits with code 2 without `--owner-live`, with the flag but no owner variable, and even with both inside an offline sandbox. |
| CJK, secrets and artifacts scan | **Pass** | A background scan found literal CJK in three files written during this delivery: the parser constants, the redaction marker and one test input. They were converted to `\uXXXX` escapes, and a rescan finds none in any `.py/.md/.json/.txt/.toml` file. No real tokens, cookies, passwords, private keys, HAR/LWP files, databases or logs. The only token-like values are placeholders (`synthetic-token`, `memory-token`), `uv.lock` hashes, and pre-existing opaque `ZBDM` codes in `jwxt/templates`. Synthetic student numbers only (`S-0000`, `S-20300001234`). |
| Native Windows pages and chrome | **Fail** (partly verified) | 64 fixture-only screenshots on the native Windows platform: 16 states × desktop 1280×820 / compact 760×600 × light/dark (`outputs/screenshots`). They show the custom title strip, collapsible sidebar, footer Accounts/Settings, rounded modal panels and the themed calendar. **Not verified:** absence of a console-window flash in a packaged build, and window centering on first start. |

## Registration

| ID | Result | UI and provider path | Offline evidence | Owner-only check |
|---|---|---|---|---|
| S01 | **Pass** | Vacancy watch dialog → `watchlist.update` → `automation._watch` → store; `SelectionScheduler.tick` records `last_scan_at` and `observed_interval_seconds`; the list shows both. | `test_s01_interval_range_persistence_and_fake_clock`: 1/15/3600 persist; 0 and 3601 rejected by the contract; with a 40 s interval a fake clock scans at 0, 40, 80 and 120 s; observed interval 40; timestamp shown. | Observed interval on the live service. |
| S02 | **Pass** | `activity.list` is served before the provider lock from `ActivityJournal`; the Activity page is a run tree that re-reads every 500 ms while `meta.running`. | `test_s02_progress_is_readable_during_a_slow_write_and_persists` (0.6 s mocked submit: Submit started and Status poll seen while running; durations; 1 of 1; reopen after restart). `test_s02_messages_are_redacted`. `test_activity_tree_updates_while_a_write_runs`. Retention: newest 200 runs per account and round. | Stage timings against the live service. |
| S03 | **Owner verification pending** | Queue → **Check connection (read-only)** (`queue.test` → `check_connection`), and a separate danger action **Test enrollment** (`queue.test_enrollment`) that needs the exact section re-chosen plus an acknowledgement switch. The dialog warns that it sends one real enrollment. It runs the common executor (submit, status polls, exact verification), persists the result, and never withdraws. | `test_s03_check_is_read_only_and_test_enrollment_writes_once`: Check writes nothing; unacknowledged, wrong confirmation, not queued, linked lab without its section, prior enrollment and closed round all send nothing; a valid run makes exactly one mocked write and no delete. | One deliberately authorized real test enrollment on the owner's account. |
| S04 | **Pass** | `SelectionScheduler.eligible_for_keep_awake` / `update_power` / `release_power`; injectable power adapter (`RecordingPower` offline, Windows `SetThreadExecutionState` live). | `test_s04_keep_awake_only_for_active_work`: new watch and queue tasks default on; off persists; future, paused, lost-session, failed, completed, expired and switched-off tasks never acquire; active acquires; auth pause and quit release. Call sequence `[True, False, True, False]`. | Confirm Windows idle sleep is held only while active. |
| S05 | **Fail** | `RegistrationService.connect` / `health_state`: readiness only after a successful business read; `SelectionAuthRequired` maps to `reauthentication`. | `S05ReadinessTest`, `test_s17_health_dedupe_force_and_auth_loss`; existing `test_mfa_signal`. | **Remaining:** offline replays of CAS success, CAPTCHA, SMS, cancellation, expired token and wrong account through the registration bootstrap were not added. |
| S06 | **Pass** | `registration.context` feeds the catalog's category selector (All available categories, disabled items with reasons, read-only university timetable) and its context line (account, term, round, update time, scan completeness). | `test_s06_context_categories_and_reasons`; `test_stale_catalog_response_is_ignored` (a delayed earlier query loses to the later one). | Category names and closed reasons on a real round. |
| S07 | **Fail** | `registration.options` (dictionary-driven selectors), `sort`, a complete paginated scan whenever a local predicate is active. | `test_s07_dictionaries_filters_sort_and_credit_range_across_pages` (TJKC and XGXK dictionaries, a nature filter, a filter rejected under the wrong category, sort by seats with unknowns last, a credit range across more than 3 pages including empty ones). | **Remaining:** year, department and major filters are free-text fields because no dictionary code is known for them, and not every category's filter set was replayed. |
| S08 | **Pass** | Catalog **Recent** and **Presets** menus → `catalog.history` / `catalog.presets` / save / rename / delete; stored per account and round. | `test_history_dedupes_caps_and_presets_survive_restart`: dedupe, cap of 100, rename, restart, account isolation, delete, no secrets. | None. |
| S09 | **Pass** | Catalog tree: grouped courses, flat general education rows, collapsed open/full/conflict/unknown counts, explicit full flag first, details on demand (`catalog.details`). | `test_single_category_server_pages_and_unknown_numbers`, `test_each_filter_alone_and_flag_precedence`, `test_s09_details_on_demand_for_the_exact_section`, `test_genuine_zero_is_kept_and_missing_is_unknown`, `test_u03_page_shows_matches_and_scan_status`. | Field coverage on real sections. |
| S10 | **Fail** | Plans and favorites stored per account and round, with a one-time copy of the older account-wide lists; **Copy to queue (paused)** with round revalidation. | `test_s10_plans_copy_to_paused_queue_and_reject_stale_round`. | **Remaining:** course-level favorites, explicit ordering, alternatives per plan entry, capacity-change indicators, copy to watch. |
| S11 | **Pass** | Watching a second section of the same course appends it as an ordered alternative; one capacity query per course per tick; a shared rate limit; a lost race keeps watching; a wake gap rescans. | `test_s11_ordered_alternatives_dedupe_rate_limit_race_and_wake`; existing scheduler tests for expiry and pause. | Behavior across a real sleep and wake. |
| S12 | **Pass** | Ranked preferences: rank change, warnings (duplicate rank, same course, time conflict), secret-free export through **Plans → Export…**, and permanently disabled **Submit to first stage** / **Exchange preference** with their reason. | `test_s12_preference_checks_ordering_export_and_disabled_remote`. | Remote first-stage submission and exchange stay deliberately disabled until the owner verifies an open first-stage round. |
| S13 | **Pass** (offline; owner verification pending) | Superseded by the registration workflow: Registration queue is the workflow editor (pool, named workflows, canvas, inspector, Arm/Disarm/Stop/Dry run). See "S13: registration workflow" in the 2026-11-11 section. | `test_workflow.py` (26 tests), `test_ui_fixes.CanvasTests`, and the earlier `test_s13_queue_groups_order_window_and_missed_start`. | Live message classification, one armed run in an open round, and Windows keep-awake around a real start. |
| S14 | **Pass** | `enrolled_rows`: round, rank, state, withdrawal permission and reason, merged from the three result endpoints by exact section ID. | `test_s14_results_merge_three_shapes_and_dedupe_exact_section`. | Compare with the official result page. |
| S15 | **Pass** | Withdraw (danger, confirmed, exact section) → executor withdraw with absence verification → linked refresh of history; history filters by date range and operation, with teacher, operator and credits. | `test_s15_withdrawal_denial_confirmation_and_linked_history`; `test_compensating_withdrawal_checks_permission_and_target`. | A real withdrawal only if the owner chooses to. |
| S16 | **Pass** | Schedule preview combines Confirmed, Planned, Watching and Queued layers (each section once), with conflict partners, added credits and unreadable original text. | `test_s16_preview_layers_odd_weeks_overlap_credits_and_unparseable`; `test_native_meetings_with_parity_lists_and_rooms`. | Parsing of real meeting strings. |
| S17 | **Fail** | `registration.health`: reuses a recent business read, can be forced, reports `reauthentication_required` and last success. The scheduler already backs off reconnects. | `test_s17_health_dedupe_force_and_auth_loss`. | **Remaining:** tests for each keep-alive interval (5/10/15/30), a manual registration activation control, and the MFA pause path in the registration flow. |
| S18 | **Pass** | `JournalingExecutor` and `WriteJournal`: every manual, test, watch and queue write gets an operation ID before sending, one write is in flight per student, and `registration.reconcile` resolves pending or uncertain records against the enrolled list without resubmitting. | `test_s18_one_write_in_flight_across_flows` (`max_in_flight == 1`), `test_s18_uncertain_writes_are_reconciled_without_replay`, `test_s18_interrupted_write_is_recovered_after_restart`. | Reconcile once after a real interrupted session, if one occurs. |
| S19 | **Fail** | `registration.export` / `registration.import` (version 2; version 1 accepted), imported tasks paused, round mismatch rejected, account isolation. Desktop notices are forwarded to the tray in the owner launcher. | `test_s19_export_import_paused_isolation_and_rejection`. | **Remaining:** tests for encrypted vault storage and the safe-migration refusal path, a local notification test, and a test of the account-wide list migration. |

## Additional UI checkpoints

| ID | Result | Implementation | Evidence |
|---|---|---|---|
| U01 | **Pass** | One `NotificationHost` in the lower-right corner, kept clear of the page's bottom action row. Each notice has a title, detail, severity, countdown bar and Dismiss; Details for long text; it pauses on hover or focus; Esc dismisses it; it coalesces by key; at most 4 are shown; a pending state never claims success. Action outcomes moved off the page banner (list-load errors and verification steps stay inline). **Undo** restores the exact removed favorite or preference (`lists.restore`). **Submit enrollment** waits 5 s with **Cancel** (`DeferredDispatch`): cancel and dispatch are mutually exclusive, and account changes and quitting cancel it. A verified enrollment offers only **Withdraw…**, after a fresh permission read and a separate danger confirmation. Uncertain writes offer **Open activity** only. | `NotificationTest` (5 tests): one notice per outcome, countdown, hover pause, Esc, Undo restores the exact record, long details, zero writes after Cancel, deadline race in both orders, account change cancels, uncertain write has no Undo, compensation checks permission and target. Screenshots `*-notice-undo.png`, `*-notice-cancel-window.png`, `*-activity-history.png`. |
| U02 | **Pass** | `ThemedCalendar` replaces every stock popup. `DateTimeField` takes typed `yyyy-MM-dd HH:mm:ss` input with arrow keys, plus a panel with the calendar and two-digit hour/minute/second boxes and Apply/Cancel, labeled *Asia/Shanghai (UTC+08:00)*. An invalid end gets a field-level error, and the optional end stays empty. The catalog category selector is provider-driven (All available categories, disabled items with reasons), with dependent dictionary selectors that clear when the category changes. | `PickerAndSelectorTest` (4 tests), including 15:00:07 Asia/Shanghai saved from the dialog and matching the scheduler timestamp; `test_s13_queue_groups_order_window_and_missed_start`. Screenshots `*-datetime-picker.png`, `*-dialog-schedule.png`, `*-catalog-category-filters.png` in both themes and sizes. Captures ran at 150% Windows scaling. |
| U03 | **Pass** | See root cause below. | `test_u03_all_categories_with_both_availability_filters`, `test_each_filter_alone_and_flag_precedence`, `test_page_failure_is_an_error_not_an_empty_result`, `test_u03_page_shows_matches_and_scan_status`. Before replay: `outputs/u03-before.json`. |
| U04 | **Pass** (100 ms aim missed for theme and accent) | Sidebar toggle updates only the rail. Theme and accent apply without a snapshot overlay. The visible page is recolored in place (selection, scroll and filters kept, no re-fetch); hidden pages recolor when shown. The Fusion style is set once. Saves are coalesced (300 ms) and flushed on quit. | `AppearanceSpeedTest` (3 tests); `outputs/u04-before.json` and `outputs/u04-after.json`. |

### U03 root cause

A replay of the original `LiveProvider.catalog` over the same synthetic service (`outputs/u03-before.json`) showed three causes:

1. A blank category fell back to a single category (general education), so the other categories were never queried.
2. Local filters were applied to one server page at a time. The first page held no match, so the page showed "No records" while a Next cursor existed. That is the false empty the user saw.
3. Missing counts became 0, so a section with unknown capacity counted as open.

The fix:

- All available categories now scans every offered, non-read-only category.
- Every page is read whenever a local predicate is active.
- Sections are deduplicated by teaching-class ID.
- Both predicates apply to the same section, and the explicit full flag wins over counts.
- Unknown availability is excluded under Open seats only and counted (`meta.unverified`).
- A failed page is a retryable `incomplete_read` error, never an empty result.

In the fixture, the correct result is `cs201-2, ma210-1, ar150-1, gen-43-1, pe120-1`.

### U04 measurements

Measured on Windows 11 (10.0.26300), Python 3.13.15, native platform, logical DPI 144 (150%), device pixel ratio 1.0 in capture mode. The catalog had 3,000 rendered rows; the Activity, Catalog, Enrolled, Queue and Weekly pages were loaded. Values are medians of 5 repeats, input to first frame without an old-theme overlay.

| Action | Before: visible | Before: overlay | After: visible | After: overlay |
|---|---|---|---|---|
| Light/dark | 772 ms | 424 ms | 173 ms | 0 |
| Accent | 759 ms | 400 ms | 221 ms | 0 |
| Sidebar (either direction) | 746 ms | 390 ms | 11 ms | 0 |

Before, scroll position was lost. After, selection, scroll and filters are kept. Neither run made any list fetch.

The remaining theme and accent time is Qt re-applying the application stylesheet (about 130 ms in `setStyleSheet`). Reaching 100 ms would need a theming approach that avoids a whole-application stylesheet change.

## Original application parity (L01-L22)

**Fail for every L item.** This delivery concentrated on the registration contract (S01-S19) and the mandatory U01-U04. L01-L22 were not implemented, beyond what already existed and the shared improvements:

- notices and the themed calendar apply on every page;
- unknown numbers stay unknown in the new extension fields.

L09 (registration readiness and all S checkpoints) is **Fail** because S05, S07, S10, S17 and S19 are incomplete. S13 now passes offline (see the 2026-11-11 section). The remaining work for each L item is the "Remaining work" column of AUDIT.md section B, unchanged.

## Owner-only verification (pending live checks)

These are separate from the offline results above. Use OWNER_TEST.md to launch.

1. Sign in, then confirm registration readiness only after a business read: account label, term, round, category list and closed reasons.
2. In the catalog, choose All available categories with Open seats only and Hide conflicts, and compare the exact section IDs and counts with the official site.
3. Check that dictionary filters and their labels match the site for at least two categories.
4. Check the enrolled list (round, rank, state, withdrawal permission) and the withdrawal history fields and wording against the official pages.
5. Restart once and check session restoration and encrypted storage.
6. Let one keep-alive interval pass, then use the registration health check.
7. Confirm Windows keep-awake is held only while an eligible task is active.
8. Optional, and only if you deliberately authorize it: run one **Test enrollment** on an exact section you choose. It is a real enrollment and stays in place. Check its stage timings in Execution activity.
9. Keep first-stage remote submission and exchange disabled until an open first-stage round has been verified.
10. Do not share screenshots that contain identity, credentials or session artifacts.
11. Registration workflow (S13): build a small workflow from real pool sections, check the plan preview, and arm it only for a round you intend to use. Compare the node timings with Execution activity, and check that the live full, conflict and credit messages take the configured edges.
12. WebVPN (VPN-01): generate the WebVPN address for one campus page you use, choose Open, and confirm it loads through the gateway. Decode one address copied from the browser.
13. Account settings (UI-11): check the credentials explanation against your storage setting, and change the keep-alive interval once.
14. Owner window (follow-up): on your own display, confirm the window opens fully on screen with no strip at the bottom. Open Catalog → Filters for a category with many filters and check that every row shows without a scroll bar. In Registration queue, toggle the retry switch on a connected Try node; this edits a draft only and sends nothing.
