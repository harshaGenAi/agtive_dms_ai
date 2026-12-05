# Dealer Indents (DLR004, analytics DLR010): module file (2026-12-01)

Method: `tasks/MODULE_WORKFLOW.md`. Mirrors the partner work in `tasks/2026-12-01/partner-indent-stock-prt005/` (same routes). Helpers: `ai-layer/tools/dealer/indents/metrics.py` (builds on `tools/partner/indents/metrics.py`). Tests: `tests/tools/dealer/test_dealer_indents.py` with `tests/fixtures/dealer/indents.py`.

## 1. Goal and scope

Every question a dealer asks about its indents is answered with worked-out figures. A dealer is on both sides of an indent: **raised by me** (requester_type DEALER, raised to its partner) and **raised to me** (by sub-dealers, retailers, FPOs). Out of scope: writes (create, update, submit, approve, reject, cancel), exports, the create-form pickers (`/all-parents`, `/my-children`, `/child-products`, `/parent-products`).

## 2. Base endpoints

`{AI layer base_url}/indents/...` (indent_service, `indent_main.py`, gateway `/api/v1/indents/`), header `Authorization: Bearer <user token>`. Scope comes from the login (`org_type` DEALER, `org_id`).

## 3. Backend endpoints, by use

| Route | Screen | Status |
|---|---|---|
| GET /indent-summary | DLR004 counts | Tool (combined counts, both directions) |
| GET /list-indents | DLR004 list | Tool (`requester_type` DEALER / REQUESTED / SUB_DEALER / RETAILER / FPO narrows) |
| GET /get-indent/{id} | DLR004 detail | Tool |
| GET /analytics | DLR010 | Tool (own raised indents only) |
| GET /audit-logs | none in the dealer menu | New tool (scoped to the dealer's own network by the backend) |
| GET /my-partners, /my-parents | raise-indent form | Tool (same data for a dealer) |
| GET /partner-products | raise-indent form | Tool |
| GET /export, /analytics/export, /export-detail | downloads | Skipped |
| GET /all-parents, /my-children, /child-products, /parent-products | form pickers | Skipped |
| POST/PUT/DELETE create, update, submit, approve, reject, cancel, respond | writes | Skipped |

## 4. Tools before the rework (7)

`get_my_indent_summary`, `list_my_indents`, `get_my_indent`, `list_my_indent_approvers`, `get_my_indent_analytics` (DLR010), `list_my_partners`, `list_my_partner_products`. All returned the raw backend rows.

## 5. Tool by tool

Words: **direction** (Raised by me / Raised to me), **counterparty** (the partner I raised it to, or who raised it to me), **waiting_on_me** (I must act: raised to me and Pending/Modified, or raised by me and Pending Dealer Response, where the partner counter-offered), **waiting_on** (Me, Partner or Requester).

### get_my_indent_summary (changed)
- **Endpoint and inputs**: `GET /indents/indent-summary` (`date_from`, `date_to`), then `GET /indents/list-indents` read page by page.
- **Total fields from the backend**: 9 counts. **Kept**: all 9. **Removed**: none.
- **Added**: `by_direction.{Raised by me, Raised to me}` (indents, value, counts by status) and `by_direction.waiting_on_me` (count, oldest indent). The backend counts both directions together; the split is the new part.
- **Result**: 9 + 1 computed block. **Tool note**: scan (indents read, complete or not). If the list cannot be read the 9 counts still come back with a note.
- **Notes**: The "rate" fields of the partner tool (approval rate, shares) are not added: a dealer asks "how many are waiting", answered by `waiting_on_me`; rates are in `get_my_indent_totals`.

### list_my_indents (changed)
- **Endpoint and inputs**: `GET /indents/list-indents`. Inputs: **`direction`** (new, replaces `requester_type`), **`raised_by`** (new: SUB_DEALER, RETAILER, FPO), `search`, `status` (now all 8 statuses), `priority`, `territory`, `parent_id`, **`open_only`**, **`waiting_on_me`**, **`awaiting_order`**, **`product`** (all new), dates, `sort_by`, `sort_dir`, `skip`, `limit` (25 default). `dealer_id` is not exposed.
- **Total fields from the backend**: 41 per row, 16 per line.
- **Kept (27 + lines)**: indent_id, dealer_id, dealer_name, dealer_code, requester_type, status, priority, expected_delivery_date, territory, total_qty, subtotal, gst_total, grand_total, discount_amount, shipment_type, split_order, remarks, total_products, sale_order_id, order_id, created_at, updated_at, approved_date, rejected_date, **parent_name, parent_code, parent_type** (the partner I raised to; needed for the dealer, dropped by the partner tool). Lines (8): product_name, category, requested_qty, approved_qty, sales_qty, sales_uom_name, unit_price, total_amount.
- **Removed**: internal ids (request_id, partner_id, parent_id, warehouse_id, ship_to_id, ship_to_type); duplicates (partner_name, partner_code, org_type: the same as parent_name or requester_type); coupon and loyalty hints (coupon_code, points_to_redeem, redemption_id); address block (delivery_address). Lines: item_id, sku_id, category_id, sales_uom_id (ids), gst_rate, gst_amount, dealer_price (in the detail tool), available_qty (stock; in the detail tool).
- **Added (14)**: the 11 partner flags (is_open, days_open, days_since_update, days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved, approved_qty_pct, waiting_on) with waiting_on rewritten from the dealer's side, plus direction, counterparty, waiting_on_me.
- **Result**: 27 + lines + 14 = 41 fields a row against 41 from the backend (16 lines → 8).
- **Tool note**: `page_totals` (indents, value, open, open value, waiting_on_me, approved_without_order, by direction, by status) for the page. `open_only`, `waiting_on_me`, `awaiting_order`, `product` read every matching indent (up to 20 pages of 100) and say when the cap is hit.
- **Notes**: backend has no `total_value` column (falls back to date), so the tool sends `grand_total`; no total-value sort bug as in partner PB-list.

### get_my_indent (changed)
- **Endpoint**: `GET /indents/get-indent/{indent_id}`; detail 45 fields plus `dealer_info`, `parent_info`, `ship_to_info`, `warehouse_info`.
- **Kept**: the 27 list fields, lines (12: the 8 above + gst_rate, gst_amount, dealer_price, available_qty), `dealer_info` (dealer_code, name, dealer_type, approved_credit_limit, outstanding_amount, available_credit), `parent_info` (name, dealer_code, partner_code), `ship_to_info` (name, dealer_code, dealer_type), `warehouse_info` (name, location_id).
- **Removed**: the list removals; from `dealer_info`: contact_person, mobile, email, GST number, company address, credit_limits_data, deposit_amount (personal or financial identity, never needed). From `parent_info`: dealer_id, mobile and the rest of the card.
- **Added**: the flags, direction, counterparty, waiting_on_me, and lines_short_of_stock, short_units, can_fulfil_from_stock. `available_qty` is the **approver's** stock: my partner's when I raised the indent, mine when it was raised to me, so for the second kind the stock check answers "can I fulfil it".
- **Open point**: DX1 below.

### get_my_indent_totals (new)
- **Why**: no route totals a dealer's indents; questions such as "which products do I indent most", "how old are the indents waiting for me", "which sub-dealer raises the most" need every page.
- **Endpoint and inputs**: `GET /indents/list-indents` read page by page. Inputs: dates, `status`, `product`, `compare_from`, `compare_to`.
- **Result**: for `raised_by_me` and `raised_to_me` each: indents (count, value, average value, requested quantity, approval and rejection rate, average days to decide), open (count, value, waiting on the other side, past expected date, oldest), approved_without_order, pending_aging (0-7, 7-15, 15-30, 30+), by_status, by_month, by_counterparty (top 10, most indents, value, open, rejected, longest open), by_product (top 15 by requested quantity, plus the product asked for). Plus `waiting_on_me` (count, value, per direction, oldest days). `compare` gives the change per direction against an earlier period. The scan note says when the cap cut it short.

### list_my_indent_audit_logs (new)
- **Endpoint**: `GET /indents/audit-logs` (action, dates, skip, limit; 25 default). Scoped by the backend to every indent in the dealer's network (both directions).
- **Kept**: log_id, entity_id, action, action_label, description, performed_by (a name), performed_by_role, created_at. **Added**: indent_number, reject_reason (from the description), created_on, days_ago; `page_totals` (entries, indents touched, by action, by person). **Removed**: the user object's email and picture (the name is kept).

### list_my_indent_approvers (changed) and list_my_partners (changed)
- **Endpoint**: `GET /indents/my-parents` (for a dealer it returns the same as `my-partners`) and `GET /indents/my-partners`.
- **Total fields from the backend**: 8 a row. **Kept (6)**: partner_id, partner_code, name, city, state, approved_credit_limit, available_credit (7 with the id). **Removed**: requester_name (always the dealer itself). **Added**: credit_used (limit less credit left), credit_used_pct; empty when no limit is set. **Result**: 8 − 1 + 2 = 9 (the id and code are both kept).
- **Notes**: the backend's `my-parents` for a dealer is `my-partners` (`get_my_parents` delegates). The old approver tool's documented field names (parent_id, requester_available_credit) do not match what a dealer gets; the fields above are from the repository code.

### get_my_indent_analytics (changed, DLR010)
- **Endpoint**: `GET /indents/analytics`. New inputs: `parent_id`, `territory`, `top_products_limit`. Fields unchanged (summary, indent_trend, indent_status_share, top_indented_products, pending_indent_aging); the description now says it covers only the indents the dealer **raised**, and points to `get_my_indent_totals` for both directions. Not trimmed: the response is small.

### list_my_partner_products (changed)
- **Endpoint**: `GET /indents/partner-products`; the backend sends every product at once (no paging), so the tool pages here with the true total. New inputs: `search`, `in_stock_only`, `skip`, `limit`.
- **Total fields from the backend**: 18. **Kept (13)**: sku_id, sku_code, product_name, category, uom, sale_uom_name, pack_size, mrp, dealer_price, discount_percentage, min_order_qty, gst_percentage, available_qty. **Removed**: sale_uom_id, content_conversion_factor, sale_conversion_factor (unit maths), image_url (a link), catalog_source (internal). **Added**: in_stock, margin_pct ((MRP − my price) / MRP). Note: `page_totals` (products, in stock, out of stock).

## 6. Questions

| Question | Status | Tool |
|---|---|---|
| How many indents are pending / approved / rejected? | Tool | get_my_indent_summary |
| How many indents wait for my action? | Compute | get_my_indent_summary (`by_direction.waiting_on_me`) |
| How many indents did I raise, and how many came to me? | Compute | get_my_indent_summary (`by_direction`) |
| Show indents my sub-dealers raised that are pending | Tool | list_my_indents (`direction` Raised to me, `status` Pending) |
| Which indents need my approval, oldest first? | Compute | list_my_indents (`waiting_on_me`, `sort_dir` asc) |
| Which of my indents is the partner waiting on me for? | Compute | list_my_indents (`direction` Raised by me, `waiting_on_me`) |
| Which approved indents have no order yet? | Compute | list_my_indents (`awaiting_order`) |
| Indents that include product X | Compute | list_my_indents (`product`) |
| Largest indents this month | Tool | list_my_indents (`sort_by` total_value, dates) |
| What is in indent X? Can I fulfil it from my stock? | Compute | get_my_indent |
| Who approved or rejected indent X, and why? | Tool | list_my_indent_audit_logs |
| Which products do I indent most (my own)? | Tool | get_my_indent_analytics, or get_my_indent_totals |
| Which products do sub-dealers ask me for most? | Compute | get_my_indent_totals (`raised_to_me.by_product`) |
| Which sub-dealer raises the most indents / the most value? | Compute | get_my_indent_totals (`raised_to_me.by_counterparty`) |
| How old are my pending indents? | Compute | get_my_indent_totals (`pending_aging`) |
| Approval rate of my indents; this month against last | Compute | get_my_indent_totals (`compare`) |
| Who can I raise an indent to? How much credit is left? | Tool | list_my_partners (`credit_used_pct`) |
| What can I order from my partner? Which have stock? | Tool | list_my_partner_products |
| A single sub-dealer's indents | Tool | list_my_indents (`search` with the name) |
| Indents by territory or state totals | Gap | territory is filterable; no grouping by territory yet |

## 7. Check of the questions (offline)

Run with `tests/tools/dealer/test_dealer_indents.py` (fake backend with 12 made-up indents, 5 raised by the dealer and 7 raised to it, truth worked out in plain code from the rows): counts by direction, waiting_on_me (4: 201, 202, 203 raised to me and 102 raised by me), the oldest one (21 days), by-product and by-counterparty totals, aging buckets, compare, empty book, odd reply shapes. 48 tests, all pass. No WRONG.

## 8. Backend fixes found

| Id | Impact | Status | Problem | What the AI layer does |
|---|---|---|---|---|
| DX1 | Medium | Open | `get-indent` fills `available_qty` from the **approver's** warehouse (`indent_service/router.py` ~line 491, `_parent_available_qty_map`). For a dealer's own indent that is the partner's stock, so a dealer can read another organisation's stock per product. Only a RETAILER is excluded. | Passes it through (the partner-products screen shows the same figure on purpose); described as "approver's stock". Decide whether a dealer should see it. |
| DX2 | Medium | Open | `indent-summary` counts both directions together and has no `requester_type` input (`repository.py` `summary`, `_scope_conditions`); `/analytics` covers only indents the dealer raised. | The summary tool reads the list to split by direction. |
| DX3 | Low | Open | `list-indents` `requester_type` accepts DEALER / REQUESTED / SUB_DEALER / RETAILER / FPO but the router description names only some; `REQUESTED` is undocumented in the route's query schema. | The tool maps "Raised to me" to REQUESTED. |
| DX4 | Low | Open | `get_my_parents` for a DEALER just calls `get_my_partners`, and both routes are open to any org type (the dealer-only check is commented out, `router.py` ~line 156). | None needed for a dealer login. |
| DX5 | Low | To verify | `approved_credit_limit` is null for a dealer mapped by `dealer_partner_mapping` only until `_mapping_credit_limit` resolves it. A second partner can show `approved_credit_limit` null and credit 0. | `credit_used` and the percentage are empty then. |
| DX6 | Medium | Open | `partner-products` has no paging and returns every mapped product with the partner's stock for each. | The tool pages and filters here. |

## 9. Checklist

- [x] Tools changed: 7 existing, 2 new (get_my_indent_totals, list_my_indent_audit_logs). 9 tools in all.
- [x] Computed fields in the output; removed fields listed above.
- [x] Tests written and passing (`tests/tools/dealer/test_dealer_indents.py`); core and new_reads tests run, no shared test broken by this module.
- [x] `tools-md-rows.md` written in this folder (the lead merges it into `tools/dealer/TOOLS.md`).
- [ ] Live check: not part of the flow.
- [ ] `tools/dealer/TOOLS.md` itself not edited (lead).
