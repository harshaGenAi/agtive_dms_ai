"""Totals over ALL of a farmer's orders, invoices and returns (what the list routes cannot return on their own).

Reuses the partner arithmetic (tools/partner/order_totals.py, invoice_totals.py, return_totals.py). A farmer buys from
retailers, so the partner "by dealer" grouping (which names the buyer: the farmer themself) is replaced by `by_retailer`.
Pure functions over rows already read; nothing here calls the backend.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.invoices.totals import compare as compare_invoices
from tools.partner.invoices.totals import summarise_invoices
from tools.partner.orders.metrics import _add_status_flags, _day, _money
from tools.partner.orders.totals import _cancelled, summarise
from tools.partner.returns.totals import compare as compare_returns
from tools.partner.returns.totals import summarise_returns
from tools.farmer.orders.metrics import READY

_TOP_RETAILERS = 10


def _retailers(rows: list[dict[str, Any]], today: date) -> dict[str, Any]:
    """Spend and counts per retailer (partner_id); names are filled in afterwards by the tool."""
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        rid = str(row.get("partner_id") or "unknown")
        g = groups.setdefault(rid, {"retailer_id": rid, "retailer_name": None, "orders": 0, "net_amount": 0.0, "open": 0,
                                    "ready_for_pickup": 0, "cancelled": 0, "last_order_on": None, "_order_id": None})
        g["_order_id"] = g["_order_id"] or row.get("order_id")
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
    ranked = sorted(groups.values(), key=lambda g: (-g["net_amount"], g["retailer_id"]))
    return {"retailers": len(groups), "top_by_spend": ranked[:_TOP_RETAILERS]}


def summarise_farmer_orders(rows: list[dict[str, Any]], product: str | None = None, today: date | None = None) -> dict[str, Any]:
    """The partner order summary with by_retailer in place of by_dealer, and the pickup position."""
    today = today or om._today()
    out = summarise([{k: v for k, v in r.items() if k not in ("dealer_name", "farmer_name")} for r in rows], product, today)
    out.pop("by_dealer", None)
    out["by_retailer"] = _retailers(rows, today)
    ready = [r for r in rows if str(r.get("order_status")) == READY]
    waits = [(today - d).days for d in (_day(r.get("updated_at")) for r in ready) if d]
    out["awaiting_pickup"] = {"count": len(ready), "net_amount": round(sum(_money(r.get("net_amount")) for r in ready), 2),
                              "oldest_days_waiting": max(waits, default=None)}
    out["collected"] = sum(1 for r in rows if str(r.get("order_status")) == "Collected")
    return out


def summarise_farmer_invoices(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The partner invoice summary without by_dealer (every invoice has the same buyer: the farmer)."""
    out = summarise_invoices(rows)
    out.pop("by_dealer", None)
    return out


def summarise_farmer_returns(rows: list[dict[str, Any]], product: str | None = None) -> dict[str, Any]:
    """The partner return summary with by_retailer (the retailer each return went to) in place of by_dealer."""
    named = [{**r, "dealer_name": r.get("partner_name"), "dealer_code": None} for r in rows]
    out = summarise_returns(named, product=product)
    out["by_retailer"] = {k.replace("dealer", "retailer"): v for k, v in out.pop("by_dealer").items()}
    for entry in out["by_retailer"].get("top_by_value", []):
        entry["retailer"] = entry.pop("dealer", None)
        entry.pop("dealer_code", None)
    for key in ("most_returns", "most_value", "most_waiting", "most_rejected"):
        if isinstance(out["by_retailer"].get(key), dict):
            out["by_retailer"][key]["retailer"] = out["by_retailer"][key].pop("dealer", None)
    return out
