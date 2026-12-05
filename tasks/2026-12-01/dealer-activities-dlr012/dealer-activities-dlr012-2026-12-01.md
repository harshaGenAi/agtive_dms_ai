# Dealer activities (DLR012)

Written 2026-12-01. Method: `tasks/MODULE_WORKFLOW.md`. Partner twin: `tasks/2026-12-01/partner-activities-prt006/` (different routes: the partner manages activities, the dealer only sees the ones it is enrolled in and the events it can join).

## 1. Goal and scope

Every question a dealer asks about its activity calendar (demos, trainings, field days it joined), its attendance and feedback, and the events open to join, answered with worked-out figures. **Out:** attendance marking, feedback submission and enrolling (writes), the feedback question set (it feeds the feedback form), the CSV/Excel/PDF export (a file), the notification routes (the bell, not the activity screens).

## 2. Base endpoint

`{BASE}/api/v1/activities/dealer/...` (activity_service router, mounted at `/activities`). Header `Authorization: Bearer <the signed-in user's token>`. The service identifies the caller by its own `org_id`, so no id is sent by the model.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| My Activities | `GET /activities/dealer/my-activities` (search, type_id, category_id, status tabs, skip, limit up to 500; returns `summary` too) | Tool (`list_my_activities`, `get_my_activity_totals`) |
| My Activities header | `GET /activities/dealer/my-activities/summary` | Tool (`get_my_activity_summary`) |
| Event Details | `GET /activities/dealer/my-activities/{id}` | Tool (`get_my_activity`) |
| Enroll for Event | `GET /activities/dealer/events` | Tool (`list_upcoming_events`) |
| Enroll for Event, detail | `GET /activities/dealer/events/{id}` | Tool, new (`get_upcoming_event`) |
| My Activities export | `GET /activities/dealer/my-activities/export` | Skipped (a file) |
| Feedback form | `GET /dealer/my-activities/{id}/feedback/questions`, `.../feedback` | Skipped (the questions feed a write form; the submitted feedback is in the detail) |
| Attendance, feedback, enrol | `POST /dealer/my-activities/{id}/attendance`, `.../attendance/scan`, `.../feedback`, `POST /dealer/events/{id}/enroll` | Skipped (writes) |
| Bell | `/dealer/notifications...` | Skipped (not an activity screen) |

The same routes serve farmers, FPOs and influencers; this module is the dealer, sub-dealer and retailer view (`org_type` DEALER).

## 4. Tools before the rework (4)

`get_my_activity_summary` (`/my-activities/summary`), `list_my_activities` (`/my-activities`), `get_my_activity` (`/my-activities/{id}`), `list_upcoming_events` (`/events`). All returned the backend rows whole, 10 rows by default on events, nothing worked out.

## 5. Tool by tool

Calendar status (worked out by the backend per row, IST days): UPCOMING, ONGOING, FEEDBACK_PENDING (over, attended, no feedback), COMPLETED (over, attended, feedback given), MISSED (over, never attended). `attended` = FEEDBACK_PENDING + COMPLETED; the attendance percentage is attended of (attended + missed). Helper: `tools/dealer/activities/metrics.py`.

### `get_my_activity_summary`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/summary`. No inputs.
- **Total fields from the backend:** 8.
- **Kept:** all 8: totalActivities, upcoming, ongoing, attended, feedbackPending, completed, missed, attendancePercentage.
- **Removed:** none.
- **Added:** `finished` (attended + missed), `still_to_come` (upcoming + ongoing), `missed_pct` (missed of finished), `status_share_pct` (each status of all), `split_check` (false when the five statuses do not add to the total).
- **Result in numbers:** 8 kept + 5 added = 13, against 8.
- **Tool note:** `definitions` (what attended, attendancePercentage, feedbackPending and ongoing mean).
- **Notes:** the percentage ignores upcoming and ongoing activities, and is empty until one has finished.

### `list_my_activities`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities`. Inputs: search, type_id, status (comma list of tabs), skip, limit; **new:** `needs_action`, `start_from`, `start_to`, `upcoming_days`. Default 25 rows (backend default 100). Not exposed: `category_id`.
- **Total fields from the backend:** 19 per row (plus a top-level `summary` the tool does not use).
- **Kept (14):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory, status_id, calendar_status, attendance_marked, feedback_submitted.
- **Removed (5):** internal id (enrollment_id); address block (pincode); always empty or constant (enrollment_deadline is never set, registrationClosed); storage link (image_url).
- **Added (7):** `status_label`, `days_to_start` (upcoming), `days_left` (ongoing, 0 = ends today), `days_since_end`, `duration_hours`, `starts_today`, `needs_action` (Mark attendance for an ongoing activity not yet attended, Give feedback for an attended one awaiting feedback).
- **Result in numbers:** 14 kept + 7 added = 21, against 19.
- **Tool note:** `page_totals` (activities, by status, needs_action) for the page only. With `needs_action`, `start_from`, `start_to` or `upcoming_days` the tool reads every page (100 rows each, cap 2,000) and filters here, so `rows_total` is exact; `scan` says how many were read.
- **Notes:** the backend has no date filter, which is why the scan exists (DA3). The status filter is the backend's own, and "completed" includes attended-awaiting-feedback.

### `get_my_activity`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** 28 at the top level (15 event fields, 8 enrolment fields, crop_focus, product_showcase, media, attendance with 6, feedback with 6).
- **Kept:** the 10 event fields, status_id, calendar_status, enrolled_at; from attendance the marked flag and time; from feedback the submitted flag and time, rating, products_interested, high_demand_product, suggestion (masked, cut short); crop_focus as names; the showcase as name, brand and quantity.
- **Removed:** internal ids (enrollment_id, participant_code); the dealer's own contact details (participant_mobile, participant_email, participant_name, participant_territory); address block (pincode); always empty or constant (enrollment_deadline, registrationClosed); storage links (image_url, every media url, qr_image_url); GPS point (gps_lat, gps_lng; the tool says only whether one was captured).
- **Added:** the flags of the list (`status_label`, `days_to_start`, `days_left`, `days_since_end`, `duration_hours`, `starts_today`, `needs_action`), `attended`, `attendance_marked_at`, `location_captured`, `feedback_submitted`, `feedback_given_at`, `feedback_rating`, `feedback_products_interested`, `feedback_high_demand_product`, `feedback_suggestion`, `crop_focus`, `products_to_promote`, `product_count`, `material_count`, `photo_count`.
- **Result in numbers:** about 30 returned, against 28 at the top level and 12 more inside attendance and feedback.
- **Notes:** free text goes through `clean_text` (phone numbers masked, 400 characters). The shape of `crop_focus` and `products_interested` varies, so the tool reads a name out of a string or an object and never returns an object.

### `list_upcoming_events`
- **Endpoint and inputs:** `GET /activities/dealer/events`. Inputs: search, skip, limit; **new:** `starts_within_days`. Default 25 rows (backend default 10).
- **Total fields from the backend:** 15 per row.
- **Kept (10):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory.
- **Removed (5):** address block (pincode); always empty (enrollment_deadline); constant (status_id is always APPROVED; registrationClosed is false for a listed event); storage link (image_url).
- **Added (5):** `days_to_start`, `days_left` (a running event), `duration_hours`, `starts_today`, `is_ongoing`.
- **Result in numbers:** 10 kept + 5 added = 15, against 15.
- **Tool note:** `page_totals` (events, starting today, already started, next starts in days, by type); with `starts_within_days` the tool reads every open event and `scan` says so.
- **Notes:** the list holds only approved events of the dealer's own partner, not over, not already joined.

## 6. New tools

### `get_upcoming_event` (new)
- **Reason:** the event detail route has no tool; "tell me about event X and have I joined it".
- **Endpoint and inputs:** `GET /activities/dealer/events/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** 17 (15 event fields, is_enrolled, enrollment_id, enrolled_at, plus `your_details` with 5).
- **Kept:** the list's 10 fields, is_enrolled, enrolled_at, registration_closed. **Removed:** `your_details` (the dealer's name, code, territory, mobile and email), enrollment_id, pincode, enrollment_deadline, status_id, image_url.
- **Added:** days_to_start, days_left, duration_hours, starts_today, is_ongoing.

### `get_my_activity_totals` (new)
- **Reason:** no route totals or groups the calendar, and "how many trainings did I attend this year", "which type do I miss most" need every row.
- **Endpoint and inputs:** `GET /activities/dealer/my-activities`, every page. Inputs: date_from, date_to (by the day the activity starts), type_id, search.
- **Returns:** counts by status, attended, missed, finished, `attendance_pct`, `feedback_given_pct` (feedback of attended), `hours_attended`, `needs_action` (count and the first 10), `next_up` (five), `recent_missed` (five), and `by_type`, `by_organiser`, `by_month`, each with activities, attended, missed, upcoming_or_ongoing and attendance_pct.
- **Tool note:** `scan` (activities read, matching, complete).

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many activities have I missed? | Tool | get_my_activity_summary |
| What is my attendance percentage? | Tool | get_my_activity_summary |
| How many are still to come? | Compute | get_my_activity_summary (`still_to_come`) |
| What activities do I have this month? | Tool | list_my_activities (start_from, start_to) |
| What is coming up in the next 7 days? | Compute | list_my_activities (upcoming_days) |
| Which activities need my feedback? | Compute | list_my_activities (needs_action) |
| Is there anything I must attend or mark today? | Compute | list_my_activities (needs_action, starts today) or get_my_activity_totals |
| Show my missed activities | Tool | list_my_activities (status missed) |
| Tell me about activity ACT00001 | Tool | get_my_activity |
| Did I give feedback on it, and what did I say? | Tool | get_my_activity |
| Which products were shown at it? | Tool | get_my_activity |
| What events can I join? | Tool | list_upcoming_events |
| Any training this week? | Compute | list_upcoming_events (starts_within_days) |
| Tell me about event X, have I joined? | Tool | get_upcoming_event |
| How many trainings did I attend this year? | Compute | get_my_activity_totals (date range, by_type) |
| Which type of activity do I miss most? | Compute | get_my_activity_totals (by_type) |
| Which month was my attendance lowest? | Compute | get_my_activity_totals (by_month) |
| How many hours of training did I attend? | Compute | get_my_activity_totals (`hours_attended`) |
| Which organiser runs most of my activities? | Compute | get_my_activity_totals (by_organiser) |
| Mark my attendance / give feedback / join an event | Skipped | writes |
| Which of my sub-dealers attended? | Gap | the dealer routes show only the caller's own activities |

## 8. Backend fixes (not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| DA1 | Medium | Open | The activity detail returns the dealer's own mobile and email (`participant_mobile`, `participant_email`), and the event detail returns them in `your_details`. A tool or screen that only needs the name should not receive them. The AI layer drops them. |
| DA2 | Low | Open | `enrollment_deadline` is never set and `registrationClosed` is false on every listed event; both are noise. |
| DA3 | Medium | Open | The calendar list has no date filter and no sort. "This month" and "next 7 days" need every row; the AI layer reads every page. The backend already loads the whole calendar to page it in Python. |
| DA4 | Low | To verify | The code seed gives DLR012 to both "Activity Management" and "Non-Partner Catalog" (doc 1). Check a real dealer menu for which one the database kept; the tools show only when DLR012 is granted. |
| DA5 | Low | Open | `crop_focus` and `feedback_products_interested` have no fixed shape (names or objects). The AI layer reads a name from either. |
| DA6 | Low | Open | The calendar has no way to see which of a dealer's sub-dealers attended an activity; only the partner's enrollments route shows that. |

## 9. Checklist and question check

- [x] Every dealer activity route is a tool or skipped with a reason.
- [x] Computed fields are in the output; every removed field is listed above.
- [x] `TOOLS.md` rows are in `tools-md-rows.md` (the lead merges them).
- [x] Tests: `tests/tools/dealer/test_dealer_activities.py`, 18 pass. Expected values are worked out in plain code from `tests/fixtures/dealer/activities.py` (8 calendar rows, 3 events, "today" 2026-11-30).
- [x] Offline question check: the fake backend answered each Tool and Compute question above and the values matched the plain-code answers (summary shares, needs_action rows, start-date filters, attended hours 18.0, attendance 60.0 percent, by type 33.3 percent for training, by month, the 230-row multi-page read).
- [ ] No live check (not part of the flow). Not checked against a real dealer login (DA4).
