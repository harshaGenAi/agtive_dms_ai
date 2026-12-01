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
    """Lists the campaigns the influencer has joined, with name, partner, status, whether it is live, and start and end dates. Use for "which campaigns am I in" or "my live campaigns". Filter by search, partner or status. For campaigns not joined yet use list_influencer_new_campaigns."""
    return await call(config, "/campaigns/my/joined", dict(search=search, partner_name=partner_name, status_id=status_id))


@influencer_tool(roles=ROLES)
async def list_influencer_campaign_partners(config: RunnableConfig):
    """Lists the partners (companies) behind the campaigns the influencer has joined, with partner code, name, contact email and mobile, website, city and state. Use for "who are my campaign partners". For the campaigns themselves use list_influencer_my_campaigns."""
    return await call(config, "/campaigns/my/joined-partners")


@influencer_tool(roles=ROLES)
async def list_influencer_new_campaigns(config: RunnableConfig, skip: Skip = None, limit: Limit = None):
    """Lists published campaigns the influencer has not joined yet, with name, type, status, whether it is live and the partner. Use for "what new campaigns can I join". For campaigns already joined use list_influencer_my_campaigns. Returns one page; use skip and limit to page."""
    return await call(config, "/campaigns/my/new", dict(skip=skip, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_campaign_detail(
    config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_influencer_my_campaigns"),
):
    """Returns one of the influencer's joined campaigns: partner name, the products with referral links and allocation status, the commission tier and a performance overview. Needs the campaign id from list_influencer_my_campaigns. Use for "show me details of my campaign"."""
    return await call(config, "/campaigns/my/{campaign_id}", dict(campaign_id=campaign_id))


@influencer_tool(roles=ROLES)
async def list_influencer_referral_links(config: RunnableConfig):
    """Lists all referral links of the influencer across campaigns and products, with campaign, product, referral code, referral URL and click count. Use for "give me my referral links" or "which link gets most clicks". For one product's link use get_influencer_product_referral_links."""
    return await call(config, "/campaigns/my/referral-links")


@influencer_tool(roles=ROLES)
async def get_influencer_product_referral_links(config: RunnableConfig, sku_id: Required("Product SKU id (UUID)")):
    """Returns the influencer's referral link(s) for one product: product name, the campaigns it belongs to, campaign count, referral URL and product URL. Needs the product SKU id. Use for "what is my link for this product". To see every link use list_influencer_referral_links."""
    return await call(config, "/campaigns/referral-links/by-product/{sku_id}", dict(sku_id=sku_id))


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
    """Lists orders attributed to the influencer's referral links, with order number, status, farmer, campaign, order value, commission amount and commission status. Use for "which orders earned me commission" or "pending commissions". Not for orders the influencer placed themselves; use list_influencer_placed_orders."""
    return await call(config, "/campaigns/my/orders", dict(
            campaign_id=campaign_id, partner_id=partner_id, commission_status_id=commission_status_id,
            order_status=order_status, order_number=order_number, customer_name=customer_name, from_date=from_date,
            to_date=to_date, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit))
