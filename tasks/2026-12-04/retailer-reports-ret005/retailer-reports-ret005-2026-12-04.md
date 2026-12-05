# Retailer reports (RET005), 2026-12-04

Mirrors the partner Reports module (`tasks/2026-12-01/partner-reports-prt009/`) only by name: the retailer has no `/reports/partner/*` access, so RET005 is the three self-scoped analytics routes. Method: `tasks/MODULE_WORKFLOW.md`. Tools: `ai-layer/tools/retailer/reports/tools.py` (4 tools: the 3 old ones, 1 new); helper `retailer_reports_metrics.py` (reuses `tools/partner/orders/metrics.py` and `invoice_metrics.py`); tests `ai-layer/tests/tools/retailer/test_retailer_reports.py` with `tests/fixtures/retailer/reports.py` (9 tests). `TOOLS.md` rows are in `tools-md-rows.md`. Invoices (RET004) are in `../retailer-invoices-ret004/`.

## 1. Goal and scope

Answer "how is my business doing" for a retailer from the analytics routes, with shares, totals and period dates worked out. In: order, invoice and indent analytics. Out: export routes (files), Partner-only reports, routes that take a caller-supplied id with no ownership check.

## 2. Base endpoint and auth

`{BASE}/orders/analytics`, `{BASE}/orders/invoices/analytics`, `{BASE}/indents/analytics`. Header: the retailer's bearer token. No role restriction in the backend; scope is the login.

## 3. What differs for a retailer (read from the backend)

The three routes scope by the caller's own org, but in three DIFFERENT directions, and the tool descriptions now say so:

| Route | Scope for RETAILER | Where read |
|---|---|---|
| `/orders/analytics` | orders the retailer PLACED with its supplier (`dealer_id == me and requester_type == RETAILER`): purchases. Orders farmers placed with the retailer are not counted | `OrderRepository._order_scope_conditions` (repository.py:1783-1784) |
| `/orders/invoices/analytics` | invoices the retailer RAISED (`parent_type == RETAILER and partner_id == me`): its sales to farmers. What it owes its dealer is not in it. `payables` = unpaid debit notes received | `InvoiceRepository._analytics_scope_conditions` (invoice_repository.py:424-425), `_receivables_vs_payables` (614-646) |
| `/indents/analytics` | indents the retailer RAISED to its supplier (`dealer_id == me and requester_type == RETAILER`); allowed for dealer, sub-dealer, retailer | `IndentRepository._requester_scope_conditions` |

So there is no `view` and no direction field on these (every figure is one side), unlike the dealer. The "what do I owe my dealer" question is answered in RET004 (`get_retailer_invoice_totals`, `get_retailer_account_position`), not here.

## 4. Endpoints

| Endpoint | Status |
|---|---|
| GET /orders/analytics (date_from, date_to, top_products_limit; dealer_id, category_id, territory, geography) | Tool `get_retailer_order_analytics`; `top_products_limit` added; approver filters not exposed |
| GET /orders/invoices/analytics (date_from, date_to, top_dealers_limit; dealer_id, risk_bucket, geography) | Tool `get_retailer_invoice_analytics`; `top_dealers_limit` added |
| GET /indents/analytics (date_from, date_to, top_products_limit; parent_id, territory) | Tool `get_retailer_indent_analytics`; `top_products_limit` added. `parent_id` and `territory` NOT exposed (the old tool had none; filtering by supplier is in the indents module) |
| GET /orders/analytics/export, /orders/invoices/analytics/export, /indents/analytics/export | Skipped (files) |
| GET /orders/analytics/dealer/{id}, /partner/{id} (order_service/router.py) | Skipped (caller-supplied id, no ownership check) |
| GET /reports/partner/* | Skipped (PARTNER_ONLY) |
| all three combined | New tool `get_retailer_business_overview` |

## 5. Tools before the rework (3, pass-through)

`get_retailer_order_analytics`, `get_retailer_invoice_analytics`, `get_retailer_indent_analytics`: raw payloads, only `date_from` and `date_to`, no field list (sku ids and dealer ids reached the model), no period, shares or totals, and descriptions that did not say which direction each covers.

## 6. Tool by tool

### get_retailer_order_analytics
- **Inputs:** `date_from`, `date_to`, **new** `top_products_limit` (1-50). Not exposed: `dealer_id`, `category_id`, `territory`, geography (approver or network filters).
- **Backend sections:** summary (15 fields), order_trend (3 each), order_status (3 x 2), indent_vs_order_conversion (5 each), top_ordered_products (4 each), purchase_returns (4 each).
- **Kept:** every section; summary all 15; weekly `week_start` and `order_count`; indent_vs_order `week_start`, `indent_value`, `order_value`; products `product_name`, `quantity`, `amount`.
- **Removed:** the `W1..` week label (derivable), product `sku_id` (internal id).
- **Added:** `period` (dates and the earlier period compared with), `summary.avg_orders_per_day`, `order_trend_summary` (weeks, total, average, busiest and quietest week, weeks with no orders), `order_to_indent_pct` per week, `indent_vs_order_totals`, product `rank`, `avg_price`, `qty_share_pct`, `amount_share_pct`, and the two product totals blocks. The note carries `definitions` and `scope` (purchases only).
- **Result:** the backend's fields kept, minus 2 label/id fields, plus about 30 worked-out ones; shares and totals reuse the partner arithmetic.

### get_retailer_invoice_analytics
- **Inputs:** `date_from`, `date_to`, **new** `top_dealers_limit` (1-50). Not exposed: `dealer_id`, `risk_bucket`, geography.
- **Backend sections:** summary (6), invoice_trend (months), invoice_status (4 x 2), outstanding_aging (4 buckets), dealer_outstanding (per buyer: id, name, code, outstanding, invoice count), receivables_vs_payables (5).
- **Kept:** summary, trend (`month`, `invoiced_value`), status split, aging, buyer rows (`dealer_name`, `dealer_code`, outstanding, invoice count), receivables vs payables.
- **Removed:** buyer `dealer_id` (internal), the month label. (The buyer rows carry no GST number or address in the code read; the field list would drop them if a deployed backend adds them.)
- **Added:** `period`, `summary.outstanding_amount` (pending + overdue), `invoice_trend_summary`, `share_pct` per aging bucket and `outstanding_aging_summary` (total, over 60 days), per buyer `rank` and `share_of_listed_pct`, `customer_outstanding_totals`; `dealer_outstanding` is renamed `customer_outstanding` (the retailer's buyers are farmers, "dealer" misled), and `receivables_vs_payables` gets `i_am_owed_by_buyers` and `i_owe_on_debit_notes`. The note's `definitions.scope` says these are invoices the retailer RAISED, and `owed_to_supplier` points to the RET004 tools.
- **Open:** RP1 (analytics is sales only), RP2 (payables is not the invoices owed).

### get_retailer_indent_analytics
- **Inputs:** `date_from`, `date_to`, **new** `top_products_limit` (1-50). Not exposed: `parent_id`, `territory`.
- **Backend sections:** summary (10), indent_trend (weekly: week, week_start, indent_value, order_value), indent_status_share (3 x 2), top_indented_products (sku_id, name, quantity), pending_indent_aging (4 buckets).
- **Kept:** all, minus the week label and `sku_id`.
- **Added (the partner side had no analytics figures for indents):** `period` with the comparison window, `summary.avg_indents_per_day`, `pending_pct`, `rejected_pct`; per week `order_to_indent_pct`; `indent_trend_summary` (weeks, total value, average, busiest week, weeks with none); `indent_vs_order_totals`; product `rank` and `qty_share_pct` with `top_indented_products_totals`; aging `share_pct` per bucket and `pending_indent_aging_summary` (pending total, older than 30 days, oldest bucket with indents). `definitions` in the note: conversion rate is approved/total, not indents turned into orders.
- **Open:** agent C's indents.py briefly defined a tool of the same name (RET007); it has since been removed, so this is the only one. `parent_id` and `territory` (supplier and territory filters) are not available on it.

### get_retailer_business_overview (new)
- **Why:** "how is my business doing this month" needs three routes in one answer.
- **Inputs:** `date_from`, `date_to`. Calls the three analytics routes, runs the same enrichers, and returns `period`, `purchases` (orders, change, pending, completed, cancelled, completion rate, returns, top product), `sales_to_farmers` (invoiced, paid, outstanding, overdue, credited, collection rate, biggest debtor by name), `receivables_vs_payables`, `indents` (total, change, pending, approved, rejected, conversion rate, pending older than 30 days).
- **Failure handling:** a section the backend cannot answer is null and named under `note.unavailable`; the others still return.
- **Note:** `scope` (which direction each section covers) and a pointer to `get_retailer_account_position` for what is owed to the supplier.

## 7. Questions (checked in `tests/tools/retailer/test_retailer_reports.py`)

| Question | Tool | Status |
|---|---|---|
| How have my orders trended / busiest week? | `get_retailer_order_analytics` | Tool + Compute, checked |
| What do I buy most, at what average price? | order analytics top products | Compute, checked |
| How many purchase returns, what value? | order analytics summary | Tool, checked |
| Indent value against order value | order or indent analytics | Compute, checked |
| How much do farmers owe me, who owes most? | `get_retailer_invoice_analytics` (customer_outstanding) | Tool, checked |
| What is my collection rate / ageing of my receivables? | invoice analytics | Tool + Compute, checked |
| Receivables against payables | invoice analytics | Tool, checked (payables = debit notes only) |
| What do I owe my dealer? | RET004 `get_retailer_invoice_totals` | Combine, other module |
| How are my indents trending, conversion rate? | `get_retailer_indent_analytics` | Tool, checked |
| How many pending indents are older than 30 days? | indent analytics aging summary | Compute, checked |
| Which products do I indent most? | indent analytics | Compute, checked |
| Summary of my business this month | `get_retailer_business_overview` | Combine, checked |
| Sales to farmers by product / by farmer list | none | Gap: the invoice analytics has no product split; orders farmers placed are in no retailer analytics (RP3) |
| Indents to one supplier only | none here | Gap: `parent_id` not exposed; the indents module's list filters by parent |

## 8. Backend fixes (not made; ids RP)

| Id | Where | Problem | Impact | AI layer today | Status |
|---|---|---|---|---|---|
| RP1 | `invoice_repository.py:424-425` | Invoice analytics is issuer side only; a retailer sees only its sales to farmers, none of what it owes | Medium | Descriptions and `definitions.scope` say so; RET004 totals cover the owed side | Open |
| RP2 | `invoice_repository.py:614-646` | `receivables_vs_payables.payables` is unpaid debit notes, not the invoices owed to the dealer, so `net_position` understates what is owed | Medium | Renamed fields `i_owe_on_debit_notes`; definitions explain | Open |
| RP3 | `repository.py:1783-1784` | Order analytics for a retailer counts only purchases; orders farmers placed with it (`parent_type RETAILER`) are in no retailer analytics | Medium: the retailer has no sales-order analytics | Scope stated in the note | Open |
| RP4 | `invoice_repository.py` `_invoice_trend` | The trend is always six months wide, ending at the period end; the dates asked do not narrow it, while ageing, buyer outstanding and receivables are as of today | Low | `period` and the definitions say which figures follow the dates | Open |

## 9. Checklist

- [x] Endpoints collected (incl. exports and unsafe per-id routes, skipped with reasons)
- [x] 3 tools reworked, scope direction stated in each description, ids and tax fields dropped
- [x] 1 new tool (overview), `top_*_limit` inputs added
- [x] Questions checked offline with plain-code ground truth (9 tests); odd replies tolerated
- [ ] Rows merged into `tools/retailer/TOOLS.md` by the lead
- [x] Duplicate `get_retailer_indent_analytics` (was also in indents.py) is gone; one registration left
