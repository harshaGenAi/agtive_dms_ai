# Dealer dashboard (DLR001)

Written 2026-12-01. Method: `tasks/MODULE_WORKFLOW.md`. Conceptual partner twin: `tasks/2026-12-01/partner-dashboard-prt001/` (different route and a different payload).

## 1. Goal and scope

The dealer's own dashboard and performance questions ("how is my business doing", "what do my sub-dealers owe me", "which products am I buying more of"), with worked-out figures. **Out:** every write, the dealer detail tabs of other dealers, and the dealer routes that take another dealer's id.

## 2. Base endpoint

`{BASE}/api/v1/dealers/{org_id}/...` (dealer_service router, mounted at `/dealers`). `org_id` is filled from the login, never from the model. Header `Authorization: Bearer <the signed-in user's token>`.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Dashboard | `GET /dealers/{id}/dashboard-overview` (period, child_id, state, territory_id, indent_skip, indent_limit) | Tool (`get_my_dashboard`) |
| Performance | `GET /dealers/{id}/performance` (period) | Tool (`get_my_performance`) |
| Sub-dealer requests | `GET /dealers/{id}/sub-dealer-requests` | Other module (network, DLR008) |

## 4. Tools before the rework (2)

`get_my_dashboard` and `get_my_performance`, returning the backend payloads whole.

## 5. What the backend figures really mean (checked in `dealer_service/service.py`)

- **"Sales" is what the dealer bought.** `total_sales`, `total_orders`, the trend and the performance chart all sum `order_master` rows where `dealer_id` is the dealer. In the order module that column is the buyer, so these are the dealer's purchases from its partner, cancelled orders included. What the dealer sold to its sub-dealers, retailers and farmers is not on either route. The tools rename them `bought_value` and `bought_orders`, and point to `get_my_order_totals` for sales (a Combine answered by the orders module).
- **Outstanding payments** are unpaid invoices the dealer issued (`partner_id` = the dealer): what its network owes the dealer.
- **Pending indents** are indents raised to the dealer (`parent_id` = the dealer) that wait for it; the field called `product_count` is the total quantity.
- **Performance `total_sales` and `total_indents` are all time**, not the period. Only the weekly chart follows `period`.

## 6. Tool by tool

Helper: `tools/dealer/dashboard/metrics.py`. The dealer's `{org_id}` comes from the login.

### `get_my_dashboard`
- **Endpoint and inputs:** `GET /dealers/{org_id}/dashboard-overview`. Inputs: period (7 to 365, default 30), child_id, state, territory_id, indent_limit (1 to 50, default 5). Not exposed: `indent_skip`.
- **Total fields from the backend:** 7 top-level keys: kpis (4 cards: total_sales and total_orders with 2 fields each, outstanding_payments with 4, low_stock_items with 2), avg_order_value, sales_order_trend (3 per bucket), stock_health (total_skus and 3 buckets), receivables_ageing (total_outstanding, applicable and 5 buckets of 3), pending_indents (total and items of 6).
- **Kept:** every figure, renamed where it was mislabelled: total_sales to `bought_value`, total_orders to `bought_orders`, outstanding_payments to `outstanding_receivable`, sales_value to `bought_value` and order_volume to `orders` in the trend, `product_count` to `total_qty` on an indent, business_name to `from`. avg_order_value, the 5 ageing buckets and the 3 stock buckets are kept as they are.
- **Removed:** `change_pct` of low_stock_items (always null); `applicable` is moved to the receivables; the trend's raw key names; `network_type`-only duplicates; the ids none of the tools need (the indent id is kept because `get_my_indent` takes it).
- **Added:** `window` (period_days, from_date, to_date, group_by); on each KPI `previous_value` and `change_value` (worked out from the change percent); `outstanding_receivable.avg_per_invoice`; `trend_totals` (bought_value, orders, avg_order_value, buckets, empty_buckets, best_bucket, latest_vs_previous_bucket_pct, latest_bucket_is_partial); `stock` (healthy_pct, at_risk_pct); `receivables` (not_due, past_due, past_due_pct, more_than_30_days_late, more_than_60_days_late, largest_past_due_bucket, split_check); `pending_indents_summary` (total_pending, shown, value_shown, oldest_shown_days, more_not_shown); `days_waiting` on each indent.
- **Result in numbers:** about 55 figures returned, against about 50 values in the payload.
- **Tool note:** `definitions` (what bought_value, previous_value, outstanding, receivables, stock and pending indents mean).
- **Notes and open points:** DD1, DD5, DD6, DD7.

### `get_my_performance`
- **Endpoint and inputs:** `GET /dealers/{org_id}/performance`. Input: period (7 to 365, sets only the weekly chart).
- **Total fields from the backend:** 6 top-level (total_sales, total_indents, deliveries_today, satisfaction, sales_chart with 2 per week, product_trends with 4 per product).
- **Kept:** all except satisfaction, regrouped: `lifetime` (total_bought_value, indents_raised, deliveries_today), `chart` (week, bought_value), `product_trends` (product_name, last_month, this_month).
- **Removed:** `satisfaction` (always null); the backend's `change_pct` on a product (it shows 0 when last month had none, which reads as "flat" when the product is new).
- **Added:** `chart_totals` (period_days, bought_value, weeks_with_orders, avg_per_week_with_orders, best_week, latest_vs_previous_week_pct, latest_week_is_partial); on each product `change_qty`, `change_pct` (empty when last month was 0) and `trend` (up, down, new, stopped, flat); `product_trends_summary` (this and last month units, change_pct, days_into_this_month, new, stopped, biggest_riser, biggest_faller).
- **Notes and open points:** DD1 to DD4, DD8.

## 7. New tools

None. Sales to the network is a Combine that `get_my_order_totals` (orders module, DLR006) already answers; a third dashboard tool would repeat it.

## 8. Questions

| Question | Status | Tool |
|---|---|---|
| How is my business doing? | Combine | get_my_dashboard, plus get_my_order_totals for what I sold |
| How much did I buy this month, and against last month? | Compute | get_my_dashboard (`bought_value` with `previous_value`) |
| How many orders did I place this quarter? | Tool | get_my_dashboard (period 90) |
| How much did I sell this month? | Combine | get_my_order_totals (sold) |
| What is my average order value? | Tool | get_my_dashboard |
| Which week did I buy the most? | Compute | get_my_dashboard (`trend_totals.best_bucket`) or get_my_performance (`chart_totals.best_week`) |
| How much do my sub-dealers owe me? | Tool | get_my_dashboard (`receivables.total_outstanding`) |
| How much of it is overdue, and over 60 days? | Compute | get_my_dashboard (`receivables`) |
| How much is owed by sub-dealers in one state? | Tool | get_my_dashboard (state) |
| How many indents are waiting for me, and for how long? | Compute | get_my_dashboard (`pending_indents_summary`) |
| How is my stock health? | Compute | get_my_dashboard (`stock`) |
| Which products am I buying more or less of? | Compute | get_my_performance (`product_trends`, riser, faller) |
| Which products did I start or stop buying? | Compute | get_my_performance (`new`, `stopped`) |
| How many deliveries today? | Tool | get_my_performance (`lifetime.deliveries_today`) |
| My total purchases ever? | Tool | get_my_performance (`lifetime.total_bought_value`) |
| Customer satisfaction | Gap | the backend returns nothing (DD8) |

## 9. Backend fixes (not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| DD1 | High | Open | `total_sales`, `total_orders`, the trend and the performance chart are the dealer's purchases (orders where it is the buyer), named "sales", with cancelled orders included. A dealer reads them as sales. Rename them, filter cancelled orders, and add the sold side (`parent_type = DEALER` and `partner_id` = the dealer). The AI layer renames them and points to `get_my_order_totals`. |
| DD2 | High | Open | `GET /dealers/{id}/performance` (and `sub-dealer-requests`) check only that the caller is logged in, so any user can read any dealer's figures by id. The AI layer always fills the id from the login. |
| DD3 | Medium | Open | Performance `total_sales` and `total_indents` ignore `period` (all time); only the chart follows it. The route accepts a period and implies the rest follows. |
| DD4 | Medium | Open | Performance product trends: last month is `BETWEEN first_day AND last_day` on a timestamp, so the last day of last month is cut at midnight; and "this month" is the month so far against all of last month. |
| DD5 | Medium | Open | The outstanding card's `change_pct` compares today's whole balance with the balance of invoices dated in the previous window, so it is not like for like. |
| DD6 | Low | Open | A pending indent's `product_count` is `total_qty` (a quantity). |
| DD7 | Low | To verify | Stock health counts a SKU in each bucket it appears in across warehouses, and `total_skus` is the sum of the buckets, so a product in two warehouses can count twice. The low-stock KPI excludes out-of-stock SKUs. |
| DD8 | Low | Open | `satisfaction` is always null; `deliveries_today` counts orders with status Delivered whose `updated_at` is today, not delivered today. |

## 10. Checklist and question check

- [x] Both dealer dashboard routes are tools; the sub-dealer requests route belongs to the network module.
- [x] Computed fields are in the output; every renamed and removed field is listed above.
- [x] `TOOLS.md` rows are in `tools-md-rows.md` (the lead merges them).
- [x] Tests: `tests/tools/dealer/test_dealer_dashboard.py`, 15 pass. Expected values are worked out in plain code from the made-up payloads (previous values 100,000 and 15, trend total 120,000 equal to the KPI, receivables 40,000 past due and 13,000 over 60 days, indent waits 10 and 2 days, product trends up, down, new, stopped and flat). Odd payloads (empty, null, wrong type) do not raise.
- [ ] No live check, and nothing checked against a real dealer login. DD1 should be confirmed against real orders before the rename is relied on.
