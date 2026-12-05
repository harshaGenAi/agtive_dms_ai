# Retailer indents (RET007)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Twins: `tasks/2026-12-01/dealer-indents-dlr004/` and `partner-indent-stock-prt005/`.

## 1. Goal and scope

The retailer's own indents (its purchase requests to a dealer or sub-dealer): counts, lists, one indent, who it can order from and what, totals over every indent. **Out:** every write (create, update, submit, cancel, accept, respond), exports, the pickers of other tiers.

## 2. Base endpoint

`{BASE}/api/v1/indents/...` (indent_service router). Header `Authorization: Bearer <the signed-in user's token>`. No id comes from the login here: the backend scopes by the caller.

## 3. Backend endpoints (what a retailer gets)

| Screen | Method and path | Status |
|---|---|---|
| Indent list | `GET /indents/list-indents`: for a RETAILER `dealer_id = org and requester_type = RETAILER`, only what it raised; `requester_type` is ignored, `dealer_id` is not exposed | Tool (`list_retailer_indents`) |
| KPI counts | `GET /indents/indent-summary` (same scope) | Tool (`get_retailer_indent_summary`) |
| Indent detail | `GET /indents/get-indent/{id}`: requester or addressed approver only; hides the supplier's stock from a retailer | Tool (`get_retailer_indent`) |
| Suppliers (approvers) | `GET /indents/my-parents`: the retailer's approved sub-dealers plus the dealers above them | Tool (`list_retailer_indent_approvers`) |
| Supplier's products | `GET /indents/parent-products?parent_id=` | Tool (`list_retailer_parent_products`) |
| Audit trail | `GET /indents/audit-logs` (indents of the caller) | Tool, new (`list_retailer_indent_audit_logs`) |
| Analytics | `GET /indents/analytics` (own raised indents) | In the reports module, RET005 (`get_retailer_indent_analytics` in `reports.py`, another agent) |
| Export, export detail, export analytics | `GET /indents/export`, `/{id}/export`, `/analytics/export` | Skipped: binary |
| Pickers of other tiers | `/my-partners`, `/all-parents`, `/my-children`, `/child-products`, `/partner-products` | Skipped: not a retailer screen |
| Writes | `POST create-indent`, `create-bulk-indent`, `PUT update-indent`, `submit-indent`, `dealer-accept`, `DELETE cancel-indent`, approve/reject/respond (approvers) | Skipped: writes |

## 4. Tools before the rework (5)

`get_retailer_indent_summary`, `list_retailer_indents`, `get_retailer_indent`, `list_retailer_indent_approvers`, `list_retailer_parent_products`: raw backend payloads, 10 rows by default.

## 5. What differs for a retailer (checked in `indent_service`)

- **One direction.** Every indent is one the retailer raised; the other side is the supplier (`parent_*`). The dealer's "raised to me" half does not exist. The requester fields on a row (`dealer_id`, `dealer_name`, `dealer_code`, `requester_type`) are the retailer itself.
- **Who has to act.** Pending and Modified wait for the supplier; **Pending Dealer Response** waits for the retailer (the supplier changed the quantities and sent it back: accept or answer). The tools say `waiting_on` Supplier or Me, and `waiting_on_me`.
- **No stock check.** `get-indent` leaves `available_qty` empty for a retailer, so the partner/dealer "can fulfil from stock" figures are dropped. `parent-products` does send the supplier's available quantity (see RN3).
- **Credit is the retailer's own.** `/my-parents` repeats the retailer's own approved limit and available credit on every supplier row (`requester_*`), it is not a limit per supplier.
- **Margin.** A parent product has `mrp` and the retailer's buying price `dealer_price`; the margin the retailer earns at the MRP is worked out.
- The `search` filter matches the retailer's own name and code and the territory, not the supplier's name (RN2); the tool adds a `supplier` name filter.

## 6. Tool by tool

Helpers: `tools/retailer/indents/metrics.py` (builds on `partner/indents/metrics.py` and `dealer/indents/metrics.py`) and `retailer_dashboard_totals.py` (a safe wrapper of partner `scan_orders`, which raises on a reply with no rows).

### `get_retailer_indent_summary`
- **Endpoint and inputs:** `GET /indents/indent-summary`. Inputs: date_from, date_to.
- **Total fields from the backend:** 9 counts (total, pending, partially_approved, pending_dealer_response, approved, rejected, modified, cancelled, completed).
- **Kept:** all 9. **Removed:** none.
- **Added:** awaiting_supplier, awaiting_me, open_indents, approved_total, decided, approval_rate_pct, rejection_rate_pct, not_in_a_bucket, status_share_pct (from the partner helper; its awaiting_partner and awaiting_dealer are renamed for the retailer).
- **Result in numbers:** 9 + 9. **Tool note:** status names and who waits.

### `list_retailer_indents`
- **Endpoint and inputs:** `GET /indents/list-indents`. Inputs: search, status, priority, territory, parent_id, date_from, date_to, sort_by, sort_dir, skip, limit (default 25, was 10); **new:** supplier, open_only, waiting_on_me, awaiting_order, product (these read every matching indent, cap 20 pages of 100, and say when hit). `sort_by=total_value` is sent as `grand_total` (RN1). Not exposed: dealer_id, requester_type.
- **Total fields from the backend:** 45 per indent (`_fmt`), 15 per line.
- **Kept (per indent, 27):** indent_id, parent_id, parent_name, parent_code, parent_type, status, priority, expected_delivery_date, territory, total_qty, subtotal, gst_total, grand_total, discount_amount, shipment_type, split_order, remarks, total_products, sale_order_id, order_id, created_at, updated_at, approved_date, rejected_date, items (product_name, category, requested_qty, approved_qty, sales_qty, sales_uom_name, unit_price, total_amount).
- **Removed (not added):** the retailer itself (dealer_id, dealer_name, dealer_code, requester_type, org_type); ids and plumbing (request_id, partner_id, warehouse_id, ship_to_id, ship_to_type, redemption_id, item_id, sku_id, category_id, sales_uom_id); the partner's name and code (partner_name, partner_code: the chain above the supplier); delivery_address (address block); coupon_code, points_to_redeem (farmer/FPO checkout only); per line gst_rate, gst_amount, dealer_price, available_qty (on the detail tool; the list needs less).
- **Added:** is_open, waiting_on, waiting_on_me, days_open, days_since_update, days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved, approved_qty_pct (fulfilment: the share of the quantity asked that the supplier agreed to). Note `page_totals` (indents, value, open, open value, waiting on me, approved without order, by status).
- **Notes:** RN1, RN2.

### `get_retailer_indent`
- **Endpoint and inputs:** `GET /indents/get-indent/{indent_id}`. Input: indent_id.
- **Total fields from the backend:** the list's 45 plus dealer_info (about 15), parent_info (about 15), ship_to_info, warehouse_info.
- **Kept:** the list fields (above) and lines with gst_rate, gst_amount, dealer_price (the buying price); `dealer_info` reduced to dealer_code, name, approved_credit_limit, outstanding_amount, available_credit (the retailer's own credit card); `parent_info` to name, dealer_code, partner_code; `ship_to_info` to dealer_code, name, dealer_type; `warehouse_info` to name.
- **Removed:** contact_person, mobile, email, gst_number, company_address, credit_limits_data, deposit_amount (contacts, tax ids, address, bank-like data); available_qty on lines (always empty for a retailer); warehouse location_id; the partner helper's stock check (lines_short_of_stock, short_units, can_fulfil_from_stock).
- **Added:** the flags of the list. Note `stock_note` (the backend hides the supplier's stock from a retailer).

### `list_retailer_indent_approvers`
- **Endpoint:** `GET /indents/my-parents`. **Total fields:** 9 per supplier (parent_id, parent_type, name, dealer_code, city, state, requester_name, requester_approved_credit_limit, requester_available_credit).
- **Kept:** parent_id, parent_type, name, dealer_code, city, state. **Removed:** requester_name (the retailer itself); the two credit fields are renamed.
- **Added:** my_credit_limit, my_credit_available (renamed), my_credit_used (limit less credit left), my_credit_used_pct. Note: the credit is one limit for the retailer, repeated on every row.

### `list_retailer_parent_products`
- **Endpoint and inputs:** `GET /indents/parent-products`. Inputs: parent_id (from approvers); **new:** search, in_stock_only, priced_only, skip, limit (25 default; the backend sends all rows, so the total is exact).
- **Total fields from the backend:** 18 per product.
- **Kept:** sku_code, product_name, category, uom, sale_uom_name, pack_size, mrp, dealer_price (the retailer's buying price), discount_percentage, min_order_qty, gst_percentage, available_qty (the supplier's stock), sku_id (the tool does not need it but the list keeps it for a later indent build, 1 field).
- **Removed:** image_url, catalog_source (links and internal source); sale_uom_id; content_conversion_factor, sale_conversion_factor (unit maths).
- **Added:** in_stock, priced (an unpriced product is listed so the retailer can ask for a price), margin_pct (what the retailer earns at the MRP). Note `page_totals` (products, in stock, out of stock, unpriced).

## 7. New tools

### `get_retailer_indent_totals`
- **Reason:** "which products do I indent most", "how old are my pending indents", "which supplier do I order from most" need every indent, not one page.
- **Endpoint and inputs:** `GET /indents/list-indents` read page by page (cap 20 pages of 100; the note says when hit). Inputs: date_from, date_to, status, product, compare_from, compare_to (both or neither).
- **Returns:** indents (count, value, average, requested quantity, approval and rejection rate, average days to decide), open (count, value, waiting_on_supplier, waiting_on_me, past expected date, oldest), approved_without_order, pending_aging (0-7, 7-15, 15-30, 30+), by_status, by_month, by_supplier (top 10, most indents, value, open, rejected, longest open), by_product (top 15 by quantity, plus the product asked for), and `compare` against an earlier period.

### `list_retailer_indent_audit_logs`
- **Reason:** "who approved indent X", "why was it rejected". **Endpoint:** `GET /indents/audit-logs` (action, date_from, date_to, skip, limit 25 default). Kept: log_id, entity_id, action, action_label, description, performed_by (name only), performed_by_role, created_at; added indent_number, reject_reason, created_on, days_ago. Removed: nothing beyond the partner helper's list.

## 8. Questions

| Question | Status | Tool |
|---|---|---|
| How many of my indents are pending? | Tool | get_retailer_indent_summary |
| How many indents wait for my reply? | Compute | get_retailer_indent_summary (`awaiting_me`) |
| Show my pending indents | Tool | list_retailer_indents (open_only) |
| Which indents need my action? | Compute | list_retailer_indents (waiting_on_me) |
| Indents I raised to supplier X | Compute | list_retailer_indents (supplier or parent_id) |
| Largest indents this month | Tool | list_retailer_indents (sort_by total_value, dates) |
| What is in indent X, how much was approved? | Compute | get_retailer_indent (`approved_qty_pct`) |
| Which approved indents have no order yet? | Compute | list_retailer_indents (awaiting_order) |
| Which indents are late? | Compute | list_retailer_indents (`is_past_expected_date`) |
| How old is my oldest pending indent? | Compute | get_retailer_indent_totals (`open.oldest`, `pending_aging`) |
| Which products do I indent most? | Compute | get_retailer_indent_totals (`by_product`) |
| Which supplier do I order from most? | Compute | get_retailer_indent_totals (`by_supplier`) |
| This month's indents against last month | Compute | get_retailer_indent_totals (compare) |
| What is my approval rate? | Compute | get_retailer_indent_summary or totals |
| Who approved or rejected indent X, and why? | Tool | list_retailer_indent_audit_logs |
| Who can I order from, how much credit is left? | Compute | list_retailer_indent_approvers (`my_credit_*`) |
| What can I order from supplier X, at what price and margin? | Compute | list_retailer_parent_products |
| Which of the supplier's products are in stock? | Tool | list_retailer_parent_products (in_stock_only) |
| Can the supplier fulfil indent X from stock? | Gap | the backend hides the supplier's stock on the indent (RN3); the products tool shows current stock |
| How many of my indents became orders? | Combine | get_retailer_indent_analytics (reports module) or `order_raised` in the list |
| Raise, change or cancel an indent | Skipped | writes |

## 9. Backend fixes (not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| RN1 | Medium | Open | `list-indents` documents `sort_by=total_value`, but sorts with `getattr(IndentMaster, sort_by, created_at)` and the column is `grand_total`, so total_value silently sorts by date. The AI layer sends grand_total. |
| RN2 | Low | Open | `search` matches the requester's name and code (for a retailer that is itself) and the territory, never the supplier's name; there is no supplier-name filter, only `parent_id`. The AI layer filters by name after reading every indent. |
| RN3 | Medium | Open | `get-indent` hides the supplier's stock from a retailer, but `parent-products` sends the same supplier's available quantity to the same retailer; the two rules disagree. |
| RN4 | Low | Open | `/my-parents` repeats the retailer's own credit on every supplier row under `requester_*`, which reads as a limit per supplier. |
| RN5 | Low | Open | An indent's `total_qty` is a quantity but the dashboard calls it `product_count` (see DD6 in the dealer files). |

## 10. Checklist and question check

- [x] Every retailer GET route of the module is a tool, in the reports module, or skipped with a reason.
- [x] Computed fields are in the output; removed fields are listed above.
- [x] `TOOLS.md` rows are in `tools-md-rows.md` (the lead merges them).
- [x] Tests: `tests/tools/retailer/test_retailer_indents.py`, 17 pass. Expected values are worked out in plain code from a seven-indent book (open 3, waiting on me 1, aging 1/0/2/0, oldest 22 days, approved without order 2, 40% fulfilment, margin, own credit 40%, compare of two periods, cap reported). Odd replies (list, None, text, wrong types) do not raise.
- [ ] No live check; not run against a real retailer login.
- Needs from the lead: the duplicate tool name `get_retailer_indent_analytics` is only in `reports.py` (this module does not define it).
