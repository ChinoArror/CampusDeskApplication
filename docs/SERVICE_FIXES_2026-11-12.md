# Student-service fixes

## Campus wallet and campus card

Both pages share the campus-card service session. A connected academic account does not by itself establish the card service's OAuth session.

Two defects were found in `app/sessions/campus_card_session.py`:

1. The migrated adapter defaulted its OAuth application authorization to an empty string. The original adapter's application identity is restored as the default; a runtime environment override is still supported. This is independent of the user's account password and cookies.
2. Login completion inspected only the final redirect URL's query string, after discarding the successful CAS response. The adapter now captures the successful password/MFA/account-choice response, checks its redirect history and Location headers, and supports ticket parameters in both ordinary queries and SPA fragments. It exchanges an existing ticket before requesting a new one. Ticket extraction requires the exact HTTPS card-service host. Temporary redirect data is cleared after consumption or session reset.

Files: `app/sessions/campus_card_session.py`.

## Default account display name

The initial owner profile and restored profiles now display the explicitly requested `DefultUser` label. A saved legal-name nickname is no longer used as the default UI label. The stored nickname and authentic upstream profile/card values are not rewritten by this display change.

Files: `english_ui/live.py`.

## Empty notification sources in the compiled release

The notification registry loads `notification/sources.json` relative to its module. The previous standalone bundle omitted that file. The registry's existing fallback then created an empty list, producing the empty Sources panel without a fetch error.

The build now explicitly includes this configuration. Release verification requires its presence and a nonempty sites array. The source configuration contains 60 public source sites. This repairs the missing source directory; it does not establish that every remote feed is currently reachable.

Files: `build_windows.ps1`, `verify_windows_release.py`.

## Facilities error guidance

Facilities service errors retain the original message and append `Booking service hours: 08:40-21:40 (Asia/Shanghai, UTC+08:00).` The hours were supplied by the owner, not inferred from a live request. Other pages retain their existing messages.

Files: `english_ui/desktop_ui/facilities_page.py`, `english_ui/desktop_ui/service_pages.py`.

## Verification

- Seven new offline regression cases cover the OAuth configuration, retained and fresh redirect history, fragment tickets, host validation, anonymous default profile labels, build resources, and booking-hours guidance.
- Full source suite: 262 tests passed in 109.314 seconds.
- A native synthetic Facilities screenshot was inspected for the appended hours and readable layout.
- Revised executable: `release/CampusDesk-win64-20261112/CampusDesk.exe`. Six compiled offline page launches passed. The bundled notice configuration matches the source SHA-256; release verification requires that nonempty configuration. The ZIP and file checksum manifest were verified.
- No real login, campus-service fetch, booking, enrollment, or upload was performed for this change.
- Authenticated card access and live notification fetching remain for owner verification. Offline success must not be described as confirmed live success.
