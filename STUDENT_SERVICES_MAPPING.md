# Student services: normalized field mapping

This document belongs to the student-services delivery reported in `VERIFICATION.md`. It lists every field the redesigned pages show:

- the client field it comes from;
- the normalized field the Gateway returns;
- whether the structure is **measured**, **inferred** or **synthetic**.

Both compositions use the same adapter (`english_ui/student_services.py`) and the same pages:

- **Offline:** fixture router → `LiveProvider` → `StudentServices` → `student_fixture.SyntheticServiceClients`.
- **Owner live:** `run_live.compose_window` → `LiveProvider` → `StudentServices` → `LiveServiceClients` (the existing clients on the account's sessions).

## Provenance labels

| Label | Meaning | Source |
|---|---|---|
| Measured | Field names and scalar types observed in a successful read of the owner's account. No values were kept. | `english_ui/fixtures/real_shape_status.json`. Reads: profile, library booking (empty), venue directory (23 entries), fitness years (5), library layout, room dictionaries, venue orders (empty). |
| Inferred | Structure taken from the checked-in client model, because the owner read failed (card, wallet, fitness report) or no record existed (a booking, an order). | Client dataclasses; `english_ui/fixtures/client_models.json` |
| Synthetic | Values, plus the records the adapter generates to reach the scenarios. | `english_ui/fixtures/student_services.json`; `student_fixture.PROVENANCE` |

The synthetic extensions are:
- 143 wallet records (the fixture lists 60 and declares a total of 143);
- 23 venues, to match the observed directory size;
- extra library areas, rooms, buildings, notice sources and fitness years;
- measured fitness values and units, which the production client does not return.

Missing values are never invented: an empty client string becomes `null`, and the page shows "Not provided".

## Profile (`profile.get`, `profile.photo`)

| Client (`StudentProfile`) | Normalized | Page | Provenance |
|---|---|---|---|
| name, student_no, sex, birthdate, grade, campus, academy, department, major, class_name, schooling_len, enter_school_date, card_id | `profile.<same name>` (null when empty), plus `missing[]` | Identity and Academic record | Measured |
| picture_url | `profile.photo.available` and an opaque `profile.photo.reference`. The address never reaches the page; `profile.photo` returns bytes and the MIME type. | Portrait, with loading, no-photo and failed states | Measured (type only); synthetic placeholder offline |
| class_teacher, class_teacher_phone | `profile.class_teacher {role, name, phone, office: null}` | Class teacher card; Copy and Call use this card's phone | Measured |
| counselor, counselor_phone, counselor_office | `profile.counselor {role, name, phone, office}` | Counselor card | Measured |
| — | `fetched_at`, `account_key` | "Updated …" line | Local |

## Campus card and wallet (`wallet.summary`, `wallet.transactions`; `card.list` kept)

| Client | Normalized | Page | Provenance |
|---|---|---|---|
| `CardInfo.balance_cents`, `pending_amount_cents` | `card.balance_cents`, `card.pending_amount_cents` (integer cents) | Balance and Unsettled tiles | Inferred (read failed) |
| lost, frozen | `card.status` (Active, Lost or Frozen), plus the raw flags | Card status tile | Inferred |
| expire_date, card_type | `card.expire_date`, `card.card_type` | Tile notes; Campus card details | Inferred |
| name, account | `card.identity_label` (the name plus the account showing only its last four characters) | Card tile | Inferred |
| `CardTransaction.time` | `occurred_at` (campus time with offset) and `raw_time` (unchanged) | Time column; tooltip | Inferred |
| amount_cents | `amount_cents` (signed) and `direction` | Amount, shown as +/−, with cents | Inferred |
| balance_cents | `balance_after_cents` | Balance after | Inferred |
| merchant, type_name, description | the same names | Merchant, Type, Description | Inferred |
| `get_transactions` total | `total`, `server_total`, `next_cursor` (page number) and `scope` text. A keyword search reads every page of the range (`get_all_transactions`) and reports what it searched. | Footer and paging | Inferred |

## Facilities (`facilities.venues`, `slots`, `book`, `orders`, `order_cancel`)

| Client | Normalized | Page | Provenance |
|---|---|---|---|
| `VenueInfo.id, name, address, category` | `service_id, name, address, category` | Venue list (every directory page of 8) | Measured |
| advanceday, advancenum | `advance_days`, `max_slots`, `dates[]`, and a `rules` sentence | Venue panel, Date list, selection limit | Measured types; the rules wording is ours. The fixture's rules text is synthetic. |
| `AreaSlot` (from available and locked stock) | `cells[] {area_id, stock_id, area_name, time_slot, price, using, capacity, status}`, where status is available, locked or unavailable | Court-by-time matrix | Inferred |
| `book()` response `object.orderid`, `price` | A receipt with `link` (the payment page, only when the amount is above zero) | "Booking created" notice with a Pay action | Inferred |
| `OrderInfo` and `OrderDetail` | `order_id, status_code, status, created_at, amount, venue, items[], allowed_actions, pay_link` | My orders; Pay and Cancel follow `allowed_actions` | Measured (empty list); inferred items |
| `cancel_order` result | Verified against the refreshed order list | Cancel confirmation | Inferred |

## Library (`library.campuses`, `floor`, `layout`, `image`, `bookings`, `book`, `swap`, `action`)

| Client | Normalized | Page | Provenance |
|---|---|---|---|
| `CAMPUS_FLOORS`, `get_current_campus` | `campuses[] {code, name, current, floors[] {code, name}}` | Floor cards grouped by campus | Measured (layout read) |
| `get_seat_layout(floor)` | `areas[].hotspot {x, y, width, height}` | Clickable areas on the floor map | Measured |
| `get_area_names`, `get_seats().stats` | `areas[] {code, name, available, total}` | Area cards with counts | Measured |
| `get_seat_layout(area)` positions and status codes | `seats[] {seat_id, x, y, width, height, status, status_code}`. Codes: 2 available, 0 reserved, 1 in use, 3 away, −1 unavailable; the legacy back hotspot is dropped. | Seat map, legend and counts | Measured |
| `get_floor_images(area)` | `image {reference, width, height, layers {base, book, inside, leave, blanket}}` | Base image; each seat is cropped from its state layer | Measured (keys) |
| Coordinate system | Pixels of the base image, origin top-left. The view transform scales the image and the hit boxes together. | Zoom, fit and pan | From legacy `VisualSeatView` |
| `MyBooking.seat_id, area, status_text, action_urls` | `booking {reserve_id, seat_id, area, status_text, allowed_actions[]}`. Actions are mapped from the returned links: check_in, cancel, leave, return. | My booking; only the offered actions appear | Measured (no booking); inferred states |
| `book_seat`, `_swap_seat`, `execute_action` | Receipts verified against `get_my_booking`. A failed seat change returns the seat that was kept. | Book, Change seat, booking actions | Inferred |
| `switch_campus` | `campus {switched, campus, previous}`, confirmed by reading the campus again | Floor note | Inferred |

## Room finder (`rooms.campuses`, `day`, `range`, `export`; `rooms.list` kept)

| Client | Normalized | Page | Provenance |
|---|---|---|---|
| `getCampusCode`, `getBuildingCode`, `CAMPUS_BUILDING_DICT` | `campuses[] {code, name, buildings[]}` (campus-to-building mapping from the client constant), plus `last_query` | Campus and Buildings selectors, with the last settings restored | Measured (dictionaries) |
| `getEmptyRoom(campus, building, date, p, p)` for p = 1…11 | `rows[] {name, building, campus, type, capacity, exam_capacity, periods {1..11: free, occupied or unknown}}` | Day matrix | Measured (empty in the sample) |
| A failed period read | `failures[] {building_code, period, message}`; those cells are unknown | Warning banner with Read again | Local rule |
| Cache | `cached` flag and `fetched_at`; ten-minute reuse; `force_refresh` | "cached result" label | Local |
| `getEmptyRoom(campus, building, date, start, end)` | `items[] {room, building, campus, capacity, exam_capacity, from_period, to_period}` | Period range list | Measured |
| — | `rooms.export` validates the snapshot; the page draws the entire matrix with its heading into a PNG | Export image | Local |

## Fitness (`fitness.years`, `fitness.report`; `fitness.list` kept and widened)

| Client | Normalized | Page | Provenance |
|---|---|---|---|
| `FitnessYear.year_num, name, checked` | `items[]` with the same names | Academic year selector | Measured |
| `FitnessScore.total_score` (text) | `summary.total_score` (number with fractions, for example 89.5) and `total_score_text` | Total score tile | Inferred (read failed) |
| total_grade, report_type, report_status, sex, grade | `summary.*` | Tiles | Inferred |
| `FitnessItem.key, name, score, grade, style_class` | `items[] {key, name (English label), upstream_name, score (number or null), score_text, grade, style_class, status}`. Status is `not_tested` when there is no score and no value. | Items table | Inferred |
| (not in the client) | `value`, `unit` | Measured value and Unit columns. In production the page says the service returns scores and grades only. | Synthetic (fixture only) |

## Notices (`notices.sources`, `update_subscriptions`, `feed`, `detail`, `open`, `set_read`; `notices.list` kept)

| Client | Normalized | Page | Provenance |
|---|---|---|---|
| Source registry (verified sources), default sources | `sources[] {id, name, enabled, rules[], last_success_at, last_error}`, plus `poll_minutes` and `desktop` | Source list and the Subscriptions dialog | Local and registry |
| `Notification.title, description, date, tags, link` per source | `items[] {id, source_id, source, title, summary, published_at, tags, read, has_link}`. The link is kept server-side. | Notice list and detail | Registry crawler output |
| A failing crawler | `errors[] {source_id, source, message}`; the other sources are still listed | Warning banner with Try again; the source row shows the error | Local |
| — | `notices.open` returns the original link only on an explicit Open, and marks the notice read | Open original | Local |
| — | Read state and subscriptions persist per account in the services settings file | Unread markers | Local |

## Activity (`activity.records`, `detail`, `sources`) and watch status (`watchlist.status`)

| Field | Meaning |
|---|---|
| record_id, run_id, parent_id | Stable identity: run IDs from the registration journal, `scan-<task>-<ms>` for scans, `op-…` for provider operations |
| feature_id, feature_label, operation | From `activity_log.SOURCES` and `OPERATION_FEATURES` |
| account_key, batch, task_id, target_id, target_label | Scope and a readable target built only from request values that are not secret |
| started_at, finished_at, duration_ms | UTC instants with offsets |
| status, transport_status, business_code, retry_reason | Outcome and any delay or retry reason |
| redacted_message, stages[] | Redacted text, and child phases (executor stages, or the capacity read for a scan) |
| matching_total, earliest_retained_at, retention_days, retention_records | Query scope and retention, shown on the page |
| watch status items | task_id, state, scheduler_alive, configured_interval_seconds, last_attempt_at, last_success_at, next_scan_at, observed_interval_seconds, current_capacity, current_enrolled, last_error, heartbeat_at, blocked_reason |
