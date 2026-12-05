# Sub-dealer orders (SDL003): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors dealer orders (`tasks/2026-12-01/dealer-orders-dlr006/`) and partner orders (PRT011). Helpers reused (imported, not copied): partner `order_metrics`, `order_totals`, `order_scan`, `orders._delivered_between`; retailer `retailer_support_metrics.safe_scan` (through `tools/sub_dealer/sub_dealer_scan.py`, which also keeps only object rows). New: `tools/sub_dealer/sub_dealer_orders_metrics.py` (direction, privacy field lists), `sub_dealer_scan.py` (shared with the other three modules of this agent).

## 1. Goal and scope
Every question about the orders a sub-dealer BOUGHT from its dealer or partner and the orders it SOLD to its retailers: counts, totals, delays, stuck orders, delivery timing, one order, one order's tracking. Writes, exports, audit logs and other organisations' orders are out. Order analytics (the analytics route) belongs to Reports (SDL005, agent B).

## 2. Base endpoint
`{BASE}/api/v1/orders/...` (order_service), Bearer user token. The list tools' `requester_type` filter is applied on top of the org scope, so it can only shrink what the caller sees.

## 3. What differs for a sub-dealer (checked in `order_service/repository.py`, `service.py`, `router.py`)
- Scope, SUB_DEALER branch (repository.py:1091 list, :1542 summary, :1778): `(dealer_id = me AND requester_type = SUB_DEALER) OR (parent_type = SUB_DEALER AND partner_id = me)`. First half is what it bought; second half is what its retailers (or farmers or customers, if routed to it) bought from it. Same shape as dealer. `direction` = bought when `requester_type` is SUB_DEALER, else sold.
- `get-order` and `tracking` use `_check_ownership` (service.py:381): buyer (`dealer_id` = me) or seller (`partner_id` = me, `parent_type` in the seller types). Both directions read. The tracking reply has no `requester_type`: `dealer_info` is the BUYER, so direction there is bought when `dealer_info.dealer_type` is SUB_DEALER.
- `dealer_name` on a list row is the buyer: the sub-dealer itself for a bought order, the retailer for a sold one. For a bought order the route does not give the seller's name (seller_info is built only for a RETAILER caller, router.py:887). So "who did I buy from" is a Gap (SD-O3).
- `order-summary` counts both directions together and misses APPROVED, Ready for Pickup and CANCELLED (same as dealer). The tool reads those three and says so.

## 4. Endpoints
| Route | Status |
|---|---|
| GET /orders/order-summary | Tool `get_sub_dealer_order_summary` |
| GET /orders/list-orders | Tools `list_sub_dealer_orders`, `get_sub_dealer_order_totals`, `list_sub_dealer_stuck_orders` |
| GET /orders/order-history | Tool `list_sub_dealer_order_history` |
| GET /orders/get-order/{id} | Tool `get_sub_dealer_order` |
| GET /orders/tracking/{id} | Tools `get_sub_dealer_order_tracking`, `list_sub_dealer_stuck_orders` |
| GET /orders/analytics | Not here: Reports (SDL005) |
| GET /orders/retailer-parent-orders | Skipped: lists across organisations |
| GET /orders/{partner,dealer}/{id}/analytics | Skipped: caller-supplied id, login-only |
| GET /orders/my-products | Skipped here: own stock is in Inventory (SDL002) |
| GET /orders/audit-logs, /cancellation-reasons, manual-order customer pickers | Skipped: audit, form helpers |
| GET /orders/export, /analytics/export | Skipped: binary |
| all PUT/POST (create, approve, invoice, dispatch, transit, pickup, deliver, cancel, reorder) | Skipped: writes |

## 5. Tools before the rework
Four pass-through tools: `get_sub_dealer_order_summary`, `list_sub_dealer_orders` (shared ORDER_LIST_FIELDS, 10 rows by default), `get_sub_dealer_order` (the whole order, with the buyer's mobile, email, GST, address and delivery PIN), `get_sub_dealer_order_tracking` (with buyer contacts and the backend's misleading `steps`).

## 6. Tool by tool
- **`get_sub_dealer_order_summary`**: route 9 numbers (total, 7 status counts, total_value). Added 16 worked-out fields from the summary and three extra reads (approved and ready for pickup via `limit=1` totals, cancelled via a full scan): pending_approval, in_fulfilment, completed, approved_ready_or_cancelled, completion_rate_pct, avg_order_value, status_share_pct, approved, ready_for_pickup, cancelled, split_check, open_orders, cancel_rate_pct, cancelled_value, sales_value, avg_sales_order_value. Does not split bought from sold (the route cannot): totals does. Tolerates a reply with no body: a failed or odd extra read leaves the plain summary with a note.
- **`list_sub_dealer_orders`**: backend row about 60 fields (+ items 20 each). New inputs: `direction`, `requester_type`, `payment_terms`, `product`; `direction=sold`, `payment_terms`, `product` read every page and filter here. Default page 25 (was 10). Kept 33 fields (listed in the rows file) and 5 items fields. Added is_open, is_overdue, days_late, days_open, days_since_update, direction; note page_totals (orders, open, overdue, net_amount, by_status, by_direction). Removed: ordered_by, farmer_id, farmer_code, farmer_mobile, contact_person_mobile, dealer_otp, fpo_contact_person (contacts and PIN); item_id, sku_id, image, redemption ids (internal ids, pictures); progress (misleading timeline); invoice_details, dispatch_details, delivery_details blobs (on the detail tool); sales_uom, points_applied, gst per line (detail tool).
- **`list_sub_dealer_order_history`** (NEW): `/orders/order-history` rows, same field list as the list minus the open flags, plus delivery_status, delivery_performance and 9 timing figures. `delivered_from`/`delivered_to`/`direction` read every completed order. Used for "how many of my sales were late".
- **`get_sub_dealer_order`**: backend 54 fields (+ dealer_info 20, dispatch_warehouse_info). Kept the partner detail list minus `fpo_contact_person`, with `dealer_info` cut to dealer_code, name, dealer_type, credit_period, territory, `delivered_address` removed from delivery_details, `ordered_by`, `farmer_mobile`, `contact_person_mobile`, `progress`, per-line image/ids dropped. Added direction, buyer_name (the retailer on a sold order, empty on a bought one) and the 11 detail figures. Removed from `dealer_info`: primary_contact_name/mobile/email, gst_number, address lines, city, state, postal_code, credit_limits_data, dealer_otp (delivery PIN), user_id.
- **`get_sub_dealer_order_tracking`**: kept order_id/number/status, is_terminal, dates, status_history (timestamp, status, label, note, days_in_status), dealer_info reduced to dealer_code, name, dealer_type, territory. Removed: backend `steps` and `current_step` (a fixed timeline with no APPROVED or Ready for Pickup step), contact_person, mobile, email, gst, dealer_otp, addresses, who did each step. Added direction and the 9 tracking figures.

## 7. New tools
- **`get_sub_dealer_order_totals`**: every order in a period, apart for bought and sold: sales (orders, net_amount, average, discount, tax, cancelled and rate), open and overdue, by status, month, payment terms, buyer (by_dealer, top 10), product (top 15 by quantity, plus the one asked); compare to an earlier period; requester_type, status, product, direction filters. Reads all pages up to the cap (20 pages of 100); note.scan says if it was hit.
- **`list_sub_dealer_stuck_orders`**: open orders by days in the current status from the tracking history (up to 40, oldest first; note says how many were read).
- **`list_sub_dealer_order_history`**: see above.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| How many orders are in transit / waiting for approval | Tool | summary |
| How many of my sales orders are open, how many cancelled | Tool | summary |
| What did I buy from my dealer this month, in rupees | Compute | totals bought |
| What did I sell to retailers this month | Compute | totals sold |
| This month against last | Compute | totals compare |
| Which retailer orders most / top 10 buyers | Compute | totals sold by_dealer |
| Units of Urea I sold / bought | Compute | totals product |
| Orders waiting for my approval (retailer orders) | Tool | list status=Sales Order Created direction=sold |
| Orders past their delivery date | Tool | list (is_overdue, days_late) |
| Which orders are stuck more than 5 days | Compute | stuck orders |
| What was delivered last month; how many late | Compute | order history |
| Show order X / items short delivered | Tool | get order |
| Where is order X / why cancelled | Tool | tracking |
| Orders from retailer Green Retail | Tool | list search |
| Who did I buy order X from | Gap | seller name is not in the order routes (SD-O3) |
| Order value by month for a year | Compute | totals by_month (cap 2,000 orders) |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| SD-O1 | High | Open | `GET /orders/get-order/{id}` (router.py:900) sends the buyer's `dealer_info` to the seller and the buyer: mobile, email, GST number, address, credit limits and `dealer_otp` (the delivery PIN, repository.py:402). Tracking sends the same block. The tools keep only code, name, type, territory, credit period. |
| SD-O2 | Medium | Open | `farmer_mobile`, `contact_person_mobile`, `fpo_contact_person` and `delivered_address` come in the order reply (router.py:168-171). The tools drop them. |
| SD-O3 | Medium | Open | No seller name or code for a sub-dealer's own purchases: seller_info is built only for a RETAILER caller (router.py:887-891). |
| SD-O4 | Medium | Open | `/orders/order-summary` has no bucket for APPROVED, Ready for Pickup and CANCELLED and mixes bought and sold; no date filter. Worked around with extra reads. |
| SD-O5 | Low | Open | `/orders/list-orders` has no payment-terms, product or direction filter and no delivery-date filter; each needs a full read here. |
| SD-O6 | Low | Open | Tracking `steps`/`current_step` use a fixed timeline with no APPROVED or Ready for Pickup step; left out. |
| SD-O7 | Low | Open | Shared `scan_orders` raises on a reply with no rows; wrapped by `sub_dealer_scan.scan_dicts`. A `print` of org_type and org_id is left in `order_summary` (router.py:278). |

## 10. Checklist and result
- 4 tools before, 7 after (3 new). Tests `tests/test_sub_dealer_orders.py` (16 pass) with fixture `tests/sub_dealer_orders_fixture.py`: direction, 25-row default, totals by direction with plain-code ground truth (1,500 bought, 1,400 sold), 130-order read over two pages, compare, summary split (cancelled 2, value 390), stuck days, history delivery delay, detail and tracking privacy (no phone, email, GST, PIN, address in output), odd replies.
- Offline question check: every Tool/Compute question above matched the ground truth in the tests; the Gap is SD-O3. No WRONG found.
- Privacy: buyer contacts, delivery PIN, farmer mobile, addresses never reach the model.
