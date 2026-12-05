"""Platform-wide analytics: admin_service /admin/analytics/* and /admin/stats.

Super Admin / Admin / Platform Admin routes. Omit partner_id for all partners (the answer then also holds a per-partner breakdown).
Dates default to a trailing 30-day window (inventory: a live snapshot). The /admin/analytics/export route is a file download
(it only reformats data already fetched) and is not exposed. Figures and field lists: super_admin_analytics_metrics.py; every field
left out is listed in tasks/2026-12-04/super_admin-analytics-admanalytics/.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Limit, Num, Text, _fail, call, package_result, super_admin_tool
from tools.super_admin.analytics.metrics import (CAMPAIGN_ANALYTICS_FIELDS, INVENTORY_ANALYTICS_FIELDS, INVOICE_ANALYTICS_FIELDS,
                                            ORDER_ANALYTICS_FIELDS, REWARD_ANALYTICS_FIELDS, SCORE_SORTS, SYSTEM_STATS_FIELDS,
                                            add_platform_campaign_figures, add_platform_inventory_figures,
                                            add_platform_invoice_figures, add_platform_order_figures,
                                            add_platform_reward_figures, add_system_stats_figures, build_scorecard, score_totals)

PartnerId = Text("Partner id; leave empty for all partners")
DEFAULT_TOP = 10
DEFAULT_PAGE = 25


@super_admin_tool()
async def admin_get_campaign_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    top_campaigns_limit: Num("How many top campaigns to include (default 10)", ge=1, le=50) = None,
):
    """Platform-wide campaign analytics across all partners (or one partner), for a date range (default last 30 days, the answer says which dates): summary (active campaigns, orders, revenue, conversion, average order value, each with change against the earlier period), performance, weekly trend with summary, conversion funnel, revenue contribution and top campaign. With no partner_id it also has partner_breakdown: one row per partner with revenue share, rank and totals. Use for "how are campaigns performing" or "which partner's campaigns earn most". For one influencer's campaigns use admin_list_influencer_campaigns."""
    return await call(config, "/admin/analytics/campaigns", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, top_campaigns_limit=top_campaigns_limit or DEFAULT_TOP),
            fields=CAMPAIGN_ANALYTICS_FIELDS, record=True, enrich=lambda rows: add_platform_campaign_figures(rows, date_from, date_to))


@super_admin_tool()
async def admin_get_inventory_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    category_id: Text("Product category id") = None,
    fast_moving_limit: Num("How many fast-moving products (default 10)", ge=1, le=50) = None,
    slow_moving_limit: Num("How many slow-moving products (default 10)", ge=1, le=50) = None,
):
    """Platform-wide inventory analytics across all partners and their dealer networks (or one partner's network): summary (stock value, SKUs, low and out of stock, turnover and turnover in days), fast and slow moving products, availability, value by category with shares, stock aging, and which partners' figures are stale. No dates gives a live snapshot. With no partner_id it also has partner_breakdown: one row per partner with value share, rank and totals. Use for "which products are slow moving" or "which partner holds the most stock". For catalogue product lists use the catalog tools."""
    return await call(config, "/admin/analytics/inventory", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, category_id=category_id,
            fast_moving_limit=fast_moving_limit or DEFAULT_TOP, slow_moving_limit=slow_moving_limit or DEFAULT_TOP),
            fields=INVENTORY_ANALYTICS_FIELDS, record=True, enrich=lambda rows: add_platform_inventory_figures(rows, date_from, date_to))


@super_admin_tool()
async def admin_get_invoice_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    top_dealers_limit: Num("How many top dealers (default 10)", ge=1, le=50) = None,
    risk_bucket: Choice("Overdue risk bucket in days", "0", "15", "30", "60") = None,
):
    """Platform-wide invoice analytics across all partners (or one partner), for a date range (default last 30 days, the answer says which dates): billed, collected, pending, overdue and credited amounts, outstanding (pending plus overdue) and collection rate, invoice status shares, monthly trend with summary, outstanding aging with shares and the over-60-day total, and the dealers who owe most with rank and share. With no partner_id it also has partner_breakdown: one row per partner with outstanding share, overdue share and totals, plus an Others row for invoices no partner accounts for. Use for "how much is overdue", "which dealers owe the most" or "which partner has the most outstanding". Filter by date range or overdue risk bucket."""
    return await call(config, "/admin/analytics/invoices", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit or DEFAULT_TOP,
            risk_bucket=risk_bucket),
            fields=INVOICE_ANALYTICS_FIELDS, record=True, enrich=lambda rows: add_platform_invoice_figures(rows, date_from, date_to))


@super_admin_tool()
async def admin_get_order_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
    category_id: Text("Product category id") = None, territory: Text("Territory name") = None,
    top_products_limit: Num("How many top products (default 10)", ge=1, le=50) = None,
):
    """Platform-wide order analytics across all partners (or one partner's network), for a date range (default last 30 days, the answer says which dates): summary (orders, pending, completed, cancelled, completion rate, orders a day, purchase returns, each with change against the earlier period), weekly trend with busiest week, status mix, indent value against order value, top ordered products and most returned products with shares. With no partner_id it also has partner_breakdown: one row per partner with orders, share, cancel rate, rank and totals. Use for "how many orders this month" or "which partner has the most orders". Filter by dates, category or territory. For one end user's orders use admin_list_end_user_orders."""
    return await call(config, "/admin/analytics/orders", dict(
            partner_id=partner_id, date_from=date_from, date_to=date_to, category_id=category_id,
            territory=territory, top_products_limit=top_products_limit or DEFAULT_TOP),
            fields=ORDER_ANALYTICS_FIELDS, record=True, enrich=lambda rows: add_platform_order_figures(rows, date_from, date_to))


@super_admin_tool()
async def admin_get_reward_analytics(
    config: RunnableConfig, partner_id: PartnerId = None, date_from: DateFrom = None, date_to: DateTo = None,
):
    """Platform-wide reward (loyalty) analytics across all partners that have a loyalty database (or one partner), for a date range (default last 30 days): points issued, redeemed, net, redemption rate, active members and points expiring soon with change against the earlier period, points trend, top redeemed rewards with shares, tier distribution, program performance, and which partners' snapshots are stale. With no partner_id it also has partner_breakdown. has_data is false when nothing was issued or redeemed (a partner without its own database has no loyalty data). Use for "how many reward points were redeemed". Referral reward rules are in admin_get_referral_settings."""
    return await call(config, "/admin/analytics/rewards", dict(partner_id=partner_id, date_from=date_from, date_to=date_to),
                      fields=REWARD_ANALYTICS_FIELDS, record=True, enrich=lambda rows: add_platform_reward_figures(rows, date_from, date_to))


@super_admin_tool()
async def admin_get_system_stats(config: RunnableConfig):
    """Headline platform account counts from the admin dashboard: total accounts, active (flag on) and inactive accounts with the active share, admin and super admin counts and everyone else. These are account rows of every portal, not people online now. Use for "how many users are on the platform". For who is online right now use admin_get_active_users_summary."""
    return await call(config, "/admin/stats", fields=SYSTEM_STATS_FIELDS, record=True, enrich=add_system_stats_figures)


def _body(result) -> dict[str, Any]:
    try:
        body = json.loads(result[0])
    except (TypeError, ValueError, IndexError):
        return {}
    return body if isinstance(body, dict) else {}


@super_admin_tool()
async def admin_get_partner_scorecard(
    config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None,
    sort_by: Choice("What to rank partners by (default orders)", *SCORE_SORTS) = None, limit: Limit = None,
):
    """One row per partner joining the four analytics breakdowns: orders (completed, cancelled, cancel rate), invoiced and outstanding and overdue amounts with collection rate, stock value with low and out-of-stock items, and campaign orders and revenue. Ranked by orders, invoiced, outstanding, overdue, stock_value or campaign_revenue (25 rows by default, at most 100); the totals cover every partner, not only the rows shown. Dates apply to orders, invoices and campaigns (default last 30 days; with dates the stock figures are as of date_to). Use for "compare my partners", "which partner is weakest" or "which partners have overdue invoices". If a part could not be read it is named in unavailable and its figures are null."""
    args = dict(date_from=date_from, date_to=date_to)
    parts = {"orders": "/admin/analytics/orders", "invoices": "/admin/analytics/invoices",
             "stock": "/admin/analytics/inventory", "campaigns": "/admin/analytics/campaigns"}
    results: dict[str, list[dict[str, Any]] | None] = {}
    unavailable: list[str] = []
    source: dict[str, Any] = {}
    failure = None
    for name, path in parts.items():
        res = await call(config, path, args, fields=["partner_breakdown"], record=True)
        body = _body(res)
        data = body.get("data")
        if body.get("ok") and isinstance(data, dict) and isinstance(data.get("partner_breakdown"), list):
            results[name] = data["partner_breakdown"]
            source = source or body.get("source", {})
        else:
            results[name] = None
            unavailable.append(name)
            failure = failure or res
    if len(unavailable) == len(parts):
        return failure or _fail("The analytics could not be read.", {})
    rows = build_scorecard(results["orders"], results["invoices"], results["stock"], results["campaigns"])
    key = SCORE_SORTS.get(sort_by or "orders", "orders")
    rows.sort(key=lambda r: (r.get(key) is None, -(r.get(key) or 0), str(r.get("partner_name"))))
    shown = rows[: limit or DEFAULT_PAGE]
    for i, r in enumerate(shown, start=1):
        r["rank"] = i
    source = {**source, "endpoint": "GET /admin/analytics/orders, invoices, inventory, campaigns (partner_breakdown of each)"}
    data = {"sorted_by": sort_by or "orders", "partners": shown, "rows_shown": len(shown), "rows_total": len(rows),
            "totals": score_totals(rows), "unavailable": unavailable}
    return package_result({"data": data}, source, record=True,
                          note={"scope": "totals cover every row of the breakdowns; the backend lists at most 500 active partners"})
