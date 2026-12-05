"""Worked-out figures for the partner dashboard tool (PRT001): partner_service /partners/dashboard-overview.

The backend sends one nested payload made for a screen (stat cards, revenue for four presets, a sales trend, stock health
and pending indents). This flattens it to named figures and adds what the screen leaves to the reader: network total, best
and worst day of the trend, average order value, healthy and at-risk stock shares and how long the indents have waited.
Indent ids are dropped. Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day

_REVENUE = ("day", "week", "month", "year")


def _records(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _num(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _share(part: float, whole: float) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def add_dashboard_figures(records: list[Any]) -> dict[str, Any]:
    today = om._today()
    for r in _records(records):
        cards = _dict(r.get("stat_cards"))
        network = {}
        for key in ("dealers", "sub_dealers", "retailers"):
            network[key] = _dict(cards.get(key)).get("value")
            network[f"{key}_change_pct"] = _dict(cards.get(key)).get("change_pct")
        network["total"] = sum(_num(network[k]) for k in ("dealers", "sub_dealers", "retailers")) if cards else None
        r["network"] = network
        revenue = _dict(r.get("revenue"))
        r["revenue_by_period"] = {k: {"value": _dict(revenue.get(k)).get("value"), "change_pct": _dict(revenue.get(k)).get("change_pct"),
                                      "compared_with": _dict(revenue.get(k)).get("label")} for k in _REVENUE if k in revenue}
        trend = _records(r.get("sales_order_trend"))
        sales = sum(_num(t.get("sales_value")) for t in trend)
        orders = sum(_num(t.get("order_volume")) for t in trend)
        best = max(trend, key=lambda t: _num(t.get("sales_value")), default=None)
        r["trend"] = [{"bucket": t.get("bucket"), "sales_value": t.get("sales_value"), "order_volume": t.get("order_volume"), "growth_rate": t.get("growth_rate")}
                      for t in trend]
        r["trend_totals"] = {"sales_value": round(sales, 2), "orders": int(orders), "avg_order_value": round(sales / orders, 2) if orders else None,
                             "buckets": len(trend), "empty_buckets": sum(1 for t in trend if not _num(t.get("order_volume"))),
                             "best_bucket": {"bucket": best.get("bucket"), "sales_value": best.get("sales_value")} if best and _num(best.get("sales_value")) else None}
        meta = _dict(r.get("trend_meta"))
        r["window"] = {"from_date": meta.get("from_date"), "to_date": meta.get("to_date"), "group_by": meta.get("group_by"),
                       "group_by_options": meta.get("group_by_options")}
        health = _dict(_dict(r.get("stock_health")).get("buckets"))
        skus = _dict(r.get("stock_health")).get("total_skus")
        r["stock"] = {"total_skus": skus, "healthy": health.get("healthy"), "low_stock": health.get("low_stock"), "out_of_stock": health.get("out_of_stock"),
                      "healthy_pct": _share(_num(health.get("healthy")), _num(skus)),
                      "at_risk_pct": _share(_num(health.get("low_stock")) + _num(health.get("out_of_stock")), _num(skus))}
        pending = _dict(r.get("pending_indents"))
        items = _records(pending.get("items"))
        waits = [(today - d).days for d in (_day(i.get("requested_date")) for i in items) if d]
        r["pending_indents_summary"] = {"total_pending": pending.get("total"), "shown": len(items),
                                        "value_shown": round(sum(_num(i.get("estimated_value")) for i in items), 2),
                                        "oldest_shown_days": max(waits) if waits else None}
        r["pending_indents_list"] = [{"request_id": i.get("request_id"), "dealer": i.get("business_name"), "requested_date": i.get("requested_date"),
                                      "products": i.get("product_count"), "estimated_value": i.get("estimated_value"),
                                      "days_waiting": (today - d).days if (d := _day(i.get("requested_date"))) else None} for i in items]
    return {}


PARTNER_DASHBOARD_FIELDS: list[Any] = ["network", "revenue_by_period", "trend", "trend_totals", "window", "stock", "pending_indents_summary",
                                       "pending_indents_list"]
