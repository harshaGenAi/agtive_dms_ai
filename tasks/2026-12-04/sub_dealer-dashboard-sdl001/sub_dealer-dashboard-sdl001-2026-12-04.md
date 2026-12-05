# Sub-Dealer dashboard (SDL001): module file, 2026-12-04

## 1. Goal
Rework the 3 dashboard tools so the figures are named for what they are for a sub-dealer, add previous values, shares, waits and an attention list, total every page for notifications, and list removed fields. Offline only: no live check was run.

The dashboard SQL is shared by dealer, sub-dealer and retailer. For a sub-dealer:
- "sales" is what it BOUGHT from its parent (cancelled orders included), renamed `bought_*`.
- Receivables are invoices the sub-dealer issued to its retailers.
- Pending indents are those raised by its retailers.

## 2. Base endpoint
`{BASE}/dealers/{org_id}/...` and `{BASE}/notifications/...`. The own id comes from the login.

## 3. Backend endpoints used
| Endpoint | Tool |
|---|---|
| `GET /dealers/{org_id}/dashboard-overview` | `get_sub_dealer_dashboard` |
| `GET /dealers/{org_id}/performance` | `get_sub_dealer_performance` |
| `GET /notifications/` | `list_sub_dealer_notifications`, `get_sub_dealer_notification_totals` (every page) |
| `GET /notifications/unread-count` | `get_sub_dealer_notification_totals` (cross-check) |

## 4. Tools before (3)
`get_sub_dealer_dashboard`, `get_sub_dealer_performance`, `list_sub_dealer_notifications`.

## 5. Backend behaviour that shaped the tools
- Overview `total_sales` and `total_orders` are purchases, cancelled orders included (SD-H1).
- `/performance` has no ownership check (SD-H2); the id comes from the login.
- Performance `total_sales` and `total_indents` are lifetime and ignore `period`; `period` sets only the weekly chart (SD-H3).
- Notification text can hold phone numbers and emails, so title and message are masked.

## 6. Tool by tool

### get_sub_dealer_dashboard (changed)
**Inputs:** period (7 to 365, default 30), child_id, state, territory_id, indent_limit. **Kept:** window, kpis, avg_order_value, trend, trend_totals, stock, receivables, pending indents. **Added:** `bought_value` and `bought_orders` with previous_value and change_value; outstanding_receivable with avg_per_invoice; trend_totals (totals, empty buckets, best bucket, latest vs previous); stock healthy_pct and at_risk_pct; receivables past_due, past_due_pct, more_than_30_days_late, more_than_60_days_late, largest_past_due_bucket; pending_indents_summary (total, shown, more_not_shown, value_shown, oldest_shown_days); each pending indent with days_waiting; `attention` list (out of stock, low stock, 60+ days late, pending retailer indents, purchases down 20% or more). **Removed / why:** `total_sales` and `sales_value` names (misleading), indent ids and contact fields, `applicable` flags.

### get_sub_dealer_performance (changed)
**Inputs:** period. **Kept:** lifetime (total_bought_value, indents_raised, deliveries_today), weekly chart, product trends. **Added:** chart_totals (bought_value, best_week, latest_vs_previous_week_pct), per-product change_qty and trend (up, down, new, stopped, flat), product_trends_summary (this and last month units, biggest riser and faller, days into month). **Removed:** `satisfaction` (always null, SD-H8).

### list_sub_dealer_notifications (changed)
25 default (max 100) with total. **Inputs:** is_read, source, skip, limit. **Kept:** source, type, title, message, is_read, created_at. **Added:** created_on, age_days; note page_totals (unread). **Removed:** notification_id, user ids. Title and message have phones, emails and PAN masked.

### get_sub_dealer_notification_totals (new)
Totals over every notification: total, unread, read, unread_pct, by_source (total, unread), unread_by_source, received_today, received_last_7_days, oldest_unread_days, and the backend `unread_count_backend` with `unread_matches`. **Inputs:** source, date_from, date_to.

## 7. New tools
`get_sub_dealer_notification_totals`. Tools after: 4.

## 8. Questions
| Question | Class | Tool |
|---|---|---|
| How much did I buy this month, and versus last? | Tool | get_sub_dealer_dashboard |
| How much do my retailers owe, and how late? | Tool | get_sub_dealer_dashboard (receivables) |
| Which retailer indents wait, and for how long? | Tool | get_sub_dealer_dashboard (pending indents) |
| What needs my attention today? | Tool | get_sub_dealer_dashboard (attention) |
| Which products am I buying more or less of? | Tool | get_sub_dealer_performance |
| How many unread notifications by source? | Compute | get_sub_dealer_notification_totals |
| Show my latest notifications | Tool | list_sub_dealer_notifications |
| How much did I SELL this month? | Gap | the dashboard has no sales to retailers; see Orders SDL003 and Invoices SDL008 |
| Customer satisfaction | Gap | always null in the backend |

## 9. Backend fixes
| Id | Severity | File and line | Problem |
|---|---|---|---|
| SD-H1 | High | dealer_service `get_dashboard_overview` | "Sales" are what the sub-dealer bought, cancelled orders included (like DD1). |
| SD-H2 | High | dealer_service `/performance` | No ownership check; any id returns that entity's figures (like DD2). Tool sends the login id. |
| SD-H3 | Medium | `get_dealer_performance` | `total_sales` and `total_indents` ignore `period` (DD3). |
| SD-H4 | Low | product trends | Window issues at the start of a month (DD4). |
| SD-H5 | Low | outstanding KPI | `change_pct` is not like for like (DD5). |
| SD-H6 | Low | pending indents | `product_count` is really a quantity (DD6). |
| SD-H7 | Low | stock health | Counts a SKU once per warehouse (DD7). |
| SD-H8 | Low | performance | `satisfaction` always null; `deliveries_today` uses `updated_at` (DD8). |
| SD-H9 | Low | notification router | Text may hold phones and emails; the feed has no date filter and no unread count by source. |

## 10. Checklist
- [x] Fields kept and removed listed.
- [x] Notification totals read every page and cross-check the unread count.
- [x] Odd shapes tested.
- [x] Own id from login; the model's org_id is ignored; contacts masked.
- [x] 25 rows default for the list tool.
- [x] Tests: `ai-layer/tests/tools/sub_dealer/test_sub_dealer_dashboard.py` (15 pass).
- [x] Offline question check against the fixture payloads: all non-Gap questions answered.
