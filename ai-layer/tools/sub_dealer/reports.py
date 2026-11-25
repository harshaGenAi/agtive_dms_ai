"""Sub-Dealer reports and analytics (SDL005): the self-scoped analytics routes of the order, invoice,
indent and inventory services.

Roles: the inventory route lists "Sub-Dealer Admin" and "Sub-Dealer" (INVENTORY_ANALYTICS_ROLES,
inventory_routers.py:37); the order, invoice and indent routes only check the org type, so both
Sub-Dealer roles are listed for all four. Every route scopes by the login. The inventory one also
includes stock of the entities below the caller (inventory_routers.py:70).

Not exposed: the `dealer_id` / `entity_id` drill-down filters (approver drill-down, not confirmed to
belong to the caller's network); /analytics/export routes (downloads); /reports/partner/* (Partner
only, reports_service/router.py:23) and the admin analytics router (admin roles).
"""
from langchain_core.runnables import RunnableConfig

from .._base import DateFrom, DateTo, Num, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_order_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    category_id: Text("Only this product category id") = None,
    territory: Text("Free-text territory match") = None,
    top_products_limit: Num("How many top products, 1 to 50", ge=1, le=50) = None,
):
    """Order analytics for the sub-dealer for a period: KPI tiles, order trend, status mix,
    indent-to-order conversion and top products. Without dates it covers the last 30 days."""
    return await call(config, "/orders/analytics", locals())


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_invoice_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_dealers_limit: Num("How many top parties by outstanding, 1 to 50", ge=1, le=50) = None,
):
    """Invoice analytics for the sub-dealer for a period: billed, collected, outstanding and overdue,
    ageing, and receivables against payables. Without dates it covers the last 30 days."""
    return await call(config, "/orders/invoices/analytics", locals())


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_indent_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    territory: Text("Free-text territory match") = None,
    top_products_limit: Num("How many top products, 1 to 50", ge=1, le=50) = None,
):
    """Analytics of the indents the sub-dealer raised: volumes, values, indent-to-order trend, status
    share, top indented products and pending ageing. Without dates it covers the last 30 days."""
    return await call(config, "/indents/analytics", locals())


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_inventory_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    category_id: Text("Only this product category id") = None,
    fast_moving_limit: Num("How many fast movers, 1 to 50", ge=1, le=50) = None,
    slow_moving_limit: Num("How many slow movers, 1 to 50", ge=1, le=50) = None,
):
    """Inventory analytics: stock value, stock health, turnover, fast and slow movers and value by
    category. Without dates it is a live snapshot."""
    return await call(config, "/inventories/analytics", locals())
