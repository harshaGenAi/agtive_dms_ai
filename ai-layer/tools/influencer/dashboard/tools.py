"""Influencer dashboard: influencer_service/routers/dashboard_router.py (/influencer/dashboard/...), menu code: none, see
tasks/2026-12-04/influencer-dashboard-infdashboard/.

Every route is gated by _require_influencer (org_type INFLUENCER) and the service is built from the caller's own influencer profile
(resolved from current_user.user_id), so all figures are the caller's own. The model sends no id except an optional campaign filter.
With no period and no dates the backend covers ALL TIME (and sends no growth percentages); each answer carries a `window` that says
which dates it covers.

The dashboard's labels are not what they sound like (referrals = campaigns joined, visits = events attended), so the KPI and funnel
answers carry a `meaning` note. The action log mixes rupees (orders) and reward points (referrals) in one column: the rows here split
them. Farmer and action totals read every page (influencer_dashboard_totals.py); the farmer's mobile never reaches the model.

Not exposed: GET /influencer/dashboard/export (file download) and GET /influencer/dashboard/campaigns-dropdown (filter picker;
list_influencer_my_campaigns covers it).
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Num, Required, Text, call, influencer_tool, package_result
from tools.influencer.dashboard import metrics as dm
from tools.influencer.dashboard import totals as dt

ROLES = ("Influencer",)
PERIOD = Choice("Quick period; overrides the dates. Leave out for all time", "today", "this_week", "this_month")
CAMPAIGN = Text("Only this campaign: campaign id (UUID) from list_influencer_my_campaigns")
PAGE = Num("Page number, from 1", ge=1)
PAGE_SIZE = Num("Rows per page, 1 to 100 (25 when not given)", ge=1, le=100)
TOP_N = Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100)
SOURCE = Choice("Kind of action: order (commission in rupees) or referral (reward points)", "order", "referral")
STATUS = Text("Status filter: for orders pending, approved, rejected or cancelled; for referrals pending or released")
GRANULARITY_PERIOD = {"daily": "today", "weekly": "this_week", "monthly": "this_month"}


def _window(period, date_from, date_to, campaign_id):
    return dm.with_campaign(dm.resolve_window(period, date_from, date_to), campaign_id)


@influencer_tool(roles=ROLES)
async def get_influencer_kpi_summary(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
):
    """The influencer's own headline totals for a window: registrations (farmers onboarded), referrals (campaigns joined), visits (events attended), demos, conversions (orders from referral links), orders (conversions plus orders placed directly for farmers) and total_earnings in rupees (credited commission). Each has a growth percent against the window just before, with previous_count and change worked out. Also average_earning_per_order, average_earning_per_conversion, direct_orders, the `window` covered and a `meaning` of each label. No period and no dates means all time, with no growth. Use for "how am I doing this month" or "how much have I earned". For rates use get_influencer_referral_funnel; for a time series use get_influencer_performance_trend; for earnings per campaign use get_influencer_top_campaigns."""
    window = _window(period, date_from, date_to, campaign_id)
    return await call(config, "/influencer/dashboard/kpi-summary", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id),
            fields=dm.KPI_FIELDS, enrich=dm.make_kpi_figures(window), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_referral_funnel(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
):
    """The influencer's own funnel for a window: visits (events attended), referrals (campaigns joined) and conversions (orders from referral links), with the visit-to-referral, referral-to-conversion and overall conversion rates (empty where the earlier count is zero), has_data, weakest_step and the `window`. The three are separate counts, not one group of people, so a rate can pass 100 percent. Use for "what is my conversion rate". Filter by period, dates or campaign. For totals and growth use get_influencer_kpi_summary."""
    window = _window(period, date_from, date_to, campaign_id)
    return await call(config, "/influencer/dashboard/referral-funnel", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id),
            fields=dm.FUNNEL_FIELDS, enrich=dm.make_funnel_figures(window), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_performance_trend(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
    granularity: Choice("Bucket size; also the range when no dates or period are given: daily = today, weekly = this week, monthly = this month", "daily", "weekly", "monthly") = None,
):
    """A time series of the influencer's own orders, conversions and earnings (rupees, approved commission only), one point per day, week or month (empty periods are zero points), with direct_orders per point and, worked out over all points, totals, periods, active_periods, best_period and the averages per period. Without dates or a period the range follows the granularity (weekly = this week only), so give date_from and date_to for "week by week this quarter". The `window` says what was covered. Use for "how are my earnings trending" or "orders week by week". For a single total use get_influencer_kpi_summary."""
    window = _window(period or (GRANULARITY_PERIOD[granularity or "weekly"] if not date_from and not date_to else None),
                     date_from, date_to, campaign_id)
    return await call(config, "/influencer/dashboard/order-campaign-performance", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, granularity=granularity),
            fields=dm.TREND_FIELDS, enrich=dm.make_trend_figures(window), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_top_campaigns(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None, limit: TOP_N = None,
):
    """The influencer's best campaigns, ranked by orders then earnings, 25 unless you pass a limit (at most 100). Each has campaign id and name, orders, earnings in rupees (all commission including pending), earnings_per_order and its share of the orders and earnings listed. Also total_count (campaigns with orders), campaigns_shown, shown_totals, top_campaign, all_campaigns_shown and the `window`. Use for "which campaign earns me the most". For the list of joined campaigns use list_influencer_my_campaigns; for wallet earnings use get_influencer_kpi_summary."""
    window = _window(period, date_from, date_to, campaign_id)
    return await call(config, "/influencer/dashboard/campaign-performance", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, limit=limit or dm.DEFAULT_ROWS),
            fields=dm.CAMPAIGN_FIELDS, enrich=dm.make_campaign_figures(window), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_top_territories(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None, limit: TOP_N = None,
):
    """The territories where the influencer's orders come from (referral and direct orders), most orders first, 25 unless you pass a limit (at most 100): territory, orders and share_of_shown_pct, with top_territory, unknown_orders (no territory on file), shown_orders and the `window`. Use for "where do my orders come from" or "my best regions". For per-farmer figures use get_influencer_farmer_report."""
    window = _window(period, date_from, date_to, campaign_id)
    return await call(config, "/influencer/dashboard/top-territories", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, limit=limit or dm.DEFAULT_ROWS),
            fields=dm.TERRITORY_FIELDS, enrich=dm.make_territory_figures(window), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_report(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
    page: PAGE = None, page_size: PAGE_SIZE = None,
):
    """One page of the per-farmer report, most orders first (25 a page unless you pass page_size, at most 100; the total and total_pages are in the reply): farmer name, orders, total order value, commission earned (zero for orders placed directly for the farmer), last order date, average_order_value, commission_pct_of_value and days_since_last_order. The farmer's phone and ids are not returned. The note has the window and page_totals for THIS page only. Use for "which farmer orders the most". For totals over every farmer, repeat farmers and quiet farmers use get_influencer_farmer_report_totals; to list onboarded farmers use list_influencer_farmers."""
    window = _window(period, date_from, date_to, campaign_id)
    return await call(config, "/influencer/dashboard/farmer-report", dict(
            date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id, page=page,
            page_size=page_size or dm.DEFAULT_ROWS), fields=dm.FARMER_ROW_FIELDS, enrich=dm.make_farmer_report_figures(window))


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_report_totals(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    period: PERIOD = None, campaign_id: CAMPAIGN = None,
):
    """Totals over EVERY farmer in the report (all pages read here, not one page): farmers, orders, order_value, commission, average_order_value, average_orders_per_farmer, commission_pct_of_value, repeat_farmers, one_order_farmers, farmers_with_no_commission (orders the influencer placed for them directly), quiet_farmers (no order for over 30, 60 and 90 days), last_order_on, and the top 5 farmers by order value, by orders and by commission, with names only. Use for "how many farmers ordered this month", "how much did my farmers order in total" or "who are my best farmers". If note.scan.complete is false the figures are partial."""
    args = dict(date_from=date_from, date_to=date_to, period=period, campaign_id=campaign_id)
    scan, failure = await dt.scan_pages(config, dt.FARMER_PATH, args, dt.SCAN_FARMER_FIELDS)
    if failure:
        return failure
    data = {"window": _window(period, date_from, date_to, campaign_id), **dt.summarise_farmers(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note("farmers"))


@influencer_tool(roles=ROLES)
async def list_influencer_action_log(
    config: RunnableConfig,
    source: SOURCE = None,
    status: STATUS = None,
    date_from: DateFrom = None, date_to: DateTo = None, period: PERIOD = None,
    page: PAGE = None, page_size: PAGE_SIZE = None,
):
    """The influencer's own activity feed, newest first, 25 a page unless you pass page_size (at most 100; total and total_pages are in the reply): orders attributed to them (commission in rupees) and referrals (reward points). Each row has date, source, type, related_to (an order number or a person's name), commission_rs (orders) or points (referrals), status, days_ago, and reference_type and reference_id for get_influencer_action_detail. The note has the window and page_totals for THIS page only. Filter by source, status, period or dates. Use for "what happened recently" or "my latest commissions". For totals over every action (pending commission, points waiting) use get_influencer_action_totals."""
    window = dm.resolve_window(period, date_from, date_to)
    return await call(config, "/influencer/dashboard/action-log", dict(
            source=source, status=status, date_from=date_from, date_to=date_to, period=period, page=page,
            page_size=page_size or dm.DEFAULT_ROWS), fields=dm.ACTION_ROW_FIELDS, enrich=dm.make_action_log_figures(window))


@influencer_tool(roles=ROLES)
async def get_influencer_action_totals(
    config: RunnableConfig,
    source: SOURCE = None,
    status: STATUS = None,
    date_from: DateFrom = None, date_to: DateTo = None, period: PERIOD = None,
):
    """Totals over EVERY action in the influencer's activity feed (all pages read here): actions, orders and referrals; order commission in rupees in total and by status (approved_rs, pending_rs, rejected_or_cancelled_rs, with counts); referral reward points in total and by status (released, pending); by month; first and latest action dates. Rupees and points are kept apart. Use for "how much commission is still pending", "how many reward points are waiting" or "commission by month". Filter by source, status, period or dates. If note.scan.complete is false the figures are partial."""
    args = dict(source=source, status=status, date_from=date_from, date_to=date_to, period=period)
    scan, failure = await dt.scan_pages(config, dt.ACTION_PATH, args, dt.SCAN_ACTION_FIELDS)
    if failure:
        return failure
    data = {"window": dm.resolve_window(period, date_from, date_to), **dt.summarise_actions(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note("actions"))


@influencer_tool(roles=ROLES)
async def get_influencer_action_detail(
    config: RunnableConfig,
    reference_type: Required("order_attribution or referral_tracking, as shown in list_influencer_action_log"),
    reference_id: Required("The action's reference id (UUID) from list_influencer_action_log"),
):
    """One entry of the influencer's action log in full. An attributed order: order number and id, campaign, order value, commission amount, commission rate and status (pending, approved, rejected or cancelled), commission_pct_of_value, commission_matches_rate (does value times rate give the commission), attribution source, referral code, order date, days_since_order and territory. A referral: the person's name, code, referral status, reward status and points, is_rewarded, validated date. The farmer's phone is not returned. Needs reference_type and reference_id from list_influencer_action_log."""
    return await call(config, "/influencer/dashboard/action-log/{reference_type}/{reference_id}", dict(
            reference_type=reference_type, reference_id=reference_id), fields=dm.ACTION_DETAIL_FIELDS,
            enrich=dm.add_action_detail_figures, record=True)
