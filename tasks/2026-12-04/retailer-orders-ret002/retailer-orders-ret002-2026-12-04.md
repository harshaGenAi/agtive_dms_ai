# Retailer orders (RET002): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors dealer orders (`tasks/2026-12-01/dealer-orders-dlr006/`) and partner orders (PRT011), and borrows the pickup flow of `tasks/2026-12-04/farmer-orders-frmorders/`. Helpers reused: partner `order_metrics`, `order_totals`, `order_scan`; new in `tools/retailer/`: `retailer_orders_metrics.py` (direction, labels, field lists, flags), `retailer_orders_totals.py` (reads every page of the customer-order route, totals); `retailer_support_metrics.safe_scan` (wraps `scan_orders`, which raises on a reply with no rows).

## 1. Goal and scope
Every question a retailer asks about the orders it PLACED with its supplier (bought) AND the orders farmers, influencers and walk-in customers placed AT it (sold, a pickup flow). Writes (approve, invoice, ready-for-pickup, collect, cancel and the rest) are out.

## 2. Base endpoint
`{BASE}/api/v1/orders/...` (order_service), Bearer user token.

## 3. What differs for a retailer (checked in `order_service/router.py`, `repository.py`, `service.py`)
- **list-orders, order-summary, analytics (`_scope_conditions`, repository 1549/1784)** for RETAILER: `dealer_id = own AND requester_type = RETAILER`: purchases only. Farmer orders at the retailer never appear there.
- **`/orders/retailer-parent-orders`**: `parent_type = RETAILER AND partner_id = own org`. The old file docstring said it lists orders across all retailers with no org filter. The repository now scopes it ("Unscoped, every Retailer listed every other Retailer's orders" is the fixed bug), so it is exposed. Response is a nested envelope: `{"data": {"data": rows, "total", "summary"}}`, limit at most 100, filters only `search` and `status`, no date filter. Walk-in manual orders (requester_type CUSTOMER) are in it too.
- **get-order and tracking** (`_check_ownership`): the buyer (`dealer_id = me`) or the seller (`partner_id = me`) may read it, so both directions work with one id.
- Rows for a RETAILER caller carry `seller_name`, `seller_code`, `seller_type` (the handoff said the partner tools dropped seller_*; they are filled here and kept).
- **`direction`**: bought (requester_type RETAILER) or sold. Tracking has no requester_type; direction there is bought when `dealer_info.dealer_type` is RETAILER (the buyer is the retailer itself), otherwise sold. Customer orders follow the pickup states: Sales Order Created (waiting for my approval), APPROVED, Invoice, Ready for Pickup, Collected, CANCELLED, Order Closed. `status_label` words each status for the way the order goes (for a purchase "Invoice" is "Invoiced"; the backend's "Approved by Retailer" wording is not used).
- **Privacy findings:** `get-order` and tracking send `dealer_info` with mobile, email, GST, address and `dealer_otp` (the delivery PIN); rows send `farmer_mobile`; and for a walk-in (CUSTOMER) order the backend writes the customer's PHONE into `dealer_code`. None of these is kept. `delivered_address` is dropped. The partner detail list (`dealer_info` with mobile, email, gst_number, company_address) is NOT reused for this reason (OR1).

## 4. Endpoints
| Route | Status |
|---|---|
| GET /orders/order-summary | Tool `get_retailer_order_summary` |
| GET /orders/list-orders | Tools `list_retailer_orders`, `get_retailer_order_totals` |
| GET /orders/get-order/{id} | Tool `get_retailer_order` |
| GET /orders/tracking/{id} | Tool `get_retailer_order_tracking` |
| GET /orders/retailer-parent-orders | New tools `list_retailer_customer_orders`, `get_retailer_customer_order_totals` |
| GET /orders/analytics | Skipped here (purchases scope; the totals tool answers the same; Todo if wanted) |
| GET /orders/order-history | Skipped: list-orders with status covers it |
| GET /orders/audit-logs, /orders/analytics/export, /orders/export | Skipped: network-wide audit / binary |
| GET /orders/cancellation-reasons | Skipped: dropdown list |
| GET /orders/my-products | In catalog.py (agent C) |
| /orders/farmer..., /orders/influencer..., checkout-order, B2C cart routes | Skipped: other portals |
| PUT approve, create-invoice, dispatch-order, in-transit, ready-for-pickup, collect-order, deliver-order, close-order, cancel; POST reorder, create manual order | Skipped: writes (ready-for-pickup, approve and collect are the retailer's own pickup actions) |

## 5. Tools before the rework
Four pass-through tools: `get_retailer_order_summary`, `list_retailer_orders` (shared ORDER_LIST_FIELDS), `get_retailer_order`, `get_retailer_order_tracking` (raw, 54 fields, with unmasked `dealer_info`).

## 6. Tool by tool
- **`get_retailer_order_summary`**: backend 9 fields (total, sales_order, invoice, dispatch, in_transit, delivered, order_closed, collected, total_value). Added: pending_approval, in_fulfilment, completed, approved_ready_or_cancelled, completion_rate_pct, avg_order_value, status_share_pct, then the three statuses it lacks (approved, ready_for_pickup, cancelled via three extra reads), split_check, open_orders, cancel_rate_pct, cancelled_value, sales_value, avg_sales_order_value; plus `customer_orders` (the backend's own six counts for orders customers placed at the retailer, one limit-1 read). Purchases only in the top level; the note says so.
- **`list_retailer_orders`** (purchases): inputs before: search, territory, status, priority, dates, sort, paging. New: `supplier`, `payment_terms`, `product` (these read every page; total exact); default page 25 (was 10); status accepts 'processing' / 'completed' (backend feature). Backend row about 60 fields. Kept: order id/number/status, created/updated/closed, expected delivery, priority, requester_type, parent_type, source_indent_id, seller_name/code/type (re-added), territory, payment_terms, total/discount/coupon/points/total_discount/tax/net amounts, total_products, total_quantity, isShortDispatched, invoice id/number, items (name, category, ordered/dispatched/delivered/short qty, unit price, discount %, amount). Added: direction, status_label, is_open, is_overdue, days_late, days_open, days_since_update; note page_totals incl. by_supplier. Removed: partner_id, dealer_id/code/name/territory/credit_period (= the retailer itself), farmer_*, fpo_* (not for purchases), ordered_by, order_type (always B2B), invoice_details, dispatch_details, delivery_details (in get-order), progress, closed_by, item ids/sku/image/uom/gst/points/redemption (internal or detail only), coupon_source.
- **`get_retailer_order`** (either direction): partner detail list rebuilt: dropped dealer_info, dispatch_warehouse_info (id), partner/dealer/farmer/fpo ids, farmer_mobile, fpo contact, closed_by, delivered_address; kept the amounts, items (incl. dispatched, delivered, short, sku_code, uom, gst), invoice/dispatch/delivery blocks (named subfields), coupon_code; added direction, status_label, buyer_name, buyer_type (sold), seller_name/code/type (bought), pickup_warehouse (name only), the partner detail figures (qty totals, delivered_pct, has_shortage, delivered_on_time, delay days, days_to_deliver, discount_pct) and, for sold, is_awaiting_my_approval, is_ready_for_pickup, days_waiting_for_pickup, is_collected.
- **`get_retailer_order_tracking`** (either direction): status history with days_in_status, the partner figures (current_label, steps_completed, current_status_since, days_in_current_status, days_since_placed, days_to_finish, is_cancelled, cancel_reason), direction, status_label; for sold also approved_on, days_to_approve, ready_for_pickup_on, collected_on, days_to_collect, days_waiting_for_pickup. Removed: `steps`, `current_step` (fixed timeline with no APPROVED / Ready for Pickup step; wrong for these orders), dealer_info (contact data and delivery PIN), poll_interval_seconds, who did each step.

## 7. New tools
- **`get_retailer_order_totals`** (purchases, every page, capped, cap said in note.scan): orders, net amount, average, discount, tax, cancelled and rate, open and overdue, by status, month, payment terms, by_supplier (top 10), by_product (top 15 + the asked one); status filter, `supplier`, compare period.
- **`list_retailer_customer_orders`** (new route): rows with buyer_name, buyer_type (Farmer, Influencer, Walk-in customer), status_label, amounts, items and pickup flags; inputs search, status, buyer, buyer_type, awaiting_my_approval, ready_for_pickup, min_days_waiting, product, dates (all but search/status read every page); note backend_summary. Reason: farmer orders were unreachable before (the old tool skipped the route), and the pickup flow is the retailer's main sales workflow.
- **`get_retailer_customer_order_totals`**: sales, pickup position (awaiting approval, approved, invoiced, ready for pickup with value and oldest wait, collected and rate), by status, month, buyer type, buyer (top 10), product; compare period.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| How many of my purchase orders are in transit / delivered? | Tool | order summary |
| Orders I placed that are not yet delivered | Tool | list_retailer_orders status=processing |
| Orders from supplier X / for product Y | Tool | list supplier, product |
| What did I buy this month, from whom, how much Urea | Compute | order totals |
| This month against last (purchases) | Compute | order totals compare |
| What is in order X, was it late | Tool | get_retailer_order |
| Where is my order / how long in this status / why cancelled | Tool | tracking |
| Farmer orders waiting for my approval | Tool | customer orders awaiting_my_approval |
| Which farmer orders are ready for pickup and for how long | Tool | customer orders ready_for_pickup, min_days_waiting |
| Orders from farmer X | Tool | customer orders buyer |
| How much did farmers buy from me this month / my best customers / units of Urea sold | Compute | customer order totals |
| How many customer orders were collected / cancelled | Compute | customer order totals pickup, sales |
| When did the farmer collect order X | Tool | tracking collected_on |
| Bought against sold, in one answer | Combine | order summary (both counts) or the two totals tools |
| Delivery date promised to a farmer | Tool | customer orders expected_delivery_date |
| Order analytics (weekly trend, indent vs order) | Gap | analytics route skipped (OR5) |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| RO1 | High | Open | `get_dealer_info` sends mobile, email, GST, address and `dealer_otp` (delivery PIN) in `dealer_info` on get-order and tracking, and `farmer_mobile` on every order row. Anything not stripped by the AI layer reaches the user's screen. |
| RO2 | High | Open | For a walk-in (CUSTOMER) order `_fmt` writes the customer's phone into `dealer_code`. |
| RO3 | Medium | Open | `/orders/retailer-parent-orders` has no date, buyer, product or status-group filter and a nested envelope (`data.data`); each question needs a full read. |
| RO4 | Medium | Open | `/orders/order-summary` has no buckets for APPROVED, Ready for Pickup and CANCELLED (three extra reads); the customer-order summary lacks Invoice and Order Closed. |
| RO5 | Medium | Open | No analytics for a retailer's sales to customers; `/orders/analytics` is purchases only. |
| RO6 | Low | Open | Tracking has no `requester_type`, so direction there is inferred from `dealer_info`. |
| RO7 | Low | Open | Tracking `steps` and `current_step` do not match the order flow (farmer_timeline is chosen only for org_type FARMER). |
| RO8 | Low | Open | Shared `scan_orders` raises on a reply with no rows; wrapped by `safe_scan`. |

## 10. Checklist and result
- 4 reworked + 3 new tools. Tests `tests/tools/retailer/test_retailer_orders.py` (11 pass): both directions, supplier/product filters, purchase totals against plain code, customer list flags, filters, customer totals against plain code (including by buyer, buyer type, product with cancelled left out), compare, summary with both flows, detail and tracking privacy (phone, GST, PIN, email, address, walk-in phone), empty and odd replies.
- Shared tests: `tests/tools/test_order_list_fields.py` now fails for retailer (it asserts `fields=ORDER_LIST_FIELDS` in `tools/retailer/orders/tools.py`; the tool uses its own field lists). The lead must update that test.
