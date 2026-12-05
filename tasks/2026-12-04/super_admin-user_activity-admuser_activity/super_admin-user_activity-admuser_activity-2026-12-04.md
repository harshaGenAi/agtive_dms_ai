# Super Admin user activity (no menu code: `admuser_activity`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Role-gated with `super_admin_tool()` (org type PLATFORM, role "Super Admin"). Backend-fix id prefix: **AD-U**. Helpers: `ai-layer/tools/super_admin/user_activity/metrics.py` (field lists, figures, name masking) and `super_admin_user_activity_totals.py` (reads every page of the live route, whose rows sit one level down). Tests: `ai-layer/tests/tools/super_admin/test_super_admin_user_activity.py` (+ `super_admin_user_activity_fixture.py`). Tools: `ai-layer/tools/super_admin/user_activity/tools.py`.

## 1. Goal and scope

Answer who and how many are online now, how that changed, and where. The live list describes people (open login sessions), so it is the most privacy-sensitive module here. **Out:** session ids, user ids, IP addresses, the raw login location, the registered address, phone numbers; writes.

## 2. Base endpoint

`{BASE}/api/v1/admin/user-activity/...` (`admin_service/user_activity_router.py`). Header `Authorization: Bearer <token>`. All routes: `RoleChecker(["Super Admin","Platform Admin","Admin"])`. No caller-supplied id is looked up; the geography ids are filters.

## 3. Backend endpoints

| Route | Status |
|---|---|
| `GET /summary` | Tool |
| `GET /trend` | Tool |
| `GET /geography` | Tool |
| `GET /live` (paged: skip, limit at most 100, default 5) | Tool (one page) and new totals tool (every page) |

Filters: `window_minutes` (1 to 1440, default 15), `user_type` (dealers, sub_dealers, retailers, end_users), `state_id`, `territory_id`, `division_id`, `zone_id`; live also `search` (matches the display name only); geography `group_by` (state, city); trend `range` (15min, 30min, 1h, 6h, 24h) with no geography filter.

## 4. Tools before the rework (4)

`admin_get_active_users_summary`, `admin_get_active_users_trend`, `admin_list_live_user_activity`, `admin_get_active_users_by_geography`. Problems: the live list sent `session_id`, `user_id`, `ip_address`, the raw login location and the registered city and state of each person (only the trimmer touched them, and it masks none of these); the live list used the backend default of 5 rows; the tool text said search matches "name or phone" (it matches the name only); the trend returned up to hundreds of points with nothing worked out; the geography table had no limit and no total of all active people; no tool counted across more than one page.

## 5. Tool by tool

### `admin_get_active_users_summary`
- **Endpoint and inputs:** `GET /admin/user-activity/summary`. Inputs: window_minutes, user_type, state_id, territory_id, division_id, zone_id.
- **Total fields from the backend:** 3 headline values + 4 tiles x 4 + `by_type` 4 rows.
- **Kept:** window_minutes, total_active, total_change_pct, the four tiles (count, change_pct, pct_of_total).
- **Removed (not added):** `by_type` (repeats the tiles), each tile's `label` (replaced by `name`).
- **Added after processing:** tile `name`, `largest_group`, `groups_with_nobody_active`, `meaning` (one count per person; partner staff, admins and super admins are in no tile).
- **Result in numbers:** 19 kept and 3 added, against 27.
- **Notes and open points:** AD-U4.

### `admin_get_active_users_trend`
- **Endpoint and inputs:** `GET /admin/user-activity/trend`. Input: range.
- **Total fields from the backend:** range and 6 per snapshot point.
- **Kept:** all, but at most 48 evenly spaced points (first and last always kept).
- **Removed (not added):** points beyond 48 (the summary covers them).
- **Added after processing:** `points_total`, `points_shown`, `summary` over EVERY snapshot (first, latest, peak, lowest, average, change first to latest, per-type average and peak, typical and largest gap in minutes), `meaning`.
- **Notes and open points:** no geography filter; a gap means no snapshot was saved. AD-U5.

### `admin_list_live_user_activity`
- **Endpoint and inputs:** `GET /admin/user-activity/live`. Inputs: window_minutes, user_type, search, state_id, territory_id, division_id, zone_id, skip, limit (new default 25).
- **Total fields from the backend:** 12 per row (session_id, user_id, user_name, user_type, city, state, login_location, registered_city, registered_state, last_active_at, status, device, ip_address) plus total.
- **Kept (8):** user_name (masked: anything shaped like an email or phone blanked, 80 characters), user_type, city, state, status, last_active_at, device.
- **Removed (not added):** `session_id`, `user_id` (internal ids), `ip_address` (a person's network address), `login_location` (raw "city, region, country"; city and state already kept), `registered_city`, `registered_state` (the profile address when the login place differs).
- **Added after processing:** `type_label`, `is_online` (seen in the last 2 minutes), `minutes_since_active`; the note's `page_totals` (sessions, online_now, by_type, by_state; this page only) and `meaning` (a person on two devices appears twice).
- **Result in numbers:** 7 kept and 3 added, against 13.
- **Notes and open points:** AD-U1, AD-U2, AD-U3.

### `admin_get_active_users_by_geography`
- **Endpoint and inputs:** `GET /admin/user-activity/geography`. Inputs: window_minutes, group_by, user_type, geography ids, limit (new, default 25, at most 100; applied by the tool).
- **Total fields from the backend:** group_by, total, withoutLocation and 3 per group (group, active_users, pct_of_total).
- **Kept:** all.
- **Removed (not added):** groups beyond the limit (their users are counted in `users_in_groups_not_shown`).
- **Added after processing:** `rank`, `groups_total`, `groups_shown`, `users_in_groups_not_shown`, `total_active` (placed plus unplaced), `without_location_pct`, `top_group`, `meaning`.

## 6. New tools

### `admin_get_live_activity_totals` (new)
- **Reason:** "how many dealers are online right now", "which states are online", "what devices are in use" need every session, not 25.
- **Endpoint and inputs:** `GET /admin/user-activity/live`, every page (100 a page, up to 20 pages, so 2,000 sessions; the note says when cut). Inputs as the live list without paging.
- **Kept:** none of the rows; only counts. `user_id` is read only to count each person once and is never returned.
- **Added after processing:** `window_minutes`, sessions, distinct_people, people_online_now, people_with_more_than_one_session, by_type, by_state (top 15), by_city (top 15), by_device (top 10), people_with_no_state, last_seen_within_minutes (2, 5, 10, 15), `meaning`.
- **Tool note:** `scan` (sessions_read, sessions_matching, complete, warning).
- **Notes and open points:** the reader handles rows at the top level or one level down (`{"data": {"data": [...]}}`, the deployed shape). A failed page fails the tool.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many users are online? Dealers? Retailers? | Tool | admin_get_active_users_summary |
| Is it more than before? | Tool | summary `change_pct` |
| Who is online now? Which dealers? | Tool | admin_list_live_user_activity (user_type) |
| Is a named dealer online? | Tool | live list `search` (name only) |
| How many are online right now, to the minute? | Compute | admin_get_live_activity_totals (`people_online_now`) |
| Which states or cities are most active? | Compute | admin_get_active_users_by_geography |
| How many people have no known location? | Compute | `withoutLocation`, `without_location_pct` |
| When was the peak today? How did it change? | Compute | admin_get_active_users_trend `summary` |
| What devices are in use? | Compute | totals `by_device` |
| Which people use two devices? | Gap | counted only (`people_with_more_than_one_session`); names are not linked to ids on purpose |
| What is a user's IP address or phone? | Skipped | never exposed |
| Trend for one state | Gap | the trend route has no geography filter |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| AD-U1 | The live list sends each person's `session_id`, `user_id` and `ip_address` (`user_activity_service.py:499`, `:500`, `:514`), the raw login location and the registered city and state. | High | Open | All dropped; asserted in the tests (ids, IP, raw location, phone in a name). |
| AD-U2 | A live row is one session, and `total` counts sessions (`:474`, `:475`), while the summary and geography count people once. The two totals disagree for anyone logged in twice. | Medium | Open | `meaning` notes; the totals tool reports both sessions and distinct people. |
| AD-U3 | `search` matches `user_name` only (`:234`); the old tool text promised phone. For dealer-tier logins it matches the organisation name. | Low | Open | Tool text corrected. |
| AD-U4 | Partner staff, admins and logins with no dealer row fall in no bucket (`_BUCKET_CASE_SQL`) and are in no count. | Medium | Open | Said in `meaning`. |
| AD-U5 | The trend reads snapshots saved every few minutes by a scheduler; a stopped scheduler leaves gaps and there is no geography filter. | Low | Open | `typical_gap_minutes` and `largest_gap_minutes` expose gaps. |
| AD-U6 | The live route loads every active session and pages in Python (`:475`); default limit 5. | Low | Open | The tool asks for 25. |

## 9. Checklist and result

- [x] 4 tools reworked, 1 new (live totals).
- [x] No session id, user id, IP address, raw login location, registered address or phone in any answer (asserted).
- [x] Totals read every page (130 sessions from 110 people in the fixture) and match plain counts; the page cap is reported in the note.
- [x] List and geography tools ask for 25 rows when no limit is given.
- [x] Offline check: `tests/tools/super_admin/test_super_admin_user_activity.py`, 42 tests passed (including every tool against 7 odd reply shapes).
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
