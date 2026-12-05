"""What the partner dealer-network tools return, and the figures worked out for them (PRT007).

A dealer row from the backend is 92 fields: PAN, Aadhaar, GST, bank facilities, signature data, persons, documents,
business volumes and more. Each tool here keeps the few fields a question needs, adds a few ready-made ones, and never
returns an identifier, a bank detail, an OTP or a raw phone number or email. Everything left out is listed in
tasks/2026-12-01/partner-dealer-network-prt007/, so it can be added back when it is really needed.

Rules used here:
  network       the partner's own dealers, sub-dealers and retailers (the routes the tools use are scoped to the partner)
  active        status "active"; the backend's network list shows only active and inactive dealers unless a status is asked for
  today         the India calendar day
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct, _person, _top

# ---- the dealer list (GET /dealers/) ---------------------------------------------------------------

DEALER_FLAG_FIELDS = ("days_since_onboarded", "has_territory", "has_credit_limit")

PARTNER_DEALER_LIST_FIELDS: list[Any] = [
    "dealer_id", "dealer_code", "name", "network_type", "dealer_type", "status", "is_active", "deactivation_reason",
    "city", "district", "state", "tsm_territory", "primary_contact_name", "recommended_credit_limit",
    "approved_credit_limit", "credit_period", "credit_score", "risk_level", "parent_type", "parent_name", "created_at",
    *DEALER_FLAG_FIELDS,
]


def _top_n(counts: dict[str, int], n: int = 10) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n])


def add_dealer_flags(row: dict[str, Any], today) -> None:
    """days_since_onboarded  days from the onboarding date (created_at) to today
    has_territory           a territory is mapped (the backend's `unassigned` filter looks at territory_id)
    has_credit_limit        an approved credit limit above zero is set"""
    onboarded = _day(row.get("created_at"))
    row["days_since_onboarded"] = (today - onboarded).days if onboarded else None
    row["has_territory"] = row.get("territory_id") is not None
    row["has_credit_limit"] = _money(row.get("approved_credit_limit")) > 0


def add_dealer_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each dealer, and this page's counts for the tool note."""
    today = om._today()
    dealers = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_state: dict[str, int] = {}
    for r in dealers:
        add_dealer_flags(r, today)
        by_status[str(r.get("status") or "Unknown")] = by_status.get(str(r.get("status") or "Unknown"), 0) + 1
        by_type[str(r.get("network_type") or "Unknown")] = by_type.get(str(r.get("network_type") or "Unknown"), 0) + 1
        if r.get("state"):
            by_state[str(r["state"])] = by_state.get(str(r["state"]), 0) + 1
    return {"page_totals": {
        "scope": "only the dealers on this page, not every match; use rows_total for the full count",
        "dealers": len(dealers), "by_status": by_status, "by_network_type": by_type, "by_state": _top_n(by_state),
        "without_territory": sum(not r["has_territory"] for r in dealers),
        "without_credit_limit": sum(not r["has_credit_limit"] for r in dealers),
        "approved_credit_limit_total": round(sum(_money(r.get("approved_credit_limit")) for r in dealers), 2),
    }}


def dealer_matches(row: dict[str, Any], state: str | None = None, risk_level: str | None = None,
                   territory: str | None = None, no_credit_limit: bool = False) -> bool:
    """The filters the backend does not have (or has only as an exact match), applied to a row read by the scan:
    part of the state name, the risk level, part of the territory name, and no approved credit limit."""
    low = lambda v: str(v or "").strip().lower()
    return ((not state or low(state) in low(row.get("state")))
            and (not risk_level or low(risk_level) == low(row.get("risk_level")))
            and (not territory or low(territory) in low(row.get("tsm_territory")))
            and (not no_credit_limit or _money(row.get("approved_credit_limit")) <= 0))


# ---- the partner summary (GET /dealers/partner/{org_id}/summary) -----------------------------------------

PARTNER_NETWORK_SUMMARY_FIELDS: list[Any] = [
    "dealers", "sub_dealers", "retailers", "influencers", "network_entities",
    ("top_dealers", ["rank", "dealer_id", "name", "sales_volume", "growth_pct", "share_of_top_pct"]),
    "top_dealers_total_sales",
]

NETWORK_SUMMARY_DEFINITIONS = {
    "counts": "dealers, sub-dealers and retailers linked directly to the partner, whatever their status (active, inactive, "
              "pending or rejected). The dealer list shows only active and inactive ones, so the two can differ: "
              "get_network_totals counts the same ones the list shows",
    "influencers": "influencers who joined at least one of the partner's campaigns",
    "top_dealers": "ranked by total sales (net amount of all their orders, cancelled included)",
    "growth_pct": "this month against last month; 0.0 also means there were no orders last month",
}


def add_network_summary_figures(records: list[Any]) -> dict[str, Any]:
    """network_entities       dealers + sub-dealers + retailers
    top_dealers[].rank        position by sales
    top_dealers[].share_of_top_pct   the dealer's share of the listed dealers' sales
    top_dealers_total_sales   sales of the listed dealers together"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    count = lambda k: int(_money(record.get(k)))
    record["network_entities"] = count("dealers") + count("sub_dealers") + count("retailers")
    top = [t for t in (record.get("top_dealers") or []) if isinstance(t, dict)]
    total = sum(_money(t.get("sales_volume")) for t in top)
    for i, t in enumerate(top, start=1):
        t["rank"], t["share_of_top_pct"] = i, _pct(_money(t.get("sales_volume")), total)
    record["top_dealers_total_sales"] = round(total, 2)
    return {"definitions": NETWORK_SUMMARY_DEFINITIONS}


# ---- states (GET /dealers/network-map/state-distribution) -------------------------------------------------

STATE_COUNT_KEYS = ("dealer_count", "sub_dealer_count", "retailer_count")

PARTNER_STATE_DISTRIBUTION_FIELDS: list[Any] = [
    "network_type",
    ("summary", ["total_network_count", "states_with_network", "max_state_count", "unmatched_count"]),
    ("states", ["rank", "state_id", "state_name", "dealer_count", "sub_dealer_count", "retailer_count", "total_count", "share_pct"]),
    "top_state",
]


def merge_state_distributions(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """One distribution from the three tiers' own answers (the backend mixes in platform-wide FPOs when no tier is asked
    for, so the tool asks for each tier and adds them up here)."""
    states: dict[str, dict[str, Any]] = {}
    unmatched = 0
    for part in parts:
        unmatched += int(_money((part.get("summary") or {}).get("unmatched_count")))
        for s in part.get("states") or []:
            if not isinstance(s, dict):
                continue
            g = states.setdefault(s.get("state_id"), {"state_id": s.get("state_id"), "state_name": s.get("state_name"),
                                                      **{k: 0 for k in STATE_COUNT_KEYS}})
            for k in STATE_COUNT_KEYS:
                g[k] += int(_money(s.get(k)))
    rows = list(states.values())
    for g in rows:
        g["total_count"] = sum(g[k] for k in STATE_COUNT_KEYS)
    total = sum(g["total_count"] for g in rows)
    return {"network_type": "all", "states": rows,
            "summary": {"total_network_count": total, "states_with_network": sum(g["total_count"] > 0 for g in rows),
                        "max_state_count": max((g["total_count"] for g in rows), default=0), "unmatched_count": unmatched}}


def add_state_distribution_figures(records: list[Any]) -> dict[str, Any]:
    """Keep the states that have a network (the backend lists every state, most with zero), rank them, and give each its
    share of the whole network.

    rank        1 is the state with the most entities
    share_pct   the state's share of all entities in the network
    top_state   the state with the most entities (ties: the first by name)"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    states = [s for s in (record.get("states") or []) if isinstance(s, dict)]
    live = sorted((s for s in states if _money(s.get("total_count")) > 0), key=lambda s: (-_money(s.get("total_count")), str(s.get("state_name"))))
    total = sum(_money(s.get("total_count")) for s in live)
    for i, s in enumerate(live, start=1):
        s["rank"], s["share_pct"] = i, _pct(_money(s.get("total_count")), total)
    record["states"] = live
    record["top_state"] = {"state_name": live[0].get("state_name"), "total_count": live[0].get("total_count")} if live else None
    return {"scope": "only states with at least one entity are listed; the backend lists every state, including the empty ones"}


# ---- entities in a state (GET /dealers/network-map/entities) -----------------------------------------------

PARTNER_STATE_ENTITY_FIELDS: list[Any] = [
    "id", "name", "network_type", "status", "city", "territory", "code", "contact_name", "onboarded_at",
    "days_since_onboarded",
]


def add_state_entity_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    entities = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_city: dict[str, int] = {}
    for r in entities:
        onboarded = _day(r.get("onboarded_at"))
        r["days_since_onboarded"] = (today - onboarded).days if onboarded else None
        by_status[str(r.get("status") or "Unknown")] = by_status.get(str(r.get("status") or "Unknown"), 0) + 1
        by_type[str(r.get("network_type") or "Unknown")] = by_type.get(str(r.get("network_type") or "Unknown"), 0) + 1
        if r.get("city"):
            by_city[str(r["city"])] = by_city.get(str(r["city"]), 0) + 1
    return {"page_totals": {
        "scope": "only the entities on this page, not every match; use rows_total for the full count",
        "entities": len(entities), "by_status": by_status, "by_network_type": by_type, "by_city": _top_n(by_city),
    }}


# ---- portal login users (GET /dealers/network-users) ------------------------------------------------------

# email and mobile are masked to their last characters by the trimmer, as before.
PARTNER_NETWORK_USER_FIELDS: list[Any] = [
    "name", "email", "mobile", "role", "is_active", "status", "network_type", "dealer_name", "dealer_code",
]


def make_user_figures(role: str | None = None, active_only: bool = False):
    """add_user_figures with the two filters the route does not have (role, and active users only), applied to the rows
    in place before the counts."""
    def add_user_figures(rows: list[Any]) -> dict[str, Any]:
        low = lambda v: str(v or "").strip().lower()
        rows[:] = [r for r in rows if isinstance(r, dict) and (not role or low(role) in low(r.get("role")))
                   and (not active_only or r.get("is_active"))]
        by_role: dict[str, int] = {}
        by_type: dict[str, int] = {}
        for r in rows:
            by_role[str(r.get("role") or "Unknown")] = by_role.get(str(r.get("role") or "Unknown"), 0) + 1
            by_type[str(r.get("network_type") or "Unknown")] = by_type.get(str(r.get("network_type") or "Unknown"), 0) + 1
        return {"totals": {
            "users": len(rows), "active": sum(bool(r.get("is_active")) for r in rows), "by_role": _top_n(by_role),
            "by_network_type": by_type, "dealers_with_users": len({r.get("dealer_code") for r in rows if r.get("dealer_code")}),
            "note": "the backend returns every user at once, so these are over all of them (no paging); email and mobile are masked",
        }}
    return add_user_figures


# ---- the dealer audit log (GET /dealers/audit-logs) -------------------------------------------------------

PARTNER_DEALER_AUDIT_FIELDS: list[Any] = [
    "dealer_code", "dealer_name", "action", "action_label", "description", "performed_by", "performed_by_role",
    "created_at", "created_on", "days_ago",
]


def add_dealer_audit_figures(rows: list[Any]) -> dict[str, Any]:
    """created_on and days_ago on each entry, the name (not an object) in performed_by, and this page's counts."""
    today = om._today()
    entries = [r for r in rows if isinstance(r, dict)]
    by_action: dict[str, int] = {}
    by_person: dict[str, int] = {}
    by_role: dict[str, int] = {}
    dealers: set[str] = set()
    days = []
    for r in entries:
        happened = _day(r.get("created_at"))
        r["performed_by"] = _person(r.get("performed_by")) or "-"
        r["created_on"] = happened.isoformat() if happened else None
        r["days_ago"] = (today - happened).days if happened else None
        if happened:
            days.append(happened)
        if r.get("dealer_code") or r.get("dealer_name"):
            dealers.add(str(r.get("dealer_code") or r.get("dealer_name")))
        for counts, key in ((by_action, r.get("action_label") or r.get("action")), (by_role, r.get("performed_by_role")),
                            (by_person, None if r["performed_by"] == "-" else r["performed_by"])):
            if key:
                counts[str(key)] = counts.get(str(key), 0) + 1
    return {"page_totals": {
        "scope": "only the entries on this page, not every match; use rows_total for the full count",
        "entries": len(entries), "dealers_touched": len(dealers), "by_action": _top_n(by_action), "by_person": _top_n(by_person),
        "by_role": _top_n(by_role), "newest_on": max(days).isoformat() if days else None, "oldest_on": min(days).isoformat() if days else None,
    }}


# ---- onboarding requests (GET /dealer/approvals/list) -----------------------------------------------------

ONBOARDING_FIELDS: list[Any] = [
    "onboarding_id", "dealer_name", "dealer_code", "partner_type", "requested_date", "territory", "onboard_type",
    "rejected_date", "steps_done", "steps_total", "current_step", "progress_pct", "days_waiting", "days_since_rejected",
]


def _display_date(value: Any):
    """The backend formats these dates as '05 Nov 2026'."""
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:11].strip() if fmt == "%d %b %Y" else text[:10], fmt).date()
        except ValueError:
            continue
    return _day(text)


def add_onboarding_figures(rows: list[Any]) -> dict[str, Any]:
    """Each request's progress and how long it has waited, from the step dots and the dates.

    steps_done / steps_total / current_step   from the step dots (under review only); current_step counts from 1
    progress_pct         steps done as a share of all steps
    days_waiting         days since the request was submitted (still under review)
    days_since_rejected  days since a rejected request was turned down"""
    today = om._today()
    requests = [r for r in rows if isinstance(r, dict)]
    by_type: dict[str, int] = {}
    waits: list[int] = []
    for r in requests:
        dots = [d for d in (r.get("steps") or []) if isinstance(d, str)]
        done = dots.count("done")
        total = len(dots)
        r["steps_done"], r["steps_total"] = (done, total) if dots else (None, None)
        r["current_step"] = (dots.index("current") + 1) if "current" in dots else None
        r["progress_pct"] = _pct(done, total) if total else None
        asked, rejected = _display_date(r.get("requested_date")), _display_date(r.get("rejected_date"))
        r["days_waiting"] = (today - asked).days if asked and not rejected and dots else None
        r["days_since_rejected"] = (today - rejected).days if rejected else None
        if r["days_waiting"] is not None:
            waits.append(r["days_waiting"])
        by_type[str(r.get("partner_type") or "Unknown")] = by_type.get(str(r.get("partner_type") or "Unknown"), 0) + 1
    return {"page_totals": {
        "scope": "only the requests on this page, not every match; use rows_total for the full count",
        "requests": len(requests), "by_partner_type": by_type,
        "longest_wait_days": max(waits, default=None), "avg_wait_days": round(sum(waits) / len(waits), 1) if waits else None,
    }}
