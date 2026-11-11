# API and data contract for review

## Existing upstream requests versus proposed provider operations

Upstream methods below come from the checked-in clients. They have not been replayed against real services in this audit. Proposed operations extend the local Gateway and require matching contract validation, fixtures, UI integration and response mapping. Retain existing client auth/CAS/WebVPN routing and headers. Supply dynamic session credentials from the existing account service.

## Vacancy watch

Keep existing watchlist.list/add/update/remove entry points and add a status envelope or dedicated watchlist.status read. Proposed fields: task_id, account_key, term, batch, scheduler_alive, state, configured_interval_seconds, last_attempt_at, last_success_at, next_scan_at, observed_interval_seconds, current_capacity, current_enrolled, last_error, heartbeat_at and blocked_reason. Timestamps are ISO-8601 instants with a time-zone offset. Missing values are null. last_success_at changes only after a valid business response. interval is 1–3600 seconds, persisted per rule. next_scan_at must reflect backoff and serialization.

Capacity reads reuse SelectionClient.list_courses with exact category/course identifiers, then match teachingClassID. No new capacity-write endpoint is needed. Reuse elective course-list methods, and retain normalized isFull/isConflict flags and counts. A vacancy-triggered enrollment uses the existing submit -> studentstatus -> exact selected-list verification flow.

## Local unified activity operations (proposed)

| Operation | Inputs | Result and meaning |
| --- | --- | --- |
| activity.list | features: string[], from_at/to_at: nullable ISO instants, keyword: string, cursor: nullable opaque token, limit: integer default50 | items, next_cursor, matching_total when known, earliest_retained_at; apply predicates before limiting |
| activity.detail | record_id | complete redacted operation with child phases and source feature |
| activity.sources | none | stable feature IDs and English display labels, supported operation types |

Record fields: record_id (stable), run_id/parent_id (optional grouping), feature_id, operation, account_key, term/batch where relevant, task_id, target_id and human target_label, started_at, finished_at, status, duration_ms, transport_status, business_code, redacted_message, stages and retry_reason. Feature IDs should cover all registered application actions. Store nullable transport status for local operations. Serialize durable events without the executor-wide lock. Append a terminal event once, retain pending/uncertain outcomes, and deduplicate by operation ID.

All-history window is a presentation consumer of the same operations. All retained records are paged lazily, with independent view state and shared account authorization. This feature adds a local database/query API, not a school network endpoint.

## Student-service provider extensions (proposed)

| Area / operation | Parameters and semantics | Response requirements |
| --- | --- | --- |
| profile.list or profile.get | force_refresh boolean | Full StudentProfile fields plus image availability and fetched_at. Keep class_teacher and counselor separate. |
| profile.photo | opaque profile/image reference | Authenticated image bytes or local image reference, mime type, loading/failure state. |
| wallet.summary / existing card.list | force_refresh | card identity label, balance, pending_amount, card status/type/expiry, currency, fetched_at. Monetary values preserve cents. |
| wallet.list | from_date,to_date calendar dates; keyword; cursor; limit | Every transaction in range, server total, next cursor, signed amount, balance_after, merchant/type/description, original timestamp. |
| facilities.venues | cursor,limit | Complete venue directory with service_id, name, address, rules and date constraints. |
| facilities.slots | service_id; date YYYY-MM-DD | Available and locked court/stock combinations, area_id,stock_id,time interval, price/rules where returned. |
| facilities.reserve | service_id; selections[{area_id,stock_id}]; optional captcha answer; acknowledged | Server order/result message, exact selected slots, verification status and payment handoff. |
| facilities.orders / detail / cancel | status/date filters or order_id | Paginated orders, items, amounts/status/timestamps, allowed actions and verified cancellation. |
| library.campuses / floors / areas | campus_code, floor_code as applicable | Hierarchy with stable codes and counts. Source codes from existing constants/provider metadata. |
| library.layout | area_code or floor_code | Base image, image layers, positions keyed by seat_id, image dimensions, seat status, fetched_at. Specify coordinate system and scale transform. |
| library.bookings | force_refresh | Current booking, reserve_id, seat, area, status and allowed_actions. |
| library.swap | seat_id,area_code,acknowledged | Verify exact resulting booked seat. Preserve original booking if change fails. |
| library.action | booking_id; action enum check_in/cancel/leave/return | Execute only an allowed action from current booking, refresh and return confirmed state/message. |
| rooms.campuses / buildings | optional campus_code | Choice code/label mapping. Filter building choices by campus if authoritative mapping exists. |
| rooms.day | campus_code,building_codes:string[],date | Room rows with capacity and periods1–11 each free/occupied/unknown, per-building failures and fetched_at. |
| rooms.list | campus/building filters,date,start_period,end_period | Available-room list for the requested continuous range. Preserve existing operation compatibility. |
| rooms.export | snapshot_id or validated rendered matrix | Local image path/result with query heading, date, campus/buildings and full table. |
| fitness.years | none | year_num/name options |
| fitness.report | year_num | Complete summary and item measurements/units/scores/grades/raw status, retaining decimals and null values. |
| notices.sources / subscriptions | source IDs and enabled/rules settings | Verified source metadata, persistent subscription settings, interval and last success/errors. |
| notices.list / detail / open | source_ids[],date range,keyword,cursor or record_id | Title,source,published_at,summary,original link,read state; open after explicit action. |

## Existing business addresses and parameters

- Card info GET https://ncard.xjtu.edu.cn/berserker-app/ykt/tsm/queryCard?synAccessSource=h5. Wallet GET https://ncard.xjtu.edu.cn/berserker-search/search/personal/turnover with size/current (page size/page), timeFrom/timeTo (dates), synAccessSource=h5.
- Student profile uses the hello.xjtu.edu.cn /yingxin/user/afterLogin?synAccessSource=pc service. The current parser provides all StudentProfile fields. HTTP and HTTPS alternatives and request headers are in hello/profile.py; retain existing route behavior.
- Library base http://rg.lib.xjtu.edu.cn:8086. GET /qspace?lang=zh&floor=... returns area labels; GET /qseat?sp=... returns seat availability and counts; GET /qseatuist?sp=... returns seat positions/status; GET /static/images/ui10/{code}.jpg and area image variants supply maps. GET /seat/?kid=...&sp=... books, GET /updateseat/?kid=...&sp=... changes seat. kid is the actual seat identifier, sp the area identifier. GET /my/ returns the authoritative booking. Action links are derived from returned booking actions and reserve ID (ri), with cancel/firstruguan/midleave/midreturn. Campus switch uses GET/POST /modify with fresh csrf_token and existing email/tel, rplace=campus code and the existing confirmation value. Preserve the existing form without logging contact values.
- Venue base http://202.117.17.144:8080. GET /web/product/productData.html lists venues; GET /web/product/findOkArea.html and /findLockArea.html read available/locked stock. POST /web/order/tobook.html sends param JSON (stockdetail maps stock IDs to comma-separated area IDs, address is service ID), yzm CAPTCHA answer and json=true. GET /web/yyuser/searchorder.html lists orders. POST /web/order/delorder.html cancels an exact order. Reuse the pay_url builder and original payment dialog behavior. Exact parameter literals are recorded in the source extracts below.
- Rooms POST https://jwxt.xjtu.edu.cn/jwapp/code/83a986fc-e677-400e-99a4-c7bb39c2ca35.do reads campuses, /code/551fbcc3-cf07-4566-af1e-fc7ce272ddc1.do reads buildings. POST /jwapp/sys/kxjas/modules/kxjscx/cxkxjs.do sends XXXQDM campus code, JXLDM building code, KXRQ date, KSJC/JSJC start/end periods, pageSize/pageNumber. Read datas.cxkxjs.rows; SKZWS means teaching-seat capacity, KSZWS exam capacity. An all-day matrix can aggregate one read per teaching period and selected building, with bounded concurrency/cache and explicit unknown on failure. Absence from an availability response only establishes occupied if the room inventory and response completeness are verified.
- Fitness POST https://tyxylp.xjtu.edu.cn/bdlp_h5_fitness_test/public/index.php/index/fitness/fitnessYear sends from=1; POST .../Report/getStudentScore sends year_num (the selected year ID).
- Notices have multiple registry-defined sources. Reuse notification/source.py and crawler factories, preserve each source's URL/parser. A single global notice endpoint should not be invented.

## Exact source request excerpts

The following are static source call sites, with source line numbers. They preserve literal request-key spelling. Their runtime validity remains subject to authenticated owner checks.

### card/campus_card.py / get_card_info / line 90

```python
self.transport.get(
            f"{self.BASE}/berserker-app/ykt/tsm/queryCard?synAccessSource=h5",
            timeout=20,
        )
```

### card/campus_card.py / get_transactions / line 130

```python
self.transport.get(
            f"{self.BASE}/berserker-search/search/personal/turnover",
            params={
                "size": page_size,
                "current": page,
                "timeFrom": start.isoformat(),
                "timeTo": end.isoformat(),
                "synAccessSource": "h5",
            },
            timeout=20,
        )
```

### library/seats.py / get_seats / line 139

```python
self._get(f"{BASE_URL}/qseat?sp={area_code}", ajax=True)
```

### library/seats.py / get_seat_layout / line 153

```python
self._get(f"{BASE_URL}/qseatuist?sp={area_code}", ajax=True)
```

### library/seats.py / get_area_names / line 174

```python
self._get(f"{BASE_URL}/qspace?lang=zh&floor={floor_code}", ajax=True)
```

### library/seats.py / switch_campus / line 207

```python
self.session.post(
                f"{BASE_URL}/modify",
                data={
                    "csrf_token": csrf.group(1),
                    "email": email.group(1),
                    "tel": tel.group(1),
                    "rplace": campus,
                    "subit": '\u786e\u8ba4',
                },
                timeout=20,
            )
```

### library/seats.py / switch_campus / line 197

```python
self._get(f"{BASE_URL}/modify", timeout=20)
```

### library/seats.py / book_seat / line 263

```python
self._get(f"{BASE_URL}/seat/?kid={seat_id}&sp={area_code}")
```

### library/seats.py / _swap_seat / line 275

```python
self._get(f"{BASE_URL}/updateseat/?kid={seat_id}&sp={area_code}")
```

### library/seats.py / get_my_booking / line 296

```python
self._get(f"{BASE_URL}/my/", timeout=12)
```

### library/seats.py / execute_action / line 369

```python
self._get(url)
```

### app/venues/venue.py / get_venues / line 169

```python
self._request("GET", "/web/product/productData.html", params={
                "page": str(page),
                "rows": "8",
                "merccode": "100001",
                "remark": "defaultProList",
            })
```

### app/venues/venue.py / get_available_slots / line 203

```python
self._request("GET", "/web/product/findOkArea.html", params={
            "s_date": date_str,
            "serviceid": str(service_id),
        })
```

### app/venues/venue.py / get_locked_slots / line 212

```python
self._request("GET", "/web/product/findLockArea.html", params={
            "s_date": date_str,
            "serviceid": str(service_id),
        })
```

### app/venues/venue.py / book / line 286

```python
self._request("POST", "/web/order/tobook.html", data={
                "param": param, "yzm": yzm, "json": "true",
            }, headers=headers, _skip_auth_check=True)
```

### app/venues/venue.py / get_orders / line 318

```python
self._request("GET", "/web/yyuser/searchorder.html", params={
                "page": str(page), "rows": "20",
                "status": "", "iscomment": "",
                "stockSDate": "", "stockEDate": "",
            })
```

### app/venues/venue.py / cancel_order / line 367

```python
self._request("POST", "/web/order/delorder.html", data={
            "orderid": str(orderid), "json": "true",
        }, headers={
            "Referer": f"{self.BASE_URL}/web/yyuser/searchorder.html",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Origin": self.BASE_URL,
        })
```

### fitness/score.py / get_years / line 70

```python
self.session.post(
            f"{self.API_ROOT}/fitness/fitnessYear",
            data={"from": "1"},
            headers=self._headers(),
            timeout=20,
        )
```

### fitness/score.py / get_score / line 109

```python
self.session.post(
            f"{self.API_ROOT}/Report/getStudentScore",
            data={"year_num": year_num},
            headers=self._headers(),
            timeout=20,
        )
```

### jwxt/empty_room.py / getCampusCode / line 36

```python
self.session.post("https://jwxt.xjtu.edu.cn/jwapp/code/83a986fc-e677-400e-99a4-c7bb39c2ca35.do",
                                     headers={
                                         "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                                         "Referer": "https://jwxt.xjtu.edu.cn/jwapp/sys/kxjas/*default/index.do"
                                     })
```

### jwxt/empty_room.py / getBuildingCode / line 49

```python
self.session.post("https://jwxt.xjtu.edu.cn/jwapp/code/551fbcc3-cf07-4566-af1e-fc7ce272ddc1.do",
                                     headers={
                                         "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                                         "Referer": "https://jwxt.xjtu.edu.cn/jwapp/sys/kxjas/*default/index.do"
                                     })
```

### jwxt/empty_room.py / getEmptyRoom / line 62

```python
self.session.post(
            "https://jwxt.xjtu.edu.cn/jwapp/sys/kxjas/modules/kxjscx/cxkxjs.do",
            data={
                "XXXQDM": campusCode,
                "JXLDM": buildingCode,
                "KXRQ": date,
                "KSJC": startTime,
                "JSJC": endTime,
                "pageSize": 500,
                "pageNumber": 1
            }
        )
```

## Existing response model fields

These are client model fields available for adapter mapping. Expose the legacy-supported presentation fields and preserve nulls and units.

- hello/profile.py / StudentProfile: name, student_no, sex, birthdate, grade, campus, academy, department, major, class_name, schooling_len, enter_school_date, card_id, picture_url, class_teacher, class_teacher_phone, counselor, counselor_phone, counselor_office.

- card/campus_card.py / CardProfile: name, student_no, account.

- card/campus_card.py / CardInfo: name, student_no, account, balance_cents, pending_amount_cents, lost, frozen, expire_date, card_type.

- card/campus_card.py / CardTransaction: time, amount_cents, merchant, balance_cents, type_name, description.

- fitness/score.py / FitnessYear: year_num, name, checked.

- fitness/score.py / FitnessItem: key, name, score, grade, style_class.

- fitness/score.py / FitnessScore: student_num, student_name, total_score, total_grade, report_type, report_status, sex, grade, items.

- library/seats.py / SeatInfo: seat_id, available.

- library/seats.py / AreaStats: available, total.

- library/seats.py / BookResult: success, message, final_url, booking.

- library/seats.py / MyBooking: seat_id, area, status_text, action_urls.

Activity time range uses inclusive from_at and exclusive to_at. Store UTC instants and label campus-local input time explicitly. An empty feature list selects every feature within the active account scope. Reject reversed ranges and malformed cursors.
