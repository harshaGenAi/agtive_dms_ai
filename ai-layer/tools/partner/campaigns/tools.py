"""Campaigns and commissions (PRT019): campaign_service routers. Every partner lookup is
scoped to the caller's own partner in the service (doc 16).

Every tool keeps only the fields a question needs and adds worked-out ones (see campaign_metrics.py and campaign_totals.py).
The fields left out, and why, are listed in tasks/2026-12-01/partner-campaigns-prt019/. Contact details and bank details are
removed in the field lists, not left to the trimmer.

Not exposed: influencer-side routes (/campaigns/my/*, /wallet/my-*), Super Admin routes
(/campaigns/admin/*, /wallet/admin/*), public referral lookup, QR code (binary), analytics
export, GET /wallet/payout-requests/{id} (returns the influencer's bank account number, IFSC and email; everything else it
holds is already in list_payout_requests), and the write routes (create/update/publish/approve/settle, tier create/update/assign).
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     package_result, partner_tool)
from tools.partner.orders import metrics as om
from tools.partner.campaigns.metrics import (CAMPAIGN_FLAG_FIELDS, PARTNER_CAMPAIGN_ANALYTICS_FIELDS, PARTNER_CAMPAIGN_FIELDS,
                               PARTNER_CAMPAIGN_LIST_FIELDS, PARTNER_CAMPAIGN_ORDER_FIELDS, PARTNER_CAMPAIGN_PERFORMANCE_FIELDS,
                               PARTNER_CAMPAIGN_PRODUCT_FIELDS, PARTNER_CAMPAIGN_TREND_FIELDS, PARTNER_COMMISSION_FIELDS,
                               PARTNER_COMMISSION_TIER_FIELDS, PARTNER_INFLUENCER_FIELDS, PARTNER_INFLUENCER_TIER_FIELDS,
                               PARTNER_LEDGER_FIELDS, PARTNER_PAYOUT_FIELDS, add_attribution_figures, add_attribution_list_figures,
                               add_campaign_analytics_figures, add_campaign_figures, add_campaign_list_figures,
                               add_campaign_performance_figures, add_campaign_product_figures, add_campaign_trend_figures,
                               add_influencer_figures, add_influencer_tier_figures, add_ledger_figures, add_payout_list_figures,
                               add_tier_list_figures, complete_campaign_summary, complete_commission_summary,
                               complete_payout_summary, has, in_range, page, read_all, rows_of)
from tools.partner.campaigns.totals import campaign_scorecard, compare, summarise_commissions, summarise_payouts
from tools.partner.orders.scan import scan_orders

COMMISSION_STATUS = ("CS001", "CS002", "CS003")

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10 (20 for influencers).
DEFAULT_PAGE = 25

# The scans read the list fields without the worked-out ones.
_CAMPAIGN_SCAN: list[Any] = [f for f in PARTNER_CAMPAIGN_LIST_FIELDS if f not in CAMPAIGN_FLAG_FIELDS]
_INFLUENCER_SCAN: list[Any] = ["influencer_id", "name", "campaigns_joined", "last_joined_at"]


def _ok(result: tuple) -> dict[str, Any] | None:
    """The parsed body of a tool result when it succeeded, else None."""
    body = json.loads(result[0])
    return body if body.get("ok") else None


def _live_campaign(row: dict[str, Any], status: str | None, live_only: bool | None, ending_within_days: int | None, today) -> bool:
    if status and status.strip().lower() not in (str(row.get("effective_status_name") or "").lower(), str(row.get("status_name") or "").lower()):
        return False
    if live_only and not row.get("is_live"):
        return False
    if ending_within_days is not None:
        end = om._day(row.get("end_date"))
        return bool(row.get("is_live") and end and 0 <= (end - today).days <= ending_within_days)
    return True


# ---- campaigns -------------------------------------------------------------------------------------
@partner_tool(module="PRT019")
async def get_campaign_summary(config: RunnableConfig):
    """Campaign headline numbers: total campaigns, active (live today) campaigns, total commission and pending commission.
    It also reads the campaigns and the commission summary and adds: by_status (Draft, Upcoming, Active, Expired, Completed),
    open_campaigns, ending_within_7_days, without_products, live_targeted_revenue, approved_commission, rejected_commission
    (the backend's total commission includes rejected entries) and their shares. Use for "how many campaigns are running",
    "which are ending soon" or "how much commission is pending". For the campaigns themselves use list_campaigns."""
    first = await call(config, "/campaigns/summary", record=True)
    body = _ok(first)
    if body is None or not isinstance(body.get("data"), dict):
        return first
    (scan, _failed), commission = await asyncio.gather(
        scan_orders(config, "/campaigns/", {}, fields=_CAMPAIGN_SCAN), call(config, "/campaigns/orders/summary", record=True))
    paid = _ok(commission)
    if scan is None:
        body["note"]["split"] = "the campaigns could not be read, so the split by status is not here"
        return _result(body)
    complete_campaign_summary(body["data"], scan.rows, paid["data"] if paid and isinstance(paid.get("data"), dict) else None)
    body["note"].update(scan.note())
    return _result(body)


@partner_tool(module="PRT019")
async def list_campaigns(
    config: RunnableConfig,
    search: Text("Campaign name or id") = None,
    status_id: Text("Campaign status id") = None,
    type_id: Text("Campaign type id") = None,
    is_open: Flag("true = open for influencers to join") = None,
    status: Text("Status by name as it is today: Draft, Upcoming, Active, Expired or Completed") = None,
    live_only: Flag("Only campaigns running today (active and inside their dates)") = None,
    ending_within_days: Num("Only live campaigns that end within this many days", ge=0, le=365) = None,
    sort_by: Choice("Sort column", "name", "status_id", "created_at", "start_date", "end_date") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of the partner's campaigns (newest first, 25 unless you pass a limit, at most 100, with the total), each
    with name, type, status, whether it is live today, open or limited, revenue target, dates, promo code, product count and
    worked-out figures: days_left, days_to_start, duration_days and is_ending_soon. The note has page_totals (live, ending
    soon, open, by status, targeted revenue) for this page only. status, live_only and ending_within_days make the tool read
    every campaign and filter here, so the total is exact (the backend's status_id filter uses the stored status, so an
    expired campaign is still "active" to it). Use for "which campaigns are live", "which end this week" or "which are open".
    For headline counts use get_campaign_summary; for sales per campaign use get_campaign_scorecard."""
    if status or live_only or ending_within_days is not None:
        scan, failure = await scan_orders(config, "/campaigns/", dict(search=search, status_id=status_id, type_id=type_id, is_open=is_open,
                                                                       sort_by=sort_by, sort_dir=sort_dir), fields=_CAMPAIGN_SCAN)
        if failure:
            return failure
        today = om._today()
        kept = [r for r in scan.rows if _live_campaign(r, status, live_only, ending_within_days, today)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_CAMPAIGN_LIST_FIELDS, add_campaign_list_figures, note=scan.note())
    return await call(config, "/campaigns/", dict(
            search=search, status_id=status_id, type_id=type_id, is_open=is_open, sort_by=sort_by, sort_dir=sort_dir,
            skip=skip, limit=limit or DEFAULT_PAGE), fields=PARTNER_CAMPAIGN_LIST_FIELDS, enrich=add_campaign_list_figures)


@partner_tool(module="PRT019")
async def get_campaign(config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_campaigns")):
    """Full detail of one campaign: description, objective, type, status and whether it is live, open or limited, revenue
    target, dates, promo code, QR, and the attached products with price and discount. Already worked out: days_left,
    days_to_start, duration_days, is_ending_soon, has_document, and discount_pct and discount_amount on each product. Use for
    "show me this campaign" or "what is this campaign's target". Needs the campaign id from list_campaigns. For results use
    get_campaign_performance."""
    return await call(config, "/campaigns/{campaign_id}", dict(campaign_id=campaign_id),
                      fields=PARTNER_CAMPAIGN_FIELDS, enrich=add_campaign_figures, record=True)


@partner_tool(module="PRT019")
async def get_campaign_performance(config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_campaigns")):
    """Performance of one campaign, per influencer, best first: orders, revenue, commission and reach (clicks on their link),
    each with rank, share of the campaign's revenue, average order value, commission as a share of revenue and orders per 100
    clicks. Also totals for the campaign (influencers, influencers with no orders, orders, revenue, commission, reach, average
    order value) and the top influencer. Use for "how is this campaign doing" or "which influencer sells most". Needs the
    campaign id from list_campaigns. For a day-by-day view use get_campaign_trends."""
    return await call(config, "/campaigns/{campaign_id}/analytics/performance", dict(campaign_id=campaign_id),
                      fields=PARTNER_CAMPAIGN_PERFORMANCE_FIELDS, enrich=add_campaign_performance_figures, record=True)


@partner_tool(module="PRT019")
async def get_campaign_trends(
    config: RunnableConfig,
    campaign_id: Required("Campaign id as shown in list_campaigns"),
    days: Num("Window in days, 1 to 90", ge=1, le=90) = None,
):
    """Day-by-day orders, revenue, commission and average order value of one campaign over a window of 1 to 90 days (7 if
    you do not say), with trend_summary: totals, orders a day, days with orders, the best day and how the second half of the
    window compares with the first. Use for "how did this campaign do over the last month". Needs the campaign id from
    list_campaigns. For totals use get_campaign_performance."""
    return await call(config, "/campaigns/{campaign_id}/analytics/performance-trends", dict(campaign_id=campaign_id, days=days),
                      fields=PARTNER_CAMPAIGN_TREND_FIELDS, enrich=add_campaign_trend_figures, record=True)


@partner_tool(module="PRT019")
async def get_campaign_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    territory_name: Text("Only this territory") = None,
    state_id: Text("Only this state id") = None,
    zone_name: Text("Zone: North, South, East, West or Central") = None,
    top_campaigns_limit: Num("How many top campaigns, 1 to 50", ge=1, le=50) = None,
):
    """Analytics across all the partner's campaigns for a period, with the dates in `period` (default last 30 days): summary
    (active campaigns, orders, revenue, average order value and the conversion rate, each against the period before), revenue
    of the top campaigns, orders per week with a summary, the funnel and each campaign's share of revenue. Careful:
    total_participants is clicks over the campaigns' whole life, not people, and the conversion rate is the period's orders over
    those clicks; the note's `definitions` say so. Use for "how are my campaigns doing" or "how does this month compare". For
    one campaign use get_campaign_performance; for sales against targets use get_campaign_scorecard."""
    return await call(config, "/campaigns/analytics", dict(
            date_from=date_from, date_to=date_to, territory_name=territory_name, state_id=state_id, zone_name=zone_name,
            top_campaigns_limit=top_campaigns_limit), fields=PARTNER_CAMPAIGN_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: add_campaign_analytics_figures(rows, date_from, date_to))


@partner_tool(module="PRT019")
async def get_campaign_scorecard(
    config: RunnableConfig,
    status: Text("Only campaigns in this status today: Draft, Upcoming, Active, Expired or Completed") = None,
    live_only: Flag("Only campaigns running today") = None,
    limit: Num("How many campaigns to list, 1 to 100 (default 25)", ge=1, le=100) = None,
):
    """One line per campaign, best revenue first: status, dates, days left, revenue target, orders, revenue, commission, pending
    commission, average order value, influencers selling, target_achieved_pct, elapsed_pct (how far through its dates) and
    pace_pct (achieved less elapsed: below zero is behind). Totals show how many campaigns have no orders and which live ones
    are behind their target. It reads every campaign and every attributed order. Use for "which campaign earns most", "which
    campaigns are behind target" or "which live campaigns have no orders". For one campaign's influencers use
    get_campaign_performance."""
    scan, failure = await scan_orders(config, "/campaigns/", {}, fields=_CAMPAIGN_SCAN)
    if failure:
        return failure
    got, failure = await read_all(config, "/campaigns/orders", {})
    if failure:
        return failure
    today = om._today()
    campaigns = [c for c in scan.rows if _live_campaign(c, status, live_only, None, today)]
    card = campaign_scorecard(campaigns, rows_of(got[0]), today)
    card["campaigns"] = card["campaigns"][: (limit or DEFAULT_PAGE)]
    return package_result({"data": card}, got[1], record=True, note={**scan.note(), "campaigns_listed": len(card["campaigns"]), "campaigns_matching": len(campaigns)})


@partner_tool(module="PRT019")
async def list_campaign_products(config: RunnableConfig, campaign_id: Required("Campaign id as shown in list_campaigns")):
    """The products attached to one campaign: product name, item code, selling price, standard price and the discount (amount
    and percent). The note has the product count and the average discount. Use for "which products are in this campaign". Needs
    the campaign id from list_campaigns."""
    return await call(config, "/campaigns/{campaign_id}/products", dict(campaign_id=campaign_id),
                      fields=PARTNER_CAMPAIGN_PRODUCT_FIELDS, enrich=add_campaign_product_figures)


@partner_tool(module="PRT019")
async def list_campaign_types(config: RunnableConfig):
    """The campaign types with type_id and name. Use to turn a type name into the type_id that list_campaigns filters on. Not for campaign data; use list_campaigns."""
    return await call(config, "/campaigns/types")


@partner_tool(module="PRT019")
async def list_campaign_statuses(config: RunnableConfig):
    """The stored campaign statuses with status_id and name. Use to turn a status name into the status_id that list_campaigns
    filters on. A campaign can also read Upcoming or Expired today (an Active one outside its dates), which is not a stored
    status: filter on that with list_campaigns status. Not for campaign data or counts; use list_campaigns or get_campaign_summary."""
    return await call(config, "/campaigns/statuses", enrich=lambda rows: {
        "not_stored": "Upcoming and Expired are worked out from the dates and are not in this list; list_campaigns status accepts them"})


# ---- orders and commission -------------------------------------------------------------------------
@partner_tool(module="PRT019")
async def list_campaign_orders(
    config: RunnableConfig,
    campaign_id: Text("Only this campaign") = None,
    status_id: Choice("Commission status: CS001 pending, CS002 approved, CS003 rejected", *COMMISSION_STATUS) = None,
    order_date: Text("Exact order date, YYYY-MM-DD") = None,
    influencer: Text("Part of an influencer's name") = None,
    search: Text("Part of an order number, farmer, campaign, influencer or product name") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Orders placed through the partner's campaigns by influencers, newest first (25 unless you pass a limit, at most 100,
    with the total): order number and status, farmer, campaign, influencer, product, order value, commission amount and
    status, and worked-out commission_pct, is_pending and days_pending. The note has page_totals (orders, value, commission,
    pending commission, by status) for this page only. The backend returns every row at once with no paging, so the tool reads
    them all and the total is exact. Use for "which campaign orders are pending commission" or "orders by influencer X". For sums
    and groupings use get_commission_totals."""
    got, failure = await read_all(config, "/campaigns/orders", dict(campaign_id=campaign_id, status_id=status_id, order_date=order_date))
    if failure:
        return failure
    kept = [r for r in rows_of(got[0]) if has(r, influencer, "influencer_name") and in_range(r, date_from, date_to)
            and has(r, search, "order_number", "farmer_name", "campaign_name", "influencer_name", "product_name")]
    return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, got[1], PARTNER_CAMPAIGN_ORDER_FIELDS,
                          add_attribution_list_figures)


@partner_tool(module="PRT019")
async def get_campaign_commission_summary(config: RunnableConfig):
    """Commission totals across all campaigns: total, paid and pending commission and the number of payout requests. Careful:
    the backend's total includes rejected entries, and its "paid" is the commission APPROVED and credited to influencer wallets,
    not money sent. It also reads the payout summary and adds: approved_commission, rejected_commission, the three shares,
    settled_amount (actually paid out), credited_not_paid_out (approved less settled: credit still in wallets, an estimate) and
    open_payout_requests. Use for "how much commission is pending" or "how much do we still owe influencers". For the entries by
    campaign or influencer use get_commission_totals; for payout counts use get_payout_request_summary."""
    first = await call(config, "/campaigns/orders/summary", record=True)
    body = _ok(first)
    if body is None or not isinstance(body.get("data"), dict):
        return first
    payout = _ok(await call(config, "/wallet/payout-requests/summary", record=True))
    complete_commission_summary(body["data"], payout["data"] if payout and isinstance(payout.get("data"), dict) else None)
    body["note"]["definitions"] = {"paid_commission": "approved commission, credited to wallets; the partner has not necessarily paid it out",
                                   "total_commission": "all commission entries, rejected ones included"}
    return _result(body)


@partner_tool(module="PRT019")
async def get_commission_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    campaign_id: Text("Only this campaign") = None,
    status_id: Choice("Only this commission status: CS001 pending, CS002 approved, CS003 rejected", *COMMISSION_STATUS) = None,
    influencer: Text("Part of an influencer's name") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the orders placed through the partner's campaigns (order dates), not one page: orders, order value,
    average order value, commission, commission as a share of value, how many influencers and campaigns; commission by status
    (pending, approved, rejected) and how long the pending ones have waited; by month; by campaign (top 10 by revenue, and the
    one with the most pending commission); and by influencer (top 10 by revenue, the one with the most orders, the most pending
    commission). Give compare_from and compare_to for an earlier period and the change. With no dates it covers everything. Use
    for "which influencer sells most", "how much commission is pending and for whom", "which campaign earns most commission",
    "commission this month against last". The backend returns every row at once, so this is exact."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    got, failure = await read_all(config, "/campaigns/orders", dict(campaign_id=campaign_id, status_id=status_id))
    if failure:
        return failure
    everything = [r for r in rows_of(got[0]) if has(r, influencer, "influencer_name")]
    rows = [r for r in everything if in_range(r, date_from, date_to)]
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, campaign_id=campaign_id,
                                                               status_id=status_id, influencer=influencer).items() if v},
                            **summarise_commissions(rows)}
    if compare_from:
        before = summarise_commissions([r for r in everything if in_range(r, compare_from, compare_to)])
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare(data, before)}
    return package_result({"data": data}, got[1], record=True, note={"orders_read": len(everything)})


@partner_tool(module="PRT019")
async def list_campaign_influencers(
    config: RunnableConfig,
    campaign_id: Text("Only influencers on this campaign") = None,
    search: Text("Part of an influencer's name") = None,
    no_orders_only: Flag("Only influencers who have not brought in an order yet") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (default 25)", ge=1, le=100) = None,
):
    """Influencers connected to the partner's campaigns: name, campaigns joined, when they last joined, and what each has sold
    (orders, revenue, commission, pending commission, last order date, has_orders; for one campaign if campaign_id is given).
    Contact details are not returned. The tool reads every influencer, so the total is exact; no_orders_only finds the ones who
    have sold nothing. Use for "who are my influencers" or "which influencers have not sold anything". For payments use
    list_payout_requests; for a ranking use get_commission_totals."""
    scan, failure = await scan_orders(config, "/campaigns/influencers", dict(campaign_id=campaign_id, sort_dir=sort_dir), fields=_INFLUENCER_SCAN)
    if failure:
        return failure
    got, _failed = await read_all(config, "/campaigns/orders", dict(campaign_id=campaign_id))
    orders = rows_of(got[0]) if got else None
    add_influencer_figures(scan.rows, orders)
    kept = [r for r in scan.rows if has(r, search, "name") and (not no_orders_only or r.get("has_orders") is False)]
    return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, scan.source, PARTNER_INFLUENCER_FIELDS,
                          lambda rows: add_influencer_figures(rows, orders),
                          note={**scan.note(), **({} if orders is not None else {"orders": "the orders could not be read, so sales figures are empty"})})


@partner_tool(module="PRT019")
async def list_commission_tiers(config: RunnableConfig):
    """The partner's influencer commission tiers, lowest level first: level, name, revenue range (also in words as range_text),
    commission rate, whether it is active and whether it is the top tier (no upper limit). Use for "what commission rates do
    we pay". For the tier of one influencer use get_influencer_commission_tier."""
    return await call(config, "/partner/commission-tiers", fields=PARTNER_COMMISSION_TIER_FIELDS, enrich=add_tier_list_figures)


@partner_tool(module="PRT019")
async def list_commission_attributions(
    config: RunnableConfig,
    status_id: Choice("CS001 pending, CS002 approved, CS003 rejected", *COMMISSION_STATUS) = None,
    search: Text("Part of an order number, farmer, campaign, influencer or product name") = None,
    influencer: Text("Part of an influencer's name") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Commission entries earned by influencers on the partner's orders, newest first (25 unless you pass a limit, at most 100,
    with the total): order, campaign, influencer, product, order value, commission amount and status (pending, approved,
    rejected), payment mode and worked-out commission_pct, is_pending and days_pending. The note has page_totals (orders, value,
    commission, pending commission, by status) for this page only. The backend returns every row at once, so the total is
    exact. Use for "which commissions are waiting for approval" or "commissions for influencer X". For sums use
    get_commission_totals; for one entry use get_commission_attribution."""
    got, failure = await read_all(config, "/wallet/commission-attributions", dict(status_id=status_id))
    if failure:
        return failure
    kept = [r for r in rows_of(got[0]) if has(r, influencer, "influencer_name") and in_range(r, date_from, date_to)
            and has(r, search, "order_number", "farmer_name", "campaign_name", "influencer_name", "product_name")]
    return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, got[1], PARTNER_COMMISSION_FIELDS,
                          add_attribution_list_figures)


@partner_tool(module="PRT019")
async def get_commission_attribution(
    config: RunnableConfig,
    attribution_id: Required("Attribution id as shown in list_commission_attributions"),
):
    """Detail of one commission entry earned by an influencer on an order: order, farmer, campaign, influencer, product, order
    value, commission amount and status, with commission_pct, is_pending and days_pending. Use to explain a single commission.
    Needs the attribution id from list_commission_attributions."""
    return await call(config, "/wallet/commission-attributions/{attribution_id}", dict(attribution_id=attribution_id),
                      fields=PARTNER_COMMISSION_FIELDS, enrich=add_attribution_figures, record=True)


# ---- payouts and the wallet ledger -----------------------------------------------------------------
@partner_tool(module="PRT019")
async def get_payout_request_summary(config: RunnableConfig):
    """Totals of influencer payout requests: number requested, pending, approved and settled, and the total amount settled. It
    also reads the requests and adds: rejected_requests, open_requests and open_amount (pending and approved: waiting to be
    paid), pending_amount, approved_amount, oldest_open_days, avg_settled_amount and avg_days_to_settle. Use for "how many
    payouts are pending" or "how much is waiting to be paid". For the requests themselves use list_payout_requests; for who
    and when use get_payout_totals."""
    first = await call(config, "/wallet/payout-requests/summary", record=True)
    body = _ok(first)
    if body is None or not isinstance(body.get("data"), dict):
        return first
    got, _failed = await read_all(config, "/wallet/payout-requests", {})
    if got is None:
        body["note"]["split"] = "the requests could not be read, so the amounts are not here"
        return _result(body)
    complete_payout_summary(body["data"], rows_of(got[0]))
    return _result(body)


@partner_tool(module="PRT019")
async def list_payout_requests(
    config: RunnableConfig,
    status_id: Choice("Payout status", "PENDING", "APPROVED", "REJECTED", "SETTLED") = None,
    search: Text("Payout request id or influencer name") = None,
    campaign_id: Text("Only influencers earning on this campaign") = None,
    requested_date: Text("Exact request date, YYYY-MM-DD") = None,
    open_only: Flag("Only requests still waiting: pending or approved, not yet paid") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Influencer payout requests to the partner, newest first (25 unless you pass a limit, at most 100, with the total):
    influencer, campaigns they earn on, requested amount, balance at the time, receivable amount, status, when requested and
    reviewed, review remarks, settlement reference and settled date, and worked-out status_label, is_open, days_waiting,
    days_to_review and days_to_settle. Bank details are not returned. The note has page_totals (requests, amount, open,
    by status) for this page only. The backend returns every row at once, so the total is exact. Use for "which payouts are
    waiting for approval" or "payouts for influencer X". For counts use get_payout_request_summary; for groupings use
    get_payout_totals."""
    got, failure = await read_all(config, "/wallet/payout-requests", dict(status_id=status_id, search=search, campaign_id=campaign_id,
                                                                         requested_date=requested_date))
    if failure:
        return failure
    kept = [r for r in rows_of(got[0]) if in_range(r, date_from, date_to, "requested_at")
            and (not open_only or str(r.get("status_id")) in ("PENDING", "APPROVED"))]
    return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, got[1], PARTNER_PAYOUT_FIELDS,
                          add_payout_list_figures)


@partner_tool(module="PRT019")
async def get_payout_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    campaign_id: Text("Only influencers earning on this campaign") = None,
    status_id: Choice("Only this payout status", "PENDING", "APPROVED", "REJECTED", "SETTLED") = None,
):
    """Totals over ALL influencer payout requests (request dates): count and amount, by status; what is still open (pending
    review, approved but not settled, the oldest and how long it has waited); how fast the partner reviews and settles (average
    days); by month; and by influencer (top 10 by amount requested, with settled and open amounts, and who has the most open).
    Use for "how much do we owe in payouts", "who has been waiting longest", "how long do we take to pay". The backend returns
    every row at once, so this is exact. For one request use list_payout_requests."""
    got, failure = await read_all(config, "/wallet/payout-requests", dict(status_id=status_id, campaign_id=campaign_id))
    if failure:
        return failure
    rows = [r for r in rows_of(got[0]) if in_range(r, date_from, date_to, "requested_at")]
    data = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, campaign_id=campaign_id, status_id=status_id).items() if v},
            **summarise_payouts(rows)}
    return package_result({"data": data}, got[1], record=True)


@partner_tool(module="PRT019")
async def list_wallet_transactions(
    config: RunnableConfig,
    influencer: Text("Part of an influencer's name") = None,
    type: Choice("earned = commission credited, payout = money paid out", "earned", "payout") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Wallet ledger of influencers earning under the partner, newest first (25 unless you pass a limit, at most 100, with the
    total): date, the influencer (named), what it is (Commission earned or Payout) and its direction, amount, closing balance and
    remarks. The note has page_totals (entries, earned, paid out, net) for this page only. The backend returns every entry at
    once and names no influencer, so the tool reads them all and looks the names up. Use for "what was paid out recently" or
    "what did influencer X earn". For payout requests and their status use list_payout_requests."""
    got, failure = await read_all(config, "/wallet/transactions", {})
    if failure:
        return failure
    scan, _failed = await scan_orders(config, "/campaigns/influencers", {}, fields=_INFLUENCER_SCAN)
    names = {str(p.get("influencer_id")): str(p.get("name")) for p in (scan.rows if scan else [])}
    wanted = {"earned": "WTT001", "payout": "WTT002"}.get(type or "")
    rows = sorted(rows_of(got[0]), key=lambda r: str(r.get("transaction_date") or r.get("created_at") or ""), reverse=True)
    kept = [r for r in rows if in_range(r, date_from, date_to, "transaction_date") and (not wanted or r.get("transaction_type_id") == wanted)
            and (not (influencer or "").strip() or (influencer or "").strip().lower() in names.get(str(r.get("influencer_id")), "").lower())]
    note = {} if scan else {"names": "the influencers could not be read, so entries are not named"}
    return package_result({"data": page(kept, skip, limit, DEFAULT_PAGE), "total": len(kept)}, got[1], PARTNER_LEDGER_FIELDS,
                          lambda r: add_ledger_figures(r, names), note=note)


@partner_tool(module="PRT019")
async def get_influencer_commission_tier(
    config: RunnableConfig,
    influencer_id: Required("Influencer id as shown in list_campaign_influencers"),
):
    """The commission tier an influencer is currently on (level, name, revenue range, commission rate), the date it took effect
    and the days on it. It also reads the partner's tiers and the influencer's attributed orders and adds attributed_revenue,
    next_tier and revenue_to_next_tier (how much more attributed revenue the next level needs; empty on the top tier). Use for
    "which tier is this influencer in" or "how far is she from the next tier". Needs the influencer id from
    list_campaign_influencers. For all tiers use list_commission_tiers."""
    first, tiers_result, orders = await asyncio.gather(
        call(config, "/partner/influencers/{influencer_id}/tier", dict(influencer_id=influencer_id), record=True),
        call(config, "/partner/commission-tiers"),
        read_all(config, "/campaigns/orders", dict(influencer_id=influencer_id)))
    body = _ok(first)
    if body is None or not isinstance(body.get("data"), dict):
        return first
    tiers_body = _ok(tiers_result)
    tiers = [t for t in (tiers_body["data"] if tiers_body and isinstance(tiers_body.get("data"), list) else []) if isinstance(t, dict)] if tiers_body else None
    got, _failed = orders
    revenue = round(sum(float(r.get("order_value") or 0) for r in rows_of(got[0])), 2) if got else None
    add_influencer_tier_figures([body["data"]], tiers, revenue)
    return package_result({"data": body["data"]}, body["source"], PARTNER_INFLUENCER_TIER_FIELDS, record=True)
