"""Dealer inventory and warehouses (DLR003): inventory_service/routers.

{org_id} paths are filled from the logged-in dealer, never from the model. The stock-report
route does not scope by entity in the backend (doc 8 finding 3), which is why the id must come
from the login here.
"""
from langchain_core.runnables import RunnableConfig

from .._base import DateFrom, DateTo, Limit, Skip, Text, call, dealer_tool


@dealer_tool(module="DLR003")
async def get_my_inventory_dashboard(config: RunnableConfig):
    """Stock figures for the dealer's own entity: totals and health. Use for broad
    'how is my stock' questions."""
    return await call(config, "/inventories/dashboard")


@dealer_tool(module="DLR003")
async def get_my_critical_stock_alerts(
    config: RunnableConfig,
    warehouse_id: Text("Only this warehouse") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Products that are out of stock or low on stock, by name, for the dealer's own entity."""
    return await call(config, "/inventories/entity/{org_id}/critical-alerts", locals())


@dealer_tool(module="DLR003")
async def get_my_stock_aging(
    config: RunnableConfig,
    search: Text("Product name, batch number, warehouse name or city") = None,
):
    """Batch-wise stock ageing by expiry date for the dealer's own entity. Use for near-expiry
    or old stock questions."""
    return await call(config, "/inventories/entity/{org_id}/stock-aging", locals())


@dealer_tool(module="DLR003")
async def list_my_warehouses(config: RunnableConfig):
    """The dealer's own warehouses with location and whether they hold stock."""
    return await call(config, "/inventories/warehouses")


@dealer_tool(module="DLR003")
async def get_my_stock_report(
    config: RunnableConfig,
    search: Text("Product name or code") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Stock by warehouse and product for the dealer's own entity. Use for
    "how much of product X do I have"."""
    return await call(config, "/inventories/entity/{org_id}/stock-report", locals())


@dealer_tool(module="DLR003")
async def get_my_stock_adjustments(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of manual stock adjustments (increase or decrease, with reason) for the dealer's own entity."""
    return await call(config, "/inventories/entity/{org_id}/stock-adjustments", locals())


@dealer_tool(module="DLR003")
async def get_my_stock_transfers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of stock transfers between the dealer's warehouses."""
    return await call(config, "/inventories/entity/{org_id}/stock-transfers", locals())


@dealer_tool(module="DLR010")
async def get_my_inventory_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Inventory analytics for a period: stock value, movement, ageing and stock-out risk."""
    return await call(config, "/inventories/analytics", locals())
