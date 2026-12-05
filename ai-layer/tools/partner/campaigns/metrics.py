"""What the partner campaign tools return, and the figures worked out for them (PRT019).

Same idea as invoice_metrics.py: the backend sends many fields per row, so each tool keeps the ones a question needs and
adds a few ready-made ones. Every field a tool leaves out is listed in tasks/2026-12-01/partner-campaigns-prt019/, so it
can be added back when it is really needed.

Privacy: influencer rows carry an email and a mobile number in keys the trimmer does not mask (it masks only keys named
exactly `mobile` or `email`, and these are, but the payout detail route also sends bank details). Contact and bank fields
are removed here, in the field lists, not left to the trimmer.

Rules used here:
  commission status   CS001 pending, CS002 approved (credited to the influencer's wallet), CS003 rejected
  payout status       PENDING, APPROVED (reviewed, not yet paid), REJECTED, SETTLED (money sent)
  live campaign       the backend's `is_live`: status Active and today inside the start and end dates
  today               the India calendar day
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx
from langchain_core.runnables import RunnableConfig

from tools.partner.orders import metrics as om
from tools._base import _fail, _prepare, _response_failure
from app.core.config import settings
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

COMMISSION_STATUS_LABEL = {"CS001": "Pending", "CS002": "Approved", "CS003": "Rejected"}
PAYOUT_STATUS_LABEL = {"PENDING": "Pending", "APPROVED": "Approved", "REJECTED": "Rejected", "SETTLED": "Settled"}
LEDGER_TYPE_LABEL = {"WTT001": "Commission earned", "WTT002": "Payout"}
_ENDING_SOON_DAYS = 7


# ---- reading a route that has no paging -------------------------------------------------------------

async def read_all(config: RunnableConfig, path: str, args: dict[str, Any] | None = None):
    """GET `path` and return ((payload, source), None), or (None, failure) with a ready-made failure for the model.

    Unlike `call` it does not cut the rows to 100. Four campaign routes (orders, commission attributions, payout requests
    and the wallet ledger) return every row in one response with no paging and no total, so the tool reads them whole and
    filters and pages them itself."""
    req, failure = _prepare(config, path, args)
    if failure:
        return None, failure
    req.source.update(endpoint=f"GET {req.path}", fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        resp = await req.http.request("GET", f"{settings.base_url}{req.path}", headers={"Authorization": f"Bearer {req.ctx.token}"},
                                      timeout=settings.REQUEST_TIMEOUT_SECONDS, params=req.args)
    except httpx.HTTPError:
        return None, _fail("The backend could not be reached.", req.source)
    if failure := _response_failure(resp, req.source, "You don't have access to this data.", "The backend returned an error"):
        return None, failure
    try:
        return (resp.json(), req.source), None
    except ValueError:
        return None, _fail("The backend returned a non-JSON response.", req.source)


def rows_of(payload: Any) -> list[dict[str, Any]]:
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def page(rows: list[Any], skip: int | None, limit: int | None, default: int = 25) -> list[Any]:
    first = skip or 0
    return rows[first:first + (limit or default)]


def has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


def in_range(row: dict[str, Any], start: str | None, end: str | None, key: str = "created_at") -> bool:
    """The row's India date is on or between the two dates. A row with no date is left out when a date is given."""
    if not (start or end):
        return True
    day = _day(row.get(key))
    return bool(day) and (not start or day.isoformat() >= start[:10]) and (not end or day.isoformat() <= end[:10])


def _count_by(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        label = str(r.get(key) or "Unknown")
        out[label] = out.get(label, 0) + 1
    return out


# ---- get_campaign_summary --------------------------------------------------------------------------

CAMPAIGN_SUMMARY_NOTE = {
    "total_commission": "every commission entry the partner's campaigns have earned, REJECTED ones included",
    "approved_commission": "approved and credited to the influencers' wallets (the backend calls it paid_commission; it is not "
                           "the same as paid out, see payout settled amounts)",
}


def complete_campaign_summary(summary: dict[str, Any], campaigns: list[dict[str, Any]], commission: dict[str, Any] | None) -> None:
    """Add what the backend summary leaves out, in place, from the campaign list and the commission summary.

    by_status               campaigns per status as they stand today (Draft, Upcoming, Active, Expired, Completed)
    open_campaigns          campaigns any influencer can join
    ending_within_7_days    live campaigns that end in the next 7 days
    without_products        campaigns with no product attached
    targeted_revenue        the revenue targets of the live campaigns, added up
    approved_commission, rejected_commission   from the commission summary: total less approved less pending is rejected
    """
    today = om._today()
    live = [c for c in campaigns if c.get("is_live")]
    soon = 0
    for c in live:
        end = _day(c.get("end_date"))
        soon += bool(end and 0 <= (end - today).days <= _ENDING_SOON_DAYS)
    summary.update(
        by_status=_count_by(campaigns, "effective_status_name"),
        open_campaigns=sum(bool(c.get("is_open")) for c in campaigns),
        ending_within_7_days=soon,
        without_products=sum(not c.get("product_count") for c in campaigns),
        live_targeted_revenue=round(sum(_money(c.get("targeted_revenue")) for c in live), 2),
    )
    if commission is not None:
        total, pending = _money(summary.get("total_commission")), _money(summary.get("pending_commission"))
        approved = _money(commission.get("paid_commission"))
        summary.update(approved_commission=round(approved, 2), rejected_commission=round(max(total - pending - approved, 0), 2),
                       pending_pct=_pct(pending, total), approved_pct=_pct(approved, total))


# ---- list_campaigns and get_campaign ---------------------------------------------------------------

CAMPAIGN_FLAG_FIELDS = ("days_left", "days_to_start", "duration_days", "is_ending_soon")

PARTNER_CAMPAIGN_LIST_FIELDS: list[Any] = [
    "campaign_id", "name", "campaign_type_name", "status_id", "status_name", "effective_status_name", "is_live", "is_open",
    "targeted_revenue", "start_date", "end_date", "promocode", "qr_applicable", "product_count", "published_at", "created_at",
    *CAMPAIGN_FLAG_FIELDS,
]
_PRODUCT_KEPT = ["product_name", "item_code", "selling_price", "standard_price", "discount_pct", "discount_amount"]
PARTNER_CAMPAIGN_FIELDS: list[Any] = [
    "campaign_id", "name", "campaign_type_name", "status_name", "effective_status_name", "is_live", "is_open", "description",
    "objective", "targeted_revenue", "start_date", "end_date", "promocode", "qr_applicable", "published_at", "product_count",
    "created_at", ("products", _PRODUCT_KEPT), "has_document", *CAMPAIGN_FLAG_FIELDS,
]


def add_campaign_flags(row: dict[str, Any], today) -> None:
    """days_left        live campaigns: days until the end date (0 on the last day)
    days_to_start       upcoming campaigns: days until the start date
    duration_days       start to end, both days counted
    is_ending_soon      live and ending within 7 days"""
    start, end = _day(row.get("start_date")), _day(row.get("end_date"))
    live = bool(row.get("is_live"))
    left = (end - today).days if live and end and end >= today else None
    row.update(
        days_left=left, days_to_start=(start - today).days if start and start > today else None,
        duration_days=(end - start).days + 1 if start and end else None,
        is_ending_soon=bool(live and left is not None and left <= _ENDING_SOON_DAYS),
    )


def add_campaign_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    campaigns = [r for r in rows if isinstance(r, dict)]
    for c in campaigns:
        add_campaign_flags(c, today)
    return {"page_totals": {
        "scope": "only the campaigns on this page, not every match; use rows_total for the full count",
        "campaigns": len(campaigns), "live": sum(bool(c.get("is_live")) for c in campaigns),
        "ending_soon": sum(c["is_ending_soon"] for c in campaigns), "open": sum(bool(c.get("is_open")) for c in campaigns),
        "by_status": _count_by(campaigns, "effective_status_name"),
        "targeted_revenue": round(sum(_money(c.get("targeted_revenue")) for c in campaigns), 2),
    }}


def add_campaign_figures(records: list[Any]) -> dict[str, Any]:
    """Dates worked out, and the discount on each product.

    has_document   a campaign document is attached (the link itself is not shown)
    discount_pct, discount_amount   on each product: standard price against selling price"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_campaign_flags(record, om._today())
    record["has_document"] = bool(record.get("campaign_document"))
    for p in (p for p in (record.get("products") or []) if isinstance(p, dict)):
        standard, selling = _money(p.get("standard_price")), _money(p.get("selling_price"))
        p["discount_amount"] = round(standard - selling, 2) if standard and selling else None
        p["discount_pct"] = _pct(standard - selling, standard) if standard and selling else None
    return {}


# ---- campaign products -----------------------------------------------------------------------------

PARTNER_CAMPAIGN_PRODUCT_FIELDS: list[Any] = _PRODUCT_KEPT


def add_campaign_product_figures(rows: list[Any]) -> dict[str, Any]:
    products = [r for r in rows if isinstance(r, dict)]
    for p in products:
        standard, selling = _money(p.get("standard_price")), _money(p.get("selling_price"))
        p["discount_amount"] = round(standard - selling, 2) if standard and selling else None
        p["discount_pct"] = _pct(standard - selling, standard) if standard and selling else None
    discounts = [p["discount_pct"] for p in products if p["discount_pct"] is not None]
    return {"page_totals": {
        "products": len(products), "avg_discount_pct": round(sum(discounts) / len(discounts), 1) if discounts else None,
        "unresolved": sum(not p.get("product_name") for p in products),
    }}


# ---- performance of one campaign -------------------------------------------------------------------

_PERF_ROW = ["influencer_id", "influencer_name", "total_orders", "total_revenue", "total_commission", "reach", "rank",
             "share_of_revenue_pct", "avg_order_value", "commission_pct", "orders_per_100_clicks"]
PARTNER_CAMPAIGN_PERFORMANCE_FIELDS: list[Any] = ["campaign_id", ("influencers", _PERF_ROW), "totals", "top_influencer"]


def add_campaign_performance_figures(records: list[Any]) -> dict[str, Any]:
    """Rank and shares for each influencer of the campaign, and the campaign's totals.

    rank                 by revenue
    share_of_revenue_pct this influencer's part of the campaign's revenue
    avg_order_value      revenue over orders
    commission_pct       commission as a share of revenue
    orders_per_100_clicks  orders over reach (clicks) times 100
    totals               orders, revenue, commission, reach, influencers, influencers with no orders, avg order value
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    people = [p for p in (record.get("influencers") or []) if isinstance(p, dict)]
    people.sort(key=lambda p: -_money(p.get("total_revenue")))
    record["influencers"] = people
    revenue = sum(_money(p.get("total_revenue")) for p in people)
    orders = int(sum(_money(p.get("total_orders")) for p in people))
    for i, p in enumerate(people, start=1):
        n, rev = _money(p.get("total_orders")), _money(p.get("total_revenue"))
        p.update(rank=i, share_of_revenue_pct=_pct(rev, revenue), avg_order_value=round(rev / n, 2) if n else None,
                 commission_pct=_pct(_money(p.get("total_commission")), rev),
                 orders_per_100_clicks=round(n * 100 / _money(p.get("reach")), 1) if _money(p.get("reach")) else None)
    record["totals"] = {
        "influencers": len(people), "influencers_with_no_orders": sum(not _money(p.get("total_orders")) for p in people),
        "orders": orders, "revenue": round(revenue, 2), "commission": round(sum(_money(p.get("total_commission")) for p in people), 2),
        "reach": int(sum(_money(p.get("reach")) for p in people)), "avg_order_value": round(revenue / orders, 2) if orders else None,
    }
    record["top_influencer"] = ({"name": people[0].get("influencer_name"), "revenue": people[0].get("total_revenue")}
                                if people and _money(people[0].get("total_revenue")) else None)
    return {"definitions": {"reach": "clicks on the influencer's referral link for this campaign, not people: the same person clicking "
                                     "twice counts twice, and views without a click are not counted"}}


# ---- trend of one campaign -------------------------------------------------------------------------

PARTNER_CAMPAIGN_TREND_FIELDS: list[Any] = [
    "campaign_id", "period_days", ("trend", ["date", "orders", "revenue", "commission", "average_order_value"]), "trend_summary",
]


def add_campaign_trend_figures(records: list[Any]) -> dict[str, Any]:
    """Totals over the window, the best day, and how the second half compares with the first.

    The backend's daily `average_click_count` is the campaign's lifetime clicks divided by the window, so it is the same on
    every day and says nothing about a day; it is left out."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    days = [d for d in (record.get("trend") or []) if isinstance(d, dict)]
    if not days:
        return {}
    orders = [int(_money(d.get("orders"))) for d in days]
    revenue = [_money(d.get("revenue")) for d in days]
    half = len(days) // 2
    first, second = sum(revenue[:half]), sum(revenue[half:])
    best = max(range(len(days)), key=revenue.__getitem__)
    record["trend_summary"] = {
        "days": len(days), "orders": sum(orders), "revenue": round(sum(revenue), 2),
        "commission": round(sum(_money(d.get("commission")) for d in days), 2),
        "avg_orders_per_day": round(sum(orders) / len(days), 2), "days_with_orders": sum(1 for o in orders if o),
        "best_day": {"date": days[best].get("date"), "revenue": revenue[best], "orders": orders[best]} if revenue[best] else None,
        "second_half_vs_first_half_pct": None if not half or not first else round((second - first) * 100 / first, 1),
    }
    return {}


# ---- analytics across campaigns --------------------------------------------------------------------

_ANALYTICS_DEFAULT_DAYS = 30
PARTNER_CAMPAIGN_ANALYTICS_FIELDS: list[Any] = [
    "period",
    ("summary", ["active_campaigns", "active_campaigns_change_pct", "total_participants", "campaign_orders", "campaign_orders_change_pct",
                 "campaign_revenue", "campaign_revenue_change_pct", "campaign_conversion_rate", "campaign_conversion_rate_change_pct",
                 "avg_order_value"]),
    ("performance", ["campaign_id", "name", "revenue"]),
    ("participation_trend", ["week_start", "orders"]),
    "participation_trend_summary",
    ("conversion_funnel", ["stage", "count", "pct"]),
    ("revenue_contribution", ["name", "revenue", "pct"]),
    "top_campaign",
]
CAMPAIGN_ANALYTICS_DEFINITIONS = {
    "total_participants": "total clicks on the campaigns' referral links over their whole life, not people and not limited to the period",
    "campaign_conversion_rate": "orders in the period over those lifetime clicks, so it moves with the period but the clicks do not",
    "campaign_revenue": "the order value attributed to the campaigns in the period; it is not net of cancelled orders",
    "change_pct": "against the period of the same length just before; 0.0 can mean no change or nothing before",
    "participation_trend": "orders per week (Monday to Sunday); the backend's `participants` is the same number and is left out",
}


def _period(date_from: Any, date_to: Any) -> dict[str, Any]:
    from datetime import timedelta
    end = _day(date_to) or om._today()
    start = _day(date_from) or end - timedelta(days=_ANALYTICS_DEFAULT_DAYS - 1)
    return {"date_from": start.isoformat(), "date_to": end.isoformat(), "days": (end - start).days + 1,
            "basis": "as asked" if (date_from or date_to) else f"last {_ANALYTICS_DEFAULT_DAYS} days, no dates were given"}


def add_campaign_analytics_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    """The period, the average order value, the weekly trend summary and the top campaign, in place."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    record["period"] = _period(date_from, date_to)
    summary = record.get("summary")
    if isinstance(summary, dict):
        orders = _money(summary.get("campaign_orders"))
        summary["avg_order_value"] = round(_money(summary.get("campaign_revenue")) / orders, 2) if orders else None
    weeks = [w for w in (record.get("participation_trend") or []) if isinstance(w, dict)]
    if weeks:
        counts = [int(_money(w.get("orders"))) for w in weeks]
        best = max(range(len(weeks)), key=counts.__getitem__)
        record["participation_trend_summary"] = {
            "weeks": len(weeks), "orders": sum(counts), "avg_per_week": round(sum(counts) / len(weeks), 1),
            "busiest_week": {"week_start": weeks[best].get("week_start"), "orders": counts[best]}, "weeks_with_no_orders": counts.count(0),
        }
    named = [c for c in (record.get("revenue_contribution") or []) if isinstance(c, dict) and c.get("campaign_id")]
    record["top_campaign"] = {"name": named[0].get("name"), "revenue": named[0].get("revenue"), "pct": named[0].get("pct")} if named else None
    return {"definitions": CAMPAIGN_ANALYTICS_DEFINITIONS}


# ---- orders and commission entries (the same attribution rows) -------------------------------------------

ATTRIBUTION_FLAG_FIELDS = ("commission_pct", "is_pending", "days_pending")
_ATTRIBUTION_COMMON = ["attribution_id", "order_id", "order_number", "order_status", "farmer_name", "campaign_id", "campaign_name",
                       "influencer_id", "influencer_name", "product_name", "order_value", "commission_amount", "commission_status_id",
                       "commission_status", "created_at"]
PARTNER_CAMPAIGN_ORDER_FIELDS: list[Any] = [*_ATTRIBUTION_COMMON, *ATTRIBUTION_FLAG_FIELDS]
PARTNER_COMMISSION_FIELDS: list[Any] = [*_ATTRIBUTION_COMMON, "payment_mode", *ATTRIBUTION_FLAG_FIELDS]


def add_attribution_flags(row: dict[str, Any], today) -> None:
    """commission_pct   commission as a share of the order value
    is_pending           the commission still waits for the partner's approval
    days_pending         days since the order, for pending commissions only"""
    placed = _day(row.get("created_at"))
    pending = str(row.get("commission_status_id")) == "CS001"
    row.update(commission_pct=_pct(_money(row.get("commission_amount")), _money(row.get("order_value"))), is_pending=pending,
               days_pending=(today - placed).days if pending and placed else None)


def _status_totals(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        label = COMMISSION_STATUS_LABEL.get(str(r.get("commission_status_id")), str(r.get("commission_status") or "Unknown"))
        g = out.setdefault(label, {"orders": 0, "commission": 0.0})
        g["orders"] += 1
        g["commission"] = round(g["commission"] + _money(r.get("commission_amount")), 2)
    return out


def add_attribution_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    for e in entries:
        add_attribution_flags(e, today)
    by = _status_totals(entries)
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "orders": len(entries), "order_value": round(sum(_money(e.get("order_value")) for e in entries), 2),
        "commission": round(sum(_money(e.get("commission_amount")) for e in entries), 2),
        "pending_commission": by.get("Pending", {}).get("commission", 0.0), "by_status": by,
    }}


def add_attribution_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_attribution_flags(record, om._today())
    return {}


# ---- influencers -----------------------------------------------------------------------------------

INFLUENCER_FLAG_FIELDS = ("days_since_last_joined", "orders", "revenue", "commission", "pending_commission", "last_order_on", "has_orders")
PARTNER_INFLUENCER_FIELDS: list[Any] = ["influencer_id", "name", "campaigns_joined", "last_joined_at", *INFLUENCER_FLAG_FIELDS]


def add_influencer_figures(rows: list[Any], orders: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Joined-date age on each influencer and, when the partner's orders were read, what each has sold.

    days_since_last_joined   days since the influencer last joined one of the campaigns
    orders, revenue, commission, pending_commission, last_order_on   over all the influencer's attributed orders
    has_orders               at least one attributed order"""
    today = om._today()
    people = [r for r in rows if isinstance(r, dict)]
    sold: dict[str, dict[str, Any]] = {}
    for o in orders or []:
        g = sold.setdefault(str(o.get("influencer_id")), {"orders": 0, "revenue": 0.0, "commission": 0.0, "pending": 0.0, "last": None})
        g["orders"] += 1
        g["revenue"] += _money(o.get("order_value"))
        g["commission"] += _money(o.get("commission_amount"))
        g["pending"] += _money(o.get("commission_amount")) if str(o.get("commission_status_id")) == "CS001" else 0.0
        day = _day(o.get("created_at"))
        if day and (g["last"] is None or day.isoformat() > g["last"]):
            g["last"] = day.isoformat()
    for p in people:
        joined, g = _day(p.get("last_joined_at")), sold.get(str(p.get("influencer_id")))
        p["days_since_last_joined"] = (today - joined).days if joined else None
        if orders is None:
            p.update(orders=None, revenue=None, commission=None, pending_commission=None, last_order_on=None, has_orders=None)
        else:
            p.update(orders=g["orders"] if g else 0, revenue=round(g["revenue"], 2) if g else 0.0, commission=round(g["commission"], 2) if g else 0.0,
                     pending_commission=round(g["pending"], 2) if g else 0.0, last_order_on=g["last"] if g else None, has_orders=bool(g))
    return {"page_totals": {
        "influencers": len(people), "with_orders": sum(bool(p.get("has_orders")) for p in people) if orders is not None else None,
        "without_orders": sum(p.get("has_orders") is False for p in people) if orders is not None else None,
    }}


# ---- commission tiers ------------------------------------------------------------------------------

PARTNER_COMMISSION_TIER_FIELDS: list[Any] = ["level", "name", "revenue_min", "revenue_max", "commission_rate", "is_active", "range_text", "is_top_tier"]
PARTNER_INFLUENCER_TIER_FIELDS: list[Any] = [
    "influencer_id", "level", "name", "revenue_min", "revenue_max", "commission_rate", "effective_from", "days_on_tier",
    "range_text", "is_top_tier", "attributed_revenue", "next_tier", "revenue_to_next_tier",
]


def _range_text(tier: dict[str, Any]) -> str:
    low, high = _money(tier.get("revenue_min")), tier.get("revenue_max")
    return f"{low:,.0f} and above" if high in (None, "") else f"{low:,.0f} to {_money(high):,.0f}"


def add_tier_list_figures(rows: list[Any]) -> dict[str, Any]:
    """range_text   the revenue range in words; is_top_tier   there is no upper limit."""
    tiers = sorted((r for r in rows if isinstance(r, dict)), key=lambda t: int(_money(t.get("level"))))
    rows[:] = tiers
    for t in tiers:
        t["range_text"], t["is_top_tier"] = _range_text(t), t.get("revenue_max") in (None, "")
    return {"page_totals": {"tiers": len(tiers), "active": sum(bool(t.get("is_active")) for t in tiers)}}


def add_influencer_tier_figures(records: list[Any], tiers: list[dict[str, Any]] | None = None, revenue: float | None = None) -> dict[str, Any]:
    """The influencer's tier with its range in words and the days on it, and (when the partner's tiers and the influencer's
    attributed revenue were read) what is needed to reach the next tier.

    attributed_revenue    order value attributed to the influencer across the partner's campaigns
    next_tier, revenue_to_next_tier   the next level up and how much more attributed revenue it needs (empty on the top tier)"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    since = _day(record.get("effective_from"))
    record.update(days_on_tier=(om._today() - since).days if since else None, range_text=_range_text(record),
                  is_top_tier=record.get("revenue_max") in (None, ""), attributed_revenue=None, next_tier=None, revenue_to_next_tier=None)
    if tiers is not None and revenue is not None:
        level = int(_money(record.get("level")))
        above = sorted((t for t in tiers if t.get("is_active") and int(_money(t.get("level"))) > level), key=lambda t: int(_money(t.get("level"))))
        record["attributed_revenue"] = round(revenue, 2)
        if above:
            record["next_tier"] = above[0].get("name")
            record["revenue_to_next_tier"] = round(max(_money(above[0].get("revenue_min")) - revenue, 0), 2)
    return {}


# ---- payout requests -------------------------------------------------------------------------------

PAYOUT_FLAG_FIELDS = ("status_label", "is_open", "days_waiting", "days_to_review", "days_to_settle")
PARTNER_PAYOUT_FIELDS: list[Any] = [
    "payout_request_id", "influencer_id", "influencer_name", "campaign_name", "requested_amount", "available_balance_at_request",
    "receivable_amount", "status_id", "requested_at", "reviewed_at", "review_remarks", "settlement_reference", "settled_at",
    *PAYOUT_FLAG_FIELDS,
]


def add_payout_flags(row: dict[str, Any], today) -> None:
    """status_label       Pending, Approved, Rejected or Settled
    is_open               Pending or Approved: not yet paid and not rejected
    days_waiting          days since the request, for open requests
    days_to_review        request to review;  days_to_settle   request to settlement"""
    status = str(row.get("status_id") or "")
    asked, reviewed, settled = _day(row.get("requested_at")), _day(row.get("reviewed_at")), _day(row.get("settled_at"))
    is_open = status in ("PENDING", "APPROVED")
    row.update(
        status_label=PAYOUT_STATUS_LABEL.get(status, status or "Unknown"), is_open=is_open,
        days_waiting=(today - asked).days if is_open and asked else None,
        days_to_review=(reviewed - asked).days if asked and reviewed else None,
        days_to_settle=(settled - asked).days if asked and settled else None,
    )


def _payout_groups(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = out.setdefault(str(r.get("status_label")), {"requests": 0, "amount": 0.0})
        g["requests"] += 1
        g["amount"] = round(g["amount"] + _money(r.get("requested_amount")), 2)
    return out


def add_payout_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    payouts = [r for r in rows if isinstance(r, dict)]
    for p in payouts:
        add_payout_flags(p, today)
    opened = [p for p in payouts if p["is_open"]]
    return {"page_totals": {
        "scope": "only the requests on this page, not every match; use rows_total for the full count",
        "requests": len(payouts), "requested_amount": round(sum(_money(p.get("requested_amount")) for p in payouts), 2),
        "open_requests": len(opened), "open_amount": round(sum(_money(p.get("requested_amount")) for p in opened), 2),
        "by_status": _payout_groups(payouts),
    }}


def complete_payout_summary(summary: dict[str, Any], payouts: list[dict[str, Any]]) -> None:
    """Add what the backend summary leaves out, from the requests themselves.

    rejected_requests         total less pending, approved and settled
    open_requests, open_amount   pending and approved: waiting to be paid
    pending_amount, approved_amount   requested amount in each
    oldest_open_days          how long the oldest open request has waited
    avg_settled_amount        settled amount over settled requests
    avg_days_to_settle        request to settlement, settled requests only"""
    today = om._today()
    rows = []
    for p in payouts:
        probe = dict(p)
        add_payout_flags(probe, today)
        rows.append(probe)
    count = lambda k: int(_money(summary.get(k)))
    by = _payout_groups(rows)
    opened = [r for r in rows if r["is_open"]]
    settle = [r["days_to_settle"] for r in rows if r["days_to_settle"] is not None]
    settled = count("settled_requests")
    summary.update(
        rejected_requests=max(count("total_payout_requests") - count("pending_requests") - count("approved_requests") - settled, 0),
        open_requests=len(opened), open_amount=round(sum(_money(r.get("requested_amount")) for r in opened), 2),
        pending_amount=by.get("Pending", {}).get("amount", 0.0), approved_amount=by.get("Approved", {}).get("amount", 0.0),
        oldest_open_days=max((r["days_waiting"] for r in opened if r["days_waiting"] is not None), default=None),
        avg_settled_amount=round(_money(summary.get("total_amount_settled")) / settled, 2) if settled else None,
        avg_days_to_settle=round(sum(settle) / len(settle), 1) if settle else None,
    )


def complete_commission_summary(summary: dict[str, Any], payout: dict[str, Any] | None) -> None:
    """The backend's `paid_commission` is the commission APPROVED and credited to wallets, not money sent. Add the rest.

    rejected_commission      total less approved less pending (the total includes rejected entries)
    pending_pct, approved_pct, rejected_pct   shares of the total
    settled_amount           what the partner has actually paid out (from the payout summary)
    credited_not_paid_out    approved commission less settled payouts: credit still sitting in influencer wallets, an estimate
                             (the backend has no wallet balance total)"""
    total, pending, approved = (_money(summary.get(k)) for k in ("total_commission", "pending_commission", "paid_commission"))
    rejected = round(max(total - pending - approved, 0), 2)
    summary.update(approved_commission=round(approved, 2), rejected_commission=rejected, pending_pct=_pct(pending, total),
                   approved_pct=_pct(approved, total), rejected_pct=_pct(rejected, total))
    if payout is not None:
        settled = _money(payout.get("total_amount_settled"))
        summary.update(settled_amount=round(settled, 2), credited_not_paid_out=round(max(approved - settled, 0), 2),
                       open_payout_requests=int(_money(payout.get("pending_requests")) + _money(payout.get("approved_requests"))))


# ---- the wallet ledger -----------------------------------------------------------------------------

LEDGER_FLAG_FIELDS = ("influencer_name", "type_label", "direction")
PARTNER_LEDGER_FIELDS: list[Any] = ["transaction_date", "influencer_id", "amount", "closing_balance", "remarks", "reference_type", "payment_type",
                                    "order_id", *LEDGER_FLAG_FIELDS]


def add_ledger_figures(rows: list[Any], names: dict[str, str] | None = None) -> dict[str, Any]:
    """The ledger has ids and codes only. Name the influencer, say what the entry is, and total the page.

    influencer_name   from the partner's influencer list
    type_label        Commission earned (WTT001) or Payout (WTT002)
    direction         credit (earned) or debit (payout)"""
    names = names or {}
    entries = [r for r in rows if isinstance(r, dict)]
    earned = paid = 0.0
    for e in entries:
        kind = str(e.get("transaction_type_id") or "")
        e["type_label"] = LEDGER_TYPE_LABEL.get(kind, str(e.get("reference_type") or kind or "Unknown"))
        e["direction"] = "credit" if kind == "WTT001" else "debit" if kind == "WTT002" else None
        e["influencer_name"] = names.get(str(e.get("influencer_id")))
        earned += _money(e.get("amount")) if kind == "WTT001" else 0.0
        paid += _money(e.get("amount")) if kind == "WTT002" else 0.0
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "earned": round(earned, 2), "paid_out": round(paid, 2), "net": round(earned - paid, 2),
        "by_type": _count_by(entries, "type_label"),
    }}
