"""Totals and groupings over campaign orders, commission entries and payout requests (PRT019).

Pure functions over rows already read (see campaign_metrics.read_all). Nothing here calls the backend. Rules: a commission
is pending (CS001), approved (CS002, credited to the influencer's wallet) or rejected (CS003); order value and commission
are as on the attributed order; a payout request is open while pending or approved.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.campaigns.metrics import COMMISSION_STATUS_LABEL, add_payout_flags
from tools.partner.orders.metrics import _day, _money, _pct

_TOP = 10


def _label(row: dict[str, Any]) -> str:
    return COMMISSION_STATUS_LABEL.get(str(row.get("commission_status_id")), str(row.get("commission_status") or "Unknown"))


def _group(rows: list[dict[str, Any]], key: str, id_key: str) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        name = str(r.get(key) or "Unknown")
        g = groups.setdefault(name, {"name": name, "id": r.get(id_key), "orders": 0, "revenue": 0.0, "commission": 0.0,
                                     "pending_commission": 0.0, "approved_commission": 0.0, "rejected_commission": 0.0})
        g["orders"] += 1
        g["revenue"] = round(g["revenue"] + _money(r.get("order_value")), 2)
        amount = _money(r.get("commission_amount"))
        g["commission"] = round(g["commission"] + amount, 2)
        bucket = {"Pending": "pending_commission", "Approved": "approved_commission", "Rejected": "rejected_commission"}.get(_label(r))
        if bucket:
            g[bucket] = round(g[bucket] + amount, 2)
    return sorted(groups.values(), key=lambda g: (-g["revenue"], g["name"]))


def summarise_commissions(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Everything the commission totals tool reports for one set of attributed orders."""
    today = today or om._today()
    value = sum(_money(r.get("order_value")) for r in rows)
    commission = sum(_money(r.get("commission_amount")) for r in rows)
    by_status: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = by_status.setdefault(_label(r), {"orders": 0, "commission": 0.0})
        g["orders"] += 1
        g["commission"] = round(g["commission"] + _money(r.get("commission_amount")), 2)
    pending = [r for r in rows if str(r.get("commission_status_id")) == "CS001"]
    ages = [(today - d).days for d in (_day(r.get("created_at")) for r in pending) if d]
    months: dict[str, dict[str, Any]] = {}
    for r in rows:
        d = _day(r.get("created_at"))
        key = d.strftime("%Y-%m") if d else "unknown"
        m = months.setdefault(key, {"month": key, "orders": 0, "revenue": 0.0, "commission": 0.0})
        m["orders"] += 1
        m["revenue"] = round(m["revenue"] + _money(r.get("order_value")), 2)
        m["commission"] = round(m["commission"] + _money(r.get("commission_amount")), 2)
    campaigns, influencers = _group(rows, "campaign_name", "campaign_id"), _group(rows, "influencer_name", "influencer_id")
    pend = by_status.get("Pending", {})
    return {
        "orders": {"count": len(rows), "order_value": round(value, 2), "avg_order_value": round(value / len(rows), 2) if rows else None,
                   "commission": round(commission, 2), "avg_commission_per_order": round(commission / len(rows), 2) if rows else None,
                   "commission_pct_of_value": _pct(commission, value),
                   "influencers": len({r.get("influencer_id") for r in rows}), "campaigns": len({r.get("campaign_id") for r in rows})},
        "by_status": by_status,
        "pending": {"orders": pend.get("orders", 0), "commission": pend.get("commission", 0.0),
                    "oldest_days": max(ages, default=None), "avg_days_waiting": round(sum(ages) / len(ages), 1) if ages else None},
        "by_month": [months[k] for k in sorted(months)],
        "by_campaign": {"campaigns": len(campaigns), "top_by_revenue": campaigns[:_TOP],
                        "most_pending_commission": _most(campaigns, "pending_commission")},
        "by_influencer": {"influencers": len(influencers), "top_by_revenue": influencers[:_TOP],
                          "most_orders": _most(influencers, "orders"), "most_pending_commission": _most(influencers, "pending_commission")},
    }


def _most(groups: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    best = max(groups, key=lambda g: (g[key], g["revenue"]), default=None)
    return {"name": best["name"], key: best[key]} if best and best[key] else None


def compare(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    """How one period moved against another. A change is empty, not 0, when the earlier value is zero."""
    def move(now: Any, before: Any) -> dict[str, Any]:
        return {"now": now, "before": before, "change_pct": None if not before or now is None else round((now - before) * 100 / before, 1)}

    return {"orders": move(current["orders"]["count"], earlier["orders"]["count"]),
            "order_value": move(current["orders"]["order_value"], earlier["orders"]["order_value"]),
            "commission": move(current["orders"]["commission"], earlier["orders"]["commission"]),
            "pending_commission": move(current["pending"]["commission"], earlier["pending"]["commission"])}


def summarise_payouts(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Everything the payout totals tool reports for one set of payout requests."""
    today = today or om._today()
    flagged = []
    for r in rows:
        probe = dict(r)
        add_payout_flags(probe, today)
        flagged.append(probe)
    by_status: dict[str, dict[str, Any]] = {}
    people: dict[str, dict[str, Any]] = {}
    months: dict[str, dict[str, Any]] = {}
    for r in flagged:
        amount = _money(r.get("requested_amount"))
        s = by_status.setdefault(r["status_label"], {"requests": 0, "amount": 0.0})
        s["requests"] += 1
        s["amount"] = round(s["amount"] + amount, 2)
        name = str(r.get("influencer_name") or "Unknown")
        p = people.setdefault(name, {"name": name, "id": r.get("influencer_id"), "requests": 0, "requested": 0.0, "settled": 0.0, "open": 0.0})
        p["requests"] += 1
        p["requested"] = round(p["requested"] + amount, 2)
        p["settled"] = round(p["settled"] + (amount if r["status_label"] == "Settled" else 0.0), 2)
        p["open"] = round(p["open"] + (amount if r["is_open"] else 0.0), 2)
        d = _day(r.get("requested_at"))
        key = d.strftime("%Y-%m") if d else "unknown"
        m = months.setdefault(key, {"month": key, "requests": 0, "requested": 0.0, "settled": 0.0})
        m["requests"] += 1
        m["requested"] = round(m["requested"] + amount, 2)
        m["settled"] = round(m["settled"] + (amount if r["status_label"] == "Settled" else 0.0), 2)
    opened = [r for r in flagged if r["is_open"]]
    review = [r["days_to_review"] for r in flagged if r["days_to_review"] is not None]
    settle = [r["days_to_settle"] for r in flagged if r["days_to_settle"] is not None]
    ranked = sorted(people.values(), key=lambda p: (-p["requested"], p["name"]))
    longest = max(opened, key=lambda r: r["days_waiting"] or 0, default=None)
    top_open = max((p for p in ranked if p["open"]), key=lambda p: p["open"], default=None)
    return {
        "requests": {"count": len(flagged), "requested": round(sum(_money(r.get("requested_amount")) for r in flagged), 2),
                     "settled": by_status.get("Settled", {}).get("amount", 0.0)},
        "by_status": by_status,
        "open": {"count": len(opened), "amount": round(sum(_money(r.get("requested_amount")) for r in opened), 2),
                 "pending_review": by_status.get("Pending", {}).get("requests", 0),
                 "approved_not_settled": by_status.get("Approved", {}).get("requests", 0),
                 "oldest_days": longest["days_waiting"] if longest else None,
                 "oldest": {"influencer": longest.get("influencer_name"), "amount": longest.get("requested_amount")} if longest else None},
        "speed": {"avg_days_to_review": round(sum(review) / len(review), 1) if review else None,
                  "avg_days_to_settle": round(sum(settle) / len(settle), 1) if settle else None},
        "by_month": [months[k] for k in sorted(months)],
        "by_influencer": {"influencers": len(people), "top_by_requested": ranked[:_TOP],
                          "most_open": {"name": top_open["name"], "open": top_open["open"]} if top_open else None},
    }


def campaign_scorecard(campaigns: list[dict[str, Any]], orders: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """One line per campaign: what it has sold against its target, how far through its dates it is, and its commission.

    target_achieved_pct   revenue as a share of the revenue target
    elapsed_pct           how much of the start-to-end period has passed (live and expired campaigns)
    pace_pct              target_achieved_pct less elapsed_pct: below zero is behind where it should be
    A campaign with no target has no achieved or pace figure."""
    today = today or om._today()
    by_campaign: dict[str, list[dict[str, Any]]] = {}
    for o in orders:
        by_campaign.setdefault(str(o.get("campaign_id")), []).append(o)
    lines = []
    for c in campaigns:
        mine = by_campaign.get(str(c.get("campaign_id")), [])
        revenue = round(sum(_money(o.get("order_value")) for o in mine), 2)
        target = _money(c.get("targeted_revenue"))
        start, end = _day(c.get("start_date")), _day(c.get("end_date"))
        elapsed = None
        if start and end and end >= start and today >= start:
            elapsed = 100.0 if today >= end else _pct((today - start).days + 1, (end - start).days + 1)
        achieved = _pct(revenue, target) if target else None
        lines.append({
            "campaign_id": c.get("campaign_id"), "name": c.get("name"), "status": c.get("effective_status_name"), "is_live": bool(c.get("is_live")),
            "start_date": c.get("start_date"), "end_date": c.get("end_date"),
            "days_left": ((end - today).days if c.get("is_live") and end and end >= today else None),
            "targeted_revenue": target or None, "orders": len(mine), "revenue": revenue,
            "commission": round(sum(_money(o.get("commission_amount")) for o in mine), 2),
            "pending_commission": round(sum(_money(o.get("commission_amount")) for o in mine if str(o.get("commission_status_id")) == "CS001"), 2),
            "avg_order_value": round(revenue / len(mine), 2) if mine else None, "influencers_selling": len({o.get("influencer_id") for o in mine}),
            "target_achieved_pct": achieved, "elapsed_pct": elapsed,
            "pace_pct": round(achieved - elapsed, 1) if achieved is not None and elapsed is not None else None,
        })
    lines.sort(key=lambda l: (-l["revenue"], str(l["name"])))
    live = [l for l in lines if l["is_live"]]
    return {
        "campaigns": lines,
        "totals": {"campaigns": len(lines), "live": len(live), "orders": sum(l["orders"] for l in lines),
                   "revenue": round(sum(l["revenue"] for l in lines), 2), "commission": round(sum(l["commission"] for l in lines), 2),
                   "campaigns_with_no_orders": sum(not l["orders"] for l in lines), "live_with_no_orders": sum(not l["orders"] for l in live),
                   "live_behind_target": [l["name"] for l in live if l["pace_pct"] is not None and l["pace_pct"] < 0],
                   "top_by_revenue": {"name": lines[0]["name"], "revenue": lines[0]["revenue"]} if lines and lines[0]["revenue"] else None},
    }
