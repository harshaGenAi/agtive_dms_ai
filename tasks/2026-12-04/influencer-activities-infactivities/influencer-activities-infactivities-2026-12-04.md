# Influencer activities and events (no menu code: `infactivities`, backend-fix prefix IN-A)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Influencers have no menu modules (`@influencer_tool(roles=("Influencer",))`). Code: `ai-layer/tools/influencer/activities/tools.py`; helpers `influencer_activities_metrics.py` (field lists, free-text masking, summary scope) and `influencer_activities_totals.py`, built on `tools/dealer/activities/metrics.py`, `tools/farmer/learn/metrics.py` and `farmer_learn_scan.py` (imported, not changed). Tests: `ai-layer/tests/tools/influencer/test_influencer_activities.py` (10 tests; reuses `dealer_activities_fixture.py`, because the influencer calls the same routes). Twins: `tasks/2026-12-04/fpo-activities-fpoactivities/`, `tasks/2026-12-04/farmer-learn-frmlearn/`, `tasks/2026-12-01/dealer-activities-dlr012/`.

## 1. Goal and scope

Answer what an influencer asks about activities: what is on my calendar, what did I attend or miss, what needs my feedback, what can I still join. **Out:** enrol, attendance, feedback submit, mark-read and dismiss (writes); the my-activities export and the QR code (files); the feedback read routes and question set (they feed the feedback form); partner-side `/activities/...` routes; `/activities/dealer/notifications` (the unified `/notifications` feed carries ACTIVITY items, see the notifications module).

## 2. Base endpoint

`{BASE}/api/v1/activities/dealer/...` (activity_service/router.py). Header `Authorization: Bearer <token>`.

How `org_type == INFLUENCER` is scoped (read, not assumed): `_require_dealer` allows INFLUENCER; `_dealer_svc` builds `DealerActivityService(dealer_id=str(user_id), org_type="INFLUENCER")` (no dealer row, identified by the login's own user_id), so every route returns the caller's own participation. **Different from a farmer or FPO** (service.py `_my_calendar_pairs`): the influencer calendar is EVERY approved activity of every type, with the influencer's enrolment attached where attending created one (no enrolment step; attendance creates the row). So `missed` counts every finished approved activity the influencer did not attend, and the attendance percentage is attended of all finished approved activities. The events list (`list_farmer_events`) is the farmer-facing types only, not over, and keeps joined ones with `is_enrolled`. The tools say this in their descriptions and notes.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| My activities | `GET /activities/dealer/my-activities` (search, type_id, category_id, status, skip, limit up to 500) | Tool `list_influencer_activities` (type_id, needs_action, start_from, start_to, upcoming_days new) |
| Attendance summary | `GET /activities/dealer/my-activities/summary` | Tool `get_influencer_activity_summary` |
| Activity page | `GET /activities/dealer/my-activities/{activity_id}` (any approved activity) | Tool `get_influencer_activity` |
| Totals | `GET /activities/dealer/my-activities` read page by page | Tool, new `get_influencer_activity_totals` |
| Open events | `GET /activities/dealer/events` (search, skip, limit up to 100) | Tool `list_influencer_upcoming_events` (starts_within_days new) |
| Event page | `GET /activities/dealer/events/{activity_id}` | Tool `get_influencer_event` |
| Enrol, attendance, feedback | `POST .../enroll`, `.../attendance`, `.../feedback` | Skipped (writes) |
| Export, feedback questions and read | `GET .../my-activities/export`, `.../feedback/questions`, `.../feedback` | Skipped (file, feeds a form) |
| Activity notifications | `/activities/dealer/notifications...` | Skipped (the unified feed has them) |
| Partner activity routes | `/activities/` and the rest | Skipped (partner only) |

## 4. Tools before the rework (5)

`get_influencer_activity_summary`, `list_influencer_activities`, `get_influencer_activity`, `list_influencer_upcoming_events`, `get_influencer_event`. None had a field list: the activity detail passed the influencer's own mobile and email (`participant_mobile`, `participant_email`), the GPS point and the QR image link through; the event detail passed `your_details` (mobile, email); lists took the backend default of 10 rows and had no worked-out figures. After: 6 tools (1 new).

## 5. Tool by tool

### `get_influencer_activity_summary`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/summary`. No inputs.
- **Total fields from the backend:** 8 (totalActivities, upcoming, ongoing, attended, feedbackPending, completed, missed, attendancePercentage). **Kept (8):** all. **Removed:** none.
- **Added after processing (5):** finished, still_to_come, missed_pct, status_share_pct, split_check; note `definitions` including the influencer scope line.
- **Result in numbers:** 13 against 8.
- **Notes and open points:** IN-A1 (missed and the percentage count every approved activity).

### `list_influencer_activities`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities`. Inputs: search, status (tabs), type_id, skip, limit (25 default, 100 at most), **new:** needs_action, start_from, start_to, upcoming_days (these read every page and filter here, so the total is exact). Not exposed: category_id. The calendar is oldest first, so "what is coming" needs status or upcoming_days (the description says so).
- **Total fields from the backend:** 19 per row (activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, pincode, territory, enrollment_deadline, registrationClosed, status_id, image_url, enrollment_id, calendar_status, attendance_marked, feedback_submitted).
- **Kept (14):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory, status_id, calendar_status, attendance_marked, feedback_submitted.
- **Removed (not added):** pincode, enrollment_deadline (never set), registrationClosed, image_url, enrollment_id (internal id).
- **Added after processing (7):** status_label, days_to_start, days_left, days_since_end, duration_hours, starts_today, needs_action. Free text (name, objective, address, organiser, territory) masked.
- **Result in numbers:** 21 against 19.
- **Tool note:** `page_totals` (activities, by_status, needs_action) for the page; `scan` when a filter reads every page.

### `get_influencer_activity`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** about 32 plus nested attendance (6), feedback (6), product_showcase, media and the participant block.
- **Kept (about 30):** the list fields, enrolled_at, attended, attendance_marked_at, location_captured, feedback_submitted, feedback_given_at, feedback_rating, feedback_products_interested, feedback_high_demand_product, feedback_suggestion (masked, 400 characters), crop_focus (names), products_shown (name, brand), products_shown_count, material_count, photo_count, and the seven figures.
- **Removed (not added):** participant_name, participant_code, participant_mobile, participant_email, participant_territory (the influencer's own contacts), attendance.qr_image_url, gps_lat, gps_lng (location; only `location_captured` is kept), media urls, product quantities, enrollment_id, pincode, enrollment_deadline, image_url.
- **Added after processing:** the seven flags, attended, location_captured, products_shown_count, material_count, photo_count.

### `get_influencer_activity_totals` (new)
- **Reason:** "how many trainings did I attend this year, which type do I miss most" needs every row, not a page.
- **Endpoint and inputs:** `GET /activities/dealer/my-activities` read page by page (100 per page, up to 20 pages, the note says when the cap is hit). Inputs: date_from, date_to (by start day), type_id, search.
- **Added (all computed):** activities, by_status, attended, missed, finished, attendance_pct, feedback_given_pct, hours_attended, needs_action (count and top 10), next_up (5), recent_missed (5), by_type, by_organiser, by_month, period, scope.
- **Tool note:** `scan` (activities_read, activities_matching, complete, warning).

### `list_influencer_upcoming_events`
- **Endpoint and inputs:** `GET /activities/dealer/events`. Inputs: search, skip, limit (25 default), **new:** starts_within_days (reads every page and filters here, so the total is exact).
- **Total fields from the backend:** 16 per row (the activity summary fields plus is_enrolled).
- **Kept (12):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory, is_enrolled, plus the flags below.
- **Removed (not added):** pincode, enrollment_deadline, registrationClosed (shown only on the detail), status_id, image_url.
- **Added after processing (5):** days_to_start, days_left, duration_hours, starts_today, is_ongoing. Free text masked.
- **Tool note:** `page_totals` (events, starting_today, already_started, next_starts_in_days, by_type); `scan` when starts_within_days reads every page.

### `get_influencer_event`
- **Endpoint and inputs:** `GET /activities/dealer/events/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** 20 (the summary fields, your_details (5), is_enrolled, enrollment_id, enrolled_at).
- **Kept (14):** the list fields, is_enrolled, enrolled_at, registration_closed.
- **Removed (not added):** your_details (the influencer's own name, code, mobile and email), enrollment_id, pincode, enrollment_deadline, status_id, image_url.
- **Added after processing (6):** days_to_start, days_left, duration_hours, starts_today, is_ongoing, registration_closed.

## 6. Questions mapped

| Question | Status | Tool |
|---|---|---|
| How many activities did I attend? What is my attendance? | Tool | `get_influencer_activity_summary` |
| How many did I miss, as a share of finished ones? | Compute | `get_influencer_activity_summary` (missed_pct) |
| What activities do I have this week? | Compute | `list_influencer_activities` (upcoming_days 7, or status upcoming,ongoing) |
| Which did I miss? | Tool | `list_influencer_activities` (status missed) |
| Which need my feedback / attendance now? | Compute | `list_influencer_activities` (needs_action) |
| Tell me about activity ACT00001 (when, where, did I give feedback) | Tool | `get_influencer_activity` |
| How many trainings did I attend this year? Which type do I miss most? | Compute | `get_influencer_activity_totals` |
| How many hours of training did I attend? | Compute | `get_influencer_activity_totals` |
| Which events can I join? Any this week? | Compute | `list_influencer_upcoming_events` (starts_within_days) |
| Am I enrolled in event X? | Tool | `get_influencer_event` (is_enrolled) |
| Attendance only for activities meant for influencers | Gap | the calendar has every approved activity (IN-A1) |
| Join an event, mark attendance, give feedback | Skipped | writes |

## 7. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| IN-A1 | The influencer calendar is every approved activity of every type (`list_approved_activities`: no type or audience filter), so `missed`, `totalActivities` and the attendance percentage count activities never aimed at influencers | Medium | Open | Tool descriptions and notes say what missed means; the figures are not changed |
| IN-A2 | The calendar and the open-events list use different type sets (all approved against farmer-facing types only), so an event can be on one and not the other | Low | Open | Tools describe both; no workaround |
| IN-A3 | `my-activities` and `summary` load the whole calendar (`limit` 1,000,000) on each request, and the list route accepts up to 500 rows | Low | Open | Tool asks for 25 rows, reads pages of 100 when a total is needed |
| IN-A4 | Detail routes send the caller's own mobile and email (`participant_*`, `your_details`) and the attendance GPS and QR link | Low | Open | Dropped by the field lists |

## 8. Checklist

- [x] Every tool has a field list; every removed field is listed above.
- [x] List tools ask for 25 rows when no limit is given; the totals tool and the filters read every page and say when the cap is hit.
- [x] No phone, email, GPS or QR link in any output (asserted); free text masked.
- [x] Scoping read: every route is the caller's own participation (user_id), no caller-supplied owner id.
- [x] Odd shapes (list, None, text, 500) do not raise.
- [x] Rows file `tools-md-rows.md` written with real field lists.

## 9. Offline question check

`tests/tools/influencer/test_influencer_activities.py`: 10 tests; the totals (status counts, attendance percentage, by type, period, 230-row calendar over 3 pages, needs-action list, this-week filters) are compared with plain-code counts. No WRONG found. Gap: attendance restricted to influencer-targeted activities (IN-A1).
