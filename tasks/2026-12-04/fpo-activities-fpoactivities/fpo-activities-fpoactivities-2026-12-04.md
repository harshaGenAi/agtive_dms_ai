# FPO activities and notifications (no menu code: `fpoactivities`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. FPOs have no menu modules (`@fpo_tool(roles=("Fpo", "FPO"))`). Code: `ai-layer/tools/fpo/activities/tools.py`, helper `ai-layer/tools/fpo/activities/metrics.py` (masks free text, drops participant contacts, FPO wording for notification hints); the arithmetic is reused from `tools/dealer/activities/metrics.py`, `tools/farmer/learn/metrics.py`, `farmer_learn_scan.py`, `farmer_account_metrics.py`, `farmer_account_totals.py` (imported, not changed). Tests: `ai-layer/tests/tools/fpo/test_fpo_activities.py` (reuses `dealer_activities_fixture.py` and `farmer_account_fixture.py`). Twins: `tasks/2026-12-04/farmer-learn-frmlearn/` (activities and events), `tasks/2026-12-04/farmer-account-frmaccount/` (notifications), `tasks/2026-12-01/dealer-activities-dlr012/`.

## 1. Goal and scope

Answer what an FPO asks about events: how many trainings did we attend, what is coming up, what needs our feedback, which events can we still join, and about notifications: how many unread, from which source. **Out:** enrol, attendance, feedback submit, mark-read and dismiss (writes); the my-activities export and the QR code (files); the feedback read routes and question set (they feed the feedback form); partner-side `/activities/...` routes (`_require_partner` rejects an FPO); `/activities/dealer/notifications` (the unified `/notifications` feed already holds ACTIVITY items).

## 2. Base endpoint

`{BASE}/api/v1/` + `activities/dealer` (activity_service) and `notifications` (common). Header `Authorization: Bearer <token>`.

How `org_type == FPO` is scoped (read, not assumed): `activity_service/router.py` `DEALER_HIERARCHY_ORG_TYPES` includes FPO; `_dealer_svc` builds `DealerActivityService(dealer_id=str(user_id), org_type="FPO")` (an FPO has no dealer row, like a farmer), so the FPO sees only its own enrolments. `list_dealer_events` and `get_dealer_event` route FARMER, INFLUENCER and FPO to `list_farmer_events` and `get_farmer_event`: approved, open events of the farmer-facing activity types (`FARMER_ACTIVITY_TYPE_IDS`: field visits, farmer meets, field days, harvest day, jeep camp, product demo, sample collection, training); the service comment says an FPO is targeted for the same types as a farmer. `shows_unenrolled_missed` is true for FARMER and FPO: finished farmer activities the FPO never enrolled in count as MISSED. So the FPO behaves exactly as a farmer here; the difference is only the wording and that `your_details` is generic (`participant_*`). Notifications: `UnifiedNotificationService` is keyed on the login's user_id (influencer broadcasts only for influencers), the same for an FPO.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| My activities | `GET /activities/dealer/my-activities` (search, type_id, category_id, status, skip, limit up to 500) | Tool `list_my_fpo_activities` (type_id, needs_action, start_from, start_to, upcoming_days new) |
| Attendance summary | `GET /activities/dealer/my-activities/summary` | Tool `get_my_fpo_activity_summary` |
| Activity page | `GET /activities/dealer/my-activities/{activity_id}` | Tool `get_my_fpo_activity` |
| Totals | `GET /activities/dealer/my-activities` read page by page | Tool, new `get_my_fpo_activity_totals` |
| Open events | `GET /activities/dealer/events` (search, skip, limit up to 100) | Tool `list_fpo_open_events` (starts_within_days new) |
| Event page | `GET /activities/dealer/events/{activity_id}` | Tool, new `get_fpo_open_event` |
| Notifications | `GET /notifications/` (is_read, source, skip, limit up to 100) | Tool `list_my_fpo_notifications` |
| Unread count | `GET /notifications/unread-count` | Used inside `get_my_fpo_notification_totals` |
| Notification totals | `GET /notifications/` read page by page | Tool, new `get_my_fpo_notification_totals` |
| Enrol, attendance, feedback | `POST /activities/dealer/events/{id}/enroll`, `.../attendance`, `.../feedback` | Skipped (writes) |
| Export, feedback questions and read | `GET .../my-activities/export`, `.../feedback-questions`, `.../feedback` | Skipped (file, feeds a form) |
| Mark read, dismiss | `PATCH /notifications/{source}/{id}/read`, `POST/DELETE /activities/dealer/notifications/...` | Skipped (writes) |
| Partner activity routes | `/activities/` and the rest | Skipped (partner only) |

## 4. Tools before the rework (5)

`get_my_fpo_activity_summary`, `list_my_fpo_activities`, `get_my_fpo_activity`, `list_fpo_open_events`, `list_my_fpo_notifications`. None had a field list: the activity detail passed the participant's mobile and email, the GPS point and QR image link through; list limits were the backend default of 10 (notifications) and 100 (activities).

## 5. Tool by tool

### `get_my_fpo_activity_summary`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/summary`. No inputs.
- **Total fields from the backend:** 8 (totalActivities, upcoming, ongoing, attended, feedbackPending, completed, missed, attendancePercentage).
- **Kept (8):** all.
- **Removed (not added):** none.
- **Added after processing (5):** finished (attended + missed), still_to_come (upcoming + ongoing), missed_pct, status_share_pct, split_check; note `definitions`.
- **Result in numbers:** 13 against 8.
- **Notes and open points:** attendancePercentage is attended of attended + missed, so it is empty until something has finished.

### `list_my_fpo_activities`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities`. Inputs: search, status (tabs), skip, limit (25 default, at most 100), **new:** type_id, needs_action, start_from, start_to, upcoming_days. The new filters (not search, type or status) read every page and filter here, so the total is exact. Not exposed: category_id.
- **Total fields from the backend:** 19 per row.
- **Kept (14):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory, status_id, calendar_status, attendance_marked, feedback_submitted.
- **Removed (not added):** pincode, enrollment_deadline, registrationClosed (the FPO is already enrolled), image_url, enrollment_id.
- **Added after processing (7):** status_label, days_to_start, days_left, days_since_end, duration_hours, starts_today, needs_action (Mark attendance, Give feedback). Free text (name, objective, address, organiser, territory) is masked for contacts.
- **Result in numbers:** 21 against 19.
- **Tool note:** `page_totals` (activities, by_status, needs_action) for the page; `scan` (activities_read, activities_matching, complete) when a filter reads every page.

### `get_my_fpo_activity`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** about 30 plus nested attendance (6), feedback (6), product showcase, media and the participant block (`participant_name`, `participant_code`, `participant_mobile`, `participant_email`, `participant_territory`).
- **Kept (about 30):** the list fields, enrolled_at, attended, attendance_marked_at, location_captured, feedback_submitted, feedback_given_at, feedback_rating, feedback_products_interested, feedback_high_demand_product, feedback_suggestion (masked, 400 characters), crop_focus (names), products_shown (name, brand), products_shown_count, material_count, photo_count, and the seven worked-out figures.
- **Removed (not added):** every `participant_*` field (the FPO's own mobile and email, code, name), GPS latitude and longitude, QR image link, media links (counted instead), enrollment_id, product quantities and ids.
- **Result in numbers:** about 30 against about 45.

### `get_my_fpo_activity_totals` (new)
- **Why:** "how many trainings did we attend this year", "which type do we miss most", "what do we need to do now" need every row; the summary route has no period and no groupings.
- **Endpoint and inputs:** `GET /activities/dealer/my-activities` page by page. Inputs: date_from, date_to (the day the event starts), type_id, search.
- **Returns:** activities, by_status, attended, missed, finished, attendance_pct, feedback_given_pct, hours_attended, needs_action (count and up to 10), next_up (5, with days_to_start), recent_missed (5), by_type, by_organiser, by_month (each with attended, missed, attendance_pct), period.
- **Tool note:** `scan` with activities_read, activities_matching, complete and a warning when the cap is hit.

### `list_fpo_open_events`
- **Endpoint and inputs:** `GET /activities/dealer/events`. Inputs: search, skip, limit (25 default, at most 100), **new:** starts_within_days (reads every open event and filters here).
- **Total fields from the backend:** 19 per row.
- **Kept (10):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory.
- **Removed (not added):** pincode, enrollment_deadline, registrationClosed, status_id, image_url, enrollment_id, calendar_status, attendance_marked, feedback_submitted (all empty or meaningless before joining).
- **Added after processing (5):** days_to_start, days_left (running event), duration_hours, starts_today, is_ongoing.
- **Result in numbers:** 15 against 19.
- **Tool note:** `page_totals` (events, starting_today, already_started, next_starts_in_days, by_type).

### `get_fpo_open_event` (new)
- **Why:** the event page route had no tool; "tell me about that training" needs it.
- **Endpoint and inputs:** `GET /activities/dealer/events/{activity_id}`. Input: activity_id.
- **Kept:** the 15 event fields plus registration_closed, is_enrolled, enrolled_at. **Removed:** `your_details` (participant name, code, territory, mobile, email), image link, enrollment_id.

### `list_my_fpo_notifications`
- **Endpoint and inputs:** `GET /notifications/`. Inputs: is_read, source (text, upper-cased; was a fixed choice), skip, limit (**25 default**, was 10, at most 100).
- **Total fields from the backend:** 7 (notification_id, source, type, title, message, is_read, created_at).
- **Kept (6):** source, type, title, message, is_read, created_at. Title and message are masked for contacts; the message is cut to 300 characters.
- **Removed (not added):** notification_id (an id, only for the write routes).
- **Added after processing (2):** created_on, age_days; note `page_totals` (shown, unread, by_source) for the page only, pointing to the FPO totals tool.
- **Result in numbers:** 8 against 7.

### `get_my_fpo_notification_totals` (new)
- **Why:** the unread count route (`/notifications/unread-count`) is a single number for all sources, and the list is paged, so "unread order alerts" needs a scan.
- **Endpoint and inputs:** `GET /notifications/` page by page, `GET /notifications/unread-count`. Inputs: source, date_from, date_to.
- **Returns:** notifications, unread, read, unread_pct, by_source (total, unread), unread_by_source, by_type (top 10), received_last_7_days, received_today, newest_days_ago, oldest_unread_days, unread_count_backend and unread_matches (cross-check, only when no source or date filter).
- **Tool note:** `scan` with notifications_read, notifications_matching, complete.

## 6. New tools

`get_my_fpo_activity_totals`, `get_fpo_open_event`, `get_my_fpo_notification_totals` (above).

## 7. Questions

| # | Question | Tool | Status | Check |
|---|---|---|---|---|
| 1 | How many trainings did we attend? | `get_my_fpo_activity_summary` | Compute | 8 total, 3 attended, 2 missed, 60 % attendance |
| 2 | What events are we enrolled in? | `list_my_fpo_activities` | Tool | 25 rows asked, total 8 |
| 3 | Which events did we miss? | `list_my_fpo_activities` status=missed | Tool | ACT06, ACT07 |
| 4 | Which events need our feedback or attendance now? | `list_my_fpo_activities` needs_action | Compute | ACT02, ACT04 |
| 5 | What is on in the next 7 days? | `list_my_fpo_activities` upcoming_days | Compute | ACT01 |
| 6 | Events in November? | `list_my_fpo_activities` start_from/start_to | Compute | equals plain filter |
| 7 | Which type of event do we miss most, and by month? | `get_my_fpo_activity_totals` | Compute | by_type equals a plain Counter; 230 rows read in 3 pages |
| 8 | When and where is our demo? Did we give feedback? | `get_my_fpo_activity` | Tool | no contacts, GPS or links |
| 9 | Any trainings we can still join? Anything this week? | `list_fpo_open_events` starts_within_days | Compute | EVT01, EVT02 |
| 10 | Tell me about that event | `get_fpo_open_event` | Tool | no contacts |
| 11 | How many unread notifications, and from where? | `get_my_fpo_notification_totals` | Compute | unread_by_source equals plain Counter; backend unread count matches |
| 12 | Unread order alerts only | `get_my_fpo_notification_totals` source=ORDER | Compute | unread_matches null (backend count has no source filter) |
| 13 | Show my latest notifications | `list_my_fpo_notifications` | Tool | masked, 25 rows |
| 14 | Enrol us in the training / mark attendance / give feedback | none | Skipped (write) | out of scope |

Result of the offline check (`tests/tools/fpo/test_fpo_activities.py`, 13 tests): no WRONG.

## 8. Backend fixes

| ID | Problem | Where | Impact | Status | What the AI layer does today |
|---|---|---|---|---|---|
| FPO-A1 | The activity detail and event detail return the caller's own mobile and email (`participant_*`, `your_details`) | `service.get_my_activity`, `get_farmer_event` | Low | Open | dropped by the field list |
| FPO-A2 | The unread count has no source filter, so unread by source needs a full scan | `/notifications/unread-count` | Medium | Open | totals tool scans every page; `unread_matches` null when filtered |
| FPO-A3 | The notification list has no date filter and a 100-row page | `/notifications/` | Low | Open | scan with a cap, says when hit |
| FPO-A4 | The events list has no total for a start window and no sort option | `/activities/dealer/events` | Low | Open | `starts_within_days` reads every open event |
| FPO-A5 | Notification title and message are free text and can hold contacts | notification rows | Low | Open | masked |

## 9. Checklist

- [x] Endpoints collected; scoping of FPO read in router and service
- [x] Field counts, kept and removed lists written for every tool
- [x] 3 new tools (activity totals, open event, notification totals)
- [x] List tools ask for 25 rows; totals read every page up to the cap and say when it is hit
- [x] Privacy: participant mobile and email, GPS, links dropped; free text masked
- [x] Tests: `tests/tools/fpo/test_fpo_activities.py` 13 passed; `test_core.py`, `test_new_reads.py` pass
- [x] `tools-md-rows.md` written; `tools/fpo/TOOLS.md` not edited
- [ ] Not committed (by instruction)
