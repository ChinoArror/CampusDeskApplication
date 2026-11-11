# Agent implementation handoff

Read REVIEW.md, API_AND_DATA_CONTRACT.md and CHECKLIST.md. The approved task is to complete these features and redesign the affected student-service pages within the existing Campus Desk design system, using the English local fixture dataset.

## Data authority

Use CLIENT_MODEL_FIXTURES.json for client-format adapter tests, and ANONYMIZED_FIXTURES.json for richer page design and local state transitions. The latter contains proposed presentation fields and scenario data in addition to existing client fields. These values are fictional. REAL_SHAPE_STATUS.json records observed client-return field/types for successful owner-account reads and labels failed reads. A failed or empty sample must be supplemented with the checked-in client model and an explicitly synthetic scenario. Confirm the model field definitions before passing these presentation examples into an existing wire parser; map the fixture through a fixture adapter. Preserve wire keys where the production adapter needs them. Document measured, inferred and synthetic structure separately.

## Scope and integration

Implement one shared set of view components and normalized response models. Wire both FixtureRegistrationRouter/FixtureTransport and the production LiveProvider to those same components. Extend production response mapping for newly displayed data, retaining existing authentication, validation, pagination and account scope. Complete the required Gateway operations and corresponding fixture handlers. Production adapter code must be fully wired and covered by mocked response tests. Use existing service clients wherever available.

Do not access real services, log in, use original screenshots, search for owner data elsewhere on disk, or perform network integration testing. All visual and behavior tests use local fixtures and mocked transports. The owner will request real connection testing after reviewing the returned implementation. Preserve the existing production entry point and the offline entry point, with clear mode composition. Keep the UI and source English and retain authentic upstream strings unchanged when rendered in production at runtime.

## Scenarios and delivery

Use profile/photo loading, long names, separate adviser contacts, wallet pagination across more than 50 records, negative charges and recharge, map transforms and seat state changes, booking changes and failures, multi-building room matrices with unknown cells, decimal and untested fitness items, multiple notice sources, and watch errors/backoff. Exercise 123 unified activity records to verify the default50, server-side filters, pagination and separate all-history window.

Deliver the same page arrangement for fixture and production modes. Provide desktop/compact and light/dark screenshots, test output, per-checkpoint evidence, a normalized field mapping, and separate owner-only live verification items. Keep every artifact self-contained within this application. Include no private screenshot paths, real identity values, credentials, real portrait images, original cookies/tokens, or raw private responses.
