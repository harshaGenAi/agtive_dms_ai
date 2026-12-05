"""Worked-out figures for the retailer dashboard (RET001): dealer_service /dealers/{id}/dashboard-overview and /notifications/.

The dashboard route is the dealer one, scoped to the retailer. What it calls "sales" is what the retailer BOUGHT from its dealer
or sub-dealer (order_master rows where the retailer is the buyer), cancelled orders included. What the retailer sold to farmers
is not on it. A retailer issues no invoices and receives no indents, so the backend marks receivables "not applicable" and the
pending-indent block is always empty: this module drops both instead of showing zeros that read as "nothing owed".

The arithmetic is the dealer helper's (dealer_dashboard_metrics.add_dashboard_figures); this wraps it. Every helper tolerates a
missing or odd shape and leaves the record alone rather than raising.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.dealer.dashboard.metrics import DASHBOARD_DEFINITIONS, add_dashboard_figures
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _pct
from tools.partner.support.metrics import clean_text

RETAILER_DASHBOARD_FIELDS: list[Any] = ["window", "kpis", "avg_order_value", "trend", "trend_totals", "stock", "attention",
                                        "receivables", "pending_indents_summary", "pending_indents_list"]

RETAILER_DEFINITIONS = {
    **{k: v for k, v in DASHBOARD_DEFINITIONS.items() if k in ("previous_value",)},
    "bought_value": "what the retailer bought from its dealer or sub-dealer in the window (the backend calls it total_sales); cancelled "
                    "orders are included. What the retailer sold to farmers is not on the dashboard: use the retailer order tools",
    "bought_orders": "orders the retailer placed with its dealer or sub-dealer in the window (the backend calls it total_orders)",
    "receivables": "a retailer issues no invoices, so there is no receivable and the backend marks it not applicable; "
                   "what the retailer owes its supplier is in the invoice tools",
    "pending_indents": "a retailer receives no indents (it only raises them), so this block is not returned unless the backend sends some; "
                       "the retailer's own indents are in the indent tools",
    "stock": "SKUs are counted once in each bucket they appear in, so a product in two warehouses can be in two buckets. "
             "low_stock_items on the kpis excludes out-of-stock SKUs",
    "attention": "a short list of what needs the retailer's eye, worked out from the figures here",
}


def _d(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _n(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def add_retailer_dashboard_figures(records: list[Any], period: int = 30) -> dict[str, Any]:
    applicable: dict[int, Any] = {}
    rows = records if isinstance(records, list) else []
    for r in rows:
        if isinstance(r, dict):
            applicable[id(r)] = _d(r.get("receivables_ageing")).get(
                "applicable", _d(_d(r.get("kpis")).get("outstanding_payments")).get("applicable"))
    add_dashboard_figures(rows, period)
    for r in rows:
        if not isinstance(r, dict):
            continue
        kpis = _d(r.get("kpis"))
        stock = _d(r.get("stock"))
        kpis.pop("outstanding_receivable", None)
        if applicable.get(id(r)) is False or not _n(_d(r.get("receivables")).get("total_outstanding")):
            r["receivables"] = {"applicable": False, "note": "a retailer issues no invoices, so nothing is owed to it"}
        if not _n(_d(r.get("pending_indents_summary")).get("total_pending")):
            r.pop("pending_indents_summary", None)
            r.pop("pending_indents_list", None)
        attention: list[str] = []
        if _n(stock.get("out_of_stock")):
            attention.append(f"{int(_n(stock.get('out_of_stock')))} SKUs out of stock")
        if _n(stock.get("low_stock")):
            attention.append(f"{int(_n(stock.get('low_stock')))} SKUs low on stock")
        change = _d(kpis.get("bought_value")).get("change_pct")
        if isinstance(change, (int, float)) and not isinstance(change, bool) and change <= -20:
            attention.append(f"purchases down {abs(change)}% on the window before")
        r["attention"] = attention
    return {"definitions": RETAILER_DEFINITIONS}


# ---- notifications ------------------------------------------------------------------------------------

NOTIFICATION_FIELDS = ["source", "type", "title", "message", "is_read", "created_at", "created_on", "age_days"]
NOTIFICATION_SCAN_FIELDS = ["source", "type", "title", "is_read", "created_at"]
TEXT_LIMIT = 300


def add_notification_figures(rows: list[Any]) -> dict[str, Any]:
    """Per row: created_on, age_days, the message masked and cut. The note counts this page only."""
    today = om._today()
    items = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    by_source: dict[str, dict[str, int]] = {}
    for r in items:
        day = _day(r.get("created_at"))
        r["created_on"] = day.isoformat() if day else None
        r["age_days"] = (today - day).days if day else None
        r["message"], _ = clean_text(r.get("message"), TEXT_LIMIT)
        r["title"], _ = clean_text(r.get("title"), 200)
        g = by_source.setdefault(str(r.get("source") or "Unknown"), {"shown": 0, "unread": 0})
        g["shown"] += 1
        g["unread"] += not r.get("is_read")
    return {"page_totals": {"scope": "only the notifications on this page; use rows_total for every match, or "
                                     "get_retailer_notification_totals for unread counts by source",
                            "shown": len(items), "unread": sum(not r.get("is_read") for r in items), "by_source": by_source}}


def summarise_notifications(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    by_source: dict[str, dict[str, int]] = {}
    by_type: dict[str, int] = {}
    days, unread_days = [], []
    rows = [r for r in rows if isinstance(r, dict)]
    for r in rows:
        g = by_source.setdefault(str(r.get("source") or "Unknown"), {"total": 0, "unread": 0})
        g["total"] += 1
        read = bool(r.get("is_read"))
        g["unread"] += not read
        t = str(r.get("type") or "Unknown")
        by_type[t] = by_type.get(t, 0) + 1
        day = _day(r.get("created_at"))
        if day:
            days.append((today - day).days)
            if not read:
                unread_days.append((today - day).days)
    unread = sum(g["unread"] for g in by_source.values())
    return {"notifications": len(rows), "unread": unread, "read": len(rows) - unread, "unread_pct": _pct(unread, len(rows)),
            "by_source": dict(sorted(by_source.items())),
            "unread_by_source": {k: v["unread"] for k, v in sorted(by_source.items()) if v["unread"]},
            "by_type": dict(sorted(by_type.items(), key=lambda kv: (-kv[1], kv[0]))[:10]),
            "received_last_7_days": sum(d <= 7 for d in days), "received_today": sum(d == 0 for d in days),
            "newest_days_ago": min(days, default=None), "oldest_unread_days": max(unread_days, default=None)}
