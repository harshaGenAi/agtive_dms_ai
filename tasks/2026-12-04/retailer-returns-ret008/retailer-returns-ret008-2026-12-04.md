# Retailer returns (RET008): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors dealer returns (`tasks/2026-12-01/dealer-returns-dlr007/`) and partner returns (PRT008). Helpers reused: partner `return_metrics`, `return_totals`, `returns` (`_through`, `_name_the_orders`, DEFAULT_PAGE); new `tools/retailer/returns/metrics.py` (direction, counterparty, handover, returnable-order figures); `retailer_support_metrics.safe_scan` (wraps `scan_orders`, which raises on a reply with no rows).

## 1. Goal and scope
Every question about returns the retailer raised to its supplier AND returns farmers raised to it (approve/reject, then handover), plus the returnable-orders picker pair. Writes are out.

## 2. Base endpoint
`{BASE}/api/v1/returns/...` (returns_service), Bearer user token.

## 3. What differs for a retailer (checked in `returns_service/repository.py list()`, `service.py`, `router.py`)
- RETAILER branch of `list()`: `(from_entity_id = me AND requester_type = RETAILER) OR (parent_type = RETAILER AND to_entity_id = me)`. The second half is returns farmers/FPOs raised to this retailer (a farmer's return always resolves to parent_type RETAILER).
- `direction`: raised (requester_type RETAILER) / received (anything else, in practice FARMER or FPO). `counterparty_name`: the supplier (`partner_name`, which for a retailer is its sub-dealer/dealer) for raised; the customer's name (`created_by_name`) for received. A farmer has no dealer_master row, so `dealer_name` is empty on received rows (RR2).
- `awaiting_my_decision` = received and SUBMITTED. `awaiting_my_handover` = received, APPROVED, not yet COMPLETED: only farmer/FPO returns have the handover step (`complete_return`); a retailer's own return moves its stock at approval.
- Returnable orders (`/returns/orders`, `/returns/orders/{id}`): own purchase orders only (`requester_type = RETAILER`, `dealer_id = own`), delivered/closed, no active return, newest 20 (repository limit). Farmer orders placed at the retailer are not in it. Detail checks `order.dealer_id == org_id`.
- Credit note: `credit_note` is on the detail row for CREDIT_NOTE mode; `get_retailer_credit_note_by_return` is in the invoices module (agent B).
- The retailer order route covers own purchases only, so the totals name only the raised-side top orders (`by_order`); farmer-side order numbers stay empty.

## 4. Endpoints
| Route | Status |
|---|---|
| GET /returns/list-returns | Tools `list_retailer_returns`, `get_retailer_return_totals` |
| GET /returns/get-return/{id} | Tool `get_retailer_return` |
| GET /returns/orders | Tool `list_retailer_returnable_orders` |
| GET /returns/orders/{id} | Tool `get_retailer_returnable_order` |
| GET /returns/warehouses, /returns/products | Skipped: create-form pickers |
| GET /returns/export, /returns/{id}/export | Skipped: binary |
| GET /returns/audit-logs, /returns/{id}/audit-logs | Skipped: audit routes (Todo if wanted) |
| GET /returns/partner/{id}/category-coverage, /dealer/{id}/category-coverage | Skipped: caller-supplied id, no ownership check |
| /returns/influencer/... | Skipped: influencer portal |
| POST create-return, evidence; DELETE attachment; PUT update, resubmit, approve, complete, reject | Skipped: writes (approve, reject, complete are the retailer's actions on farmer returns) |

## 5. Tools before the rework
Four pass-through tools: `list_retailer_returns`, `get_retailer_return`, `list_retailer_returnable_orders`, `get_retailer_returnable_order`.

## 6. Tool by tool
- **`list_retailer_returns`**: backend row 38 fields plus nested lists. New inputs: `return_mode`, `direction`, `counterparty`, `product`, `awaiting_my_decision`, `awaiting_my_handover`, `sort_by`, `sort_dir` (the filters read every page; total exact). Default page 25 (was 10). `date_to` made inclusive. Kept: return_id/number, reason, mode, status, requester_type, dealer_name/code/type, partner_name/code (re-added: the supplier), parent_type, order_id, invoice_id, quantities, amount, total_products, remarks, rejection_reason, approved_by_name/on, created_by_name/on, items (product, category, batch, expiry, qty, price, amount, damage), flags. Added: direction, counterparty_name, awaiting_my_decision, awaiting_my_handover, is_open, is_waiting_for_decision, days_since_raised, days_waiting, decision, decided_on, days_to_decision, item_count, attachment_count, has_evidence; note page_totals with by_direction and awaiting counts. Removed: from_entity_id, to_entity_id, warehouse ids, indent/delivery/grn/purchase_order ids (internal ids), dealer_location, return_type, created_by/approved_by (user ids), return_item_id/sku_id, attachment urls and uploader ids. Person fields reduced to a name.
- **`get_retailer_return`**: partner detail fields plus the extras; credit note ref (number, amount, status), submitted_on, days_in_current_status, damage figures, batch_count, has_credit_note.
- **`list_retailer_returnable_orders`**: kept order_id/number/status/created_at, items (product, qty, dealer_price, batches: number, expiry, available_qty, is_expired). Added item_count, expired_item_count, has_expired_batch, expired_batch_count, total_quantity, note page_totals. Removed: source_indent_id, indent_id, warehouse_id, item_id, sku_id, batch warehouse_id. Backend returns only the newest 20 (RR3).
- **`get_retailer_returnable_order`**: kept header totals (total, discount, gst, net), items with category, prices, available_qty, batches, expiry, is_expired, total_value, return_id/number/status, attachments (name, date). Removed ids, attachment urls and uploader ids. Added the same figures plus has_return.

## 7. New tools
- **`get_retailer_return_totals`**: all returns in a period (every page, capped, cap said in note.scan), apart for raised and received: count/units/value/average, waiting_for_decision, decisions (approval rate, avg days, approved_not_completed = handover pending), by status, reason, mode, month, damage severity, by_counterparty, by product (top 15 plus the asked one), by category, by order; compare period; `direction` filter.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| My returns / returns I raised | Tool | list direction=raised |
| Farmer returns waiting for my approval | Tool | list awaiting_my_decision |
| Farmer returns approved, goods not yet brought in | Tool | list awaiting_my_handover |
| Returns from farmer X | Tool | list counterparty |
| Why was return X rejected / what is in it | Tool | get_retailer_return |
| Value of what I returned this quarter | Compute | totals raised |
| Value of farmer returns I accepted | Compute | totals received |
| Which product do farmers return most | Compute | totals received by_product |
| Approval rate / average days to decide | Compute | totals decisions |
| This month against last | Compute | totals compare |
| Which delivered orders can I return / have expired batches | Tool | returnable orders |
| Which supplier did I return to the most | Compute | totals raised by_counterparty |
| Returns on one order | Gap | the list has order_id only |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| RR1 | Medium | Open | List has no direction flag or date/product/counterparty/awaiting filters; each needs a full read. |
| RR2 | Medium | Open | Received (farmer) rows have `dealer_name` empty: the farmer is not in dealer_master; the name is only `created_by_name`. |
| RR3 | Low | Open | `/returns/orders` returns only the newest 20 orders (hard-coded limit). |
| RR4 | Low | Open | `date_to` compares a timestamp with midnight, so the end day is left out (worked around with `_through`). |
| RR5 | Low | Open | Some code comments still call the retailer a pure requester; outdated. |
| RR6 | Low | Open | Shared `scan_orders` raises on a reply with no rows; wrapped by `safe_scan`. |

## 10. Checklist and result
- 4 reworked + 1 new tool. Tests `tests/tools/retailer/test_retailer_returns.py` (8 pass) with plain-code ground truth for totals by direction, filters, compare, empty/odd replies, privacy.
- Privacy: no phone/email/ids in rows; farmer shown by name only.
