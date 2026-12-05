# Partner orders: today's task (2026-11-30)

## Goal

Finish the partner **order module** of the AI layer by end of day (EOD), so that no question a partner is likely to ask about orders goes unanswered.

1. **Read all the endpoints.** Go through every order-related backend endpoint (sections 2 and 3), not only the GETs, and note what each one returns.
2. **Work out the questions users will ask.** List every question a partner can ask about orders, invoices and their lifecycle, and map each one to the endpoint (or combination of endpoints) that can answer it. Not a single question may be missed.
3. **Pick the useful endpoints and add them as tools.** Choose the endpoints that are worth exposing and build a tool for each. Cover writes too where it makes sense.
4. **Process the data, don't make the model do it.** For frequently asked questions, the tool should return the answer already worked out (totals, counts, averages, delays, pending amounts and similar calculations) as new computed fields. The model should not have to read and calculate over whole endpoint responses.
5. **Verify.** Every question in the list has a tool that answers it, and the tests cover the new tools and the computed fields.

## Approach

- Start from the question list, then check each question against the endpoints, rather than starting from the endpoint list.
- For each question, record the endpoint(s) used and the computed fields needed, if any.
- Where several endpoints are needed for one answer, combine them in one tool.
- Where an endpoint's output is large or raw, add computed fields in the tool instead of returning everything.

## Scope notes

Go through every order-related backend endpoint, see which ones the partner AI tools already cover, and decide what to build next, writes included.

Sources:
- Backend: `dms_backend-UAT/services/order_service/router.py` (mounted at `/api/v1/orders`) and `invoice_router.py` (mounted at `/api/v1/orders/invoices`), wired in `order_main.py`.
- AI tools: `ai-layer/tools/partner/orders/tools.py`, `invoices.py`, `returns.py`.

Paths below are relative to the mount prefix. Tools in `ai-layer/tools/partner` are all read-only today, so every POST and PUT is uncovered.

## Base endpoint

Every path in this file is relative to one of these two bases. Join the base and the path to get the full URL.

| For | Base |
|---|---|
| Orders (section 2) | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/orders` |
| Invoices (section 3) | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/orders/invoices` |

Example: `/list-orders` becomes `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/orders/list-orders`.

All calls go through the gateway and need the header `Authorization: Bearer <token>`.

## 1. Tools built so far (partner)

| Tool | Method and path | Module |
|---|---|---|
| `get_order_summary` | GET `/orders/order-summary` | PRT011 |
| `list_orders` | GET `/orders/list-orders` | PRT011 |
| `get_order` | GET `/orders/get-order/{order_id}` | PRT011 |
| `get_order_tracking` | GET `/orders/tracking/{order_id}` | PRT011 |
| `list_order_history` | GET `/orders/order-history` | PRT011 |
| `list_order_audit_logs` | GET `/orders/audit-logs` | PRT011 |
| `get_order_analytics` | GET `/orders/analytics` | PRT009 |
| `get_invoice_summary` | GET `/orders/invoices/summary` | invoices.py |
| `list_invoices` | GET `/orders/invoices/list` | invoices.py |
| `get_invoice` | GET `/orders/invoices/{invoice_id}` | invoices.py |
| `get_invoice_by_order` | GET `/orders/invoices/by-order/{order_id}` | invoices.py |
| `get_invoice_analytics` | GET `/orders/invoices/analytics` | invoices.py |
| returns tools | `/returns/list-returns`, `/returns/get-return/{id}`, `/returns/{id}/audit-logs`, `/returns/audit-logs`, `/returns/partner/{org_id}/category-coverage` | returns.py |

Tool function names for the invoice rows are inferred from the paths. Check `invoices.py` for the exact names.

## 2. All backend order endpoints (`/api/v1/orders`)

Sorted by how the partner uses them. Group 1 is what the partner portal screens call (the most-used first, based on `dms_ui/src/portals/partner/pages/order`). This is the order of the screens, not real traffic numbers. Group 2 is partner-relevant but not on a partner screen. Group 3 is deliberately not exposed. Group 4 belongs to other portals.

Status: **Tool** = a partner tool exists. **Todo** = no tool yet. **Skipped** = deliberately not exposed (reason in the orders.py docstring).

### Group 1: used on the partner order screens

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/list-orders` | Order list | Tool |
| 2 | GET | `/order-summary` | Status cards at the top | Tool |
| 3 | GET | `/get-order/{order_id}` | Order detail | Tool |
| 4 | GET | `/audit-logs` | Audit log tab | Tool |
| 5 | GET | `/export` | Export button | Todo (export) |
| 6 | POST | `/customer-order` | Place an order for a customer (manual order form) | Todo |
| 7 | GET | `/my-products` | Product picker on the manual order form | Skipped (no ownership check on entity_id) |
| 8 | PUT | `/create-invoice/{order_id}` | Create invoice (Sales Order to Invoice) | Todo |
| 9 | PUT | `/dispatch-order/{order_id}` | Dispatch (Invoice to Dispatched) | Todo |
| 10 | PUT | `/in-transit/{order_id}` | Mark in transit (Dispatched to In Transit) | Todo |
| 11 | PUT | `/deliver-order/{order_id}` | Deliver (In Transit to Delivered) | Todo |
| 12 | PUT | `/close-order/{order_id}` | Close (Delivered to Order Closed) | Todo |

### Group 2: partner-relevant, not on a partner screen

| # | Method | Path | What it does | Status |
|---|---|---|---|---|
| 13 | GET | `/tracking/{order_id}` | Delivery steps and status history | Tool |
| 14 | GET | `/order-history` | Completed orders | Tool |
| 15 | GET | `/analytics` | Trend, status mix, conversion, top products | Tool |
| 16 | PUT | `/approve/{order_id}` | Sales Order Created to Approved (`orderApi` defines it, no partner page calls it) | Todo |
| 17 | PUT | `/cancel/{order_id}` | Cancel before approval (same: defined in `orderApi`, no partner page calls it) | Todo |
| 18 | PUT | `/ready-for-pickup/{order_id}` | Invoice to Ready for Pickup | Todo |
| 19 | POST | `/reorder/{order_id}` | Reorder items from a past order | Todo |
| 20 | GET | `/manual-order-customers` | Customers for a manual order | Todo |
| 21 | GET | `/manual-order-customers/lookup` | Look up one customer | Todo |
| 22 | GET | `/analytics/export` | Export the analytics | Todo (export) |

### Group 3: skipped on purpose

| # | Method | Path | Reason |
|---|---|---|---|
| 23 | GET | `/cancellation-reasons` | Static list that feeds the cancel write |
| 24 | GET | `/retailer-parent-orders` | Lists orders across organisations |
| 25 | GET | `/partner/{partner_id}/analytics` | Caller-supplied id, no ownership check |
| 26 | GET | `/dealer/{dealer_id}/analytics` | Caller-supplied id, no ownership check |

### Group 4: other portals (farmer, B2C, influencer)

| Method | Path |
|---|---|
| PUT | `/collect-order/{order_id}` (farmer collects) |
| POST | `/checkout-order` (farmer cart checkout) |
| POST | `/b2c/checkout` |
| POST | `/b2c/checkout/preview` |
| GET | `/influencer/order-history` |
| GET | `/influencer/tracking/{order_id}` |
| POST | `/influencer/{farmer_id}/checkout/initiate` |
| POST | `/consent/{farmer_id}/verify` |
| POST | `/influencer/{farmer_id}/checkout/confirm` |
| POST | `/influencer/reorder/{order_id}` |
| POST | `/influencer/{order_id}/cancel/initiate` |
| POST | `/consent/cancel/{order_id}/verify` |
| POST | `/influencer/{order_id}/cancel/confirm` |

## 3. All backend invoice endpoints (`/api/v1/orders/invoices`)

Sorted the same way: partner invoice screens first (`dms_ui/src/portals/partner/pages/invoice`), then the rest.

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/list` | Invoice list | Tool |
| 2 | GET | `/summary` | Status cards | Tool |
| 3 | GET | `/{invoice_id}` | Invoice detail | Tool |
| 4 | GET | `/{invoice_id}/export` | View or download the invoice PDF | Todo (single PDF) |
| 5 | POST | `/{invoice_id}/payments` | Record a payment | Todo |
| 6 | GET | `/audit-logs` | Audit log tab | Todo |
| 7 | GET | `/export` | Export button | Todo (export) |
| 8 | GET | `/by-order/{order_id}` | Not on a screen | Tool |
| 9 | GET | `/analytics` | Not on a screen | Tool |
| 10 | GET | `/{invoice_id}/available-credit-notes` | Not on a screen (the credit note modal may use it) | Todo |
| 11 | GET | `/analytics/export` | Not on a screen | Todo (export) |

## 4. Decisions for today

- **Scope (decided):** order management reads only. POST and PUT routes (writes) are out for now, so are the file exports (`/export`, `/analytics/export`) and the skipped routes (`/my-products` and the others with no ownership check). Work goes through the read endpoints in section 2 in order: Group 1 reads (done), then Group 2 reads (`tracking`, `order-history`, `analytics`, the manual-order-customers lookups).

1. **Reads to add:** `/manual-order-customers`, `/manual-order-customers/lookup`, invoice `/audit-logs` and `/{invoice_id}/available-credit-notes`.
2. **Writes:** do we expose any? The AI layer is read-only so far. If yes, the first candidates are the lifecycle PUTs (approve, create-invoice, dispatch, in-transit, ready-for-pickup, deliver, close), `/cancel`, `/customer-order`, `/reorder` and the invoice `/payments` POST. Each needs a confirmation step before it runs.
3. **Exports:** `/export`, `/analytics/export`, the invoice exports. Decide whether the chat can hand back a file.
4. **Skipped routes:** the four skipped routes with no ownership check (`/partner/{id}/analytics`, `/dealer/{id}/analytics`, `/my-products`, `/retailer-parent-orders`) need a backend fix before they can be exposed.

## 5. Checklist

- [ ] Confirm the read and write scope (section 4)
- [ ] Add the new tools in `ai-layer/tools/partner/orders/tools.py` and `invoices.py`
- [ ] Update `ai-layer/tools/partner/TOOLS.md`
- [ ] Add tests alongside `ai-layer/tests`


## 6. Question list, computed fields and open points

Moved to a separate file: [partner-orders-questions-2026-11-30.md](partner-orders-questions-2026-11-30.md). It holds the question list (sections A to L), the computed fields to add, and the open points.

The read questions were then run against the tools: see [partner-orders-question-check-2026-11-30.md](partner-orders-question-check-2026-11-30.md). Result: 59 questions, 32 valid, 23 partial, 4 gap, 0 wrong (made-up data and a fake backend, not the live system).

## 7. Tool changes: field breakdown

One entry per tool we change today. Each entry lists the fields the backend sends, which ones the tool keeps, which it removes, and which it adds after processing. Add the next tool to this section in the same shape.

### Totals at a glance

Output counts are for one order or one entry. "Fields now" is kept plus added. Nested blocks (such as `dealer_info`) count as one field here and are broken down in each entry.

| # | Tool | Input params | Output from backend | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 7.1 | `list_orders` | 12 (was 11, added `requester_type`) | 52 per order | 32 | 20 | 5 | 37 |
| | item lines of `list_orders` | | 24 per line | 9 | 15 | 0 | 9 |
| 7.2 | `get_order_summary` | 0 | 9 | 9 | 0 | 7 | 16 |
| 7.3 | `get_order` | 1 | 54 per order | 49 | 5 | 16 | 65 |
| | item lines of `get_order` | | 24 per line | 17 | 7 | 0 | 17 |
| 7.4 | `list_order_audit_logs` | 5 | 8 per entry | 8 | 0 | 3 | 11 |
| 7.5 | `get_order_tracking` | 1 | 12 | 9 | 3 | 9 (+1 on each history entry) | 18 |
| 7.6 | `list_order_history` | 9 | 52 per order | 33 | 19 | 9 | 42 |
| | item lines of `list_order_history` | | 24 per line | 9 | 15 | 0 | 9 |
| 7.7 | `get_order_analytics` | 7 (was 3; the backend has 13) | 6 sections | 6 sections | 4 inner fields | 5 sections + 10 inner fields | 11 sections |
| 7.8 | `find_customers_for_order` (new) | 2 | 8 per customer | 7 | 1 (+2 inside `address`) | 2 | 9 |
| 7.9 | `find_customer_by_contact` (new) | 2 | 8 | 7 | 1 (+2 inside `address`) | 2 | 9 |
| 7.10 | `get_order_totals` (new) | 9 | no backend route: built from every page of `list-orders` | | | | 11 sections |
| 7.11 | `list_stuck_orders` (new) | 3 | `list-orders` plus `tracking` per order | | | | 9 per row |
| 7.12 | changes to 7.1, 7.2 and 7.6 | `list_orders` 12 to 14, `list_order_history` 9 to 11 | | | | `get_order_summary` +9 | 25 |

Also added to the tool note, not to the rows: `page_totals` on `list_orders`, `list_order_history` and `list_order_audit_logs`, and `status_names` and `total_value_basis` on `get_order_summary`.

### Field names per tool

Every field name behind the numbers above. "Kept" and "Removed" together are the backend's fields. Nested blocks are broken down in each entry (7.1 to 7.5).

#### 7.1 `list_orders`
- **Inputs (12):** `search`, `dealer_id`, `territory`, `status`, `priority`, `requester_type` (new), `date_from`, `date_to`, `sort_by`, `sort_dir`, `skip`, `limit`
- **Kept (32):** `order_id`, `order_number`, `source_indent_id`, `order_status`, `partner_id`, `requester_type`, `parent_type`, `dealer_id`, `farmer_name`, `fpo_name`, `dealer_code`, `dealer_name`, `territory`, `priority`, `expected_delivery_date`, `payment_terms`, `total_amount`, `discount_amount`, `coupon_discount`, `tax_amount`, `net_amount`, `points_discount`, `total_discount`, `total_products`, `total_quantity`, `isShortDispatched`, `invoice_id`, `invoice_number`, `order_type`, `closed_at`, `created_at`, `updated_at`
- **Removed (20):** `ordered_by`, `farmer_id`, `farmer_code`, `farmer_mobile`, `fpo_id`, `fpo_code`, `fpo_contact_person`, `contact_person_mobile`, `dealer_territory`, `dealer_credit_period`, `subtotal_amount`, `product_discount`, `coupon_code`, `coupon_source`, `orderedQuantity`, `invoice_details`, `dispatch_details`, `delivery_details`, `closed_by`, `progress`
- **Added (5):** `is_open`, `is_overdue`, `days_late`, `days_open`, `days_since_update`
- **Item lines, kept (9):** `product_name`, `category`, `ordered_qty`, `dispatched_qty`, `delivered_qty`, `shortage_qty`, `unit_price`, `discount_percent`, `amount`
- **Item lines, removed (15):** `item_id`, `sku_id`, `sku_code`, `uom`, `image`, `sales_qty`, `sales_uom_id`, `sales_uom_name`, `discount_amount`, `discount_total`, `condition`, `gst_rate`, `gst_amount`, `points_applied`, `redemption_request_id`
- **Tool note:** `page_totals` (`scope`, `orders`, `open`, `overdue`, `net_amount`, `by_status`)

#### 7.2 `get_order_summary`
- **Inputs (0):** none
- **Kept (9):** `total`, `sales_order`, `invoice`, `dispatch`, `in_transit`, `delivered`, `order_closed`, `collected`, `total_value`
- **Removed (0):** none
- **Added (7):** `pending_approval`, `in_fulfilment`, `completed`, `approved_ready_or_cancelled`, `completion_rate_pct`, `avg_order_value`, `status_share_pct`
- **Tool note:** `status_names`, `total_value_basis`

#### 7.3 `get_order`
- **Inputs (1):** `order_id` (required)
- **Kept (49):** `order_id`, `order_number`, `source_indent_id`, `order_status`, `partner_id`, `requester_type`, `parent_type`, `dealer_id`, `farmer_id`, `farmer_code`, `farmer_name`, `fpo_id`, `fpo_code`, `fpo_name`, `fpo_contact_person`, `dealer_code`, `dealer_name`, `territory`, `dealer_territory`, `dealer_credit_period`, `priority`, `expected_delivery_date`, `payment_terms`, `total_amount`, `subtotal_amount`, `discount_amount`, `product_discount`, `coupon_discount`, `tax_amount`, `net_amount`, `coupon_code`, `coupon_source`, `points_discount`, `total_discount`, `total_products`, `total_quantity`, `isShortDispatched`, `invoice_id`, `invoice_number`, `invoice_details`, `dispatch_details`, `delivery_details`, `order_type`, `closed_at`, `closed_by`, `created_at`, `updated_at`, `dealer_info`, `dispatch_warehouse_info`
- **Removed (5):** `ordered_by`, `farmer_mobile`, `contact_person_mobile`, `orderedQuantity`, `progress`
- **Added (16):** `is_open`, `is_overdue`, `days_late`, `days_open`, `days_since_update`, `qty_ordered`, `qty_dispatched`, `qty_delivered`, `qty_shortage`, `dispatched_pct`, `delivered_pct`, `has_shortage`, `delivered_on_time`, `delivery_delay_days`, `days_to_deliver`, `discount_pct`
- **Kept inside `invoice_details`:** `invoice_date`, `due_date`, `invoice_type`, `invoice_created_at`
- **Kept inside `dispatch_details`:** `dispatch_datetime`, `dispatched_from`, `lr_number`, `transport_partner`, `vehicle_number`, `dispatched_at`
- **Kept inside `delivery_details`:** `delivered_datetime`, `delivered_at`, `delivery_status`, `delivery_performance`, `delivered_address`, `received_by`, `auto_cancelled_at`, `auto_cancel_reason`
- **Kept inside `dealer_info`:** `dealer_code`, `name`, `dealer_type`, `contact_person`, `mobile`, `email`, `gst_number`, `credit_period`, `company_address`, `territory`
- **Kept inside `dispatch_warehouse_info`:** `warehouse_id`, `name`
- **Item lines, kept (17):** `product_name`, `sku_code`, `category`, `uom`, `sales_qty`, `sales_uom_name`, `ordered_qty`, `dispatched_qty`, `delivered_qty`, `shortage_qty`, `unit_price`, `discount_percent`, `discount_total`, `amount`, `gst_rate`, `gst_amount`, `condition`
- **Item lines, removed (7):** `item_id`, `sku_id`, `image`, `sales_uom_id`, `discount_amount`, `points_applied`, `redemption_request_id`

#### 7.4 `list_order_audit_logs`
- **Inputs (5):** `action`, `date_from`, `date_to`, `skip`, `limit`
- **Kept (8):** `log_id`, `entity_id`, `action`, `action_label`, `description`, `performed_by`, `performed_by_role`, `created_at`
- **Removed (0):** none
- **Added (3):** `order_number`, `created_on`, `days_ago`
- **Tool note:** `page_totals` (`scope`, `entries`, `orders_touched`, `by_action`, `by_person`, `by_role`, `newest_on`, `oldest_on`)

#### 7.5 `get_order_tracking`
- **Inputs (1):** `order_id` (required)
- **Kept (9):** `order_id`, `order_number`, `order_status`, `is_terminal`, `created_at`, `updated_at`, `closed_at`, `status_history`, `dealer_info`
- **Removed (3):** `steps`, `current_step`, `poll_interval_seconds`
- **Added (9):** `current_label`, `steps_completed`, `status_changes`, `current_status_since`, `days_in_current_status`, `days_since_placed`, `days_to_finish`, `is_cancelled`, `cancel_reason`
- **Kept inside `status_history`:** `timestamp`, `status`, `label`, `note`, plus added `days_in_status`. Removed: `done`, `current`
- **Kept inside `dealer_info`:** `dealer_code`, `name`, `dealer_type`, `contact_person`, `mobile`, `territory`. Removed: `dealer_id`, `user_id`, `email`, `gst_number`, `credit_period`, `company_address`, `credit_limits_data`, `dealer_otp`

#### 7.6 `list_order_history`
- **Inputs (9):** `search`, `dealer_id`, `territory`, `date_from`, `date_to`, `sort_by`, `sort_dir`, `skip`, `limit`
- **Kept (33):** `order_id`, `order_number`, `source_indent_id`, `order_status`, `partner_id`, `requester_type`, `parent_type`, `dealer_id`, `farmer_name`, `fpo_name`, `dealer_code`, `dealer_name`, `territory`, `priority`, `expected_delivery_date`, `payment_terms`, `total_amount`, `discount_amount`, `coupon_discount`, `tax_amount`, `net_amount`, `points_discount`, `total_discount`, `total_products`, `total_quantity`, `isShortDispatched`, `invoice_id`, `invoice_number`, `delivery_details`, `order_type`, `closed_at`, `created_at`, `updated_at`
- **Removed (19):** `ordered_by`, `farmer_id`, `farmer_code`, `farmer_mobile`, `fpo_id`, `fpo_code`, `fpo_contact_person`, `contact_person_mobile`, `dealer_territory`, `dealer_credit_period`, `subtotal_amount`, `product_discount`, `coupon_code`, `coupon_source`, `orderedQuantity`, `invoice_details`, `dispatch_details`, `closed_by`, `progress`
- **Added (9):** `delivered_on`, `delivered_on_time`, `delivery_delay_days`, `days_to_deliver`, `qty_ordered`, `qty_delivered`, `qty_shortage`, `delivered_pct`, `has_shortage`
- **Kept inside `delivery_details`:** `delivery_status`, `delivery_performance`
- **Item lines, kept (9):** `product_name`, `category`, `ordered_qty`, `dispatched_qty`, `delivered_qty`, `shortage_qty`, `unit_price`, `discount_percent`, `amount`
- **Item lines, removed (15):** `item_id`, `sku_id`, `sku_code`, `uom`, `image`, `sales_qty`, `sales_uom_id`, `sales_uom_name`, `discount_amount`, `discount_total`, `condition`, `gst_rate`, `gst_amount`, `points_applied`, `redemption_request_id`
- **Tool note:** `page_totals` (`scope`, `date_basis`, `orders`, `net_amount`, `by_status`, `delivered_on_time`, `delivered_late`, `on_time_pct`, `avg_days_to_deliver`, `orders_with_shortage`)

#### 7.7 `get_order_analytics`
- **Inputs (7):** `dealer_id`, `date_from`, `date_to`, `category_id` (new), `territory` (new), `zone_name` (new), `top_products_limit` (new). The backend also takes `territory_id`, `territory_name`, `zone_id`, `custom_zone_id`, `division_id`, `state_id`, not exposed
- **Kept (6 sections):** `summary`, `order_trend`, `order_status`, `indent_vs_order_conversion`, `top_ordered_products`, `purchase_returns`
- **Kept inside `summary` (14):** `total_orders`, `total_orders_change_pct`, `pending_orders`, `pending_orders_change_pct`, `completed_orders`, `completed_orders_change_pct`, `cancelled_orders`, `cancelled_orders_change_pct`, `order_conversion_rate`, `order_conversion_rate_change`, `purchase_returns_count`, `purchase_returns_count_change_pct`, `purchase_returns_value`, `purchase_returns_value_change_pct`
- **Kept inside `order_trend`:** `week_start`, `order_count`. **Removed:** `week` (the label W1, W2...)
- **Kept inside `order_status`:** `completed`, `pending`, `cancelled`, each with `count` and `pct`
- **Kept inside `indent_vs_order_conversion`:** `week_start`, `indent_value`, `order_value`. **Removed:** `week`
- **Kept inside `top_ordered_products` and `purchase_returns`:** `product_name`, `quantity`, `amount`. **Removed:** `sku_id`
- **Added, new sections (5):** `period`, `order_trend_summary`, `indent_vs_order_totals`, `top_ordered_products_totals`, `purchase_returns_totals`
- **Added, inside sections (10):** `summary.avg_orders_per_day`, `indent_vs_order_conversion[].order_to_indent_pct`, and on each product in both lists `rank`, `avg_price`, `qty_share_pct`, `amount_share_pct`
- **Tool note:** `definitions`

#### 7.8 `find_customers_for_order`
- **Inputs (2):** `search` (required, at least 2 characters), `limit`
- **Kept (7):** `id`, `name`, `customer_type`, `code`, `mobile` (masked), `address` (`city`, `state`), `order_via`
- **Removed (1, plus 2 inside `address`):** `email`; `street_address`, `pincode`
- **Added (2):** `can_order`, `in_dealer_network`
- **Tool note:** `page_totals` (`scope`, `customers`, `orderable`, `in_dealer_network`, `by_type`)

#### 7.9 `find_customer_by_contact`
- **Inputs (2):** `mobile`, `email` (give at least one)
- **Kept (7), Removed (1, plus 2 inside `address`), Added (2):** the same as 7.8. The result is one customer or null. When the account is one the partner cannot order for, `name` is also dropped

#### 7.10 `get_order_totals`
- **Inputs (9):** `date_from`, `date_to`, `dealer_id`, `territory`, `requester_type`, `status`, `product`, `compare_from`, `compare_to`
- **Output sections (11):** `scope`, `sales`, `open_orders`, `overdue_orders`, `by_status`, `by_month`, `by_payment_terms`, `by_dealer`, `by_product`, `compare` (only with a comparison period)
- **Inside `sales` (11):** `orders`, `net_amount`, `avg_order_value`, `amount_before_tax`, `discount`, `coupon_discount`, `points_discount`, `tax`, `cancelled_orders`, `cancelled_net_amount`, `cancel_rate_pct`
- **Inside `by_dealer`:** `dealers`, `top_by_value` (each: `dealer`, `dealer_id`, `orders`, `net_amount`, `open`, `overdue`, `cancelled`, `last_order_on`), `most_orders`, `most_open`, `most_overdue`, `most_cancelled`
- **Inside `by_product`:** `products`, `top_by_quantity` (each: `product`, `quantity`, `amount`, `orders`), `matching` (the product asked for)
- **Inside `compare`:** `earlier_period`, and for `orders`, `net_amount`, `avg_order_value`, `discount`, `cancelled_orders` each `now`, `before`, `change_pct`; plus `earlier_sales`
- **Tool note:** `scan` (`orders_read`, `orders_matching`, `complete`, `warning`), `earlier_scan`

#### 7.11 `list_stuck_orders`
- **Inputs (3):** `min_days`, `status`, `limit`
- **Per row (9):** `order_number`, `order_id`, `order_status`, `current_label`, `days_in_current_status`, `current_status_since`, `expected_delivery_date`, `dealer_name`, `net_amount`
- **Tool note:** `open_orders`, `histories_checked`, `histories_unreadable`, `complete`

#### 7.12 Changes to existing tools
- **`list_orders` inputs (14):** the 12 in 7.1, plus `payment_terms` and `product`
- **`list_order_history` inputs (11):** the 9 in 7.6, plus `delivered_from` and `delivered_to`
- **`get_order_summary` added (9):** `approved`, `ready_for_pickup`, `cancelled`, `split_check`, `open_orders`, `cancel_rate_pct`, `cancelled_value`, `sales_value`, `avg_sales_order_value`; note `scan`

Files for each change: the field list and figures in `ai-layer/tools/partner/orders/metrics.py`, the tool in `ai-layer/tools/partner/orders/tools.py`, tests in `ai-layer/tests/tools/partner/test_partner_order_list.py`.

### 7.1 `list_orders` (`GET /orders/list-orders`)

#### Input: 12 optional params (was 11)

| Param | Type | Notes |
|---|---|---|
| `search` | text | Order number, indent id, buyer name or code |
| `dealer_id` | text | Only this buyer's orders |
| `territory` | text | Partial match |
| `status` | text | Real status names, plus `processing` (every open order) and `completed`. The description was corrected |
| `priority` | High / Medium / Low | |
| `requester_type` | text | **New.** Who placed the order, comma-separated (`DEALER,SUB_DEALER`) |
| `date_from`, `date_to` | YYYY-MM-DD | Created-date range |
| `sort_by`, `sort_dir` | column, asc / desc | Default newest first |
| `skip`, `limit` | int | Default page 10 on the backend, 100 at most |

#### Order level: 52 fields from the backend

**Kept (32):**
`order_id`, `order_number`, `source_indent_id`, `order_status`, `partner_id`, `requester_type`, `parent_type`, `dealer_id`, `dealer_name`, `dealer_code`, `farmer_name`, `fpo_name`, `territory`, `priority`, `expected_delivery_date`, `payment_terms`, `total_amount`, `discount_amount`, `coupon_discount`, `points_discount`, `total_discount`, `tax_amount`, `net_amount`, `total_products`, `total_quantity`, `isShortDispatched`, `invoice_id`, `invoice_number`, `order_type`, `closed_at`, `created_at`, `updated_at`

**Removed (20):**
- People and ids: `ordered_by`, `farmer_id`, `farmer_code`, `farmer_mobile`, `fpo_id`, `fpo_code`, `fpo_contact_person`, `contact_person_mobile`
- Dealer details: `dealer_territory`, `dealer_credit_period`
- Discount detail: `subtotal_amount`, `product_discount`, `coupon_code`, `coupon_source`
- Other: `orderedQuantity` (a duplicate), `closed_by`, `progress`
- Big nested blocks: `invoice_details`, `dispatch_details`, `delivery_details`

**Added after processing (5):**

| Field | Meaning |
|---|---|
| `is_open` | `true` unless the order is Delivered, Collected, Order Closed or CANCELLED |
| `is_overdue` | Open and past the expected delivery date |
| `days_late` | Days past the expected delivery date (overdue orders only, otherwise empty) |
| `days_open` | Days since the order was placed (open orders only) |
| `days_since_update` | Days since the order last changed |

Result: 32 + 5 = **37 fields per order**, down from 52.

#### Item lines: 24 fields from the backend

**Kept (9):** `product_name`, `category`, `ordered_qty`, `dispatched_qty`, `delivered_qty`, `shortage_qty`, `unit_price`, `discount_percent`, `amount`

**Removed (15):** `item_id`, `sku_id`, `sku_code`, `uom`, `image`, `sales_qty`, `sales_uom_id`, `sales_uom_name`, `discount_amount`, `discount_total`, `condition`, `gst_rate`, `gst_amount`, `points_applied`, `redemption_request_id`

Nothing is added at line level.

#### Added to the tool note, not to rows

`page_totals`: `orders`, `open`, `overdue`, `net_amount`, `by_status`, and a `scope` line saying it covers the current page only. It sits next to `rows_shown` and `rows_total`.

#### Other changes to this tool

- New filter `requester_type` (comma-separated, for example `DEALER,SUB_DEALER`).
- `status` description now lists the real statuses and the `processing` and `completed` shortcuts.

#### Notes and open points

- "Today" for overdue is the India date (IST). `days_since_update` is a stand-in for days in the current status, because the list has no status history.
- Page totals cover only the rows returned. Full-period totals need a tool that loops over all pages.
- Candidates to put back if needed: `dealer_credit_period`, `coupon_code`, and on lines `discount_total` and `gst_amount`.
- Buyer mobile numbers: the order row has none for dealers and sub-dealers. `farmer_mobile` and `contact_person_mobile` are removed, and the contact masking in `app/core/trimmer.py` does not match those key names, so they would reach the model unmasked if put back. Not changed today.

### 7.2 `get_order_summary` (`GET /orders/order-summary`)

#### Input: none

No parameters. The counts are all-time for the logged-in partner's network, and there is no date or dealer filter.

#### One record: 9 fields from the backend

**Kept (9):** `total`, `sales_order`, `invoice`, `dispatch`, `in_transit`, `delivered`, `order_closed`, `collected`, `total_value`

**Removed (0):** nothing. The record is already small.

**Added after processing (7):**

| Field | Meaning |
|---|---|
| `pending_approval` | Orders still at Sales Order Created, waiting for the seller's approval (same count as `sales_order`) |
| `in_fulfilment` | `invoice` + `dispatch` + `in_transit` |
| `completed` | `delivered` + `order_closed` + `collected` |
| `approved_ready_or_cancelled` | What is left of `total` after the seven counts: orders that are Approved, Ready for Pickup or CANCELLED, which the summary does not split |
| `completion_rate_pct` | `completed` as a share of `total` (empty when there are no orders) |
| `avg_order_value` | `total_value` / `total` (empty when there are no orders) |
| `status_share_pct` | Each of the seven counts as a share of `total` |

Result: 9 + 7 = **16 fields**.

#### Added to the tool note

- `status_names`: the real status behind each count (`dispatch` is "Dispatched", `sales_order` is "Sales Order Created", and so on), so the model uses the right wording when it filters `list_orders`.
- `total_value_basis`: says `total_value` is the net amount including GST over every order in `total`, cancelled ones included.

#### Other changes to this tool

- Description now says how to get counts the summary lacks: call `list_orders` with `status` set to `APPROVED`, `Ready for Pickup`, `CANCELLED` or `processing` (every open order) and `limit` 1, and read the total.
- The shared `call` helper's `enrich` hook now also accepts a single record, not only a list of rows.

#### Notes and open points

- The summary has no counts for Approved, Ready for Pickup or CANCELLED, so the seven counts do not add up to `total`. `approved_ready_or_cancelled` closes that gap but cannot split it. The exact cancelled count comes from `list_orders`.
- `total_value` includes cancelled orders, so `avg_order_value` does too. Fixing that needs a backend change, or the cancelled value from another call.
- Worth checking: for a partner with an isolated database, the backend reads the summary from the partner's own database but `list-orders` from the main one. If the two differ for such a partner, the counts from the summary and from `list_orders` could disagree.
- The summary has no date filter, so "orders this month" must go through `list_orders` or `get_order_analytics`.

### 7.3 `get_order` (`GET /orders/get-order/{order_id}`)

Input: one required parameter, `order_id` (the id from `list_orders`). The backend returns only an order that belongs to the logged-in partner's network, and answers "not found" otherwise.

#### Order level: 54 fields from the backend

52 on the order, plus `dealer_info` and `dispatch_warehouse_info` that this endpoint adds.

**Kept (49):**
- Plain fields (44): `order_id`, `order_number`, `source_indent_id`, `order_status`, `partner_id`, `requester_type`, `parent_type`, `order_type`, `dealer_id`, `dealer_code`, `dealer_name`, `dealer_territory`, `dealer_credit_period`, `farmer_id`, `farmer_code`, `farmer_name`, `fpo_id`, `fpo_code`, `fpo_name`, `fpo_contact_person`, `territory`, `priority`, `expected_delivery_date`, `payment_terms`, `total_amount`, `subtotal_amount`, `discount_amount`, `product_discount`, `coupon_discount`, `coupon_code`, `coupon_source`, `points_discount`, `total_discount`, `tax_amount`, `net_amount`, `total_products`, `total_quantity`, `isShortDispatched`, `invoice_id`, `invoice_number`, `closed_at`, `closed_by`, `created_at`, `updated_at`
- Nested blocks, cut down (5): `invoice_details`, `dispatch_details`, `delivery_details`, `dealer_info`, `dispatch_warehouse_info`, plus `items` (below)

**Removed (5):** `ordered_by`, `farmer_mobile`, `contact_person_mobile`, `orderedQuantity` (a duplicate), `progress`

**Inside the nested blocks**

| Block | Fields from the backend | Kept | Removed |
|---|---|---|---|
| `invoice_details` | gst_no, due_date, invoice_date, invoice_type, payment_terms, billing_address, place_of_supply, invoice_created_at, consent | `invoice_date`, `due_date`, `invoice_type`, `invoice_created_at` | gst_no, payment_terms (already on the order), billing_address, place_of_supply, consent |
| `dispatch_details` | dispatch_datetime, dispatched_from, lr_number, driver_number, transport_partner, dispatched_at, slip_id, vehicle_number | `dispatch_datetime`, `dispatched_from`, `lr_number`, `transport_partner`, `vehicle_number`, `dispatched_at` | driver_number (a phone number), slip_id |
| `delivery_details` | delivered_datetime, delivered_at, delivery_status, delivery_performance, delivered_address, received_by, designation, mobile_number, auto_cancelled_at, auto_cancel_reason, plus walk-in customer details | `delivered_datetime`, `delivered_at`, `delivery_status`, `delivery_performance`, `delivered_address`, `received_by`, `auto_cancelled_at`, `auto_cancel_reason` | designation, mobile_number, walk-in customer details |
| `dealer_info` (14) | dealer_id, user_id, dealer_code, name, dealer_type, contact_person, mobile, email, gst_number, credit_period, company_address, credit_limits_data, dealer_otp, territory | `dealer_code`, `name`, `dealer_type`, `contact_person`, `mobile`, `email`, `gst_number`, `credit_period`, `company_address`, `territory` | dealer_id, user_id, credit_limits_data, **dealer_otp** (the delivery PIN, never shown) |
| `dispatch_warehouse_info` (3) | warehouse_id, name, location_id | `warehouse_id`, `name` | location_id |

`mobile` and `email` in `dealer_info` are still masked by the trimmer (last four digits only).

#### Item lines: 24 fields from the backend

**Kept (17):** `product_name`, `sku_code`, `category`, `uom`, `sales_qty`, `sales_uom_name`, `ordered_qty`, `dispatched_qty`, `delivered_qty`, `shortage_qty`, `unit_price`, `discount_percent`, `discount_total`, `amount`, `gst_rate`, `gst_amount`, `condition`

**Removed (7):** `item_id`, `sku_id`, `image`, `sales_uom_id`, `discount_amount`, `points_applied`, `redemption_request_id`

Nothing is added at line level.

#### Added after processing (16)

| Field | Meaning |
|---|---|
| `is_open`, `is_overdue`, `days_late`, `days_open`, `days_since_update` | The same five as in `list_orders` |
| `qty_ordered`, `qty_dispatched`, `qty_delivered`, `qty_shortage` | Sums over the lines (a missing quantity counts as 0) |
| `dispatched_pct`, `delivered_pct` | Those quantities as a share of `qty_ordered` |
| `has_shortage` | Any line short, or the order was dispatched short |
| `delivered_on_time` | Delivered on or before the expected delivery date (delivered, closed or collected orders only; otherwise empty) |
| `delivery_delay_days` | Days after the expected date it was delivered (0 when on time) |
| `days_to_deliver` | Days from placing the order to delivery |
| `discount_pct` | `total_discount` as a share of `total_amount` |

Result: 49 + 16 = **65 fields** on the order, but with the nested blocks cut down the whole record is far smaller than the 54-field original.

#### Other changes

- New `record=True` option on the shared `call` helper and on `trim`. A single order has an `items` key, and the trimmer took that for a list wrapper, so the order was treated as a list of lines and the field list was never applied. This was found while testing this tool.

#### Notes and open points

- `get_order` does not return the cancel reason or the status history (`cancellation_reason` and `status_history` are not in the endpoint's output). The step-by-step history, including the "Cancelled by X, reason" note, comes from `get_order_tracking`.
- Delivery date comes from `delivered_at`, falling back to `delivered_datetime` (typed in by the user, so less reliable).
- `credit_limits_data` is dropped because its shape is not fixed. Put it back if "credit limit of this dealer" is a question partners ask.
- Other single-record tools whose response has an `items` key (invoice detail, indent detail) have the same list-wrapper problem. It does not break them today because they have no field list, but their note reports line counts as `rows_shown`. Worth passing `record=True` there when we reach them.

### 7.4 `list_order_audit_logs` (`GET /orders/audit-logs`)

#### Input (all optional)

| Param | Type | Notes |
|---|---|---|
| `action` | one of CREATE, APPROVE, DISPATCH, IN_TRANSIT, READY_FOR_PICKUP, COLLECT, DELIVER, CLOSE, CANCEL | Only these are logged: APPROVE, DISPATCH, IN_TRANSIT, READY_FOR_PICKUP, COLLECT, DELIVER, CLOSE, and a reorder (stored as CREATE). CANCEL and an order's own CREATE are never written |
| `date_from`, `date_to` | YYYY-MM-DD | A date-only `date_to` includes the whole day (the backend handles this) |
| `skip`, `limit` | int | Default page is 20 on the backend, 100 at most |

There is **no order filter**. The endpoint returns the events of every order in the partner's network, newest first.

#### Output: 8 fields from the backend, all kept

`log_id`, `entity_id` (the order's internal id, not its number), `action`, `action_label`, `description`, `performed_by` (name), `performed_by_role`, `created_at`

**Removed (0):** nothing. The row is already small.

**Added after processing (3 per entry):**

| Field | Meaning |
|---|---|
| `order_number` | Read from the description (for example "Approved order SO-2026-00012"). Empty for the reorder entry, whose text holds only the internal id |
| `created_on` | The day it happened, India date |
| `days_ago` | Days between that day and today (0 is today) |

Result: 8 + 3 = **11 fields** per entry.

#### Added to the tool note

`page_totals` for this page only: `entries`, `orders_touched`, `by_action`, `by_person` and `by_role` (the top 10 of each), `newest_on`, `oldest_on`, and a `scope` line.

#### Other changes

- The description now says what the log does and does not record, and points to `get_order_tracking` for cancellations and one order's history.

#### Notes and open points

- **Correction to the question list:** I had listed "who cancelled order X" as answered by this tool with `action=CANCEL`. The cancel and create-invoice routes never write an order audit entry, so that returns nothing. Questions I1, I2 and I5 in the questions file are corrected.
- Cancellations are visible only in the order's status history (`get_order_tracking`), where the cancelling person is a user id, not a name.
- Because there is no order filter, "who approved order X" means paging by date and matching `order_number`. A backend change (an `entity_id` or order-number filter on this route) would fix it properly.
- The `action` list still offers CREATE and CANCEL because the backend does. Choosing them returns an empty page.
- Not exposed here: the generic `/audit-logs/` route (tool `list_audit_logs`, module PRT021), which can filter by `entity_id`. Its visibility is by acting user, so it may miss events an order's requester caused. Not checked.

### 7.5 `get_order_tracking` (`GET /orders/tracking/{order_id}`)

Input: one required parameter, `order_id` (from `list_orders`). The backend returns only an order in the logged-in partner's network.

#### Order level: 12 fields from the backend

**Kept (9):** `order_id`, `order_number`, `order_status`, `is_terminal`, `created_at`, `updated_at`, `closed_at`, `status_history`, `dealer_info`

**Removed (3):**
- `steps` and `current_step`: the backend uses one fixed timeline with no Approved and no Ready for Pickup step. For an order in either status `current_step` is empty and six of the seven steps show as done, which is wrong. The history is what actually happened.
- `poll_interval_seconds`: only for screens that refresh themselves.

**Inside the nested blocks**

| Block | Fields from the backend | Kept | Removed |
|---|---|---|---|
| `status_history` entry | status, label, done, current, timestamp, note | `timestamp`, `status`, `label`, `note` | `done`, `current` (always true or flipped, no information) |
| `dealer_info` (14) | dealer_id, user_id, dealer_code, name, dealer_type, contact_person, mobile, email, gst_number, credit_period, company_address, credit_limits_data, dealer_otp, territory | `dealer_code`, `name`, `dealer_type`, `contact_person`, `mobile`, `territory` | the other 8, including **dealer_otp** (the delivery PIN, never shown) |

`mobile` stays masked (last four digits).

#### Added after processing

On each `status_history` entry (1): `days_in_status`, the days until the next change; for the latest entry the days until now, empty once the order has finished.

On the order (9):

| Field | Meaning |
|---|---|
| `current_label` | The current status as the buyer sees it (for example "Out for Delivery") |
| `steps_completed` | The labels of the statuses it has been through, in order |
| `status_changes` | Number of history entries |
| `current_status_since` | When it reached its current status |
| `days_in_current_status` | Days since then (open orders only) |
| `days_since_placed` | Days since the order was placed |
| `days_to_finish` | Days from placing it to its last status (finished orders only) |
| `is_cancelled` | The order is CANCELLED |
| `cancel_reason` | The reason, taken from the cancel entry ("Cancelled by ... - reason") or the automatic cancel |

Result: 9 + 9 = **18 fields** on the order, plus 1 on each history entry.

#### Other changes

- History notes had user ids ("Approved by 5a3c..."). The ids are replaced with "a user" so the model does not repeat them.
- The description now lists the questions it answers (where is it, how long in this status, how long did it take, why cancelled).

#### Notes and open points

- This is the tool for **"how long has order X been in this status"**: `days_in_current_status` is exact, unlike `days_since_update` on the list.
- This is also the only source of **cancel reasons**. `get_order` does not return them and the audit log does not record cancels.
- **Who** did each step is not available: the backend stores a user id in the note, not a name. Approve, dispatch, deliver and close have names in `list_order_audit_logs`, but cancel does not.
- Times are elapsed days to one decimal (so 5 days 4 hours is 5.2), not calendar days.
- Older orders may have an empty history. The figures then fall back to `created_at`.
- `is_terminal` is true for Delivered even though Delivered still goes on to Order Closed. That is the backend's rule and is passed through.

### 7.6 `list_order_history` (`GET /orders/order-history`)

The backend runs the same query as `list-orders` with the status fixed to completed (Delivered, Collected, Order Closed), so the row has the same 52 fields and 24 line fields.

#### Input: 9 optional params

`search`, `dealer_id`, `territory`, `date_from`, `date_to`, `sort_by`, `sort_dir`, `skip`, `limit` (default page 10 on the backend, 100 at most). There is no `status`, `priority` or `requester_type`. Unchanged from before.

**The dates filter the day the order was placed, not the day it was delivered.** "Delivered last month" with `date_from` and `date_to` therefore returns orders placed last month. The tool description says so, and each row carries `delivered_on` for the real delivery day.

#### Output: 52 fields per order

**Kept (33):** the 32 kept in `list_orders`, plus `delivery_details` (cut down to two fields, see below).

**Removed (19):** the 20 removed in 7.1, except `delivery_details`, which is kept here.

**Added (9):**

| Field | Meaning |
|---|---|
| `delivered_on` | The day it was delivered (India date), from the delivery details |
| `delivered_on_time` | Delivered on or before the expected delivery date |
| `delivery_delay_days` | Days after the expected date (0 when on time) |
| `days_to_deliver` | Days from placing the order to delivery |
| `qty_ordered`, `qty_delivered`, `qty_shortage` | Sums over the lines |
| `delivered_pct` | `qty_delivered` as a share of `qty_ordered` |
| `has_shortage` | Any line short, or dispatched short |

`is_open`, `is_overdue`, `days_late`, `days_open` and `days_since_update` are not on this tool, since every order is finished. `delivery_details` is kept with only `delivery_status` and `delivery_performance`.

Result: 33 + 9 = **42 fields** per order. Item lines are the same 9 as in `list_orders`.

#### Added to the tool note

`page_totals` for this page only: `orders`, `net_amount`, `by_status`, `delivered_on_time`, `delivered_late`, `on_time_pct`, `avg_days_to_deliver`, `orders_with_shortage`, a `scope` line and a `date_basis` line.

#### Other changes

- **This tool had no field list before.** Every row came back in full (about 1,800 tokens each, 100 rows a page). It now uses the slimmed list.
- Shared helpers: the delivery timing code is now one function used by `get_order` and this tool.

#### Notes and open points

- `on_time_pct` counts only orders that have both a delivery date and an expected date. Collected orders (picked up in person) often have no delivery date, so they are left out of the on-time figures but still counted in `orders` and `by_status`.
- `days_to_deliver` is in calendar days. A Closed order with no delivery date has no timing.
- Questions like "what was delivered in October" still cannot be filtered by delivery date on the backend. The model can read `delivered_on` per row, but only for the page it has. A backend filter on the delivery date is the proper fix.

### 7.7 `get_order_analytics` (`GET /orders/analytics`)

#### Input: 7 optional params (was 3)

| Param | Type | Notes |
|---|---|---|
| `dealer_id` | text | Only this dealer's orders |
| `date_from`, `date_to` | YYYY-MM-DD | The reporting period. With neither, the backend reports the last 30 days ending today. A start after the end is a 400 |
| `category_id` | text | **New.** Only orders with a product in this category |
| `territory` | text | **New.** Partial match on the order's territory |
| `zone_name` | North, South, East, West, Central | **New.** Geography filter |
| `top_products_limit` | 1 to 50 | **New.** How many products to list (default 5) |

Six more filters exist on the backend (`territory_id`, `territory_name`, `zone_id`, `custom_zone_id`, `division_id`, `state_id`) and are not exposed. The model has no way to know a territory or zone id.

#### Output: 6 sections from the backend

- `summary` (14 fields): orders, pending, completed, cancelled, each with its change against the period before; `order_conversion_rate` and its change; purchase returns count and value, each with its change.
- `order_trend`: one entry per week (`week`, `week_start`, `order_count`).
- `order_status`: completed, pending and cancelled, each with a count and a percent.
- `indent_vs_order_conversion`: per week, the value of indents raised and of orders placed.
- `top_ordered_products`: the top products by quantity (`sku_id`, `product_name`, `quantity`, `amount`).
- `purchase_returns`: the most returned products, same shape.

**Kept:** all 6 sections, whole. **Removed (4 inner fields):** the week label `week` (in the trend and in indent-vs-order) and `sku_id` (in both product lists).

**Added, new sections (5):**

| Section | Contents |
|---|---|
| `period` | `date_from`, `date_to`, `days`, `basis` (as asked, or last 30 days) and `compared_with` (the dates of the period it is compared against). The backend never says which dates it used |
| `order_trend_summary` | `weeks`, `total_orders`, `avg_per_week`, `busiest_week`, `quietest_week`, `weeks_with_no_orders` |
| `indent_vs_order_totals` | `indent_value`, `order_value` and `order_to_indent_pct` over the whole period |
| `top_ordered_products_totals` | `products`, `quantity`, `amount` of the listed products |
| `purchase_returns_totals` | the same for returned products |

**Added, inside sections (10):** `summary.avg_orders_per_day`; `order_to_indent_pct` on each week of indent-vs-order; and `rank`, `avg_price`, `qty_share_pct` and `amount_share_pct` on each product in both lists (shares are of the listed products, not of all sales).

#### Added to the tool note

`definitions`, a few lines on what the figures mean (see the notes below).

#### Notes and open points

- **`order_conversion_rate` is not indent conversion.** It is completed orders over all orders in the period. And `indent_vs_order_conversion` is two separate weekly totals (indent value, order value), not a trace of which indent became which order. The tool description and `definitions` say so. I had listed "how many indents turned into orders" as answered by this tool in the questions file (G1); it is not, and the row is corrected.
- **A change of 0.0 is ambiguous.** The backend returns 0.0 both when nothing changed and when there were no orders in the earlier period. `definitions` says so.
- **Top products are ranked by quantity, not revenue.** The list has the amount, so a revenue ranking needs a larger `top_products_limit`.
- **Cancelled orders are included** in the trend, the top products and the order values.
- The trend weeks run Monday to Sunday, so the first and last may be partial.
- `period` is worked out by the tool in India time, while the backend uses its own server date for the default window. Near midnight the two can differ by a day.
- For a Partner Admin with an active isolated database the backend reads the figures from that database, for other partner roles from the main one (see B12 in the backend-fixes file).

### 7.8 `find_customers_for_order` (`GET /orders/manual-order-customers`), new tool

The "Select Customer" picker of the manual order form. It was Todo in section 2 (#20).

#### Input

| Param | Type | Notes |
|---|---|---|
| `search` | text, **required**, at least 2 characters | Name, code or mobile. The backend treats it as optional; the tool requires it so the chat cannot list the platform's customers |
| `limit` | 1 to 100 | Default 20 on the backend |

#### Output: 8 fields per customer

`id`, `name`, `customer_type`, `code`, `mobile`, `email`, `address` (`street_address`, `city`, `state`, `pincode`), `order_via` (INDENT or DIRECT, the route the order form uses).

**Kept (7):** `id`, `name`, `customer_type`, `code`, `mobile` (masked to the last four digits by the trimmer), `address` cut to `city` and `state`, `order_via`.

**Removed (1, plus 2 inside `address`):** `email`, `street_address`, `pincode`. A lookup needs enough to tell two customers apart, not a full address book.

**Added (2):** `can_order` (the partner can place an order for this customer) and `in_dealer_network` (a dealer, sub-dealer or retailer of the partner, as opposed to a farmer, FPO or influencer).

The note carries `page_totals`: `customers`, `orderable`, `in_dealer_network` and `by_type`.

#### Notes and open points

- **The backend returns every active farmer, FPO and influencer on the platform**, not only the partner's own customers (B21). That is why the tool needs a search text of two or more characters, drops the email and street address, and masks the mobile.
- At most `limit` rows come back and there is no paging. Narrow the search if the customer is not there.
- Placing the order itself (the POST routes) is out of scope.

### 7.9 `find_customer_by_contact` (`GET /orders/manual-order-customers/lookup`), new tool

The "is this new customer already an account" check before a walk-in sale. It was Todo in section 2 (#21).

#### Input: 2 optional params

`mobile` (any format, matched on the last 10 digits) and `email`. Give at least one, otherwise the backend returns nothing.

#### Output: one customer, or null

The same 8 fields as 7.8, with the same 7 kept, 1 removed (plus 2 inside `address`) and 2 added (`can_order`, `in_dealer_network`). Null means there is no account with that contact.

If the account exists but the partner cannot order for it (another organisation's user, or a dealer outside the partner's network), the backend returns an id of null and the account holder's name. The tool drops the name, so the partner learns that the number is taken and what type of account it is, but not whose it is (B22).

#### Notes and open points

- Any mobile or email can be tested, so this is a way to find out whether a person has an account on the platform. The backend allows it for the sale flow. The name is hidden for accounts the partner cannot order for.

### 7.10 `get_order_totals` (new tool, no single backend route)

Built after the question check showed that many questions need a total or a grouping over all orders, which the order routes cannot give: a page is at most 100 orders, and there are no totals, no group-by and no discount, tax or product figures.

**How it works.** It reads every page of `GET /orders/list-orders` for the filters given (newest first, 100 a page, up to 20 pages, so 2,000 orders), then works everything out in the tool. The note `scan` says how many orders were read, how many match, and whether that is all of them. When it is not, the answer carries a warning that the figures cover only the newest orders. The shared helper is `ai-layer/tools/partner/orders/scan.py`; the arithmetic is in `order_totals.py`.

**Rules.** Sales are every order that is not CANCELLED (an open order is a sale in progress). Cancelled orders are reported apart and left out of sales, product and dealer value figures. Money is the net amount, including tax. Open means not delivered, collected, closed or cancelled. The dates filter the placed date.

**Input (9, all optional):** `date_from`, `date_to`, `dealer_id`, `territory`, `requester_type`, `status` (or `processing` for open orders), `product` (to also return that product's quantity and amount wherever it ranks), `compare_from` and `compare_to` (an earlier period; give both or neither).

**Output:** `sales` (orders, net amount, average order value, amount before tax, discount, coupon and points discount, tax, cancelled orders and their value, cancel rate), `open_orders`, `overdue_orders`, `by_status`, `by_month`, `by_payment_terms`, `by_dealer` (top 10 by value, and the dealer with the most orders, most open, most overdue and most cancelled), `by_product` (top 15 by quantity, and the product asked for) and, with a comparison period, `compare` (now, before and change for orders, value, average order value, discount and cancelled orders). A change is empty, not 0, when the earlier period had nothing.

**Questions it answers:** D2 (sales this month), D3 (average order value), D4 to D6 (discount, tax, coupon and points), D7 (sales by month), D8 (this month against last calendar month), E2 to E5 (units, revenue and open products, per dealer too), F1, F4 and F6 (dealer with the most orders, open, overdue, cancelled).

**Limits.** Up to 2,000 orders. A partner with more gets a partial answer with a warning (narrow the dates). Each call makes one request per page, so a year of orders is up to 20 requests.

### 7.11 `list_stuck_orders` (new tool)

**How it works.** It reads every open order (or every order in the `status` given), then reads the status history of up to 40 of them, those that changed longest ago, and works out the exact days in the current status from the history (`get_order_tracking`'s figure, not the list's days since the order last changed). It returns the orders at least `min_days` old, longest first. The note says how many open orders there are, how many histories were read and whether any could not be.

**Input (3):** `min_days` (default 0), `status` (for example `Ready for Pickup`, default every open order), `limit` (default 20).

**Questions it answers:** C7 (stuck for more than N days) and C11 (waiting for pickup the longest).

**Limits.** One tracking request per order checked, up to 40.

### 7.12 Changes to existing tools

- **`get_order_summary` (7.2).** It now also reads APPROVED and Ready for Pickup counts and every CANCELLED order, so `approved`, `ready_for_pickup` and `cancelled` are exact, and it works out `open_orders`, `cancel_rate_pct`, `cancelled_value`, `sales_value` (without cancelled orders) and `avg_sales_order_value`. `split_check` is false if the three counts do not add up to what the backend summary implies, which would show the data moved between the calls or the two routes read different databases (B12). If an extra read fails, the summary is still returned without the split. This fixes A6, D3 and the split in A2.
- **`list_orders` (7.1).** New `payment_terms` and `product` filters. With either, the tool reads every matching order and filters here, so the total is exact and the note carries `scan`. Fixes B7 and B11.
- **`list_order_history` (7.6).** New `delivered_from` and `delivered_to`. With either, the tool reads every completed order and filters on the day it was delivered, so the total is exact. Fixes C8 (the backend date filter is the placed date, B4).
- **Shared helper.** `package_result` in `_base.py` builds a tool result from rows a tool gathered itself, slimmed and redacted like any other. The generic test that every tool sends a single GET now allows several requests, as long as each is a GET with the user's token and a filled-in path.

#### Result of the question check after these fixes

59 questions. 52 valid, 4 partial, 3 gap, 0 wrong.. The full report is in [partner-orders-question-check-2026-11-30.md](partner-orders-question-check-2026-11-30.md).
