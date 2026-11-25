"""Campaigns and commissions (PRT019): campaign_service routers. Every partner lookup is
scoped to the caller's own partner in the service (doc 16).

Not exposed: influencer-side routes (/campaigns/my/*, /wallet/my-*), Super Admin routes
(/campaigns/admin/*, /wallet/admin/*), public referral lookup, QR code (binary), analytics
export, GET /wallet/payout-requests/{id} (returns the influencer's bank account details),
and the write routes (create/update/publish/approve/settle, tier create/update/assign).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, call, partner_tool

COMMISSION_STATUS = ("CS001", "CS002", "CS003")


@partner_tool(module="PRT019")
async def get_campaign_summary(config: RunnableConfig):
    """Counts of the partner's campaigns by status."""
    return await call(config, "/campaigns/summary")


@partner_tool(module="PRT019")
async def list_campaigns(
    config: RunnableConfig,
    search: Text("Campaign name or id") = None,
    status_id: Text("Campaign status id") = None,
    type_id: Text("Campaign type id") = None,
    is_open: Flag("true = open for influencers to join") = None,
    sort_by: Choice("Sort column", "name", "status_id", "created_at", "start_date", "end_date") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's campaigns with type, status, dates and open or closed."""
    return await call(config, "/campaigns/", locals())


@partner_tool(module="PRT019")
async def get_campaign(config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_campaigns")):
    """Full detail of one campaign: dates, commission rules, products and status. Needs the campaign id."""
    return await call(config, "/campaigns/{campaign_id}", locals())


@partner_tool(module="PRT019")
async def get_campaign_performance(config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_campaigns")):
    """Performance figures of one campaign (reach, orders, sales, commission). Needs the campaign id."""
    return await call(config, "/campaigns/{campaign_id}/analytics/performance", locals())


@partner_tool(module="PRT019")
async def get_campaign_trends(
    config: RunnableConfig,
    campaign_id: Required("Campaign id as shown in list_campaigns"),
    days: Num("Window in days, 1 to 90", ge=1, le=90) = None,
):
    """Daily performance trend of one campaign. Needs the campaign id."""
    return await call(config, "/campaigns/{campaign_id}/analytics/performance-trends", locals())


@partner_tool(module="PRT019")
async def get_campaign_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    territory_name: Text("Only this territory") = None,
    state_id: Text("Only this state id") = None,
    top_campaigns_limit: Num("How many top campaigns, 1 to 50", ge=1, le=50) = None,
):
    """Campaign analytics across all the partner's campaigns for a period (default last 30
    days): orders, sales, commission and top campaigns."""
    return await call(config, "/campaigns/analytics", locals())


@partner_tool(module="PRT019")
async def list_campaign_orders(
    config: RunnableConfig,
    campaign_id: Text("Only this campaign") = None,
    status_id: Choice("Commission status: CS001 pending, CS002 approved, CS003 rejected", *COMMISSION_STATUS) = None,
    order_date: Text("Exact order date, YYYY-MM-DD") = None,
):
    """Orders attributed to the partner's campaigns through influencers, with commission status."""
    return await call(config, "/campaigns/orders", locals())


@partner_tool(module="PRT019")
async def get_campaign_commission_summary(config: RunnableConfig):
    """Commission and payout totals across all the partner's campaigns."""
    return await call(config, "/campaigns/orders/summary")


@partner_tool(module="PRT019")
async def list_campaign_influencers(
    config: RunnableConfig,
    campaign_id: Text("Only influencers on this campaign") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 200", ge=1, le=200) = None,
):
    """Influencers connected to the partner's campaigns, with campaigns joined."""
    return await call(config, "/campaigns/influencers", locals())


@partner_tool(module="PRT019")
async def list_commission_tiers(config: RunnableConfig):
    """The partner's influencer commission tiers (levels and rates)."""
    return await call(config, "/partner/commission-tiers")


@partner_tool(module="PRT019")
async def list_commission_attributions(
    config: RunnableConfig,
    status_id: Choice("CS001 pending, CS002 approved, CS003 rejected", *COMMISSION_STATUS) = None,
):
    """Commission entries earned by influencers on the partner's orders, filtered by approval
    status. Use for commissions waiting for approval."""
    return await call(config, "/wallet/commission-attributions", locals())


@partner_tool(module="PRT019")
async def get_payout_request_summary(config: RunnableConfig):
    """Counts and amounts of influencer payout requests by status."""
    return await call(config, "/wallet/payout-requests/summary")


@partner_tool(module="PRT019")
async def list_payout_requests(
    config: RunnableConfig,
    status_id: Choice("Payout status", "PENDING", "APPROVED", "REJECTED", "SETTLED") = None,
    search: Text("Payout request id or influencer name") = None,
    campaign_id: Text("Only influencers earning on this campaign") = None,
    requested_date: Text("Exact request date, YYYY-MM-DD") = None,
):
    """Influencer payout requests to the partner. Use for payouts waiting for approval or settlement."""
    return await call(config, "/wallet/payout-requests", locals())


@partner_tool(module="PRT019")
async def list_campaign_types(config: RunnableConfig):
    """The campaign type ids and names. Call this before filtering list_campaigns by type_id."""
    return await call(config, "/campaigns/types")


@partner_tool(module="PRT019")
async def list_campaign_statuses(config: RunnableConfig):
    """The campaign status ids and names. Call this before filtering list_campaigns by status_id."""
    return await call(config, "/campaigns/statuses")


@partner_tool(module="PRT019")
async def list_campaign_products(config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_campaigns")):
    """The products (SKUs) attached to one of the partner's campaigns. Needs the campaign id."""
    return await call(config, "/campaigns/{campaign_id}/products", locals())


@partner_tool(module="PRT019")
async def get_commission_attribution(
    config: RunnableConfig,
    attribution_id: Required("Attribution id as shown in list_commission_attributions"),
):
    """Detail of one commission entry earned by an influencer on the partner's order. Needs the attribution id."""
    return await call(config, "/wallet/commission-attributions/{attribution_id}", locals())


@partner_tool(module="PRT019")
async def list_wallet_transactions(config: RunnableConfig):
    """Wallet ledger of the influencers earning under the partner: commission credits and
    payout debits with amount and closing balance."""
    return await call(config, "/wallet/transactions")


@partner_tool(module="PRT019")
async def get_influencer_commission_tier(
    config: RunnableConfig,
    influencer_id: Required("Influencer id as shown in list_campaign_influencers"),
):
    """The partner's commission tier (level and rate) an influencer is currently on. Needs the influencer id."""
    return await call(config, "/partner/influencers/{influencer_id}/tier", locals())
