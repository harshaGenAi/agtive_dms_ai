"""What the influencer farmer-roster tools return, and the figures worked out for them (influencer_service /influencer/farmers).

The backend row for a roster farmer has 12 keys: the farmer's `mobile` and a formatted copy of it in `phone`, a duplicate of
the join date (`onboardedAt`) and the usual name, code, village, location, land, status and source. Every answer here is rebuilt
from a whitelist (built on the FPO roster helper, which has the same row shape), so no phone number reaches the model whatever
the deployed backend sends. The farmer is identified by name and farmer code only; farmer_id is kept because the order tools
take it as a filter.
Worked out here: state (split from `location`), days since onboarded, is_new (joined in the last 30 days) and the totals of
influencer_farmers_totals.py. Every helper tolerates a missing or odd shape.
The fields left out, and why, are in tasks/2026-12-04/influencer-farmers-inffarmers/.
"""
from __future__ import annotations

from typing import Any

from ..fpo.fpo_members_metrics import _day_iso, _rows, farmer_row
from ..fpo.fpo_profile_metrics import _record, _replace, _text

ROW_FIELDS: list[Any] = ["farmer_id", "name", "display_id", "village", "state", "land_area_acres", "status", "source", "onboarded_on",
                         "days_since_onboarded", "is_new"]
SUMMARY_FIELDS: list[Any] = ["total_farmers", "farmers_onboarded_this_month", "new_in_last_24_hours", "recent_onboards", "means"]
_KEEP = ("farmer_id", "name", "display_id", "village", "state", "land_area_acres", "status", "onboarded_on", "days_since_onboarded",
         "is_new")


def roster_row(raw: dict[str, Any]) -> dict[str, Any]:
    """One roster farmer as a slim row: name, farmer code, village, state, land, status, source and when onboarded."""
    base = farmer_row(raw, "farmer")
    row = {k: base.get(k) for k in _KEEP}
    row["source"] = _text(raw.get("source"))
    return row


def add_roster_figures(rows: list[Any]) -> dict[str, Any]:
    """Rebuild each roster row as a slim one, in place, and give this page's counts for the tool note."""
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [roster_row(r) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the farmers on this page, not every match; use rows_total for the full count",
                            "farmers": len(slim), "new_in_last_30_days": sum(bool(r["is_new"]) for r in slim),
                            "acres": round(sum(r["land_area_acres"] or 0 for r in slim), 2)}}


def _num(rec: dict[str, Any], key: str):
    value = rec.get(key)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def add_summary_figures(rows: list[Any]) -> dict[str, Any]:
    """The hub summary with the recent farmers by name and farmer code only, and the count of the last 24 hours."""
    rec = _record(rows)
    if rec is None:
        return {}
    recent = [{"farmer_id": _text(r.get("userId")), "name": _text(r.get("name")), "display_id": _text(r.get("displayUserId")),
               "onboarded_on": _day_iso(r.get("onboardedOn"))} for r in _rows(rec.get("recentOnboards"))]
    return _replace(rec, {
        "total_farmers": _num(rec, "totalFarmers"), "farmers_onboarded_this_month": _num(rec, "farmersOnboardedThisMonth"),
        "new_in_last_24_hours": len(recent), "recent_onboards": recent,
        "means": "recent_onboards covers the last 24 hours only (at most 10); get_influencer_farmer_totals has new farmers in the "
                 "last 7 and 30 days, by month, by village and the land they hold"})


def village_matches(row: dict[str, Any], village: str | None) -> bool:
    needle = (village or "").strip().lower()
    return not needle or needle in str(row.get("village") or "").lower()
