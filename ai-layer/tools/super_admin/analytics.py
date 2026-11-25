"""Platform-wide analytics: admin_service /admin/analytics/* and /admin/stats.

Super Admin / Admin / Platform Admin routes. Omit partner_id for all partners. Dates default to a
trailing 30-day window (inventory: a live snapshot). The /admin/analytics/export route is a file
download and is not exposed.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Num, Text, call, super_admin_tool

PartnerId = Text("Partner id; leave empty for all partners")


@super_admin_tool()
async def admin_get_campaign_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    top_campaigns_limit: Num("How many top campaigns to include", ge=1, le=50) = None,
):
    """Platform-wide campaign analytics: totals, performance and top campaigns, for all partners or one."""
    return await call(config, "/admin/analytics/campaigns", locals())


@super_admin_tool()
async def admin_get_inventory_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    category_id: Text("Product category id") = None,
    fast_moving_limit: Num("How many fast-moving products", ge=1, le=50) = None,
    slow_moving_limit: Num("How many slow-moving products", ge=1, le=50) = None,
):
    """Platform-wide inventory analytics: stock levels, fast and slow movers. No dates = live snapshot."""
    return await call(config, "/admin/analytics/inventory", locals())


@super_admin_tool()
async def admin_get_invoice_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    top_dealers_limit: Num("How many top dealers", ge=1, le=50) = None,
    risk_bucket: Choice("Overdue risk bucket in days", "0", "15", "30", "60") = None,
):
    """Platform-wide invoice analytics: billed, collected, outstanding, overdue risk and top dealers."""
    return await call(config, "/admin/analytics/invoices", locals())


@super_admin_tool()
async def admin_get_order_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    category_id: Text("Product category id") = None, territory: Text("Territory name") = None,
    top_products_limit: Num("How many top products", ge=1, le=50) = None,
):
    """Platform-wide order analytics: order counts, value, status mix and top products."""
    return await call(config, "/admin/analytics/orders", locals())


@super_admin_tool()
async def admin_get_reward_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
):
    """Platform-wide reward (loyalty) analytics. Defaults to the last 30 days."""
    return await call(config, "/admin/analytics/rewards", locals())


@super_admin_tool()
async def admin_get_system_stats(config: RunnableConfig):
    """Headline platform counts from the admin dashboard."""
    return await call(config, "/admin/stats")
