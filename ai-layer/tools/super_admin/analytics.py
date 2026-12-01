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
    """Platform-wide campaign analytics across all partners (or one partner): summary totals, performance, participation trend, conversion funnel and revenue contribution, for a date range. Use for "how are campaigns performing". For one influencer's campaigns use admin_list_influencer_campaigns."""
    return await call(config, "/admin/analytics/campaigns", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, top_campaigns_limit=top_campaigns_limit))


@super_admin_tool()
async def admin_get_inventory_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    category_id: Text("Product category id") = None,
    fast_moving_limit: Num("How many fast-moving products", ge=1, le=50) = None,
    slow_moving_limit: Num("How many slow-moving products", ge=1, le=50) = None,
):
    """Platform-wide inventory analytics across all partners (or one partner): stock availability, fast and slow moving products, inventory value by category and stock aging. No dates gives a live snapshot. Use for "which products are slow moving". For catalogue product lists use the catalog tools."""
    return await call(config, "/admin/analytics/inventory", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, category_id=category_id,
            fast_moving_limit=fast_moving_limit, slow_moving_limit=slow_moving_limit))


@super_admin_tool()
async def admin_get_invoice_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    top_dealers_limit: Num("How many top dealers", ge=1, le=50) = None,
    risk_bucket: Choice("Overdue risk bucket in days", "0", "15", "30", "60") = None,
):
    """Platform-wide invoice analytics across all partners (or one partner): billed, collected and outstanding amounts, invoice status, outstanding aging, dealer outstanding and top dealers. Use for "how much is overdue" or "which dealers owe the most". Filter by date range or overdue risk bucket."""
    return await call(config, "/admin/analytics/invoices", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit,
            risk_bucket=risk_bucket))


@super_admin_tool()
async def admin_get_order_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    category_id: Text("Product category id") = None, territory: Text("Territory name") = None,
    top_products_limit: Num("How many top products", ge=1, le=50) = None,
):
    """Platform-wide order analytics across all partners (or one partner): order summary, trend, status mix, indent-to-order conversion, top ordered products and purchase returns. Use for "how many orders this month". Filter by dates, category or territory. For one end user's orders use admin_list_end_user_orders."""
    return await call(config, "/admin/analytics/orders", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, category_id=category_id,
            territory=territory, top_products_limit=top_products_limit))


@super_admin_tool()
async def admin_get_reward_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
):
    """Platform-wide reward (loyalty) analytics across all partners (or one partner): summary, points trend, top redeemed rewards, tier distribution and program performance. Defaults to the last 30 days. Use for "how many reward points were redeemed". Referral reward rules are in admin_get_referral_settings."""
    return await call(config, "/admin/analytics/rewards", dict(partner_id=partner_id, date_from=date_from, date_to=date_to))


@super_admin_tool()
async def admin_get_system_stats(config: RunnableConfig):
    """Headline platform counts from the admin dashboard: total users, active users, admin count, super admin count and database status. Use for "how many users are on the platform". For who is online right now use admin_get_active_users_summary."""
    return await call(config, "/admin/stats")
