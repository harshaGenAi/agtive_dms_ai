# FPO orders, invoices and indents (no menu code)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Twins: `tasks/2026-12-04/farmer-orders-frmorders/`, `retailer-orders-ret002/`, `retailer-indents-ret007/`, `tasks/2026-12-01/dealer-orders-dlr006/`, `dealer-indents-dlr004/`, `partner-indent-stock-prt005/`.

Code: `ai-layer/tools/fpo/orders/tools.py` (16 tools), `fpo_orders_metrics.py` (field lists, flags), `fpo_orders_totals.py` (totals, fulfilment), `fpo_orders_scan.py` (page reading, supplier lookup). Tests: `ai-layer/tests/tools/fpo/test_fpo_orders.py` (168 cases), fixture `ai-layer/tests/fixtures/fpo/orders.py`.

## 1. Goal and scope

What the signed-in FPO bought from its supplier: the purchase indents it raised from its cart, the orders made from them, and the invoices the supplier raised to it. Counts, lists, one record, delivery tracking, totals, and how much of each indent has arrived. **Out:** every write (reorder, cancel, fpo-checkout, accept or reject a changed indent), exports, the seller-side and approver routes, other portals' routes.

## 2. Base endpoint

`{BASE}/api/v1/orders/...` (order_service router and invoice_router, invoices under `/orders/invoices`), `{BASE}/api/v1/indents/...` (indent_service router). Header `Authorization: Bearer <the signed-in user's token>`. No id comes from the login: for `org_type == FPO` each router replaces `org_id` with the caller's own `user_id` (`order_service/router.py` `_org` + the `if org_type in ("FARMER","FPO","INFLUENCER")` line in each route; `invoice_router._org`; `indent_service/router._org`).

## 3. What an FPO is in the backend (checked, not assumed)

- **Always the buyer.** Orders: `dealer_id = the FPO's user_id and requester_type = FPO` (`repository.list` and `_scope_conditions`). Invoices: `dealer_id = user_id and requester_type = FPO` (`invoice_repository._scope_query`). Indents: `dealer_id = user_id and requester_type = FPO` (`indent repository.list`, `_scope_conditions`). `order._check_ownership` lets the buyer or the seller read an order, so a caller-supplied order id of another org is refused.
- **Nothing is sold by an FPO.** `MANUAL_ORDER_SELLER_TYPES = (PARTNER, DEALER, SUB_DEALER, RETAILER)`; `fpo_service/router.py` has no order, indent or invoice route (members, groups, join requests, tax and address details only). So the farmers' orders "through the FPO" do not exist as orders: no `parent_type FPO` order is ever made and the FPO's members' purchases are their own farmer orders at retailers. There is no sold side, so `direction` is always `bought` (orders, indents) or `received` (invoices).
- **The supplier** is a Partner (a verified FPO) or a Dealer (an unverified one): `create_fpo_indent_from_cart` sets `parent_type` (PARTNER or DEALER) and `parent_id` (the partner code or the dealer's id); `create_from_indent` copies them to the order as `partner_id` and `parent_type`; invoices carry `partner_id` and `parent_type`.
- **Indent flow.** Raised from the cart with no stock check (`approved_qty` starts at 0) as `Pending`. The supplier approves (`Approved`), partly approves (`Partially Approved`), rejects, or sends back changed quantities (`Pending Dealer Response`: the FPO must accept, which makes it `Modified`, or reject). The FPO may cancel until the supplier approves (`FPO_CANCELLABLE_STATUSES = Pending, Pending Dealer Response, Modified`). Approval makes the order at once (`create_from_indent`, status `Sales Order Created`, `source_indent_id`, quantity = approved quantity). `complete_if_fulfilled` moves the indent to `Completed` when every non-cancelled order from it is Delivered / Collected / Order Closed with no shortage (`backfill_fpo_indent_completed.py` does the same for old rows).
- **Delivery ships to the FPO** (dispatch, in transit, delivered, closed). `ready_for_pickup` and `collect_order` refuse an FPO order, so there is no pickup step. Delivery is confirmed with the FPO's own PIN (`FpoDetails.delivery_otp`), never exposed here. The delivered and short quantities are set per line at delivery.
- **Money.** The FPO buys prepaid with no credit line (`credit_summary` is forced to `None`), `payment_terms` is never set, and the due date is the invoice date plus `DEFAULT_PAYMENT_TERM_DAYS`. Invoices show GST as CGST + SGST for an FPO.

## 4. Backend endpoints (what an FPO gets)

| Screen | Method and path | Status |
|---|---|---|
| Orders: KPI | `GET /orders/order-summary` (no date filter, no APPROVED / CANCELLED counts) | Tool (`get_my_fpo_order_summary`, plus list-orders for APPROVED and CANCELLED) |
| Orders: list | `GET /orders/list-orders` (search, status, priority, date, sort; `dealer_id`, `territory`, `requester_type` ignored or never meaningful) | Tool (`list_my_fpo_orders`) |
| Orders: history | `GET /orders/order-history` (same rows, completed only) | Tool (`list_my_fpo_order_history`) |
| Order detail | `GET /orders/get-order/{id}` | Tool (`get_my_fpo_order`) |
| Order tracking | `GET /orders/tracking/{id}` | Tool (`get_my_fpo_order_tracking`) |
| Order totals | none (list read page by page) | Tool, new (`get_my_fpo_order_totals`) |
| Invoices: KPI | `GET /orders/invoices/summary` | Tool, new (`get_my_fpo_invoice_summary`) |
| Invoices: list | `GET /orders/invoices/list` (`view` is for Dealer / Sub-Dealer tabs; `dealer_id` not exposed) | Tool (`list_my_fpo_invoices`) |
| Invoice detail | `GET /orders/invoices/{id}` (allow-listed detail + credit notes) | Tool (`get_my_fpo_invoice`) |
| Invoice totals | none (list read page by page) | Tool, new (`get_my_fpo_invoice_totals`) |
| Indents: KPI | `GET /indents/indent-summary` (date filter) | Tool (`get_my_fpo_indent_summary`) |
| Indents: list | `GET /indents/list-indents` | Tool (`list_my_fpo_indents`) |
| Indent detail | `GET /indents/get-indent/{id}` | Tool (`get_my_fpo_indent`) |
| Indent totals | none | Tool, new (`get_my_fpo_indent_totals`) |
| Indent fulfilment | none (indents joined to the orders made from them) | Tool, new (`get_my_fpo_indent_fulfilment`) |
| Indent audit trail | `GET /indents/audit-logs` (scoped to the FPO's indents by `list_indent_ids`) | Tool, new (`list_my_fpo_indent_audit_logs`) |
| Invoice by order | `GET /orders/invoices/by-order/{order_id}` | Skipped: the order row carries `invoice_id` and `invoice_number`; the list takes the number |
| Order analytics | `GET /orders/analytics` (own scope works for an FPO) | Skipped: the totals tool answers the same, with the supplier split |
| Invoice analytics, financial audit log | `GET /orders/invoices/analytics`, `/orders/invoices/audit-logs` | Skipped: scoped to what the caller *issued*, so empty for an FPO (FPO-O8) |
| Order audit logs | `GET /orders/audit-logs` | Skipped: network-wide (partner view) |
| Exports | `/orders/export`, `/orders/invoices/export`, `/{id}/export`, analytics exports, `/indents/export`, `/{id}/export` | Skipped: files |
| Writes | `POST /orders/reorder/{id}`, `PUT /orders/cancel/{id}`, `POST /indents/fpo-checkout`, `fpo-checkout/preview`, `DELETE /indents/cancel-indent/{id}`, `PUT dealer-accept`, `reject-indent` (an FPO is a requester) | Skipped: writes |
| Seller / approver routes | approve, create-invoice, dispatch, in-transit, deliver, close, ready-for-pickup, collect (collect refuses an FPO order), `retailer-parent-orders`, `my-products`, manual-order pickers, record payment, approve / partial-approve / respond indent | Skipped: other portals' routes |
| Indent pickers and analytics | `/indents/analytics` (Dealer, Sub-Dealer, Retailer), `my-partners`, `my-parents`, `all-parents`, `parent-products`, `my-children`, `child-products`, `partner-products` | Skipped: not an FPO screen (the FPO shops through the catalog and cart, FPO catalog module) |
| Credit and debit notes, returns | `/credit-notes/...`, `/debit-notes/...`, `/returns/...` (the return scope includes FPO) | Not in this module: see the gaps (section 9) |

## 5. Tools before the rework (10)

`get_my_fpo_order_summary`, `list_my_fpo_orders`, `list_my_fpo_order_history`, `get_my_fpo_order`, `get_my_fpo_order_tracking`, `list_my_fpo_invoices`, `get_my_fpo_invoice`, `get_my_fpo_indent_summary`, `list_my_fpo_indents`, `get_my_fpo_indent`. All passed the raw backend payload through (orders: ORDER_LIST_FIELDS with the FPO's own name and a `partner_id`; the detail, tracking, invoice and indent tools returned every field including the FPO's phone, GST number, address and the supplier's stock), 10 rows by default, no totals.

## 6. Tool by tool

Common rules. A list tool asks for 25 rows when the model gives no limit. Filters the backend cannot do (supplier name, product, flags) make the tool read every matching row (up to 20 pages of 100, 2,000 rows) and filter here; the note says `scan.complete` and, when the cap is hit, how many of how many were read. A reply with no rows or of an odd shape reads as zero rows (partner `scan_orders` raises on one; `fpo_orders_scan.scan` wraps the retailer's non-raising reader). **Supplier** (`supplier_name`, `supplier_code`, `supplier_type`) is added to every order, invoice and indent row: for an indent it is `parent_name`, `parent_code`, `parent_type`; for an order it is looked up from its `source_indent_id`; for an invoice from its order number (FPO-O1, FPO-O2). If the lookup cannot be read the supplier stays empty and the note says so; the tier still comes from the row's own `parent_type`.

### 6.1 `get_my_fpo_order_summary` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/order-summary`; no inputs (the backend has no date filter). Also `list-orders status=APPROVED limit=1` and a scan of `status=CANCELLED`.
- **Total fields from the backend:** 9 (total, sales_order, invoice, dispatch, in_transit, delivered, order_closed, collected, total_value).
- **Kept:** all 9.
- **Removed:** none.
- **Added after processing:** pending_approval, in_fulfilment, completed, approved_ready_or_cancelled, completion_rate_pct, avg_order_value, status_share_pct; from the extra reads approved, ready_for_pickup (always 0 for an FPO), cancelled, split_check, open_orders, cancel_rate_pct, cancelled_value, sales_value, avg_sales_order_value.
- **Result in numbers:** 9 kept + 7 + 7 added.
- **Tool note:** status_names, total_value_basis, scope (an FPO sells no orders; collected stays 0), the cancelled scan.
- **Notes:** FPO-O6 (the summary has no APPROVED or CANCELLED count and no date filter).

### 6.2 `list_my_fpo_orders` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/list-orders`: search (order number or indent id), status, priority (new), date_from, date_to, sort_by (new), sort_dir, skip, limit (default 25). New client filters: supplier, product, on_the_way_only, overdue_only. Not exposed: `dealer_id` (the FPO itself), `territory` (never set), `requester_type` (always FPO).
- **Total fields from the backend:** 53 per order, 24 per line.
- **Kept (22):** order_id, order_number, order_status, created_at, updated_at, closed_at, expected_delivery_date, priority, source_indent_id, total_amount, discount_amount, coupon_discount, points_discount, total_discount, tax_amount, net_amount, total_products, total_quantity, isShortDispatched, invoice_id, invoice_number, items (product_name, category, sales_qty, sales_uom_name, ordered_qty, dispatched_qty, delivered_qty, shortage_qty, unit_price, discount_percent, amount).
- **Removed (31 on the order):** the FPO's own details, left out for privacy and because they are the buyer: dealer_name, dealer_code, farmer_id, farmer_code, farmer_name, farmer_mobile, fpo_id, fpo_code, fpo_name, fpo_contact_person, contact_person_mobile (the backend fills the farmer_* group with the FPO's own name and phone, FPO-O7). Internal ids: dealer_id (the FPO's user id), partner_id (the supplier's id, shown as a name instead), ordered_by, closed_by. Always empty for an FPO: territory, dealer_territory, dealer_credit_period, payment_terms (never set), coupon_source, order_type ("B2B" for every row). Blocks with addresses, a phone or a PIN: invoice_details, dispatch_details, delivery_details (the list scan keeps only the delivery date). Duplicates: requester_type (always FPO), parent_type (shown as supplier_type), subtotal_amount, product_discount, orderedQuantity, progress (the backend's fixed timeline). Line fields: item_id, sku_id, sku_code, uom, image, sales_uom_id, discount_amount, discount_total, condition, gst_rate, gst_amount, points_applied, redemption_request_id.
- **Added after processing (13):** supplier_name, supplier_code, supplier_type; direction (bought); status_label; goods_on_the_way (dispatched or in transit); is_received; is_waiting_for_supplier; is_open; is_overdue; days_late; days_open; days_since_update.
- **Result in numbers:** 22 kept + 13 added = 35, against 53.
- **Tool note:** page_totals (orders, open, overdue, net_amount, by_status, by_supplier, on_the_way, waiting_for_supplier, received) for the page; the scan counts when a client filter ran.
- **Notes:** FPO-O1, FPO-O7.

### 6.3 `list_my_fpo_order_history` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/order-history`: search, date_from, date_to, sort_dir, skip, limit (25). New: supplier, product, received_short_only. Not exposed: `dealer_id`, `territory`, `sort_by`. The route is the list route with `status=completed` and no status filter, so it is kept because the tool exists and answers "past orders" directly.
- **Kept / removed:** as 6.2, plus delivery_details.delivery_status and delivery_performance; the open-order flags (is_open, is_overdue, days_late, days_open, days_since_update) are replaced by the delivery figures.
- **Added (17):** the supplier (3), direction, status_label, goods_on_the_way, is_received, is_waiting_for_supplier, delivered_on, delivered_on_time, delivery_delay_days, days_to_deliver, qty_ordered, qty_delivered, qty_shortage, delivered_pct, has_shortage.
- **Result in numbers:** 23 kept + 17 added = 40, against 53.
- **Tool note:** page_totals (orders, net_amount, by_status, on time, late, on_time_pct, average days to deliver, orders_with_shortage, by_supplier); date_basis (the date filters are the placed date).

### 6.4 `get_my_fpo_order` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/get-order/{order_id}`; the id.
- **Total fields from the backend:** 55 (53 on the order + dealer_info + dispatch_warehouse_info); 24 per line.
- **Kept (28):** the list fields plus subtotal_amount, product_discount, coupon_code, invoice_details (invoice_date, due_date, invoice_type, invoice_created_at), dispatch_details (dispatch_datetime, dispatched_from, lr_number, transport_partner, vehicle_number, dispatched_at), delivery_details (delivered_datetime, delivered_at, delivery_status, delivery_performance, received_by as a name, auto_cancelled_at, auto_cancel_reason), items with sku_code, uom, discount_total, gst_rate, gst_amount, condition.
- **Removed:** as 6.2, plus dealer_info (the FPO's own card: name, phone, email, GST, address, `dealer_otp`, the PIN), dispatch_warehouse_info (only the name is kept, as dispatched_from_warehouse), delivery_details.delivered_address, mobile_number, designation, ship_to_address, invoice_details.billing_address and other address keys, coupon_source, items.image, sales_uom_id, discount_amount, points_applied, redemption_request_id.
- **Added (25):** the supplier (3), direction, status_label, goods_on_the_way, is_received, is_waiting_for_supplier, dispatched_from_warehouse, the five open-order flags, qty_ordered, qty_dispatched, qty_delivered, qty_shortage, dispatched_pct, delivered_pct, has_shortage, delivered_on_time, delivery_delay_days, days_to_deliver, discount_pct.
- **Result in numbers:** 28 kept + 25 added = 53, against 55.
- **Notes:** FPO-O1 (the seller is not named; here it is read from the source indent), FPO-O7.

### 6.5 `get_my_fpo_order_tracking` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/tracking/{order_id}`; the id. Also `get-order` (source_indent_id only) to find the supplier.
- **Total fields from the backend:** 12 (order_id, order_number, order_status, current_step, steps, status_history, dealer_info, created_at, updated_at, closed_at, poll_interval_seconds, is_terminal); 4 per history entry.
- **Kept (8):** order_id, order_number, order_status, is_terminal, created_at, updated_at, closed_at, status_history (timestamp, status, label, note, days_in_status).
- **Removed:** steps and current_step (the FPO timeline has no APPROVED step and calls the invoice step "Approved by Retailer", FPO-O5), dealer_info (the FPO's own card), poll_interval_seconds. The history's own `label` is replaced by the FPO label.
- **Added (22):** current_label, steps_completed, status_changes, current_status_since, days_in_current_status, days_since_placed, days_to_finish, is_cancelled, cancel_reason, direction, status_label, goods_on_the_way, is_received, is_waiting_for_supplier, the supplier (3), dispatched_on, in_transit_on, delivered_on, days_to_dispatch, days_in_transit.
- **Result in numbers:** 8 kept + 22 added = 30, against 12.
- **Notes:** FPO-O1, FPO-O5. The history says who did a step only in the note text, which is cleaned.

### 6.6 `get_my_fpo_order_totals` (new)
- **Why:** "how much did we buy this season", "which supplier", "units of Urea", "how much is on the way" need every order, not a page.
- **Endpoint and inputs:** reads `GET /orders/list-orders` page by page (up to 2,000 orders); date_from, date_to, status, supplier, product, compare_from, compare_to.
- **Added (the whole result):** purchases (orders, net_amount, average, before tax, discount, coupon, points, tax, cancelled and rate; cancelled orders are reported apart and left out), open_orders, overdue_orders, by_status, by_month, by_supplier (top 10 with most orders, open, overdue, cancelled), by_product (top 15 by quantity plus the product asked for), `receipt` (waiting_for_supplier, invoiced_not_dispatched, on_the_way with the longest wait, received with shortage count, units short, on time, late, average days to deliver), compare. No payment-terms split (never set for an FPO).
- **Notes:** `note.scan.complete`; the supplier lookup note.

### 6.7 `get_my_fpo_invoice_summary` (new)
- **Endpoint and inputs:** `GET /orders/invoices/summary`; date_from, date_to (the invoice date).
- **Total fields:** 6 (total, issue, paid, partial_paid, over_due, total_paid). **Kept:** 6. **Added:** unpaid, paid_pct, overdue_pct, status_share_pct.
- **Notes:** the backend flags overdue once a day, so a just-past-due invoice can still count as issued; amounts are in the totals tool.

### 6.8 `list_my_fpo_invoices` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/invoices/list`: status, search (invoice number), payment_mode (new), date_from, date_to, sort_by (new), sort_dir, skip, limit (25). New client filters: supplier, unpaid_only, past_due_only, due_within_days. Not exposed: `view` (Dealer / Sub-Dealer tabs; an FPO has one direction), `dealer_id`.
- **Total fields from the backend:** 35 per invoice.
- **Kept (19):** invoice_id, invoice_number, order_id, order_number, invoice_date, due_date, subtotal_amount, discount_amount, tax_amount, total_amount, paid_amount, credited_amount, settled_amount, balance_amount, status, status_label, is_overdue, payment_method, created_at.
- **Removed (16):** the FPO's own details: dealer_name, dealer_code, dealer_mobile, gst_number, billing_address. Always empty for an FPO: seller_name, seller_code (the backend fills them only for Retailer, Sub-Dealer, Dealer: FPO-O2), credit_summary (None), payment_terms (never set). Duplicates: requester_type (always FPO), parent_type and seller_type (shown as supplier_type), updated_at, items (empty on the list), payments (read for the flags, then dropped).
- **Added (14):** direction (received), the supplier (3), is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes, days_to_pay.
- **Result in numbers:** 19 kept + 14 added = 33, against 35.
- **Tool note:** page_totals (invoices, total, outstanding, past due, by status, outstanding by supplier); scan counts when a client filter ran.
- **Notes:** FPO-O2, FPO-O11.

### 6.9 `get_my_fpo_invoice` (kept, rebuilt)
- **Endpoint and inputs:** `GET /orders/invoices/{invoice_id}`; the id. Also one order lookup for the supplier.
- **Total fields from the backend:** 27 (the allow-list `INVOICE_DETAIL_FIELDS` + credit_notes); 12 per line, 6 per payment.
- **Kept (18):** the amounts and dates of the list, items (product_name, hsn_code, uom, ordered_qty, billedQty, unit_price, amount, line_total, gst_rate, gst_amount), payments (payment_date, amount_paid, payment_mode, reference_number), credit_notes (credit_note_number, amount, applied_at).
- **Removed:** the FPO's own dealer_name, dealer_code, dealer_mobile, gst_number, billing_address; credit_summary (None), payment_terms, requester_type, parent_type; line item_id, sku_id, category; payment_id, remarks (free text), created_at.
- **Added (19):** direction, the supplier (3), i_owe_this, the flags (is_unpaid ... days_to_pay), qty_ordered, qty_billed, has_short_billing, line_count.
- **Result in numbers:** 18 kept + 19 added = 37, against 27.
- **Notes:** FPO-O2 (no `seller_info` for an FPO).

### 6.10 `get_my_fpo_invoice_totals` (new)
- **Why:** "how much do we owe", "what is overdue", "which supplier do we owe most". The backend's invoice analytics is empty for an FPO (FPO-O8).
- **Endpoint and inputs:** reads `GET /orders/invoices/list` page by page; date_from, date_to, status, supplier, compare_from, compare_to.
- **Result:** invoices (count, invoiced, average, tax, discount, paid in cash, settled by credit notes, collection rate), unpaid (count, outstanding), past_due (count, amount, not yet flagged overdue, oldest days), aging (not yet due, 1-30, 31-60, 61-90, 90+), average days to pay, by status, month, payment mode, by_supplier (top 10 by outstanding), `i_owe` (outstanding, past_due, invoices_unpaid), compare.

### 6.11 `get_my_fpo_indent_summary` (kept, rebuilt)
- **Endpoint and inputs:** `GET /indents/indent-summary`; date_from, date_to (new, the date raised).
- **Total fields:** 9. **Kept:** 9.
- **Added:** awaiting_supplier (pending + modified), awaiting_me (pending dealer response), cancellable (pending + pending dealer response + modified), open_indents, approved_total, decided, approval_rate_pct, rejection_rate_pct, not_in_a_bucket, status_share_pct.
- **Result in numbers:** 9 kept + 10 added.

### 6.12 `list_my_fpo_indents` (kept, rebuilt)
- **Endpoint and inputs:** `GET /indents/list-indents`: search (indent id; the backend also matches the FPO's own name and territory), status, priority (new), date_from, date_to, sort_by (created_at, total_value mapped to grand_total, priority), sort_dir, skip, limit (25). New client filters: supplier, open_only, waiting_on_me, awaiting_order, product. Not exposed: `territory` (never set), `dealer_id`, `requester_type`, `parent_id` (an FPO has one or two suppliers; `supplier` is by name).
- **Total fields from the backend:** 41 per indent (including items and `org_type`), 16 per line.
- **Kept (18):** indent_id, status, priority, expected_delivery_date, total_qty, subtotal, gst_total, grand_total, discount_amount, remarks, total_products, sale_order_id, order_id, created_at, updated_at, approved_date, rejected_date, items (product_name, category, requested_qty, approved_qty, sales_qty, sales_uom_name, unit_price, total_amount).
- **Removed (23):** the FPO itself: dealer_id, dealer_code, dealer_name, requester_type, org_type; delivery_address (the FPO's address). Internal ids: request_id, partner_id, parent_id, warehouse_id, ship_to_id, ship_to_type, redemption_id. Duplicates: partner_name and partner_code (empty for an FPO: the partner lookup is by `partner_id`, which is the supplier's id; `parent_*` is the filled copy), parent_name, parent_code, parent_type (shown as supplier_*). Always empty or constant for an FPO: territory, shipment_type, split_order, coupon_code, points_to_redeem. Line fields: item_id, sku_id, category_id, sales_uom_id, gst_rate, gst_amount, dealer_price, available_qty.
- **Added (17):** supplier_name, supplier_code, supplier_type; direction; is_open, waiting_on (Supplier or Me), waiting_on_me, can_cancel, days_open, days_since_update, days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved, approved_qty_pct.
- **Result in numbers:** 18 kept + 17 added = 35, against 41.
- **Tool note:** page_totals (indents, grand_total, open, open_value, waiting_on_me, approved_without_order, by_status, by_supplier).
- **Notes:** FPO-O10.

### 6.13 `get_my_fpo_indent` (kept, rebuilt)
- **Endpoint and inputs:** `GET /indents/get-indent/{indent_id}`; the id.
- **Total fields from the backend:** 45 (41 + dealer_info, parent_info, ship_to_info, warehouse_info).
- **Kept (18):** as the list, with the lines' gst_rate, gst_amount and dealer_price (the price charged) added.
- **Removed:** as the list, plus dealer_info (the FPO's own card with phone and email), parent_info (the supplier's card: phone, email, GST, address, credit: only the name and code are kept, as supplier_*), ship_to_info, warehouse_info, items.available_qty (the supplier's own stock: FPO-O3).
- **Added (17):** as the list. `can the supplier fulfil it` is not answered: the stock is not shown.
- **Result in numbers:** 18 kept + 17 added = 35, against 45.
- **Notes:** FPO-O3, FPO-O4.

### 6.14 `get_my_fpo_indent_totals` (new)
- **Why:** "how much have we indented this season", "which products", "how old are my pending indents".
- **Endpoint and inputs:** reads `GET /indents/list-indents` page by page; date_from, date_to, status, product, compare_from, compare_to.
- **Result:** the indents (count, value, average, requested quantity, approval and rejection rate, average days to decide), open ones (count, value, waiting on supplier, waiting on me, past expected date, oldest), approved with no order, open by age, by status, month, supplier (top 10), product (top 15), `cancellable`, compare. Reuses the retailer indent summariser (`by_dealer` named by_supplier).

### 6.15 `get_my_fpo_indent_fulfilment` (new)
- **Why:** an `Approved` indent says nothing about whether the goods came; "did indent X arrive in full" and "what have I not received yet" need the indent joined to its orders (`source_indent_id`).
- **Endpoint and inputs:** reads every indent and every order; indent_id, supplier, pending_only, date_from, date_to, limit (25).
- **Result:** per approved (fully, partly or completed) indent: requested, approved and ordered quantity, delivered, shortage, to_arrive_qty, arrived_pct, the orders (numbers, statuses), all_received, no_live_order (no order that is not cancelled); totals: indents approved, fully received, still to receive, with shortage, approved without a live order, units still to arrive, units short. A line of a received order with no delivered quantity counts as received in full (the rule `complete_if_fulfilled` uses).

### 6.16 `list_my_fpo_indent_audit_logs` (new)
- **Endpoint and inputs:** `GET /indents/audit-logs`; action, date_from, date_to, skip, limit (25). Reuses the partner audit helper (indent_number, reject_reason from the description, created_on, days_ago). Cannot be filtered by indent; narrow by date and action. Answers "who approved indent X" and "why was it rejected".

## 7. Questions

Status: **Tool**, **Compute** (computed field), **Combine** (more than one read), **Gap**.

| Question | Tool | Status |
|---|---|---|
| How many orders are in transit / waiting for approval? | get_my_fpo_order_summary | Tool + Compute |
| Which of my orders are on the way? Is any late? | list_my_fpo_orders (on_the_way_only, overdue_only) | Compute |
| Who is supplying order X, and is it a partner or a dealer? | get_my_fpo_order, list_my_fpo_orders | Combine (indent lookup) |
| Where is my order, when was it dispatched, how long in transit? | get_my_fpo_order_tracking | Compute |
| Did order X arrive in full? What came short? | get_my_fpo_order, list_my_fpo_order_history (received_short_only) | Compute |
| Which deliveries were late, how long does supplier X take? | list_my_fpo_order_history, get_my_fpo_order_totals (receipt) | Compute |
| How much did we buy this month / last month, against the month before? | get_my_fpo_order_totals (compare) | Compute |
| Which supplier do we buy most from? Units of Urea bought? | get_my_fpo_order_totals | Compute |
| How much value is on the way / waiting for the supplier? | get_my_fpo_order_totals (receipt) | Compute |
| Why was order X cancelled? | get_my_fpo_order_tracking | Compute |
| Does order X have an invoice, which? | get_my_fpo_order (invoice_number), list_my_fpo_invoices | Tool |
| How many invoices are unpaid / overdue? | get_my_fpo_invoice_summary | Tool + Compute |
| How much do we owe in total, to each supplier? What is overdue, by how long? | get_my_fpo_invoice_totals | Compute |
| What falls due this week? | list_my_fpo_invoices (due_within_days) | Compute |
| Show invoice X, how much of it is paid, when was it paid? | get_my_fpo_invoice | Tool + Compute |
| How much did we pay this month? | get_my_fpo_invoice_totals (paid_in_cash by month) | Compute |
| How many indents are pending / waiting for me? | get_my_fpo_indent_summary | Tool + Compute |
| Which indents can I still cancel? | get_my_fpo_indent_summary (cancellable), list_my_fpo_indents (can_cancel) | Compute |
| What is in indent X, why was it partly approved or rejected? | get_my_fpo_indent, list_my_fpo_indent_audit_logs | Tool |
| Which indents wait for my reply? | list_my_fpo_indents (waiting_on_me) | Compute |
| How old are my pending indents? Which supplier is slow to decide? | get_my_fpo_indent_totals | Compute |
| How much have we indented this season, which products? | get_my_fpo_indent_totals | Compute |
| Did indent X arrive in full? What have I not received? | get_my_fpo_indent_fulfilment | Combine |
| Which approved indents have no live order? | get_my_fpo_indent_fulfilment | Combine |
| What did our farmers buy through the FPO? | none | Gap (there are no such orders: an FPO sells nothing in the backend) |
| Can the supplier fulfil my indent (stock)? | none | Gap (the supplier's stock is not shown to the FPO on purpose: FPO-O3) |
| What do I owe on credit / what is my credit limit? | none | Gap (an FPO has no credit line) |
| What did I return / which credit notes do I have? | none | Gap (returns and credit notes are not in this module, section 9) |
| Pay or cancel an order, accept a changed indent | none | Skipped: writes |

## 8. Backend fixes

| Id | Impact | What | Where | What the AI layer does | Status |
|---|---|---|---|---|---|
| FPO-O1 | Medium | The order list, get-order and tracking never name the SELLER for an FPO: `seller_*` is filled only when `org_type == "RETAILER"` (`_sellers_map`, `include_seller_info`), and tracking's `dealer_info` is `get_dealer_info(order.dealer_id)`, which for an FPO is its own id (no dealer_master row), so it is empty or the FPO itself. The FPO cannot see who its goods come from on an order. | `order_service/router.py` `_sellers_map` (line 89) and the `include_seller_info=` arguments (lines 718, 774, 897); `service.py` `get_order_tracking` (line 1261) | Looks the supplier up from the order's source indent (`parent_name`) | Open |
| FPO-O2 | Medium | The invoice list and detail do not name the seller for an FPO: `SELLER_INFO_ORG_TYPES = (RETAILER, SUB_DEALER, DEALER)`, so `seller_name`, `seller_code` are null and the detail has no `seller_info`. | `order_service/invoice_router.py` lines 81, 218, 530 | Looks the supplier up from invoice -> order -> indent | Open |
| FPO-O3 | High | `get-indent` sends the SUPPLIER's warehouse stock (`available_qty` per line) to an FPO: only a Retailer is spared (`if org_type != "RETAILER"`). It is another organisation's data. | `indent_service/router.py` `get_indent` (lines 490-491) | Drops `available_qty`; no stock check is offered | Open |
| FPO-O4 | Medium | `get-indent` returns the requester's card (`dealer_info`: the FPO's own phone and email) and the parent's card (`parent_info`: the supplier's phone, email, GST number, address and credit) to the FPO. | `indent_service/service.py` `get_indent`, `repository.get_dealer_info` | Keeps only the supplier's name, code and tier | Open |
| FPO-O5 | Low | The FPO tracking timeline uses the seller timeline: no APPROVED step, and the invoice step is labelled "Approved by Retailer", which is wrong for an FPO (the seller is a partner or dealer). `status_history` entries carry the same label. | `order_service/service.py` `get_order_tracking` (lines 1283-1292); `STATUS_LABELS` in the partner helper | Uses `status_history` and the FPO's own labels | Open |
| FPO-O6 | Low | `order-summary` has no APPROVED or CANCELLED count and no date filter. | `order_service/repository.py` `summary` | Two extra reads (APPROVED count, CANCELLED scan); totals tool for periods | Open |
| FPO-O7 | Low | An FPO order carries the FPO's own details in the farmer fields (`create_from_indent` sets `customer_user_id` to the FPO, so `farmer_id`, `farmer_name`, `farmer_mobile`, `farmer_code` are the FPO itself) as well as `fpo_*`, `dealer_name` and `contact_person_mobile`. Misleading and carries a phone on every row. | `order_service/router.py` `_fmt`; `repository.create_from_indent` (line 820) | Drops all of them | Open |
| FPO-O8 | Medium | Invoice analytics (`/orders/invoices/analytics`) and the financial audit log are scoped to what the caller issued, so they are empty for an FPO: no payables dashboard. | `invoice_repository._analytics_scope_conditions` (docstring: FARMER/FPO scoped to nothing); `invoice_router.list_financial_audit_logs` | Totals are computed from the invoice list | Open |
| FPO-O9 | Medium | An FPO indent stays `Approved` for good when its order is cancelled, or when the delivery recorded a shortage (`complete_if_fulfilled` returns False and nothing else moves it), so the status says nothing about receipt. | `indent_service/repository.complete_if_fulfilled` (line 3076) | `get_my_fpo_indent_fulfilment` joins the indent to its orders | Open |
| FPO-O10 | Low | `list-indents` `search` matches the indent id, the territory and the FPO's own name, not the supplier's name. | `indent_service/repository.list` (search block) | A `supplier` name filter reads every indent and filters here | Open |
| FPO-O11 | Low | `payment_terms` is never set on an FPO order or invoice (the indent has none), so it is always null; the due date is the invoice date plus the default term. The AI layer shows `due_date`. | `invoice_repository._terms_to_days` | None needed | Open |
| FPO-O12 | Low | `order_type` is "B2B" and `territory` is empty on every FPO order; `shipment_type`, `split_order` and `territory` are empty on every FPO indent. Dead fields. | `order_service/router._fmt`, `indent_service/router._fmt` | Dropped | Open |

## 9. Checklist and result of the question check

- [x] Every endpoint in the three routers and `fpo_service` read; skipped ones have a reason.
- [x] 10 existing tools reworked, 6 new tools (order totals, invoice summary, invoice totals, indent totals, indent fulfilment, indent audit logs): 16 in `orders.py`, names unchanged.
- [x] Direction and supplier on every order, invoice and indent; the pickup flow is not offered (an FPO's goods ship).
- [x] Every list asks for 25 rows; every page is read inside the tool up to 2,000 rows and the note says when the cap is hit (tested with 2,150 orders: 2,000 read, `complete: false`, warning).
- [x] No phone, email, GST number, address, delivery PIN or supplier stock reaches the model (tested on all 16 tools against sentinel values; the FPO's own name is also absent).
- [x] Odd replies (a list, None, text, a data string, a junk list) and 500s never raise (7 x 16 + 16 cases).
- [x] Offline check against a fake backend with plain-code ground truth: orders, history, tracking, totals, receipt, invoices, outstanding, aging, indents, flags, fulfilment: 168 tests, all pass. No WRONG left.
- [x] `python -c "import tools"` runs.

Gaps and partials:
- **Returns, credit notes and debit notes** for an FPO (the backend scope includes FPO for returns, `_return_scope_conditions`) are in no FPO tool. Not part of this module; a separate module is needed if FPOs return goods.
- **No supplier stock** and **no credit figures**, by design of the backend (FPO-O3; no credit line).
- **The supplier name on an order or invoice depends on the indent list being readable**; if it is not, the tier still shows (from `parent_type`) and the note says the names are empty.
- **Cap:** more than 2,000 orders, invoices or indents makes the totals partial (the note says so); an FPO is unlikely to reach it.
- `get_my_fpo_order_summary` still reports `ready_for_pickup` and `collected` as 0; they cannot occur for an FPO.

Tests that need the lead: `tests/tools/test_order_list_fields.py::test_all_six_order_list_tools_use_a_field_list` asserts `fields=ORDER_LIST_FIELDS` in `tools/fpo/orders/tools.py` (the FPO now has its own field lists), and `tests/tools/fpo/test_fpo_tools.py::test_fpo_tools_exist` caps the FPO tool count at 45 (it is now 48 with the other FPO modules; raise it). Rows for `ai-layer/tools/fpo/TOOLS.md` are in `tools-md-rows.md`.
