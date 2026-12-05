"""What the Super Admin analytics tools return, and the figures worked out for them (module `analytics`).

The five analytics routes (/admin/analytics/orders, invoices, inventory, campaigns, rewards) wrap the same services the partner
portal uses, so the section field lists and the arithmetic come from the partner helpers (imported, never copied). On top of that,
with no partner_id the platform routes add a `partner_breakdown` table (one row per active partner); this file keeps its figures,
adds shares, ranks and totals, and drops what must not reach the model:

  * the reward and inventory reports carry `stale_partners[].error`, the raw error text of a failed snapshot run (it can name a
    database host or user). It is reduced to a yes/no flag `last_run_failed`;
  * `/admin/stats` sends `db_status`, which the backend hard-codes to "HEALTHY", so it is dropped.

Rows describe organisations (partners, dealers), never people. Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.campaigns import metrics as cm
from tools.partner.invoices import metrics as im
from tools.partner.orders import metrics as om
from tools.partner.inventory import metrics as sm
from tools.partner.orders.metrics import _money, _pct

BREAKDOWN_CAP_NOTE = "the backend lists at most 500 active partners in the breakdown, so a platform with more is cut"

# ---- shared pieces -----------------------------------------------------------------------------------

_PARTNER = ["partner_id", "partner_name", "partner_code"]


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _rank(rows: list[dict[str, Any]]) -> None:
    for i, r in enumerate(rows, start=1):
        r["rank"] = i


def _record(records: list[Any]) -> dict[str, Any] | None:
    return next((r for r in records if isinstance(r, dict)), None)


def _definitions(partner_defs: dict[str, str], own: dict[str, str]) -> dict[str, Any]:
    merged = {k: v for k, v in partner_defs.items() if k not in own}
    merged.update(own)
    return {"definitions": merged}


def _top(rows: list[dict[str, Any]], key: str, total: float) -> dict[str, Any] | None:
    best = max(rows, key=lambda r: _money(r.get(key)), default=None)
    if best is None or not _money(best.get(key)):
        return None
    return {"partner_name": best.get("partner_name"), key: _money(best.get(key)), "share_pct": _pct(_money(best.get(key)), total)}


def _stale(record: dict[str, Any], names: dict[str, str]) -> None:
    """stale_partners rewritten: the partner's name when the breakdown has it, and a flag instead of the error text."""
    stale = []
    for s in _rows(record.get("stale_partners")):
        pid = str(s.get("partner_id")) if s.get("partner_id") is not None else None
        stale.append({"partner_id": pid, "partner_name": names.get(pid or ""), "last_success": s.get("last_success"),
                      "never_captured": not s.get("last_success"), "last_run_failed": bool(s.get("error"))})
    if "stale_partners" in record:
        record["stale_partners"] = stale
        record["stale_partner_count"] = len(stale)


def _names(rows: list[dict[str, Any]]) -> dict[str, str]:
    return {str(r["partner_id"]): r.get("partner_name") for r in rows if r.get("partner_id") is not None}


# ---- orders ------------------------------------------------------------------------------------------

_ORDER_ROW = [*_PARTNER, "total_orders", "completed_orders", "pending_orders", "cancelled_orders", "order_conversion_rate",
              "cancel_rate_pct", "orders_share_pct", "rank"]
ORDER_ANALYTICS_FIELDS: list[Any] = [*om.PARTNER_ORDER_ANALYTICS_FIELDS, ("partner_breakdown", _ORDER_ROW), "partner_breakdown_totals"]

_ORDER_DEFS = {
    "scope": "all orders on the platform in the period (or one partner's whole network when partner_id is given)",
    "partner_breakdown": "one row per active partner, most orders first: its own network's orders. Only when no partner_id is given",
    "order_conversion_rate": "completed orders as a share of all orders in the period. It is NOT indents turned into orders",
}


def add_platform_order_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    """The partner order figures (period, averages, week summary, product shares) plus the breakdown's shares, ranks and totals."""
    record = _record(records)
    if record is None:
        return {}
    note = om.add_analytics_figures(records, date_from, date_to)
    rows = _rows(record.get("partner_breakdown"))
    total = sum(_money(r.get("total_orders")) for r in rows)
    for r in rows:
        r["orders_share_pct"] = _pct(_money(r.get("total_orders")), total)
        r["cancel_rate_pct"] = _pct(_money(r.get("cancelled_orders")), _money(r.get("total_orders")))
    _rank(rows)
    if "partner_breakdown" in record:
        summary = record.get("summary") if isinstance(record.get("summary"), dict) else {}
        record["partner_breakdown_totals"] = {
            "partners": len(rows), "partners_with_orders": sum(1 for r in rows if _money(r.get("total_orders"))),
            "partners_with_no_orders": sum(1 for r in rows if not _money(r.get("total_orders"))),
            "orders": int(total), "completed": int(sum(_money(r.get("completed_orders")) for r in rows)),
            "pending": int(sum(_money(r.get("pending_orders")) for r in rows)),
            "cancelled": int(sum(_money(r.get("cancelled_orders")) for r in rows)),
            "top_partner": _top(rows, "total_orders", total),
            "platform_orders_not_in_breakdown": int(_money(summary.get("total_orders")) - total) if summary else None,
            "cap": BREAKDOWN_CAP_NOTE,
        }
    return _definitions(note.get("definitions", {}), _ORDER_DEFS)


# ---- invoices ----------------------------------------------------------------------------------------

_INVOICE_ROW = [*_PARTNER, "total_invoiced_value", "paid_amount", "pending_amount", "overdue_amount", "credited_amount",
                "collection_rate", "outstanding_amount", "outstanding_share_pct", "overdue_pct_of_outstanding", "rank"]
INVOICE_ANALYTICS_FIELDS: list[Any] = [
    ("summary", [*f[1], "overdue_pct_of_outstanding"]) if not isinstance(f, str) and f[0] == "summary" else f
    for f in im.PARTNER_INVOICE_ANALYTICS_FIELDS if (f if isinstance(f, str) else f[0]) != "receivables_vs_payables"]
INVOICE_ANALYTICS_FIELDS += [("partner_breakdown", _INVOICE_ROW), "partner_breakdown_totals"]

_INVOICE_DEFS = {
    "scope": "all invoices on the platform (or one partner's whole network when partner_id is given); dealer_outstanding are dealers, "
             "sub-dealers and retailers by name",
    "partner_breakdown": "one row per active partner, most invoiced first, plus an 'Others / Non-partner' row (no partner_id) "
                         "for invoices no active partner accounts for. Only when no partner_id is given",
    "dealer_outstanding": "the top dealers by unpaid balance as of today; top_dealers_limit sets how many (the totals cover only those listed)",
}


def add_platform_invoice_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    note = im.add_invoice_analytics_figures(records, date_from, date_to)
    rows = _rows(record.get("partner_breakdown"))
    for r in rows:
        r["outstanding_amount"] = round(_money(r.get("pending_amount")) + _money(r.get("overdue_amount")), 2)
    out_total = sum(r["outstanding_amount"] for r in rows)
    for r in rows:
        r["outstanding_share_pct"] = _pct(r["outstanding_amount"], out_total)
        r["overdue_pct_of_outstanding"] = _pct(_money(r.get("overdue_amount")), r["outstanding_amount"])
    _rank(rows)
    if "partner_breakdown" in record:
        named = [r for r in rows if r.get("partner_id") is not None]
        billed = sum(_money(r.get("total_invoiced_value")) for r in rows)
        paid = sum(_money(r.get("paid_amount")) for r in rows)
        record["partner_breakdown_totals"] = {
            "partners": len(named), "invoiced_value": round(billed, 2), "paid_amount": round(paid, 2),
            "pending_amount": round(sum(_money(r.get("pending_amount")) for r in rows), 2),
            "overdue_amount": round(sum(_money(r.get("overdue_amount")) for r in rows), 2),
            "credited_amount": round(sum(_money(r.get("credited_amount")) for r in rows), 2),
            "outstanding_amount": round(out_total, 2), "collection_rate": _pct(paid, billed),
            "partners_with_overdue": sum(1 for r in named if _money(r.get("overdue_amount")) > 0),
            "top_outstanding_partner": _top(named, "outstanding_amount", out_total),
            "non_partner_outstanding": next((r["outstanding_amount"] for r in rows if r.get("partner_id") is None), 0.0),
            "cap": BREAKDOWN_CAP_NOTE,
        }
    summary = record.get("summary")
    if isinstance(summary, dict):
        summary["overdue_pct_of_outstanding"] = _pct(_money(summary.get("overdue_amount")), _money(summary.get("outstanding_amount")))
    return _definitions(note.get("definitions", {}), _INVOICE_DEFS)


# ---- inventory ---------------------------------------------------------------------------------------

_STOCK_ROW = [*_PARTNER, "total_inventory_value", "total_skus", "low_stock_items", "out_of_stock_items", "is_isolated",
              "value_share_pct", "low_or_out_pct_of_skus", "rank"]
INVENTORY_ANALYTICS_FIELDS: list[Any] = [*sm.INVENTORY_ANALYTICS_FIELDS, "data_as_of", "stale_partner_count",
                                         ("stale_partners", ["partner_id", "partner_name", "last_success", "never_captured",
                                                             "last_run_failed"]),
                                         ("partner_breakdown", _STOCK_ROW), "partner_breakdown_totals"]
_INVENTORY_DEFS = {
    "scope": "stock in every active warehouse on the platform (or one partner's whole network when partner_id is given)",
    "partner_breakdown": "one row per active partner, most stock value first, plus an 'Others / Non-partner' row (no partner_id) "
                         "for stock no active partner owns. Only when no partner_id is given. is_isolated means the partner's own "
                         "database holds its stock and the figures come from saved snapshots",
    "stale_partners": "partners whose snapshot figures may be out of date: never captured, last run failed, or older than the limit",
}


def add_platform_inventory_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    note = sm.add_inventory_analytics_figures(records, date_from, date_to)
    rows = _rows(record.get("partner_breakdown"))
    total = sum(_money(r.get("total_inventory_value")) for r in rows)
    for r in rows:
        r["value_share_pct"] = _pct(_money(r.get("total_inventory_value")), total)
        r["low_or_out_pct_of_skus"] = _pct(_money(r.get("low_stock_items")) + _money(r.get("out_of_stock_items")), _money(r.get("total_skus")))
    _rank(rows)
    _stale(record, _names(rows))
    if "partner_breakdown" in record:
        named = [r for r in rows if r.get("partner_id") is not None]
        record["partner_breakdown_totals"] = {
            "partners": len(named), "inventory_value": round(total, 2),
            "low_stock_items": int(sum(_money(r.get("low_stock_items")) for r in rows)),
            "out_of_stock_items": int(sum(_money(r.get("out_of_stock_items")) for r in rows)),
            "partners_with_no_stock": sum(1 for r in named if not _money(r.get("total_inventory_value"))),
            "top_partner": _top(named, "total_inventory_value", total),
            "non_partner_value": next((_money(r.get("total_inventory_value")) for r in rows if r.get("partner_id") is None), 0.0),
            "cap": BREAKDOWN_CAP_NOTE,
        }
    return _definitions(note.get("definitions", {}), _INVENTORY_DEFS)


# ---- campaigns ---------------------------------------------------------------------------------------

_CAMPAIGN_ROW = [*_PARTNER, "active_campaigns", "campaign_orders", "campaign_revenue", "campaign_conversion_rate",
                 "avg_order_value", "revenue_share_pct", "rank"]
CAMPAIGN_ANALYTICS_FIELDS: list[Any] = [*cm.PARTNER_CAMPAIGN_ANALYTICS_FIELDS, ("partner_breakdown", _CAMPAIGN_ROW),
                                        "partner_breakdown_totals"]
_CAMPAIGN_DEFS = {
    "scope": "campaigns of every partner (or one partner's when partner_id is given); campaign names, not people",
    "partner_breakdown": "one row per active partner, most campaign revenue first. Only when no partner_id is given",
}


def add_platform_campaign_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    note = cm.add_campaign_analytics_figures(records, date_from, date_to)
    rows = _rows(record.get("partner_breakdown"))
    revenue = sum(_money(r.get("campaign_revenue")) for r in rows)
    for r in rows:
        orders = _money(r.get("campaign_orders"))
        r["avg_order_value"] = round(_money(r.get("campaign_revenue")) / orders, 2) if orders else None
        r["revenue_share_pct"] = _pct(_money(r.get("campaign_revenue")), revenue)
    _rank(rows)
    if "partner_breakdown" in record:
        record["partner_breakdown_totals"] = {
            "partners": len(rows), "partners_with_campaign_orders": sum(1 for r in rows if _money(r.get("campaign_orders"))),
            "active_campaigns": int(sum(_money(r.get("active_campaigns")) for r in rows)),
            "campaign_orders": int(sum(_money(r.get("campaign_orders")) for r in rows)), "campaign_revenue": round(revenue, 2),
            "top_partner": _top(rows, "campaign_revenue", revenue), "cap": BREAKDOWN_CAP_NOTE,
        }
    return _definitions(note.get("definitions", {}), _CAMPAIGN_DEFS)


# ---- rewards -----------------------------------------------------------------------------------------

_REWARD_ROW = [*_PARTNER, "total_points_issued", "total_points_redeemed", "net_points_outstanding", "redemption_rate",
               "active_members", "issued_share_pct", "rank"]
REWARD_ANALYTICS_FIELDS: list[Any] = [
    "period", "has_data",
    ("summary", ["total_points_issued", "total_points_issued_change_pct", "total_points_redeemed", "total_points_redeemed_change_pct",
                 "active_members", "active_members_change_pct", "redemption_rate", "redemption_rate_change", "points_expiring_soon",
                 "points_expiring_soon_days", "net_points_outstanding", "avg_points_per_member"]),
    ("points_trend", ["label", "date_from", "date_to", "issued", "redeemed"]), "points_trend_summary",
    ("top_redeemed_rewards", ["rank", "label", "redemptions", "points", "redemptions_share_pct"]), "top_redeemed_rewards_totals",
    ("tier_distribution", ["total", ("tiers", ["label", "members", "pct"])]),
    ("program_performance", ["program_name", "issued", "redeemed", "redemption_rate"]),
    "data_as_of", "stale_partner_count",
    ("stale_partners", ["partner_id", "partner_name", "last_success", "never_captured", "last_run_failed"]),
    ("partner_breakdown", _REWARD_ROW), "partner_breakdown_totals",
]
_REWARD_DEFS = {
    "scope": "loyalty data exists only for partners with their own database, read from saved snapshots, so partners without one count as zero",
    "redemption_rate": "points redeemed as a share of points issued in the period",
    "net_points_outstanding": "points issued minus points redeemed in the period (not the live balance, and expiry is not counted)",
    "active_members": "members as of the end of the period, worked back from today's count",
    "change_pct": "against the period of the same length just before; 0.0 can mean no change or nothing before",
    "partner_breakdown": "one row per partner with a loyalty database, most points issued first. Only when no partner_id is given",
}


def add_platform_reward_figures(records: list[Any], date_from: Any = None, date_to: Any = None) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    period = record.get("period") if isinstance(record.get("period"), dict) else None
    if period and period.get("date_from") and period.get("date_to"):
        start, end = om._day(period["date_from"]), om._day(period["date_to"])
        if start and end:
            period["days"] = (end - start).days + 1
    summary = record.get("summary") if isinstance(record.get("summary"), dict) else None
    if summary is not None:
        issued, redeemed = _money(summary.get("total_points_issued")), _money(summary.get("total_points_redeemed"))
        members = _money(summary.get("active_members"))
        summary["net_points_outstanding"] = int(issued - redeemed)
        summary["avg_points_per_member"] = round(issued / members, 1) if members else None
        record["has_data"] = bool(issued or redeemed or members)
    weeks = _rows(record.get("points_trend"))
    if weeks:
        issued_l = [_money(w.get("issued")) for w in weeks]
        redeemed_l = [_money(w.get("redeemed")) for w in weeks]
        best = max(range(len(weeks)), key=issued_l.__getitem__)
        record["points_trend_summary"] = {
            "buckets": len(weeks), "issued": int(sum(issued_l)), "redeemed": int(sum(redeemed_l)),
            "busiest_issue_bucket": {"label": weeks[best].get("label"), "issued": int(issued_l[best])},
            "buckets_with_no_activity": sum(1 for i, r in zip(issued_l, redeemed_l) if not i and not r),
        }
    rewards = _rows(record.get("top_redeemed_rewards"))
    listed = sum(_money(r.get("redemptions")) for r in rewards)
    for r in rewards:
        r["redemptions_share_pct"] = _pct(_money(r.get("redemptions")), listed)
    _rank(rewards)
    record["top_redeemed_rewards_totals"] = {"rewards": len(rewards), "redemptions": int(listed),
                                             "points": int(sum(_money(r.get("points")) for r in rewards))}
    for p in _rows(record.get("program_performance")):
        p["redemption_rate"] = _pct(_money(p.get("redeemed")), _money(p.get("issued")))
    rows = _rows(record.get("partner_breakdown"))
    issued_total = sum(_money(r.get("total_points_issued")) for r in rows)
    for r in rows:
        r["net_points_outstanding"] = int(_money(r.get("total_points_issued")) - _money(r.get("total_points_redeemed")))
        r["issued_share_pct"] = _pct(_money(r.get("total_points_issued")), issued_total)
    _rank(rows)
    _stale(record, _names(rows))
    if "partner_breakdown" in record:
        record["partner_breakdown_totals"] = {
            "partners": len(rows), "points_issued": int(issued_total),
            "points_redeemed": int(sum(_money(r.get("total_points_redeemed")) for r in rows)),
            "active_members": int(sum(_money(r.get("active_members")) for r in rows)),
            "top_partner": _top(rows, "total_points_issued", issued_total),
        }
    return {"definitions": _REWARD_DEFS}


# ---- headline platform counts ------------------------------------------------------------------------

SYSTEM_STATS_FIELDS: list[Any] = ["total_users", "active_users", "inactive_users", "active_users_pct", "admin_count",
                                  "super_admin_count", "other_users"]
_STATS_DEFS = {
    "total_users": "every account row in the user table, of every portal (farmers, dealers, partners, staff, admins), "
                   "possibly including accounts marked deleted",
    "active_users": "accounts whose is_active flag is on. It is NOT who is online now; for that use admin_get_active_users_summary",
    "admin_count": "accounts with the role Admin only (Platform Admin and partner admins are not counted)",
    "other_users": "total minus admins and super admins",
}


def add_system_stats_figures(records: list[Any]) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    total, active = _money(record.get("total_users")), _money(record.get("active_users"))
    record["inactive_users"] = int(total - active)
    record["active_users_pct"] = _pct(active, total)
    record["other_users"] = int(total - _money(record.get("admin_count")) - _money(record.get("super_admin_count")))
    return {"definitions": _STATS_DEFS}


# ---- the partner scorecard (join of the four breakdowns) ---------------------------------------------

SCORE_SORTS = {
    "orders": "orders", "invoiced": "invoiced_value", "outstanding": "outstanding_amount", "overdue": "overdue_amount",
    "stock_value": "stock_value", "campaign_revenue": "campaign_revenue",
}


def build_scorecard(orders: list[dict[str, Any]] | None, invoices: list[dict[str, Any]] | None,
                    stock: list[dict[str, Any]] | None, campaigns: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """One row per partner from the four breakdown tables. A table that could not be read is None and leaves its figures None."""
    table: dict[str, dict[str, Any]] = {}

    def row_for(src: dict[str, Any]) -> dict[str, Any]:
        key = str(src.get("partner_id")) if src.get("partner_id") is not None else f"name:{src.get('partner_name')}"
        return table.setdefault(key, {"partner_id": src.get("partner_id"), "partner_name": src.get("partner_name"),
                                      "partner_code": src.get("partner_code"), "is_partner": src.get("partner_id") is not None})

    for r in _rows(orders):
        row_for(r).update(orders=int(_money(r.get("total_orders"))), completed_orders=int(_money(r.get("completed_orders"))),
                          cancelled_orders=int(_money(r.get("cancelled_orders"))))
    for r in _rows(invoices):
        out = round(_money(r.get("pending_amount")) + _money(r.get("overdue_amount")), 2)
        row_for(r).update(invoiced_value=_money(r.get("total_invoiced_value")), paid_amount=_money(r.get("paid_amount")),
                          outstanding_amount=out, overdue_amount=_money(r.get("overdue_amount")),
                          collection_rate=r.get("collection_rate"))
    for r in _rows(stock):
        row_for(r).update(stock_value=_money(r.get("total_inventory_value")), low_stock_items=int(_money(r.get("low_stock_items"))),
                          out_of_stock_items=int(_money(r.get("out_of_stock_items"))))
    for r in _rows(campaigns):
        row_for(r).update(campaign_orders=int(_money(r.get("campaign_orders"))), campaign_revenue=_money(r.get("campaign_revenue")))
    wanted = ("orders", "completed_orders", "cancelled_orders", "invoiced_value", "paid_amount", "outstanding_amount", "overdue_amount",
              "collection_rate", "stock_value", "low_stock_items", "out_of_stock_items", "campaign_orders", "campaign_revenue")
    out_rows = []
    for row in table.values():
        for key in wanted:
            row.setdefault(key, None)
        invoiced = _money(row.get("invoiced_value"))
        row["overdue_pct_of_invoiced"] = _pct(_money(row.get("overdue_amount")), invoiced) if row["invoiced_value"] is not None else None
        row["cancel_rate_pct"] = _pct(_money(row.get("cancelled_orders")), _money(row.get("orders"))) if row["orders"] else None
        out_rows.append(row)
    return out_rows


def score_totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    named = [r for r in rows if r.get("is_partner")]

    def total(key: str):
        vals = [_money(r.get(key)) for r in rows if r.get(key) is not None]
        return round(sum(vals), 2) if vals else None

    return {
        "partners": len(named), "orders": total("orders"), "invoiced_value": total("invoiced_value"), "outstanding_amount": total("outstanding_amount"),
        "overdue_amount": total("overdue_amount"), "stock_value": total("stock_value"), "campaign_revenue": total("campaign_revenue"),
        "partners_with_overdue": sum(1 for r in named if _money(r.get("overdue_amount")) > 0),
        "partners_with_no_orders": sum(1 for r in named if r.get("orders") == 0),
        "partners_with_out_of_stock": sum(1 for r in named if _money(r.get("out_of_stock_items")) > 0),
    }
