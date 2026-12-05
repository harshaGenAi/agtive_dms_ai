# Dealer invoices (DLR009, analytics DLR010), 2026-12-01

Mirrors the partner module `tasks/2026-12-01/partner-invoices-prt004/` (same routes, same helpers). Method: `tasks/MODULE_WORKFLOW.md`. Tools: `ai-layer/tools/dealer/invoices/tools.py`; helpers `dealer_invoice_metrics.py`, `dealer_invoice_totals.py` (built on `tools/partner/invoices/metrics.py` and `invoice_totals.py`); tests `ai-layer/tests/tools/dealer/test_dealer_invoices.py` with the fixture `tests/fixtures/dealer/invoices.py`. `TOOLS.md` rows are in `tools-md-rows.md` (the lead merges them).

## 1. Goal and scope

Answer what a dealer asks about its invoices, credit notes and debit notes, on both sides of its book, with worked-out figures. In: the reads on the dealer's invoice screens. Out: writes (record a payment, issue or cancel a note), file exports, the financial audit log (a Partner Admin screen), the issue-form pickers.

## 2. Base endpoint and auth

`{BASE}/orders/invoices/...` (order_service), `{BASE}/credit-notes/...`, `{BASE}/debit-notes/...`. Header: the signed-in dealer's bearer token. Scope is the login (`org_type DEALER`, `org_id` its dealer id); no tool takes an org id.

## 3. What differs for a dealer (read from the backend)

- **Two directions.** `InvoiceRepository._scope_query`: `received` = `dealer_id == me and requester_type == DEALER` (my partner raised it, I owe it); `issued` = `partner_id == me and parent_type == DEALER` (I raised it to a sub-dealer, it owes me); no view = both ORed. Credit and debit notes use the same two sides through `view`.
- **Computed fields (new, all tools):** `direction` = `issued` when `parent_type == DEALER`, else `received`; `counterparty_name` / `counterparty_code` = the OTHER side (the partner for received, the sub-dealer for issued), because `dealer_name` is always the buyer, which for a received row is the dealer itself. Detail also gets `i_owe_this` and `owed_to_me`.
- **Fields the partner tools dropped as always empty and are filled for a dealer:** `seller_name`, `seller_code` (list route, via `SELLER_INFO_ORG_TYPES`; they name the partner on a received row) and `seller_info` (detail route). They now feed `counterparty_*`. `seller_type` is just `parent_type`, so it stays removed. On the by-order route the seller is NOT filled (see DI2).
- **Partner-only inputs not exposed:** `dealer_id` (list, totals, analytics), `top_dealers_limit` is exposed (harmless), the geography filters, `risk_bucket`.
- **Analytics is issuer-side only** (`_analytics_scope_conditions`): it covers what the dealer sold to its sub-dealers. "payables" is the unpaid debit notes the partner issued to the dealer, not the invoices it owes (DI1). So "what do I owe my partner" is answered by the new totals tool, not analytics.

## 4. Endpoints

| Endpoint | Screen | Status |
|---|---|---|
| GET /orders/invoices/summary (view) | invoice KPIs | Tool `get_my_invoice_summary` |
| GET /orders/invoices/list (view) | My Invoices, both tabs | Tool `list_my_invoices`; also read by the new `get_my_invoice_totals` |
| GET /orders/invoices/{id} | invoice detail | Tool `get_my_invoice` |
| GET /orders/invoices/by-order/{order_id} | order to invoice | Tool `get_my_invoice_by_order` |
| GET /orders/invoices/analytics | analytics (DLR010) | Tool `get_my_invoice_analytics` |
| GET /orders/invoices/{id}/available-credit-notes | record-payment dialog | New tool `list_my_available_credit_notes` (ownership checked: issuer only) |
| GET /credit-notes/summary, / , /{id}, /by-return/{return_id} | credit notes | Tools; `by-return` is new (ownership checked in `get_by_return`) |
| GET /debit-notes/summary, / , /{id} | debit notes | Tools |
| GET /orders/invoices/audit-logs | Partner Admin audit | Skipped (not a dealer screen) |
| GET /orders/invoices/export, /{id}/export, /analytics/export | downloads | Skipped (files) |
| POST payments, credit/debit note create, apply, cancel | writes | Skipped (out of scope) |

## 5. Tools before the rework (11, all pass-through)

`get_my_invoice_summary`, `list_my_invoices`, `get_my_invoice`, `get_my_invoice_by_order`, `get_my_invoice_analytics`, `get_my_credit_note_summary`, `list_my_credit_notes`, `get_my_credit_note`, `get_my_debit_note_summary`, `list_my_debit_notes`, `get_my_debit_note`: raw rows with no field list, so phone numbers (`dealer_mobile`), GST number and billing address reached the model (the trimmer masks only keys named `mobile`, `email`, `phone`, `contact_number`).

## 6. Tool by tool

Counts are from the fixture, which has every field the routers send. "Added" figures are computed from the rows; shared ones come from the partner helpers.

### get_my_invoice_summary
- **Inputs:** `view`, `date_from`, `date_to` (new notes only). Not exposed: none.
- **Backend fields:** 6 (total, issue, paid, partial_paid, over_due, total_paid). **Kept:** all 6. **Removed:** none.
- **Added:** `unpaid` (issue + partial_paid + over_due), `paid_pct`, `overdue_pct`, `status_share_pct`. **Result:** 6 + 4 = 10.
- **Note:** status names, money pointer, and a scope line: with no view both sides are counted together.
- **Open:** the overdue flag lags up to a day (shared with the partner, B1 there).

### list_my_invoices
- **Inputs:** `view`, `status`, `search`, `payment_mode`, `date_from`, `date_to`, `sort_by`, `sort_dir`, `skip`, `limit` (default 25); **new** `unpaid_only`, `past_due_only` (read every page and filter). Not exposed: `dealer_id`.
- **Backend fields per row:** 34 (+ the `payments` list, 7 fields each).
- **Kept (20):** invoice_id, invoice_number, order_id, order_number, invoice_date, due_date, payment_terms, subtotal_amount, discount_amount, tax_amount, total_amount, paid_amount, credited_amount, settled_amount, balance_amount, status, status_label, is_overdue, payment_method, created_at.
- **Removed (14):** `dealer_mobile`, `gst_number`, `billing_address` (phone, tax id, address); `credit_summary` (always null on the list); `items` (always empty on the list); `payments` (folded into payment_count, last_payment_on, payment_modes, days_to_pay); `updated_at` (duplicate of created_at for a reader); `requester_type`, `parent_type`, `seller_type` (folded into `direction`); `dealer_name`, `dealer_code`, `seller_name`, `seller_code` (folded into `counterparty_*`, so the model never reads the dealer's own name as the other party).
- **Added (13):** `direction`, `counterparty_name`, `counterparty_code`, `is_unpaid`, `is_past_due`, `days_overdue`, `days_to_due`, `aging_bucket`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`, `days_to_pay`.
- **Result:** 20 + 13 = 33 against 34 (+ payments).
- **Tool note:** `page_totals` (invoices, total, outstanding, past due, by status) for the page, plus `by_direction`, `outstanding_by_direction` and a one-line meaning of the directions.
- **Open:** DI3 (list page size).

### get_my_invoice
- **Backend fields:** 28 (detail allow-list) + `seller_info` and `credit_notes`; items 12 each, payments 7.
- **Kept (40 with added):** invoice_id, invoice_number, order_number, invoice_date, due_date, payment_terms, the six amounts, balance, status, status_label; `seller_info` (name, dealer_code, partner_code), `credit_summary` (4 of its fields), `items` (10 of 12), `payments` (5 of 7), `credit_notes` (3 of 4).
- **Removed:** `dealer_mobile`, `gst_number`, `billing_address`; `dealer_name`, `dealer_code`, `requester_type`, `parent_type` (folded into direction/counterparty); `seller_info.gst_number` and other seller contact keys; items `item_id`, `sku_id`; payments `payment_id`, `created_at`; `credit_note_id`.
- **Added (17):** direction, counterparty_name, counterparty_code, `i_owe_this`, `owed_to_me`, the 10 partner flags, qty_ordered, qty_billed, has_short_billing, line_count.
- **Open:** none new.

### get_my_invoice_by_order
- **Backend fields:** 34, list shape with items (`category` kept here) and payments; no credit-notes list, no seller.
- **Kept / removed:** as the list tool, plus `items` and `credit_summary`; removed as the list tool.
- **Added:** direction, counterparty_*, `i_owe_this`, `owed_to_me`, the flags and the quantity figures.
- **Open:** DI2 (the seller is not named, so `counterparty_name` is empty on a received invoice; the tool says so).

### get_my_invoice_analytics (DLR010)
- **Inputs:** `date_from`, `date_to`, `top_dealers_limit` (new). Not exposed: `dealer_id`, `risk_bucket`, the geography filters.
- **Kept:** the partner analytics field list, except `dealer_outstanding[].dealer_id` (an internal id with no drill-down for a dealer). **Added:** `period`, `summary.outstanding_amount`, `invoice_trend_summary`, `outstanding_aging[].share_pct` and `outstanding_aging_summary`, `dealer_outstanding[].rank/share_of_listed_pct` and `dealer_outstanding_totals`.
- **Note:** `definitions` now begins with a dealer `scope` line: the figures are the dealer's own sales to sub-dealers; payables is debit notes only.
- **Open:** DI1.

### get_my_invoice_totals (NEW, DLR009)
- **Why:** "how much do I owe my partner", "how much is overdue", "which sub-dealer owes most", "this month against last" need every invoice, not a page, and the analytics route has no received side.
- **Inputs:** `view`, `date_from`, `date_to`, `status`, `compare_from`, `compare_to`. Reads every page (cap in `scan_orders`; the note says if the cap is hit).
- **Returns:** per side (`received`, `issued`): invoiced, average value, tax, discount, paid in cash, settled by credit notes, collection rate; unpaid; past due (count, amount, oldest days, not yet flagged); ageing from the due date; by status, month, payment mode; average days to pay; `by_counterparty` (the partner, or the top 10 sub-dealers by outstanding with most outstanding / most past due / longest overdue). Plus `position` (I owe, I am owed, net, past due on each side) and, with the compare dates, the change per side.
- **Backend fields read:** the list fields plus `payments`; privacy fields are not requested.

### list_my_available_credit_notes (NEW, DLR009)
- Issuer view of the credit notes that could pay one invoice the dealer issued; the backend refuses a received invoice (403) and checks ownership. Fields as the partner tool (7); added `days_since_issued` and a usable total.

### get_my_credit_note_summary
- **Backend:** `total_count`, `total_value` (2 fields, counts cancelled notes). Reads the notes too and adds `by_status`, `active_count`, `active_value`, `available_count`, `available_value`.
- **With no view the tool returns both sides** (`received`, `issued`), because the backend's default is one side and the question is ambiguous. **Result:** 2 + 5 per side.

### list_my_credit_notes
- **Inputs:** `view` (default received, sent explicitly), `status`, **new** `search` (reads every note), `skip`, `limit` (25).
- **Backend fields per row:** 28 (+ items, 9 each). **Kept (24 with added):** ids and numbers, reason, amounts, status, status_label, dates, `redeemed_invoice_number`, remarks, items (6 of 9).
- **Removed:** `dealer_id`, `partner_id`, `issued_by`, `redeemed_by`, `redeemed_invoice_id` (internal ids); `dealer_name`, `dealer_code`, `issuer_name`, `issuer_code`, `requester_type`, `parent_type` (folded into direction and counterparty); item `credit_note_item_id`, `sku_id`, `item_code`, `return_item_id`.
- **Added (7):** direction, counterparty_name, counterparty_code, is_available, days_since_issued, days_to_apply, item_count. **Note:** page_totals with by_direction.

### get_my_credit_note and get_my_credit_note_by_return (NEW)
- Same kept, removed and added as the list. `by_return` is new: "which credit note was issued for my return" (ownership checked); empty data means none yet.

### get_my_debit_note_summary
- Like the credit summary: `total_count`, `total_value` plus `by_status`, `unpaid_count`, `outstanding_value`, `paid_value`; both sides when no view. DI4: the backend's own default differs between the summary (issued) and the list (received).

### list_my_debit_notes
- **Inputs:** `view` (default received), `status`, `invoice_id`, **new** `search`, `unpaid_only` (read every note), `skip`, `limit` (25).
- **Backend fields per row:** 27 (the list filtered by invoice returns only 17 and no `parent_type`). **Kept (25 with added):** ids and numbers, reason, particulars, amounts, balance, status, status_label (`Pending Payment` for a received Issued note), issued_at, remarks.
- **Removed:** `dealer_id`, `partner_id`, `issued_by` (ids); `can_record_payment` (write hint); `created_at` (same day as issued_at); `dealer_name/code`, `issuer_name/code`, `requester_type`, `parent_type` (folded); `payments` on the list (folded into the payment figures; the detail keeps the lines).
- **Added (10):** direction, counterparty_*, is_unpaid, days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on, payment_modes. For the narrow invoice-filtered shape the direction comes from the view asked for.

### get_my_debit_note
- Detail: as the list plus `payments` (5 of 7 fields) and the same added figures.

## 7. Questions

Checked offline in `tests/tools/dealer/test_dealer_invoices.py` (28 tests; expected values worked out from the fixture rows). Status: Tool / Compute / Combine.

| Question | Tool | Status |
|---|---|---|
| How much do I owe my partner? | get_my_invoice_totals (`position.i_owe_my_partner`) | Compute |
| How much do my sub-dealers owe me? | get_my_invoice_totals (`position`) or analytics | Compute |
| Which of my invoices to the partner are overdue / how many days? | list_my_invoices view received, past_due_only | Compute |
| Which sub-dealer owes me most / is longest overdue? | get_my_invoice_totals (`issued.by_counterparty`) | Compute |
| How many invoices (received / issued / overdue)? | get_my_invoice_summary | Tool |
| Invoiced this month against last, per side | get_my_invoice_totals with compare dates | Compute |
| How long do my sub-dealers take to pay? | get_my_invoice_totals (`avg_days_to_pay`) | Compute |
| Which invoice is for order X, is it paid? | get_my_invoice_by_order | Tool |
| What is on invoice X, how late is it? | get_my_invoice | Tool |
| My collection rate on sales | get_my_invoice_analytics | Tool |
| How many credit / debit notes, how much unspent credit or owed? | the two summaries (both sides) | Compute |
| Credit notes still unapplied, for sub-dealer X | list_my_credit_notes (status, search) | Tool |
| Which credit note was issued for return X | get_my_credit_note_by_return | Tool |
| Debit notes I owe / on invoice X | list_my_debit_notes | Tool |
| Can a credit note pay invoice X (issued) | list_my_available_credit_notes | Tool |
| Who recorded a payment on invoice X | none | Skipped (audit log is a Partner Admin screen) |
| Download an invoice PDF | none | Skipped (file) |

**Result of the check:** 28 tests, all pass, 0 WRONG. Gaps: the received invoices are missing from analytics (DI1, answered by totals instead), and the seller of a received invoice is unnamed on by-order (DI2).

## 8. Backend fixes (prefix DI)

| Id | Where | Problem and impact | Impact | Status | What the AI layer does |
|---|---|---|---|---|---|
| DI1 | `invoice_repository._analytics_scope_conditions`, `_receivables_vs_payables` | Dealer analytics counts only invoices the dealer issued; "payables" is the unpaid debit notes received, not the received invoices the dealer owes its partner, so receivables against payables understates what the dealer owes | Medium | Open | Tool and note say so; `get_my_invoice_totals` view received gives the real payable |
| DI2 | `invoice_router.get_invoice_by_order` -> `_fmt_with_lookups` | `seller_name` / `seller_code` are never filled (only the list and detail routes do) | Low | Open | `counterparty_name` is empty for a received invoice on this route; use the list |
| DI3 | `invoice_repository.list` | `view` is ignored for PARTNER (fine) but a dealer with no `org_id` gets an empty list silently | Low | To verify | none |
| DI4 | `debit_note_service.get_summary` vs `list_debit_notes` | With no `view` the summary is the issued side but the list is the received side, so the two disagree for a dealer | Medium | Open | the tool always sends `view` (summary returns both sides, list defaults to received) |
| DI5 | `debit_note_router.LINKED_DEBIT_NOTE_FIELDS` | The list filtered by `invoice_id` drops `parent_type`, `payments` and `created_at`, so the direction and payment figures cannot be read from the row | Low | Open | direction falls back to the view asked for; payment figures are empty on that call |
| DI6 | `invoice_router._fmt` | `dealer_mobile`, `gst_number` and `billing_address` are sent on every list row | Low | Open | not requested by the tool; never reaches the model |

## 9. Checklist

- [x] Every tool has a field list; removed fields listed above.
- [x] Direction, counterparty and totals per side added.
- [x] Tests: `tests/tools/dealer/test_dealer_invoices.py` 28 passed.
- [x] `tests/tools/test_core.py` and `tests/tools/test_new_reads.py`: no break from this module (see report).
- [x] `python -c "import tools"` imports.
- [ ] `tools/dealer/TOOLS.md` rows merged from `tools-md-rows.md` (the lead).
