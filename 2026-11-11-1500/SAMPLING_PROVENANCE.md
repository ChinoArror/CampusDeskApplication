# Structural sampling provenance

The owner explicitly authorized this assistant to perform read-only structural sampling for the handoff. No real response values, portrait bytes, private screenshot paths or credentials are retained here. Field names, scalar type names and collection structure were recorded.

| Read | Result | Basis for agent fixtures |
| --- | --- | --- |
| profile | read_success | Observed client return structure |
| card | read_failed (ServerError) | Checked-in client model; live shape unconfirmed |
| wallet | read_failed (ServerError) | Checked-in client model; live shape unconfirmed |
| library_booking | read_success | Observed no current booking; nonempty booking scenarios use source models |
| venues | read_success | Observed client return structure |
| fitness_years | read_success | Observed client return structure |
| library_layout | read_success | Observed client return structure |
| fitness_report | read_failed (ServerError) | Checked-in client model; live shape unconfirmed |
| rooms | read_success | Observed client return structure |
| venue_orders | read_success | Observed client return structure |

Client model samples are independent synthetic English values. They preserve the sampled/source structure without reproducing owner values. Presentation scenarios deliberately include additional layout cases, more than50 log/transaction records, temporary failures, decimal scores, absent measurements and seat status transitions. The implementation agent must use local mocks for both UI compositions; live verification will be requested separately by the owner after delivery.
