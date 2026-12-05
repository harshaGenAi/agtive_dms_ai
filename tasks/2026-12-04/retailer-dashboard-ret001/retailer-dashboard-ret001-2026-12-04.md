# Retailer dashboard (RET001)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Twin: `tasks/2026-12-01/dealer-dashboard-dlr001/` (same route, retailer scoping).

## 1. Goal and scope

The retailer's own dashboard and notification questions ("how is my shop doing", "what needs my attention", "how many unread notifications"). **Out:** every write (mark read, dismiss), the performance route, the child/state/territory filters.

## 2. Base endpoint

`{BASE}/api/v1/dealers/{org_id}/dashboard-overview` and `{BASE}/api/v1/notifications/`. `org_id` comes from the login. Header `Authorization: Bearer <the signed-in user's token>`.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Dashboard | `GET /dealers/{id}/dashboard-overview` (period, child_id, state, territory_id, indent_skip, indent_limit) | Tool (`get_retailer_dashboard`, period only) |
| Performance | `GET /dealers/{id}/performance` | Skipped: login-only check, any id readable (DD2 in the dealer file) |
| Sub-dealer requests | `GET /dealers/{id}/sub-dealer-requests` | Skipped: same, and not a retailer screen |
| Notifications | `GET /notifications/` (is_read, source, skip, limit<=100) | Tool (`list_retailer_notifications`) |
| Unread count | `GET /notifications/unread-count` | Used inside `get_retailer_notification_totals` as a cross-check |
| Mark read | `PATCH /notifications/{source}/{id}/read` and the read-all/dismiss routes | Skipped: writes |

## 4. Tools before the rework (2)

`get_retailer_dashboard` (raw payload, with an `indent_limit` input) and `list_retailer_notifications` (raw rows, backend default 10).

## 5. What the backend does for a retailer (checked in `dealer_service/service.py` `get_dashboard_overview`)

- The SQL is shared by dealer, sub-dealer and retailer. **"Sales" is what the retailer BOUGHT**: `order_master.dealer_id` = the retailer, no `requester_type` filter, cancelled orders included. The retailer's orders list (`order_service/repository.py`) shows only `dealer_id = org` and `requester_type = RETAILER`, i.e. its purchases, so the two agree. What it sold to farmers is not on the dashboard.
- **Receivables**: the code forces `applicable = False` for a RETAILER; the SQL still runs (zeros). **Pending indents**: `indent_master.parent_id = retailer` and status Pending: a retailer is never a parent, so the block is always empty.
- Stock health and low stock come from `inventory_balance` through `warehouse_assignment` of the retailer's own warehouses.

## 6. Tool by tool

Helpers: `tools/retailer/dashboard/metrics.py` (wraps `dealer_dashboard_metrics.add_dashboard_figures`) and `retailer_dashboard_totals.py` (a safe wrapper of partner `scan_orders`).

### `get_retailer_dashboard`
- **Endpoint and inputs:** `GET /dealers/{org_id}/dashboard-overview`. Input: period (7 to 365, default 30). **Removed input:** `indent_limit` (the block it sizes is always empty for a retailer). Not exposed: child_id, state, territory_id, indent_skip.
- **Total fields from the backend:** 7 top-level keys: kpis (4 cards), avg_order_value, sales_order_trend (3 per bucket), stock_health (total_skus + 3 buckets), receivables_ageing, pending_indents.
- **Kept:** the kpis (renamed bought_value, bought_orders, low_stock_items), avg_order_value, the trend (bucket, bought_value, orders), the stock health.
- **Removed (not added):** receivables (replaced by `{applicable: false}`), the outstanding card, pending indents block (always empty; dropped unless the backend sends some), `change_pct` of low stock (always null), raw key names.
- **Added:** `window`; `previous_value`, `change_value` on each KPI; `trend_totals` (value, orders, avg order value, empty buckets, best bucket, latest vs previous bucket); `stock` (healthy_pct, at_risk_pct); `attention` (out of stock SKUs, low stock SKUs, purchases down 20% or more); `definitions` in the note.
- **Result in numbers:** about 35 figures returned, against about 30 values in the payload that apply to a retailer.
- **Notes and open points:** RD1, RD2, RD3.

### `list_retailer_notifications`
- **Endpoint and inputs:** `GET /notifications/`. Inputs: is_read, source, skip, limit (default now 25, not the backend's 10).
- **Total fields from the backend:** 7 per row (notification_id, source, type, title, message, is_read, created_at).
- **Kept:** source, type, title, message (masked and cut to 300 characters), is_read, created_at.
- **Removed:** notification_id (the mark-read route is a write, not exposed).
- **Added:** `created_on`, `age_days`; note `page_totals` (this page only: shown, unread, by source).
- **Notes:** RD3.

## 7. New tools

### `get_retailer_notification_totals`
- **Reason:** "how many unread notifications, by source" needs every page, and the list is paged at 100.
- **Endpoint and inputs:** `GET /notifications/` read page by page (cap 20 pages of 100, the note says when hit) plus `/notifications/unread-count`. Inputs: source, date_from, date_to.
- **Returns:** notifications, unread, read, unread_pct, by_source (total, unread), unread_by_source, by_type (top 10), received_today, received_last_7_days, newest_days_ago, oldest_unread_days, unread_count_backend and unread_matches (no date filter and no source).

## 8. Questions

| Question | Status | Tool |
|---|---|---|
| How is my shop doing? | Combine | get_retailer_dashboard, plus the retailer order tools for what I sold |
| How much did I buy this month, against last month? | Compute | get_retailer_dashboard (`kpis.bought_value`) |
| How many orders did I place this quarter? | Tool | get_retailer_dashboard (period 90) |
| What is my average order value? | Tool | get_retailer_dashboard |
| Which week did I buy the most? | Compute | get_retailer_dashboard (`trend_totals.best_bucket`) |
| What needs my attention? | Compute | get_retailer_dashboard (`attention`) |
| How is my stock health, how many SKUs are low or out? | Compute | get_retailer_dashboard (`stock`) |
| How much do customers owe me? | Gap by design | retailers issue no invoices; `receivables.applicable` is false |
| How many indent requests wait for me? | Gap by design | a retailer receives none |
| What did I sell to farmers this month? | Gap | not on the dashboard; the retailer order tools |
| Any new notifications? | Tool | list_retailer_notifications (is_read false) |
| How many unread notifications, by source? | Compute | get_retailer_notification_totals |
| Did anything come in this week? | Compute | get_retailer_notification_totals |
| Which notifications are about my orders? | Tool | list_retailer_notifications (source ORDER) |

## 9. Backend fixes (not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| RD1 | High | Open | `total_sales` and `total_orders` (and the trend) are the retailer's purchases, with cancelled orders, named "sales". A retailer reads them as shop sales to farmers. The AI layer renames them. |
| RD2 | Low | Open | The query runs the receivable and pending-indent subqueries for a retailer although they cannot return anything; the response should omit them rather than send zeros with `applicable: false`. |
| RD3 | Low | Open | `/notifications/` has no date filter and no unread-by-source count; the AI layer reads every page. Notification text may contain phone numbers and emails; the AI layer masks them. |

## 10. Checklist and question check

- [x] Both routes the retailer uses are tools; the writes and the id-taking routes are skipped.
- [x] Computed fields in the output; removed fields listed above.
- [x] `TOOLS.md` rows in `tools-md-rows.md`.
- [x] Tests: `tests/tools/retailer/test_retailer_dashboard.py`, 8 pass (expected values worked out in plain code from made-up payloads: previous value 120,000, change -30,000, shares 70 and 30, unread 3 of 4, by source, ages). Odd payloads (list, None, text) do not raise.
- [ ] No live check; not run against a real retailer login. RD1 should be confirmed against real orders.
