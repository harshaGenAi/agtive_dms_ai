"""Totals and groupings over a set of purchase returns: what the return routes cannot give on their own.

Pure functions over rows already read (order_scan.py reads every page of a list route). Nothing here calls the backend.
Rules are the ones in return_metrics.py: only SUBMITTED, APPROVED and COMPLETED returns are counted; drafts, rejected and
cancelled ones are reported apart.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct
from tools.partner.returns.metrics import COUNTED, add_return_flags

_TOP_DEALERS = 10
_TOP_PRODUCTS = 15
_TOP_ORDERS = 10

# What the scan reads from every return: the list fields the figures need, with the items and the status history.
RETURN_SCAN_FIELDS: list[Any] = [
    "return_id", "return_number", "return_reason", "return_mode", "status", "requester_type", "dealer_name", "dealer_code",
    "order_id", "total_quantity", "total_amount", "approved_on", "created_on",
    ("items", ["product_name", "category_name", "quantity", "total_amount", "damage_severity"]),
    ("status_history", ["status", "changed_on"]),
    ("attachments", ["file_name"]),
]


def _group(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = out.setdefault(str(r.get(key) or "Unknown"), {"returns": 0, "units": 0.0, "value": 0.0})
        g["returns"] += 1
        g["units"] = round(g["units"] + _money(r.get("total_quantity")), 2)
        g["value"] = round(g["value"] + _money(r.get("total_amount")), 2)
    return out


def _dealers(counted: list[dict[str, Any]], all_rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, dict[str, Any]] = {}
    for r in counted:
        name = str(r.get("dealer_name") or "Unknown")
        g = groups.setdefault(name, {"dealer": name, "dealer_code": r.get("dealer_code"), "returns": 0, "units": 0.0, "value": 0.0,
                                     "waiting": 0, "rejected": 0, "last_return_on": None})
        g["returns"] += 1
        g["units"] = round(g["units"] + _money(r.get("total_quantity")), 2)
        g["value"] = round(g["value"] + _money(r.get("total_amount")), 2)
        g["waiting"] += r["is_waiting_for_decision"]
        d = _day(r.get("created_on"))
        if d and (g["last_return_on"] is None or d.isoformat() > g["last_return_on"]):
            g["last_return_on"] = d.isoformat()
    for r in all_rows:
        if str(r.get("status")) == "REJECTED":
            name = str(r.get("dealer_name") or "Unknown")
            groups.setdefault(name, {"dealer": name, "dealer_code": r.get("dealer_code"), "returns": 0, "units": 0.0, "value": 0.0,
                                     "waiting": 0, "rejected": 0, "last_return_on": None})["rejected"] += 1
    ranked = sorted(groups.values(), key=lambda g: (-g["value"], g["dealer"]))

    def most(key: str) -> dict[str, Any] | None:
        best = max(groups.values(), key=lambda g: (g[key], g["value"]), default=None)
        return {"dealer": best["dealer"], key: best[key]} if best and best[key] else None

    return {"dealers": len(groups), "top_by_value": ranked[:_TOP_DEALERS], "most_returns": most("returns"),
            "most_value": most("value"), "most_waiting": most("waiting"), "most_rejected": most("rejected")}


def _products(counted: list[dict[str, Any]], match: str | None) -> dict[str, Any]:
    acc: dict[str, dict[str, Any]] = {}
    for r in counted:
        for item in r.get("items") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("product_name") or "Unknown")
            p = acc.setdefault(name, {"product": name, "units": 0.0, "value": 0.0, "returns": 0})
            p["units"] = round(p["units"] + _money(item.get("quantity")), 2)
            p["value"] = round(p["value"] + _money(item.get("total_amount")), 2)
            p["returns"] += 1
    ranked = sorted(acc.values(), key=lambda p: (-p["units"], p["product"]))
    out: dict[str, Any] = {"products": len(acc), "top_by_units": ranked[:_TOP_PRODUCTS]}
    if match:
        needle = match.strip().lower()
        out["matching"] = [p for p in ranked if needle in p["product"].lower()]
    return out


def _categories(counted: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    acc: dict[str, dict[str, Any]] = {}
    for r in counted:
        for item in r.get("items") or []:
            if isinstance(item, dict):
                c = acc.setdefault(str(item.get("category_name") or "Uncategorised"), {"units": 0.0, "value": 0.0})
                c["units"] = round(c["units"] + _money(item.get("quantity")), 2)
                c["value"] = round(c["value"] + _money(item.get("total_amount")), 2)
    return dict(sorted(acc.items(), key=lambda kv: -kv[1]["units"]))


def _orders(counted: list[dict[str, Any]]) -> dict[str, Any]:
    acc: dict[str, dict[str, Any]] = {}
    for r in counted:
        oid = r.get("order_id")
        if not oid:
            continue
        o = acc.setdefault(str(oid), {"order_id": str(oid), "returns": 0, "units": 0.0, "value": 0.0})
        o["returns"] += 1
        o["units"] = round(o["units"] + _money(r.get("total_quantity")), 2)
        o["value"] = round(o["value"] + _money(r.get("total_amount")), 2)
    ranked = sorted(acc.values(), key=lambda o: (-o["returns"], -o["value"], o["order_id"]))
    return {"orders_with_returns": len(acc), "top": ranked[:_TOP_ORDERS],
            "returns_without_an_order": len([r for r in counted if not r.get("order_id")])}


def summarise_returns(rows: list[dict[str, Any]], today: date | None = None, product: str | None = None) -> dict[str, Any]:
    """Everything the totals tool reports for one set of returns."""
    today = today or om._today()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_return_flags(probe, today)
        flagged.append(probe)
    counted = [r for r in flagged if str(r.get("status")) in COUNTED]
    waiting = [r for r in counted if r["is_waiting_for_decision"]]
    approved = [r for r in flagged if r.get("decision") == "APPROVED"]
    rejected = [r for r in flagged if r.get("decision") == "REJECTED"]
    awaiting_completion = [r for r in flagged if str(r.get("status")) == "APPROVED"]
    spans = [r["days_to_decision"] for r in flagged if r["days_to_decision"] is not None]
    value = sum(_money(r.get("total_amount")) for r in counted)

    months: dict[str, dict[str, Any]] = {}
    for r in counted:
        d = _day(r.get("created_on"))
        m = months.setdefault(d.strftime("%Y-%m") if d else "unknown", {"month": d.strftime("%Y-%m") if d else "unknown", "returns": 0, "units": 0.0, "value": 0.0})
        m["returns"] += 1
        m["units"] = round(m["units"] + _money(r.get("total_quantity")), 2)
        m["value"] = round(m["value"] + _money(r.get("total_amount")), 2)
    severity: dict[str, float] = {}
    for r in counted:
        for item in r.get("items") or []:
            if isinstance(item, dict) and item.get("damage_severity"):
                severity[str(item["damage_severity"])] = round(severity.get(str(item["damage_severity"]), 0) + _money(item.get("quantity")), 2)

    not_counted = {s: len([r for r in flagged if str(r.get("status")) == s]) for s in ("DRAFT", "REJECTED", "CANCELLED")}
    return {
        "returns": {"count": len(counted), "units": round(sum(_money(r.get("total_quantity")) for r in counted), 2),
                    "value": round(value, 2), "avg_value": round(value / len(counted), 2) if counted else None,
                    "with_evidence": len([r for r in counted if r["has_evidence"]]),
                    "evidence_rate_pct": _pct(len([r for r in counted if r["has_evidence"]]), len(counted))},
        "not_counted": not_counted,
        "waiting_for_decision": {"count": len(waiting), "value": round(sum(_money(r.get("total_amount")) for r in waiting), 2),
                                 "oldest_days": max((r["days_waiting"] for r in waiting if r["days_waiting"] is not None), default=None)},
        "decisions": {"approved": len(approved), "rejected": len(rejected),
                      "approval_rate_pct": _pct(len(approved), len(approved) + len(rejected)), "avg_days_to_decision":
                      round(sum(spans) / len(spans), 1) if spans else None,
                      "approved_not_completed": len(awaiting_completion),
                      "approved_not_completed_value": round(sum(_money(r.get("total_amount")) for r in awaiting_completion), 2)},
        "by_status": _group(flagged, "status"), "by_reason": _group(counted, "return_reason"), "by_mode": _group(counted, "return_mode"),
        "by_month": [months[k] for k in sorted(months)], "by_damage_severity_units": severity,
        "by_dealer": _dealers(counted, flagged), "by_product": _products(counted, product), "by_category": _categories(counted),
        "by_order": _orders(counted),
    }


def compare(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    """How one period moved against another. A change is empty, not 0, when the earlier value is zero."""
    def move(now: Any, before: Any) -> dict[str, Any]:
        change = None if not before or now is None else round((now - before) * 100 / before, 1)
        return {"now": now, "before": before, "change_pct": change}

    return {"returns": move(current["returns"]["count"], earlier["returns"]["count"]),
            "units": move(current["returns"]["units"], earlier["returns"]["units"]),
            "value": move(current["returns"]["value"], earlier["returns"]["value"]),
            "waiting_for_decision": move(current["waiting_for_decision"]["count"], earlier["waiting_for_decision"]["count"])}
