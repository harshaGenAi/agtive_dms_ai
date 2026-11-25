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
    """Stock figures for the sub-dealer's own entity: totals and health. Use for broad
    "how is my stock" questions."""
    return await call(config, "/inventories/dashboard")


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_critical_stock_alerts(
    config: RunnableConfig,
    warehouse_id: Text("Only this warehouse, id from list_sub_dealer_warehouses") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Products that are out of stock or low on stock, by name, for the sub-dealer's own entity."""
    return await call(config, "/inventories/entity/{org_id}/critical-alerts", locals())


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_aging(
    config: RunnableConfig,
    search: Text("Product name, batch number, warehouse name or city") = None,
):
    """Batch-wise stock ageing by expiry date for the sub-dealer's own entity. Use for near-expiry
    or old stock questions."""
    return await call(config, "/inventories/entity/{org_id}/stock-aging", locals())


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def list_sub_dealer_warehouses(config: RunnableConfig):
    """The sub-dealer's own warehouses with location and whether they hold stock."""
    return await call(config, "/inventories/warehouses")


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_report(
    config: RunnableConfig,
    search: Text("Product name or code") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Stock by warehouse and product for the sub-dealer's own entity. Use for
    "how much of product X do I have"."""
    return await call(config, "/inventories/entity/{org_id}/stock-report", locals())


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def list_sub_dealer_products_in_stock(
    config: RunnableConfig,
    search: Text("Product name") = None,
):
    """Distinct products currently in stock across all the sub-dealer's warehouses, with the
    availability in each warehouse. Always the sub-dealer's own stock."""
    return await call(config, "/orders/my-products", locals())


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_adjustments(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of manual stock adjustments (damage, expired, manual, with reason) for the
    sub-dealer's own entity."""
    return await call(config, "/inventories/entity/{org_id}/stock-adjustments", locals())


@sub_dealer_tool(module="SDL002", roles=BOTH)
async def get_sub_dealer_stock_transfers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of stock transfers between the sub-dealer's warehouses."""
    return await call(config, "/inventories/entity/{org_id}/stock-transfers", locals())
