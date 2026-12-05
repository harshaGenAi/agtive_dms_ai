"""Totals over ALL the orders an influencer placed (what the list route cannot return on its own).

Reuses the partner arithmetic (partner/order_totals.py) through the farmer wrapper. The partner "by dealer" grouping is replaced
by `by_farmer` (the farmer each order was for, by name and farmer code) and `placed_for` (for farmers vs own purchases).
Pure functions over rows already read; nothing here calls the backend.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.farmer.orders import totals as ft
from tools.farmer.orders.metrics import READY
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _add_status_flags, _day, _money
from tools.partner.orders.totals import _cancelled, _tally
from tools.influencer.orders.metrics import _name, _own

_TOP_FARMERS = 10


def _farmers(rows: list[dict[str, Any]], today: date) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        if _own(row):
            continue
        key = str(row.get("farmer_id") or _name(row.get("farmer_name")) or "unknown")
        g = groups.setdefault(key, {"farmer_id": row.get("farmer_id"), "farmer": _name(row.get("farmer_name")) or "Unknown",
                                    "farmer_code": row.get("farmer_code"), "orders": 0, "net_amount": 0.0, "open": 0,
                                    "ready_for_pickup": 0, "cancelled": 0, "last_order_on": None})
        if _cancelled(row):
            g["cancelled"] += 1
            continue
        probe = dict(row)
        _add_status_flags(probe, today)
        g["orders"] += 1
        g["net_amount"] = round(g["net_amount"] + _money(row.get("net_amount")), 2)
        g["open"] += probe["is_open"]
        g["ready_for_pickup"] += str(row.get("order_status")) == READY
        placed = _day(row.get("created_at"))
        if placed and (g["last_order_on"] is None or placed.isoformat() > g["last_order_on"]):
            g["last_order_on"] = placed.isoformat()
    ranked = sorted(groups.values(), key=lambda g: (-g["net_amount"], str(g["farmer"])))
    return {"farmers": len(groups), "top_by_spend": ranked[:_TOP_FARMERS]}


def summarise_influencer_orders(rows: list[dict[str, Any]], product: str | None = None, today: date | None = None) -> dict[str, Any]:
    """The farmer order summary (sales, status, month, terms, product, awaiting pickup) with by_farmer and placed_for."""
    today = today or om._today()
    rows = [r for r in rows if isinstance(r, dict)]
    stripped = [{k: v for k, v in r.items() if k not in ("farmer_name", "farmer_id", "farmer_code")} for r in rows]
    out = ft.summarise_farmer_orders(stripped, product, today)
    out.pop("by_retailer", None)
    out["by_farmer"] = _farmers(rows, today)
    mine = [r for r in rows if _own(r)]
    theirs = [r for r in rows if not _own(r)]
    out["placed_for"] = {"farmers": _tally(theirs), "own_purchases": _tally(mine)}
    return out
