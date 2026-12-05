"""What the dealer's own-network tools return, and the figures worked out for them (DLR008).

The dealer's network is its direct children: sub-dealers, and the retailers that report straight to it (the backend's
`sub-dealer-summary` lists either tier, or both comma-separated). A row from the backend carries the child's mobile and
email: neither is kept. Each child shows a display status worked out by the backend: Active, Inactive, Rejected or Pending
(a child that never cleared onboarding). Everything left out is listed in
tasks/2026-12-01/dealer-network-dlr008/.

Rules used here:
  pending       the child is still going through onboarding (display status Pending)
  days_pending  for a pending child, days since it was submitted (else since it was created)
  today         the India calendar day
Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import _day, _money, _pct, _person, _today, _top

_TOP = 10
FLAG_FIELDS = ("days_since_onboarded", "days_pending", "has_territory")
CHILD_KEPT = ["dealer_code", "name", "network_type", "primary_contact_name", "territory", "status", "submitted_at",
              "created_at"]
CHILD_LIST_FIELDS: list[Any] = [*CHILD_KEPT, *FLAG_FIELDS]
# dealer_id stays in the scan: the sub-dealer-summary id is what the model passes to the other tools.
CHILD_SCAN_FIELDS: list[Any] = ["dealer_id", *CHILD_KEPT]
CHILD_ID_LIST_FIELDS: list[Any] = ["dealer_id", *CHILD_LIST_FIELDS]

REQUEST_KEPT = ["requester_name", "business_name", "territory", "status", "remarks", "requested_at"]
REQUEST_FLAG_FIELDS = ("is_pending", "days_since_requested")
REQUEST_LIST_FIELDS: list[Any] = [*REQUEST_KEPT, *REQUEST_FLAG_FIELDS]

SUMMARY_FIELDS: list[Any] = [
    "sub_dealers", "retailers", "network_entities",
    ("top_sub_dealers", ["rank", "dealer_id", "name", "sales_volume", "growth_pct", "share_of_top_pct"]),
    "top_sales_total",
]
SUMMARY_DEFINITIONS = {
    "counts": "sub-dealers linked directly to the dealer, and the retailers under those sub-dealers (retailers that "
              "report straight to the dealer are not in this count: list_my_sub_dealers with network_type Retailer "
              "shows them). Every status is counted, so pending and rejected ones are in it",
    "top_sub_dealers": "the five highest by total purchases (net amount of all their orders, cancelled ones included)",
    "growth_pct": "this month against last month; 0.0 also means there were no orders last month",
}


def _count(rows: list[dict[str, Any]], key: str, missing: str = "Not set") -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(r.get(key) or missing)
        out[k] = out.get(k, 0) + 1
    return out


def add_child_flags(row: dict[str, Any], today) -> None:
    """days_since_onboarded  days since the child record was created
    days_pending            for a Pending child, days since it was submitted (created when never submitted); else empty
    has_territory           a territory is set"""
    created, submitted = _day(row.get("created_at")), _day(row.get("submitted_at"))
    since = submitted or created
    row["days_since_onboarded"] = (today - created).days if created else None
    row["days_pending"] = (today - since).days if str(row.get("status")) == "Pending" and since else None
    row["has_territory"] = bool(row.get("territory"))


def add_child_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each child, and this page's counts for the tool note."""
    today = _today()
    kids = [r for r in rows if isinstance(r, dict)]
    for r in kids:
        add_child_flags(r, today)
    pend = [r["days_pending"] for r in kids if r["days_pending"] is not None]
    return {"page_totals": {
        "scope": "only the children on this page, not every match; use rows_total for the full count and data.counts "
                 "for the counts by status",
        "children": len(kids), "by_status": _count(kids, "status", "Unknown"), "by_network_type": _count(kids, "network_type", "Unknown"),
        "by_territory": _top(_count(kids, "territory"), _TOP), "without_territory": sum(not r["has_territory"] for r in kids),
        "pending": len(pend), "longest_pending_days": max(pend) if pend else None,
    }}


def child_matches(row: dict[str, Any], territory: str | None = None, pending_over_days: int | None = None) -> bool:
    """The filters the backend does not have, applied to a row read by the scan: part of the territory name, and
    pending for more than this many days."""
    if territory and territory.strip().lower() not in str(row.get("territory") or "").lower():
        return False
    if pending_over_days is not None:
        probe = dict(row)
        add_child_flags(probe, _today())
        return probe["days_pending"] is not None and probe["days_pending"] > pending_over_days
    return True


def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    """network_entities          sub-dealers + retailers under them
    top_sub_dealers[].rank       position by purchases
    top_sub_dealers[].share_of_top_pct   the child's share of the listed children's purchases
    top_sales_total              purchases of the listed children together"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    record["network_entities"] = int(_money(record.get("sub_dealers"))) + int(_money(record.get("retailers")))
    top = [t for t in (record.get("top_sub_dealers") or []) if isinstance(t, dict)]
    total = sum(_money(t.get("sales_volume")) for t in top)
    for i, t in enumerate(top, start=1):
        t["rank"], t["share_of_top_pct"] = i, _pct(_money(t.get("sales_volume")), total)
    record["top_sales_total"] = round(total, 2)
    return {"definitions": SUMMARY_DEFINITIONS}


def add_request_flags(row: dict[str, Any], today) -> None:
    """is_pending            the request has not been decided
    days_since_requested   days since the request was made"""
    asked = _day(row.get("requested_at"))
    row["is_pending"] = str(row.get("status") or "").strip().upper() in ("PENDING", "SUBMITTED", "")
    row["days_since_requested"] = (today - asked).days if asked else None
    row["requester_name"] = _person(row.get("requester_name"))


def add_request_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = _today()
    reqs = [r for r in rows if isinstance(r, dict)]
    for r in reqs:
        add_request_flags(r, today)
    waiting = [r["days_since_requested"] for r in reqs if r["is_pending"] and r["days_since_requested"] is not None]
    return {"page_totals": {
        "requests": len(reqs), "pending": sum(r["is_pending"] for r in reqs),
        "by_status": _count(reqs, "status", "Unknown"), "oldest_pending_days": max(waiting) if waiting else None,
    }}


def summarise_children(rows: list[dict[str, Any]], today=None) -> dict[str, Any]:
    """Everything get_my_network_totals reports for the children it read."""
    today = today or _today()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_child_flags(probe, today)
        flagged.append(probe)
    created = [d for d in (_day(r.get("created_at")) for r in flagged) if d]
    by_month: dict[str, int] = {}
    for d in created:
        by_month[d.strftime("%Y-%m")] = by_month.get(d.strftime("%Y-%m"), 0) + 1
    pend = [r for r in flagged if r["days_pending"] is not None]
    pend.sort(key=lambda r: -r["days_pending"])
    tier_status: dict[str, dict[str, int]] = {}
    for r in flagged:
        t = tier_status.setdefault(str(r.get("network_type") or "Unknown"), {})
        t[str(r.get("status") or "Unknown")] = t.get(str(r.get("status") or "Unknown"), 0) + 1
    return {
        "children": len(flagged), "by_status": _count(flagged, "status", "Unknown"),
        "by_network_type": _count(flagged, "network_type", "Unknown"), "by_tier_and_status": tier_status,
        "territory": {"with_territory": sum(r["has_territory"] for r in flagged),
                      "without_territory": sum(not r["has_territory"] for r in flagged),
                      "by_territory": _top(_count([r for r in flagged if r["has_territory"]], "territory"), _TOP)},
        "onboarding": {"new_last_30_days": sum((today - d).days <= 30 for d in created),
                       "new_last_90_days": sum((today - d).days <= 90 for d in created),
                       "by_month": dict(sorted(by_month.items())[-12:]),
                       "latest_created_on": max(created).isoformat() if created else None},
        "pending": {"count": len(pend), "over_30_days": sum(r["days_pending"] > 30 for r in pend),
                    "longest_days": pend[0]["days_pending"] if pend else None,
                    "oldest": [{"name": r.get("name"), "network_type": r.get("network_type"), "days_pending": r["days_pending"]}
                               for r in pend[:5]]},
    }


def summarise_requests(rows: list[dict[str, Any]], today=None) -> dict[str, Any]:
    today = today or _today()
    flagged: list[dict[str, Any]] = []
    for r in rows:
        probe = dict(r)
        add_request_flags(probe, today)
        flagged.append(probe)
    pend = sorted((r for r in flagged if r["is_pending"] and r["days_since_requested"] is not None),
                  key=lambda r: -r["days_since_requested"])
    return {"requests": len(flagged), "by_status": _count(flagged, "status", "Unknown"), "pending": len(pend),
            "oldest_pending": [{"business_name": r.get("business_name"), "requester_name": r["requester_name"],
                                "days_waiting": r["days_since_requested"]} for r in pend[:5]],
            "by_territory": _top(_count(flagged, "territory"), _TOP)}
