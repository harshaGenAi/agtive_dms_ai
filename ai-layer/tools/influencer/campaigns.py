"""Influencer campaigns: campaign_service/router.py, the /campaigns/my/... routes.

All use _influencer_svc (org_type INFLUENCER, influencer resolved from the caller's own user_id),
so they only return the caller's own campaigns, links and orders.

Not exposed: join (POST), the exports, the QR PNG routes (binary), the public referral lookup,
and every partner/Super Admin campaign route (/campaigns/, /campaigns/admin/..., analytics,
tiers) because they are for other portals.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def list_influencer_my_campaigns(
    config: RunnableConfig,
    search: Text("Campaign name or id") = None,
    partner_name: Text("Partner name") = None,
    status_id: Text("Campaign status id") = None,
):
    """The campaigns the influencer has joined, with partner, status and dates."""
    return await call(config, "/campaigns/my/joined", locals())


@influencer_tool(roles=ROLES)
async def list_influencer_campaign_partners(config: RunnableConfig):
    """The partners behind the campaigns the influencer has joined."""
    return await call(config, "/campaigns/my/joined-partners")


@influencer_tool(roles=ROLES)
async def list_influencer_new_campaigns(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """Published campaigns the influencer has not joined yet (what they could join)."""
    return await call(config, "/campaigns/my/new", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_campaign_detail(
    config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_influencer_my_campaigns"),
):
    """One of the influencer's campaigns: products with referral links and allocation status, plus
    a performance overview. Needs the campaign id."""
    return await call(config, "/campaigns/my/{campaign_id}", locals())


@influencer_tool(roles=ROLES)
async def list_influencer_referral_links(config: RunnableConfig):
    """All referral links of the influencer, across campaigns and products."""
    return await call(config, "/campaigns/my/referral-links")


@influencer_tool(roles=ROLES)
async def get_influencer_product_referral_links(config: RunnableConfig, sku_id: Required("Product SKU id (UUID)")):
    """The influencer's referral link(s) for one product, and whether they can promote it."""
    return await call(config, "/campaigns/referral-links/by-product/{sku_id}", locals())


@influencer_tool(roles=ROLES)
async def list_influencer_campaign_orders(
    config: RunnableConfig,
    campaign_id: Text("Campaign id") = None,
    partner_id: Text("Partner id") = None,
    commission_status_id: Choice("Commission status: CS001 pending, CS002 approved, CS003 rejected",
                                 "CS001", "CS002", "CS003") = None,
    order_status: Text("Order status, e.g. Delivered, Pending, Cancelled") = None,
    order_number: Text("Full or partial order number") = None,
    customer_name: Text("Full or partial customer name") = None,
    from_date: DateFrom = None,
    to_date: DateTo = None,
    sort_by: Choice("Sort column", "order_number", "order_status", "campaign_name", "product_name",
                    "order_value", "commission_amount", "commission_status_id", "created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Orders attributed to the influencer's referral links, with order value, commission amount
    and commission status. Use for "which orders earned me commission" or "pending commissions"."""
    return await call(config, "/campaigns/my/orders", locals())
