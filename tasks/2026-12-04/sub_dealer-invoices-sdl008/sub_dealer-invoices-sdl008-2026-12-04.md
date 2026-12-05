# Sub-dealer invoices, credit notes and debit notes (SDL008), 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Handoff: `tasks/DEALER_PORTAL_HANDOFF.md`. Closest finished modules: dealer `tasks/2026-12-01/dealer-invoices-dlr009/` (same routes, one tier up) and retailer `tasks/2026-12-04/retailer-invoices-ret004/`. Invoice analytics for the sub-dealer is under Reports: `tasks/2026-12-04/sub_dealer-reports-sdl005/`.

## 1. Goal and scope

Everything a sub-dealer asks about money on paper: what it owes its parent (a dealer or a partner), what its retailers owe it, which invoices are late, how much credit it holds, which debit notes are unpaid. A sub-dealer is on both sides of the book, so every row carries a worked-out `direction`, and a totals tool reads every invoice (never one page).

In: the existing ten reads, reworked, and three new tools (invoice totals, available credit notes for an invoice, credit note by return). Out (Skipped): all writes (record payment, issue or cancel a note), exports and PDF downloads, the financial audit log (scoped by actor, not entity), the create-form pickers (`/credit-notes/receivers`, `/products`, `/returns`, `/debit-notes/receivers`).

## 2. Base endpoints

`{backend}/api/v1/orders/invoices/...` (order_service, `invoice_router.py`), `{backend}/api/v1/credit-notes/...` (credit_note_service), `{backend}/api/v1/debit-notes/...` (debit_note_service). Header `Authorization: Bearer <user token>`. The sub-dealer's own id comes from the login; no tool takes an org id.

## 3. Backend endpoints of the module

| Method and path | Screen | Status |
|---|---|---|
| GET `/orders/invoices/summary` | Invoice status counts | Tool `get_sub_dealer_invoice_summary` |
| GET `/orders/invoices/list` | Invoice list (Received and Issued tabs) | Tools `list_sub_dealer_invoices`, `get_sub_dealer_invoice_totals` |
| GET `/orders/invoices/{id}` | Invoice detail | Tool `get_sub_dealer_invoice` |
| GET `/orders/invoices/by-order/{order_id}` | Invoice of an order | Tool `get_sub_dealer_invoice_by_order` |
| GET `/orders/invoices/{id}/available-credit-notes` | Record Payment > Credit | New tool `list_sub_dealer_available_credit_notes` (ownership checked: issuer only, invoice_router.py:566) |
| GET `/orders/invoices/analytics` | Receivables dashboard | Tool in Reports (SDL005) |
| GET `/orders/invoices/audit-logs`, `/export`, `/{id}/export` | Audit, downloads | Skipped |
| POST `/orders/invoices/{id}/payments`, `/{id}/credit-notes` | Record payment | Skipped (write) |
| GET `/credit-notes/summary`, `/credit-notes/`, `/credit-notes/{id}` | Credit notes | Tools `get_sub_dealer_credit_note_summary`, `list_sub_dealer_credit_notes`, `get_sub_dealer_credit_note` |
| GET `/credit-notes/by-return/{return_id}` | Credit note of a return | New tool `get_sub_dealer_credit_note_by_return` (access checked: credited entity or issuer, service.py:_check_access) |
| GET `/credit-notes/receivers`, `/products`, `/returns`, `/{id}/export`; POST `/`, `/{id}/cancel` | Issue form, PDF, writes | Skipped |
| GET `/debit-notes/summary`, `/debit-notes/`, `/debit-notes/{id}` | Debit notes | Tools `get_sub_dealer_debit_note_summary`, `list_sub_dealer_debit_notes`, `get_sub_dealer_debit_note` |
| GET `/debit-notes/receivers`, `/{id}/export`; POST `/`, `/{id}/payments` | Issue form, PDF, writes | Skipped |

## 4. Tools before the rework (10)

| Tool | Endpoint | Problem |
|---|---|---|
| `get_sub_dealer_invoice_summary` | `/orders/invoices/summary` | Five counts; no unpaid total or shares; with no view counts both sides together. |
| `list_sub_dealer_invoices` | `/orders/invoices/list` | Page of 10, all 34 fields (buyer mobile, GST number, billing address, seller ids, internal ids), no direction, no overdue by date. |
| `get_sub_dealer_invoice` | `/orders/invoices/{id}` | Whole record including the buyer's mobile, GST number and billing address. |
| `get_sub_dealer_invoice_by_order` | `/orders/invoices/by-order/{order_id}` | Same leaks, no direction. |
| `get_sub_dealer_credit_note_summary` | `/credit-notes/summary` | Two numbers over every note, cancelled included; no view means received only. |
| `list_sub_dealer_credit_notes` | `/credit-notes/` | Page of 20, ids, buyer and issuer ids, free text unmasked. |
| `get_sub_dealer_credit_note` | `/credit-notes/{id}` | Same. |
| `get_sub_dealer_debit_note_summary` | `/debit-notes/summary` | Two numbers; no view means the issued side (the opposite default to the list). |
| `list_sub_dealer_debit_notes` | `/debit-notes/` | Page of 20, ids, payments, free text unmasked. |
| `get_sub_dealer_debit_note` | `/debit-notes/{id}` | Same. |

## 5. Tool by tool

Direction rule (all tools): the backend does not say which way a row goes. `parent_type == SUB_DEALER` means the sub-dealer issued it (to a retailer); anything else (DEALER or PARTNER) means it received it. `counterparty_name` and `counterparty_code` name the OTHER side (the supplier for received, the retailer for issued), because `dealer_name` is always the buyer, which for a received row is the sub-dealer itself. Debit notes filtered by invoice come back without `parent_type`, so the `view` the tool asked for decides the direction there. Free text (`reason`, `remarks`, `particulars`, and a payment's `remarks`) is run through `scrub_text` (emails, phone numbers, PAN and GST masked) because the trimmer only masks keys named exactly mobile, phone, email or contact_number.

### `get_sub_dealer_invoice_summary` (reworked)
- **Endpoint and inputs:** `GET /orders/invoices/summary`; view (received, issued), date_from, date_to.
- **Total fields from the backend:** 6 (total, issue, paid, partial_paid, over_due, total_paid).
- **Kept:** all 6. **Removed:** none.
- **Added:** `unpaid` (issue + partial_paid + over_due), `paid_pct`, `overdue_pct`, `status_share_pct`.
- **Result in numbers:** 6 + 4 = 10, against 6.
- **Tool note:** `status_names`, `money`, `scope`.
- **Notes:** with no view both sides are counted together (backend). SD-I5 (the overdue flag lags a day). The money owed is in `get_sub_dealer_invoice_totals`.

### `list_sub_dealer_invoices` (reworked)
- **Endpoint and inputs:** `GET /orders/invoices/list`; view, status, search, payment_mode, date_from, date_to, sort_by, sort_dir, skip, limit (25 when none); new `unpaid_only` and `past_due_only` (read every page and filter here). Not exposed: `dealer_id` (approver drill-down).
- **Total fields from the backend:** 34 per invoice (items is empty here; payments 7 each).
- **Kept (20 base + 13 added = 33 in the field list):** invoice_id, invoice_number, order_id, order_number, invoice_date, due_date, payment_terms, subtotal_amount, discount_amount, tax_amount, total_amount, paid_amount, credited_amount, settled_amount, balance_amount, status, status_label, is_overdue, payment_method, created_at.
- **Removed (not added):** dealer_name, dealer_code (replaced by counterparty), dealer_mobile (phone), gst_number (tax id), billing_address (address block), seller_name, seller_code, seller_type, requester_type, parent_type (replaced by direction and counterparty), credit_summary (empty on lists), items (always empty on lists), payments (used only to work out the payment figures), updated_at (duplicate of created_at).
- **Added:** direction, counterparty_name, counterparty_code; is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes, days_to_pay.
- **Result in numbers:** 20 kept + 13 added = 33, against 34 (14 fields out).
- **Tool note:** `page_totals` (invoices, total, outstanding, past due, by status, `by_direction`, `outstanding_by_direction`) for the page only; with unpaid_only or past_due_only, `scan` says how many were read.
- **Notes:** overdue is by the due date, not the backend flag (SD-I5). An unpaid invoice is one with a balance above zero.

### `get_sub_dealer_invoice` (reworked)
- **Endpoint and inputs:** `GET /orders/invoices/{invoice_id}`; invoice_id (from a list).
- **Total fields from the backend:** 26 (the detail allow-list, invoice_router.py:160) plus `seller_info`; items 12, payments 7.
- **Kept (40 in the field list with the added ones):** invoice_id, invoice_number, order_number, invoice_date, due_date, payment_terms, the six amounts, status, status_label, `seller_info` (name, dealer_code, partner_code), `credit_summary` (overall_credit_limit, outstanding_amount, available_credit, utilization_pct), `items` (product_name, hsn_code, uom, ordered_qty, billedQty, unit_price, amount, line_total, gst_rate, gst_amount), `payments` (payment_date, amount_paid, payment_mode, reference_number, remarks), `credit_notes` (credit_note_number, amount, applied_at).
- **Removed (not added):** dealer_name, dealer_code (replaced by counterparty), dealer_mobile (phone), gst_number (tax id), billing_address (address block), requester_type, parent_type; in `seller_info` the GST number and every other seller field; per item item_id and sku_id (internal ids), category; per payment payment_id, created_at.
- **Added:** direction, counterparty_name, counterparty_code, i_owe_this, owed_to_me, the invoice flags (is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes, days_to_pay) and from the lines qty_ordered, qty_billed, has_short_billing, line_count.
- **Tool note:** none. **Notes:** SD-I2 (buyer contacts are sent in full).

### `get_sub_dealer_invoice_by_order` (reworked)
- **Endpoint and inputs:** `GET /orders/invoices/by-order/{order_id}`; order_id (the order's id, not its number).
- **Total fields from the backend:** 34 (the full list shape; items filled).
- **Kept:** the list fields, `credit_summary`, `items` (product_name, category and the invoice item fields), `payments`. **Removed:** as for the list (buyer mobile, GST number, billing address, seller and role fields, updated_at); per item item_id, sku_id.
- **Added:** direction, counterparty, i_owe_this, owed_to_me, the invoice flags and the line figures. 42 fields in the list with those.
- **Notes:** this route does not name the issuer for an invoice I received, so `counterparty_name` can be empty there (SD-I3).

### `get_sub_dealer_credit_note_summary` (reworked)
- **Endpoint and inputs:** `GET /credit-notes/summary` and `GET /credit-notes/` (every page, to split by status); view (received, issued). With no view both sides are returned, under `received` and `issued`.
- **Total fields from the backend:** 2 (total_count, total_value), counting cancelled notes.
- **Kept:** both. **Removed:** none.
- **Added:** `by_status` (count and value per Issued, Applied, Cancelled), `active_count`, `active_value`, `available_count`, `available_value` (Issued notes: credit not yet spent).
- **Tool note:** `scan` (and `scan_issued`). **Notes:** SD-I1 (the two summaries default to different sides; the tool always sends a view).

### `get_sub_dealer_debit_note_summary` (reworked)
- Same shape. **Backend fields:** 2 (total_count, total_value). **Added:** `by_status` (Issued, Partially Paid, Paid), `unpaid_count`, `outstanding_value`, `paid_value`. **Removed:** none. **Notes:** SD-I1.

### `list_sub_dealer_credit_notes` (reworked)
- **Endpoint and inputs:** `GET /credit-notes/`; view (default received, as the backend), status, skip, limit (25 when none); new `search` (number, party, invoice, return or reason; reads every page and filters here).
- **Total fields from the backend:** 28 per note; items 11.
- **Kept (17 + 4 added + 3 direction = 24 in the field list):** credit_note_id, credit_note_number, return_id, return_number, invoice_id, invoice_number, reason, subtotal_amount, tax_amount, total_amount, status, status_label, issued_at, applied_at, redeemed_invoice_number, remarks, `items` (product_name, quantity, unit_price, gst_percentage, gst_amount, total_amount).
- **Removed (not added):** dealer_id, partner_id, issued_by, redeemed_invoice_id, redeemed_by (internal ids), dealer_name, dealer_code, issuer_name, issuer_code, requester_type, parent_type (replaced by counterparty), per item credit_note_item_id, sku_id, item_code, return_item_id (internal ids).
- **Added:** direction, counterparty_name, counterparty_code, is_available (Issued, not yet spent), days_since_issued, days_to_apply, item_count.
- **Tool note:** `page_totals` (count, value, available value, by status, by_direction). **Notes:** `Applied` shows as `Approved` in `status_label`.

### `get_sub_dealer_credit_note` (reworked) and `get_sub_dealer_credit_note_by_return` (new)
- **Endpoints:** `GET /credit-notes/{credit_note_id}` and `GET /credit-notes/by-return/{return_id}`. One note each; same 28 backend fields, same kept and removed lists and added figures as the list. The by-return answer is empty when no note exists.
- **Reason for the new one:** "which credit note was issued for return X" has no other route. Access is checked by the backend (credited entity or issuer).

### `list_sub_dealer_debit_notes` (reworked)
- **Endpoint and inputs:** `GET /debit-notes/`; view (default received), status, invoice_id, skip, limit (25 when none); new `search` and `unpaid_only` (read every page and filter here).
- **Total fields from the backend:** 27 per note; payments 7.
- **Kept (15 + 7 added + 3 direction = 25):** debit_note_id, debit_note_number, invoice_id, invoice_number, reason, particulars, subtotal_amount, tax_amount, total_amount, paid_amount, balance_amount, status, status_label, issued_at, remarks.
- **Removed (not added):** dealer_id, partner_id, issued_by (internal ids), dealer_name, dealer_code, issuer_name, issuer_code, requester_type, parent_type (replaced by counterparty), created_at (duplicate of issued_at), can_record_payment (write hint), payments (list only; the detail keeps them).
- **Added:** direction, counterparty_name, counterparty_code, is_unpaid, days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on, payment_modes.
- **Tool note:** `page_totals` (count, value, paid, outstanding, by status, by_direction). **Notes:** a list filtered by invoice has no payment lines (SD-I4); the receiver sees `Pending Payment` as the label of an Issued note.

### `get_sub_dealer_debit_note` (reworked)
- **Endpoint:** `GET /debit-notes/{debit_note_id}`. 27 backend fields. **Kept:** the list fields plus `payments` (payment_date, amount_paid, payment_mode, reference_number, remarks); 26 with the figures. **Removed:** as the list, and per payment payment_id, created_at. **Added:** as the list.

## 6. New tools

### `get_sub_dealer_invoice_totals` (new)
Reason: "how much do I owe my supplier", "how much is overdue", "which retailer owes me most", "invoiced this month against last" need every invoice.
- **Endpoint:** `GET /orders/invoices/list`, every page (100 a page, at most 20 pages). Inputs: view, date_from, date_to, status, compare_from and compare_to (both or neither).
- **Answer:** per side present (received, issued): invoices (count, invoiced, avg_invoice_value, tax, discount, paid_in_cash, settled_by_credit_notes, collection_rate_pct), unpaid (count, outstanding), past_due (count, amount, oldest_days_overdue, not_yet_flagged_overdue), aging, avg_days_to_pay, by_status, by_month, by_payment_mode, by_counterparty (top by outstanding, who owes most, most past due, longest overdue); `position` (i_owe_my_supplier, my_retailers_owe_me, net_receivable, past due each way); `compare` (the change per side). The overall figure of the two sides together is left out (it adds what I owe to what I am owed).
- **Tool note:** `scan` (invoices read of matching, complete, a warning when the cap cuts it short).

### `list_sub_dealer_available_credit_notes` (new)
Reason: "can a credit note be used on invoice X". `GET /orders/invoices/{invoice_id}/available-credit-notes`. Refused by the backend for an invoice I received (issuer only). Kept: credit_note_id, credit_note_number, total_amount, issued_at, reason (reason masked as free text), can_apply, days_since_issued. Note: totals (notes, usable_notes, usable_value).

### `get_sub_dealer_credit_note_by_return` (new): see above.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many invoices do I have, how many unpaid, paid, overdue? | Tool | get_sub_dealer_invoice_summary (view per side) |
| How much do I owe my dealer / partner? | Compute | get_sub_dealer_invoice_totals (received.unpaid.outstanding, position) |
| How much do my retailers owe me? | Compute | get_sub_dealer_invoice_totals (issued), or analytics in SDL005 |
| Which invoices are overdue / past due? | Compute | list_sub_dealer_invoices (past_due_only) |
| My unpaid invoices | Compute | list_sub_dealer_invoices (unpaid_only) |
| Which retailer owes me most, is longest overdue? | Compute | get_sub_dealer_invoice_totals (by_counterparty) |
| How much did I invoice this month against last month? | Compute | get_sub_dealer_invoice_totals (compare) |
| Aging of what I owe or am owed | Compute | get_sub_dealer_invoice_totals (aging) |
| How long do retailers take to pay? | Compute | get_sub_dealer_invoice_totals (avg_days_to_pay) |
| Show invoice X, how much is paid, how late is it | Tool | get_sub_dealer_invoice (flags) |
| Which invoice belongs to order X, has it been paid? | Tool | get_sub_dealer_invoice_by_order |
| Invoices paid by UPI / in a month | Tool | list_sub_dealer_invoices (payment_mode, dates); totals by_payment_mode, by_month |
| Was the invoice billed short? | Compute | get_sub_dealer_invoice (has_short_billing, qty_billed) |
| How many credit notes do I have, how much unspent credit? | Compute | get_sub_dealer_credit_note_summary (available_value) |
| Which credit notes are unapplied? | Tool | list_sub_dealer_credit_notes (status Issued, is_available) |
| Credit note for return X | Tool | get_sub_dealer_credit_note_by_return |
| Can a credit note pay invoice X? | Tool | list_sub_dealer_available_credit_notes |
| How many debit notes, how much do I owe on them? | Compute | get_sub_dealer_debit_note_summary (outstanding_value) |
| Debit notes on invoice X, unpaid debit notes | Tool | list_sub_dealer_debit_notes (invoice_id, unpaid_only) |
| What do I owe in total (invoices + debit notes)? | Combine | totals (invoices) + debit note summary (received); two calls |
| Credit limit left with my dealer | Tool | get_sub_dealer_invoice (credit_summary) |
| Record a payment, issue or cancel a note | Skipped | write |
| Download an invoice | Skipped | file |

Offline question check: `tests/tools/sub_dealer/test_sub_dealer_invoices.py` (31 tests) runs the real tools against a fake backend with seven invoices (three received, four issued), five credit notes and four debit notes; every expected figure (outstanding per side, past due days, settled by credit notes, position, compare, page totals, flags) is worked out in plain code from the fixture rows. All pass, no WRONG. Gaps: the received side of the book has no analytics route (SD-I7), so ageing of what I owe comes from the totals tool only.

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem | What the AI layer does today |
|---|---|---|---|---|
| SD-I1 | Medium | Open | The two note summaries default to different sides: credit-notes `summary` with no view counts the received side (credit_note_service/service.py:275-282), debit-notes `summary` with no view counts the issued side (debit_note_service/service.py:246-258), while both lists default to received. | The tools always send `view`, and with none given read both sides. |
| SD-I2 | Medium | Open | Invoice list, detail and by-order send the buyer's `dealer_mobile`, `gst_number` and `billing_address` to the seller in full (invoice_router.py:_fmt, :84-150; INVOICE_DETAIL_FIELDS :160). A retailer's phone and GST reach every sub-dealer invoice row. | All three fields are dropped in the tool. |
| SD-I3 | Low | Open | `/orders/invoices/by-order/{order_id}` does not name the seller (no `seller_info`, invoice_router.py:504-513), though the list does. | `counterparty_name` is empty for a received invoice there; the description says so. |
| SD-I4 | Low | Open | Debit notes filtered by `invoice_id` come back in a narrower shape with no `parent_type` and no payments (LINKED_DEBIT_NOTE_FIELDS, debit_note_service/router.py). | The requested view decides the direction; payment figures are empty there. |
| SD-I5 | Low | Open | The overdue flag is set once a day (invoice_overdue_scheduler.py), so an invoice just past its due date still reads `issue` or `partial_paid`. | Overdue is worked out from the due date; the summary note says so. |
| SD-I6 | Low | Open | `reason`, `remarks`, `particulars` and a payment's `remarks` are free text: a user can type a phone number into them. | Masked in the tool (`scrub_text`). |
| SD-I7 | Medium | Open | Invoice analytics cover only the invoices the sub-dealer raised (`_analytics_scope_conditions`, invoice_repository.py:390-440); nothing totals what it owes its parent, and `payables` there is only unpaid debit notes. | `get_sub_dealer_invoice_totals` reads the received list; the analytics tool says what its payables are. |
| SD-I8 | Low | Open | Credit-note `view=issued` filters on `partner_id == org_id` only, with no check of `parent_type` (service.py:267-268); ids are UUIDs so a clash is not realistic. | None needed. |
| SD-I9 | Low | Open | `/credit-notes/by-return/{id}` answers 200 with `data: null` when no note exists. | The tool says empty data means none. |

## 9. Checklist

- [x] Endpoints collected and sorted; direction checked against `invoice_repository._scope_query` for SUB_DEALER.
- [x] Every tool reworked with its entry above; three new tools (13 tools, was 10).
- [x] Tests: `tests/tools/sub_dealer/test_sub_dealer_invoices.py` (31 passing), plus `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` and `tests/tools/sub_dealer/test_sub_dealer_tools.py`.
- [x] `tools-md-rows.md` written (13 rows, real field lists) for the lead to merge into `tools/sub_dealer/TOOLS.md`.
- [x] Backend fixes written (SD-I1 to SD-I9). Privacy: no phone, GST, address or id reaches the output; free text masked.
- [ ] Live check: not part of the flow. Nothing committed.
