# Partner invoice management (PRT004): module file (2026-12-01)

Menu module PRT004 "Invoice Management", with the invoice analytics tool that sits under PRT009. Backend: invoices in `order_service` (`invoice_router.py`), credit notes in `credit_note_service`, debit notes in `debit_note_service`. Tools: `ai-layer/tools/partner/invoices/tools.py`; helpers `invoice_metrics.py`, `invoice_totals.py`; tests `ai-layer/tests/tools/partner/test_partner_invoices.py` and `test_partner_invoice_questions.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Make every read question a partner can ask about invoices, credit notes and debit notes answerable from the tools, with the figures already worked out, and write down every field the tools leave out so it can be added back if it is really needed.

**In scope:** the read routes of the three services (the partner screens, and reads not on a screen).
**Out of scope for now:** writes (record a payment on an invoice or a debit note, issue a credit or debit note, cancel a credit note), the file exports (PDF, CSV, Excel), and the pickers that only feed the issue forms (`/credit-notes/receivers`, `/credit-notes/products`, `/credit-notes/returns`, `/debit-notes/receivers`).

## 2. Base endpoint

All through the gateway, with `Authorization: Bearer <token>`:

| For | Base |
|---|---|
| Invoices | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/orders/invoices` |
| Credit notes | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/credit-notes` |
| Debit notes | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/debit-notes` |

## 3. All backend endpoints, sorted by use on the partner screens

The partner pages are in `dms_ui/src/portals/partner/pages/invoice/`. Group 1 is what they call (the most used first, by the number of calls in the page code, not by real traffic).

### Invoices

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/list` | Invoice list (4 calls) | Tool `list_invoices` |
| 2 | GET | `/summary` | Status cards | Tool `get_invoice_summary` |
| 3 | GET | `/{invoice_id}` | Invoice detail | Tool `get_invoice` |
| 4 | GET | `/audit-logs` | Audit tab | **New tool** `list_invoice_audit_logs` |
| 5 | GET | `/{invoice_id}/available-credit-notes` | Record Payment, Credit | **New tool** `list_available_credit_notes` |
| 6 | GET | `/{invoice_id}/export`, `/export` | PDF and export buttons | Skipped (file) |
| 7 | POST | `/{invoice_id}/payments` | Record Payment | Skipped (write) |
| 8 | GET | `/by-order/{order_id}` | not on a screen | Tool `get_invoice_by_order` |
| 9 | GET | `/analytics` | not on a screen | Tool `get_invoice_analytics` |
| 10 | GET | `/analytics/export` | not on a screen | Skipped (file) |

### Credit notes

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/` | Credit notes list (2 calls) | Tool `list_credit_notes` |
| 2 | GET | `/summary` | Credit notes card (2 calls) | Tool `get_credit_note_summary` |
| 3 | GET | `/{id}` | note detail | Tool `get_credit_note` |
| 4 | GET | `/by-return/{return_id}` | not on a screen | Tool `get_credit_note_by_return` |
| 5 | GET | `/{id}/export` | PDF | Skipped (file) |
| 6 | POST | `/`, `/{id}/cancel` | Issue, Cancel | Skipped (write) |
| 7 | GET | `/receivers`, `/products`, `/returns` | Issue form pickers | Skipped (feeds a write) |

### Debit notes

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/` | Debit notes list (3 calls) | Tool `list_debit_notes` |
| 2 | GET | `/summary` | Debit notes card (2 calls) | Tool `get_debit_note_summary` |
| 3 | GET | `/{id}` | note detail | Tool `get_debit_note` |
| 4 | GET | `/{id}/export` | PDF | Skipped (file) |
| 5 | POST | `/`, `/{id}/payments` | Issue, Record Payment | Skipped (write) |
| 6 | GET | `/receivers` | Issue form picker | Skipped (feeds a write) |

## 4. Tools before the rework (12)

`get_invoice_summary`, `list_invoices`, `get_invoice`, `get_invoice_by_order`, `get_invoice_analytics` (menu PRT009), `get_credit_note_summary`, `list_credit_notes`, `get_credit_note`, `get_credit_note_by_return`, `get_debit_note_summary`, `list_debit_notes`, `get_debit_note`. None had a field list or any worked-out figure: every row came back with all its fields (a list row is 34 fields, with each invoice's whole payment history), and the model had to compare dates and add up rows itself.

After the rework: the same 12 plus 3 new tools (`get_invoice_totals`, `list_invoice_audit_logs`, `list_available_credit_notes`), 15 in all.

## 5. Tool by tool: what each returns, what was left out

How to read an entry: **Total fields** is what the backend sends for one row. **Kept** is what the tool still returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it back to the field list in `invoice_metrics.py` (or `invoice_totals.py`). **Added** are the worked-out fields.

Shared definitions: *unpaid* is a balance above zero. *Past due* is unpaid and past the due date; the backend flips `status` to `over_due` only once a day at 00:15, so the due date is used, not the status. *Today* is the India date.

Worked-out fields used on invoices: `is_unpaid`, `is_past_due`, `days_overdue` (past due only), `days_to_due` (unpaid, not yet due), `aging_bucket` (Not yet due, 1-30, 31-60, 61-90, 90+ days), `paid_pct` (cash plus credit notes over the total), `payment_count`, `last_payment_on`, `payment_modes`, `days_to_pay` (invoice date to the last payment, settled invoices only). On the single invoice also `qty_ordered`, `qty_billed`, `has_short_billing`, `line_count`.

### 5.1 `get_invoice_summary`

**Endpoint:** `GET /orders/invoices/summary`

**Inputs:** `date_from`, `date_to` (the invoice date). Unchanged.

**Backend inputs not exposed:** `view` (received or issued: for the dealer and sub-dealer tabs, ignored for a partner).

**Total fields from the backend: 6** per row.

- **Kept (6):** `total`, `issue`, `paid`, `partial_paid`, `over_due`, `total_paid`
- **Removed (not added): 0.** Nothing.

- **Added after processing (4):** `unpaid`, `paid_pct`, `overdue_pct`, `status_share_pct`

**Result:** 6 kept + 4 added = **10 fields** per row, against 6 from the backend.

**Tool note:** `status_names` (what each status means, and that overdue is flagged once a day at 00:15) and `money` (a pointer to `get_invoice_totals`).

**Notes and open points:**
- The backend gives counts and `total_paid` only: no invoiced total, no amount outstanding, no amount overdue. Those come from `get_invoice_totals` (5.13).
- `over_due` is the backend's flag, set once a day at 00:15. An invoice past its due date stays in `issue` or `partial_paid` until then. `get_invoice_totals` counts by the due date (PB1).

### 5.2 `list_invoices`

**Endpoint:** `GET /orders/invoices/list`

**Inputs:** `status`, `search` (invoice number), `dealer_id`, `payment_mode`, **`unpaid_only` (new)**, **`past_due_only` (new)**, `date_from`, `date_to`, `sort_by`, `sort_dir`, `skip`, `limit`. 12 inputs (was 10). The tool asks for 25 rows when no limit is given (the backend's default is 10).

**Backend inputs not exposed:** `view`.

**Total fields from the backend: 34** per row.

- **Kept (23):** `invoice_id`, `invoice_number`, `order_id`, `order_number`, `dealer_name`, `dealer_code`, `requester_type`, `invoice_date`, `due_date`, `subtotal_amount`, `discount_amount`, `tax_amount`, `total_amount`, `paid_amount`, `credited_amount`, `settled_amount`, `balance_amount`, `status`, `status_label`, `is_overdue`, `payment_method`, `payment_terms`, `created_at`
- **Removed, not added (11):**
  - contact number: `dealer_mobile`
  - always empty for a partner (only filled in the dealer, sub-dealer and retailer portals): `seller_name`
  - always empty for a partner: `seller_code`, `seller_type`
  - empty in the list (the detail has it): `credit_summary`
  - internal tier code (always PARTNER here): `parent_type`
  - tax identity: `gst_number`
  - address block: `billing_address`
  - internal timestamp: `updated_at`
  - empty in the list (the lines come with get_invoice): `items`
  - replaced by payment_count, last_payment_on, payment_modes and days_to_pay: `payments`

- **Inside `payments`** (7 fields): kept (0) none; removed (7) `payment_id`, `amount_paid`, `payment_date`, `payment_mode`, `reference_number`, `remarks`, `created_at`

- **Added after processing (10):** `is_unpaid`, `is_past_due`, `days_overdue`, `days_to_due`, `aging_bucket`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`, `days_to_pay`

**Result:** 23 kept + 10 added = **33 fields** per row, against 34 from the backend.

**Tool note:** `page_totals` for this page only: invoices, total_amount, outstanding, past_due, past_due_amount, past_due_but_not_flagged_overdue, by_status. With `unpaid_only` or `past_due_only` the note also has `scan` (orders read and whether it was all).

**Notes and open points:**
- `unpaid_only` and `past_due_only` read every matching invoice (up to 2,000) and filter in the tool, because the backend has no such filter (PB4).
- `is_past_due` and `days_overdue` come from the due date. `is_overdue` and `status` are the backend's once-a-day flag (PB1).
- An invalid `dealer_id` is ignored by the backend, which then returns every invoice (PB3).
- The list has no `dealer_id` field, so a dealer's id has to come from the dealer tools (`list_dealers`) (PB12).

### 5.3 `get_invoice`

**Endpoint:** `GET /orders/invoices/{invoice_id}`

**Inputs:** `invoice_id` (required, from `list_invoices`). Unchanged.

**Total fields from the backend: 28** per row (26 on the detail allow-list, plus `credit_notes` and `seller_info`).

- **Kept (23):** `invoice_id`, `invoice_number`, `order_number`, `dealer_name`, `dealer_code`, `credit_summary`, `requester_type`, `invoice_date`, `due_date`, `payment_terms`, `subtotal_amount`, `discount_amount`, `tax_amount`, `total_amount`, `paid_amount`, `credited_amount`, `settled_amount`, `balance_amount`, `status`, `status_label`, `items`, `payments`, `credit_notes`
- **Removed, not added (5):**
  - contact number: `dealer_mobile`
  - tax identity: `gst_number`
  - address block: `billing_address`
  - internal tier code (always PARTNER here): `parent_type`
  - the partner's own details (the partner is the seller of every invoice): `seller_info`

- **Inside `items`** (12 fields): kept (10) `product_name`, `hsn_code`, `uom`, `ordered_qty`, `billedQty`, `unit_price`, `amount`, `line_total`, `gst_rate`, `gst_amount`; removed (2) `item_id`, `sku_id`

- **Inside `payments`** (7 fields): kept (5) `amount_paid`, `payment_date`, `payment_mode`, `reference_number`, `remarks`; removed (2) `payment_id`, `created_at`

- **Inside `credit_notes`** (4 fields): kept (3) `credit_note_number`, `amount`, `applied_at`; removed (1) `credit_note_id`

- **Inside `credit_summary`** (4 fields): kept (4) `overall_credit_limit`, `outstanding_amount`, `available_credit`, `utilization_pct`; removed none

- **Added after processing (14):** `is_unpaid`, `is_past_due`, `days_overdue`, `days_to_due`, `aging_bucket`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`, `days_to_pay`, `qty_ordered`, `qty_billed`, `has_short_billing`, `line_count`

**Result:** 23 kept + 14 added = **37 fields** per row, against 28 from the backend.

**Notes and open points:**
- The detail has no `order_id`, `is_overdue` or `payment_method` (the list and `get_invoice_by_order` do): the shapes differ (PB11).
- `seller_info` is the partner's own details and its keys vary; it is left out.
- `credit_summary` (limit, outstanding, available credit, utilisation) is kept: it answers "what credit does this dealer have left".

### 5.4 `get_invoice_by_order`

**Endpoint:** `GET /orders/invoices/by-order/{order_id}`

**Inputs:** `order_id` (required, from `list_orders`: the order id, not the order number). Unchanged.

**Total fields from the backend: 34** per row (the same row as the list, with the lines, payments and credit position filled in).

- **Kept (26):** `invoice_id`, `invoice_number`, `order_id`, `order_number`, `dealer_name`, `dealer_code`, `credit_summary`, `requester_type`, `invoice_date`, `due_date`, `subtotal_amount`, `discount_amount`, `tax_amount`, `total_amount`, `paid_amount`, `credited_amount`, `settled_amount`, `balance_amount`, `status`, `status_label`, `is_overdue`, `payment_method`, `payment_terms`, `created_at`, `items`, `payments`
- **Removed, not added (8):**
  - contact number: `dealer_mobile`
  - always empty for a partner (only filled in the dealer, sub-dealer and retailer portals): `seller_name`
  - always empty for a partner: `seller_code`, `seller_type`
  - internal tier code (always PARTNER here): `parent_type`
  - tax identity: `gst_number`
  - address block: `billing_address`
  - internal timestamp: `updated_at`

- **Inside `items`** (13 fields): kept (11) `product_name`, `category`, `hsn_code`, `uom`, `ordered_qty`, `billedQty`, `unit_price`, `amount`, `line_total`, `gst_rate`, `gst_amount`; removed (2) `item_id`, `sku_id`

- **Inside `payments`** (7 fields): kept (5) `amount_paid`, `payment_date`, `payment_mode`, `reference_number`, `remarks`; removed (2) `payment_id`, `created_at`

- **Inside `credit_summary`** (4 fields): kept (4) `overall_credit_limit`, `outstanding_amount`, `available_credit`, `utilization_pct`; removed none

- **Added after processing (14):** `is_unpaid`, `is_past_due`, `days_overdue`, `days_to_due`, `aging_bucket`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`, `days_to_pay`, `qty_ordered`, `qty_billed`, `has_short_billing`, `line_count`

**Result:** 26 kept + 14 added = **40 fields** per row, against 34 from the backend.

**Notes and open points:**
- This route returns the list shape, not the detail allow-list, so it carries `order_id` and `is_overdue` but no `credit_notes` list.
- An order with no invoice gives a "not found" error.

### 5.5 `get_invoice_analytics` (menu PRT009)

**Endpoint:** `GET /orders/invoices/analytics`

**Inputs:** `dealer_id`, `date_from`, `date_to`, **`top_dealers_limit` (new)**, **`risk_bucket` (new: 0, 15, 30 or 60)**, **`territory_name` (new)**, **`zone_name` (new)**. 7 inputs (was 3).

**Backend inputs not exposed:** `territory_id`, `zone_id`, `custom_zone_id`, `division_id`, `state_id` (the model has no way to know these ids).

**Total fields from the backend: 6 sections.**

- **Kept:** all six, with these fields: `summary` (`total_invoiced_value`, `paid_amount`, `pending_amount`, `overdue_amount`, `credited_amount`, `collection_rate`), `invoice_trend` (`month`, `invoiced_value`), `invoice_status` (`paid`, `pending`, `overdue`, `credited`, each with `amount` and `pct`), `outstanding_aging` (`bucket`, `outstanding_amount`), `dealer_outstanding` (`dealer_id`, `dealer_name`, `dealer_code`, `outstanding_amount`, `invoice_count`), `receivables_vs_payables` (`receivables`, `payables`, `receivables_pct`, `payables_pct`, `net_position`).
- **Removed, not added (3):**
  - the month label in `invoice_trend`: `label` (the month is kept)
  - tax identity and address detail in `dealer_outstanding`: `gst_number`, `billing_city`
- **Added after processing:** new sections `period`, `invoice_trend_summary` (months, total, average a month, best month, last month's change), `outstanding_aging_summary` (total outstanding, over 60 days) and `dealer_outstanding_totals`; inside sections `summary.outstanding_amount` (pending + overdue), `share_pct` on each aging bucket, and `rank` and `share_of_listed_pct` on each dealer.

**Tool note:** `definitions` (what pending, overdue, outstanding, credited, the collection rate and the aging mean).

**Notes and open points:**
- With no dates the summary covers the last 30 days. The trend (six months), aging, dealer outstanding and receivables are always as of today (PB10).
- `pending_amount` and `overdue_amount` follow the backend's once-a-day overdue flag, so an invoice just past its due date is still in pending (PB1). `get_invoice_totals` has the exact figures.
- `collection_rate` counts cash only; invoices settled by credit notes are in `credited_amount`.

### 5.6 `get_credit_note_summary`

**Endpoint:** `GET /credit-notes/summary`

**Inputs:** `view` (received or issued). Unchanged.

**Total fields from the backend: 2** per row.

- **Kept (2):** `total_count`, `total_value`
- **Removed (not added): 0.** Nothing.

- **Added after processing (5):** `by_status`, `active_count`, `active_value`, `available_count`, `available_value`

**Result:** 2 kept + 5 added = **7 fields** per row, against 2 from the backend.

**Tool note:** `scan` (how many notes were read and whether that was all).

**Notes and open points:**
- The backend's two numbers count every note, cancelled ones included, and give no split by status (PB5). The tool reads the notes (`GET /credit-notes/`) and adds the split.
- `available_*` means status Issued: credit the dealer has not yet spent on an invoice.

### 5.7 `list_credit_notes`

**Endpoint:** `GET /credit-notes/`

**Inputs:** `view`, `status`, **`search` (new)**, `skip`, `limit`. 5 inputs (was 4). 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 28** per row.

- **Kept (20):** `credit_note_id`, `credit_note_number`, `return_id`, `return_number`, `invoice_id`, `invoice_number`, `dealer_name`, `dealer_code`, `issuer_name`, `reason`, `subtotal_amount`, `tax_amount`, `total_amount`, `status`, `status_label`, `issued_at`, `applied_at`, `redeemed_invoice_number`, `remarks`, `items`
- **Removed, not added (8):**
  - internal id: `dealer_id`, `partner_id`
  - the partner's own code: `issuer_code`
  - internal tier code: `requester_type`
  - internal tier code (always PARTNER here): `parent_type`
  - internal id (a user id, not a name): `issued_by`
  - internal id (the invoice number is kept): `redeemed_invoice_id`
  - internal id (a user id): `redeemed_by`

- **Inside `items`** (10 fields): kept (6) `product_name`, `quantity`, `unit_price`, `gst_percentage`, `gst_amount`, `total_amount`; removed (4) `credit_note_item_id`, `sku_id`, `item_code`, `return_item_id`

- **Added after processing (4):** `is_available`, `days_since_issued`, `days_to_apply`, `item_count`

**Result:** 20 kept + 4 added = **24 fields** per row, against 28 from the backend.

**Tool note:** `page_totals` (credit_notes, total_value, available_value, by_status) for this page only.

**Notes and open points:**
- `search` matches the note number, dealer name, invoice number, return number or reason, by reading every note (PB5).
- `status` is Issued, Applied or Cancelled, but the label for Applied is "Approved" (`status_label`). Both are kept (PB7).

### 5.8 `get_credit_note`

**Endpoint:** `GET /credit-notes/{credit_note_id}`

**Inputs:** `credit_note_id` (required). Unchanged.

**Total fields from the backend: 28** per row.

- **Kept (20):** `credit_note_id`, `credit_note_number`, `return_id`, `return_number`, `invoice_id`, `invoice_number`, `dealer_name`, `dealer_code`, `issuer_name`, `reason`, `subtotal_amount`, `tax_amount`, `total_amount`, `status`, `status_label`, `issued_at`, `applied_at`, `redeemed_invoice_number`, `remarks`, `items`
- **Removed, not added (8):**
  - internal id: `dealer_id`, `partner_id`
  - the partner's own code: `issuer_code`
  - internal tier code: `requester_type`
  - internal tier code (always PARTNER here): `parent_type`
  - internal id (a user id, not a name): `issued_by`
  - internal id (the invoice number is kept): `redeemed_invoice_id`
  - internal id (a user id): `redeemed_by`

- **Inside `items`** (10 fields): kept (6) `product_name`, `quantity`, `unit_price`, `gst_percentage`, `gst_amount`, `total_amount`; removed (4) `credit_note_item_id`, `sku_id`, `item_code`, `return_item_id`

- **Added after processing (4):** `is_available`, `days_since_issued`, `days_to_apply`, `item_count`

**Result:** 20 kept + 4 added = **24 fields** per row, against 28 from the backend.

### 5.9 `get_credit_note_by_return`

**Endpoint:** `GET /credit-notes/by-return/{return_id}`

**Inputs:** `return_id` (required). Unchanged.

**Total fields from the backend: 28** per row.

- **Kept (20):** `credit_note_id`, `credit_note_number`, `return_id`, `return_number`, `invoice_id`, `invoice_number`, `dealer_name`, `dealer_code`, `issuer_name`, `reason`, `subtotal_amount`, `tax_amount`, `total_amount`, `status`, `status_label`, `issued_at`, `applied_at`, `redeemed_invoice_number`, `remarks`, `items`
- **Removed, not added (8):**
  - internal id: `dealer_id`, `partner_id`
  - the partner's own code: `issuer_code`
  - internal tier code: `requester_type`
  - internal tier code (always PARTNER here): `parent_type`
  - internal id (a user id, not a name): `issued_by`
  - internal id (the invoice number is kept): `redeemed_invoice_id`
  - internal id (a user id): `redeemed_by`

- **Inside `items`** (10 fields): kept (6) `product_name`, `quantity`, `unit_price`, `gst_percentage`, `gst_amount`, `total_amount`; removed (4) `credit_note_item_id`, `sku_id`, `item_code`, `return_item_id`

- **Added after processing (4):** `is_available`, `days_since_issued`, `days_to_apply`, `item_count`

**Result:** 20 kept + 4 added = **24 fields** per row, against 28 from the backend.

**Notes and open points:**
- No credit note for the return gives empty data, not an error.

### 5.10 `get_debit_note_summary`

**Endpoint:** `GET /debit-notes/summary`

**Inputs:** `view` (received or issued). Unchanged.

**Total fields from the backend: 2** per row.

- **Kept (2):** `total_count`, `total_value`
- **Removed (not added): 0.** Nothing.

- **Added after processing (4):** `by_status`, `unpaid_count`, `outstanding_value`, `paid_value`

**Result:** 2 kept + 4 added = **6 fields** per row, against 2 from the backend.

**Tool note:** `scan`.

**Notes and open points:**
- Same two numbers as the credit-note summary, over every debit note; the split by status (Issued, Partially Paid, Paid) and what is still owed are read from the notes (PB5).

### 5.11 `list_debit_notes`

**Endpoint:** `GET /debit-notes/`

**Inputs:** `view`, `status`, `invoice_id`, **`search` (new)**, **`unpaid_only` (new)**, `skip`, `limit`. 7 inputs (was 5). 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 27** per row (27 in the full row; the route sends only 17 of them when `invoice_id` is given).

- **Kept (18):** `debit_note_id`, `debit_note_number`, `invoice_id`, `invoice_number`, `dealer_name`, `dealer_code`, `issuer_name`, `reason`, `particulars`, `subtotal_amount`, `tax_amount`, `total_amount`, `paid_amount`, `balance_amount`, `status`, `status_label`, `issued_at`, `remarks`
- **Removed, not added (9):**
  - internal id: `dealer_id`, `partner_id`
  - the partner's own code: `issuer_code`
  - internal tier code: `requester_type`
  - internal tier code (always PARTNER here): `parent_type`
  - internal id (a user id, not a name): `issued_by`
  - internal timestamp: `created_at`
  - write hint (the screen's Record Payment button): `can_record_payment`
  - replaced by payment_count, last_payment_on, payment_modes and days_to_pay: `payments`

- **Inside `payments`** (7 fields): kept (0) none; removed (7) `payment_id`, `amount_paid`, `payment_date`, `payment_mode`, `reference_number`, `remarks`, `created_at`

- **Added after processing (7):** `is_unpaid`, `days_since_issued`, `days_outstanding`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`

**Result:** 18 kept + 7 added = **25 fields** per row, against 27 from the backend.

**Tool note:** `page_totals` (debit_notes, total_value, paid, outstanding, by_status) for this page only.

**Notes and open points:**
- With `invoice_id` the backend sends a narrower row (no payments, ids or timestamps); the figures that need them are then empty or worked out from what is there.
- `invoice_id` is the invoice's id, as the debit note's `invoice_id` field shows it.

### 5.12 `get_debit_note`

**Endpoint:** `GET /debit-notes/{debit_note_id}`

**Inputs:** `debit_note_id` (required). Unchanged.

**Total fields from the backend: 27** per row.

- **Kept (19):** `debit_note_id`, `debit_note_number`, `invoice_id`, `invoice_number`, `dealer_name`, `dealer_code`, `issuer_name`, `reason`, `particulars`, `subtotal_amount`, `tax_amount`, `total_amount`, `paid_amount`, `balance_amount`, `status`, `status_label`, `issued_at`, `remarks`, `payments`
- **Removed, not added (8):**
  - internal id: `dealer_id`, `partner_id`
  - the partner's own code: `issuer_code`
  - internal tier code: `requester_type`
  - internal tier code (always PARTNER here): `parent_type`
  - internal id (a user id, not a name): `issued_by`
  - internal timestamp: `created_at`
  - write hint (the screen's Record Payment button): `can_record_payment`

- **Inside `payments`** (7 fields): kept (5) `amount_paid`, `payment_date`, `payment_mode`, `reference_number`, `remarks`; removed (2) `payment_id`, `created_at`

- **Added after processing (7):** `is_unpaid`, `days_since_issued`, `days_outstanding`, `paid_pct`, `payment_count`, `last_payment_on`, `payment_modes`

**Result:** 19 kept + 7 added = **26 fields** per row, against 27 from the backend.

### 5.13 `get_invoice_totals` (new tool)

**Why it exists.** The invoice routes give counts or one page of rows, never a money total over a period, nothing grouped by dealer or month, and nothing counted by the due date. This tool reads every page of `GET /orders/invoices/list` (up to 2,000 invoices, and says when the cap is hit) and works the figures out. Helpers: `order_scan.py` (the page reader), `invoice_totals.py` (the arithmetic).

**Inputs (6, all optional):** `date_from`, `date_to` (the invoice date), `dealer_id`, `status`, `compare_from`, `compare_to` (an earlier period; give both or neither).

**Output sections (10):** `scope`, `invoices` (count, invoiced, average invoice value, tax, discount, paid in cash, settled by credit notes, collection rate), `unpaid` (count, outstanding), `past_due` (count, amount, how many the backend has not yet flagged overdue, oldest days overdue), `aging` (five buckets from the due date), `avg_days_to_pay`, `by_status`, `by_month`, `by_payment_mode`, `by_dealer` (top 10 by outstanding, plus the dealer owing most, with most past due, and longest overdue), and `compare` when asked.

**Rules.** Unpaid is a balance above zero. Past due is unpaid and past the due date. Collection rate is cash plus credit notes over the invoiced total. A change is empty, not 0, when the earlier period had nothing.

**Tool note:** `scan` (invoices read, matching, complete) and `earlier_scan`.

**Notes and open points:**
- Money is read from the rows, so it matches what `list_invoices` shows.
- Up to 20 requests per period. A partner with more than 2,000 invoices gets a partial answer with a warning (narrow the dates).

### 5.14 `list_invoice_audit_logs` (new tool)

**Endpoint:** `GET /orders/invoices/audit-logs`

**Inputs:** `entity_type` (INVOICE, CREDIT_NOTE or DEBIT_NOTE), `action` (CREATE, PAYMENT_RECORDED, APPLIED, CANCEL or UPDATE), `date_from`, `date_to`, `skip`, `limit`. 6 inputs. 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 11** per row.

- **Kept (10):** `log_id`, `entity_type_label`, `entity_id`, `action`, `action_label`, `description`, `amount`, `performed_by`, `performed_by_role`, `created_at`
- **Removed, not added (1):**
  - raw code (entity_type_label is kept): `entity_type`

- **Added after processing (3):** `document_number`, `created_on`, `days_ago`

**Result:** 10 kept + 3 added = **13 fields** per row, against 11 from the backend.

**Tool note:** `page_totals` (entries, by_action, by_document_type, by_person, payments_recorded, payments_recorded_amount) for this page only.

**Notes and open points:**
- It was a gap in the orders module's list (invoice `/audit-logs`). It covers invoices, credit notes and debit notes together.
- `performed_by` is a name; the deployed backend sends an object with an email and a picture link, so the tool keeps only the name (PB6, see also B32 of the orders module).
- It cannot be filtered by document, so one document's entries are found by date and action, then by `document_number` (PB6).

### 5.15 `list_available_credit_notes` (new tool)

**Endpoint:** `GET /orders/invoices/{invoice_id}/available-credit-notes`

**Inputs:** `invoice_id` (required, from `list_invoices`).

**Total fields from the backend: 6** per row.

- **Kept (6):** `credit_note_id`, `credit_note_number`, `total_amount`, `issued_at`, `reason`, `can_apply`
- **Removed (not added): 0.** Nothing.

- **Added after processing (1):** `days_since_issued`

**Result:** 6 kept + 1 added = **7 fields** per row, against 6 from the backend.

**Tool note:** `totals` (notes, usable_notes, usable_value).

**Notes and open points:**
- It feeds the Record Payment dialog. A note is spent whole, so `can_apply` is false when it is worth more than the invoice's balance.
- The backend requires an approver role and the invoice to be the caller's own.

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `get_invoice_summary` | 2 | 6 | 6 | 0 | 4 | 10 |
| 5.2 | `list_invoices` | 12 (was 10) | 34 | 23 | 11 | 10 | 33 |
| 5.3 | `get_invoice` | 1 | 28 | 23 | 5 | 14 | 37 |
| 5.4 | `get_invoice_by_order` | 1 | 34 | 26 | 8 | 14 | 40 |
| 5.5 | `get_invoice_analytics` | 7 (was 3) | 6 sections | 6 | 3 inner fields | 4 sections + 4 inner | 10 sections |
| 5.6 | `get_credit_note_summary` | 1 | 2 | 2 | 0 | 5 | 7 |
| 5.7 | `list_credit_notes` | 5 (was 4) | 28 | 20 | 8 | 4 | 24 |
| 5.8 | `get_credit_note` | 1 | 28 | same as 5.7 | | | |
| 5.9 | `get_credit_note_by_return` | 1 | 28 | same as 5.7 | | | |
| 5.10 | `get_debit_note_summary` | 1 | 2 | 2 | 0 | 4 | 6 |
| 5.11 | `list_debit_notes` | 7 (was 5) | 27 | 18 | 9 | 7 | 25 |
| 5.12 | `get_debit_note` | 1 | 27 | 19 | 8 | 7 | 26 |
| 5.13 | `get_invoice_totals` (new) | 6 | built from the list rows | | | | 10 sections |
| 5.14 | `list_invoice_audit_logs` (new) | 6 | 11 | 10 | 1 | 3 | 13 |
| 5.15 | `list_available_credit_notes` (new) | 1 | 6 | 6 | 0 | 1 | 7 |

## 7. Questions

52 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_invoice_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A Counts, B Finding invoices, C One invoice, D Money, E Credit notes, F Debit notes, G Audit. Not covered: writes, file exports, and guard rails (another partner's invoice, an unknown id), which are checked in the tool tests.

**Result: 52 questions. 48 valid, 4 partial, 0 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many invoices do I have? | VALID | get_invoice_summary | 8 |
| A2 | How many invoices are paid, partially paid, issued, overdue? | VALID | get_invoice_summary | counts by status |
| A3 | How many invoices are still unpaid? | VALID | get_invoice_summary | 6 |
| A4 | What share of my invoices are paid? | VALID | get_invoice_summary | 25.0% |
| A5 | How many invoices were raised in November? | VALID | get_invoice_summary | 4 |
| A6 | How many invoices are overdue right now, counted by the due date? | VALID | get_invoice_totals, get_invoice_summary | 4 by due date; the backend's flag says 3 (it flags once a day) |
| B1 | Show invoices for dealer Kisan Mart. | VALID | list_invoices | ['00003', '00006', '00008'] |
| B2 | Show my overdue invoices. | VALID | list_invoices | ['00002', '00003', '00006', '00008'], including one the backend has not yet flagged |
| B3 | Show unpaid invoices. | VALID | list_invoices | ['00002', '00003', '00004', '00005', '00006', '00008'] |
| B4 | Show invoices paid by cheque. | VALID | list_invoices | ['00006', '00007'] |
| B5 | Show invoices raised in November. | VALID | list_invoices | ['00001', '00002', '00004', '00005'] |
| B6 | Find invoice INV-2026-00004. | VALID | list_invoices | found by number |
| B7 | Which invoice belongs to order SO-2026-00004? | VALID | get_invoice_by_order | INV-2026-00004 |
| B8 | Which unpaid invoices are the biggest? | VALID | list_invoices | ['00003', '00004', '00002'] |
| B9 | Which unpaid invoices are due in the next 10 days? | PARTIAL | list_invoices | right, but there is no due-date filter: the model reads days_to_due on every unpaid invoice (one page of at most 100) |
| C1 | What is on invoice INV-2026-00006? | VALID | get_invoice | amounts, lines, status |
| C2 | How much has been paid on invoice INV-2026-00006 and what is left? | VALID | get_invoice | 1000 paid, 1500 credited, 1500 left (62.5% settled) |
| C3 | How was invoice INV-2026-00007 paid? | VALID | get_invoice | cheque and cash, with the amounts and dates |
| C4 | How late is invoice INV-2026-00003? | VALID | get_invoice | 46 days, 31-60 days |
| C5 | Was a credit note used on invoice INV-2026-00006? | VALID | get_invoice | CN-2026-00002, 1500 |
| C6 | Was invoice INV-2026-00002 billed for fewer units than ordered? | VALID | get_invoice | 10 ordered, 8 billed |
| C7 | What credit limit and available credit does the dealer on invoice INV-2026-00004 have? | VALID | get_invoice | limit 50000.0, available 41000.0 |
| D1 | How much is outstanding in total? | VALID | get_invoice_totals | 13000.0 |
| D2 | How much is overdue? | VALID | get_invoice_totals | 9200.0 by due date (the backend's flag alone would say 7700.0) |
| D3 | How much did I invoice in November? | VALID | get_invoice_totals | 6800.0 |
| D4 | How much has been collected in cash? | VALID | get_invoice_totals | 5000.0 |
| D5 | What is my collection rate? | VALID | get_invoice_totals | 33.3% (cash and credit notes together; the analytics' own rate counts cash only) |
| D6 | How old is what is outstanding? | VALID | get_invoice_totals | {'Not yet due': 3800.0, '1-30 days': 2700.0, '31-60 days': 5000.0, '61-90 days': 1500.0, '90+ days': 0.0} |
| D7 | Which dealer owes me the most? | VALID | get_invoice_totals, get_invoice_analytics | Kisan Mart owes 7700.0 |
| D8 | How long do dealers take to pay? | VALID | get_invoice_totals | 18.5 days over 2 paid invoices |
| D9 | How does invoicing this November compare with October? | VALID | get_invoice_totals | 9.7% on value |
| D10 | What are my invoiced amounts by month? | VALID | get_invoice_totals | {'2026-09': 6500.0, '2026-10': 6200.0, '2026-11': 6800.0} |
| D11 | How much tax and discount are on my invoices? | VALID | get_invoice_totals | tax 928.59, discount 0.0 |
| D12 | What are my receivables against payables? | VALID | get_invoice_analytics | net 14000.0 |
| D13 | Which payment modes do dealers use? | VALID | get_invoice_totals | {'NEFT': 1, 'UPI': 1, 'Cheque': 2, 'Cash': 1} |
| D14 | How much is outstanding according to the analytics, and how does it compare with the overdue figure? | PARTIAL | get_invoice_analytics, get_invoice_totals | analytics says overdue 6700.0, the due-date figure is 9200.0: the two differ until the nightly flag runs, so use get_invoice_totals for exact overdue |
| E1 | How many credit notes are there? | VALID | get_credit_note_summary | 4 in all, 3 not cancelled |
| E2 | How much unspent credit is there? | VALID | get_credit_note_summary | 800.0 in 2 notes |
| E3 | Show credit notes for dealer Kisan Mart. | VALID | list_credit_notes | ['CN-2026-00002', 'CN-2026-00004'] |
| E4 | Which credit note was raised for return RET-2026-002? | VALID | get_credit_note_by_return | CN-2026-00002 |
| E5 | Which credit notes are still unspent? | VALID | list_credit_notes | ['CN-2026-00001', 'CN-2026-00004'] |
| E6 | Can a credit note be used to pay invoice INV-2026-00006? | VALID | list_available_credit_notes | 1 of 2 can be applied, worth 500.0 |
| E7 | What is on credit note CN-2026-00002? | VALID | get_credit_note | amount, invoice spent on, reason |
| E8 | How long do credit notes take to be applied, on average? | PARTIAL | list_credit_notes | each applied note has days_to_apply (2 here); the average over all notes is arithmetic the model does itself, there is no ready figure |
| F1 | How many debit notes are there? | VALID | get_debit_note_summary | 3, by status {'Issued': {'count': 1, 'value': 600.0}, 'Partially Paid': {'count': 1, 'value': 1000.0}, 'Paid': {'count': 1, 'value': 300.0}} |
| F2 | How much is owed on debit notes? | VALID | get_debit_note_summary | 1200.0 |
| F3 | Show the debit notes on invoice INV-2026-00002. | VALID | list_debit_notes | DN-2026-00001 |
| F4 | Which debit notes are unpaid? | VALID | list_debit_notes | ['DN-2026-00001', 'DN-2026-00002'] |
| F5 | What is on debit note DN-2026-00002, and has it been paid? | VALID | get_debit_note | partly paid: 400 of 1000 |
| G1 | Who recorded the payment on invoice INV-2026-00002? | VALID | list_invoice_audit_logs | Asha Rao, 500, no email in the answer |
| G2 | What changed on invoices, credit notes and debit notes in November? | VALID | list_invoice_audit_logs | 4 entries (the backend filters this one) |
| G3 | How many payments were recorded and for how much? | PARTIAL | list_invoice_audit_logs | right for the entries on one page; the log has no totals and no month filter on the amount, so a long history needs paging |

Not asked in the check, because they are writes or files: record a payment, issue or cancel a credit note, issue a debit note, download an invoice PDF, export invoices. These are out of scope for now.

## 8. Backend fixes found

Found by reading the routers and repositories. None is checked against the live backend yet (status "Open" means a problem in the code, "To verify" means the live system may differ). Impact: High wrong or missing answers, or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| PB1 | overdue flag | `status` becomes `over_due` only once a day (cron at 00:15), so invoices past their due date are counted as issued or partly paid until then. The summary, the list flag and the analytics' overdue amount are all low in between | High | Open |
| PB2 | `GET /summary` | No money: only counts and `total_paid`. No invoiced total, outstanding or overdue amount | Medium | Open |
| PB3 | `GET /list`, `invoice_repository.list` | An invalid `dealer_id` is swallowed (`try ... except: pass`) and the filter dropped, so every invoice comes back | High | Open |
| PB4 | `GET /list` | No filter for unpaid, past due, due date, or a minimum balance | Medium | Open |
| PB5 | credit and debit summaries | Two numbers over every note, cancelled included, and no split by status | Medium | Open |
| PB6 | `GET /audit-logs` | No filter by document; and `performed_by` is an object on the deployed backend but a name in the repo code (as for the orders audit log, B32) | Medium | To verify |
| PB7 | credit notes | A note's `status` is Applied but its `status_label` is "Approved"; for debit notes `status_label` changes with who is looking ("Pending Payment") | Low | Open |
| PB8 | list rows | `dealer_mobile`, `gst_number`, `billing_address` and the full payment history are sent on every row; `seller_*` and `credit_summary` are empty for a partner | Low | Open |
| PB9 | credit and debit lists | Limit up to 500 and default 20 here, up to 100 and default 10 for invoices | Low | Open |
| PB10 | `GET /analytics` | The summary period defaults to 30 days but the trend, aging, dealer outstanding and receivables ignore the dates; the response does not say which dates it covers; `collection_rate` leaves out credit notes | Medium | Open |
| PB11 | `GET /{invoice_id}` | The detail has no `order_id`, `is_overdue` or `payment_method`, which the list and `by-order` have | Low | Open |
| PB12 | `GET /list` | The rows have no `dealer_id`, so a dealer's invoices can only be found if the caller already knows the id from another route | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| PB1 flag overdue at read time, or compute it in the query | `is_past_due` and the past-due totals use the due date | none |
| PB2, PB4 money summary and filters | `get_invoice_totals`, and the `unpaid_only` and `past_due_only` filters, read every page | up to 20 requests |
| PB5 summaries by status | the two summary tools read every note | 1 to 20 extra requests |

## 9. Checklist

- [x] Endpoints collected and sorted (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tools added (5.13 to 5.15)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] `ai-layer/tools/partner/TOOLS.md` updated
- [ ] Not done: nothing is committed; writes and file exports are out of scope
