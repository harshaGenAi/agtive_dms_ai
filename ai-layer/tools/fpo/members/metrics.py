"""What the FPO member tools return, and the figures worked out for them (fpo_service /fpo/farmers, /fpo/farmer-groups routes).

The backend row for a member farmer has 13 keys, two of them duplicates and two of them phone numbers (mobile, phone); a join
request adds the farmer's email; the single-farmer route returns about 90 keys (phone, email, Aadhaar, PAN, bank, documents,
GPS...). Every answer here is rebuilt from a whitelist, so no phone, email, PAN, Aadhaar, bank or document detail reaches the
model, whatever the deployed backend sends. Only the farmer's name and farmer code identify a person.

Worked out here: the group name and code behind a group id, days since a farmer joined (or since a request was made), whether a
member is new, land per group, and every total of fpo_members_totals.py. Every helper tolerates a missing or odd shape.
The fields left out, and why, are in tasks/2026-12-04/fpo-members-fpomembers/.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from tools.farmer.profile.metrics import crop_summary, land_summary, slim_crops, slim_land
from tools.partner.orders import metrics as om
from tools.fpo.profile.metrics import _flag, _num, _record, _replace, _text

NEW_DAYS = 30
WAITING_DAYS = 7

FARMER_ROW_FIELDS: list[Any] = ["farmer_id", "name", "display_id", "village", "state", "land_area_acres", "in_group", "group_code",
                                "group_name", "status", "onboarded_on", "days_since_onboarded", "is_new"]
REQUEST_ROW_FIELDS: list[Any] = ["farmer_id", "name", "display_id", "village", "state", "land_area_acres", "source", "requested_on",
                                 "days_waiting", "waiting_over_7_days"]
MEMBER_ROW_FIELDS: list[Any] = ["farmer_id", "name", "display_id", "village", "state", "land_area_acres", "status", "onboarded_on",
                                "days_since_onboarded", "is_new", "added_to_group_on"]
GROUP_ROW_FIELDS: list[Any] = ["group_code", "name", "status", "leader", "member_count", "land_acres", "avg_acres_per_member",
                               "created_on", "days_since_created", "is_empty"]
GROUP_FIELDS: list[Any] = ["group_code", "name", "status", "leader", "member_count", "created_on", "days_since_created", "is_empty"]
SUMMARY_FIELDS: list[Any] = ["total_farmers", "total_groups", "farmers_in_groups", "farmers_not_in_group", "pct_in_groups",
                             "groups_created_this_month", "new_in_last_24_hours", "recent_onboards", "pending_join_requests",
                             "means"]
DETAIL_FIELDS: list[Any] = ["name", "display_id", "gender", "age_years", "account_status", "kyc_status", "registered_on",
                            "address", "language", "onboarding_completed", "preferred_dealer", "services_interested",
                            "bank_detail_status", "kyc_progress", "farm_summary", "land_holdings", "crop_details", "land_summary",
                            "crop_summary"]


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _day_iso(value: Any) -> str | None:
    day = om._day(value)
    return day.isoformat() if day else None


def _days_ago(value: Any) -> int | None:
    day = om._day(value)
    return (om._today() - day).days if day else None


def _state_of(village: str | None, location: str | None) -> str | None:
    """The backend gives 'village, state' as one text; the state is what follows the village."""
    if not location:
        return None
    if village and location.startswith(village):
        rest = location[len(village):].lstrip(", ").strip()
        return rest or None
    return None if village else location


def farmer_row(raw: dict[str, Any], kind: str = "farmer", groups: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """One member, join request or group member as a slim row. `groups` maps a group id to its code and name."""
    gid = _text(raw.get("groupId"))
    group = (groups or {}).get(gid or "") or {}
    village, location = _text(raw.get("village")), _text(raw.get("location"))
    joined = raw.get("onboardedOn") or raw.get("onboardedAt")
    days = _days_ago(joined)
    row: dict[str, Any] = {
        "farmer_id": _text(raw.get("farmerId")), "name": _text(raw.get("name")),
        "display_id": _text(raw.get("displayId")) or _text(raw.get("fpoCode")), "village": village,
        "state": _text(raw.get("state")) or _state_of(village, location), "land_area_acres": _num(raw.get("landAreaAcres")),
        "group_id": gid, "in_group": gid is not None, "group_code": group.get("code"), "group_name": group.get("name"),
        "status": _text(raw.get("status")), "onboarded_on": _day_iso(joined), "days_since_onboarded": days,
        "is_new": days is not None and days <= NEW_DAYS,
    }
    if kind == "request":
        asked = raw.get("requestedAt") or joined
        row.update(requested_on=_day_iso(asked), days_waiting=_days_ago(asked), source=_text(raw.get("source")))
        row["waiting_over_7_days"] = row["days_waiting"] is not None and row["days_waiting"] > WAITING_DAYS
    if kind == "member":
        row["added_to_group_on"] = _day_iso(raw.get("addedToGroupAt"))
    return row


def group_row(raw: dict[str, Any]) -> dict[str, Any]:
    count = raw.get("memberCount") if raw.get("memberCount") is not None else raw.get("totalMembers")
    count = int(count) if isinstance(count, (int, float)) and not isinstance(count, bool) else None
    land = _num(raw.get("totalLandAreaAcres"))
    created = raw.get("createdAt")
    return {
        "group_id": _text(raw.get("groupId")), "group_code": _text(raw.get("displayGroupId")), "name": _text(raw.get("name")),
        "status": _text(raw.get("status")), "leader": _text(raw.get("leader")), "member_count": count, "land_acres": land,
        "avg_acres_per_member": round(land / count, 2) if land and count else None, "created_on": _day_iso(created),
        "days_since_created": _days_ago(created), "is_empty": count == 0,
    }


def group_lookup(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["group_id"]: {"code": r.get("group_code"), "name": r.get("name")} for r in rows if r.get("group_id")}


def _total(rec: dict[str, Any], count: int) -> tuple[int, dict[str, Any]]:
    pag = rec.get("pagination") if isinstance(rec.get("pagination"), dict) else {}
    total = pag.get("totalCount")
    total = int(total) if isinstance(total, (int, float)) and not isinstance(total, bool) else count
    return total, {"page": pag.get("page"), "total_pages": pag.get("totalPages")}


def make_rows_enrich(key: str, kind: str, groups: dict[str, dict[str, Any]] | None = None) -> Callable[[list[Any]], dict[str, Any]]:
    """Enrich for the {farmers|requests|members: [...], pagination: {...}} answers. The record becomes {key: slim rows, total,
    page, total_pages}; the note gets rows_shown and rows_total."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        rec = _record(rows)
        if rec is None:
            return {}
        out = [farmer_row(r, kind, groups) for r in _rows(rec.get(key))]
        total, page = _total(rec, len(out))
        _replace(rec, {key: out, "total": total, **page})
        return {"rows_shown": len(out), "rows_total": total}
    return enrich


def add_group_list_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    out = [group_row(r) for r in _rows(rec.get("groups"))]
    total, page = _total(rec, len(out))
    _replace(rec, {
        "groups": out, "total": total, **page, "total_groups": rec.get("totalGroups"),
        "farmers_in_groups": rec.get("totalFarmersInGroups"), "groups_created_this_month": rec.get("groupsCreatedThisMonth"),
        "page_land_acres": round(sum(g["land_acres"] or 0 for g in out), 2), "page_members": sum(g["member_count"] or 0 for g in out),
    })
    return {"rows_shown": len(out), "rows_total": total}


def add_group_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    return _replace(rec, {k: v for k, v in group_row(rec).items() if k in GROUP_FIELDS})


def add_summary_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    num = lambda k: rec.get(k) if isinstance(rec.get(k), (int, float)) and not isinstance(rec.get(k), bool) else None  # noqa: E731
    total, in_groups = num("totalFarmers"), num("totalFarmersInGroups")
    recent = [{"name": _text(r.get("name")), "display_id": _text(r.get("displayUserId")), "onboarded_on": _day_iso(r.get("onboardedOn"))}
              for r in _rows(rec.get("recentOnboards"))]
    return _replace(rec, {
        "total_farmers": total, "total_groups": num("totalFarmerGroups"), "farmers_in_groups": in_groups,
        "farmers_not_in_group": max(total - in_groups, 0) if total is not None and in_groups is not None else None,
        "pct_in_groups": om._pct(in_groups, total) if total and in_groups is not None else None,
        "groups_created_this_month": num("groupsCreatedThisMonth"), "new_in_last_24_hours": len(recent), "recent_onboards": recent,
        "means": "total_groups counts active groups only; recent_onboards covers the last 24 hours (at most 10); "
                 "get_my_fpo_member_totals has new members this month and by month",
    })


def add_detail_figures(rows: list[Any]) -> dict[str, Any]:
    """One member's full record rebuilt as a slim profile: no phone, email, PAN, Aadhaar, bank, ids, GPS or document links."""
    rec = _record(rows)
    if rec is None:
        return {}
    land, crops = slim_land(rec.get("land_holdings")), slim_crops(rec.get("crop_details"))
    bank = rec.get("bank_detail") if isinstance(rec.get("bank_detail"), dict) else None
    history = rec.get("statusHistory") if isinstance(rec.get("statusHistory"), dict) else {}
    dob = om._day(rec.get("date_of_birth"))
    today = om._today()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day)) if dob and dob <= today else None
    dealer = rec.get("mapped_dealer_name")
    stages = [{"stage": _text(s.get("stage")), "completed": bool(s.get("completed")), "on": _day_iso(s.get("at"))}
              for s in _rows(history.get("stages"))]
    totals = land_summary(land)
    return _replace(rec, {
        "name": _text(rec.get("name")), "display_id": _text(rec.get("display_user_id")), "gender": _text(rec.get("gender")),
        "age_years": age, "account_status": _text(rec.get("account_status")), "kyc_status": _text(rec.get("kyc_status")),
        "registered_on": _day_iso(rec.get("created_at")),
        "address": {"village": _text(rec.get("address")), "city": _text(rec.get("city")), "state": _text(rec.get("state")),
                    "pincode": _text(rec.get("pincode"))},
        "language": _text(rec.get("language_preferred")), "onboarding_completed": rec.get("onboarding_completed"),
        "preferred_dealer": _text(dealer), "services_interested": rec.get("services_interested")
        if isinstance(rec.get("services_interested"), (list, str)) else None,
        "bank_detail_status": {"on_file": bank is not None, "account_verified": bool(bank.get("account_verified")) if bank else None,
                               "note": "bank details themselves are never returned"},
        "kyc_progress": {"current_stage": _text(history.get("currentStage")), "stages": stages,
                         "documents_submitted": history.get("documentsSubmitted"), "documents_verified": history.get("documentsVerified"),
                         "documents_rejected": history.get("documentsRejected")} if history else None,
        "farm_summary": {"parcels": len(land), "total_acres": totals["total_acres"], "crops_count": len(crops),
                         "crop_names": sorted({c["crop"] for c in crops if c["crop"]})},
        "land_holdings": land, "crop_details": crops, "land_summary": totals, "crop_summary": crop_summary(crops),
    })


def village_matches(row: dict[str, Any], village: str | None) -> bool:
    return not village or village.strip().lower() in str(row.get("village") or "").lower()


def month_key(day: date) -> str:
    return day.strftime("%Y-%m")
