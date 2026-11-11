# Detailed acceptance checklist for owner review

These boxes are pending approval and implementation. Existing partial capabilities are described in REVIEW.md. Each acceptance item requires an observable UI result and provider/test evidence.

## W

- [ ] **W01** Reproduce 180-second watch with15-second schedule and persist every outcome.
- [ ] **W02** Distinguish UI refresh staleness from background scheduler failure with heartbeat and stored events.
- [ ] **W03** Show last attempt, last success, next due, observed interval and latest capacity.
- [ ] **W04** Handle existing-but-dead scheduler and restart without duplicate writes.
- [ ] **W05** Handle auth loss, backoff, provider lock wait and account/round change with visible reasons.
- [ ] **W06** Normalize numeric/string/missing fullness flags and reconcile a vacancy race.
- [ ] **W07** Verify navigation/tray behavior, expiry and keep-awake release.

## A

- [ ] **A01** Record full/no-vacancy scans and failures as well as enrollments.
- [ ] **A02** Cover every registered feature action and show feature in table and details.
- [ ] **A03** Apply feature/time/search predicates across retained history before limiting.
- [ ] **A04** Default main page to50 operations, with stable paging and accurate matching scope.
- [ ] **A05** Open all-history as a separate top-level themed window with independent filters.
- [ ] **A06** Preserve child phases, run correlation, original redacted messages and stage timings.
- [ ] **A07** Persist/reopen logs, define retention, prevent secret persistence, and keep logs readable during slow writes.

## P

- [ ] **P01** Display complete profile fields and portrait from StudentProfile.
- [ ] **P02** Keep class teacher/counselor roles and contact details separate.
- [ ] **P03** Handle absent image/field, account switch, refresh and errors.

## C

- [ ] **C01** Integrate card summary with transaction date controls and count.
- [ ] **C02** Preserve all returned transaction fields, cents, signs and pending amount.
- [ ] **C03** Search/paginate beyond the first page with correct server totals.

## V

- [ ] **V01** Display complete venue list, address/rules/date options.
- [ ] **V02** Render available/locked court-time matrix and multi-slot selection.
- [ ] **V03** Carry exact stock/area IDs, amount/limits and any required CAPTCHA.
- [ ] **V04** Show My orders/detail, allowed cancel and explicit payment handoff.
- [ ] **V05** Reconcile uncertain booking/cancel outcomes before retry.

## L

- [ ] **L01** Campus-grouped floor cards, floor overview, area map and breadcrumb/back navigation.
- [ ] **L02** Load image variants and scaled hit boxes, zoom/pan and all seat states.
- [ ] **L03** Display area availability counts and refresh before booking.
- [ ] **L04** Implement explicit swap and verify exact new seat; failure preserves old booking.
- [ ] **L05** Expose current booking and only server-permitted cancel/check-in/leave/return.
- [ ] **L06** Verify campus change with fresh CSRF and preserve existing contact form values.

## R

- [ ] **R01** Use campus and multi-building selectors sourced from dictionaries.
- [ ] **R02** Show full date-by-room period1–11 occupancy matrix and seat count.
- [ ] **R03** Keep continuous period-range list query and preserve last settings.
- [ ] **R04** Export entire matrix image with query heading and no clipped rows.
- [ ] **R05** Represent partial query failures as unknown and label cached results.
- [ ] **R06** Audit direct/proxy access separately and document any unverified proxy endpoint.

## F

- [ ] **F01** Use year choices from the service.
- [ ] **F02** Retain measured values, units, fractional scores, summary/grade and missing/untested states.

## N

- [ ] **N01** Expose source choices and complete enabled-source results.
- [ ] **N02** Restore subscriptions/rules, polling, notification controls and persistent read state.
- [ ] **N03** Provide original-link/detail navigation and recoverable source-specific errors.

## X

- [ ] **X01** Use English UI and current themes; preserve runtime business strings.
- [ ] **X02** Add contract-shaped fixtures for every proposed operation and keep old callers compatible.
- [ ] **X03** Provide desktop/compact/light/dark screenshots for the affected views.
- [ ] **X04** Provide owner-only live read verification and separately authorized write verification.
- [ ] **X05** Report every checklist ID with source, implementation status, test evidence and remaining uncertainty.

- [ ] **X06** Register live-only student-service pages in the synthetic test composition, including Campus card details, and capture their UI.
