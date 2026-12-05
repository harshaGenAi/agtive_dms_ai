# Dealer orders (DLR006, DLR010 analytics): 2026-12-01

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors the partner orders module (PRT011, `tasks/2026-11-30/`). The dealer tools reuse the partner field lists and arithmetic (`tools/partner/orders/metrics.py`, `order_scan.py`, `order_totals.py`) and add `direction` in `tools/dealer/orders/metrics.py`. The kept and removed field lists are the partner's (see `partner-orders-task-2026-11-30.md`); this file records what differs for a dealer.

## 1. Goal and scope

Every question a dealer asks about its orders, bought from its partner or sold to its sub-dealers, retailers and farmers, answered with worked-out figures. Writes (create, approve, dispatch, cancel), exports and other portals' routes are out.

## 2. Base endpoint

`{BASE}/api/v1/orders/...` (order_service, port 8006 behind the gateway), `Authorization: Bearer <user token>`.

## 3. What differs for a dealer (read from `order_service/repository.py`, `org_type == "DEALER"`)

- The order list scope is `(dealer_id == me AND requester_type == "DEALER")` OR `(parent_type == "DEALER" AND partner_id == me)`. So one list holds **bought** orders (the dealer is the buyer) and **sold** orders (the dealer is the seller).
- `dealer_name` / `dealer_id` on a row is the BUYER. On a bought order that is the dealer itself; on a sold order it is the sub-dealer, retailer or farmer.
- New computed field `direction` = `bought` when `requester_type == DEALER`, else `sold`.
- `requester_type` filter works for a dealer (comma list). `direction=bought` is sent to the backend as `requester_type=DEALER`; `direction=sold` has no backend filter, so the tool reads every page and filters here (exact total, scan note).
- Approver-only inputs not exposed: `dealer_id` drill-down; geography filters (`zone_name`, `category_id`).

## 4. Endpoints

| Route | Screen | Status |
|---|---|---|
| GET /orders/order-summary | DLR006 | Tool `get_my_order_summary` |
| GET /orders/list-orders | DLR006 | Tools `list_my_orders`, `get_my_order_totals`, `list_my_stuck_orders` |
| GET /orders/order-history | DLR006 | Tool `list_my_order_history` (new) |
| GET /orders/get-order/{id}, /orders/tracking/{id} | DLR006 | Tools `get_my_order`, `get_my_order_tracking` |
| GET /orders/analytics | DLR010 | Tool `get_my_order_analytics` |
| GET /orders/audit-logs | | Skipped: audit trail of the network, not a dealer screen |
| GET /orders/manual-order-customers (+ /lookup) | | Skipped: feed the manual-order write form |
| GET /orders/retailer-parent-orders | | Skipped: lists across organisations |
| GET /orders/dealer/{id}/analytics, /partner/{id}/analytics | | Skipped: caller-supplied id, no ownership check |

## 5. Tools before the rework

Five tools, all pass-through with the shared `ORDER_LIST_FIELDS`: `get_my_order_summary`, `list_my_orders`, `get_my_order`, `get_my_order_tracking`, `get_my_order_analytics`.

## 6. Tool by tool

Field counts and the full removed lists are the partner's (same backend rows). Here: what changed.

- **`get_my_order_summary`** (kept name). Inputs: none. Added: `pending_approval`, `in_fulfilment`, `completed`, `completion_rate_pct`, status shares, plus exact `approved`, `ready_for_pickup`, `cancelled` (read from list-orders, which the backend summary leaves out), `open_orders`, `cancel_rate_pct`, `cancelled_value`, `sales_value`, `split_check`. Mixes bought and sold; the split is in `get_my_order_totals`.
- **`list_my_orders`** (kept name). Inputs: before 9 + paging; now also `direction`, `requester_type`, `payment_terms`, `product` (new). Default page 25 (was the backend's 10). Kept: the partner list fields (order, buyer, status, dates, amounts, invoice number, lines with dispatched/delivered quantities) + `direction`. Added: `direction`, `is_open`, `is_overdue`, `days_late`, `days_open`, `days_since_update`; note `page_totals` with `by_direction`. Removed: the partner's removed fields (internal ids, address blocks, phone numbers, always-empty and write hints).
- **`get_my_order`**: now the partner detail field list + worked-out quantity totals, `has_shortage`, `delivered_on_time`, `delivery_delay_days`, `days_to_deliver`, `discount_pct`. Re-check: the dealer reads sold orders with the buyer's details; contact numbers stay removed.
- **`get_my_order_tracking`**: partner tracking list: `current_label`, `steps_completed`, `current_status_since`, `days_in_current_status`, `days_since_placed`, `days_to_finish`, `is_cancelled`, `cancel_reason`.
- **`get_my_order_analytics`** (DLR010): partner analytics fields with `period`, week-on-week changes, busiest week, ranked products (`rank`, `avg_price`, shares), `order_to_indent_pct`. Input `top_products_limit` added; `dealer_id`, `category_id`, `territory`, `zone_name` not exposed. Mixes bought and sold as the backend does.

## 7. New tools

- **`get_my_order_totals`**: all orders in a period (every page, cap 20 pages of 100), `bought` and `sold` each with sales (orders, net, average, discount, tax; cancelled apart), open and overdue, by status, month, payment terms, buyer (top 10) and product (top 15 + the product asked for); `compare_from`/`compare_to` per direction; `direction`, `status`, `requester_type`, `product` filters. Reason: no route totals a period, and the dealer asks "how much did I buy / sell this month".
- **`list_my_stuck_orders`**: open orders by days in the CURRENT status, from each order's history (up to 40 histories). Reason: "which orders have been stuck more than 5 days".
- **`list_my_order_history`**: completed orders with delivery timing (`delivered_on`, `delivered_on_time`, `delivery_delay_days`, `days_to_deliver`, `delivered_pct`, `has_shortage`), `delivered_from/to`, `direction`. Reason: "what was delivered last month", "how many of my sales were late".

## 8. Questions

| Question | Status | Tool |
|---|---|---|
| How many orders are in transit / pending? | Tool | get_my_order_summary |
| How much did I buy from my partner this month? | Compute | get_my_order_totals (bought) |
| How much did I sell to sub-dealers this month? | Compute | get_my_order_totals (sold) |
| Which sub-dealer orders the most? | Compute | get_my_order_totals (sold.by_dealer) |
| Units of Urea I sold / bought | Compute | get_my_order_totals product |
| This month against last month | Compute | get_my_order_totals compare |
| Orders from my retailers still open | Tool | list_my_orders direction sold, status processing |
| Overdue orders | Tool | list_my_orders (`is_overdue`) |
| Orders on credit | Tool | list_my_orders payment_terms |
| Which orders are stuck the longest | Compute | list_my_stuck_orders |
| Where is order X / why was it cancelled | Tool | get_my_order_tracking |
| What is in order X / was it on time | Tool | get_my_order |
| What was delivered last month, how many late | Compute | list_my_order_history |
| Which products do I order most / cancel rate | Tool | get_my_order_analytics |
| Who changed order X (name) | Gap | backend stores an id only (also partner) |

## 9. Backend fixes

| Id | Impact | Status | Problem |
|---|---|---|---|
| DO1 | Medium | Open | `/orders/order-summary` omits Approved, Ready for Pickup and Cancelled, and has no date filter, so the AI layer reads the lists to complete it (same as the partner PB fixes). |
| DO2 | Medium | Open | No route totals orders by period or splits bought from sold; the AI layer scans every page (cap 2,000 orders). A server-side totals route would be exact and cheaper. |
| DO3 | Low | Open | No filter for sold orders (`parent_type == DEALER`); `requester_type` can only name buyers' tiers. The tool filters after reading. |
| DO4 | Low | To verify | `/orders/analytics` mixes bought and sold orders in one KPI set for a dealer. |

## 10. Checklist and result

- Tools reworked: 5, added 3 (8 in the file). Tests: `tests/tools/dealer/test_dealer_orders.py` (6 pass). `tests/tools/test_core.py` and `tests/tools/test_new_reads.py` pass.
- Shared test broken, not edited: `tests/tools/test_order_list_fields.py::test_all_six_order_list_tools_use_a_field_list` asserts `fields=ORDER_LIST_FIELDS` in `tools/dealer/orders/tools.py`; the dealer now uses `DEALER_ORDER_LIST_FIELDS` (the partner list plus `direction`). The lead should drop `dealer` from that list.
- Question check on made-up data: covered by the tests above (direction, split totals, compare, history filter). No live check.
- Open: field-by-field counts against a real dealer's rows were not re-run; the partner counts are used.
