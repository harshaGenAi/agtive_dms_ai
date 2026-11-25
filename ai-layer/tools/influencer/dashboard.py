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
    """The influencer's own KPI cards with growth percentages: orders, conversions, earnings and
    related totals. Use for "how am I doing this month"."""
    return await call(config, "/influencer/dashboard/kpi-summary", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_referral_funnel(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
):
    """The influencer's own funnel: visits to referral links, then referrals, then conversions."""
    return await call(config, "/influencer/dashboard/referral-funnel", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_performance_trend(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
    granularity: Choice("Bucket size", "daily", "weekly", "monthly") = None,
):
    """Time series of the influencer's own orders, conversions and earnings, for trend questions."""
    return await call(config, "/influencer/dashboard/order-campaign-performance", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_top_campaigns(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None, limit: TOP_N = None,
):
    """The influencer's best campaigns ranked by orders and earnings."""
    return await call(config, "/influencer/dashboard/campaign-performance", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_top_territories(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None, limit: TOP_N = None,
):
    """The territories where the influencer's referrals produce the most orders."""
    return await call(config, "/influencer/dashboard/top-territories", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_report(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
    page: PAGE = None, page_size: PAGE_SIZE = None,
):
    """Per-farmer report for the influencer: how much each referred farmer ordered and what it earned."""
    return await call(config, "/influencer/dashboard/farmer-report", locals())


@influencer_tool(roles=ROLES)
async def list_influencer_action_log(
    config: RunnableConfig,
    source: Choice("Kind of action", "order", "referral") = None,
    status: Text("Status filter, as shown in the rows") = None,
    date_from: DateFrom = None, date_to: DateTo = None, period: PERIOD = None,
    page: PAGE = None, page_size: PAGE_SIZE = None,
):
    """The influencer's own activity feed: orders attributed to them and referrals, newest first."""
    return await call(config, "/influencer/dashboard/action-log", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_action_detail(
    config: RunnableConfig,
    reference_type: Required("order_attribution or referral_tracking, as shown in list_influencer_action_log"),
    reference_id: Required("The action's reference id (UUID) from list_influencer_action_log"),
):
    """Full detail of one action in the influencer's own feed (an attributed order with its
    commission, or a referral). Needs the reference type and id from the action log."""
    return await call(config, "/influencer/dashboard/action-log/{reference_type}/{reference_id}", locals())
