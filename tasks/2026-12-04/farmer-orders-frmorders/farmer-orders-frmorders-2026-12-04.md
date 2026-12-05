# Farmer orders, invoices and returns (no menu code), 2026-12-04

The farmer portal has no menu modules (`tools/farmer/__init__.py`, `@farmer_tool(roles=("Farmer",))`), so the folder uses `frm` + the module name. Method: `tasks/MODULE_WORKFLOW.md`. Reference: `tasks/2026-12-01/dealer-orders-dlr006/`.

## 1. Goal and scope

Finish the farmer's purchase side: orders placed with retailers, the invoices issued for them, and the returns raised to the retailer. Every answer a farmer is likely to ask (what is ready to collect, how much did I spend or save, what do I still owe, was my return approved) comes from a tool as a worked-out field, not from adding rows.

In: the 8 tools of `ai-layer/tools/farmer/orders/tools.py` (all reworked) plus 5 new ones. Out: writes (checkout, cancel, reorder, return create/resubmit, payments), exports and PDFs, order audit logs, order analytics, cancellation reasons picker, return pickers (`/returns/warehouses`, `/returns/products`, `/returns/orders`), influencer routes (`/orders/influencer/...`), credit and debit notes (no farmer route: notes are only for the dealer network).

## 2. Base endpoint and auth

Mounts: `/orders` (order_service/router.py), `/orders/invoices` (invoice_router.py), `/returns` (returns_service/router.py), all under the backend base URL (`settings.base_url`). Header `Authorization: Bearer <farmer token>`. For org_type FARMER the backend replaces `org_id` with the caller's own `user_id`:

- Orders: `dealer_id == user_id AND requester_type IN (FARMER, INFLUENCER)`, or `customer_user_id == user_id AND parent_type == RETAILER` (counter orders a retailer placed for the farmer). get-order and tracking re-check `dealer_id == user_id`.
- Invoices: `dealer_id == user_id AND requester_type == FARMER`; detail and by-order re-check the same.
- Returns: `from_entity_id == user_id AND requester_type == FARMER`; the approver (`to_entity_id`) is the retailer.

What differs from the partner and dealer tools: the farmer is always the buyer (no direction), the seller is a retailer the lists never name, delivery is a pickup (Ready for Pickup, Collected, no dispatch or transit), a farmer pays up front (no credit line, no `credit_summary`), and the order carries coupon and reward-point discounts.

## 3 and 4. Endpoints (sorted by use) and tools before the rework

| Endpoint | Mark | Tool (before) |
|---|---|---|
| `GET /orders/order-summary` | Tool | `get_my_farmer_order_summary` |
| `GET /orders/list-orders` | Tool | `list_my_farmer_orders` (+ new `get_my_farmer_order_totals`) |
| `GET /orders/get-order/{order_id}` | Tool | `get_my_farmer_order` |
| `GET /orders/tracking/{order_id}` | Tool | `track_my_farmer_order` |
| `GET /orders/invoices/list` | Tool | `list_my_farmer_invoices` (+ new `get_my_farmer_invoice_totals`) |
| `GET /orders/invoices/{invoice_id}` | Tool | `get_my_farmer_invoice` |
| `GET /orders/invoices/summary` | Tool (new) | `get_my_farmer_invoice_summary` |
| `GET /orders/invoices/by-order/{order_id}` | Tool (new) | `get_my_farmer_invoice_by_order` |
| `GET /returns/list-returns` | Tool | `list_my_farmer_returns` (+ new `get_my_farmer_return_totals`) |
| `GET /returns/get-return/{return_id}` | Tool | `get_my_farmer_return` |
| `GET /orders/order-history` | Skipped | the same rows as `status=completed` on list-orders; the list tool takes that status |
| `GET /orders/analytics` | Skipped | trailing-30-day KPIs the totals tool gives for any period |
| `GET /orders/invoices/analytics`, `/{id}/available-credit-notes`, `/credit-notes/*`, `/debit-notes/*` | Skipped | issuer-side or dealer-network only (the invoice analytics scope is empty for a farmer) |
| `GET /orders/.../export`, `/{invoice_id}/export`, `/returns/export`, `/returns/{id}/export` | Skipped | file downloads |
| `GET /orders/audit-logs`, `/returns/audit-logs`, `/orders/cancellation-reasons`, `/returns/warehouses`, `/returns/products`, `/returns/orders*` | Skipped | network-wide audit, or create-form pickers (writes' helpers) |
| `POST /orders/checkout-order`, `customer-order`, `reorder`, `cancel`, `collect-order`, `PUT .../ready-for-pickup`, returns create/update/resubmit/attachments, invoice `payments` | Skipped | writes |
| `/orders/influencer/...`, `/returns/influencer/...` | Skipped | influencer-only |

## 5. Tool by tool

Common to the order tools: the backend `_fmt` sends 52 order fields plus `items` (24 fields a line) and, on get-order, `dealer_info` and `dispatch_warehouse_info`. Removed everywhere: **the farmer's own identity**, because every order carries the farmer as the buyer: `dealer_id` (the farmer's user id), `dealer_name`, `dealer_code`, `farmer_id`, `farmer_code`, `farmer_name`, `farmer_mobile` (phone), `ordered_by`, `fpo_*` (6 fields, FPO only), `contact_person_mobile`, `dealer_territory`, `dealer_credit_period`; **always empty or not used for a farmer**: `source_indent_id`, `closed_by`, `dispatch_details`, `progress` (the backend step list, see FO3), `territory`, `priority`, `requester_type`, `parent_type`, `orderedQuantity`; **internal or noise**: item `item_id`, `sku_id`, `image`, `sales_uom_id`, `redemption_request_id`.

### get_my_farmer_order_summary
- **Endpoint and inputs**: `GET /orders/order-summary`; no inputs. Also reads `list-orders` for APPROVED and Ready for Pickup (count only, `limit=1`) and every CANCELLED order (to value them).
- **Total fields from the backend**: 9 (total, sales_order, invoice, dispatch, in_transit, delivered, order_closed, collected, total_value).
- **Kept**: all 9. **Removed**: none.
- **Added**: pending_approval, in_fulfilment, completed, approved_ready_or_cancelled, completion_rate_pct, avg_order_value, status_share_pct (partner figures); approved, ready_for_pickup, cancelled, split_check, open_orders, cancel_rate_pct, cancelled_value, sales_value, avg_sales_order_value (from the extra reads).
- **Result in numbers**: 9 + 16 added.
- **Tool note**: `scan` (cancelled orders read), `status_names` worded for a pickup flow. If the extra reads fail, `note.split` says so.
- **Notes**: no date filter (use the totals tool). `dispatch` and `in_transit` are always 0 for a farmer. Before: only the 9 raw counts, so Ready for Pickup (the main waiting status) and CANCELLED had no count.

### get_my_farmer_order_totals (new)
- **Reason**: "how much did I spend this month / this year", "how much did I save", "which retailer" need every order, not a page.
- **Endpoint and inputs**: `GET /orders/list-orders`, every page (100 a page, cap 20 pages = 2,000 orders). Inputs: date_from, date_to, status, `retailer_id` (sent as the backend's `dealer_id`, which for a FARMER means the seller), product, compare_from, compare_to.
- **Kept per order read**: the list fields plus `partner_id` and the delivery date.
- **Added**: `sales` (orders, net_amount = spend, avg_order_value, amount_before_tax, discount, coupon_discount, points_discount, tax, cancelled_orders, cancelled_net_amount, cancel_rate_pct; cancelled orders are left out of spend and reported apart), open_orders, overdue_orders, by_status, by_month, by_payment_terms, `by_retailer` (retailers, top 10 by spend with name, orders, net_amount, open, ready_for_pickup, cancelled, last_order_on), by_product (top 15 by quantity, plus `matching`), `awaiting_pickup` (count, net_amount, oldest_days_waiting), collected, and `compare` (orders, net_amount, avg_order_value, discount, cancelled_orders, earlier_spend).
- **Tool note**: `scan` (orders_read, orders_matching, complete). Retailer names come from one get-order per top retailer.
- **Notes**: spend is the net amount including GST. A period is the day the order was placed.

### list_my_farmer_orders
- **Endpoint and inputs**: `GET /orders/list-orders`. Inputs: search (order number; the backend also matches the buyer's own name, so product text was wrong in the old description), status (also 'processing' and 'completed'), `retailer_id` (new), `product` (new, reads every page and filters here), date_from, date_to, sort_dir, skip, limit (25 when not given, the backend default is 10). Not exposed: `sort_by`, `territory`, `priority`, `requester_type`, `dealer_id` under that name.
- **Total fields from the backend**: 52 per order, 24 per line.
- **Kept (30 fields + 7 per line)**: order_id, order_number, order_status, created_at, updated_at, closed_at, expected_delivery_date, payment_terms, total_amount, product_discount, coupon_discount, coupon_code, points_discount, total_discount, tax_amount, net_amount, total_products, total_quantity, invoice_id, invoice_number; lines: product_name, category, ordered_qty, delivered_qty, unit_price, discount_percent, amount. **Before**: the shared `ORDER_LIST_FIELDS`, which kept the farmer's own name, `partner_id` and `seller_name` (always empty).
- **Removed**: see the common list above; also from the old list: `seller_name` (empty for a farmer, FO1), `dealer_name`, `farmer_name`, `fpo_name`, `territory`.
- **Added**: is_open, is_overdue, days_late, days_open, days_since_update (partner), status_label, `retailer_id` (the backend's `partner_id`, renamed), `retailer_name` (looked up: one get-order per retailer, at most 10), is_ready_for_pickup, days_waiting_for_pickup, is_collected. Note `page_totals`: orders, open, overdue, net_amount, by_status, ready_for_pickup, collected, total_discount, coupon_discount, points_discount.
- **Result in numbers**: 20 kept + 11 added (+ retailer_name) of 52; lines 7 of 24.
- **Notes**: `expected_delivery_date` is usually empty on a pickup order, so is_overdue is rarely true.

### get_my_farmer_order
- **Endpoint and inputs**: `GET /orders/get-order/{order_id}`; order_id.
- **Total fields from the backend**: 54 (52 + dealer_info + dispatch_warehouse_info), 24 per line. For a FARMER `dealer_info` is the RETAILER (the seller, from `partner_id`), not the farmer.
- **Kept (49 incl. added; lines 18)**: the list fields plus subtotal_amount, order_type, coupon_source, isShortDispatched, `invoice_details` (invoice_date, due_date, invoice_type), `delivery_details` (delivered_at, delivered_datetime, delivery_status, delivery_performance, auto_cancelled_at, auto_cancel_reason), lines add sku_code, uom, sales_qty, sales_uom_name, dispatched_qty, shortage_qty, discount_total, gst_rate, gst_amount, points_applied, condition.
- **Removed**: common list; also from `dealer_info` everything but the name and code (`mobile`, `email`, `gst_number`, `contact_person`, `company_address`, `credit_period`, `dealer_type`, `territory`: the retailer's contacts and tax data); from `dispatch_warehouse_info` the id; `invoice_details` billing_address, place_of_supply, gst; `delivery_details` delivered_address, received_by, mobile numbers, consent entries, `dealer_otp` (the delivery PIN, never exposed).
- **Added**: partner detail figures (is_open, is_overdue, days_late, days_open, days_since_update, qty_ordered/dispatched/delivered/shortage, dispatched_pct, delivered_pct, has_shortage, delivered_on_time, delivery_delay_days, days_to_deliver, discount_pct), the pickup flags, `retailer_name`, `retailer_code`, `pickup_warehouse` (name of the seller's warehouse the order is fulfilled from).
- **Notes**: the pickup address is not in the order (gap, see section 7).

### track_my_farmer_order
- **Endpoint and inputs**: `GET /orders/tracking/{order_id}`; order_id.
- **Total fields from the backend**: 12 (order_id, order_number, order_status, current_step, steps, status_history, dealer_info, created_at, updated_at, closed_at, poll_interval_seconds, is_terminal); history entry 5.
- **Kept**: order_id, order_number, order_status, is_terminal, created_at, updated_at, closed_at, status_history (timestamp, status, label, note, days_in_status).
- **Removed**: `current_step` and `steps` (the farmer timeline has Invoice before APPROVED and no cancelled branch, so `current_step` and `done` mislead: FO3), `poll_interval_seconds` (write-side hint), `dealer_info` except name and code (the retailer, with the phone left out), history `done` and `current`.
- **Added**: partner figures (current_label, steps_completed, status_changes, current_status_since, days_in_current_status, days_since_placed, days_to_finish, is_cancelled, cancel_reason), `retailer_name`, `retailer_code`, status_label, is_ready_for_pickup, days_waiting_for_pickup, approved_on, days_to_approve, ready_for_pickup_on, collected_on, days_to_collect.
- **Notes**: history notes have user ids replaced by "a user".

### get_my_farmer_invoice_summary (new)
- **Reason**: no count of invoices by status existed. `GET /orders/invoices/summary` (no `view`: a farmer has one side). Inputs: date_from, date_to.
- **Backend fields**: 6 (total, issue, paid, partial_paid, over_due, total_paid). **Kept**: 6. **Added**: unpaid, paid_pct, overdue_pct, status_share_pct.
- **Notes**: the backend flags overdue once a day (00:15), so an invoice just past due can still count as issued. Amounts owed: `get_my_farmer_invoice_totals`.

### list_my_farmer_invoices
- **Endpoint and inputs**: `GET /orders/invoices/list`. Inputs: status, search, `unpaid_only`, `past_due_only` (new: read every page, judge by the due date), date_from, date_to, sort_dir, skip, limit (25). Not exposed: `view` (dealer tabs), `dealer_id`, `payment_mode`, `sort_by`.
- **Total fields from the backend**: 33 per invoice.
- **Kept (20)**: invoice_id, invoice_number, order_id, order_number, invoice_date, due_date, payment_terms, subtotal_amount, discount_amount, tax_amount, total_amount, paid_amount, credited_amount, settled_amount, balance_amount, status, status_label, is_overdue, payment_method, created_at.
- **Removed**: `dealer_name`, `dealer_code` (always empty: no dealer_master row for a farmer, FO2), `dealer_mobile` (phone), `gst_number`, `billing_address` (the farmer's own), `seller_name`, `seller_code` (empty for a farmer, FO1), `seller_type`, `credit_summary` (always null), `requester_type`, `parent_type`, `updated_at`, `items` (empty on the list), `payments` (kept only inside the scans).
- **Added (10)**: is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes, days_to_pay. Note `page_totals`: invoices, total_amount, outstanding, past_due, past_due_amount, past_due_but_not_flagged_overdue, by_status.
- **Result in numbers**: 20 kept + 10 added of 33.

### get_my_farmer_invoice
- **Endpoint and inputs**: `GET /orders/invoices/{invoice_id}`; invoice_id. Backend sends the detail allow-list (26 fields) plus `items`, `payments`, `credit_notes`.
- **Kept (30 incl. added)**: number, order_number, dates, payment_terms, amounts, status, `items` (10), `payments` (5), `credit_notes` (3).
- **Removed**: dealer_name, dealer_code, dealer_mobile, gst_number, billing_address (the farmer's own details), credit_summary (null for a farmer), requester_type, parent_type; line `item_id`, `sku_id`, `hsn_code` kept as hsn_code, uom; payment `payment_id`.
- **Added**: the 10 flags plus qty_ordered, qty_billed, has_short_billing, line_count.
- **Notes**: the seller is not named on a farmer's invoice (FO1); get_my_farmer_order names the retailer for the same order.

### get_my_farmer_invoice_by_order (new)
- **Reason**: "has order X been paid" with an order id. `GET /orders/invoices/by-order/{order_id}`; ownership is checked as for the detail. Same fields as the list plus lines and payments, same worked-out figures as the detail.

### get_my_farmer_invoice_totals (new)
- **Reason**: "how much do I owe", "how much is overdue" need every invoice. `GET /orders/invoices/list`, every page (cap 2,000). Inputs: date_from, date_to, status, compare_from, compare_to.
- **Added**: invoices (count, invoiced, avg_invoice_value, tax, discount, paid_in_cash, settled_by_credit_notes, collection_rate_pct), unpaid (count, outstanding), past_due (count, amount, not_yet_flagged_overdue, oldest_days_overdue), aging by bucket, avg_days_to_pay, by_status, by_month, by_payment_mode, compare. The partner `by_dealer` is dropped (one buyer: the farmer).

### list_my_farmer_returns
- **Endpoint and inputs**: `GET /returns/list-returns`. Inputs: search, status, return_reason, `return_mode` (new), `product` (new), date_from, date_to (made inclusive: the backend reads date_to as midnight, PR2), skip, limit (25). The two new filters read every page. Not exposed: `requester_type`, `sort_by`, `sort_dir`.
- **Total fields from the backend**: 38 per return (items 14).
- **Kept (26 incl. added; lines 9)**: return_id, return_number, return_reason, return_mode, status, retailer_name, order_id, invoice_id, total_quantity, total_amount, total_products, remarks, rejection_reason, approved_by_name, approved_on, created_on; lines: product_name, category_name, batch_number, expiry_date, quantity, unit_price, total_amount, damage_type, damage_severity.
- **Removed**: return_type, from_entity_id (the farmer's id), to_entity_id (retailer id), `dealer_name`, `dealer_code`, `dealer_type`, `dealer_location` (always empty, the farmer has no dealer row: FO2), `partner_name` and `partner_code` (kept only as `retailer_name`), warehouse ids, indent_id, delivery_id, grn_id, purchase_order_id, approved_by, created_by, created_by_name (the farmer), requester_type, parent_type; line ids, sku_id, item_code, pack_size, remarks.
- **Added**: retailer_name (from `partner_name`), is_open, is_waiting_for_decision (the retailer has not decided), days_since_raised, days_waiting, decision, decided_on, days_to_decision, item_count, attachment_count, has_evidence. Note `page_totals`: returns, units, value, waiting, by_status, by_reason.

### get_my_farmer_return
- **Endpoint and inputs**: `GET /returns/get-return/{return_id}`; return_id.
- **Kept (33 incl. added)**: the list fields, lines with item_code, pack_size, remarks, `status_history` (status, remarks, changed_on), `attachments` (file_name, uploaded_on), `credit_note` (number, amount, status).
- **Removed**: as the list; also history `changed_by_name` (the farmer's own name) and attachments `uploaded_by_name`, file paths.
- **Added**: the list figures plus submitted_on, current_status_since, days_in_current_status, highest_damage_severity, damage_types, batch_count, has_credit_note.

### get_my_farmer_return_totals (new)
- **Reason**: "how many returns did I raise", "how much value was approved". `GET /returns/list-returns`, every page. Inputs: date_from, date_to, return_reason, status, product, compare_from, compare_to.
- **Added**: the partner return summary (returns, not_counted, waiting_for_decision, decisions, by_status, by_reason, by_mode, by_month, by_damage_severity_units, by_product, by_category, by_order with the order numbers of the top ones) with `by_retailer` in place of by_dealer. Only submitted, approved and completed returns are counted; drafts, rejected and cancelled are reported apart.

## 7. Questions and the check

Checked offline (`tests/tools/farmer/test_farmer_orders.py`, 26 tests, fake backend `tests/fixtures/farmer/orders.py`, 130 orders over two pages, 3 retailers; the answer is worked out in plain code from the same data and compared). Result: all pass, none wrong.

| Question | Status | Tool |
|---|---|---|
| What did I order? / my orders last month / orders from retailer X | Tool | list_my_farmer_orders |
| Which orders are ready for pickup, and how long have they waited? | Tool | list_my_farmer_orders (status) / get_my_farmer_order_summary (count) / track (days) |
| How many orders do I have by status (incl. approved, ready, cancelled)? | Tool | get_my_farmer_order_summary |
| How much did I spend this month / year / against last month? | Compute | get_my_farmer_order_totals |
| How much did I save with coupons and reward points? | Compute | get_my_farmer_order_totals (sales.coupon_discount, points_discount) |
| Which retailer do I buy from most? | Combine | get_my_farmer_order_totals (by_retailer) |
| How many bags of Urea did I buy? | Compute | get_my_farmer_order_totals (product) |
| Orders containing Urea | Tool | list_my_farmer_orders (product) |
| What is in order X, what did coupon Y save? | Tool | get_my_farmer_order |
| Where is order X, was it approved, when was it ready, why cancelled? | Tool | track_my_farmer_order |
| How many invoices are unpaid? | Tool | get_my_farmer_invoice_summary |
| What do I owe / what is overdue? | Compute | get_my_farmer_invoice_totals |
| My unpaid / overdue invoices | Tool | list_my_farmer_invoices (unpaid_only, past_due_only) |
| Invoice of order X, is it paid? | Tool | get_my_farmer_invoice_by_order |
| Show invoice X in full | Tool | get_my_farmer_invoice |
| My returns, was it approved, why rejected? | Tool | list_my_farmer_returns / get_my_farmer_return |
| How much did I return / how many approved? | Compute | get_my_farmer_return_totals |
| Which retailer billed this invoice? | Gap | not on a farmer's invoice (FO1); the order of the invoice names its retailer |
| Where do I collect an order (address, timings)? | Gap | the order has only the warehouse name (`pickup_warehouse`); no address route for a farmer |
| Pay an invoice, cancel an order, raise a return, reorder | Skipped | writes |

## 8. Backend fixes

| Id | Impact | Status | Problem |
|---|---|---|---|
| FO1 | Medium | Open | The seller is never named for a farmer on the lists: `order_service/router.py` `_sellers_map` and `include_seller_info` only run for RETAILER, and `invoice_router.py` `SELLER_INFO_ORG_TYPES = (RETAILER, SUB_DEALER, DEALER)` leaves FARMER out. A farmer sees `partner_id` only. The AI layer names the retailer from one get-order per retailer (up to 10 calls a list); invoices stay unnamed. Fix: add FARMER to both (the retailer's name only). |
| FO2 | Low | Open | A farmer's rows carry the farmer's OWN name as `dealer_name` on orders (and a null `dealer_name` on invoices and returns, no dealer_master row), plus `farmer_mobile`, `dealer_info.mobile/email/gst_number` of the retailer on get-order and tracking. Nothing here is the seller. Fix: for FARMER send the retailer in `seller_*` and leave the farmer's own contact out. The AI layer drops all of it. |
| FO3 | Medium | Open | `OrderService.get_order_tracking` `farmer_timeline` lists Invoice before APPROVED and has no branch for a cancelled or influencer order, while the real flow is Sales Order Created, APPROVED, Invoice, Ready for Pickup, Collected (`ready-for-pickup` is "Invoice -> Ready for Pickup"). `current_step`/`done` are wrong for an APPROVED order. The AI layer ignores `steps` and uses `status_history`. Same in `PROGRESS_STEPS` on the order row (`progress`). |
| FO4 | Medium | Open | The summary has no counter for APPROVED, Ready for Pickup or CANCELLED, and `total_value` includes cancelled orders (same as the partner and dealer, PO/DO). Ready for Pickup is the main waiting status for a farmer. The AI layer reads them from the list. |
| FO5 | Low | Open | No totals route for a farmer (spend, savings, outstanding by period): the AI layer reads every page (cap 2,000 orders or invoices). A server-side totals route would be exact and cheaper. |
| FO6 | Low | To verify | Invoice scope for a FARMER needs `InvoiceMaster.requester_type == 'FARMER'` while the order scope also takes `INFLUENCER` orders and orders where the farmer is only `customer_user_id` (counter orders). An influencer-placed or counter order can be in the farmer's list with no invoice in the invoice list. |
| FO7 | Low | Open | `date_to` on `/returns/list-returns` compares a timestamp with midnight, so a return raised on `date_to` is left out (partner PR2). The tool sends the next day. Orders and invoices widen the day correctly. |
| FO8 | Low | Open | The `search` of list-orders also matches the buyer's own name (the farmer), which is every order. Only the order number is useful; there is no product search server-side, so the tool filters after reading. |

## 9. Checklist and result

- Tools reworked: 8; added 5 (13 in the file). Tests: `tests/tools/farmer/test_farmer_orders.py` (26 pass, including a privacy check that no phone, email, GST, address, name or user id of the farmer or the retailer reaches the output). `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` and `tests/tools/farmer/test_farmer_tools.py` pass. `python -c "import tools"` works.
- Shared test broken, not edited: `tests/tools/test_order_list_fields.py::test_all_six_order_list_tools_use_a_field_list` asserts `fields=ORDER_LIST_FIELDS` in `tools/farmer/orders/tools.py` (farmer now uses `FARMER_ORDER_LIST_FIELDS`), and `test_every_order_list_tool_returns_the_slim_row` expects the old shared slim row (items with three fields, a note of two entries) for `list_my_farmer_orders`. The lead should drop `farmer` from the first list and point the second at another tool or update it.
- Needs from shared helpers (worked around, not edited): `partner/order_scan.scan_orders` raises on a reply with no list of rows, so `orders.py` wraps it (`scan_orders` there returns a failure instead); `partner/order_totals.summarise` groups by `dealer_name`, so the farmer totals strip that name and build `by_retailer` themselves; `partner/return_totals.summarise_returns` is fed the retailer as `dealer_name` and the key is renamed.
- Open: no field-by-field counts against a real farmer's rows (counts come from the backend code); retailer names cost one extra call per retailer on every order list.
