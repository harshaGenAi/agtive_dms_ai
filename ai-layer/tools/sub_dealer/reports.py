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
    """Order analytics for a period: KPI summary, order trend, status mix, indent-to-order conversion,
    top ordered products and purchase returns. Use for "my top ordered products" or "order trend".
    Without dates it covers the last 30 days. For a plain list use list_sub_dealer_orders."""
    return await call(config, "/orders/analytics", dict(
            date_from=date_from, date_to=date_to, category_id=category_id, territory=territory,
            top_products_limit=top_products_limit))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_invoice_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_dealers_limit: Num("How many top parties by outstanding, 1 to 50", ge=1, le=50) = None,
):
    """Invoice analytics for a period: billed, collected, outstanding and overdue amounts, invoice
    trend, outstanding ageing, top parties by outstanding and receivables against payables. Use for
    "my receivables ageing". Without dates it covers the last 30 days. For single invoices use
    list_sub_dealer_invoices."""
    return await call(config, "/orders/invoices/analytics", dict(
            date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_indent_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    territory: Text("Free-text territory match") = None,
    top_products_limit: Num("How many top products, 1 to 50", ge=1, le=50) = None,
):
    """Analytics of the indents the sub-dealer raised: summary volumes and values, indent trend, status
    share, top indented products and pending indent ageing. Use for "how long are my indents
    pending". Without dates it covers the last 30 days. For single indents use
    list_sub_dealer_indents."""
    return await call(config, "/indents/analytics", dict(
            date_from=date_from, date_to=date_to, territory=territory, top_products_limit=top_products_limit))


@sub_dealer_tool(module="SDL005", roles=BOTH)
async def get_sub_dealer_inventory_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    category_id: Text("Only this product category id") = None,
    fast_moving_limit: Num("How many fast movers, 1 to 50", ge=1, le=50) = None,
    slow_moving_limit: Num("How many slow movers, 1 to 50", ge=1, le=50) = None,
):
    """Inventory analytics: stock value, stock availability, fast and slow moving products, value by
    category and stock ageing. Use for "my slow moving products" or "stock value". Without dates it
    is a live snapshot. For quantities of one product use get_sub_dealer_stock_report."""
    return await call(config, "/inventories/analytics", dict(
            date_from=date_from, date_to=date_to, category_id=category_id, fast_moving_limit=fast_moving_limit,
            slow_moving_limit=slow_moving_limit))
