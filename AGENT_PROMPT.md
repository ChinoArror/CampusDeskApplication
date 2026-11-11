# Implementation prompt

You are working in the supplied Campus Desk application folder. Read this file, AUDIT.md, REQUIREMENTS.md, SOURCE_GUIDE.md, DATA_CONTRACT.md, and CHECKPOINT.md before editing. Implement every incomplete feature in AUDIT.md, preserve behavior already implemented, and return a checkpoint-by-checkpoint verification report with source references and test evidence. A visible control, mock-only implementation, placeholder page, or successful build does not count as a finished feature.

## Operating boundaries

- Work in this copy. Keep the English desktop UI and its visual language, theme controls, accent, compact title strip, collapsible sidebar, pinned Accounts and Settings, and frameless dialogs. New pages should use the existing typography, tokens, icons and components.
- Keep code, UI labels, documentation, test fixtures and retained caches free of literal Chinese text. Keep authentic upstream values intact at runtime. Where a wire field or parser must match native text, keep the existing escaped constants or compare stable identifiers.
- Do not start a live session, read a real profile or browser store, send an OTP, make external service requests, or exercise any real write. Do not invoke the owner-only entry point. Use `python -B run.py` and `python -B check.py` with generated data, mocked responses or loopback services. The account owner will perform live verification.
- Keep credentials, cookies, tokens, student identifiers and original response captures out of fixtures, screenshots, logs, exports and commits. Use the existing provider abstraction. Keep real adapters wired through the same interface that tests exercise.
- The design intentionally reserves remote first-stage preference submission and exchange until the owner can verify an open first-stage round. Fully implement the local draft workflow and clear disabled states. Finish all other checkpoints. Report any unresolved dependency with its exact reason and remaining work.
- Keep scope to the application. Carry implemented features through their normal UI entry points and maintain compatibility with existing account settings and local records. Use existing service clients, persistence and executor code before creating parallel implementations.

## Additional mandatory UI work

Complete U01-U04 in REQUIREMENTS.md and CHECKPOINT.md as part of this delivery. Move routine operation outcomes to lower-right countdown notifications with safe Undo or Cancel where supported. Replace the default calendar popup and enable precise scheduling. Use real category and filter choices from the provider. Reproduce the false-empty catalog bug with no selected category and both availability filters enabled. Profile and fix the delayed theme and sidebar changes. Show the failing behavior in a synthetic replay or a source trace, and record after-fix evidence. Use only offline data and keep the existing English design system.

## Delivery

Supply the modified source, offline run instructions, evidence for every checkpoint, and screenshots of representative Windows pages at desktop and compact widths in both themes. For each checkpoint give its ID, result, the implemented UI and provider path, the offline test or manual replay, and the owner-only verification still pending. Distinguish a mocked write from a production write. Include complete tests for restart persistence, changing accounts or batches, stale responses, authorization loss, uncertain writes, cancellation, and real-time progress during a slow mocked operation. Run the full existing suite after your changes.
