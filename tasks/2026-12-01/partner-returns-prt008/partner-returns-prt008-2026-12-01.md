# Partner purchase returns (PRT008): module file (2026-12-01)

Menu module PRT008 "Purchase Return". Backend: `returns_service` (`router.py`, `audit_log_router.py`, mounted at `/api/v1/returns`); the credit note a return can have lives in `credit_note_service` (PRT004). Tools: `ai-layer/tools/partner/returns/tools.py`; helpers `return_metrics.py`, `return_totals.py`; tests `ai-layer/tests/tools/partner/test_partner_returns.py` and `test_partner_return_questions.py`, with the fixture `partner_returns_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Make every read question a partner can ask about the purchase returns their dealers raise answerable from the tools, with the figures already worked out, and write down every field the tools leave out so it can be added back if it is really needed.

**In scope:** the read routes of the returns service that the partner can use.
**Out of scope for now:** writes (create, update, approve, reject, complete, resubmit, evidence upload and delete), the file exports (PDF, CSV, Excel), the pickers that only feed the create-return form (`/warehouses`, `/products`, `/orders`, `/orders/{order_id}`), the influencer routes (a farmer and influencer flow, not partners), and the two coverage routes that take an id from the caller.

## 2. Base endpoint

All through the gateway, with `Authorization: Bearer <token>`:

| For | Base |
|---|---|
| Returns and their audit trail | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/returns` |

## 3. All backend endpoints, sorted by use

The partner pages are `dms_ui/src/portals/partner/pages/return/ReturnManagementPage.jsx` and `ReturnRequestsPanel.jsx`. They call only the list route (`fetchReturnsList`) and the export; the approve, reject and complete actions go through the shared return API client, and the detail, audit and coverage routes are not called by these two pages. So the list comes first, then the rest in the order of the route descriptions.

| # | Method | Path | What it is | Status |
|---|---|---|---|---|
| 1 | GET | `/list-returns` | List: the requester sees their own, the approver sees all raised against them | Tool `list_returns` |
| 2 | GET | `/get-return/{return_id}` | One return with items and status history | Tool `get_return` |
| 3 | GET | `/audit-logs` | The audit tab across all returns | Tool `list_return_audit_logs` |
| 4 | GET | `/{return_id}/audit-logs` | One return's audit trail | Tool `get_return_audit_trail` |
| 5 | GET | `/partner/{partner_id}/category-coverage` | Category return rate | Tool `get_my_returns_category_coverage` (with the partner's own id) |
| 6 | GET | `/dealer/{dealer_id}/category-coverage` | the same for a dealer | Skipped (caller-supplied id, no ownership check, PR4) |
| 7 | GET | `/export`, `/{return_id}/export`, `/audit-logs/export` | Export buttons | Skipped (files) |
| 8 | GET | `/warehouses`, `/products`, `/orders`, `/orders/{order_id}` | Create-return form pickers | Skipped (feed a write; `/products` takes any warehouse with no ownership check) |
| 9 | GET | `/influencer/{farmer_id}/orders`, `/orders/{order_id}`, `/list-returns`, `/get-return/{return_id}` | Influencer flow | Skipped (not a partner flow) |
| 10 | POST, PUT, DELETE | `/create-return`, `/evidence`, `/{return_id}/attachments`, `/update-return/{id}`, `/resubmit-return/{id}`, `/approve-return/{id}`, `/complete-return/{id}`, `/reject-return/{id}` and the influencer variants | Writes | Skipped (writes) |

## 4. Tools before the rework (5)

`list_returns`, `get_return`, `get_return_audit_trail`, `list_return_audit_logs`, `get_my_returns_category_coverage`. None had a field list or any worked-out figure: a list row was 38 fields with the whole status history and every attachment (and its storage link), so a page of 100 returns was large and the model had to work out waiting times and totals itself. `list_returns` exposed 7 of the route's 10 inputs and no way to sort.

After the rework: the same 5 plus 1 new tool (`get_return_totals`), 6 in all.

## 5. Tool by tool: what each returns, what was left out

How to read an entry: **Total fields** is what the backend sends for one row. **Kept** is what the tool still returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it back to the field list in `return_metrics.py` (or `return_totals.py`). **Added** are the worked-out fields.

Shared definitions: *waiting* is status SUBMITTED. *Open* is DRAFT, SUBMITTED or APPROVED. *Counted* in totals is SUBMITTED, APPROVED or COMPLETED. *Today* is the India date.

Worked-out fields on a return: `is_open`, `is_waiting_for_decision`, `days_since_raised` (since it was submitted), `days_waiting` (waiting returns only), `decision` (APPROVED or REJECTED) and `decided_on`, `days_to_decision`, `item_count`, `attachment_count`, `has_evidence`. On the single return also `submitted_on`, `current_status_since`, `days_in_current_status`, `highest_damage_severity` (LOW to CRITICAL), `damage_types`, `batch_count`, `has_credit_note`.

### 5.1 `list_returns`

**Endpoint:** `GET /returns/list-returns`

**Inputs:** `search` (return number), `status`, `return_reason`, **`return_mode` (new)**, **`requester_type` (new)**, **`dealer` (new)**, **`product` (new)**, **`min_days_waiting` (new)**, `date_from`, `date_to`, **`sort_by` (new)**, **`sort_dir` (new)**, `skip`, `limit`. 14 inputs (was 7). The tool asks for 25 rows when no limit is given (the backend's default is 10).

**Backend inputs not exposed:** none: every backend input is exposed (`search`, `status`, `return_reason`, `requester_type`, `sort_by`, `sort_dir`, `date_from`, `date_to`, `skip`, `limit`).

**Total fields from the backend: 38** per row.

- **Kept (21):** `return_id`, `return_number`, `return_reason`, `return_mode`, `status`, `dealer_name`, `dealer_code`, `dealer_type`, `order_id`, `invoice_id`, `total_quantity`, `total_amount`, `remarks`, `rejection_reason`, `approved_by_name`, `approved_on`, `created_by_name`, `created_on`, `total_products`, `requester_type`, `items`
- **Removed, not added (17):**
  - always PURCHASE_RETURN for a partner: `return_type`
  - internal id (the dealer's): `from_entity_id`
  - internal id (the partner's): `to_entity_id`
  - address detail: `dealer_location`
  - the partner itself: `partner_name`, `partner_code`
  - internal warehouse code (the names are in the audit trail): `from_warehouse_id`, `to_warehouse_id`
  - internal link, usually empty: `indent_id`, `delivery_id`, `grn_id`, `purchase_order_id`
  - internal user id (the name is kept): `approved_by`, `created_by`
  - internal tier code (always PARTNER here): `parent_type`
  - replaced by decision, decided_on, days_to_decision and days_waiting: `status_history`
  - replaced by attachment_count and has_evidence: `attachments`

- **Inside `items`** (14 fields): kept (9) `product_name`, `category_name`, `batch_number`, `expiry_date`, `quantity`, `unit_price`, `total_amount`, `damage_type`, `damage_severity`; removed (5) `return_item_id`, `sku_id`, `item_code`, `pack_size`, `remarks`

- **Inside `status_history`** (5 fields): kept (0) none; removed (5) `status`, `remarks`, `changed_by`, `changed_by_name`, `changed_on`

- **Inside `attachments`** (6 fields): kept (0) none; removed (6) `attachment_id`, `file_name`, `url`, `uploaded_by`, `uploaded_by_name`, `uploaded_on`

- **Added after processing (10):** `is_open`, `is_waiting_for_decision`, `days_since_raised`, `days_waiting`, `decision`, `decided_on`, `days_to_decision`, `item_count`, `attachment_count`, `has_evidence`

**Result:** 21 kept + 10 added = **31 fields** per row, against 38 from the backend.

**Tool note:** `page_totals` for this page only: returns, units, value, waiting_for_decision, waiting_value, oldest_waiting_days, by_status, by_reason. With `return_mode`, `dealer`, `product` or `min_days_waiting` the note also has `scan` (returns read and whether it was all).

**Notes and open points:**
- `return_mode`, `dealer`, `product` and `min_days_waiting` read every matching return (up to 2,000) and filter in the tool, because the backend has none of them (PR5).
- **Dates:** `date_to` is made inclusive by sending the day after, because the backend reads it as midnight and leaves out a return raised on that day (PR2).
- The partner sees DRAFT returns as well; a draft is not yet a return the dealer has sent. They are in the list (status DRAFT, `is_open` true) and are not counted by `get_return_totals` (PR1).
- The row has the order's id but not its number (PR8).
- `days_waiting` is counted from the SUBMITTED entry of the status history (the day the dealer sent it), or the created date when there is no history.

### 5.2 `get_return`

**Endpoint:** `GET /returns/get-return/{return_id}`

**Inputs:** `return_id` (required, from `list_returns`). Unchanged.

**Total fields from the backend: 39** per row (the 38 of the list row plus `credit_note`, which is set only for a CREDIT_NOTE return that has one).

- **Kept (24):** `return_id`, `return_number`, `return_reason`, `return_mode`, `status`, `dealer_name`, `dealer_code`, `dealer_type`, `order_id`, `invoice_id`, `total_quantity`, `total_amount`, `remarks`, `rejection_reason`, `approved_by_name`, `approved_on`, `created_by_name`, `created_on`, `total_products`, `requester_type`, `items`, `status_history`, `attachments`, `credit_note`
- **Removed, not added (15):**
  - always PURCHASE_RETURN for a partner: `return_type`
  - internal id (the dealer's): `from_entity_id`
  - internal id (the partner's): `to_entity_id`
  - address detail: `dealer_location`
  - the partner itself: `partner_name`, `partner_code`
  - internal warehouse code (the names are in the audit trail): `from_warehouse_id`, `to_warehouse_id`
  - internal link, usually empty: `indent_id`, `delivery_id`, `grn_id`, `purchase_order_id`
  - internal user id (the name is kept): `approved_by`, `created_by`
  - internal tier code (always PARTNER here): `parent_type`

- **Inside `items`** (14 fields): kept (12) `product_name`, `item_code`, `category_name`, `pack_size`, `batch_number`, `expiry_date`, `quantity`, `unit_price`, `total_amount`, `damage_type`, `damage_severity`, `remarks`; removed (2) `return_item_id`, `sku_id`

- **Inside `status_history`** (5 fields): kept (4) `status`, `remarks`, `changed_by_name`, `changed_on`; removed (1) `changed_by`

- **Inside `attachments`** (6 fields): kept (3) `file_name`, `uploaded_by_name`, `uploaded_on`; removed (3) `attachment_id`, `url`, `uploaded_by`

- **Inside `credit_note`** (5 fields): kept (4) `credit_note_number`, `total_amount`, `status`, `status_label`; removed (1) `credit_note_id`

- **Added after processing (17):** `is_open`, `is_waiting_for_decision`, `days_since_raised`, `days_waiting`, `decision`, `decided_on`, `days_to_decision`, `item_count`, `attachment_count`, `has_evidence`, `submitted_on`, `current_status_since`, `days_in_current_status`, `highest_damage_severity`, `damage_types`, `batch_count`, `has_credit_note`

**Result:** 24 kept + 17 added = **41 fields** per row, against 39 from the backend.

**Notes and open points:**
- The evidence file's `url` is left out: it is a storage link that can carry a signed key (PR10). The file names are kept.
- `credit_note` is the link to PRT004: its number can be used with `get_credit_note_by_return` for the full note.
- The completion date is in the status history (`COMPLETED` entry); there is no typed `completed_on` (PR9).

### 5.3 `get_return_audit_trail`

**Endpoint:** `GET /returns/{return_id}/audit-logs`

**Inputs:** `return_id` (required UUID), `entity_type`, `skip`, `limit`. Unchanged inputs; 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 14** per row.

- **Kept (12):** `action_type`, `from_status`, `to_status`, `product_name`, `batch_number`, `quantity`, `from_warehouse_name`, `to_warehouse_name`, `remarks`, `performed_by_name`, `entity_type`, `created_at`
- **Removed, not added (2):**
  - internal id: `audit_id`
  - internal id (the org's): `entity_id`

- **Added after processing (3):** `action_label`, `created_on`, `days_ago`

**Result:** 12 kept + 3 added = **15 fields** per row, against 14 from the backend.

**Tool note:** `page_totals` (entries, returns_touched, by_action, by_person, by_tier, units_deducted, units_received).

**Notes and open points:**
- The row is oldest first. A bad return id (not a UUID) is a clear error.
- `performed_by_name` is a name; if the deployed backend sends an object with an email and a picture link, only the name is kept (the orders and invoices audit routes do this, B32 and PB6).
- The completion of a return is logged in the common audit log, not in this trail, so a COMPLETED return has no COMPLETED entry here (PR12).

### 5.4 `list_return_audit_logs`

**Endpoint:** `GET /returns/audit-logs`

**Inputs:** `entity_type`, **`action` (new)**, **`return_number` (new)**, **`date_from` (new)**, **`date_to` (new)**, `skip`, `limit`. 7 inputs (was 3). 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 16** per row.

- **Kept (14):** `return_id`, `return_number`, `action_type`, `from_status`, `to_status`, `product_name`, `batch_number`, `quantity`, `from_warehouse_name`, `to_warehouse_name`, `remarks`, `performed_by_name`, `entity_type`, `created_at`
- **Removed, not added (2):**
  - internal id: `audit_id`
  - internal id (the org's): `entity_id`

- **Added after processing (3):** `action_label`, `created_on`, `days_ago`

**Result:** 14 kept + 3 added = **17 fields** per row, against 16 from the backend.

**Tool note:** `page_totals` for this page only (entries, returns_touched, by_action, by_person, by_tier, units_deducted, units_received); with a filter the note also has `scan`.

**Notes and open points:**
- `action`, `return_number`, `date_from` and `date_to` read every entry and filter in the tool, because the backend has none of them (PR7). `date_to` includes the whole last day.
- `return_id` is kept so an entry can be followed up with `get_return`.

### 5.5 `get_my_returns_category_coverage`

**Endpoint:** `GET /returns/partner/{org_id}/category-coverage` (the partner's own id comes from the login, not from the model)

**Inputs:** none. Unchanged.

**Total fields from the backend: 6** per category.

- **Kept (6):** `category`, `returned_qty`, `sold_qty`, `returns_amount`, `sales_amount`, `coverage_pct`
- **Removed, not added: 0.** Nothing.
- **Added after processing (3):** `rank`, `return_value_pct` (returns amount over sales amount), `share_of_returned_qty_pct` (the category's share of all units returned). A category the backend returns as null is named `Uncategorised`.

**Result:** 6 kept + 3 added = **9 fields** per category, against 6 from the backend.

**Tool note:** `totals` (categories, returned_qty, sold_qty, overall_return_rate_pct, overall_value_rate_pct, highest_category, and `basis`).

**Notes and open points:**
- The figures are all-time and count **every** return the dealers ever raised, including drafts, rejected and cancelled ones; sales include cancelled orders (PR3). It is not the rate of returns that went through; `get_return_totals` counts those, by period, dealer and product.
- The other two coverage routes (`/partner/{partner_id}/...` and `/dealer/{dealer_id}/...`) take an id the caller supplies, with no ownership check, so they are not exposed (PR4).

### 5.6 `get_return_totals` (new tool)

**Why it exists.** The return routes give one page of returns or per-category rates, and nothing else: no count by status, no value, no waiting figure, no grouping by dealer, product or order, and no way to compare periods. This tool reads every page of `GET /returns/list-returns` (up to 2,000 returns, and says when the cap is hit) and works the figures out. Helpers: `order_scan.py` (the page reader), `return_totals.py` (the arithmetic), `return_metrics.py` (the flags).

**Inputs (9, all optional):** `date_from`, `date_to` (the day each return was raised; `date_to` is included), `dealer` (part of the name or code), `return_reason`, `status`, `product` (also gives that product's units and value wherever it ranks), `compare_from`, `compare_to` (an earlier period; give both or neither).

**Output sections (17):** `scope`, `returns` (count, units, value, average value, how many have evidence and the rate), `not_counted` (drafts, rejected, cancelled), `waiting_for_decision` (count, value, oldest days), `decisions` (approved, rejected, approval rate, average days to decide, approved but not completed with their value), `by_status`, `by_reason`, `by_mode`, `by_month`, `by_damage_severity_units`, `by_dealer` (top 10 by value, plus the dealer with most returns, most value, most waiting and most rejected), `by_product` (top 15 by units, plus the product asked for), `by_category`, `by_order` (the orders with most returns, each with its order number, the orders with a return, and the returns with no order) and `compare` when asked.

**Rules.** Only SUBMITTED, APPROVED and COMPLETED returns are counted. A draft is not yet a return, and a rejected or cancelled one never went through; they are in `not_counted` and `by_status`. The approval rate is approved (approved or completed) over approved plus rejected. A change is empty, not 0, when the earlier period had nothing.

**Orders.** The return row has only the order's id, so the tool looks up the order number of the five orders with most returns (up to 5 extra requests; a failed lookup leaves the number empty). With no filters it also reads the number of all the partner's orders and gives the share that had a return (`return_rate_pct`). With any filter it leaves that out, because the rate would compare different things.

**Tool note:** `scan` (returns read, matching, complete) and `earlier_scan`.

**Notes and open points:**
- This is the answer to the orders and invoices modules' open questions G3 and G4: which order has the most returns, which product is returned most, and what share of orders had a return.
- Up to 20 requests per period, plus up to 6 for the orders. A partner with more than 2,000 returns gets a partial answer with a warning (narrow the dates).

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `list_returns` | 14 (was 7) | 38 | 21 | 17 | 10 | 31 |
| 5.2 | `get_return` | 1 | 39 | 24 | 15 | 17 | 41 |
| 5.3 | `get_return_audit_trail` | 3 | 14 | 12 | 2 | 3 | 15 |
| 5.4 | `list_return_audit_logs` | 7 (was 3) | 16 | 14 | 2 | 3 | 17 |
| 5.5 | `get_my_returns_category_coverage` | 0 | 6 | 6 | 0 | 3 | 9 |
| 5.6 | `get_return_totals` (new) | 9 | built from the list rows | | | | 17 sections |

## 7. Questions

56 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_return_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A counts and status 9, B finding returns 12, C one return 8, D money and totals 9, E dealers, products, orders 10, F audit 5, G not answerable 3. Not covered: writes, file exports, and guard rails (another partner's return, an unknown id), which are checked in the tool tests.

**Result: 56 questions. 52 valid, 1 partial, 3 gap, 0 wrong.**

**The open questions from the other modules.** Orders G3 ("how many orders had returns, and what is the return rate") and G4 ("which order or product has the most returns") are now answered by `get_return_totals`: E8 (the order with most returns, with its number), E9 (the share of orders that had a return) and E4 (the product returned most). The return rate by category is E7, with the caveat in PR3.

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many returns have my dealers raised? | VALID | get_return_totals | 7 that went through; {'DRAFT': 1, 'REJECTED': 1, 'CANCELLED': 1} not counted |
| A2 | How many returns are waiting for my approval? | VALID | get_return_totals | 3 |
| A3 | How many returns have I approved and how many rejected? | VALID | get_return_totals | approved 4, rejected 1 |
| A4 | How many approved returns are not yet completed? | VALID | get_return_totals | 2, worth 4600.0 |
| A5 | How many returns are in each status? | VALID | get_return_totals | {'DRAFT': 1, 'SUBMITTED': 3, 'APPROVED': 2, 'REJECTED': 1, 'COMPLETED': 2, 'CANCELLED': 1} |
| A6 | What is my approval rate? | VALID | get_return_totals | 80.0% of the decided returns |
| A7 | How many returns were raised in November? | VALID | get_return_totals | 6 (drafts, rejected and cancelled ones are not counted) |
| A8 | How many returns came in during the last 7 days? | VALID | list_returns | ['005', '006', '009'] |
| A9 | How many returns are drafts, rejected or cancelled? | VALID | get_return_totals | {'DRAFT': 1, 'REJECTED': 1, 'CANCELLED': 1} |
| B1 | Show the returns waiting for my approval. | VALID | list_returns | ['003', '005', '010'] |
| B2 | Which return has been waiting the longest? | VALID | list_returns | RET-2026-010, 26 days |
| B3 | Which returns have been waiting more than 10 days? | VALID | list_returns | ['003', '010'] |
| B4 | Show the damaged returns. | VALID | list_returns | ['002', '003', '006', '007', '009'] |
| B5 | Show the expired returns. | VALID | list_returns | ['001', '005', '008'] |
| B6 | Show the returns from dealer Sunrise Traders. | VALID | list_returns | ['002', '005', '009'] |
| B7 | Which returns contain Zinc? | VALID | list_returns | ['003', '005', '008', '010'] |
| B8 | Which returns asked for a replacement? | VALID | list_returns | ['002', '006', '010'] |
| B9 | Find return RET-2026-005. | VALID | list_returns | found by number |
| B10 | Which are my biggest returns by value? | VALID | list_returns | ['007', '001', '003'] |
| B11 | Show the rejected returns and why. | VALID | list_returns | RET-2026-004: Not eligible |
| B12 | Show the returns raised in November. | VALID | list_returns | 8 returns, including the ones raised on 30 November |
| C1 | What is in return RET-2026-005? | VALID | get_return | two lines, 1700, expired |
| C2 | Why was return RET-2026-004 rejected? | VALID | get_return | Not eligible |
| C3 | Who approved return RET-2026-001 and when? | VALID | get_return | Asha Rao on 2026-11-04 |
| C4 | How long did it take to decide return RET-2026-009? | VALID | get_return | 2 days |
| C5 | Is there a credit note for return RET-2026-001? | VALID | get_return | CN-2026-00011, Approved |
| C6 | Does return RET-2026-002 have photo evidence? | VALID | get_return | 2 files, no link shown |
| C7 | How bad is the damage on return RET-2026-007? | VALID | get_return | CRITICAL, ['Crushed'] |
| C8 | How long has return RET-2026-003 been waiting? | VALID | get_return | 11 days |
| D1 | How much value has been returned? | VALID | get_return_totals | 16500.0 |
| D2 | How many units have been returned? | VALID | get_return_totals | 54.0 |
| D3 | What is the value waiting for my decision? | VALID | get_return_totals | 5600.0 |
| D4 | How much was returned for each reason? | VALID | get_return_totals | {'EXPIRED': 4700.0, 'DAMAGED': 10900.0, 'OTHER': 900.0} |
| D5 | What is the value of returns by month? | VALID | get_return_totals | {'2026-10': 3300.0, '2026-11': 13200.0} |
| D6 | What is the average value of a return? | VALID | get_return_totals | 2357.14 |
| D7 | How do returns in November compare with October? | VALID | get_return_totals | 6 against 1: 500.0% |
| D8 | How many returns have evidence photos? | VALID | get_return_totals | 3 of 7 (42.9%) |
| D9 | How many units were returned as critical or high damage? | VALID | get_return_totals | critical 3.0, high 20.0 |
| E1 | Which dealer returns the most? | VALID | get_return_totals | Green Agro (3 returns, 6900.0) |
| E2 | Which dealer has the most returns waiting for me? | VALID | get_return_totals | Green Agro: 2 |
| E3 | Which dealer has had the most returns rejected? | VALID | get_return_totals | Kisan Mart: 1 |
| E4 | Which product is returned the most? | VALID | get_return_totals | Zinc: 30.0 units |
| E5 | How much Zinc has been returned and what is it worth? | VALID | get_return_totals | 30.0 units, 4500.0 |
| E6 | Which product category is returned the most? | VALID | get_my_returns_category_coverage | Pesticide at 20.0% of units sold |
| E7 | What is my overall return rate? | PARTIAL | get_my_returns_category_coverage | 11.5% of units sold, over all time, but it counts drafts, rejected and cancelled returns and sales include cancelled orders (PR3), so it is not the rate of returns that went through |
| E8 | Which order has the most returns? | VALID | get_return_totals | SO-2026-00002 with 2 returns |
| E9 | What share of my orders had a return? | VALID | get_return_totals | 4 of 40 orders: 10.0% |
| E10 | How many returns have no order behind them? | VALID | get_return_totals | 1 |
| F1 | What happened to return RET-2026-001? | VALID | get_return_audit_trail | ['Saved as draft', 'Submitted', 'Approved', 'Stock deducted', 'Stock received'] |
| F2 | Who approved return RET-2026-009? | VALID | list_return_audit_logs | Ravi Patil, found by return number, no email shown |
| F3 | How much stock has been deducted for returns? | VALID | list_return_audit_logs | 13.0 units over 2 entries |
| F4 | Which returns had stock moved in November? | VALID | list_return_audit_logs | ['RET-2026-001'] |
| F5 | Who has been acting on returns? | VALID | list_return_audit_logs | {'Asha Rao': 7, 'Green Agro user': 3, 'Sunrise Traders user': 2, 'Kisan Mart user': 1, 'Ravi Patil': 1} |
| G1 | How long, on average, between approving a return and completing it? | GAP | get_return_totals, get_return | no average: the completed date is only in each return's status history (return 001: 25 days in COMPLETED), so the model would have to open every completed return |
| G2 | Which dealers return mostly expired stock and which mostly damaged? | GAP | get_return_totals | reason is grouped overall and dealers are grouped overall, not against each other: list_returns with dealer and return_reason together gives it one dealer at a time |
| G3 | What is each dealer's return rate against what they bought? | GAP | get_return_totals | returns per dealer are there but not what each dealer bought: the order totals are per partner, and the coverage route is per category, not per dealer |

Not asked in the check, because they are writes or files: raise, edit, approve, reject, complete or resubmit a return, upload evidence, export returns or the audit trail. These are out of scope for now.

## 8. Backend fixes found

Found by reading `returns_service` (`router.py`, `repository.py`, `service.py`, the audit log service and repository). None is checked against the live backend (status "Open" means a problem in the code, "To verify" means the live system may differ). Impact: High wrong or missing answers, or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| PR1 | `GET /list-returns`, `repository.list` | The partner (approver) sees DRAFT returns: the filter for a partner is only `parent_type` and `to_entity_id`, with no status condition, so a dealer's unsent draft is listed and counted | Medium | To verify |
| PR2 | `GET /list-returns` | `date_to` compares `created_on` (a timestamp) with a date read as midnight, so a return raised on `date_to` itself is left out | High | Open |
| PR3 | `GET /partner/{id}/category-coverage` | The rate counts every return including DRAFT, REJECTED and CANCELLED, all time, and sales include cancelled orders. The order analytics counts returns with a third status set (DRAFT, SUBMITTED, APPROVED, COMPLETED), so "a return" means three different things | Medium | Open |
| PR4 | `GET /partner/{partner_id}/category-coverage`, `GET /dealer/{dealer_id}/category-coverage`, `GET /products` | They take an id from the caller and check only that the caller is logged in, so any user can read another partner's or dealer's coverage, or any warehouse's stock | High | Open |
| PR5 | `GET /list-returns` | No filter for dealer, product, return mode, order or waiting time | Medium | Open |
| PR6 | returns routes | No summary route: no counts by status, value, waiting or approval rate, and no grouping by dealer, product or order | Medium | Open |
| PR7 | `GET /audit-logs` | No filter by action, return number or date | Medium | Open |
| PR8 | `GET /list-returns`, `GET /get-return/{id}` | The row has `order_id` but not the order number, so naming the order needs a second request per order | Low | Open |
| PR9 | `GET /list-returns` | The completion and rejection dates are only inside `status_history`; there is `approved_on` but no typed `rejected_on` or `completed_on` | Low | Open |
| PR10 | `GET /get-return/{id}` | The evidence `url` is the full storage link, which can carry a signed key, and is sent to every viewer | Low | To verify |
| PR11 | list routes | Default and maximum page sizes differ: returns 10 and 100, audit trails 20 and 100 | Low | Open |
| PR12 | audit trail | Completing a return is logged in the common audit log, not in the return audit trail, so the trail of a completed return ends at the approval | Medium | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| PR2 include the whole `date_to` day | the tool sends the day after | none |
| PR5, PR6 filters and a summary | the `list_returns` filters and `get_return_totals` read every page | up to 20 requests |
| PR7 audit filters | `list_return_audit_logs` filters read every entry | up to 20 requests |
| PR8 order number on the row | `get_return_totals` looks up the five top orders | up to 5 requests |

### Fixes nothing in the AI layer can replace

| Backend fix | What stays wrong or missing | Why |
|---|---|---|
| PR4 ownership check on the id routes | another partner's coverage can be read directly through the API | the tools already avoid it, the route itself is open |
| PR3 one definition of a return | the category return rate includes returns that never went through | the route does the arithmetic |
| PR12 log completion in the trail | a completed return has no completion entry in its trail | the entry is not written |
| PR1 hide drafts from the approver | the partner can see drafts | the route returns them (the tools only label them) |

## 9. Checklist

- [x] Endpoints collected and sorted (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tool added (5.6)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] `TOOLS.md` rows written to `tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; writes and file exports are out of scope
