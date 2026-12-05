# Influencer Orders (IN-O), 2026-12-04

## Goal and scope

Every influencer order tool keeps only the fields a question needs, adds worked-out fields (flags, pickup waits, discounts, totals) and totals tools read every page. In scope: the two GET routes under `/orders/influencer/...` (orders the influencer placed, for a farmer or for themselves, and the tracking of one of them). Out of scope: cart, checkout, reorder and cancel (writes), the generic `/orders/*` routes (they scope by org id, which does not match how influencer orders are stored), and referral-link orders (campaigns module, `list_influencer_campaign_orders`).

## Base endpoint

`{BASE}/orders/...` (order_service/router.py), header `Authorization: Bearer <user token>`. Every route calls `_require_influencer`; ownership is the caller's own user id (`ordered_by`, or `dealer_id` for an own purchase).

## Backend endpoints

| Method and path | Use | Status |
|---|---|---|
| GET `/orders/influencer/order-history` | the orders the influencer placed (screen: order history) | Tool |
| GET `/orders/influencer/tracking/{order_id}` | tracking of one placed order | Tool |
| POST `/orders/influencer/{farmer_id}/checkout/initiate` and `/confirm`, `/orders/influencer/reorder/{id}`, cancel initiate/confirm | place, reorder, cancel | Skipped (writes) |

## Tools before the rework

- `list_influencer_placed_orders` -> `/orders/influencer/order-history` (status, farmer_id, skip, limit; the whole backend row of about 52 keys passed through the trimmer)
- `get_influencer_placed_order_tracking` -> `/orders/influencer/tracking/{order_id}` (whole answer, including `dealer_info`)

## Tool by tool

### list_influencer_placed_orders (reworked)
- **Endpoint and inputs**: GET `/orders/influencer/order-history`. Inputs: `farmer_id`, `status`, `skip`, `limit`, and new `date_from`, `date_to`, `product`. `status` now defaults to `all` (the backend defaults to `completed`, IN-O1); `limit` defaults to 25. With `product` the tool reads every page (up to 20 of 100) and filters here so the total is exact.
- **Total fields from the backend**: 52 per order, 24 per item line.
- **Kept (22 + 7 per line)**: order_id, order_number, order_status, created_at, updated_at, closed_at, expected_delivery_date, payment_terms, total_amount, product_discount, coupon_discount, coupon_code, points_discount, total_discount, tax_amount, net_amount, total_products, total_quantity, invoice_number, farmer_id, farmer_name, farmer_code; items: product_name, category, ordered_qty, delivered_qty, unit_price, discount_percent, amount.
- **Removed (not added)**: phone and contacts: farmer_mobile, fpo_contact_person, contact_person_mobile; address and delivery blocks (may hold the delivery PIN, address, GPS): delivery_details, dispatch_details, invoice_details; internal ids: dealer_id, ordered_by, fpo_id, source_indent_id, parent_type, invoice_id, closed_by, partner_id (kept only as `retailer_id`); other portals' fields, always empty here: fpo_code, fpo_name, dealer_code, dealer_name (the buyer's own name again), dealer_territory, dealer_credit_period, territory, priority; duplicates: subtotal_amount, orderedQuantity, progress, order_type, coupon_source; billing: isShortDispatched; items: item_id, sku_id, sku_code, uom, image, sales_qty, sales_uom_id, sales_uom_name, dispatched_qty, shortage_qty, discount_amount, discount_total, condition, gst_rate, gst_amount, points_applied, redemption_request_id.
- **Added after processing (11)**: is_open, is_overdue, days_late, days_open, days_since_update (partner helper); status_label, retailer_id, is_ready_for_pickup, days_waiting_for_pickup, is_collected (farmer helper); placed_for (`farmer` or `self`). For an own purchase the farmer fields are emptied (IN-O3).
- **Result in numbers**: 22 kept + 11 added + items = 34 entries per order, against 52.
- **Tool note**: `page_totals` (orders, open, overdue, net_amount, by_status, ready_for_pickup, collected, discounts, placed_for_farmers, own_purchases); `rows_total`; with `product`, the scan block.
- **Notes**: statuses are the pickup flow (Sales Order Created, APPROVED, Invoice, Ready for Pickup, Collected, Order Closed, CANCELLED). IN-O1, IN-O2, IN-O3.

### get_influencer_placed_order_totals (new)
- **Why**: "how many orders did I place this month", "how much did my farmers order", "which farmer orders most" need every order, not one page of 100.
- **Endpoint and inputs**: same route, every page. Inputs: date_from, date_to, status (default all), farmer_id, product, compare_from, compare_to (both or neither).
- **Kept / removed**: reads only the fields of `INFLUENCER_ORDER_SCAN_FIELDS` (the list fields plus requester_type, partner_id and the delivery date); nothing sensitive is read.
- **Added**: partner summary (sales: orders, net_amount, average, before tax, discounts, coupon, points, tax, cancelled orders and value, cancel rate; open and overdue; by_status; by_month; by_payment_terms; by_product top 15 and `matching`), plus `by_farmer` (farmers count and top 10 by value, with orders, open, ready_for_pickup, cancelled, last_order_on; names and farmer codes only), `placed_for` (farmers against own purchases), `awaiting_pickup`, `collected`, and `compare`.
- **Tool note**: `scan` (orders_read, orders_matching, complete, warning when the 2,000 order cap is hit).

### get_influencer_placed_order_tracking (reworked)
- **Endpoint and inputs**: GET `/orders/influencer/tracking/{order_id}`; `order_id` (the order_id field, not the number). Ownership is checked by the backend (ordered_by).
- **Total fields from the backend**: 16 (steps 7 each, status_history entries, dealer_info 14 keys).
- **Kept (15)**: order_id, order_number, order_status, is_terminal, created_at, updated_at, closed_at, retailer_name, retailer_code, status_history (timestamp, status, label, note, days_in_status), plus the worked-out figures below.
- **Removed**: `dealer_info` apart from name and code (it carries mobile, email, GST number, dealer_otp, address and credit limits: IN-O5); `steps` (its fixed timeline has no APPROVED or Ready for Pickup step, the history is used), current_step, poll_interval_seconds; user ids inside history notes are replaced by "a user".
- **Added**: current_label, steps_completed, status_changes, current_status_since, days_in_current_status, days_since_placed, days_to_finish, is_cancelled, cancel_reason, status_label, is_ready_for_pickup, approved_on, days_to_approve, ready_for_pickup_on, collected_on, days_to_collect, days_waiting_for_pickup.
- **Notes**: IN-O4, IN-O5.

## New tools

`get_influencer_placed_order_totals` (above). No other order route exists for an influencer: there is no order detail route, so the list row (with its product lines) is the detail.

## Questions

| Question | Status | Tool |
|---|---|---|
| Orders I placed for my farmers | Tool | list_influencer_placed_orders |
| Orders of one farmer | Tool | list_influencer_placed_orders (farmer_id) |
| Which orders are ready for pickup / waiting longest | Tool | list_influencer_placed_orders (status Ready for Pickup; days_waiting_for_pickup) |
| Which orders are still open / overdue | Tool | list_influencer_placed_orders (status processing; is_overdue) |
| Orders last month / between dates | Tool | list_influencer_placed_orders (date_from, date_to) |
| Orders with product X | Tool | list_influencer_placed_orders (product) |
| How many orders did I place this month, how much value | Compute | get_influencer_placed_order_totals |
| Which farmer orders most | Compute | get_influencer_placed_order_totals (by_farmer) |
| How many kg of Urea did my farmers order | Compute | get_influencer_placed_order_totals (product) |
| Compare this month with last | Compute | get_influencer_placed_order_totals (compare_from, compare_to) |
| How many of my own purchases against farmer orders | Compute | get_influencer_placed_order_totals (placed_for) |
| Where is order X / has it been approved / when ready | Tool | get_influencer_placed_order_tracking |
| Orders per village or per retailer | Gap | rows carry no village; retailer is only an id (names appear in tracking only) |
| Farmer phone for an order | Skipped | never exposed |
| Commission on those orders | Combine | campaigns and wallet modules |

## Backend fixes

| Id | Impact | Status | Problem (file, line) | AI layer today |
|---|---|---|---|---|
| IN-O1 | Medium | Open | `order_service/router.py` ~1303: `status` defaults to `completed`, so "my orders" hides every open and cancelled order | the tool sends `all` unless the model asks otherwise |
| IN-O2 | High | Open | `router.py` `_fmt` (~155-218): the row sent to an influencer carries `farmer_mobile`, `delivery_details`, `dispatch_details` (delivery PIN, address, GPS, driver phone) | fields are whitelisted, none reach the model |
| IN-O3 | Medium | To verify | `router.py` ~1317: for an own purchase `customer_user_id` is the influencer, so `farmer_name`/`farmer_code` hold the influencer's own details | emptied, `placed_for` is `self` |
| IN-O4 | Medium | To verify | `service.py` ~304 `get_order_for_influencer` checks only `ordered_by`; the list also returns orders where `dealer_id` = influencer and requester INFLUENCER, which may not track | a 403 becomes a clean failure message |
| IN-O5 | High | Open | `repository.py` ~343 `get_dealer_info`: tracking returns the retailer's contact mobile and email, GST number, `dealer_otp`, address and credit limits to the influencer | only name and code are read; test asserts none reach the output |
| IN-O6 | Low | Open | `repository.py` ~1350 `print(...)` in the order-history query (debug output in production) | none |
| IN-O7 | Low | Open | `service.py` ~1292: tracking uses the FARMER timeline for any influencer order (right for pickup orders; an own purchase from a dealer would use the seller flow) | timeline comes from status history |

## Checklist

- [x] tools reworked, 1 new tool, role gates kept, names contain "influencer"
- [x] every page read in totals (cap 20 pages of 100, reported)
- [x] removed fields listed above
- [x] tests: `ai-layer/tests/tools/influencer/test_influencer_orders.py` (14), fixture `influencer_orders_fixture.py`
- [x] privacy asserted (mobile, delivery PIN, address, GST, dealer OTP, contact keys)
- [ ] `tools/influencer/TOOLS.md` rows: see `tools-md-rows.md` (lead merges)

## Offline question check

Run on the made-up fake backend (7 orders for 3 farmers plus one own purchase; 130 and 230 order sets for paging): totals, per-farmer spend, cancelled value, pickup waits, product quantity, compare period and tracking days all equal the plain-code answer. No WRONG found.
