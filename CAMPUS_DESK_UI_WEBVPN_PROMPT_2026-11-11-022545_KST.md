# Campus Desk UI, WebVPN, and Registration Workflow implementation prompt

Issued 2026-11-11 02:25:45 KST (UTC+09:00).

Implement the approved changes in the supplied Campus Desk desktop application. Read AGENTS.md, AGENT_PROMPT.md, REQUIREMENTS.md, AUDIT.md, SOURCE_GUIDE.md, DATA_CONTRACT.md, and CHECKPOINT.md. Keep the current English design system, theme and accent settings, desktop shell, and provider boundaries. Preserve real upstream course titles, names, and messages at runtime. Use Lucide first and Tabler when Lucide has no suitable icon. Keep repository text and retained evidence in English, with synthetic data and no credentials, session artifacts, or real account identifiers.

Run development and verification with local fixtures, mocked clients, or loopback services. Use `python -B run.py` and `python -B check.py`. The account owner handles live login, real campus requests, and any live enrollment or withdrawal checks. Preserve the existing owner-only gate and offline protections.

## Mandatory S13 — ComfyUI-style registration workflow

Read and implement [REGISTRATION_WORKFLOW_PROMPT.md](C:/Users/Qwer/Desktop/application/REGISTRATION_WORKFLOW_PROMPT.md) in full. If the copy has been relocated, open `REGISTRATION_WORKFLOW_PROMPT.md` from the application root. Its editor and execution requirements are mandatory for this delivery.

Build a **ComfyUI-style editable workflow canvas** as the primary Registration Queue editor. Show the preselection pool, named workflows, draggable nodes, typed input and output ports, visible branching edges, node inspector, pan and zoom, and saved node positions. Users must be able to author and run a graph from the canvas. A queue table, static diagram, or read-only graph preview alone does not satisfy S13.

Wire the graph to the existing scheduler and registration executor. Show the active node, traversed branches, confirmed outcomes, and timings for submit, poll, verify, and total elapsed time. The offline demo must exercise both routes for the same course: a verified first section skips its alternative, while a full first section branches to the alternative, verifies the exact section ID, and then proceeds to the next course. Follow the referenced prompt for one in-flight enrollment attempt per student, uncertain outcomes, recovery, scheduling, and offline safety.

## Approved UI fixes and checkpoints

### UI-01 — Catalog filter layout

Let the expanded filter area size to its contents at normal desktop widths. At compact widths, reflow the controls or use a scrollable filter body with `Apply` and `Reset` visible. Show the category selector, helper text, and category-specific filters in full when brought into view. Verify `All available categories` and `General education courses` at normal and compact widths and at elevated Windows display scaling.

### UI-02 — Draft versus applied catalog filters

Make pending edits distinguishable from applied filters. After selecting General education courses and clicking `Apply`, send the matching category and its valid filters, and derive the rows, pagination, category summary, and count from that applied query. Ignore stale asynchronous results from previous queries. Reproduce the earlier mismatch with an offline fixture containing multiple categories. Then reset to all categories and verify that `Open seats only` and `Hide conflicts` together retain eligible teaching sections, including matches from later pages and categories. In grouped results, hide groups with no matching children.

### UI-03 — Checkbox focus ring

Fix the clipped left edge of the focus indicator on checked checkboxes. Provide enough paint space for a single continuous focus ring. Verify checked and unchecked states using Tab and Space in both themes, including a checkbox at the left edge of a layout.

### UI-04 — Switch state labels and alignment

Remove visible `On` and `Off` suffixes from switches. Align the label and switch consistently across settings, account controls, and task dialogs. The knob position and styling should distinguish states, and accessible names, checked states, and keyboard interaction must remain available. Check both states in light and dark mode.

### UI-05 — Main display area focus styling

Remove the full-perimeter focus ring around main tables, trees, timetables, and primary content containers across the app. Retain an intelligible keyboard focus cue at the active row, cell, or control and preserve selected-row styling. Verify that tabbing into and navigating each representative view does not reintroduce the outer ring.

### UI-06 — Compact lower-right notifications

Make notifications compact through narrower bounds and tighter spacing. Use separation, contrast, and a clear boundary so a notification reads as an overlay. Keep long messages readable at compact widths. Animate the countdown continuously using elapsed time, with no visible step changes. Preserve dismissal and existing action behavior. For verified enrollment, use a concise title such as `Enrollment confirmed` and show the human-readable course and section. If withdrawal is available, place `Withdraw…` as a secondary action that opens the existing confirmation flow. Capture a short recording of the countdown and screenshots of success, error, and actionable notifications.

### UI-07 — Catalog load feedback

Present the detailed cause and one clear retry action in a single primary location. Keep the title and empty state concise. Use error semantics for errors, and prevent a duplicate toast when the page already presents the same failure. Replay the known closed minor-program category response and confirm an all-category search still returns the other categories. Separately replay an unexpected read failure and confirm it remains distinguishable and retryable.

### UI-08 — Date and time picker

Remove the oversized rectangular dark area and doubled bottom shadow seen when the date picker opens over the scheduling dialog. Clicking the year should open a selectable year list or grid in place of the editable year and increment/decrement arrows. Add `Today`, which selects and reveals today's date in the displayed time zone while retaining the entered hour, minute, and second. `Apply` commits the new value and `Cancel` preserves the previous value. Check year selection, today, cancel, seconds, time-zone conversion, and the nested dialog in both themes.

### UI-09 — Course, timetable, and registration details

Replace dot-separated key-value dumps with a clear title and compact, wrapping metadata tags. Make human-readable course code, section, instructor, meeting day and periods, room, credits, and relevant task state easy to scan. Combine related values such as `Monday · Periods 1–2`. Use restrained semantic colors and meaningful text. Omit repeated field prefixes, duplicate technical IDs, raw batch identifiers, and incidental `Not set` placeholders from ordinary summaries. Keep underlying identifiers intact for routing and verification. Check long course titles, multiple meetings, and compact layouts.

### UI-10 — Sidebar toggle

Use the appropriate Lucide panel icon and a rounded hit area consistent with the window controls. Show distinct expanded and collapsed states with a meaningful tooltip or accessible label. Verify hover, press, and keyboard activation in both states.

### UI-11 — Account and session settings

Show the full credentials explanation and let it wrap. Place a labeled `Keep-alive interval` field immediately below the background keep-alive switch so it cannot be confused with the tray setting. Preserve the configured interval and check the layout at compact widths.

### UI-12 — Course group summaries and availability

Make section, available, full, and conflicting counts legible without expanding the group. Correct singular and plural forms. Use explicit count wording and a layout that fits instead of truncating the final statuses. Reproduce the observed `Available` label alongside an equal numerator and denominator in the seat count. Check what each number represents, the upstream full flag, and refresh timing. Change status logic only where evidence shows a defect, and document the precedence between upstream flags and count-based fallbacks. Cover unknown and conflicting data with offline fixtures.

## VPN-01 — Tools → WebVPN

Add a dedicated `WebVPN` item under `Tools`. Keep `Access links` as the resource directory. Show `Direct URL` and `WebVPN URL` fields, with explicit actions to generate a WebVPN URL and decode it back to a direct URL. Each field has its own Copy button. Show a compact copy confirmation. Open a validated result in the system browser only after the user explicitly chooses `Open`.

Reuse the existing provider boundary and the legacy `getVPNUrl` / `getOrdinaryUrl` behavior. Check legacy format compatibility. Preserve scheme, explicit port, path, query, and fragment, including nested URLs in query values. Give a clear English error for invalid input, a wrong gateway, or unsupported schemes, and clear stale outputs after validation failures. Keep full pasted links out of persistent history and diagnostic output. Compare the legacy tool's resource links with the current directory. Restore verified converter help on the WebVPN page and general resource shortcuts under Access links.

Verify encode, decode, round trips, both clipboard buttons, invalid input, and explicit opening with a mocked opener. Check the page at desktop and compact widths in both themes.

## Handoff and acceptance

- Report every `UI-01` through `UI-12`, `VPN-01`, and `S13` separately. Include the result, UI entry point, source locations, offline evidence, and any owner-only check still pending. Mark incomplete work explicitly.
- Run the full offline suite. Open the app and capture representative desktop and compact screenshots in light and dark mode, plus targeted evidence for checkbox focus, the nested date dialog, notification timing, the WebVPN page, and the editable workflow canvas.
- For S13, include evidence of editing the graph and of a synthetic run taking the fallback path. Show how the UI maps the active node and request timings to the executor's recorded phases.

