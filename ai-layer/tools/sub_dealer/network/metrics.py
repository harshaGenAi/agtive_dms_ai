"""What the sub-dealer network tools return, and the figures worked out for them (SDL004).

A sub-dealer's network is its retailers. The routes are the dealer's (dealer_service/router.py: `sub-dealer-summary` and
`{id}/network-summary`, one tier down: service.py:get_sub_dealer_summary, get_dealer_network_summary), so the child fields, the
flags and the totals come from tools/dealer/dealer_network_metrics.py. What is redone here: the child's contact name is cut to a
name (it may arrive as an object), and the network summary, which for a sub-dealer has no sub-dealers (the backend sends
sub_dealers: 0 and files the top retailers under the key `top_sub_dealers`).

Each child shows a display status worked out by the backend: Active, Inactive, Rejected or Pending (still in onboarding). A child
row carries the child's mobile and email: neither is kept. Everything left out is listed in
tasks/2026-12-04/sub_dealer-network-sdl004/. Nothing here calls the backend.
"""
from __future__ import annotations

from typing import Any

from tools.dealer.network import metrics as dm
from tools.partner.orders.metrics import _money, _pct, _person

CHILD_LIST_FIELDS: list[Any] = dm.CHILD_ID_LIST_FIELDS
CHILD_SCAN_FIELDS: list[Any] = dm.CHILD_SCAN_FIELDS
child_matches = dm.child_matches

SUMMARY_FIELDS: list[Any] = [
    "retailers",
    ("top_retailers", ["rank", "dealer_id", "name", "sales_volume", "growth_pct", "share_of_top_pct"]),
    "top_sales_total",
]
SUMMARY_DEFINITIONS = {
    "retailers": "retailers linked directly to the sub-dealer (every status, so pending and rejected ones are in it)",
    "top_retailers": "the five highest by total purchases (net amount of all their orders, cancelled ones included)",
    "growth_pct": "this month against last month; 0.0 also means there were no orders last month",
}


def add_child_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Contact name cut to a name, then the dealer flags (days_since_onboarded, days_pending, has_territory) and page totals."""
    for r in rows:
        if isinstance(r, dict) and "primary_contact_name" in r:
            r["primary_contact_name"] = _person(r.get("primary_contact_name"))
    return dm.add_child_list_figures(rows)


def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    """The top list renamed top_retailers, each with rank and share_of_top_pct; top_sales_total; sub_dealers dropped (always 0
    for a sub-dealer). Reads either key, the backend's `top_sub_dealers` or `top_retailers`."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    top_raw = record.pop("top_sub_dealers", None)
    top_raw = top_raw if top_raw is not None else record.get("top_retailers")
    top = [t for t in (top_raw or []) if isinstance(t, dict)] if isinstance(top_raw, list) else []
    total = sum(_money(t.get("sales_volume")) for t in top)
    for i, t in enumerate(top, start=1):
        t["rank"], t["share_of_top_pct"] = i, _pct(_money(t.get("sales_volume")), total)
    record["top_retailers"] = top
    record["top_sales_total"] = round(total, 2)
    record.setdefault("retailers", 0)
    return {"definitions": SUMMARY_DEFINITIONS}


def summarise_children(rows: list[dict[str, Any]], today=None) -> dict[str, Any]:
    """Everything get_sub_dealer_network_totals reports for the retailers it read."""
    return dm.summarise_children(rows, today)
