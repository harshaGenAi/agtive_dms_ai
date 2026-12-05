# Partner Indent & Stock (PRT005): module file (2026-12-01)

## 1. Goal and scope

Make the partner's indent, inventory and warehouse tools answer real questions from real numbers: each tool keeps only the fields a question needs, adds worked-out fields (open or not, who is waiting, days open, shortfall, value at risk), reads every page where a question needs all rows (scan mode, at most 2,000 rows, said in the note when hit), and pages 25 rows by default. Files: `ai-layer/tools/partner/indents/tools.py`, `inventory.py`, `warehouse.py`, with the shared figures in `indent_metrics.py` and `stock_metrics.py`. Read only: no writes, no exports. Nothing is committed. Nothing was checked against the live backend (no live calls were made).

## 2. Base endpoints

| Service | Mount | Used by |
|---|---|---|
| indent_service | `/api/v1/indents` | `indents.py` |
| inventory_service | `/api/v1/inventories` | `inventory.py` |
| inventory_service (warehouses) | `/api/v1/inventories/warehouses-management` | `warehouse.py` |

Not exposed: `GET /warehouses-management/{id}` and `/assignments` (no ownership check, IDOR), `/managers/check` (form helper), and every POST, PUT, PATCH and DELETE.

## 3. Tools before the rework (16)

Indents (5): `get_indent_summary`, `list_indents`, `get_indent`, `get_indent_analytics`, `list_indent_audit_logs`. Inventory (9): `get_inventory_dashboard`, `get_critical_stock_alerts`, `get_stock_aging`, `list_warehouses`, `get_stock_report`, `get_stock_adjustments`, `get_stock_transfers`, `get_inventory_analytics`, `get_inventory_audit_logs`. Warehouse (2): `list_warehouse_details`, `list_warehouse_managers`. After: 17 (one new, `get_stock_totals`).

## 4. Tool by tool

Field counts: "backend" is the number of fields in a row of the fixture, which is built from the router's own row shape; "result" is the number of fields in the tool's first row on the same data.

| Tool | Backend fields | Result fields | What changed |
|---|---|---|---|
| `get_indent_summary` | 9 counts | 9 + 9 worked out | awaiting_partner, awaiting_dealer, open_indents, approved_total, decided, approval and rejection rate, not_in_a_bucket (Draft is in the total only), status share. Note says who each status waits for |
| `list_indents` | 41 | 36 (25 kept incl. lines, 11 added) | dropped partner and parent identity, coupon, points, delivery address, warehouse and ship-to ids; added is_open, waiting_on, days_open, days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved, approved_qty_pct. `open_only`, `awaiting_order`, `product` read every page; `sort_by=total_value` sent as `grand_total`. Default page 25 |
| `get_indent` | 45 | 42 | dealer_info cut to credit figures and a masked contact; added lines_short_of_stock, short_units, can_fulfil_from_stock; gst, dealer price and stock per line kept |
| `get_indent_analytics` | route refuses a partner | built here | read from the list: counts, value, approval rate, days to decide, open and oldest, past expected date, approved without order, pending aging, by status, month, dealer, product, two-period compare |
| `list_indent_audit_logs` | 8 | 12 | name only for `performed_by`, indent number and reject reason read from the text, days_ago, page totals incl. indents touched |
| `get_inventory_dashboard` | 4 | 8 + `alerts` block | in_stock_pct, low_out_of_stock_pct, skus_per_warehouse; second read of the alerts splits low from out of stock, with "a line is one product in one warehouse" |
| `get_critical_stock_alerts` | 15 per batch row | 15 per alert | collapsed to one per product per warehouse (the backend repeats a product once per batch and its total counts batches); shortfall, batch_count, batch_numbers; filters alert_type and search |
| `get_stock_aging` | 11 | 12 | the route is unpaged, so the tool reads all of it and filters and pages itself; needs_action, value_at_risk; note totals by status, what expires in 30, 60, 90 days, risk by warehouse |
| `list_warehouses` | 3 | 3 | note totals: holding stock, empty |
| `get_stock_report` | 24 | 18 | dropped ids, pack size, capacity, conversion columns; added reserved_pct, unavailable_qty; status and warehouse filters read every page; sort allowlist; page totals by status |
| `get_stock_totals` (new) | 24 per line | one record | lines, products, warehouses, by status, out of stock everywhere or in some warehouses, by product, warehouse and category; units never added across products |
| `get_stock_adjustments` | 9 | 13 | reason_label, direction, units, created_on, days_ago, name only for the person; filters product, reason, dates (scan mode) |
| `get_stock_transfers` | 16 | 12 | route, created_on, days_ago; dropped balance columns; filters product, warehouse, dates |
| `get_inventory_analytics` | 7 blocks | 8 blocks | period stated, stock_turnover_days, ranks, share_pct, inventory_value_summary; note warns the scope is the partner and its dealers' whole network; new inputs category_id, limits, territory and zone |
| `get_inventory_audit_logs` | 12 | 11 | name only, created_on, days_ago; filters action_type, product, dates |
| `list_warehouse_details` | 12 | 13 | has_stock (from the stock view), has_manager, status_label; page totals incl. capacity |
| `list_warehouse_managers` | 10 | 7 | mobile and email masked; availability Free, Running a warehouse or Inactive |

## 5. Totals at a glance

17 tools in total: 16 reworked and 1 new. Tests: `tests/tools/partner/test_partner_indents.py` 22, `tests/tools/partner/test_partner_inventory.py` 33, `tests/tools/partner/test_partner_stock_questions.py` 49 (46 questions plus 3 sanity checks). All pass offline.

## 6. Questions

46 questions across the 16 tools were put to the real tools against the fake backend (`tests/fixtures/partner/indents.py`, `tests/fixtures/partner/stock.py`) and compared with plain-Python truth. Result: **46 VALID, 0 GAP, 0 WRONG**, plus 1 known PARTIAL found while writing them.

- PARTIAL (not one of the 46): "How many indents are open?" `get_indent_summary` gives 5 and `list_indents(open_only)` gives 6, because the backend summary has no Draft bucket. The tool says so (`not_in_a_bucket`) and the question is answered by the list.
- A mutation check runs every question against a deliberately wrong truth and requires all to fail, so the check does bite.
- Found and fixed by the check: managers who are inactive were counted as free; they are now "Inactive" and not counted.

Covered: waiting for my approval, open count and value, approval rate, approved without order, oldest open, past expected date, by dealer, by product, biggest indent, why rejected, who approved, stock cover for an indent, dealer credit, month versus month, days to decide; out of stock and low stock lines, real alert count, shortfall, out of stock everywhere, units of a product, value at risk, expiring and expired batches, damaged write-offs, adjustments in a month, who adjusted, transfers of a product and in 30 days, turnover days, category share, audit people, warehouses without manager, inactive, capacity, manager of a warehouse, free managers.

## 7. Backend fixes found

Found by reading the routers and repositories; none checked live. Impact: High wrong or missing answers, or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| PS1 | `GET /indents/analytics` | Refuses a partner (only Dealer, Sub-Dealer, Retailer can call it), so the partner cannot see indent analytics at all | High | Open |
| PS2 | `GET /indents/list-indents` | `sort_by=total_value` is not a column and silently falls back to the creation date; the list does not say so | High | Open |
| PS3 | `GET /entity/{id}/critical-alerts` | One row per batch, and the total counts batches, so a product with 3 batches shows as 3 alerts and the dashboard figure disagrees | High | Open |
| PS4 | `GET /inventories/analytics` | Scope is the partner plus every warehouse of its dealers, not the partner's own stock; the response does not say so | High | Open |
| PS5 | `GET /entity/{id}/stock-aging` | No paging: every batch in one response, no total | Medium | Open |
| PS6 | stock status | Low stock is 25 or fewer in the report but the reorder level differs per alert row and the dashboard has no definition | Medium | Open |
| PS7 | adjustments, transfers, audit logs | No filter by product, reason, warehouse or dates | Medium | Open |
| PS8 | `GET /indents/audit-logs` | No filter by indent; the reject reason is only inside the description text | Medium | Open |
| PS9 | `GET /indents/get-indent/{id}` | `dealer_info` sends GST number, address, credit limit data and deposit; contact mobile and email unmasked | Medium | Open |
| PS10 | audit logs | `performed_by` is an object (name, email, avatar) on some routes and a plain name on others | Medium | To verify |
| PS11 | `GET /warehouses-management` | Lists inactive warehouses while `/warehouses` lists active ones only, so stock cannot be matched for inactive ones | Low | Open |
| PS12 | `GET /indent-summary` | No Draft bucket, so total does not equal the sum of the buckets | Low | Open |

### Fixes the AI layer works around

| Backend fix | Workaround | Cost |
|---|---|---|
| PS1 | analytics built from a list scan | up to 20 requests |
| PS2 | sends `grand_total` | none |
| PS3 | collapse per product per warehouse | up to 20 requests |
| PS5, PS7 | read all, filter in the tool | 1 to 20 requests |

## 8. Notes for the lead

- `stock_metrics.read_all` reads a route with no 100-row cap by using `_base._prepare` and `_response_failure` (private helpers). A public raw-read helper in `_base.py` would be cleaner.
- `tests/tools/test_core.py::test_org_id_comes_from_context_not_model` now fails: it calls `get_critical_stock_alerts` with `limit=5` and expects only `{"limit": "5"}` on the request. The tool now scans (`limit=100&skip=0`) to collapse batches, which is PS3. I was told not to edit test_core.py; the expected params need to change to `{"limit": "100", "skip": "0"}` or the test should use another tool.

## 9. Checklist

- [x] Backend routes read for every tool
- [x] Tools reworked one by one
- [x] New tool `get_stock_totals`
- [x] Questions checked on made-up data
- [x] Backend fixes written (PS1 to PS12)
- [x] TOOLS.md rows written to `tools-md-rows.md` (TOOLS.md itself not touched)
- [ ] Not done: no live check, nothing committed, TOOLS.md and `test_core.py` left for the lead
