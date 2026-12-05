# Sub-dealer reports and analytics (SDL005), 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Closest finished modules: retailer `tasks/2026-12-04/retailer-reports-ret005/` (same routes, one tier down; its figures are reused) and partner `tasks/2026-12-01/partner-reports-prt009/`. Invoices and notes: `tasks/2026-12-04/sub_dealer-invoices-sdl008/`.

## 1. Goal and scope

The four self-scoped analytics routes (orders, invoices, indents, inventory) answer "how is my business doing" questions. Each keeps the fields a question needs and gets ranks, shares, averages, busiest week, turnover in days and the dates it covers. The routes do not all scope in the same direction, and the tool descriptions and notes say so. One new tool gives a one-page overview from all four.

In: the four existing tools (reworked) and `get_sub_dealer_business_overview` (new). Out (Skipped): the `dealer_id` and `entity_id` drill-down filters (approver drill-down; not confirmed to belong to the caller's network), the zone, division and state geography filters (partner filters), `/analytics/export` routes (downloads), `/reports/partner/*` (Partner only, reports_service/router.py:23), the admin analytics router.

## 2. Base endpoints

`{backend}/api/v1/orders/analytics`, `/orders/invoices/analytics`, `/indents/analytics`, `/inventories/analytics`. Header `Authorization: Bearer <user token>`. Scope comes from the login.

## 3. Backend endpoints and scope for a SUB_DEALER (read from the code)

| Route | What it covers for a sub-dealer | Source |
|---|---|---|
| GET `/orders/analytics` | Bought AND sold together: orders where it is the buyer (dealer_id = itself, requester SUB_DEALER) plus orders where it is the seller (parent_type SUB_DEALER, partner_id = itself) | `OrderRepository._order_scope_conditions`, repository.py:1778 |
| GET `/orders/invoices/analytics` | Invoices it RAISED (parent_type SUB_DEALER, partner_id = itself). Invoices it received are not in it. `payables` is unpaid debit notes it received | `InvoiceRepository._analytics_scope_conditions`, invoice_repository.py:424 |
| GET `/indents/analytics` | Indents it RAISED (requester side only); only DEALER, SUB_DEALER, RETAILER may call | `_resolve_indent_analytics_scope`, indent_service/router.py:59 |
| GET `/inventories/analytics` | Its own warehouses AND every warehouse of the retailers beneath it | `_resolve_inventory_entity_scope`, inventory_routers.py:44-82; roles incl. Sub-Dealer Admin and Sub-Dealer, :38 |

## 4. Tools before the rework (4)

| Tool | Problem |
|---|---|
| `get_sub_dealer_order_analytics` | Raw payload: sku ids, no ranks or shares, no period, no averages. |
| `get_sub_dealer_invoice_analytics` | Raw payload with `dealer_id`, GST-free but id-bearing rows; description did not say it covers only invoices it raised. |
| `get_sub_dealer_indent_analytics` | Raw payload: no pending shares, no conversion totals. |
| `get_sub_dealer_inventory_analytics` | Raw payload; description did not say the figures include retailers' stock. |

## 5. Tool by tool

All four take `date_from` and `date_to` (the backend uses the last 30 days with none; the answer says which dates it covered in `period`). Figures are added by `sub_dealer_reports_metrics.py`, reusing `partner/orders/metrics.py`, `partner/invoices/metrics.py` and `partner/inventory/metrics.py` arithmetic and the retailer module's indent figures.

### `get_sub_dealer_order_analytics` (reworked)
- **Endpoint and inputs:** `GET /orders/analytics`; date_from, date_to, category_id, territory, top_products_limit (1 to 50, default 5). Not exposed: dealer_id, geography filters.
- **Total fields from the backend:** 6 top-level (summary 14 figures, order_trend, order_status, indent_vs_order_conversion, top_ordered_products, purchase_returns); product rows 4 (sku_id, product_name, quantity, amount).
- **Kept:** summary (14), order_status, order_trend (week_start, order_count), indent_vs_order_conversion (week_start, indent_value, order_value), top_ordered_products and purchase_returns (product_name, quantity, amount).
- **Removed (not added):** per product sku_id (internal id); per week the label `week` (duplicate of week_start).
- **Added:** `period` (dates, days, the period compared with), summary.avg_orders_per_day, `order_trend_summary` (total, busiest week, weeks with no orders), per week `order_to_indent_pct`, `indent_vs_order_totals`, per product rank, avg_price, qty_share_pct, amount_share_pct, and `top_ordered_products_totals`, `purchase_returns_totals`.
- **Tool note:** `scope` (bought and sold together), `definitions`.
- **Notes:** SD-P1 (bought and sold are mixed, so it cannot say what I buy against what I sell; the description points to `get_sub_dealer_order_totals`).

### `get_sub_dealer_invoice_analytics` (reworked)
- **Endpoint and inputs:** `GET /orders/invoices/analytics`; date_from, date_to, top_dealers_limit (1 to 50, default 5).
- **Total fields from the backend:** 8 top-level (summary 7, invoice_status, invoice_trend, outstanding_aging, dealer_outstanding rows of 7 fields, dealer_outstanding_totals, receivables_vs_payables, period).
- **Kept:** summary (total_invoiced_value, paid_amount, pending_amount, overdue_amount, credited_amount, collection_rate, outstanding_amount), invoice_status, invoice_trend (month, invoiced_value), outstanding_aging, the retailers owing most (dealer_name, dealer_code, outstanding_amount, invoice_count), receivables_vs_payables.
- **Removed (not added):** `dealer_id` on each retailer row (internal id).
- **Added:** `period`, `invoice_trend_summary`, `outstanding_aging_summary` and share_pct per bucket, the list renamed `customer_outstanding` with rank and share_of_listed_pct, `customer_outstanding_totals`, and in receivables_vs_payables `i_am_owed_by_buyers` and `i_owe_on_debit_notes` (plain names for receivables and payables).
- **Tool note:** `definitions` (scope: invoices raised to retailers; payables is debit notes, not what I owe my parent), `owed_to_supplier` (points to `get_sub_dealer_invoice_totals` with view received).
- **Notes:** SD-P2 (received invoices are not in any figure).

### `get_sub_dealer_indent_analytics` (reworked)
- **Endpoint and inputs:** `GET /indents/analytics`; date_from, date_to, territory, top_products_limit. Not exposed: parent_id (approver filter).
- **Total fields from the backend:** 6 top-level (summary 10 figures, indent_trend, indent_status_share, top_indented_products, pending_indent_aging, indent_vs_order_conversion); product rows 3.
- **Kept:** summary (10), indent_status_share, indent_trend (week_start, indent_value, order_value), top_indented_products (product_name, quantity), pending_indent_aging (bucket, count).
- **Removed:** per product sku_id; per week `week` label.
- **Added:** `period`, summary.avg_indents_per_day, pending_pct, rejected_pct, `indent_trend_summary`, `indent_vs_order_totals`, per week order_to_indent_pct, per product rank and qty_share_pct, `top_indented_products_totals`, per bucket share_pct, `pending_indent_aging_summary` (pending, older than 30 days, oldest bucket with indents).
- **Tool note:** `definitions` (scope: indents I raised to my parent; the conversion rate is approved share, not a trace of indent to order).

### `get_sub_dealer_inventory_analytics` (reworked)
- **Endpoint and inputs:** `GET /inventories/analytics`; date_from, date_to, category_id, fast_moving_limit, slow_moving_limit. Not exposed: entity_id, geography filters.
- **Total fields from the backend:** 6 top-level (summary 10 figures, fast_moving_products, slow_moving_products, stock_availability, inventory_value_by_category, stock_aging).
- **Kept:** all, with product rows trimmed to product_name, category_name, qty_moved. **Removed:** per product sku_id.
- **Added:** `period` (movement dates, stock as of), summary.stock_turnover_days, rank on movers, share_pct per category and per aging band, `inventory_value_summary` (total, largest category).
- **Tool note:** `definitions` (scope: own warehouses AND the retailers beneath; snapshot of today unless dates are given).
- **Notes:** SD-P3.

## 6. New tools

### `get_sub_dealer_business_overview` (new)
Reason: "how is my business doing this month" needs the four analytics together.
- **Endpoints:** the four above, one call each. Inputs: date_from, date_to.
- **Answer:** period; orders (total, change, pending, completed, cancelled, completion rate, returns, top product); sales_to_retailers (invoiced, collected, collection rate, outstanding, overdue, credited, biggest debtor); receivables_vs_payables; indents (total, change, pending, approved, rejected, conversion, pending older than 30 days); stock (value, SKUs, low and out of stock, turnover and days, slowest and fastest product).
- **Tool note:** `scope`, `owed_to_parent` (not here), and `unavailable` naming any section the backend could not answer. If all four fail the answer is empty with every section named under `unavailable` (the shared test sends every tool an empty reply and expects ok).

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How have my orders trended? Busiest week? | Compute | get_sub_dealer_order_analytics (order_trend_summary) |
| Which products are ordered most / returned most? | Tool | get_sub_dealer_order_analytics (ranks, shares) |
| What is my order completion rate against last period? | Tool | get_sub_dealer_order_analytics (summary, change) |
| What do I buy against what I sell? | Combine | get_sub_dealer_order_totals (SDL003) for the split; analytics mixes both |
| How much do my retailers owe me? | Tool | get_sub_dealer_invoice_analytics (summary, customer_outstanding) |
| What is my collection rate? | Tool | get_sub_dealer_invoice_analytics |
| Receivables ageing | Tool | get_sub_dealer_invoice_analytics (outstanding_aging, summary) |
| Which retailer owes most? | Tool | get_sub_dealer_invoice_analytics (customer_outstanding) |
| What do I owe my parent? | Combine | get_sub_dealer_invoice_totals (SDL008, view received) |
| How are my indents trending, how many pending, how old? | Compute | get_sub_dealer_indent_analytics |
| Which products do I indent most? | Tool | get_sub_dealer_indent_analytics |
| What is my stock worth, turnover, slow movers? | Tool | get_sub_dealer_inventory_analytics (turnover days) |
| Stock value by category, stock ageing | Compute | get_sub_dealer_inventory_analytics (shares) |
| My own stock only | Combine | get_sub_dealer_stock_report (SDL002); analytics includes retailers' stock |
| Give me a summary of this month | Combine | get_sub_dealer_business_overview |
| Export a report | Skipped | file download |

Offline question check: `tests/tools/sub_dealer/test_sub_dealer_reports.py` (12 tests) runs the real tools against a fake backend with payloads in the shape the repositories build; expected figures (averages per day, busiest week, shares, turnover days, the overview's picks, a failed section) are worked out in plain code. All pass, no WRONG.

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem | What the AI layer does today |
|---|---|---|---|---|
| SD-P1 | Medium | Open | `/orders/analytics` mixes the orders a sub-dealer placed with the orders its retailers placed with it (repository.py:1778-1782); there is no direction filter, so purchases and sales cannot be told apart. | The description and `scope` say so; `get_sub_dealer_order_totals` gives the split. |
| SD-P2 | Medium | Open | `/orders/invoices/analytics` covers only invoices the sub-dealer raised; nothing totals what it owes its parent, and `payables` is only unpaid debit notes (invoice_repository.py:424, :614-648). | `definitions` and `owed_to_supplier` say so; the totals tool covers the received side. |
| SD-P3 | Medium | Open | `/inventories/analytics` for a sub-dealer includes every retailer beneath it (inventory_routers.py:71-72), so "my stock value" overstates its own stock. | The description warns; `get_sub_dealer_stock_report` is the own-stock tool. |
| SD-P4 | Low | Open | Change figures read 0.0 both for "no change" and for "nothing in the period before" (order, indent, inventory repositories). | Described in `definitions`. |
| SD-P5 | Low | To verify | `/indents/analytics` `parent_id` and `/orders/analytics` `dealer_id` drill-downs are documented as approver filters; whether a sub-dealer's value is checked against its own network is not clear. | Not exposed. |

## 9. Checklist

- [x] Endpoints collected; the scope of each route checked for SUB_DEALER.
- [x] Every tool reworked with its entry above; one new tool (5 tools, was 4).
- [x] Tests: `tests/tools/sub_dealer/test_sub_dealer_reports.py` (12 passing), plus `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` and `tests/tools/sub_dealer/test_sub_dealer_tools.py`.
- [x] `tools-md-rows.md` written (5 rows, real field lists) for the lead to merge into `tools/sub_dealer/TOOLS.md`.
- [x] Backend fixes written (SD-P1 to SD-P5). Duplicate-name watch: `get_sub_dealer_indent_analytics` and `get_sub_dealer_inventory_analytics` stay here; the indents and inventory modules must not add a tool of the same name.
- [ ] Live check: not part of the flow. Nothing committed.
