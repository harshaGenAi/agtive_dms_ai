"""Totals and groupings over the partner's whole dealer network: what the dealer routes cannot return on their own.

Pure functions over rows already read by the scan (order_scan.py reads every page of a list route). Nothing here calls the
backend. The rows are the dealer list's slimmed fields (see PARTNER_DEALER_SCAN_FIELDS), so no identifier, contact or bank
detail ever reaches a total.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.network.metrics import PARTNER_DEALER_LIST_FIELDS, DEALER_FLAG_FIELDS, _top_n, add_dealer_flags
from tools.partner.orders.metrics import _day, _money, _pct

_TOP = 15

# The list fields without the worked-out ones, plus territory_id (the flags need it; it is dropped from every answer).
PARTNER_DEALER_SCAN_FIELDS: list[Any] = [f for f in PARTNER_DEALER_LIST_FIELDS if f not in DEALER_FLAG_FIELDS] + ["territory_id"]
# What the scan of the partner's orders reads: who bought, when, and whether it was cancelled.
ORDER_BUYER_FIELDS: list[Any] = ["dealer_id", "dealer_name", "created_at", "order_status"]


def _count(rows: list[dict[str, Any]], key: str, missing: str = "Not set") -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(r.get(key) or missing)
        out[k] = out.get(k, 0) + 1
    return out


def summarise_dealers(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Everything the network totals tool reports for one set of dealers."""
    today = today or om._today()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_dealer_flags(probe, today)
        flagged.append(probe)

    limits = [_money(r.get("approved_credit_limit")) for r in flagged if _money(r.get("approved_credit_limit")) > 0]
    onboarded = [d for d in (_day(r.get("created_at")) for r in flagged) if d]
    by_month: dict[str, int] = {}
    for d in onboarded:
        by_month[d.strftime("%Y-%m")] = by_month.get(d.strftime("%Y-%m"), 0) + 1
    inactive = [r for r in flagged if str(r.get("status")) == "inactive" or r.get("is_active") is False]
    biggest = sorted((r for r in flagged if r["has_credit_limit"]), key=lambda r: -_money(r.get("approved_credit_limit")))[:5]
    return {
        "dealers": {
            "count": len(flagged), "active": sum(str(r.get("status")) == "active" for r in flagged), "inactive": len(inactive),
            "by_status": _count(flagged, "status", "Unknown"), "by_network_type": _count(flagged, "network_type", "Unknown"),
            "by_dealer_type": _count(flagged, "dealer_type"),
        },
        "onboarding": {
            "new_last_30_days": sum((today - d).days <= 30 for d in onboarded), "new_last_90_days": sum((today - d).days <= 90 for d in onboarded),
            "by_month": dict(sorted(by_month.items())[-12:]), "latest_onboarded_on": max(onboarded).isoformat() if onboarded else None,
        },
        "territory": {
            "with_territory": sum(r["has_territory"] for r in flagged), "without_territory": sum(not r["has_territory"] for r in flagged),
            "by_territory": _top_n(_count([r for r in flagged if r.get("tsm_territory")], "tsm_territory"), _TOP),
        },
        "geography": {"states": len({r.get("state") for r in flagged if r.get("state")}), "by_state": _top_n(_count([r for r in flagged if r.get("state")], "state"), _TOP)},
        "credit": {
            "with_limit": len(limits), "without_limit": len(flagged) - len(limits),
            "total_approved_limit": round(sum(limits), 2), "avg_approved_limit": round(sum(limits) / len(limits), 2) if limits else None,
            "total_recommended_limit": round(sum(_money(r.get("recommended_credit_limit")) for r in flagged), 2),
            "by_risk_level": _count(flagged, "risk_level"), "by_credit_period": _top_n(_count(flagged, "credit_period"), 10),
            "largest_limits": [{"dealer": r.get("name"), "dealer_code": r.get("dealer_code"), "approved_credit_limit": _money(r.get("approved_credit_limit")),
                                "risk_level": r.get("risk_level")} for r in biggest],
        },
        "parents": {"by_parent": _top_n(_count([r for r in flagged if r.get("parent_name")], "parent_name"), 10)},
        "inactive": {"count": len(inactive), "by_reason": _count(inactive, "deactivation_reason", "No reason given")},
    }


def last_orders(orders: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per buyer: how many orders, the latest order date, and the dates (cancelled orders left out, they were never a sale)."""
    out: dict[str, dict[str, Any]] = {}
    for o in orders:
        if str(o.get("order_status") or "").upper() == "CANCELLED" or not o.get("dealer_id"):
            continue
        placed = _day(o.get("created_at"))
        if not placed:
            continue
        g = out.setdefault(str(o["dealer_id"]), {"dates": []})
        g["dates"].append(placed)
    return out


def dealers_without_orders(dealers: list[dict[str, Any]], orders: list[dict[str, Any]], days: int,
                           today: date | None = None, include_inactive: bool = False) -> dict[str, Any]:
    """The dealers with no order in the last `days` days, with when they last ordered (never ordered ones included).

    Only the Dealer tier orders from the partner; sub-dealers and retailers order from their own parent dealer, so they are
    not looked at. An order counts when it is not cancelled."""
    today = today or om._today()
    since = today - timedelta(days=days)
    placed = last_orders(orders)
    pool = [d for d in dealers if str(d.get("network_type")) == "Dealer" and (include_inactive or str(d.get("status")) == "active")]
    rows = []
    for d in pool:
        dates = placed.get(str(d.get("dealer_id")), {}).get("dates", [])
        recent = [x for x in dates if x > since]
        if recent:
            continue
        last = max(dates) if dates else None
        rows.append({
            "dealer_id": d.get("dealer_id"), "dealer_code": d.get("dealer_code"), "name": d.get("name"), "status": d.get("status"),
            "state": d.get("state"), "tsm_territory": d.get("tsm_territory"), "last_order_on": last.isoformat() if last else None,
            "days_since_last_order": (today - last).days if last else None, "total_orders": len(dates), "never_ordered": not dates,
        })
    rows.sort(key=lambda r: (not r["never_ordered"], -(r["days_since_last_order"] or 0), str(r["name"])))
    return {"rows": rows, "dealers_checked": len(pool), "ordered_recently": len(pool) - len(rows),
            "silent_pct": _pct(len(rows), len(pool)), "never_ordered": sum(r["never_ordered"] for r in rows), "since": since.isoformat()}
