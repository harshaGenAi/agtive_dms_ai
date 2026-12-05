"""Worked-out figures for the dealer dashboard tools (DLR001): dealer_service /dealers/{id}/dashboard-overview and /performance.

What the backend calls "sales" on both routes is what the dealer BOUGHT: the SQL sums order_master.net_amount where the dealer is
the buyer (dealer_id = the dealer), so it is the dealer's purchases from its partner, cancelled orders included. What the dealer
sold to its sub-dealers, retailers and farmers is not on the dashboard at all; get_my_order_totals has it. The figures are named
for what they are (bought_value, bought_orders) and the note says what the backend calls them.

The dashboard payload is made for a screen. This flattens it, adds the previous period's value (from the change percent), the best
and worst bucket of the trend, the stock shares, the receivables split into not due, late and very late, and how long the pending
indents have waited. Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day

GROUP_BY = {7: "day", 30: "week", 90: "week", 365: "month"}
_LATE = ("31-60", "61-90", "90+")
_VERY_LATE = ("61-90", "90+")

DEALER_DASHBOARD_FIELDS: list[Any] = ["window", "kpis", "avg_order_value", "trend", "trend_totals", "stock", "receivables",
                                      "pending_indents_summary", "pending_indents_list"]
DEALER_PERFORMANCE_FIELDS: list[Any] = ["lifetime", "chart", "chart_totals", "product_trends", "product_trends_summary"]

DASHBOARD_DEFINITIONS = {
    "bought_value": "what the dealer bought from its partner in the window (the backend calls it total_sales); cancelled orders are included. "
                    "What the dealer sold to its network is not here: use get_my_order_totals",
    "bought_orders": "orders the dealer placed with its partner in the window (the backend calls it total_orders)",
    "previous_value": "worked out from the change percent: the same window just before this one",
    "outstanding": "unpaid invoices the dealer issued to its sub-dealers and retailers (what they owe the dealer), not what the dealer owes its partner",
    "receivables": "late = more than 30 days past the due date (31-60, 61-90 and 90+); the 0-30 bucket also holds invoices due today",
    "stock": "SKUs are counted once in each bucket they appear in, so a product in two warehouses can be in two buckets",
    "pending_indents": "indents raised to the dealer by its sub-dealers and retailers that wait for its decision; total_qty is the quantity, "
                       "not the number of products",
    "outstanding_change_pct": "compares today's whole balance with the balance of invoices dated in the previous window, so it is not like for like",
}


def _records(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _num(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _share(part: float, whole: float) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _previous(value: Any, change_pct: Any) -> float | None:
    """The value of the window before, from this window's value and the change percent against it."""
    if change_pct is None or not isinstance(change_pct, (int, float)) or change_pct <= -100:
        return None
    return round(_num(value) / (1 + change_pct / 100), 2)


def _kpi(card: Any, **extra: Any) -> dict[str, Any]:
    card = _dict(card)
    value, change = card.get("value"), card.get("change_pct")
    before = _previous(value, change)
    return {"value": value, "previous_value": before, "change_pct": change,
            "change_value": round(_num(value) - before, 2) if before is not None else None, **extra}


def add_dashboard_figures(records: list[Any], period: int = 30) -> dict[str, Any]:
    today = om._today()
    for r in _records(records):
        kpis = _dict(r.get("kpis"))
        out_card = _dict(kpis.get("outstanding_payments"))
        pending_invoices = out_card.get("invoices_pending")
        r["window"] = {"period_days": period, "from_date": (today - timedelta(days=period)).isoformat(), "to_date": today.isoformat(),
                       "group_by": GROUP_BY.get(period, "week")}
        r["kpis"] = {
            "bought_value": _kpi(kpis.get("total_sales")),
            "bought_orders": _kpi(kpis.get("total_orders")),
            "outstanding_receivable": {"value": out_card.get("value"), "invoices_pending": pending_invoices,
                                       "avg_per_invoice": round(_num(out_card.get("value")) / _num(pending_invoices), 2) if _num(pending_invoices) else None,
                                       "change_pct": out_card.get("change_pct"), "applicable": out_card.get("applicable")},
            "low_stock_items": _dict(kpis.get("low_stock_items")).get("value"),
        }
        trend = _records(r.get("sales_order_trend"))
        value = sum(_num(t.get("sales_value")) for t in trend)
        orders = sum(_num(t.get("order_volume")) for t in trend)
        best = max(trend, key=lambda t: _num(t.get("sales_value")), default=None)
        r["trend"] = [{"bucket": t.get("bucket"), "bought_value": t.get("sales_value"), "orders": t.get("order_volume")} for t in trend]
        latest, before = (trend[-1], trend[-2]) if len(trend) >= 2 else (None, None)
        r["trend_totals"] = {
            "bought_value": round(value, 2), "orders": int(orders), "avg_order_value": round(value / orders, 2) if orders else None,
            "buckets": len(trend), "empty_buckets": sum(1 for t in trend if not _num(t.get("order_volume"))),
            "best_bucket": {"bucket": best.get("bucket"), "bought_value": best.get("sales_value")} if best and _num(best.get("sales_value")) else None,
            "latest_vs_previous_bucket_pct": _share(_num(latest.get("sales_value")) - _num(before.get("sales_value")), _num(before.get("sales_value")))
            if latest and before else None,
            "latest_bucket_is_partial": True,
        }
        health = _dict(_dict(r.get("stock_health")).get("buckets"))
        skus = _dict(r.get("stock_health")).get("total_skus")
        r["stock"] = {"total_skus": skus, "healthy": health.get("healthy"), "low_stock": health.get("low_stock"), "out_of_stock": health.get("out_of_stock"),
                      "healthy_pct": _share(_num(health.get("healthy")), _num(skus)),
                      "at_risk_pct": _share(_num(health.get("low_stock")) + _num(health.get("out_of_stock")), _num(skus))}
        ageing = _dict(r.get("receivables_ageing"))
        buckets = [b for b in _records(ageing.get("buckets")) if b.get("label")]
        total = _num(ageing.get("total_outstanding"))
        amount = {b["label"]: _num(b.get("amount")) for b in buckets}
        not_due = amount.get("not_due", 0.0)
        largest = max((b for b in buckets if b["label"] != "not_due" and _num(b.get("amount"))), key=lambda b: _num(b.get("amount")), default=None)
        r["receivables"] = {
            "total_outstanding": ageing.get("total_outstanding"), "applicable": ageing.get("applicable"),
            "buckets": [{"label": b["label"], "amount": b.get("amount"), "pct": b.get("pct") if b.get("pct") is not None else _share(_num(b.get("amount")), total)}
                        for b in buckets],
            "not_due": round(not_due, 2), "past_due": round(total - not_due, 2) if buckets else None, "past_due_pct": _share(total - not_due, total) if buckets else None,
            "more_than_30_days_late": round(sum(amount.get(k, 0.0) for k in _LATE), 2),
            "more_than_60_days_late": round(sum(amount.get(k, 0.0) for k in _VERY_LATE), 2),
            "largest_past_due_bucket": {"label": largest["label"], "amount": largest.get("amount")} if largest else None,
            "split_check": abs(sum(amount.values()) - total) < 0.01 if buckets else None,
        }
        pending = _dict(r.get("pending_indents"))
        items = _records(pending.get("items"))
        waits = [(today - d).days for d in (_day(i.get("requested_date")) for i in items) if d]
        r["pending_indents_summary"] = {"total_pending": pending.get("total"), "shown": len(items),
                                        "value_shown": round(sum(_num(i.get("estimated_value")) for i in items), 2),
                                        "oldest_shown_days": max(waits) if waits else None,
                                        "more_not_shown": max(int(_num(pending.get("total"))) - len(items), 0)}
        r["pending_indents_list"] = [{"indent_id": i.get("indent_id"), "from": i.get("business_name"), "network_type": i.get("network_type"),
                                      "requested_date": i.get("requested_date"), "total_qty": i.get("product_count"),
                                      "estimated_value": i.get("estimated_value"),
                                      "days_waiting": (today - d).days if (d := _day(i.get("requested_date"))) else None} for i in items]
    return {"definitions": DASHBOARD_DEFINITIONS}


# ---- get_my_performance ---------------------------------------------------------------------------------

PERFORMANCE_DEFINITIONS = {
    "lifetime": "the backend's total_sales, total_indents and deliveries_today. total_sales is everything the dealer ever bought from its partner "
                "(all time, cancelled orders included), NOT the period; total_indents is every indent the dealer raised, all time",
    "chart": "the dealer's purchases per week over the period (weeks with no order are missing, not zero)",
    "product_trends": "the ten products the dealer bought most over this month and last month, in units",
    "this_month": "the current month so far, compared with the whole of last month, so a fall early in the month is expected",
    "satisfaction": "always empty on the backend, so it is not returned",
}


def _trend_label(this_m: float, last_m: float) -> str:
    if not last_m and this_m:
        return "new"
    if last_m and not this_m:
        return "stopped"
    if this_m > last_m:
        return "up"
    return "down" if this_m < last_m else "flat"


def add_performance_figures(records: list[Any], period: int = 30) -> dict[str, Any]:
    today = om._today()
    for r in _records(records):
        r["lifetime"] = {"total_bought_value": r.get("total_sales"), "indents_raised": r.get("total_indents"),
                         "deliveries_today": r.get("deliveries_today")}
        weeks = [w for w in _records(r.get("sales_chart"))]
        r["chart"] = [{"week": w.get("week"), "bought_value": w.get("amount")} for w in weeks]
        total = sum(_num(w.get("amount")) for w in weeks)
        best = max(weeks, key=lambda w: _num(w.get("amount")), default=None)
        latest, before = (weeks[-1], weeks[-2]) if len(weeks) >= 2 else (None, None)
        r["chart_totals"] = {
            "period_days": period, "bought_value": round(total, 2), "weeks_with_orders": len(weeks),
            "avg_per_week_with_orders": round(total / len(weeks), 2) if weeks else None,
            "best_week": {"week": best.get("week"), "bought_value": best.get("amount")} if best else None,
            "latest_vs_previous_week_pct": _share(_num(latest.get("amount")) - _num(before.get("amount")), _num(before.get("amount"))) if latest and before else None,
            "latest_week_is_partial": True,
        }
        products = []
        for p in _records(r.get("product_trends")):
            this_m, last_m = _num(p.get("this_month")), _num(p.get("last_month"))
            products.append({"product_name": p.get("product_name"), "last_month": p.get("last_month"), "this_month": p.get("this_month"),
                             "change_qty": round(this_m - last_m, 2), "change_pct": _share(this_m - last_m, last_m), "trend": _trend_label(this_m, last_m)})
        r["product_trends"] = products
        this_total, last_total = sum(_num(p["this_month"]) for p in products), sum(_num(p["last_month"]) for p in products)
        movers = [p for p in products if p["trend"] in ("up", "down")]
        riser = max(movers, key=lambda p: p["change_qty"], default=None)
        faller = min(movers, key=lambda p: p["change_qty"], default=None)
        r["product_trends_summary"] = {
            "products": len(products), "this_month_units": round(this_total, 2), "last_month_units": round(last_total, 2),
            "change_pct": _share(this_total - last_total, last_total), "days_into_this_month": today.day,
            "new": [p["product_name"] for p in products if p["trend"] == "new"], "stopped": [p["product_name"] for p in products if p["trend"] == "stopped"],
            "biggest_riser": {"product_name": riser["product_name"], "change_qty": riser["change_qty"]} if riser and riser["change_qty"] > 0 else None,
            "biggest_faller": {"product_name": faller["product_name"], "change_qty": faller["change_qty"]} if faller and faller["change_qty"] < 0 else None,
        }
    return {"definitions": PERFORMANCE_DEFINITIONS}
