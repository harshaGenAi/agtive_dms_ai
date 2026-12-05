"""Sub-Dealer inventory and warehouses (SDL002): inventory_service/routers and order_service /my-products.

Roles: every inventory GET is guarded by a RoleChecker that lists "Sub-Dealer Admin" and "Sub-Dealer" (inventory_routers.py:30), so both
roles may use these tools.

The /entity/{entity_id}/... routes do not check that entity_id is the caller's (inventory_routers.py:107-118, 226-262, 270-290), and the
warehouse-id routes do not check the warehouse belongs to the caller. That is why {org_id} comes from the login here.

The routes behave the same for a sub-dealer as for a dealer, so these tools use the partner helpers (tools/partner/stock_metrics.py) for
the field lists and the arithmetic, and the dealer inventory tools as the model. Each tool keeps only the fields a question needs and adds
worked-out ones. The fields left out, and why, are listed in tasks/2026-12-04/sub_dealer-inventory-sdl002/.

Not exposed: exports (file downloads); /warehouse/{id}/products and .../batches (caller-supplied warehouse id, no ownership check);
/warehouse and /warehouse/assignments (assignments take an entity_id from the caller); /inventories/my-products (a picker that feeds the
adjustment and transfer forms); /partner/{id}/turnover and /dealer/{id}/turnover (login-only with a caller-supplied id); all POST routes
(transfer, adjustment, purchase stock-in). /inventories/analytics is under Reports (SDL005); it covers the sub-dealer and everything beneath it.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Limit, Num, Skip, SortDir, Text, _result, call, package_result, sub_dealer_tool
from tools.partner.inventory.metrics import (ADJUSTMENT_FIELDS, ADJUSTMENT_SCAN_FIELDS, AGING_FIELDS, ALERT_FIELDS, ALERT_SCAN_FIELDS,
                                     INVENTORY_AUDIT_FIELDS, INVENTORY_AUDIT_SCAN_FIELDS, REASON_LABELS, STOCK_REPORT_FIELDS,
                                     STOCK_SCAN_FIELDS, STOCK_STATUSES, TRANSFER_FIELDS, TRANSFER_SCAN_FIELDS, WAREHOUSE_STOCK_FIELDS,
                                     add_aging_flags, add_alert_page_figures, add_dashboard_figures, add_stock_report_figures,
                                     add_transfer_figures, add_warehouse_stock_figures, collapse_alerts, has, in_range, page, read_all,
                                     rows_of, summarise_aging, summarise_alerts, summarise_stock)
from tools.retailer.dashboard.totals import scan_list, scan_note
from tools.sub_dealer.inventory import metrics as sm
from tools.sub_dealer.inventory.totals import read_stock_products

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
DEFAULT_PAGE = 25            # the backend's own default is 10 (20 for the audit log)
ALERTS, REPORT = "/inventories/entity/{org_id}/critical-alerts", "/inventories/entity/{org_id}/stock-report"
ADJUSTMENTS, TRANSFERS = "/inventories/entity/{org_id}/stock-adjustments", "/inventories/entity/{org_id}/stock-transfers"

_REASON_CODES = {label: code for code, label in REASON_LABELS.items()}


def _note(scan: Any, what: str) -> dict[str, Any]:
    return scan_note(scan, what)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_inventory_dashboard(config: RunnableConfig):
    """The sub-dealer's own stock headline figures: total SKUs, in stock, low or out of stock and active warehouses, with in_stock_pct,
    low_out_of_stock_pct and skus_per_warehouse worked out. It also reads the alerts, so `alerts` splits the low-and-out figure: lines
    out of stock and lines low on stock (a line is one product in one warehouse), the products and the warehouses affected. Use for broad
    "how is my stock" questions. For which products are low use get_sub_dealer_critical_stock_alerts."""
    first = await call(config, "/inventories/dashboard", enrich=add_dashboard_figures, record=True)
    try:
        body = json.loads(first[0])
    except (TypeError, ValueError):
        return first
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, _failed = await scan_list(config, ALERTS, {}, ALERT_SCAN_FIELDS)
    if scan is None:
        body["note"]["alerts"] = "the alerts could not be read, so the split of low and out of stock is not here"
        return _result(body)
    body["data"]["alerts"] = summarise_alerts(scan.rows)
    body["note"].update(_note(scan, "alert_rows"))
    return _result(body)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_critical_stock_alerts(
    config: RunnableConfig,
    warehouse_id: Text("Only this warehouse, id from list_sub_dealer_warehouses") = None,
    alert_type: Choice("Only this kind of alert", "Out of Stock", "Low Stock") = None,
    search: Text("Part of a product name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the products that are out of stock or low on stock, one alert per product per warehouse (the backend sends one row per
    batch, so the tool collapses them and the total is the real number of alerts), most urgent first, 25 unless you pass a limit. Each
    has product, category, warehouse, quantities (on hand, reserved, damaged, expired, available), reorder_level, alert_type, status,
    shortfall (units to reach the reorder level), batch_count and batch_numbers. The note has page_totals (alerts, out of stock, low
    stock, products, warehouses, total shortfall) for this page only. Use for "what is running out" or "what should I reorder". For only
    the counts use get_sub_dealer_inventory_dashboard."""
    scan, failure = await scan_list(config, ALERTS, dict(warehouse_id=warehouse_id), ALERT_SCAN_FIELDS)
    if failure:
        return failure
    alerts = [a for a in collapse_alerts([r for r in scan.rows if isinstance(r, dict)])
              if (not alert_type or a.get("alert_type") == alert_type) and has(a, search, "product_name")]
    return package_result({"data": page(alerts, skip, limit, DEFAULT_PAGE), "total": len(alerts)}, scan.source,
                          ALERT_FIELDS, add_alert_page_figures, note=_note(scan, "alert_rows"))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_aging(
    config: RunnableConfig,
    search: Text("Product name, batch number, warehouse name or city") = None,
    status: Choice("Batch status", "GOOD", "EXPIRING SOON", "EXPIRED", "OUT OF STOCK") = None,
    expiring_within_days: Num("Only batches that expire within this many days (not already expired)", ge=0, le=3650) = None,
    warehouse: Text("Part of a warehouse name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists batch-wise stock ageing for the sub-dealer's own entity, earliest expiry first, 25 batches unless you pass a limit (the
    backend sends every batch at once, so the tool reads them all and the total is exact): product, batch, category, warehouse,
    available and expired quantity, stock value, expiry date, days to expiry, stock status (GOOD, EXPIRING SOON within 30 days,
    EXPIRED, OUT OF STOCK), needs_action and value_at_risk. The note has `totals` over every batch that matches: batches and value by
    status, what expires within 30, 60 and 90 days, and the value at risk by warehouse. Use for "what is near expiry", "which batches
    expired" or "how much stock value is at risk"."""
    got, failure = await read_all(config, "/inventories/entity/{org_id}/stock-aging", dict(search=search))
    if failure:
        return failure
    payload, source = got
    batches = rows_of(payload)
    for b in batches:
        add_aging_flags(b)
    kept = [b for b in batches
            if (not status or str(b.get("stock_status")) == status) and has(b, warehouse, "warehouse_name")
            and (expiring_within_days is None
                 or (b.get("days_to_expiry") is not None and 0 <= float(b["days_to_expiry"]) <= expiring_within_days
                     and str(b.get("stock_status")) != "EXPIRED"))]
    return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, source, AGING_FIELDS,
                          note={"totals": summarise_aging(kept)})


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def list_sub_dealer_warehouses(config: RunnableConfig):
    """Lists the sub-dealer's own active warehouses: warehouse id, name and whether each holds stock, with the note's totals (how many
    warehouses, how many hold stock, how many are empty). Use for "which warehouses do I have" or "which warehouse is empty". The
    warehouse id can filter get_sub_dealer_critical_stock_alerts. For the stock inside them use get_sub_dealer_stock_report."""
    return await call(config, "/inventories/warehouses", fields=WAREHOUSE_STOCK_FIELDS, enrich=add_warehouse_stock_figures)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_report(
    config: RunnableConfig,
    search: Text("Product name or code") = None,
    status: Choice("Stock status of the line", *STOCK_STATUSES) = None,
    warehouse: Text("Part of a warehouse name") = None,
    sort_by: Choice("Sort column", "product_name", "category", "warehouse_name", "total", "reserved_qty", "damaged_qty",
                    "expired_qty", "available_qty") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns current stock by warehouse and product for the sub-dealer's own entity, one line per product per warehouse, 25 lines
    unless you pass a limit (at most 100, with the total): product, category, brand, warehouse, quantity on hand, reserved, damaged,
    expired and available, the stock status (Out of Stock, Low Stock up to 25 units, Moderate Stock, Healthy), unit, the available
    quantity in the sale unit, batch count, the worst batch status, reserved_pct and unavailable_qty. The note has page_totals for this
    page only. status and warehouse make the tool read every line and filter here, so the total is exact. Use for "how much of product
    X do I have" or "what is out of stock in warehouse Y". For the total of a product across warehouses, or stock by warehouse, use
    get_sub_dealer_stock_totals."""
    if status or warehouse:
        scan, failure = await scan_list(config, REPORT, dict(search=search, sort_by=sort_by, sort_dir=sort_dir), STOCK_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if isinstance(r, dict) and (not status or r.get("inventory_status") == status)
                and has(r, warehouse, "warehouse_name")]
        return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, scan.source,
                              STOCK_REPORT_FIELDS, add_stock_report_figures, note=_note(scan, "lines"))
    return await call(config, REPORT, dict(search=search, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=STOCK_REPORT_FIELDS, enrich=add_stock_report_figures)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_totals(
    config: RunnableConfig,
    search: Text("Product name or code: narrows every figure to matching products") = None,
    warehouse: Text("Part of a warehouse name") = None,
):
    """Totals over ALL the sub-dealer's stock lines, not one page: lines, products and warehouses; the products out of stock in every
    warehouse and those out in some; stock lines by status; by warehouse (product lines, out of stock, low stock); by category
    (products, lines); and by product (top 15 by available quantity and the 15 lowest), each summed across its warehouses. Quantities of
    different products are never added together (different units). With `search` the matching products also get their per-warehouse
    lines. Use for "how much of product X do I have in total", "which products are out of stock everywhere", "stock by warehouse" or "how
    many products do I stock". If the note says scan.complete is false, only the first lines were read."""
    scan, failure = await scan_list(config, REPORT, dict(search=search), STOCK_SCAN_FIELDS)
    if failure:
        return failure
    rows = [r for r in scan.rows if isinstance(r, dict) and has(r, warehouse, "warehouse_name")]
    data = {"scope": {k: v for k, v in dict(search=search, warehouse=warehouse).items() if v}, **summarise_stock(rows, search)}
    return package_result({"data": data}, scan.source, record=True, note=_note(scan, "lines"))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def list_sub_dealer_products_in_stock(
    config: RunnableConfig,
    search: Text("Product name") = None,
    category: Text("Part of a category name") = None,
    low_below: Num("Only products with fewer than this many units in stock", ge=1, le=100000) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The distinct products currently in stock in the sub-dealer's own active warehouses, fewest units first, 25 unless you pass a limit
    (the backend sends them all at once, so the total is exact): name, SKU, brand, category, catalogue_price and MRP, GST, total
    available quantity and the quantity in each warehouse. Only products with stock above zero are listed, so an out-of-stock product is
    absent, not zero. catalogue_price is the product's own price, not the sub-dealer's buying price. The note has stock_totals (products,
    total units, units by category) over every product before the filters. Use for "what products do I have in stock", "how much stock
    of X" or "which products are running low" (low_below). Always the sub-dealer's own stock, not its parent's. For stock by warehouse
    line use get_sub_dealer_stock_report; for the catalog products that are NOT in stock use get_sub_dealer_catalog_stock_summary."""
    got, failure = await read_stock_products(config, search)
    if failure:
        return failure
    rows, source, note = got
    needle = (category or "").strip().lower()
    if needle:
        rows = [r for r in rows if needle in str(r.get("category") or "").lower()]
    if low_below:
        rows = [r for r in rows if isinstance(r.get("total_available_qty"), (int, float)) and r["total_available_qty"] < low_below]
    rows.sort(key=lambda r: (not isinstance(r.get("total_available_qty"), (int, float)), r.get("total_available_qty") or 0))
    return package_result({"data": page(rows, skip, limit, DEFAULT_PAGE), "total": len(rows)}, source, sm.STOCK_PRODUCT_FIELDS, note=note)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_adjustments(
    config: RunnableConfig,
    product: Text("Part of a product name") = None,
    reason: Choice("Why the stock changed", "Damaged", "Expired", "Manual increase") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the history of manual stock adjustments for the sub-dealer's own entity, newest first, 25 unless you pass a limit: product,
    warehouse, batch, the change (adjustment, with direction and units), the reason (Damaged, Expired or Manual increase), who did it,
    remarks (phone numbers and emails masked) and the date. The note has page_totals (count, units added and removed, by reason and
    person) for this page only. product, reason and the dates make the tool read every adjustment and filter here, so the total is exact
    (the backend has no such filters). Use for "what stock corrections were made" or "how much was written off as damaged". For moves
    between warehouses use get_sub_dealer_stock_transfers."""
    if product or reason or date_from or date_to:
        scan, failure = await scan_list(config, ADJUSTMENTS, {}, ADJUSTMENT_SCAN_FIELDS)
        if failure:
            return failure
        code = _REASON_CODES.get(reason or "")
        kept = [r for r in scan.rows if isinstance(r, dict) and has(r, product, "product_name") and (not code or r.get("reason") == code)
                and in_range(r, date_from, date_to)]
        return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, scan.source, ADJUSTMENT_FIELDS,
                              sm.adjustment_figures, note=_note(scan, "adjustments"))
    return await call(config, ADJUSTMENTS, dict(skip=skip, limit=limit or DEFAULT_PAGE), fields=ADJUSTMENT_FIELDS,
                      enrich=sm.adjustment_figures)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_transfers(
    config: RunnableConfig,
    product: Text("Part of a product name") = None,
    warehouse: Text("Part of the name of the warehouse it left or reached") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the history of stock transfers between the sub-dealer's own warehouses, newest first, 25 unless you pass a limit: product,
    from and to warehouse, quantity, batch, who did it, the source warehouse's stock before and after, the route and the date. The
    note has page_totals (count, by route, units by product, by person) for this page only. product, warehouse and the dates make the
    tool read every transfer and filter here, so the total is exact (the backend has no such filters). Use for "what stock was moved
    between warehouses" or "what did warehouse X send out". For manual corrections use get_sub_dealer_stock_adjustments."""
    if product or warehouse or date_from or date_to:
        scan, failure = await scan_list(config, TRANSFERS, {}, TRANSFER_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if isinstance(r, dict) and has(r, product, "product_name") and in_range(r, date_from, date_to)
                and (not warehouse or has(r, warehouse, "from_warehouse") or has(r, warehouse, "to_warehouse"))]
        return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, scan.source, TRANSFER_FIELDS,
                              add_transfer_figures, note=_note(scan, "transfers"))
    return await call(config, TRANSFERS, dict(skip=skip, limit=limit or DEFAULT_PAGE), fields=TRANSFER_FIELDS, enrich=add_transfer_figures)


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_inventory_audit_logs(
    config: RunnableConfig,
    action_type: Text("Only this action, e.g. TRANSFER, ADJUSTMENT or STOCK_IN") = None,
    product: Text("Part of a product name") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail of inventory actions (stock transfers, adjustments, stock-in) for the sub-dealer's own entity, newest
    first, 25 unless you pass a limit: action, product, from and to warehouse, quantity, batch, remark (masked), who did it (a name)
    and the date, with created_on and days_ago. The note has page_totals (entries, by action and person) for this page only. product
    and the dates make the tool read every entry and filter here, so the total is exact. Use for "who adjusted stock" or "what stock
    movements happened this week". For plain stock levels use get_sub_dealer_stock_report."""
    path = "/inventories/audit-logs"
    if product or date_from or date_to:
        scan, failure = await scan_list(config, path, dict(action_type=action_type), INVENTORY_AUDIT_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if isinstance(r, dict) and has(r, product, "product_name") and in_range(r, date_from, date_to)]
        return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, scan.source, INVENTORY_AUDIT_FIELDS,
                              sm.audit_figures, note=_note(scan, "entries"))
    return await call(config, path, dict(action_type=action_type, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=INVENTORY_AUDIT_FIELDS, enrich=sm.audit_figures)
