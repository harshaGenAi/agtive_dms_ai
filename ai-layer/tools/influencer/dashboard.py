"""Influencer dashboard: influencer_service/routers/dashboard_router.py (/influencer/dashboard/...).

Every route is gated by _require_influencer (org_type INFLUENCER) and the service is built from
the caller's own influencer profile (resolved from current_user.user_id), so all figures are the
caller's own. The model sends no id except an optional campaign filter.

Not exposed: GET /influencer/dashboard/export (file download) and
GET /influencer/dashboard/campaigns-dropdown (filter picker; list_influencer_my_campaigns covers it).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Num, Required, Text, call, influencer_tool

ROLES = ("Influencer",)
PERIOD = Choice("Quick period; overrides the dates", "today", "this_week", "this_month")
CAMPAIGN = Text("Only this campaign: campaign id (UUID) from list_influencer_my_campaigns")
PAGE = Num("Page number, from 1", ge=1)
PAGE_SIZE = Num("Rows per page, 1 to 100", ge=1, le=100)
TOP_N = Num("Rows to return, 1 to 100", ge=1, le=100)


@influencer_tool(roles=ROLES)
async def get_influencer_kpi_summary(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
):
    """Returns the influencer's own headline KPI totals: registrations, referrals, visits, demos, conversions, orders and total earnings, with growth percentages. Use for "how am I doing this month" or "how much have I earned". Filter by period, dates or campaign. For a time series use get_influencer_performance_trend."""
    return await call(config, "/influencer/dashboard/kpi-summary", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id))


@influencer_tool(roles=ROLES)
async def get_influencer_referral_funnel(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
):
    """Returns the influencer's own referral funnel: visits to referral links, then referrals, then conversions, with the visit-to-referral, referral-to-conversion and overall conversion rates. Use for "what is my conversion rate". Filter by period, dates or campaign. For totals use get_influencer_kpi_summary."""
    return await call(config, "/influencer/dashboard/referral-funnel", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id))


@influencer_tool(roles=ROLES)
async def get_influencer_performance_trend(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
    granularity: Choice("Bucket size", "daily", "weekly", "monthly") = None,
):
    """Returns a time series of the influencer's own orders, conversions and earnings, bucketed daily, weekly or monthly. Use for "how are my earnings trending" or "orders week by week". Filter by period, dates or campaign. For a single total use get_influencer_kpi_summary."""
    return await call(config, "/influencer/dashboard/order-campaign-performance", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, granularity=granularity))


@influencer_tool(roles=ROLES)
async def get_influencer_top_campaigns(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None, limit: TOP_N = None,
):
    """Returns the influencer's best-performing campaigns ranked by orders and earnings, with the total count. Use for "which campaign earns me the most". Filter by period, dates or campaign, and limit the rows. For the joined campaigns list use list_influencer_my_campaigns."""
    return await call(config, "/influencer/dashboard/campaign-performance", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_top_territories(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None, limit: TOP_N = None,
):
    """Returns the territories where the influencer's referrals produce the most orders. Use for "where do my orders come from" or "my best regions". Filter by period, dates or campaign, and limit the rows. For per-farmer figures use get_influencer_farmer_report."""
    return await call(config, "/influencer/dashboard/top-territories", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_report(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
    page: PAGE = None, page_size: PAGE_SIZE = None,
):
    """Returns a paged per-farmer report for the influencer: how much each referred farmer ordered and what it earned the influencer. Use for "which farmer orders the most". Filter by period, dates or campaign. To list onboarded farmers use list_influencer_farmers."""
    return await call(config, "/influencer/dashboard/farmer-report", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, page=page,
            page_size=page_size))


@influencer_tool(roles=ROLES)
async def list_influencer_action_log(
    config: RunnableConfig,
    source: Choice("Kind of action", "order", "referral") = None,
    status: Text("Status filter, as shown in the rows") = None,
    date_from: DateFrom = None, date_to: DateTo = None, period: PERIOD = None,
    page: PAGE = None, page_size: PAGE_SIZE = None,
):
    """Returns the influencer's own activity feed, newest first: orders attributed to them and referrals, paged with a total. Use for "what happened recently" or "latest referral activity". Filter by source (order or referral), status, period or dates. For one entry's full detail use get_influencer_action_detail."""
    return await call(config, "/influencer/dashboard/action-log", dict(
            source=source, status=status, date_from=date_from, date_to=date_to, period=period, page=page,
            page_size=page_size))


@influencer_tool(roles=ROLES)
async def get_influencer_action_detail(
    config: RunnableConfig,
    reference_type: Required("order_attribution or referral_tracking, as shown in list_influencer_action_log"),
    reference_id: Required("The action's reference id (UUID) from list_influencer_action_log"),
):
    """Returns the full detail of one entry in the influencer's action log: an attributed order with order number, campaign, order value, commission amount, rate and status, or a referral. Needs the reference type and id from list_influencer_action_log."""
    return await call(config, "/influencer/dashboard/action-log/{reference_type}/{reference_id}", dict(
            reference_type=reference_type, reference_id=reference_id))
