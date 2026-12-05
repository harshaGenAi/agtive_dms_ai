# Influencer notifications (no menu code: `infnotifications`, backend-fix prefix IN-N)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Influencers have no menu modules (`@influencer_tool(roles=("Influencer",))`). Code: `ai-layer/tools/influencer/notifications/tools.py`; helper `influencer_notifications_metrics.py` (field lists, `body` to `message`, masking, totals) built on `tools/farmer/account/metrics.py` (per-row age, totals), `farmer_account_totals.py` (`scan_list`), `tools/fpo/content_support/metrics.py` (`within`, `scan_note`) and `tools/partner/support/metrics.py` (`clean_text`), imported and not changed. Tests: `ai-layer/tests/tools/influencer/test_influencer_notifications.py`, fixture `ai-layer/tests/fixtures/influencer/notifications.py` (9 tests). Twin: `tasks/2026-12-04/fpo-activities-fpoactivities/` (notifications part), `tasks/2026-12-04/farmer-account-frmaccount/`.

## 1. Goal and scope

Answer what an influencer asks about alerts: anything new, how many unread, which are payout or commission alerts, did anything come this week. **Out:** mark-as-read and dismiss (writes).

## 2. Base endpoint

Two feeds, header `Authorization: Bearer <token>`:
- `{BASE}/api/v1/influencer/notifications/` (influencer_service/routers/notification_router.py): `_require_influencer` (org_type INFLUENCER) and `NotificationService(user_id=caller)`. Campaign broadcasts (since the influencer was activated) plus personal payout, commission, onboarding and order alerts; dismissed ones and, while app notifications are switched off, newer ones are held back. Rows: notification_id, title, body, reference_type (equals source), reference_id, source, created_at, is_read.
- `{BASE}/api/v1/notifications/` (common/notification_router.py): `UnifiedNotificationService(user_id=caller, org_type)`; campaign, order, indent and activity sources, with influencer broadcasts when the caller is an influencer. Rows: notification_id, source, type, title, message, is_read, created_at. Payout and commission alerts are NOT in this feed.

Both scope to the caller's own user_id; nothing the caller sends picks another user.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Alerts | `GET /influencer/notifications/` (is_read, source, skip, limit up to 100) | Tool `list_influencer_notifications` |
| Unread count | `GET /influencer/notifications/unread-count` | Tool `get_influencer_unread_notification_count`; also used inside the totals tool |
| Combined feed | `GET /notifications/` (is_read, source, skip, limit up to 100) | Tool `list_influencer_all_notifications` |
| Combined unread count | `GET /notifications/unread-count` | Used inside the totals tool (feed=all) |
| Totals | both lists read page by page | Tool, new `get_influencer_notification_totals` |
| Mark read, dismiss | `PATCH /influencer/notifications/{id}/read`, `DELETE /influencer/notifications/{id}`, `PATCH /notifications/{source}/{id}/read` | Skipped (writes) |

## 4. Tools before the rework (3)

`list_influencer_notifications`, `get_influencer_unread_notification_count`, `list_influencer_all_notifications`. The lists took the backend default of 10 rows, passed the notification text unmasked (an order-on-behalf alert can name a farmer and carry a phone number) and passed internal ids (`notification_id`, `reference_id`). After: 4 tools (1 new).

## 5. Tool by tool

### `list_influencer_notifications`
- **Endpoint and inputs:** `GET /influencer/notifications/`. Inputs: is_read, source (CAMPAIGN, PAYOUT, COMMISSION, ONBOARDING, ORDER_REFERRAL, ORDER_BEHALF), skip, limit (25 default, 100 at most).
- **Total fields from the backend:** 8 per row (notification_id, title, body, reference_type, reference_id, source, created_at, is_read).
- **Kept (5, one renamed):** source, title (masked, 200 characters), message (the backend `body`; masked, cut to 300), is_read, created_at.
- **Removed (not added):** notification_id, reference_id (internal ids), reference_type (equals source).
- **Added after processing (2):** created_on, age_days.
- **Result in numbers:** 7 against 8.
- **Tool note:** `page_totals` (shown, unread, by_source) for the page only, with a pointer to the totals tool.
- **Notes and open points:** IN-N1, IN-N3.

### `get_influencer_unread_notification_count`
- **Endpoint and inputs:** `GET /influencer/notifications/unread-count`. No inputs.
- **Total fields from the backend:** 1 (unread_count). **Kept:** 1. **Removed / added:** none.
- **Notes and open points:** counts the own feed only; for the combined feed use `get_influencer_notification_totals` with feed=all.

### `list_influencer_all_notifications`
- **Endpoint and inputs:** `GET /notifications/`. Inputs: is_read, source (CAMPAIGN, ORDER, INDENT, ACTIVITY), skip, limit (25 default).
- **Total fields from the backend:** 7 per row (notification_id, source, type, title, message, is_read, created_at).
- **Kept (6):** source, type, title (masked), message (masked, 300), is_read, created_at.
- **Removed (not added):** notification_id (internal id).
- **Added after processing (2):** created_on, age_days.
- **Result in numbers:** 8 against 7.
- **Tool note:** `page_totals`.
- **Notes and open points:** IN-N2.

### `get_influencer_notification_totals` (new)
- **Reason:** "how many unread payout alerts, did anything come this week" needs every notification, not a page of 25.
- **Endpoint and inputs:** one of the two lists read page by page (100 per page, up to 20 pages, the note says when the cap is hit) plus the matching `/unread-count`. Inputs: feed (own default, or all), source, date_from, date_to.
- **Added (all computed):** feed, scope, notifications, unread, read, unread_pct, by_source (total and unread each), unread_by_source, by_type (feed=all only; the own feed has no type), received_last_7_days, received_today, newest_days_ago, oldest_unread_days, unread_count_backend, unread_matches (true when the backend count equals the scan; None with a source filter; the cross-check is skipped when a date range is given).
- **Tool note:** `scan` (notifications_read, notifications_matching, complete, warning).

## 6. Questions mapped

| Question | Status | Tool |
|---|---|---|
| Any new notifications? Show unread | Tool | `list_influencer_notifications` (is_read false) |
| Payout alerts / commission alerts | Tool | `list_influencer_notifications` (source) |
| Do I have new notifications? How many unread? | Tool | `get_influencer_unread_notification_count` |
| How many unread payout alerts? Unread by category | Compute | `get_influencer_notification_totals` |
| Did anything come in this week? | Compute | `get_influencer_notification_totals` (date_from) |
| How long has my oldest unread waited? | Compute | `get_influencer_notification_totals` |
| Activity reminders, order and indent alerts | Tool | `list_influencer_all_notifications` (source) |
| Unread across the combined feed | Compute | `get_influencer_notification_totals` (feed all) |
| Mark as read, dismiss | Skipped | writes |

## 7. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| IN-N1 | Notification text can carry a farmer's phone number or email (`ORDER_BEHALF`, `ORDER_REFERRAL` alerts) and nothing masks it in the route | Medium | Open | Title and message masked and cut before the model sees them |
| IN-N2 | Two feeds with different shapes (`body` against `message`, `type` only in one) and different sources; payout and commission alerts only in `/influencer/notifications`, activity and order alerts only in `/notifications` | Low | Open | Tools expose both, the totals tool takes `feed` |
| IN-N3 | The own feed repeats the source in `reference_type` and sends internal ids | Low | Open | Dropped |
| IN-N4 | `/influencer/notifications/` answers 403 for an influencer with no influencer_master row yet (mid-onboarding), while `/notifications/` answers normally | Low | Open | The tool shows the backend refusal as a failure; the combined feed still works |

## 8. Checklist

- [x] Every tool has a field list; every removed field is listed above.
- [x] List tools ask for 25 rows when no limit is given; the totals tool reads every page and says when the cap is hit.
- [x] No phone or email in any output (asserted); the text is masked.
- [x] Scoping read: both feeds key on the caller's own user_id.
- [x] Odd shapes (list, None, text, 500) do not raise, for both feeds.
- [x] Rows file `tools-md-rows.md` written with real field lists.

## 9. Offline question check

`tests/tools/influencer/test_influencer_notifications.py`: 9 tests; counts by source, unread by source, oldest unread age, last 7 days, today, a date range and a source filter on 130 notifications over 2 pages (own feed) and 60 (combined feed) are compared with plain-code counts. No WRONG found.
