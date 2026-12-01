"""Sub-Dealer inventory and warehouses (SDL002): inventory_service/routers and order_service /my-products.

Roles: every inventory GET is guarded by a RoleChecker that lists "Sub-Dealer Admin" and "Sub-Dealer"
(inventory_routers.py:30), so both roles may use these tools.

The /entity/{entity_id}/... routes do not check that entity_id is the caller's (inventory_routers.py:
107-118, 226-240, 247-256), and the warehouse-id routes do not check the warehouse belongs to the
caller (:164, :280). That is why {org_id} comes from the login here.

Not exposed: /warehouse/{warehouse_id}/products and .../batches (caller-supplied warehouse id, no
ownership check); /warehouse and /warehouse/assignments (assignments take an entity_id from the
caller); /inventories/audit-logs (low value); /entity/{id}/export and /analytics/export (downloads);
/partner/{id}/turnover and /dealer/{id}/turnover (login-only with a caller-supplied id); all POST
routes (transfer, adjustment, purchase stock-in). Inventory analytics is under Reports (SDL005).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Skip, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_inventory_dashboard(config: RunnableConfig):
    """Stock figures for the sub-dealer's own entity: total SKUs, in stock, low or out of stock and
    active warehouses. Use for broad "how is my stock" questions. For which products are low use
    get_sub_dealer_critical_stock_alerts."""
    return await call(config, "/inventories/dashboard")


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_critical_stock_alerts(
    config: RunnableConfig,
    warehouse_id: Text("Only this warehouse, id from list_sub_dealer_warehouses") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Products that are out of stock or low on stock, by name, category and warehouse with the
    quantity, for the sub-dealer's own entity. Use for "what is running low" or "which products are
    out of stock". For only totals use get_sub_dealer_inventory_dashboard."""
    return await call(config, "/inventories/entity/{org_id}/critical-alerts", dict(
            warehouse_id=warehouse_id, skip=skip, limit=limit))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_aging(
    config: RunnableConfig,
    search: Text("Product name, batch number, warehouse name or city") = None,
):
    """Batch-wise stock ageing by expiry date: product, batch number, available and expired quantity,
    warehouse, stock value, expiry date and days to expiry. Use for "which stock is near expiry" or
    "expired batches". For plain quantities use get_sub_dealer_stock_report."""
    return await call(config, "/inventories/entity/{org_id}/stock-aging", dict(search=search))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def list_sub_dealer_warehouses(config: RunnableConfig):
    """The sub-dealer's own warehouses by name, with whether each holds stock. Use for "what warehouses
    do I have". The warehouse id it gives can filter get_sub_dealer_critical_stock_alerts. For
    quantities use get_sub_dealer_stock_report."""
    return await call(config, "/inventories/warehouses")


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_report(
    config: RunnableConfig,
    search: Text("Product name or code") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Stock by warehouse and product for the sub-dealer's own entity: product, category, warehouse and
    quantity. Use for "how much of product X do I have". Filter by product name or code. For near-
    expiry stock use get_sub_dealer_stock_aging."""
    return await call(config, "/inventories/entity/{org_id}/stock-report", dict(search=search, skip=skip, limit=limit))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def list_sub_dealer_products_in_stock(
    config: RunnableConfig,
    search: Text("Product name") = None,
):
    """Distinct products currently in stock across all the sub-dealer's warehouses, with SKU code,
    brand, category, selling price, GST and total available quantity. Use for "what products do I
    have in stock". Always the sub-dealer's own stock, not its parent's."""
    return await call(config, "/orders/my-products", dict(search=search))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_adjustments(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of manual stock adjustments for the sub-dealer's own entity: product, warehouse, batch,
    adjustment quantity and reason (damage, expired, manual). Use for "what stock adjustments were
    made". For moves between warehouses use get_sub_dealer_stock_transfers."""
    return await call(config, "/inventories/entity/{org_id}/stock-adjustments", dict(skip=skip, limit=limit))


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_transfers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of stock transfers between the sub-dealer's own warehouses: product, from and to
    warehouse, quantity, batch and who did it. Use for "recent stock transfers". For damage or
    write-off changes use get_sub_dealer_stock_adjustments."""
    return await call(config, "/inventories/entity/{org_id}/stock-transfers", dict(skip=skip, limit=limit))
