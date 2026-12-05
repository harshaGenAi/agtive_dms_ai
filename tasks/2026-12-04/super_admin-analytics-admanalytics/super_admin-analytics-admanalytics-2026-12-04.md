# Super Admin analytics (no menu code: `admanalytics`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Super Admin (org type PLATFORM, role "Super Admin") has no menu modules, so tools are role-gated with `super_admin_tool()`. Backend-fix id prefix: **AD-A**. Helpers: `ai-layer/tools/super_admin/analytics/metrics.py` (field lists and figures; reuses the partner order, invoice, stock and campaign analytics helpers by import). Tests: `ai-layer/tests/tools/super_admin/test_super_admin_analytics.py` (+ `super_admin_analytics_fixture.py`). Tools: `ai-layer/tools/super_admin/analytics/tools.py`.

## 1. Goal and scope

Answer the platform owner's questions about orders, invoices, stock, campaigns and loyalty across every partner, and about headline account counts: how many orders, how much is overdue, which partner is weakest, which products are slow, how many points were redeemed. Every figure says which dates it covers. **Out:** the export route (a file, and it only reformats data the caller sends), writes. Rows describe organisations (partners, dealers by name), never people.

## 2. Base endpoint

`{BASE}/api/v1/admin/analytics/...` (`admin_analytics_router`, `reports_service/admin_router.py`) and `{BASE}/api/v1/admin/stats` (`admin_service/routers/admin_routers.py:37`). Header `Authorization: Bearer <token>`. Analytics routes: `RoleChecker(["Super Admin","Admin","Platform Admin"])`; stats: `["Super Admin","Admin"]`. The partner_id query is a filter the Super Admin may set to any partner (no ownership check by design: the role is the platform owner).

## 3. Backend endpoints

| Route | Status |
|---|---|
| `GET /admin/analytics/orders` | Tool |
| `GET /admin/analytics/invoices` | Tool |
| `GET /admin/analytics/inventory` | Tool |
| `GET /admin/analytics/campaigns` | Tool |
| `GET /admin/analytics/rewards` | Tool |
| `GET /admin/stats` | Tool |
| `POST /admin/analytics/export` | Skipped (file, POST) |

All analytics routes: `partner_id` (omit = all partners, adds `partner_breakdown`), `date_from`, `date_to` (both omitted = last 30 days; inventory = live snapshot). Extras: orders `category_id`, `territory`, `top_products_limit`; invoices `top_dealers_limit`, `risk_bucket`; inventory `category_id`, `fast_moving_limit`, `slow_moving_limit`; campaigns `top_campaigns_limit`. The geography filters the partner inventory route has are not on the platform route.

## 4. Tools before the rework (6)

`admin_get_campaign_analytics`, `admin_get_inventory_analytics`, `admin_get_invoice_analytics`, `admin_get_order_analytics`, `admin_get_reward_analytics`, `admin_get_system_stats`. None had a field list or a figure; the backend answers went through whole. Problems: no tool said which dates a figure covered; no shares, ranks or totals over the partner breakdown; the top-N lists used the backend default of 5; inventory and reward answers carried `stale_partners[].error`, the raw error text of a failed snapshot run, which can name a database host and user; `/admin/stats` carried a hard-coded `db_status`; "total users" was easy to read as people online.

## 5. Tool by tool

Shared figures come from the partner helpers (`om`, `im`, `sm`, `cm`); each tool adds the breakdown figures below.

### `admin_get_order_analytics`
- **Endpoint and inputs:** `GET /admin/analytics/orders`. Inputs: partner_id, date_from, date_to, category_id, territory, top_products_limit (default now 10; backend 5).
- **Total fields from the backend:** summary 15, order_trend 3 per week, order_status 3 groups, indent_vs_order_conversion 3 per week, top_ordered_products 5 per product, purchase_returns 5, partner_breakdown 8 per partner.
- **Kept:** all of summary, order_trend (week_start, order_count), order_status, indent_vs_order_conversion, top products and returns (rank, product_name, quantity, amount, avg_price, shares), partner_breakdown (partner_id, partner_name, partner_code, the five order counts, order_conversion_rate).
- **Removed (not added):** `sku_id` and the weekly label in trend rows (internal id, duplicate).
- **Added after processing:** `period` (dates, days, basis, the earlier period compared with), `summary.avg_orders_per_day`, `order_trend_summary` (busiest and quietest week, weeks with no orders), `indent_vs_order_totals`, product ranks and shares with `*_totals`; per partner `orders_share_pct`, `cancel_rate_pct`, `rank`; `partner_breakdown_totals` (partners, with and without orders, orders, completed, pending, cancelled, top_partner, platform_orders_not_in_breakdown, cap).
- **Result in numbers:** about 60 backend values kept and 25 added.
- **Tool note:** `definitions` (scope, breakdown, conversion rate, weeks, change_pct).
- **Notes and open points:** `order_conversion_rate` is completed over all orders, not indents turned into orders. The breakdown has no "Others" row, so `platform_orders_not_in_breakdown` shows the gap. AD-A1, AD-A5.

### `admin_get_invoice_analytics`
- **Endpoint and inputs:** `GET /admin/analytics/invoices`. Inputs: partner_id, date_from, date_to, top_dealers_limit (default 10), risk_bucket.
- **Total fields from the backend:** summary 6, trend 3 per month, status 4 x 2, aging 2 per bucket, dealer_outstanding about 8 per dealer (name, code, ids and the latest billed-to block), receivables_vs_payables 5, breakdown 9 per partner.
- **Kept:** summary, invoice_status, trend (month, invoiced_value), aging (bucket, outstanding_amount), dealer_outstanding (dealer_id, dealer_name, dealer_code, outstanding_amount, invoice_count), breakdown (partner ids and names, the five amounts, collection_rate).
- **Removed (not added):** `billed_to` (a billing name and address block), `receivables_vs_payables` (payables are always 0 for the platform and receivables repeat outstanding), the trend `label`.
- **Added after processing:** `period`, `summary.outstanding_amount` (pending plus overdue) and `overdue_pct_of_outstanding`, `invoice_trend_summary`, aging `share_pct` with `outstanding_aging_summary` (over 60 days), dealer `rank` and share with `dealer_outstanding_totals`; per partner `outstanding_amount`, `outstanding_share_pct`, `overdue_pct_of_outstanding`, `rank`; `partner_breakdown_totals` (partners, invoiced, paid, pending, overdue, credited, outstanding, collection_rate, partners_with_overdue, top_outstanding_partner, non_partner_outstanding).
- **Result in numbers:** about 45 kept and 22 added.
- **Tool note:** `definitions`.
- **Notes and open points:** the breakdown has an "Others / Non-partner" row (no partner_id) that is kept and counted apart. Dealers are shown by organisation name. AD-A1.

### `admin_get_inventory_analytics`
- **Endpoint and inputs:** `GET /admin/analytics/inventory`. Inputs: partner_id, date_from, date_to, category_id, fast_moving_limit and slow_moving_limit (default 10).
- **Total fields from the backend:** summary 11, fast and slow products 5 each, availability 4, value by category 3, aging 3, breakdown 7 per partner, data_as_of, stale_partners 3 per partner.
- **Kept:** summary, products (product_name, category_name, qty_moved), availability, category value, aging, breakdown (partner ids and names, value, SKUs, low and out of stock, is_isolated), data_as_of.
- **Removed (not added):** `sku_id`, `category_id`, `cogs` in product rows (internal ids, cost); `stale_partners[].error` (raw error text: host and login name), replaced by `last_run_failed`.
- **Added after processing:** `period` (movement dates and stock as-of), `summary.stock_turnover_days`, ranks, category `share_pct`, `inventory_value_summary`, aging shares; stale partners with `partner_name`, `never_captured`, `last_run_failed`, `stale_partner_count`; per partner `value_share_pct`, `low_or_out_pct_of_skus`, `rank`; `partner_breakdown_totals`.
- **Tool note:** `definitions` (scope is the whole network of each partner, not only the partner's own warehouses).
- **Notes and open points:** AD-A1, AD-A2.

### `admin_get_campaign_analytics`
- **Endpoint and inputs:** `GET /admin/analytics/campaigns`. Inputs: partner_id, date_from, date_to, top_campaigns_limit (default 10).
- **Total fields from the backend:** summary 10, performance 3, participation trend 3, funnel 3, contribution 4, breakdown 7.
- **Kept:** all except the trend's `participants`.
- **Removed (not added):** `participants` per week (equal to orders).
- **Added after processing:** `period`, `summary.avg_order_value`, `participation_trend_summary`, `top_campaign`; per partner `avg_order_value`, `revenue_share_pct`, `rank`; `partner_breakdown_totals`.
- **Notes and open points:** `total_participants` is lifetime link clicks, not people (said in `definitions`).

### `admin_get_reward_analytics`
- **Endpoint and inputs:** `GET /admin/analytics/rewards`. Inputs: partner_id, date_from, date_to.
- **Total fields from the backend:** period 2, summary 10, trend 6 per bucket, top rewards 4, tiers 5 per tier, programs 4, data_as_of, stale_partners 3, breakdown 7.
- **Kept:** period, summary, trend (label, dates, issued, redeemed), top rewards (label, redemptions, points), tiers (label, members, pct), programs (program_name, issued, redeemed), breakdown.
- **Removed (not added):** `reward_key`, tier `key`, `level`, `color`, program `program_id` (internal ids, display colours); stale `error`.
- **Added after processing:** `has_data`, `period.days`, `summary.net_points_outstanding`, `avg_points_per_member`, `points_trend_summary`, reward `rank` and `redemptions_share_pct`, `top_redeemed_rewards_totals`, program `redemption_rate`, stale names; per partner `net_points_outstanding`, `issued_share_pct`, `rank`; `partner_breakdown_totals`.
- **Notes and open points:** loyalty data exists only for partners with their own database; others count as zero. AD-A2, AD-A4.

### `admin_get_system_stats`
- **Endpoint and inputs:** `GET /admin/stats`. No inputs.
- **Total fields from the backend:** 5 (total_users, active_users, admin_count, super_admin_count, db_status).
- **Kept:** the four counts. **Removed (not added):** `db_status` (hard-coded "HEALTHY", AD-A3).
- **Added after processing:** `inactive_users`, `active_users_pct`, `other_users`, and `definitions` in the note (rows of every portal; active = flag on, not online; admin_count is role Admin only).
- **Result in numbers:** 4 kept and 3 added, against 5.

## 6. New tools

### `admin_get_partner_scorecard` (new)
- **Reason:** "compare my partners", "which partner is weakest", "which partners have overdue invoices" need the four breakdowns side by side; each analytics route gives one.
- **Endpoint and inputs:** four calls, `GET /admin/analytics/orders`, `/invoices`, `/inventory`, `/campaigns`, reading only `partner_breakdown`. Inputs: date_from, date_to, sort_by (orders, invoiced, outstanding, overdue, stock_value, campaign_revenue; default orders), limit (25 default, at most 100).
- **Kept:** per partner partner_id, name, code, `is_partner`, orders, completed and cancelled orders, invoiced value, paid, outstanding, overdue, collection rate, stock value, low and out-of-stock items, campaign orders and revenue.
- **Removed (not added):** everything else in the four answers.
- **Added after processing:** `cancel_rate_pct`, `overdue_pct_of_invoiced`, `rank`; `totals` over every partner (not only the rows shown), `rows_total`, `unavailable` (parts that could not be read; their figures are null).
- **Tool note:** scope. A failed part never hides the others; the tool fails only when all four fail.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many orders this month? Compared with last month? | Compute | admin_get_order_analytics (`summary`, `period`, change_pct) |
| Which partner has the most orders? Share? Who has none? | Compute | order analytics `partner_breakdown`, `partner_breakdown_totals` |
| Busiest week? | Compute | `order_trend_summary` |
| Top products by quantity? Most returned? | Compute | `top_ordered_products`, `purchase_returns` |
| How much is billed, collected, overdue, outstanding? | Compute | admin_get_invoice_analytics |
| Which dealers owe the most? | Tool | `dealer_outstanding` (top_dealers_limit) |
| Which partner has the most outstanding or the highest overdue share? | Compute | invoice breakdown, or admin_get_partner_scorecard |
| How much is overdue by more than 60 days? | Compute | `outstanding_aging_summary` |
| Total stock value? Which partner holds the most? | Compute | admin_get_inventory_analytics breakdown |
| Slow and fast movers? Low and out of stock? | Tool | inventory analytics |
| Whose stock figures are out of date? | Compute | `stale_partners` (names) |
| How are campaigns performing? Best partner and best campaign? | Compute | admin_get_campaign_analytics |
| Points issued, redeemed, redemption rate, tiers? | Compute | admin_get_reward_analytics |
| Compare all partners on orders, money, stock and campaigns | Combine | admin_get_partner_scorecard |
| How many accounts are on the platform? Inactive? | Compute | admin_get_system_stats |
| Is the database healthy? | Gap | the backend field is hard-coded (AD-A3); `admin_list_active_partners_with_db_status` checks partner databases |
| Per-day orders | Gap | the route returns weekly buckets only |
| Export to Excel or PDF | Skipped | file |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| AD-A1 | The partner breakdown reads at most 500 active partners (`reports_service/admin_router.py:60`, `limit=500`); beyond that partners vanish silently and rows no longer add up to the tiles. | Medium | Open | `partner_breakdown_totals.cap` says so; orders show `platform_orders_not_in_breakdown`. |
| AD-A2 | `stale_partners[].error` sends the raw error text of a failed snapshot run (`partner_inventory_snapshot.py:421`, `reward_analytics.py:546`); it can name a database host or login name. | High | Open | Reduced to the flag `last_run_failed`; asserted in tests. |
| AD-A3 | `/admin/stats` hard-codes `db_status="HEALTHY"` (`admin_service.py:41`), counts every user row (soft-deleted too, unverified) and `admin_count` is role Admin only. | Medium | Open | `db_status` dropped; `definitions` explain the counts. |
| AD-A4 | Reward analytics is empty for partners without their own database and says nothing; the breakdown lists only isolated partners (`reward_analytics.py:510`-`:566`). | Medium | Open | `has_data` and a scope definition. |
| AD-A5 | `order_conversion_rate` is completed over all orders, not indent-to-order conversion (`repository.py` `get_order_analytics`). | Low | Open | Said in `definitions`. |
| AD-A6 | The order breakdown has no "Others / Non-partner" row, unlike invoices and inventory, so it may not sum to the summary. | Low | Open | `platform_orders_not_in_breakdown`. |

## 9. Checklist and result

- [x] 6 tools reworked, 1 new (scorecard); every answer says which dates it covers.
- [x] Shares, ranks and totals over the partner breakdown; totals tool reads all four breakdowns.
- [x] No raw error text, billed-to block, internal id or colour in any answer (asserted: owner contacts, GST, street address, database error, host, login name).
- [x] Top-N lists ask for 10 when no limit is given; the scorecard asks for 25 rows.
- [x] Offline check on a fake backend with plain-code expected values: `tests/tools/super_admin/test_super_admin_analytics.py`, 58 tests passed (including every tool against 8 odd reply shapes).
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
