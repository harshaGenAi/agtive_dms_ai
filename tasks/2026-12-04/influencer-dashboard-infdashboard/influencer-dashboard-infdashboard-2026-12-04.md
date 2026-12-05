# Influencer dashboard (no menu code: `infdashboard`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Influencers have no menu modules (`@influencer_tool(roles=("Influencer",))`), so the folder uses `inf` + module name. Backend-fix id prefix: **IN-D**. Helpers: `ai-layer/tools/influencer/dashboard/metrics.py` (field lists and figures) and `influencer_dashboard_totals.py` (reads every page, totals). Tests: `ai-layer/tests/tools/influencer/test_influencer_dashboard.py` (+ `influencer_dashboard_fixture.py`). Tools: `ai-layer/tools/influencer/dashboard/tools.py`.

## 1. Goal and scope

Answer what an influencer asks about their own performance: how many farmers, campaigns, events, orders, how much earned, conversion, trend over time, best campaigns and territories, which farmers order most, what commission is still pending, and what happened recently. Totals must cover every row, never one page. **Out:** the file export, the campaign filter picker (the campaigns module has it), and the farmer's phone number.

## 2. Base endpoint

`{BASE}/api/v1/influencer/dashboard/...` (dashboard_router, mounted at `/influencer/dashboard`). Header `Authorization: Bearer <token>`. Every route uses `_require_influencer` (org_type INFLUENCER) and builds the service from the caller's own influencer profile (resolved from the JWT user id): every figure is the caller's own and no id is accepted except an optional `campaign_id` filter.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| KPI cards | `GET /kpi-summary` | Tool |
| Funnel | `GET /referral-funnel` | Tool |
| Order and campaign chart | `GET /order-campaign-performance` | Tool |
| Top campaigns | `GET /campaign-performance` | Tool |
| Top territories | `GET /top-territories` | Tool |
| Farmer report | `GET /farmer-report` (paged: `page`, `page_size`, at most 100) | Tool (one page) and new totals tool (every page) |
| Activity feed | `GET /action-log` (paged) | Tool (one page) and new totals tool (every page) |
| Action detail | `GET /action-log/{reference_type}/{reference_id}` | Tool |
| Download | `GET /export` | Skipped (file) |
| Filter picker | `GET /campaigns-dropdown` | Skipped (`list_influencer_my_campaigns` covers it) |

All routes accept `date_from`, `date_to`, `period` (today, this_week, this_month) and `campaign_id`, except the action log (no campaign filter) and the detail route. With no period and no dates the backend covers all time.

## 4. Tools before the rework (8)

`get_influencer_kpi_summary`, `get_influencer_referral_funnel`, `get_influencer_performance_trend`, `get_influencer_top_campaigns`, `get_influencer_top_territories`, `get_influencer_farmer_report`, `list_influencer_action_log`, `get_influencer_action_detail`. None had a field list or a figure. Problems: the farmer report sent each farmer's mobile (the trimmer masked it, but the last four digits showed) and `farmer_user_id`; the action log put rupees and points in one `commission_amount` column; the KPI labels (`referrals`, `visits`) read as people and visits but mean campaigns joined and events attended; no tool said which dates a figure covered; the campaign, territory and farmer lists used the backend default of 10 or 20 rows; and nothing totalled the farmer report or the action log across pages (a question such as "how much commission is pending" needed every page).

## 5. Tool by tool

### `get_influencer_kpi_summary`
- **Endpoint and inputs:** `GET /influencer/dashboard/kpi-summary`. Inputs: date_from, date_to, period, campaign_id (all optional; the period list is the backend's three).
- **Total fields from the backend:** 7 KPI objects (6 with count and growth_pct, earnings with amount, growth_pct and currency): 15 values.
- **Kept:** all 6 counts and growth percents, earnings amount and growth.
- **Removed (not added):** `currency` (always INR).
- **Added after processing:** per KPI `previous_count` and `change` (worked back from the growth percent: previous = now / (1 + growth / 100)), earnings `previous_amount` and `change`; `average_earning_per_order`, `average_earning_per_conversion`, `direct_orders` (orders minus conversions: orders the influencer placed for farmers with no referral link), `compare_available` (false for all-time, where the backend sends no growth), `window` (period, date_from, date_to, campaign_id actually covered) and `meaning` (what each label really counts).
- **Result in numbers:** 14 backend values kept and 24 added or restated, against 15.
- **Tool note:** none.
- **Notes and open points:** growth is empty when the earlier window had no activity (division by zero). IN-D2, IN-D3, IN-D6.

### `get_influencer_referral_funnel`
- **Endpoint and inputs:** `GET /influencer/dashboard/referral-funnel`. Inputs as above.
- **Total fields from the backend:** 6 (visits, referrals, conversions, three rates).
- **Kept (6):** all.
- **Removed (not added):** none.
- **Added after processing:** `has_data`, `weakest_step` (the lower of visit-to-referral and referral-to-conversion), `rates_note` (empty where the earlier count is zero; a rate can pass 100 percent), `window`, `meaning`.
- **Result in numbers:** 6 kept, 5 added.
- **Tool note:** none.
- **Notes and open points:** the three stages are separate counts (events attended, campaigns joined, orders from links), not one group of people, so the rates are not a true conversion funnel. IN-D2.

### `get_influencer_performance_trend`
- **Endpoint and inputs:** `GET /influencer/dashboard/order-campaign-performance`. Inputs: date_from, date_to, period, campaign_id, granularity (daily, weekly, monthly).
- **Total fields from the backend:** granularity plus 5 per point (period_start, period_end, orders, conversions, earnings).
- **Kept:** all.
- **Removed (not added):** none.
- **Added after processing:** per point `direct_orders`; overall `totals` (orders, conversions, direct_orders, earnings), `periods`, `active_periods`, `best_period`, `average_orders_per_period`, `average_earnings_per_period`, `window`.
- **Result in numbers:** 6 per point and 9 overall, against 5 per point.
- **Tool note:** none.
- **Notes and open points:** with no dates or period the range follows the granularity (weekly = this week only), so the description says to pass dates for a longer series; `window` shows the effective range. Empty periods are zero points. Earnings here are approved commission only. IN-D3, IN-D6.

### `get_influencer_top_campaigns`
- **Endpoint and inputs:** `GET /influencer/dashboard/campaign-performance`. Inputs: date_from, date_to, period, campaign_id, limit (new default 25; the backend default is 10).
- **Total fields from the backend:** 5 per campaign (campaign_id, campaign_name, orders, conversions, earnings) and total_count.
- **Kept (4 per campaign):** campaign_id (needed for the campaign filter of other tools), campaign_name, orders, earnings; total_count.
- **Removed (not added):** `conversions` (always equal to orders on this route).
- **Added after processing:** per campaign `earnings_per_order`, `orders_share_pct`, `earnings_share_pct` (of the rows listed); `campaigns_shown`, `shown_totals`, `top_campaign`, `all_campaigns_shown`, `earnings_note`, `window`.
- **Result in numbers:** 7 per campaign and 7 overall, against 5 per campaign and 1.
- **Tool note:** none.
- **Notes and open points:** earnings count all commission including pending; the KPI counts only credited wallet commission (`earnings_note` says so). IN-D3, IN-D5.

### `get_influencer_top_territories`
- **Endpoint and inputs:** `GET /influencer/dashboard/top-territories`. Inputs as above with limit (default 25).
- **Total fields from the backend:** 2 per territory (territory, orders).
- **Kept:** both.
- **Removed (not added):** none.
- **Added after processing:** per territory `share_of_shown_pct`; `territories_shown`, `shown_orders`, `top_territory`, `unknown_orders`, `note`, `window`.
- **Result in numbers:** 3 per territory and 6 overall, against 2.
- **Tool note:** none.
- **Notes and open points:** no total across all territories exists, so shares are of the rows listed. Counts referral and direct orders. IN-D7.

### `get_influencer_farmer_report`
- **Endpoint and inputs:** `GET /influencer/dashboard/farmer-report`. Inputs: date_from, date_to, period, campaign_id, page, page_size (new default 25).
- **Total fields from the backend:** 7 per farmer (farmer_user_id, farmer_name, farmer_mobile, order_count, total_order_value, total_commission, last_order_date) plus total, page, page_size, total_pages.
- **Kept (5):** farmer_name, order_count, total_order_value, total_commission, last_order_date; page, total, total_pages.
- **Removed (not added):** farmer_user_id (internal id), farmer_mobile (phone).
- **Added after processing:** per farmer `average_order_value`, `commission_pct_of_value`, `days_since_last_order`; the note's `window` and `page_totals` (this page only, labelled).
- **Result in numbers:** 8 per farmer, against 7.
- **Tool note:** window, page_totals.
- **Notes and open points:** commission is zero for orders the influencer placed directly (no referral attribution). The route needs the page the model asks for; for all farmers use the totals tool. IN-D1, IN-D7.

### `list_influencer_action_log`
- **Endpoint and inputs:** `GET /influencer/dashboard/action-log`. Inputs: source (order, referral), status, date_from, date_to, period, page, page_size (new default 25).
- **Total fields from the backend:** 9 per action (date, id, source, type, related_to, commission_amount, status, reference_id, reference_type) plus total, page, page_size, total_pages.
- **Kept (8):** date, source, type, related_to (masked, cut to 80 characters), status, reference_id, reference_type; page, total, total_pages.
- **Removed (not added):** `id` (an order number, or code plus date, already in related_to), `commission_amount` (replaced by the two fields below).
- **Added after processing:** `commission_rs` (rupees, orders only), `points` (referral reward points only), `days_ago`; the note's `window` and `page_totals` (actions, by source, order commission by status, referral points by status; this page only).
- **Result in numbers:** 10 per action, against 9.
- **Tool note:** window, page_totals.
- **Notes and open points:** status words differ by source (orders: pending, approved, rejected, cancelled; referrals: pending, released). IN-D4.

### `get_influencer_action_detail`
- **Endpoint and inputs:** `GET /influencer/dashboard/action-log/{reference_type}/{reference_id}`. Inputs: reference_type (order_attribution or referral_tracking), reference_id, both from the action log. The route is scoped by the caller's own influencer and user id in the SQL.
- **Total fields from the backend:** 13 for an order (reference_type, attribution_id, order_id, order_number, campaign_name, order_value, commission_amount, commission_rate, commission_status, attribution_source, referral_code, order_date, territory); 9 for a referral (reference_type, referral_tracking_id, farmer_name, farmer_mobile, referral_code, referral_status, reward_status, reward_points, validated_at).
- **Kept:** order: reference_type, order_id, order_number, campaign_name, order_value, commission_amount, commission_rate, commission_status, attribution_source, referral_code, order_date, territory. Referral: reference_type, farmer_name (masked), referral_code, referral_status, reward_status, reward_points, validated_at.
- **Removed (not added):** attribution_id and referral_tracking_id (the caller already has it as reference_id), farmer_mobile (phone), commission_status_id.
- **Added after processing:** order: `commission_pct_of_value`, `commission_matches_rate` (does order value times rate give the commission), `days_since_order`. Referral: `is_rewarded`, `days_since_validated`.
- **Result in numbers:** order 15 kept or added, against 13; referral 9, against 9.
- **Tool note:** none.
- **Notes and open points:** none.

## 6. New tools

### `get_influencer_farmer_report_totals` (new)
- **Reason:** "how many farmers ordered this month", "how much did my farmers order in total", "who are my best farmers" need every farmer, not the 25 on one page.
- **Endpoint and inputs:** `GET /influencer/dashboard/farmer-report`, every page (100 a page, up to 20 pages, so 2,000 farmers; the note says when the cap is hit). Inputs: date_from, date_to, period, campaign_id.
- **Total fields from the backend:** as the farmer report; only name, orders, value, commission and last order date are read.
- **Kept:** none of the rows are returned; only totals.
- **Removed (not added):** farmer_user_id and farmer_mobile are never requested into the answer.
- **Added after processing:** `window`, farmers, orders, order_value, commission, average_order_value, average_orders_per_farmer, commission_pct_of_value, repeat_farmers, one_order_farmers, farmers_with_no_commission, quiet_farmers (no order for over 30, 60, 90 days), last_order_on, and the top 5 by order value, by orders and by commission (name, orders, order value, commission).
- **Result in numbers:** 17 figures and three top lists.
- **Tool note:** `scan` (farmers_read, farmers_matching, complete, warning).
- **Notes and open points:** a failed page fails the tool rather than giving a partial total.

### `get_influencer_action_totals` (new)
- **Reason:** "how much commission is still pending", "how many reward points are waiting", "commission by month" need every action, and rupees and points must not be added together.
- **Endpoint and inputs:** `GET /influencer/dashboard/action-log`, every page (same cap). Inputs: source, status, date_from, date_to, period.
- **Kept:** none of the rows; only totals.
- **Removed (not added):** reference ids and related_to.
- **Added after processing:** `window`, actions, orders, referrals; `order_commission` (total_rs, by_status with count and rupees, approved_rs, pending_rs, rejected_or_cancelled_rs); `referral_points` (total, by_status, released, pending); `by_month` (actions, order_commission_rs, referral_points); first_action_on, latest_action_on, `note`.
- **Result in numbers:** about 20 figures.
- **Tool note:** `scan`.
- **Notes and open points:** IN-D4.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How am I doing this month? How much have I earned? | Tool | get_influencer_kpi_summary (period=this_month) |
| Did I do better than last month? How much more? | Compute | KPI `previous_count`, `change` |
| How many farmers did I onboard? How many orders did I place for farmers myself? | Compute | KPI registrations, `direct_orders` |
| What is my average earning per order? | Compute | KPI `average_earning_per_order` |
| What is my conversion rate? Where do I lose people? | Compute | get_influencer_referral_funnel (`weakest_step`) |
| How are my earnings trending? Orders week by week? | Compute | get_influencer_performance_trend (dates + granularity) |
| Which week was my best? | Compute | trend `best_period` |
| Which campaign earns me the most? Its share of my earnings? | Compute | get_influencer_top_campaigns |
| Which campaigns earned nothing? | Gap | only campaigns with orders are listed; use list_influencer_my_campaigns |
| Where do my orders come from? Best region? | Tool | get_influencer_top_territories |
| Which farmer orders the most? | Tool | get_influencer_farmer_report (page 1 is the top) |
| How many farmers ordered this month? How much in total? Repeat farmers? Farmers gone quiet? | Compute | get_influencer_farmer_report_totals |
| How much commission is still pending or approved? | Compute | get_influencer_action_totals |
| How many reward points are waiting? | Compute | get_influencer_action_totals (`referral_points`) |
| Commission by month? | Compute | action totals `by_month` |
| What happened recently? Latest commission? | Tool | list_influencer_action_log |
| Details of one commission: rate, status, order? | Tool | get_influencer_action_detail |
| What is a farmer's phone number? | Skipped | never exposed |
| Download my report | Skipped | file export |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| IN-D1 | The farmer report and the referral action detail send `farmer_mobile` (`dashboard_repository.py:506`, `:571`, `:621`; grouped on it at `:580`, `:630`). | Medium | Open | Dropped by the field lists; asserted in the tests. |
| IN-D2 | The KPI labels do not mean what they say: `referrals` is campaigns joined, `visits` is events attended, `demos` is demo enrollments (`dashboard_repository.py` `get_kpi_counts` docstring, `:30`-`:55`). The funnel divides three unrelated counts, so rates pass 100 percent. | Medium | Open | A `meaning` note in the KPI and funnel answers; `rates_note`. |
| IN-D3 | Three different "earnings": the KPI uses wallet ledger credits (`:96`-`:112`, all earn entries), the trend uses approved commission only (`:183`, status CS002), the campaign table uses all commission including pending (`:279`-`:290`). They disagree for the same window. | Medium | Open | Each tool says which one it is; the campaign tool carries `earnings_note`. |
| IN-D4 | The action log's `commission_amount` holds rupees for an order and reward points for a referral (`dashboard_repository.py:404`-`:408`); statuses differ by source, and an unknown commission status id silently reads as `pending` (`:389`). | Medium | Open | Rows split into `commission_rs` and `points`; totals never add them. |
| IN-D5 | The top-campaigns `conversions` always equals `orders`; `total_count` counts only campaigns with orders; default limit 10 (`dashboard_router.py:97`). | Low | Open | Duplicate dropped; the tool asks for 25. |
| IN-D6 | No period and no dates means all time and no growth (`dashboard_service.py:80`-`:88`); an unknown period silently becomes this month (`:74`, `:44`); the trend's range follows its granularity when no dates are given (`:253`-`:262`, router default `"weekly"` at `dashboard_router.py:74`). | Medium | Open | `window` in every answer shows the dates covered; the trend description says to pass dates. |
| IN-D7 | No total across territories; the farmer report gives commission 0 to directly placed orders (`:565`); `_resolve_period` uses the server's `date.today()` (`dashboard_service.py:66`), not India time. | Low | Open | Shares are labelled "of the rows listed"; the window is worked out in IST by the tool, so it can differ by a day near midnight. |

## 9. Checklist and result

- [x] All 8 tools reworked; 2 new tools (farmer report totals, action totals) that read every page.
- [x] No farmer phone, farmer id or attribution id in any answer; related_to and farmer names masked (asserted).
- [x] Rupees and points kept apart; every answer carries the window it covers.
- [x] List tools ask for 25 rows when no limit is given; the page cap (20 pages of 100) is reported in the note.
- [x] Offline check on a fake backend with plain-code expected values (130 farmers, 130 actions, more than one page): `tests/tools/influencer/test_influencer_dashboard.py`, 12 tests passed.
- [x] Odd shapes, a failed second page and backend errors do not raise or hide a partial total.
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
