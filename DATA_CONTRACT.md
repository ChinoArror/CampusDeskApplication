# Data contract and fixture design

The authoritative desktop shape is `english_ui/desktop_ui/contract.json`, with extra routes registered by `english_ui/live_pages.py`. The actual registration wire adapter is `app/selection/client.py`. Use mocked responses with the same keys and types as the production adapters. Use synthetic section, student, batch, device and order IDs. Never copy an authenticated response into a fixture.

## Registration

| Operation | Source shape to model | Display and behavior |
|---|---|---|
| Bootstrap | Business registration returns a token and account number; student info supplies campus, active batch code and canSelect; summary returns category codes/names. | Keep secrets in memory, expose only safe account label, term, round and supported categories. Missing/closed batch is a visible state. |
| List | Form querySetting, containing category, student and batch context, keyword/filter data, order and page. Response dataList and totalCount, with course fields and optional tcList of sections. | Group by course where appropriate and identify each section by teachingClassID. Pagination counts course groups, so do not equate it to the section count. |
| Section | courseNumber, courseName, courseIndex, teachingClassID, teacherName, teachingPlace, departmentName, courseNatureName, courseTypeName, credit, hours, classCapacity, numberOfSelected, isFull, isConflict, needBook and hasTest where supplied. | Retain true code and teacher data. Count occupied/capacity and availability separately, preferring explicit full flags. Preserve source schedule alongside parsed meetings. |
| Results | The three results endpoints can return group or flat rows. Keep the exact class identifier, round, teacher, rank, credit, schedule, status and canDelete when present. | Deduplicate by class ID, preserve source flags, keep deterministic results. Disabled withdrawal includes a reason. |
| History | returnResults dataList with class/course identifiers, time, operation type and operator fields, plus other metadata when present. | Sort by valid timestamp, keep unparseable records visibly marked rather than inventing dates. Support date/type/search filters. |
| Submit | addParam contains operationType, studentCode, electiveBatchCode, teachingClassId, isMajor, campus, teachingClassType, chooseVolunteer and linked class/book flags when applicable. | Generate from current account and selected section. Mock immediate rejection, accepted request, timeout before/after acceptance, service busy, closed round and revoked authentication. Accepted only means received. |
| Status | studentstatus returns student-wide code and msg, with no request/class ID. | Never assign a poll result to another target. Complete only after exact class membership or absence is verified against the authoritative results. |
| Withdraw | deleteParam and timestamp, scoped to current student, batch and exact class, followed by read-back. | Refresh both selected records and withdrawal history after confirmation. No withdrawal from Test enrollment. |

## Cross-service fixtures

- Create course meeting records with week mask, day, start/end periods, instructor, room, linked lab, split weeks, and unknown values. Include two classes with the same course code but different class IDs.
- Use both undergraduate and graduate timetable/grade shapes, plus exam seat missing, alternate attendance modes, and terms with different start dates. Synthetic attendance should include a classroom-only event that cannot be safely attributed to a course.
- Include a room with zero seats, a room with unknown seats, multiple campuses/buildings, a full day and a period range. Include multiple category dictionary entries, an empty page after filtering and out-of-order responses.
- Include a grade with component rows, a fractional fitness score, a negative card transaction, a canceled order, an unavailable seat, a recurring exam/reminder case, and malformed optional numeric fields.
- Model learning activity list, attachment metadata, viewer permissions, submissions, marks, download progress/cancel and expired replay URL. Use local files or loopback only, including for previews.
- Model multiple notification sources and stable article URLs, optional calendar images, and keyring/auth outcomes with synthetic account IDs. Explicitly test null, empty, permission denied, closed, and network error states. Do not use the real account as a substitute for fixtures.
