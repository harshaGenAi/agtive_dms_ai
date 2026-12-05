# Sub-Dealer inventory (SDL002): module file, 2026-12-04

## 1. Goal
Rework the 8 inventory tools so each keeps only the fields a question needs, adds worked-out fields (unavailable stock, days to expiry, value at risk, stock value), reads every page for totals, and lists removed fields. Offline only: no live check was run.

## 2. Base endpoint
`{BASE}/inventories/...` (inventory_service) and `/orders/my-products` (order_service). The own entity id comes from the login.

## 3. Backend endpoints used
| Endpoint | Tool |
|---|---|
| `GET /inventories/dashboard` | `get_sub_dealer_inventory_dashboard` |
| `GET /inventories/entity/{org_id}/critical-alerts` | `get_sub_dealer_critical_stock_alerts` |
| `GET /inventories/entity/{org_id}/stock-aging` | `get_sub_dealer_stock_aging` |
| `GET /inventories/warehouses` | `list_sub_dealer_warehouses` |
| `GET /inventories/entity/{org_id}/stock-report` | `get_sub_dealer_stock_report`, `get_sub_dealer_stock_totals` |
| `GET /orders/my-products` | `list_sub_dealer_products_in_stock` (also used by Catalog SDL010) |
| `GET /inventories/entity/{org_id}/stock-adjustments` | `get_sub_dealer_stock_adjustments` |
| `GET /inventories/entity/{org_id}/stock-transfers` | `get_sub_dealer_stock_transfers` |
| `GET /inventories/audit-logs` | `get_sub_dealer_inventory_audit_logs` |

Not exposed: exports, `/warehouse/{id}/products` and `/batches` (caller-supplied warehouse id), `/warehouse/assignments`, `/inventories/my-products` (a form picker), turnover routes, `/inventories/analytics` (Reports SDL005), all POST routes.

## 4. Tools before (8)
dashboard, critical alerts, stock aging, warehouses, stock report, products in stock, adjustments, transfers.

## 5. Backend behaviour that shaped the tools
- Critical-alerts sends one row per batch, repeating the warehouse balance on each row; `status` is Critical or Warning. Summing rows overcounts. The tool collapses to one alert per product per warehouse.
- `/orders/my-products` has no paging, lists only products with stock above zero in active warehouses, and the shared `call` would cut it at 100 rows; `sub_dealer_inventory_totals.read_stock_products` reads it whole.
- Aging has no paging.
- The `/entity/{id}/...` routes do not check that the id is the caller's (SD-V1); the id comes from the login.

## 6. Tool by tool

### get_sub_dealer_inventory_dashboard (changed)
Headline figures. **Kept:** total SKUs, in stock, low, out of stock, active warehouses. **Added:** in_stock_pct, at_risk counts. **Removed:** raw ids and internal flags.

### get_sub_dealer_critical_stock_alerts (changed)
One alert per product per warehouse, 25 default. **Inputs:** warehouse_id, alert_type, search, skip, limit. **Kept:** product_name, category_name, warehouse_id, warehouse_name, quantity, reserved_qty, damaged_qty, expired_qty, available_qty, reorder_level, alert_type, status. **Added:** shortfall, batch_count, batch_numbers. **Removed:** per-batch repeats of the balance, product and batch ids.

### get_sub_dealer_stock_aging (changed)
Batch-wise ageing, earliest expiry first, reads every page. **Inputs:** search, status, expiring_within_days, warehouse, skip, limit. **Kept:** product_name, batch_number, category, warehouse_name, available_qty, expired_qty, stock_value, expiry_date, stock_status. **Added:** days_to_expiry, needs_action, value_at_risk; note totals by status. **Removed:** ids, manufacture dates.

### list_sub_dealer_warehouses (changed)
**Kept:** warehouse_id, warehouse_name. **Added:** has_stock; note counts. **Removed:** addresses, GPS, contact names and phones.

### get_sub_dealer_stock_report (changed)
Stock by warehouse and product, 25 default. **Inputs:** search, status, warehouse, sort_by, sort_dir, skip, limit. **Kept:** product_name, category_name, brand_name, warehouse_id, warehouse_name, quantity, reserved_qty, damaged_qty, expired_qty, available_qty, inventory_status, uom, sales_uom, available_sales_uom_quantity. **Added:** batch_count, worst_batch_status, reserved_pct, unavailable_qty. **Removed:** product, batch and warehouse internal ids, image links. Status and warehouse filters use the scan path.

### get_sub_dealer_stock_totals (new)
Totals over every stock line: lines, products, warehouses, products out of stock everywhere, low stock, reserved, damaged and expired units, by status and warehouse. **Inputs:** search, warehouse.

### list_sub_dealer_products_in_stock (changed)
Distinct products in stock, fewest units first, 25 default, reads past 100. **Inputs:** search, category, low_below, skip, limit. **Kept:** sku_code, product_name, brand_name, category, gst_percentage, total_available_qty, warehouses (warehouse_name, available_qty). **Added:** warehouse_count; `catalogue_price` (was selling_price) and `mrp` (was standard_price); note `stock_totals`. **Removed:** sku and product ids, images.

### get_sub_dealer_stock_adjustments (changed)
**Inputs:** product, reason, date_from, date_to, skip, limit. **Kept:** product_name, warehouse_name, batch_number, adjustment, reason, performed_by, remarks (masked), created_at. **Added:** reason_label, direction, units, created_on, days_ago; note totals.

### get_sub_dealer_stock_transfers (changed)
**Inputs:** product, warehouse, date_from, date_to, skip, limit. **Kept:** product_name, from_warehouse, to_warehouse, quantity, performed_by, batch_number, available_before, available_after, created_at. **Added:** route, created_on, days_ago.

### get_sub_dealer_inventory_audit_logs (new)
**Inputs:** action_type, product, date_from, date_to, skip, limit. **Kept:** action_type, product_name, from_warehouse_name, to_warehouse_name, quantity, batch_number, performed_by, remark (masked), created_at. **Added:** created_on, days_ago.

## 7. New tools
`get_sub_dealer_stock_totals`, `get_sub_dealer_inventory_audit_logs`. Tools after: 10.

## 8. Questions
| Question | Class | Tool |
|---|---|---|
| How many products are low on stock? | Tool | get_sub_dealer_inventory_dashboard |
| Which products are out of stock? | Tool | get_sub_dealer_critical_stock_alerts |
| What expires in the next 30 days? | Tool | get_sub_dealer_stock_aging (expiring_within_days) |
| How much stock value is at risk of expiry? | Compute | get_sub_dealer_stock_aging note totals |
| How much of product X do I hold, by warehouse? | Tool | get_sub_dealer_stock_report |
| Total units reserved or damaged? | Compute | get_sub_dealer_stock_totals |
| What can I sell now? | Tool | list_sub_dealer_products_in_stock |
| Who adjusted stock last week and why? | Tool | get_sub_dealer_stock_adjustments |
| What did I move between warehouses? | Tool | get_sub_dealer_stock_transfers |
| Every stock action on product X | Tool | get_sub_dealer_inventory_audit_logs |
| Stock value at buying price | Combine | list_sub_dealer_products_in_stock + SDL010 get_sub_dealer_catalog_stock_summary |
| Transfer or adjust stock | Gap | read-only; POST not exposed |
| Stock turnover | Gap | turnover routes take a caller id; analytics under Reports |

## 9. Backend fixes
| Id | Severity | File and line | Problem |
|---|---|---|---|
| SD-V1 | High | inventory_routers.py:107-118, 226-262, 270-290 | `/entity/{id}/...` routes do not check the id is the caller's; any logged-in user can read another entity's stock (like DS1). Tools send the id from the login. |
| SD-V2 | Medium | inventory critical-alerts | One row per batch repeating the warehouse balance; the `total` and any sum are wrong (like DS4). |
| SD-V3 | Low | stock-adjustments, stock-transfers, audit-logs | No product or date filter; tools filter after reading. |
| SD-V4 | Low | stock-aging | No paging. |
| SD-V5 | Low | order_service `/orders/my-products` | No paging; only stock above zero in active warehouses, so zero-stock products are missing. |
| SD-V6 | Low | `/inventories/analytics` | Covers the sub-dealer plus its descendants; belongs to Reports (SDL005). |

## 10. Checklist
- [x] Fields kept and removed listed per tool.
- [x] Totals read every page; cap reported in `note.scan`.
- [x] Both response shapes handled; odd shapes tested.
- [x] Own id from login; phones and emails masked in remarks.
- [x] 25 rows default.
- [x] Tests: `ai-layer/tests/tools/sub_dealer/test_sub_dealer_inventory.py` (18 pass).
- [x] Offline question check: each Tool/Compute question is answered by its mapped tool against the fixture; Gap rows need other modules or backend work.
