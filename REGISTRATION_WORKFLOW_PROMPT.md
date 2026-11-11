# Implementation prompt — Registration Workflow

Implement a production-ready Registration Workflow in the existing Campus Desk desktop app. The user prepares a pool of teaching sections before second-phase registration or the week-nine add/drop round, builds a workflow, and schedules it to run when the round opens. Use a ComfyUI-style visual graph as the primary editor. Connect the graph to the existing registration executor and show actual execution state on the graph.

Read AGENTS.md, AGENT_PROMPT.md, REQUIREMENTS.md, AUDIT.md, DATA_CONTRACT.md, SOURCE_GUIDE.md, and CHECKPOINT.md first. This prompt details S13 and its dependencies. Preserve existing checkpoints. Inspect english_ui/automation.py, english_ui/registration.py, english_ui/registration_contract.py, and app/selection/ before deciding where code belongs. Reuse the established provider, persistence, scheduler, and executor.

Use the app's English UI, typography, theme tokens, dialogs, and existing icon infrastructure. Use Lucide first and Tabler for missing icons. Preserve real course titles, instructor names, and service messages as received at runtime. Keep source text, synthetic fixtures, and retained artifacts in English. Test with offline fixtures, mocked clients, or loopback only. Use python -B run.py and python -B check.py. The account owner handles live login and real enrollment testing.

## 1. Catalog and preselection pool

- Make **Add to registration queue** on an exact teaching section add it to the **Preselection pool**. For grouped results, pick the section under the course before adding. Adding to the pool performs only a local save. Support preparation before enrollment opens when the catalog is readable.
- Show the course code and name, section, instructor, meetings, credits, category, last observed seats and conflict state, and when those data were fetched. Use exact section identifiers for execution. Preserve account, term, and round provenance. Collapse duplicate additions for the same section in the same scope.
- Let the user search the pool and drag a section into the canvas, or select it from a Try Section node. Mark unavailable, read-only, and stale entries. Preserve drafts when the round changes. Require an explicit, unambiguous section match and renewed validation before using a draft in a different round.

## 2. ComfyUI-style editor

- Provide an overview of named workflows, a searchable pool, a graph canvas, and a node inspector. Support panning, zooming, fit-to-view, dragging nodes, connecting named input and output ports, disconnecting edges, and saving node positions. Provide keyboard-accessible ways to add nodes and configure connections. Include Undo for graph edits.
- Supply **Scheduled Start**, **Try Section**, **Condition**, and **End** nodes. The schedule includes campus-local date, hour, minute, second, and a deadline. Condition nodes use typed, selectable values such as confirmed successes, credits, or known availability. Show when availability or conflict is unknown. Allow explicit edges for outcomes from Try Section. Offer an ordered alternative-section pattern for the same course that the user can build or inspect on the canvas.
- Give ports descriptive labels, show where each edge leads, and highlight the active node and the actual path taken. Preserve legibility in light and dark themes. Show progress in the inspector and the existing Execution Activity view. Reuse the existing lower-right notifications and calendar/time picker where they fit.
- Compile the editable graph into a deterministic execution plan. Validate one start, reachable targets, compatible ports, required fields, unambiguous branches, and absence of cycles. Offer an explicit End path for terminal outcomes. Show blocking diagnostics next to their node or port and prevent arming invalid graphs. Provide a readable effective plan preview that explains normal order and fallback conditions before arming.

Example that must be buildable and runnable in the offline fixture

```text
Scheduled Start
  -> Try MATH-101 / Section A
       Verified success -> Try HIST-205 / Section 01
       Full             -> Try MATH-101 / Section B
                              Verified success -> Try HIST-205 / Section 01
                              Full             -> End: alternatives exhausted
       Conflict         -> End: review schedule
       Uncertain        -> Pause and reconcile

Try HIST-205 / Section 01
  Verified success -> End: completed
  Other outcomes   -> Follow their configured edges or pause for review
```

A confirmed selection for Section A skips Section B. A full Section A takes the configured fallback edge. The user can configure a different destination for conflicts, credit limits, or other definitive rejections.

## 3. Scheduling and execution

- Allow multiple named workflows and schedules. Save account, term, round, graph revision, edges, node positions, and schedule in a versioned local format. Migrate existing queue settings and sections into a reviewable, unarmed workflow. Arming freezes the graph revision and selection scope for that run. Display the run state and expose Arm, Disarm, Stop, and Dry Run as appropriate.
- Interpret the calendar input in Asia/Shanghai and persist the corresponding UTC instant. Display the campus time zone and any different device-local time in the preview. Use the existing scheduler's clock and timing mechanism. Allow planning before enrollment opens. At execution, validate the account, exact section mapping, current round, session, eligibility, and the start/deadline window. If a start is missed, show why and require an explicit user decision before a late start. Enable the keep-awake setting by default for armed or running registration and release it on completion, cancellation, or disarm.
- Run a single control path and use the shared student-level enrollment lock across scheduled, manual, test, and vacancy operations. Each Try Section node resolves one exact section, sends one enrollment request, polls processing state with the existing bounded policy, and verifies the exact section ID in the enrolled list. Advance to the next node only when the outcome is known. Treat an already-enrolled section as verified only after checking the exact ID. Preserve the original business message after redacting sensitive identifiers.
- Route confirmed full, conflict, credit/requirement, and other definitive rejection outcomes according to the configured edges. For a busy response, wait and reconcile via reads under the existing executor policy. Retry only after a definitive non-acceptance and a policy-authorized retry. A timeout, authentication loss after submission, or unknown outcome pauses the run and keeps the attempt recorded. Reconcile against the selected list and processing state before any later write. After a restart or wake, recover pending attempts without replaying them. Stop blocks new submissions and still records or reconciles any request already in flight.
- Show the current node and prior node outcomes, including submit, poll, verification, and total elapsed times. Record timestamps from the executor and distinguish queued, submitted, processing, verified, rejected, skipped, paused, canceled, and uncertain. Keep a clearly labeled offline Dry Run and preserve the existing separately confirmed enrollment test action.

## 4. Acceptance checkpoints

- [ ] Catalog can add an exact section to the pool before the round opens without sending an enrollment request. Duplicate additions and cross-account or cross-round data are handled correctly.
- [ ] A user can create, rename, switch, save, and reopen at least two workflows. A previous queue is migrated into an unarmed workflow with its original sections and order.
- [ ] The example above can be built with the actual canvas. Canvas edits survive restart. Invalid ports, missing branches where required, missing sections, and cycles are caught before arming.
- [ ] A fake clock verifies second-level campus-time scheduling on a device in a different time zone. Tests cover early arming, a changed round, missed starts, wake, deadline, Stop, and keep-awake release.
- [ ] The fixture verifies A full -> B verified -> next course and A verified -> skip B. Additional cases cover configured conflict or credit rejection, busy, session loss, and uncertain outcomes. The recorded request sequence demonstrates at most one in-flight enrollment operation per student.
- [ ] Restart recovery does not resend a possibly accepted request. Progress and durations are visible while the mocked request is still running. Dry Run never makes a provider write.
- [ ] Run the full offline suite. Open the offline app and capture the pool, configured graph, validation state, and active-run state at desktop and compact window widths in both themes. Report source locations, test evidence, and any remaining owner-only live checks against S13 and related checkpoints.
