# Retailer invoices (RET004), 2026-12-04

Mirrors the dealer module `tasks/2026-12-01/dealer-invoices-dlr009/` and the partner module `partner-invoices-prt004/`, but the retailer's book has ONE readable side. Method: `tasks/MODULE_WORKFLOW.md`. Tools: `ai-layer/tools/retailer/invoices/tools.py` (13 tools: the 11 old ones, 2 new); helpers `retailer_invoices_metrics.py`, `retailer_invoices_scan.py`, `retailer_invoices_totals.py` (built on `tools/partner/invoices/metrics.py` and `invoice_totals.py`); tests `ai-layer/tests/tools/retailer/test_retailer_invoices.py` with `tests/fixtures/retailer/invoices.py`. `TOOLS.md` rows are in `tools-md-rows.md` (the lead merges them). Reports (RET005) are in `../retailer-reports-ret005/`.

## 1. Goal and scope

Answer what a retailer asks about its invoices, credit notes and debit notes: what it owes its dealer, what is overdue, what credit it holds, and (through the analytics) what farmers owe it. In: the reads on the retailer's invoice screens. Out: writes (record a payment, issue or cancel a note), file exports, the financial audit log (Partner Admin), the issue-form pickers.

## 2. Base endpoint and auth

`{BASE}/orders/invoices/...` (order_service), `{BASE}/credit-notes/...`, `{BASE}/debit-notes/...`. Header: the signed-in retailer's bearer token. Scope is the login (`org_type RETAILER`, `org_id` its dealer id); no tool takes an org id.

## 3. What differs for a retailer (read from the backend)

- **The list and summary routes return only RECEIVED documents.** `InvoiceRepository._scope_query` (invoice_repository.py:312-388): for RETAILER it returns at once `dealer_id == me and requester_type == RETAILER`; `view` is ignored ("Ignored for PARTNER/RETAILER"). Credit notes: `CreditNoteService.list_credit_notes/get_summary` put RETAILER in `REQUESTER_TYPES`, so `dealer_id == me`. Debit notes: RETAILER is in `RECEIVER_TYPES`, so `dealer_id == me`. So `view` is NOT exposed, and the old description "only RECEIVES" was right.
- **The invoices the retailer raised (to farmers, `parent_type RETAILER`) are in no list or summary.** They exist (auto-invoices for counter sales and farmer pick-up orders; a retailer cannot create one by hand, `APPROVER_TYPES` is partner, dealer, sub-dealer). They can be read by id or by order (`_check_invoice_access` allows the issuer) and their money is the whole of the invoice analytics (`_analytics_scope_conditions`: `parent_type == RETAILER and partner_id == me`). So `get_retailer_invoice` and `get_retailer_invoice_by_order` can return an ISSUED invoice; the lists never do.
- **Computed fields (new, all tools):** `direction` = `issued` when `parent_type == RETAILER`, else `received`; `counterparty_name`, `counterparty_code`, `counterparty_type` = the OTHER side (the seller for received: dealer, sub-dealer or partner; the buyer for issued). `dealer_name` is always the buyer, which for a received row is the retailer itself. Detail also gets `i_owe_this` and `owed_to_me`.
- **Fields the partner tools dropped as always empty and are filled for a retailer:** `seller_name`, `seller_code` (list route, `SELLER_INFO_ORG_TYPES`; they name the supplier) and `seller_info` (detail route, when the seller is a partner, dealer or sub-dealer). They now feed `counterparty_*`. `seller_type` is just `parent_type`; it becomes `counterparty_type`. By-order does NOT fill the seller (RI3); an issued invoice has no `seller_info` (RI6).
- **Credit and debit notes name the issuer** in `issuer_name`/`issuer_code` (a partner, or a dealer row); `parent_type` gives the tier.
- **The debit-note summary is zero for a retailer** (RI1); the tool reads the notes instead.
- **Analytics is the retailer's own SALES to farmers** (RI7). "payables" there is only the unpaid debit notes; the invoices it owes its dealer are not in analytics. So "what do I owe my dealer" is answered by the new totals tool, not analytics.
- **Partner-only inputs not exposed:** `dealer_id` (list, analytics), geography filters, `risk_bucket`.

## 4. Endpoints

| Endpoint | Screen | Status |
|---|---|---|
| GET /orders/invoices/summary | invoice KPIs | Tool `get_retailer_invoice_summary` |
| GET /orders/invoices/list | Invoice Management | Tool `list_retailer_invoices`; also read by new `get_retailer_invoice_totals`, `get_retailer_account_position` |
| GET /orders/invoices/{id} | invoice detail | Tool `get_retailer_invoice` |
| GET /orders/invoices/by-order/{order_id} | order to invoice | Tool `get_retailer_invoice_by_order` |
| GET /orders/invoices/analytics | analytics | RET005 `get_retailer_invoice_analytics`; receivables also read by `get_retailer_account_position` |
| GET /orders/invoices/{id}/available-credit-notes | record-payment dialog | Skipped (issuer only, 403 for a retailer) |
| GET /orders/invoices/audit-logs | Partner Admin audit | Skipped (not a retailer screen) |
| GET /orders/invoices/export, /{id}/export, /analytics/export | downloads | Skipped (files) |
| POST /orders/invoices/{id}/payments, create invoice | writes | Skipped (writes; a retailer cannot anyway) |
| GET /credit-notes/summary, / , /{id}, /by-return/{return_id} | credit notes | Tools (`by-return` checks ownership in `get_by_return`) |
| GET /credit-notes/receivers, /products, /returns, /{id}/export; POST create, cancel | issue forms, writes, file | Skipped (issuer screens) |
| GET /debit-notes/summary, / , /{id} | debit notes | Tools (summary replaced by a scan, RI1) |
| GET /debit-notes/receivers, /{id}/export; POST create, payments | issue forms, writes, file | Skipped |

## 5. Tools before the rework (11, all pass-through)

`get_retailer_invoice_summary`, `list_retailer_invoices`, `get_retailer_invoice`, `get_retailer_invoice_by_order`, `get_retailer_credit_note_summary`, `list_retailer_credit_notes`, `get_retailer_credit_note`, `get_retailer_credit_note_by_return`, `get_retailer_debit_note_summary`, `list_retailer_debit_notes`, `get_retailer_debit_note`. Raw rows with no field list, so `dealer_mobile`, `gst_number` and `billing_address` reached the model, and the debit-note summary answered zero.

## 6. Tool by tool

Counts are from the router code (the fixture carries every field). "Added" figures come from the partner helpers unless marked.

### get_retailer_invoice_summary
- **Inputs:** `date_from`, `date_to`. Not exposed: `view` (ignored for a retailer).
- **Backend fields:** 6. **Kept:** 6. **Removed:** none.
- **Added:** `unpaid`, `paid_pct`, `overdue_pct`, `status_share_pct`. **Result:** 6 + 4 = 10.
- **Note:** status names, money pointer, scope line (received only; farmer invoices are not counted).
- **Open:** the overdue flag lags up to a day (RI5).

### list_retailer_invoices
- **Inputs:** `status`, `search`, `payment_mode`, `date_from`, `date_to`, `sort_by`, `sort_dir`, `skip`, `limit` (default 25); **new** `unpaid_only`, `past_due_only`, `due_within_days` (read every page and filter). Not exposed: `dealer_id`, `view`.
- **Backend fields per row:** 34 (+ `payments`, 7 each).
- **Kept (20):** invoice_id, invoice_number, order_id, order_number, invoice_date, due_date, payment_terms, subtotal_amount, discount_amount, tax_amount, total_amount, paid_amount, credited_amount, settled_amount, balance_amount, status, status_label, is_overdue, payment_method, created_at.
- **Removed (14):** `dealer_mobile`, `gst_number`, `billing_address` (phone, tax id, address); `credit_summary` (null on the list); `items` (empty on the list); `payments` (folded into payment_count, last_payment_on, payment_modes, days_to_pay); `updated_at`; `requester_type`, `parent_type`, `seller_type` (folded into `direction` and `counterparty_type`); `dealer_name`, `dealer_code`, `seller_name`, `seller_code` (folded into `counterparty_*`).
- **Added (14):** `direction`, `counterparty_name`, `counterparty_code`, `counterparty_type` (new here), `is_unpaid`, `is_past_due`, `days_overdue`, `days_to_due`, `aging_bucket`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`, `days_to_pay`.
- **Result:** 20 + 14 = 34 against 34 (+ payments).
- **Tool note:** `page_totals` (invoices, total, outstanding, past due, by status, by_direction, outstanding_by_direction) for the page; with a filter flag, `scan` (read, matching, complete).
- **Open:** RI4 (page size); lists never hold issued invoices (RI2).

### get_retailer_invoice
- **Inputs:** `invoice_id`. **Backend fields:** 26 top level (detail allow-list) + `seller_info` (+ items 11, payments 7, credit_notes 4, credit_summary 4).
- **Kept:** the amounts and dates (16), `requester_type`, `parent_type`, `seller_info` (name, codes only), `credit_summary` (4), items (10), payments (5), credit_notes (3).
- **Removed:** `dealer_mobile`, `gst_number`, `billing_address`, `dealer_name`, `dealer_code` (own identity; replaced by counterparty); item `item_id`, `sku_id`; payment `payment_id`, `created_at`; credit note `credit_note_id`; seller_info mobile, GST, address.
- **Added:** direction fields (4), `i_owe_this`, `owed_to_me`, the 10 invoice flags, `qty_ordered`, `qty_billed`, `has_short_billing`, `line_count`.
- **Open:** an issued (own sale) invoice has no seller info, its counterparty is the buyer (RI6).

### get_retailer_invoice_by_order
- **Inputs:** `order_id`. List-shaped row plus `items` (list) and `credit_summary`. Same keep/remove as the list, plus items and payments; `seller_name`, `seller_code` kept but empty (RI3). Added as for the detail. A farmer order the retailer sold returns an ISSUED invoice here.

### get_retailer_invoice_totals (new)
- **Why:** no route totals money, and the retailer's received book cannot be summed from one 100-row page. Questions: how much do I owe, what is overdue, who do I owe most, this month against last.
- **Inputs:** `date_from`, `date_to`, `status`, `compare_from`, `compare_to`. Reads every page (cap 20 pages = 2,000 invoices) through `retailer_invoices_scan.scan_list`, which, unlike the partner scan, never raises on an empty or odd reply.
- **Output:** the partner `summarise_invoices` figures for the received side (invoiced, average, tax, discount, paid in cash, settled by credit notes, collection rate; unpaid count and outstanding; past due with not-yet-flagged count and oldest days; outstanding by age; by status, month, payment mode; days to pay) with `by_dealer` renamed `by_counterparty` (each supplier: outstanding, past due, oldest overdue, most-owed). `compare` for an earlier period.
- **Note:** `scan` (invoices read, matching, complete, warning when capped), `earlier_scan`.

### get_retailer_account_position (new)
- **Why:** the question "what do I owe in total / what is my net position" spans invoices, debit notes, credit notes and farmer receivables, four routes.
- **Inputs:** none. Reads every received invoice, credit note and debit note, plus the analytics (`receivables_vs_payables`).
- **Output:** `i_owe` (invoices outstanding, invoices past due, debit notes outstanding, total payable), `unspent_credit_notes` (count, value), `payable_after_unspent_credit`, `owed_to_me_by_farmers` (null when analytics failed, with a warning in the note).
- **Note:** `scan_invoices`, `scan_credit_notes`, `scan_debit_notes`.
- **Open:** a credit note is spent whole against one invoice by the issuer, so `payable_after_unspent_credit` is an upper bound on the saving, not a promise.

### get_retailer_credit_note_summary
- **Inputs:** none (`view` not exposed). **Backend fields:** 2 (total_count, total_value), counting cancelled notes. **Kept:** 2.
- **Added:** `by_status`, `active_count`, `active_value`, `available_count`, `available_value` (from reading every note). **Result:** 2 + 5.

### list_retailer_credit_notes
- **Inputs:** `status`, `skip`, `limit` (default 25); **new** `search` (reads every note: number, issuer, invoice, return, reason). Not exposed: `view`.
- **Backend fields per row:** 28 (+ items 11).
- **Kept (18 + items 6):** credit_note_id, credit_note_number, return_id, return_number, invoice_id, invoice_number, reason, subtotal_amount, tax_amount, total_amount, status, status_label, issued_at, applied_at, redeemed_invoice_number, remarks, requester_type, parent_type; items: product_name, quantity, unit_price, gst_percentage, gst_amount, total_amount.
- **Removed (10):** `dealer_id`, `partner_id`, `issued_by`, `redeemed_invoice_id`, `redeemed_by` (internal ids and a user id); `dealer_name`, `dealer_code` (the retailer itself), `issuer_name`, `issuer_code` (folded into counterparty); item `credit_note_item_id`, `sku_id`, `item_code`, `return_item_id`.
- **Added (8):** `direction`, `counterparty_name`, `counterparty_code`, `counterparty_type`, `is_available`, `days_since_issued`, `days_to_apply`, `item_count`.
- **Tool note:** `page_totals` (count, value, available value, by status, by_direction).

### get_retailer_credit_note / get_retailer_credit_note_by_return
- Same fields as the list row. Empty data means no note for that return. By-return checks ownership in the backend.

### get_retailer_debit_note_summary
- **Backend:** the route returns `{total_count: 0, total_value: 0}` for a retailer (RI1). The tool does not call it; it reads every debit note and returns `total_count`, `total_value`, `by_status`, `unpaid_count`, `outstanding_value`, `paid_value`. Note `basis` says why.

### list_retailer_debit_notes
- **Inputs:** `status`, `invoice_id`, `skip`, `limit` (default 25); **new** `search`, `unpaid_only` (read every note).
- **Backend fields per row:** 26 (+ payments 7). A list filtered by `invoice_id` returns the narrower 17-field shape (no `parent_type`, no `payments`, no `created_at`).
- **Kept (15):** debit_note_id, debit_note_number, invoice_id, invoice_number, reason, particulars, subtotal_amount, tax_amount, total_amount, paid_amount, balance_amount, status, status_label, issued_at, remarks.
- **Removed:** `dealer_id`, `partner_id`, `issued_by`, `can_record_payment` (internal ids, write hint); `dealer_name`, `dealer_code`, `issuer_name`, `issuer_code` (folded); `requester_type`, `parent_type` (folded); `created_at` (duplicate of issued_at); `payments` (folded into the flags on the list).
- **Added (11):** direction fields (4), `is_unpaid`, `days_since_issued`, `days_outstanding`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`.
- **Note:** `page_totals` (count, value, paid, outstanding, by status).

### get_retailer_debit_note
- Same plus `payments` (5 fields each). For a retailer `status_label` reads "Pending Payment" for an Issued note.

## 7. Questions (all checked in `tests/tools/retailer/test_retailer_invoices.py` against the fixture)

| Question | Tool | Status |
|---|---|---|
| How much do I owe my dealer? | `get_retailer_invoice_totals` (unpaid.outstanding) | Compute, checked |
| What is overdue, and how late is the oldest? | totals (past_due), or `list_retailer_invoices` past_due_only | Compute, checked |
| Which supplier do I owe most / have most past due? | totals `by_counterparty` | Compute, checked |
| What falls due this week / next 30 days? | list `due_within_days` | Compute, checked |
| My unpaid invoices | list `unpaid_only` | Tool, checked |
| How many invoices are paid / unpaid / overdue? | `get_retailer_invoice_summary` | Tool, checked |
| Which invoice belongs to order X? Is it paid? | `get_retailer_invoice_by_order` | Tool, checked (seller blank, RI3) |
| Show invoice X, how late, short billed? | `get_retailer_invoice` | Tool, checked |
| Invoiced this month against last | totals compare | Compute, checked |
| What do I owe in total, with debit notes and credit? | `get_retailer_account_position` | Combine, checked |
| What do farmers owe me? | `get_retailer_account_position.owed_to_me_by_farmers`, RET005 invoice analytics | Combine, checked |
| List the invoices I raised to farmers | none (RI2) | Gap: only by id or order |
| How many credit notes, how much unspent credit? | `get_retailer_credit_note_summary` | Compute, checked |
| Which credit notes are unapplied? | `list_retailer_credit_notes` (is_available) | Tool, checked |
| Credit note for return X | `get_retailer_credit_note_by_return` | Tool, checked |
| How many debit notes, how much do I owe on them? | `get_retailer_debit_note_summary` | Compute, checked (RI1) |
| Debit notes on invoice X, unpaid ones, paid yet? | `list_retailer_debit_notes`, `get_retailer_debit_note` | Tool, checked |
| Which payment mode did I use most? | totals `by_payment_mode` | Compute |

Result: 36 tests pass for RET004 + RET005 (27 here); no WRONG found after the fixes below. One fixture bug in the first run was my own expected value (oldest overdue is 67 days, not 46).

## 8. Backend fixes (not made; ids RI)

| Id | Where | Problem | Impact | AI layer today | Status |
|---|---|---|---|---|---|
| RI1 | `debit_note_service/service.py:246-258` | `get_summary` answers zero for RETAILER (not an issuer, not dual-role). The comment says a retailer "gets no card here" | High: the summary tool would say 0 debit notes | Tool reads every note and totals them | Open |
| RI2 | `invoice_repository.py:372-375` (and the credit/debit services) | A retailer's list and summary never include documents it issued (parent_type RETAILER), though detail by id works | Medium: farmer invoices cannot be listed or counted; only analytics totals them | Directions computed; farmer receivables come from analytics | Open |
| RI3 | `invoice_router.py:508-514`, `_fmt_with_lookups` | by-order route does not fill `seller_name`, and the detail adds `seller_info` only on `/{id}` | Low: no supplier name on by-order | Tool says counterparty_name is empty; list or detail names it | Open |
| RI4 | `invoice_router.py` list `limit` default 10, credit and debit notes default 20 (max 500) | A bare call shows 10 invoices of many | Low | Tools ask for 25 | Open |
| RI5 | `invoice_overdue_scheduler.py` | Status flips to over_due once a day | Low: an overdue invoice can read "Issued" | `is_past_due` is worked out from the due date | Open |
| RI6 | `invoice_router.py:526-535` | No `seller_info` for an invoice the retailer itself issued (parent_type RETAILER) | Low | direction = issued, counterparty = the buyer from `dealer_name` | Open |
| RI7 | `invoice_repository.py:614-646` | Invoice analytics is issuer side only; "payables" is unpaid debit notes, not the invoices owed to the dealer | Medium: analytics cannot answer "what do I owe" | New totals and position tools | Open |
| RI8 | `invoice_router.py` `/summary` | Counts and `total_paid` only, no outstanding or overdue money | Low | totals tool | Open |

Gap for the lead: the shared partner helper `scan_orders` indexes `body["note"]` and `body["data"]` directly and raises on a reply with no rows (task note); the retailer tools use `retailer_invoices_scan.scan_list` instead. Not edited.

## 9. Checklist

- [x] Endpoints collected (including writes, exports, issuer-only routes)
- [x] All 11 tools reworked (kept, removed with reasons, added); privacy fields dropped
- [x] 2 new tools (totals, account position) plus new filters (`unpaid_only`, `past_due_only`, `due_within_days`, `search`)
- [x] Questions checked offline against a fake backend with plain-code ground truth (27 tests)
- [x] Tools tolerate a list, None or odd shape (test)
- [ ] `TOOLS.md` rows merged by the lead from `tools-md-rows.md`
- [x] Duplicate `get_retailer_indent_analytics` seen mid-work is resolved (only in reports.py now)
