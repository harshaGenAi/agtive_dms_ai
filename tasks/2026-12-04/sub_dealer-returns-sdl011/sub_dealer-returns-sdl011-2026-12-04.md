# Sub-dealer returns (SDL011): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors dealer returns (`tasks/2026-12-01/dealer-returns-dlr007/`) and retailer returns (`tasks/2026-12-04/retailer-returns-ret008/`). Helpers reused (imported): partner `return_metrics`, `return_totals`, `returns` (`_through`, `_name_the_orders`, DEFAULT_PAGE), `support_metrics.clean_text` (mask), retailer `safe_scan` through `sub_dealer_scan.scan_dicts`. New: `tools/sub_dealer/returns/metrics.py` (direction, counterparty, awaiting_my_decision, returnable-order figures, free-text masking).

## 1. Goal and scope
Every question about returns the sub-dealer raised to its dealer AND returns its retailers raised to it (it approves or rejects those), plus the returnable-orders picker pair. Writes (create, approve, reject, complete, evidence) are out.

## 2. Base endpoint
`{BASE}/api/v1/returns/...` (returns_service), Bearer user token.

## 3. What differs for a sub-dealer (checked in `returns_service/repository.py list()`, `service.py`, `router.py`)
- SUB_DEALER branch of `list()` (repository.py:914-921): `(from_entity_id = me AND requester_type = SUB_DEALER) OR (parent_type = SUB_DEALER AND to_entity_id = me)`. `direction`: raised when `requester_type` is SUB_DEALER, else received.
- Raised row: `dealer_name` is the sub-dealer itself, the supplier is `partner_name` / `partner_code` (its dealer). Received row: `dealer_name` / `dealer_code` is the retailer (a retailer has a dealer_master row, unlike a farmer). `counterparty_name` is the supplier for raised and the retailer for received; `by_counterparty` replaces the partner `by_dealer` grouping.
- `awaiting_my_decision` = received and SUBMITTED.
- `get-return` allows the requester or the approver (service.py:371-377) with the requester_type / parent_type guard.
- `/returns/orders` and `/orders/{id}`: own purchase orders only (`requester_type = SUB_DEALER`, `dealer_id = own`), delivered/closed, no active return, newest 20 (repository.py:195 limit). Orders retailers placed at the sub-dealer are not in it. Detail checks `order.dealer_id == org_id` (service.py:127).
- The list route has a `requester_type` filter (comma-separated); not exposed: direction is worked out here and filtered after a full read.

## 4. Endpoints
| Route | Status |
|---|---|
| GET /returns/list-returns | Tools `list_sub_dealer_returns`, `get_sub_dealer_return_totals` |
| GET /returns/get-return/{id} | Tool `get_sub_dealer_return` |
| GET /returns/orders | Tool `list_sub_dealer_returnable_orders` |
| GET /returns/orders/{id} | Tool `get_sub_dealer_returnable_order` |
| GET /returns/warehouses, /returns/products | Skipped: create-form pickers |
| GET /returns/export, /returns/{id}/export | Skipped: binary |
| GET /returns/audit-logs | Skipped: audit routes |
| GET /returns/partner/{id}/category-coverage, /dealer/{id}/category-coverage | Skipped: caller-supplied id, login-only |
| /returns/influencer/... | Skipped: influencer portal |
| POST/PUT/DELETE create, update, resubmit, approve, reject, complete, evidence | Skipped: writes |

## 5. Tools before the rework
Four pass-through tools: `list_sub_dealer_returns` (10 rows by default, all fields), `get_sub_dealer_return`, `list_sub_dealer_returnable_orders`, `get_sub_dealer_returnable_order` (raw, with warehouse and sku ids, attachment links).

## 6. Tool by tool
- **`list_sub_dealer_returns`**: backend row 38 fields (+ items 14, status_history 6, attachments 6). New inputs: `return_mode`, `direction`, `counterparty`, `product`, `awaiting_my_decision`, `sort_by`, `sort_dir`; they read every page and filter here, total exact. Default 25 (was 10); `date_to` made inclusive (`_through`). Kept: return_id, return_number, return_reason, return_mode, status, requester_type, dealer_name, dealer_code, dealer_type, partner_name, partner_code, parent_type, order_id, invoice_id, total_quantity, total_amount, total_products, remarks, rejection_reason, approved_by_name, approved_on, created_by_name, created_on, items (product_name, category_name, batch_number, expiry_date, quantity, unit_price, total_amount, damage_type, damage_severity). Added: direction, counterparty_name, awaiting_my_decision, is_open, is_waiting_for_decision, days_since_raised, days_waiting, decision, decided_on, days_to_decision, item_count, attachment_count, has_evidence; note page_totals with by_direction and awaiting_my_decision. Removed: from_entity_id, to_entity_id, from/to warehouse ids, indent_id, delivery_id, grn_id, purchase_order_id, created_by, approved_by (internal ids and user ids), dealer_location, return_type, return_item_id, sku_id, item_code, pack_size (list only), attachment file paths and uploader ids, status_history (counted, not shown). Free text masked (remarks, rejection_reason, item remarks); a person arriving as an object keeps only the name.
- **`get_sub_dealer_return`**: partner detail list plus the extras: items (also item_code, pack_size, remarks masked), status_history (status, remarks masked, changed_by_name, changed_on), attachments (file_name, uploaded_by_name, uploaded_on; no links), credit_note (number, amount, status, label); figures also submitted_on, current_status_since, days_in_current_status, highest_damage_severity, damage_types, batch_count, has_credit_note.
- **`list_sub_dealer_returnable_orders`**: kept order_id, order_number, order_status, created_at, items (product_name, quantity, dealer_price, batches (batch_number, expiry_date, available_qty, is_expired), batch_number, is_expired). Added item_count, expired_item_count, has_expired_batch, expired_batch_count, total_quantity and note page_totals. Removed: source_indent_id, indent_id, warehouse_id, item_id, sku_id, batch warehouse_id.
- **`get_sub_dealer_returnable_order`**: kept order totals (total, discount, gst, net), items with category, prices, amount, available_qty, batches, expiry, is_expired, total_value, return_id, return_number, return_status, attachments (file_name, uploaded_on). Removed ids, source_indent_id, warehouse_id, attachment links and uploader ids. Added the same figures plus has_return.

## 7. New tools
- **`get_sub_dealer_return_totals`**: every return in a period (every page, capped at 20 pages of 100, cap said in note.scan), apart for raised and received: count, units, value, average, waiting_for_decision (count, value, oldest days), decisions (approved, rejected, approval rate, average days, approved_not_completed), by status, reason, mode, month, damage severity, by_counterparty (top 10), by product (top 15 plus the one asked), by category, by order (top 5 named with order number); drafts, rejected and cancelled apart; compare to an earlier period; direction, reason, status, product filters.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| My returns / returns I raised to my dealer | Tool | list direction=raised |
| Retailer returns waiting for my approval | Tool | list awaiting_my_decision |
| Returns from retailer X | Tool | list counterparty |
| Damaged / expired returns | Tool | list return_reason |
| What is in return X / why rejected | Tool | get return |
| Value I returned this quarter | Compute | totals raised |
| Value of retailer returns | Compute | totals received |
| How many retailer returns are waiting and how long | Compute | totals received waiting_for_decision |
| Which retailer returns most / which product returned most | Compute | totals by_counterparty, by_product |
| Approval rate, average days to decide | Compute | totals decisions |
| This month against last | Compute | totals compare |
| Which delivered orders can I return / have expired batches | Tool | returnable orders |
| Credit note of return X | Gap here | the detail shows number, amount, status; the full note is in Invoices (SDL008) |
| Returns on one order | Gap | the list has order_id only |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| SD-R1 | Medium | Open | List has no direction flag or product/counterparty/awaiting filters; each needs a full read. `requester_type` filter exists on the route but needs the tier names. |
| SD-R2 | Medium | Open | `/returns/orders` returns only the newest 20 orders (repository.py:195, limit hard-coded): older returnable orders are invisible. |
| SD-R3 | Low | Open | `date_to` compares a timestamp with midnight, so the end day is left out (worked around with `_through`). |
| SD-R4 | Low | Open | Free-text remarks and rejection reasons can carry phone numbers; the AI layer masks them. A person field may arrive as an object with an email. |
| SD-R5 | Low | Open | Shared `scan_orders` raises on a reply with no rows; wrapped by `sub_dealer_scan.scan_dicts`. |
| SD-R6 | Low | Open | Evidence uploads expose storage links in `attachments[].file_path` / `url`; not kept. |

## 10. Checklist and result
- 4 tools before, 5 after (1 new). Tests `tests/tools/sub_dealer/test_sub_dealer_returns.py` (10 pass), fixture `tests/fixtures/sub_dealer/returns.py`: direction and counterparty, 25 default, awaiting my decision, filters over every page, totals apart by direction (raised 1,500, received 1,600, waiting 1,300, oldest 12 days), 120-return read, compare, inclusive end day, privacy (phones, email, PAN, ids, links), odd replies.
- Offline question check: all Tool and Compute questions matched the plain-code answers. No WRONG found.
- Privacy: no phone, email, ids or storage links; remarks masked.
