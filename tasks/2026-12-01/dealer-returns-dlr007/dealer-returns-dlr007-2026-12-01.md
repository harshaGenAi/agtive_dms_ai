# Dealer returns (DLR007): 2026-12-01

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors partner returns (PRT008, `tasks/2026-12-01/partner-returns-prt008/`). Reuses `return_metrics.py`, `return_totals.py`, `order_scan.py`; adds `direction` and `awaiting_my_decision` in `tools/dealer/returns/metrics.py`.

## 1. Goal and scope

Every question a dealer asks about its returns: the ones it raised to its partner and the ones its sub-dealers raised to it. Writes (create, approve, reject, complete, resubmit, attachments), exports, audit-log routes and the create-form pickers are out.

## 2. Base endpoint

`{BASE}/api/v1/returns/...` (returns_service, port 8008), Bearer user token.

## 3. What differs for a dealer (`returns_service/repository.py`, `org_type == "DEALER"`)

- Scope: `(from_entity_id == me AND requester_type == DEALER)` OR `(parent_type == DEALER AND to_entity_id == me)`: dual role.
- `direction` = `raised` when `requester_type == DEALER`, else `received`.
- For a received return, "waiting for decision" is the DEALER's job. `awaiting_my_decision` = received and waiting. For a raised one the waiting is on the partner.
- `dealer_name` on a row is the requester: the dealer itself for raised, the sub-dealer for received.
- Partner-only inputs not exposed: `requester_type`, `dealer` (names) filters; the dealer-id drill-down.

## 4. Endpoints

| Route | Status |
|---|---|
| GET /returns/list-returns | Tool `list_my_returns`, `get_my_return_totals` |
| GET /returns/get-return/{id} | Tool `get_my_return` |
| GET /returns/orders, /returns/orders/{id} | Tools `list_my_returnable_orders`, `get_my_returnable_order` (unchanged) |
| audit-log routes, category-coverage routes | Skipped: dealer has no screen; coverage routes take a model-supplied id |
| POST/PUT (create, approve, reject, complete, resubmit, attachments), exports | Skipped: writes and files |

## 5. Tools before the rework

`list_my_returns`, `get_my_return`, `list_my_returnable_orders`, `get_my_returnable_order`: pass-through, 10-row default.

## 6. Tool by tool

- **`list_my_returns`**: inputs before: search, status, return_reason, dates, skip, limit; now also `return_mode`, `direction`, `product`, `awaiting_my_decision`, `sort_by`, `sort_dir`, status `CANCELLED`. Default page 25; `date_to` made inclusive (the backend reads it as midnight, PR2). Kept: the partner list fields (number, requester, reason, mode, status, order id, quantities, amounts, remarks, rejection reason, approver, dates, lines with batch, expiry, quantity, price, damage). Removed: the partner's removed fields (internal ids, entity-id pairs, `return_type`, address and phone blocks). Added: `direction`, `awaiting_my_decision`, `is_open`, `is_waiting_for_decision`, `days_since_raised`, `days_waiting`, `decision`, `decided_on`, `days_to_decision`, `item_count`, `attachment_count`, `has_evidence`; note `page_totals` (returns, units, value, waiting, by status, reason, by_direction, awaiting_my_decision).
- **`get_my_return`**: partner detail fields (lines, status history, evidence file names, credit note number/amount/status) + the worked-out `submitted_on`, `current_status_since`, `days_in_current_status`, `highest_damage_severity`, `damage_types`, `batch_count`, `has_credit_note`, `direction`, `awaiting_my_decision`.
- **`list_my_returnable_orders`, `get_my_returnable_order`**: unchanged. They feed the create-return form; the batch figures (expired, quantity left) come from the backend.

## 7. New tools

- **`get_my_return_totals`**: every return in a period (the day raised, `date_to` included), `raised` and `received` apart: counts, units, value, average, waiting for decision (count, value, oldest days), approval rate, days to decide, by status, reason, mode, month, damage severity, product (top 15 + the one asked for), category, and by order (with order numbers); `compare_from`/`compare_to` per direction. Only submitted, approved and completed returns are counted; drafts, rejected and cancelled are reported apart. Reason: no route totals returns.

## 8. Questions

| Question | Status | Tool |
|---|---|---|
| Which returns are waiting for my approval? | Tool | list_my_returns awaiting_my_decision |
| How many sub-dealer returns are waiting / oldest? | Compute | get_my_return_totals (received.waiting_for_decision) |
| My returns to the partner and their status | Tool | list_my_returns direction raised |
| How much value did I return this month? | Compute | get_my_return_totals (raised) |
| Damaged / expired returns | Tool | list_my_returns return_reason |
| Returns for Urea | Tool | list_my_returns product |
| Why was return X rejected / how long did it take | Tool | get_my_return |
| Approval rate, days to decide | Compute | get_my_return_totals |
| Which order has the most returns | Compute | get_my_return_totals by_order |
| Which orders can I return / expired batches | Tool | list_my_returnable_orders |
| Return rate against all my orders | Gap | the partner tool reads the order count; not built for the dealer |

## 9. Backend fixes

| Id | Impact | Status | Problem |
|---|---|---|---|
| DR1 | Medium | Open | `date_to` on list-returns is read as midnight, so a return raised on `date_to` is dropped (partner PR2). The tool adds one day. |
| DR2 | Medium | Open | No totals route; the AI layer scans every page (cap 2,000). |
| DR3 | Low | Open | No filter for received returns (`parent_type == DEALER`); the tool filters after reading. |

## 10. Checklist and result

- Tools: 4 existing (2 reworked, 2 unchanged) + 1 new. Tests: `tests/tools/dealer/test_dealer_returns.py` (5 pass). `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` pass.
- Shared test breakages: none from returns.
- Question check on made-up data: direction, awaiting_my_decision, filters and totals split checked in the tests. No live check.
