# Sub-Dealer indents (SDL009): module file, 2026-12-04

## 1. Goal
Rework the 5 indent tools so each keeps only the fields a question needs, adds worked-out fields (days open, who it waits on, direction, quantity shares, credit used), reads every page where it gives totals, and lists every removed field. Offline only: no live check was run.

A sub-dealer buys from a dealer or partner and sells to retailers. Every indent row has a direction:
- **Raised by me**: `requester_type = SUB_DEALER`, raised up to a parent dealer.
- **Raised to me**: `requester_type = RETAILER` with `parent_type = SUB_DEALER` and `parent_id` = me.

## 2. Base endpoint
`{BASE}/indents/...` (indent_service). Own id comes from the login; the model never sends it.

## 3. Backend endpoints used
| Endpoint | Tool |
|---|---|
| `GET /indents/indent-summary` | `get_sub_dealer_indent_summary` |
| `GET /indents/list-indents` | `list_sub_dealer_indents`, `get_sub_dealer_indent_totals` (every page) |
| `GET /indents/get-indent/{indent_id}` | `get_sub_dealer_indent` |
| `GET /indents/audit-logs` | `list_sub_dealer_indent_audit_logs` |
| `GET /indents/my-parents` | `list_sub_dealer_indent_approvers` |
| `GET /indents/parent-products` | `list_sub_dealer_parent_products` |

Not exposed: `/indents/analytics` (Reports, SDL005), all POST/PUT routes, exports.

## 4. Tools before (5)
`get_sub_dealer_indent_summary`, `list_sub_dealer_indents`, `get_sub_dealer_indent`, `list_sub_dealer_indent_approvers`, `list_sub_dealer_parent_products`.

## 5. Backend behaviour that shaped the tools
- `list-indents` scoping (`indent_service/repository.py` `list` and `_scope_conditions`): for a sub-dealer, `SUB_DEALER` gives indents it raised, `RETAILER` gives indents raised to it; any other value, or none, gives both.
- `sort_by=total_value` silently falls back to `created_at`; the tool sends `grand_total`.
- `get-indent` sends the approver's stock (`available_qty`). For an indent the sub-dealer raised, that is the PARENT's stock.
- `/my-parents` repeats the sub-dealer's own credit on every parent row under `requester_*`; the tool renames it `my_credit_*`.
- `/parent-products` takes a caller-supplied `parent_id`; the mapped part is scoped to child = me, the extension and the stock quantities are returned for any id.
- The shared `call` cuts lists to 100 rows, so totals read pages themselves with `scan_list`.

## 6. Tool by tool

### get_sub_dealer_indent_summary (changed)
- **Does:** backend status counts for a date range plus `by_direction` (raised by me / to me) and `waiting_on_me`, counted by reading every indent.
- **Inputs:** date_from, date_to.
- **Fields kept:** the backend count keys, `by_direction`, `waiting_on_me`.
- **Removed / why:** none of the counts; the backend gives both directions together with no filter (SD-D2), so the split is worked out here.

### list_sub_dealer_indents (changed)
- **Does:** one page of indents, newest first, 25 unless a limit is given (max 100), with the total.
- **Inputs:** requester_type, search, status, priority, territory, parent_id, parent (name, raised-by-me only), open_only, waiting_on_me, awaiting_order, product, date_from, date_to, sort, skip, limit.
- **Fields kept:** indent_id, dealer_name, dealer_code, requester_type, status, priority, expected_delivery_date, territory, total_qty, subtotal, gst_total, grand_total, discount_amount, shipment_type, split_order, remarks (phones and emails masked), total_products, sale_order_id, order_id, created_at, updated_at, approved_date, rejected_date, items (product_name, category, requested_qty, approved_qty, sales_qty, sales_uom_name, unit_price, total_amount), parent_name, parent_code, parent_type.
- **Added:** is_open, waiting_on (Me / Parent / Retailer), waiting_on_me, direction, counterparty, days_open, days_since_update, days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved, approved_qty_pct. Note `page_totals` with `by_direction`.
- **Removed / why:** `dealer_id` (internal key), `parent_id`, `requester_id`, `created_by`, `updated_by` and other internal ids; per-line ids and `gst_rate` and stock on the list (detail only).
- **Filters needing every row** (`open_only`, `waiting_on_me`, `awaiting_order`, `product`, `parent`) use the scan path and say when the cap is hit.

### get_sub_dealer_indent (changed)
- **Does:** one indent in full.
- **Fields kept:** the list fields plus items with gst_rate, gst_amount, dealer_price, available_qty; ship_to_info (dealer_code, name, dealer_type); warehouse_info (name, location_id); dealer_info (dealer_code, name, dealer_type, approved_credit_limit, outstanding_amount, available_credit); parent_info (name, dealer_code, partner_code).
- **Added:** lines_short_of_stock, short_units, can_fulfil_from_stock, plus the list flags. Remarks and audit text masked.
- **Removed / why:** ids, contacts, addresses, GPS, audit user ids. `available_qty` is the approver's stock (SD-D1), noted in the output.

### get_sub_dealer_indent_totals (new)
- **Does:** totals over ALL indents in a period, for `raised_by_me` and `raised_to_me` separately: count, value, average value, requested quantity, by status, by counterparty, waiting on me, optional product rank, optional compare period.
- **Inputs:** date_from, date_to, status, product, compare_from, compare_to.
- **Why new:** no route totals indents; the list tool shows one page only.

### list_sub_dealer_indent_audit_logs (new)
- **Does:** audit trail of events on the sub-dealer's indents, newest first, 25 default.
- **Inputs:** action, date_from, date_to, skip, limit.
- **Fields kept:** action, indent id, status change, who (name only), when; description and reject_reason masked.
- **Removed:** user ids, IP addresses, raw JSON diffs.

### list_sub_dealer_indent_approvers (changed)
- **Does:** parents this sub-dealer can raise indents to.
- **Fields kept:** parent_id, parent_type, name, dealer_code, city, state, my_credit_limit, my_credit_available.
- **Added:** my_credit_used, my_credit_used_pct.
- **Removed / why:** `requester_*` names (they hold the sub-dealer's own credit, renamed `my_credit_*`, SD-D3); contacts.

### list_sub_dealer_parent_products (changed)
- **Does:** products a parent mapped to this sub-dealer with price and the parent's stock, 25 default.
- **Inputs:** parent_id, search, in_stock_only, priced_only, skip, limit.
- **Fields kept:** sku_id, sku_code, product_name, category, uom, sale_uom_name, pack_size, mrp, dealer_price, discount_percentage, min_order_qty, gst_percentage, available_qty.
- **Added:** in_stock, priced, margin_pct.
- **Guard:** refuses a `parent_id` that is not in `/my-parents` when that list is non-empty (SD-D4).

## 7. New tools
`get_sub_dealer_indent_totals`, `list_sub_dealer_indent_audit_logs`. Tools after: 7.

## 8. Questions
| Question | Class | Tool |
|---|---|---|
| How many indents do I have pending? | Tool | get_sub_dealer_indent_summary |
| Which indents wait for me to decide? | Tool | list_sub_dealer_indents (waiting_on_me) |
| Show indents I raised to my dealer | Tool | list_sub_dealer_indents (requester_type SUB_DEALER) |
| How much did my retailers indent this month? | Compute | get_sub_dealer_indent_totals |
| Compare this month with last month | Compute | get_sub_dealer_indent_totals (compare_*) |
| Which retailer asks me most often? | Compute | get_sub_dealer_indent_totals (by counterparty) |
| Is the stock enough for indent X? | Tool | get_sub_dealer_indent (can_fulfil_from_stock; for my own indent this is the parent's stock) |
| Approved indents with no order yet | Tool | list_sub_dealer_indents (awaiting_order) |
| How much credit have I used with my dealer? | Tool | list_sub_dealer_indent_approvers |
| What can I order from my dealer, and is it in stock? | Tool | list_sub_dealer_parent_products |
| Who rejected indent X and why? | Combine | get_sub_dealer_indent + list_sub_dealer_indent_audit_logs |
| Raise or approve an indent | Gap | read-only tools; no POST route exposed |
| Indent trend by month | Gap | `/indents/analytics` belongs to Reports (SDL005) |

## 9. Backend fixes
| Id | Severity | File and line | Problem |
|---|---|---|---|
| SD-D1 | Medium | indent_service get-indent route / service | `get-indent` sends the approver's stock to the caller; for an indent a sub-dealer raised this is the parent's stock at that time (like DX1). |
| SD-D2 | Medium | indent_service `indent-summary` | Counts both directions together and has no `requester_type` input (like DX2). |
| SD-D3 | Low | indent_service `/my-parents` | Repeats the sub-dealer's own credit on every parent row under `requester_*`. |
| SD-D4 | Medium-High | indent_service `/parent-products` | Takes a caller-supplied `parent_id`; the catalog extension and stock quantities are returned for any parent. Tool guards it; the backend should check the id is a mapped parent. |
| SD-D5 | Medium | indent_service `repository.py` list | `sort_by=total_value` falls back to `created_at` without error (the field is `grand_total`). |
| SD-D6 | Low | indent_service list | `search` does not match the parent's name. |
| SD-D7 | Low | indent_service `/parent-products` | No paging; the full catalog is sent each time. |
| SD-D8 | Low | dealer dashboard SQL | Dashboard `product_count` is really `total_qty`. |

None is flagged High; SD-D4 is the one to fix first.

## 10. Checklist
- [x] Every tool keeps only needed fields; removed fields listed above.
- [x] Totals tool and summary read every page, cap reported in `note.scan`.
- [x] Both response shapes handled; odd shapes tested.
- [x] Direction checked on every row; own id from login.
- [x] Phones and emails masked in remarks and audit text; no contacts in notes.
- [x] 25 rows by default for list tools.
- [x] Tests: `ai-layer/tests/tools/sub_dealer/test_sub_dealer_indents.py` (23 pass).
- [x] Offline question check: every question in section 8 is answerable by the mapped tool(s) against the fixture backend; Gap rows need a backend or other module.
