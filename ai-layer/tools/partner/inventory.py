"""Inventory and warehouses: inventory_service/routers.

These use module PRT005 (Indent & Stock). The Inventory module PRT014 and Warehouse module
PRT023 have no permission rows, so the menu never marks them viewable (doc 20).
{org_id} paths are filled from the logged-in partner, never from the model.
Warehouse management tools (detailed list, managers) are in warehouse.py.

Not exposed:
- /inventories/entity/{id}/export and /analytics/export: file downloads.
- /inventories/{partner,dealer}/{id}/turnover: login-only with a caller-supplied partner/dealer id
  and no ownership check (IDOR); get_inventory_analytics already reports turnover.
- /inventories/warehouse/{warehouse_id}/products and .../product/{sku_id}/batches(/all): the
  warehouse id is caller-supplied and the shared-DB path does no ownership check (IDOR).
- /inventories/my-products: product picker that only feeds the adjustment/transfer forms.
- POST /transfer, /adjustment, /purchase-stock-in: writes.
- analytics geography filters (territory/zone/state): not needed for chat.
"""
from langchain_core.runnables import RunnableConfig

from .._base import DateFrom, DateTo, Limit, Skip, Text, call, partner_tool


@partner_tool(module="PRT005")
async def get_inventory_dashboard(config: RunnableConfig):
    """Stock figures for the partner's own entity: totals and health. Use for broad
    'how is my stock' questions."""
    return await call(config, "/inventories/dashboard")


@partner_tool(module="PRT005")
async def get_critical_stock_alerts(
    config: RunnableConfig,
    warehouse_id: Text("Only this warehouse") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Products that are out of stock or low on stock, by name, for the partner's own entity."""
    return await call(config, "/inventories/entity/{org_id}/critical-alerts", locals())


@partner_tool(module="PRT005")
async def get_stock_aging(
    config: RunnableConfig,
    search: Text("Product name, batch number, warehouse name or city") = None,
):
    """Batch-wise stock ageing by expiry date for the partner's own entity. Use for
    near-expiry or old stock questions."""
    return await call(config, "/inventories/entity/{org_id}/stock-aging", locals())


@partner_tool(module="PRT005")
async def list_warehouses(config: RunnableConfig):
    """The partner's own warehouses with location and whether they hold stock."""
    return await call(config, "/inventories/warehouses")


@partner_tool(module="PRT005")
async def get_stock_report(
    config: RunnableConfig,
    search: Text("Product name or code") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Stock by warehouse and product for the partner's own entity. Use for
    "how much of product X do I have"."""
    return await call(config, "/inventories/entity/{org_id}/stock-report", locals())


@partner_tool(module="PRT005")
async def get_stock_adjustments(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of manual stock adjustments (increase or decrease, with reason) for the
    partner's own entity."""
    return await call(config, "/inventories/entity/{org_id}/stock-adjustments", locals())


@partner_tool(module="PRT005")
async def get_stock_transfers(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """History of stock transfers between the partner's warehouses."""
    return await call(config, "/inventories/entity/{org_id}/stock-transfers", locals())


@partner_tool(module="PRT009")
async def get_inventory_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Inventory analytics for a period: stock value, movement, ageing and stock-out risk."""
    return await call(config, "/inventories/analytics", locals())


@partner_tool(module="PRT005")
async def get_inventory_audit_logs(
    config: RunnableConfig,
    action_type: Text("Only this action, e.g. TRANSFER or ADJUSTMENT") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of inventory actions (stock transfers, adjustments, stock-in) for the
    partner's own entity: who did what, which product and batch, quantity and remark."""
    return await call(config, "/inventories/audit-logs", locals())
