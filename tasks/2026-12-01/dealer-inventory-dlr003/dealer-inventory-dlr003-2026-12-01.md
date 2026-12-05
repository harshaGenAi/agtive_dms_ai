# Dealer Inventory (DLR003, analytics DLR010): module file (2026-12-01)

Method: `tasks/MODULE_WORKFLOW.md`. The dealer's inventory routes are the same routes, with the same field shapes, as the partner's, so this module reuses `tools/partner/inventory/metrics.py` and `order_scan.py` for the field lists and arithmetic. **The per-tool field lists (total, kept, removed, added, numbers) are therefore the entries of `tasks/2026-12-01/partner-indent-stock-prt005/partner-indent-stock-prt005-2026-12-01.md`, section 4, for the twin tool**; this file records what is different for a dealer. Tests: `tests/tools/dealer/test_dealer_inventory.py` (27), which runs every dealer tool on the partner stock fixture and checks it gives its partner twin's answer, with the path built from the dealer's own id.

## 1. Goal and scope

A dealer asks how much stock it has, what is running out, what is near expiry, and what was moved or corrected. In scope: reads. Out of scope: writes (transfer, adjustment, stock-in), exports, warehouse management (create, edit), the product pickers.

## 2. Base endpoints

`{base_url}/inventories/...` (inventory_service, `inventory_main.py`, gateway `/api/v1/inventories/`), header `Authorization: Bearer <user token>`. `{org_id}` is filled from the login, never from the model.

## 3. Backend endpoints, by use

| Route | Screen | Status |
|---|---|---|
| GET /dashboard | DLR003 | Tool |
| GET /entity/{org_id}/critical-alerts | DLR003 | Tool |
| GET /entity/{org_id}/stock-report | DLR003 | Tool (two: lines, totals) |
| GET /entity/{org_id}/stock-aging | DLR003 | Tool |
| GET /entity/{org_id}/stock-adjustments, /stock-transfers | DLR003 | Tool |
| GET /warehouses | DLR003 | Tool |
| GET /analytics | DLR010 | Tool |
| GET /audit-logs | none | New tool |
| GET /entity/{id}/export, /analytics/export | downloads | Skipped |
| GET /{partner,dealer}/{id}/turnover, /warehouse/{id}/products, /warehouse/{id}/product/{sku}/batches | caller-supplied id, no ownership check | Skipped |
| GET /my-products | form picker | Skipped |
| POST /transfer, /adjustment, /purchase-stock-in | writes | Skipped |
| GET/POST /warehouses-management... | partner warehouse management | Skipped (not a dealer screen) |

## 4. Tools before the rework (8)

`get_my_inventory_dashboard`, `get_my_critical_stock_alerts`, `get_my_stock_aging`, `list_my_warehouses`, `get_my_stock_report`, `get_my_stock_adjustments`, `get_my_stock_transfers` (DLR003), `get_my_inventory_analytics` (DLR010). All returned the raw backend rows, 10 at a time.

## 5. Tool by tool

Each entry: twin partner tool, and what differs.

| Dealer tool | Partner twin (entry to read) | Differences for a dealer |
|---|---|---|
| get_my_inventory_dashboard | get_inventory_dashboard | none. Adds in_stock_pct, low_out_of_stock_pct, skus_per_warehouse and the alert split (lines out / low, products, warehouses affected). |
| get_my_critical_stock_alerts | get_critical_stock_alerts | none. Collapses the backend's one-row-per-batch into one alert per product per warehouse (the backend total counts a product once per batch). New inputs `alert_type`, `search`. |
| get_my_stock_aging | get_stock_aging | none. Reads every batch (the backend does not page); new inputs `status`, `expiring_within_days`, `warehouse`; the note has totals by status, 30/60/90 day expiry, value at risk by warehouse. |
| list_my_warehouses | list_warehouses | none. Trimmed to id, name, has_stock; the note counts warehouses, with stock, empty. |
| get_my_stock_report | get_stock_report | none. 25 lines by default; `status` and `warehouse` read every line and filter; `sort_by`, `sort_dir`. |
| **get_my_stock_totals** (new) | get_stock_totals | none. Totals over every line: by status, warehouse, category and product (top 15 and lowest 15), products out of stock everywhere. Reason: "how much of X do I have in total" and "stock by warehouse" cannot be answered from one page. |
| get_my_stock_adjustments | get_stock_adjustments | none. New inputs `product`, `reason`, dates (the backend has none; the tool reads every row). |
| get_my_stock_transfers | get_stock_transfers | none. New inputs `product`, `warehouse`, dates. |
| get_my_inventory_analytics | get_inventory_analytics | `territory_name` and `zone_name` are **not exposed** (partner-only filters on a dealer's own stock; the geography ids need ids the model cannot know). New: `category_id`, `fast_moving_limit`, `slow_moving_limit`. **Caution** in the description: for a dealer the figures cover its own warehouses AND every sub-dealer and retailer beneath it (`_resolve_inventory_entity_scope`). |
| **get_my_inventory_audit_logs** (new) | get_inventory_audit_logs | none. `GET /inventories/audit-logs` is scoped to the caller's own entity (`current_user.org_id`). Inputs `action_type`, `product`, dates. |

Removed fields, in short (full lists in the partner entries): internal ids (sku_id, category_id, batch ids), user ids, image links, duplicate quantity aliases. Privacy: names only for who made a change (`om._person`); no phone or email in any inventory row.

## 6. Questions

| Question | Status | Tool |
|---|---|---|
| How is my stock? How many SKUs are in stock / low / out? | Tool | get_my_inventory_dashboard |
| What is out of stock or running low? What should I reorder? | Tool | get_my_critical_stock_alerts (`shortfall`) |
| How much of product X do I have (in total, per warehouse)? | Compute | get_my_stock_totals (`search`), get_my_stock_report |
| What is out of stock in warehouse Y? | Tool | get_my_stock_report (`status`, `warehouse`) |
| Which products are out of stock everywhere? | Compute | get_my_stock_totals |
| How many products do I stock; stock by warehouse / category? | Compute | get_my_stock_totals |
| What is near expiry, what expired, how much value is at risk? | Compute | get_my_stock_aging (note `totals`) |
| Which warehouses do I have, and which is empty? | Tool | list_my_warehouses |
| What stock corrections were made; how much was written off as damaged? | Compute | get_my_stock_adjustments (`reason`) |
| What did I move between warehouses? | Tool | get_my_stock_transfers |
| Who adjusted or moved stock this week? | Tool | get_my_inventory_audit_logs |
| Which products move slowly / fast? Stock turnover? Stock value by category? | Tool | get_my_inventory_analytics |
| What is my own stock worth (not my network's)? | Gap | analytics value covers the network (DS2); the stock report has quantities only, no value |

## 7. Check of the questions (offline)

`tests/tools/dealer/test_dealer_inventory.py`: 19 twin checks (each tool, with and without filters, on the partner stock fixture whose true answers the partner question check already verified), the dealer id in every entity path whatever the model sends, the geography inputs absent, the analytics caution present, odd reply shapes. 27 tests, all pass. No WRONG. Not checked against a real dealer login (Open: DS3).

## 8. Backend fixes found

| Id | Impact | Status | Problem | What the AI layer does |
|---|---|---|---|---|
| DS1 | High | Open | `/inventories/entity/{id}/stock-report` does not check the entity against the caller (doc 8 finding 3, repeated for the other `entity/{id}` routes in `inventory_routers.py`). | The id is filled from the login, never from the model. |
| DS2 | Medium | Open | `/inventories/analytics` for a DEALER covers the dealer plus every descendant dealer, sub-dealer and retailer (`_resolve_inventory_entity_scope`), so "my stock value" is the network's. | Said in the tool description; `get_my_stock_totals` gives the dealer's own quantities. |
| DS3 | Low | To verify | The dealer's menu has no permission row for inventory beyond DLR003; the routes were read from code, and no live dealer login was run against them. | Offline check only. |
| DS4 | Medium | Open | `critical-alerts` sends one row per batch and its `total` counts a product once per batch. | The tool collapses rows and reports the real number. |
| DS5 | Low | Open | `stock-adjustments`, `stock-transfers` and `audit-logs` have no product, date or reason filter. | The tool reads every row and filters here. |
| DS6 | Low | Open | `stock-aging` sends every batch at once with no paging. | The tool pages here and the total is exact. |

## 9. Notes for the lead

- **`tools/_base.py`**: the partner inventory work used two private raw-read helpers; this module imports only the public `scan_orders` and `package_result` and the partner `read_all`, so nothing in `_base.py` is needed. Open decision 3 of the handoff (a public raw-read helper) still stands.
- Stock helpers are imported from `tools/partner/inventory/metrics.py`; this module changes no partner file.

## 10. Checklist

- [x] Tools: 8 existing reworked, 2 new (get_my_stock_totals, get_my_inventory_audit_logs). 10 in all.
- [x] Tests written and passing (`tests/tools/dealer/test_dealer_inventory.py`); core and new_reads tests run, no shared test broken by this module.
- [x] `tools-md-rows.md` in this folder (the lead merges it into `tools/dealer/TOOLS.md`).
- [ ] Live check: not part of the flow.
