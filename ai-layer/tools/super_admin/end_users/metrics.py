"""What the Super Admin end-user tools return, and the figures worked out for them (user_service /users/end-users/*).

End users are consumers: farmers, FPOs and influencers who signed up on the mobile app. The routes are platform-wide (no org
filter) and Super Admin only, but they send far more than a question needs: the list rows are the raw user table row (password
hash, 2FA flags, email, mobile, internal ids), the detail adds Aadhaar and PAN numbers and documents, the full address, GPS, bank
accounts, land records and the FPO's signatories (each with mobile and email), the activity detail lists every participant's
mobile, and the order route logs a product-history row on every read. Every answer is rebuilt from a whitelist here, so nothing
personal reaches the model even if the deployed backend adds keys: no phone, email, PAN, Aadhaar, bank, address block, GPS,
document link or id other than the user id (needed for the follow-up tools). Free text is masked (safe_text).
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
The fields left out, and why, are in tasks/2026-12-04/super_admin-end_users-admend_users/.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from tools.fpo.profile.metrics import _record, _replace, _text
from tools.influencer.profile.metrics import _age, _d, _has, _kyc_done, _rows
from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _money, _pct
from tools.partner.support.metrics import clean_text

DEFAULT_PAGE = 25
TOP = 10
_LONG_DIGITS = re.compile(r"(?<![\w*])\d(?:[\s-]?\d){8,}(?![\w*])")

# ---- field lists (what each tool keeps) --------------------------------------------------------------
LIST_FIELDS: list[Any] = [
    "user_id", "name", "account_status", "is_active", "deactivation_reason", "kyc_status", "kyc_complete", "needs_kyc", "state", "village",
    "is_fpo_member", "fpo_name", "mapped_dealer_name", "has_dealer", "territory_id", "member_since", "member_days"]
METRICS_FIELDS: list[Any] = [
    "total_users", "active_users", "suspended_users", "deactivated_users", "inactive_users", "active_pct", "inactive_pct",
    "pending_verification", "new_this_month", "growth_rate_pct", "activity_participation_pct", "means", "not_tracked"]
DETAIL_FIELDS: list[Any] = [
    "user_id", "display_user_id", "name", "account_status", "is_active", "deactivation_reason", "member_since", "member_days", "gender",
    "age_years", "state", "village", "kyc_status", "kyc_complete", "national_id_on_file", "tax_id_on_file", "bank_account_on_file",
    "documents_uploaded", "is_fpo_member", "fpo_name", "mapped_dealer_name", "onboarding_completed", "onboarding_step", "signup_source",
    "referral_code", "subscription_plan", "subscription_payment_status", "language_preferred", "land_parcels", "land_area",
    "crops_grown", "crop_count", "contact_person", "licenses", "certifications", "authorized_persons", "farmers_supported_count",
    "working_area", "linked_dealer", "linked_sub_dealer", "payout_method_set"]
ACTIVITY_FIELDS: list[Any] = ["activity_id", "name", "location", "date", "days_ago", "is_upcoming"]
ACTIVITY_DETAIL_FIELDS: list[Any] = [
    "activity_id", "name", "type_name", "category_name", "status", "completion_requested", "timing", "start", "end", "duration_hours",
    "days_to_start", "days_since_end", "zone", "state", "division", "territory", "cluster", "crop", "objective", "budget", "organiser",
    "organiser_designation", "target_network_types", "target_dealer_count", "target_dealers", "participants_count",
    "enrollment_deadline", "rejection_reason", "submitted_at", "approved_at", "completed_at", "collateral_items", "attachments_count",
    ("history", ["action", "actor_name", "actor_role", "remarks", "acted_on"]), "history_events", "sections", "details_available"]
REVIEW_FIELDS: list[Any] = ["product", "rating", "review", "order_number", "submitted_on"]
FEEDBACK_FIELDS: list[Any] = [
    "overall_rating", "total_reviews", "rating_distribution", "distribution_pct", "positive_pct", "negative_pct", "latest_review_on",
    "reviews_shown", ("reviews", REVIEW_FIELDS)]
GROUP_FIELDS: list[Any] = ["group_name", "leader", "members_count", "created_on", "means"]
MEMBER_FIELDS: list[Any] = ["name", "village", "is_active", "joined_on", "days_since_joined"]
ORDER_FIELDS: list[Any] = ["order_number", "status", "ordered_on", "days_since_order", "num_products", "quantity", "order_value"]
# what the scans need from each list row / order row
USER_SCAN_FIELDS: list[Any] = [
    "account_status", "is_active", "kyc_status", "state", "village", "is_fpo_member", "fpo_name", "mapped_dealer_name",
    "mapped_dealer_id", "territory_id", "created_at", "is_deleted", "status"]
ORDER_SCAN_FIELDS: list[Any] = ["sales_order_number", "status", "order_date", "num_products", "quantity", "order_value"]


# ---- small helpers -----------------------------------------------------------------------------------

def safe_text(value: Any, limit: int = 300) -> str | None:
    """Free text with contacts, PAN, GST and any long number (Aadhaar, account) masked, cut to `limit` characters."""
    if value in (None, "") or isinstance(value, (dict, list)):
        return None
    text = clean_text(value, limit * 2)[0]
    text = _LONG_DIGITS.sub("***", text or "")
    return (text[: limit - 1].rstrip() + "…") if len(text) > limit else (text or None)


def day_iso(value: Any) -> str | None:
    day = om._day(value)
    return day.isoformat() if day else None


def days_since(value: Any, today: date | None = None) -> int | None:
    day = om._day(value)
    return ((today or om._today()) - day).days if day and day <= (today or om._today()) else None


def derive_status(raw: dict[str, Any]) -> str | None:
    """The backend's account_status (active, suspended, deactivated), or worked out from the user flags when it is missing."""
    given = _text(raw.get("account_status"))
    if given:
        return given.lower()
    if "is_active" not in raw and "is_deleted" not in raw and "status" not in raw:
        return None
    if raw.get("is_deleted") or str(raw.get("status") or "").lower() == "inactive":
        return "deactivated"
    return "suspended" if raw.get("is_active") is False else "active"


def _top(counts: dict[str, int], limit: int = TOP) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit])


# ---- the list ----------------------------------------------------------------------------------------

def user_row(raw: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    today = today or om._today()
    status = derive_status(raw)
    kyc = _text(raw.get("kyc_status"))
    complete = _kyc_done(kyc)
    created = om._day(raw.get("created_at"))
    return {
        "user_id": _text(raw.get("user_id")), "name": safe_text(_text(raw.get("name")), 120), "account_status": status,
        "is_active": raw.get("is_active") if isinstance(raw.get("is_active"), bool) else None,
        "deactivation_reason": safe_text(raw.get("deactivation_reason"), 200), "kyc_status": kyc, "kyc_complete": complete,
        "needs_kyc": status == "active" and not complete, "state": _text(raw.get("state")), "village": _text(raw.get("village")),
        "is_fpo_member": raw.get("is_fpo_member") if isinstance(raw.get("is_fpo_member"), bool) else None,
        "fpo_name": _text(raw.get("fpo_name")), "mapped_dealer_name": _text(raw.get("mapped_dealer_name")),
        "has_dealer": bool(_text(raw.get("mapped_dealer_id")) or _text(raw.get("mapped_dealer_name"))),
        "territory_id": raw.get("territory_id") if isinstance(raw.get("territory_id"), int) else None,
        "member_since": created.isoformat() if created else None,
        "member_days": (today - created).days if created and created <= today else None}


def tally_users(rows: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """Counts over slim user rows: by account status and KYC status, who still needs KYC, dealer mapping, FPO members, new users."""
    today = today or om._today()
    by_status: dict[str, int] = {}
    by_kyc: dict[str, int] = {}
    for r in rows:
        by_status[r["account_status"] or "unknown"] = by_status.get(r["account_status"] or "unknown", 0) + 1
        by_kyc[r["kyc_status"] or "none"] = by_kyc.get(r["kyc_status"] or "none", 0) + 1
    return {"users": len(rows), "by_account_status": dict(sorted(by_status.items())), "by_kyc_status": dict(sorted(by_kyc.items())),
            "active_needing_kyc": sum(bool(r["needs_kyc"]) for r in rows), "with_mapped_dealer": sum(bool(r["has_dealer"]) for r in rows),
            "fpo_members": sum(bool(r["is_fpo_member"]) for r in rows),
            "joined_last_30_days": sum(1 for r in rows if r["member_days"] is not None and r["member_days"] <= 30)}


def add_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Rebuild every row in place; this page's counts go in the tool note."""
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [user_row(r) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the users on this page, not every match; use rows_total for the full count and "
                                     "admin_get_end_user_totals for counts over every user", **tally_users(slim)}}


# ---- headline metrics ----------------------------------------------------------------------------------

def _count(value: Any) -> int | None:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def add_metrics_figures(records: list[Any]) -> dict[str, Any]:
    rec = _record(records)
    if rec is None:
        return {}
    level, eng = _d(rec.get("user_level")), _d(rec.get("engagement"))
    total = _count(level.get("total_farmers", level.get("total_users")))
    susp, deact = _count(level.get("suspended_users")), _count(level.get("deactivated_users"))
    inactive = _count(level.get("inactive_users"))
    if inactive is None and susp is not None and deact is not None:
        inactive = susp + deact
    active = total - inactive if total is not None and inactive is not None else None
    asked = ["daily_active_users", "monthly_active_users", "average_orders_per_user", "average_rating", "loyalty_points_redeemed",
             "organic_ratio", "repeat_purchase_rate", "content_consumption"]
    _replace(rec, {
        "total_users": total, "active_users": active, "suspended_users": susp, "deactivated_users": deact, "inactive_users": inactive,
        "active_pct": _pct(active, total) if active is not None and total else None,
        "inactive_pct": _pct(inactive, total) if inactive is not None and total else None,
        "pending_verification": _count(level.get("pending_verification")), "new_this_month": _count(level.get("new_users_this_month")),
        "growth_rate_pct": level.get("platform_growth_rate") if isinstance(level.get("platform_growth_rate"), (int, float)) else None,
        "activity_participation_pct": eng.get("activity_participation_percent")
        if isinstance(eng.get("activity_participation_percent"), (int, float)) else None,
        "means": "total_users includes deactivated accounts and active_users = total minus suspended and deactivated; pending_verification, "
                 "new_this_month and activity_participation_pct count live (not closed) accounts only; growth_rate_pct compares new "
                 "users this month with last month (the backend shows 100 when last month had none)",
        "not_tracked": asked})
    return {}


# ---- one user ------------------------------------------------------------------------------------------

def _area_by_unit(rows: list[dict[str, Any]], unit_key: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        area = _money(r.get("area"))
        if area:
            unit = _text(r.get(unit_key)) or "unit"
            out[unit] = round(out.get(unit, 0.0) + area, 2)
    return out


def add_detail_figures(records: list[Any]) -> dict[str, Any]:
    rec = _record(records)
    if rec is None:
        return {}
    today = om._today()
    docs = _d(rec.get("documents"))
    created = om._day(rec.get("created_at") or rec.get("registration_date"))
    kyc = _text(rec.get("kyc_status"))
    holdings = _rows(rec.get("land_holdings")) or _rows(rec.get("landholding"))
    unit_key = "area_unit" if _rows(rec.get("land_holdings")) else "unit"
    crops = [c for c in (_text(r.get("crop")) for r in (_rows(rec.get("crop_details")) or _rows(rec.get("landholding")))) if c]
    crops = list(dict.fromkeys(crops))
    fpo, infl = _d(rec.get("fpo_details")), _d(rec.get("influencer_detail"))
    bank = _d(rec.get("bank_detail"))
    new: dict[str, Any] = {
        "user_id": _text(rec.get("user_id")), "display_user_id": _text(rec.get("display_user_id")),
        "name": safe_text(_text(rec.get("name")), 120), "account_status": derive_status(rec),
        "is_active": rec.get("is_active") if isinstance(rec.get("is_active"), bool) else None,
        "deactivation_reason": safe_text(rec.get("deactivation_reason"), 200),
        "member_since": created.isoformat() if created else None,
        "member_days": (today - created).days if created and created <= today else None,
        "gender": _text(rec.get("gender")), "age_years": _age(rec.get("date_of_birth"), today), "state": _text(rec.get("state")),
        "village": _text(rec.get("city")), "kyc_status": kyc, "kyc_complete": _kyc_done(kyc),
        "national_id_on_file": _has(rec.get("aadhar_number")) or _has(_d(docs.get("aadhaar")).get("number")) or _has(rec.get("aadhaar_documents")),
        "tax_id_on_file": _has(rec.get("pan_number")) or _has(_d(docs.get("pan")).get("number")) or _has(rec.get("pan_documents")),
        "bank_account_on_file": _has(bank.get("account_number")) or _has(bank.get("upi_id")) or _has(rec.get("bank_facilities_data")),
        "documents_uploaded": sum(1 for v in docs.values() if _has(v)),
        "is_fpo_member": rec.get("is_fpo_member") if isinstance(rec.get("is_fpo_member"), bool) else None,
        "fpo_name": _text(rec.get("fpo_name")), "mapped_dealer_name": _text(rec.get("mapped_dealer_name")),
        "onboarding_completed": rec.get("onboarding_completed") if isinstance(rec.get("onboarding_completed"), bool) else None,
        "onboarding_step": _text(rec.get("onboarding_step")), "signup_source": _text(rec.get("signup_source")),
        "referral_code": _text(rec.get("referral_code")), "subscription_plan": _text(rec.get("subscription_plan")),
        "subscription_payment_status": _text(rec.get("subscription_payment_status")),
        "language_preferred": _text(rec.get("language_preferred")),
        "land_parcels": len(holdings), "land_area": _area_by_unit(holdings, unit_key), "crops_grown": crops[:15], "crop_count": len(crops)}
    if fpo:
        new.update(contact_person=safe_text(_text(rec.get("contact_person")), 100), licenses=len(_rows(fpo.get("licenses"))),
                   certifications=len(_rows(fpo.get("certifications"))), authorized_persons=len(_rows(fpo.get("authorizedPersons"))))
    if infl:
        new.update(farmers_supported_count=infl.get("farmers_supported_count"), working_area=safe_text(infl.get("working_area"), 150),
                   linked_dealer=_text(infl.get("linked_dealer")), linked_sub_dealer=_text(infl.get("linked_sub_dealer")),
                   payout_method_set=_has(bank.get("payment_mode")) or _has(bank.get("upi_id")) or _has(bank.get("account_number")))
    _replace(rec, new)
    return {}


# ---- activities ----------------------------------------------------------------------------------------

def activity_row(raw: dict[str, Any], today: date) -> dict[str, Any]:
    day = om._day(raw.get("date"))
    return {"activity_id": _text(raw.get("activity_id")), "name": safe_text(raw.get("name"), 150),
            "location": safe_text(raw.get("location"), 100), "date": day.isoformat() if day else None,
            "days_ago": (today - day).days if day and day <= today else None, "is_upcoming": bool(day and day > today)}


def make_activities_enrich(limit: int):
    """All the user's activities are read (the route has no paging); totals cover all of them and `limit` rows are shown."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today = om._today()
        slim = [activity_row(r, today) for r in rows if isinstance(r, dict)]
        slim.sort(key=lambda r: r["date"] or "", reverse=True)
        years: dict[str, int] = {}
        places: dict[str, int] = {}
        for r in slim:
            years[(r["date"] or "unknown")[:4]] = years.get((r["date"] or "unknown")[:4], 0) + 1
            if r["location"]:
                places[r["location"]] = places.get(r["location"], 0) + 1
        past = [r["date"] for r in slim if r["date"] and not r["is_upcoming"]]
        rows[:] = slim[:limit]
        return {"rows_total": len(slim), "activity_totals": {
            "scope": "every activity this user took part in (matched by mobile number, so it is best effort)", "activities": len(slim),
            "upcoming": sum(bool(r["is_upcoming"]) for r in slim), "past": len(past), "first_on": min(past, default=None),
            "last_on": max(past, default=None), "days_since_last": days_since(max(past, default=None), today),
            "by_year": dict(sorted(years.items())), "top_locations": _top(places)}}
    return enrich


def _sections(value: Any) -> dict[str, int]:
    return {str(k): len(v) if isinstance(v, (list, dict)) else 1 for k, v in _d(value).items()} if isinstance(value, dict) else {}


def add_activity_detail_figures(records: list[Any]) -> dict[str, Any]:
    rec = _record(records)
    if rec is None:
        return {}
    today = om._today()
    start, end = om._day(rec.get("start_datetime")), om._day(rec.get("end_datetime"))
    end = end or start
    timing = None
    if start:
        timing = "upcoming" if start > today else ("ended" if end and end < today else "ongoing")
    hours = None
    a, b = om._stamp(rec.get("start_datetime")), om._stamp(rec.get("end_datetime"))
    if a and b and b >= a:
        hours = round((b - a).total_seconds() / 3600, 1)
    dealers = [safe_text(_d(d).get("name"), 100) for d in _rows(rec.get("target_dealers"))]
    history = [{"action": _text(h.get("action")), "actor_name": safe_text(_text(h.get("actor_name")), 100), "actor_role": _text(h.get("actor_role")),
                "remarks": safe_text(h.get("remarks"), 200), "acted_on": day_iso(h.get("acted_at"))} for h in _rows(rec.get("history"))]
    participants = rec.get("participants")
    new = {
        "activity_id": _text(rec.get("activity_id")), "name": safe_text(rec.get("name"), 150), "type_name": _text(rec.get("type_name")),
        "category_name": _text(rec.get("category_name")), "status": _text(rec.get("display_status_name") or rec.get("status_name")),
        "completion_requested": rec.get("completion_requested") if isinstance(rec.get("completion_requested"), bool) else None,
        "timing": timing, "start": start.isoformat() if start else None, "end": end.isoformat() if end else None, "duration_hours": hours,
        "days_to_start": (start - today).days if start and start > today else None,
        "days_since_end": (today - end).days if end and end < today else None,
        "zone": _text(rec.get("zone")), "state": _text(rec.get("state")), "division": _text(rec.get("division")),
        "territory": _text(rec.get("territory")), "cluster": _text(rec.get("cluster")), "crop": _text(rec.get("crop")),
        "objective": safe_text(rec.get("objective"), 400), "budget": _money(rec.get("budget")) if rec.get("budget") is not None else None,
        "organiser": safe_text(_text(rec.get("employee_name")), 100), "organiser_designation": _text(rec.get("employee_designation")),
        "target_network_types": [t for t in (_text(x) for x in rec.get("target_network_types") or []) if t]
        if isinstance(rec.get("target_network_types"), list) else [],
        "target_dealer_count": len(dealers), "target_dealers": [d for d in dealers if d][:10],
        "participants_count": len(participants) if isinstance(participants, list) else 0,
        "enrollment_deadline": day_iso(rec.get("enrollment_deadline")), "rejection_reason": safe_text(rec.get("rejection_reason"), 200),
        "submitted_at": day_iso(rec.get("submitted_at")), "approved_at": day_iso(rec.get("approved_at")),
        "completed_at": day_iso(rec.get("completed_at")),
        "collateral_items": len(rec["collateral_requirements"]) if isinstance(rec.get("collateral_requirements"), (list, dict)) else 0,
        "attachments_count": len(rec["media_attachments"]) if isinstance(rec.get("media_attachments"), (list, dict)) else 0,
        "history": history, "history_events": len(history), "sections": _sections(rec.get("sections")),
        "details_available": sorted(_d(rec.get("details")))}
    _replace(rec, new)
    return {}


# ---- feedback --------------------------------------------------------------------------------------------

def make_feedback_enrich(limit: int):
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = _record(records)
        if rec is None:
            return {}
        reviews = _rows(rec.get("reviews"))
        dist_raw = _d(rec.get("rating_distribution"))
        dist = {str(k): int(dist_raw.get(str(k), 0) or 0) for k in (5, 4, 3, 2, 1)}
        total = sum(dist.values()) or (len(reviews) or 0)
        slim = [{"product": safe_text(r.get("product"), 100), "rating": r.get("rating") if isinstance(r.get("rating"), int) else None,
                 "review": safe_text(r.get("review"), 300), "order_number": _text(r.get("sales_order_number")),
                 "submitted_on": day_iso(r.get("submitted_date"))} for r in reviews]
        overall = rec.get("overall_rating")
        _replace(rec, {
            "overall_rating": overall if isinstance(overall, (int, float)) else None, "total_reviews": rec.get("total_reviews", total),
            "rating_distribution": dist, "distribution_pct": {k: _pct(v, total) for k, v in dist.items()} if total else {},
            "positive_pct": _pct(dist["5"] + dist["4"], total) if total else None, "negative_pct": _pct(dist["2"] + dist["1"], total) if total else None,
            "latest_review_on": max((r["submitted_on"] for r in slim if r["submitted_on"]), default=None),
            "reviews_shown": min(len(slim), limit), "reviews": slim[:limit]})
        return {}
    return enrich


# ---- groups and members ------------------------------------------------------------------------------------

def add_group_figures(rows: list[Any]) -> dict[str, Any]:
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [{"group_name": safe_text(_text(r.get("group_name")), 150), "leader": safe_text(_text(r.get("leader")), 100),
             "members_count": r.get("members_count") if isinstance(r.get("members_count"), int) else None,
             "created_on": day_iso(r.get("created_date")),
             "means": "the backend has no group table: an FPO has exactly one group holding all its members"} for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {}


def make_members_enrich(limit: int, search: str | None, is_active: bool | None):
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today = om._today()
        slim = []
        for r in (r for r in rows if isinstance(r, dict)):
            joined = om._day(r.get("joined_at"))
            slim.append({"name": safe_text(_text(r.get("name")), 120), "village": _text(r.get("village")),
                         "is_active": r.get("is_active") if isinstance(r.get("is_active"), bool) else None,
                         "joined_on": joined.isoformat() if joined else None,
                         "days_since_joined": (today - joined).days if joined and joined <= today else None})
        needle = (search or "").strip().lower()
        kept = [r for r in slim if (not needle or needle in str(r["name"] or "").lower()) and (is_active is None or r["is_active"] is is_active)]
        villages: dict[str, int] = {}
        for r in kept:
            if r["village"]:
                villages[r["village"]] = villages.get(r["village"], 0) + 1
        kept.sort(key=lambda r: r["joined_on"] or "", reverse=True)
        rows[:] = kept[:limit]
        joined_days = [r["days_since_joined"] for r in kept if r["days_since_joined"] is not None]
        return {"rows_total": len(kept), "member_totals": {
            "scope": "every member of this user" + (" matching the filters" if needle or is_active is not None else ""),
            "members": len(kept), "active": sum(r["is_active"] is True for r in kept), "inactive": sum(r["is_active"] is False for r in kept),
            "joined_last_30_days": sum(d <= 30 for d in joined_days), "first_joined_on": min((r["joined_on"] for r in kept if r["joined_on"]), default=None),
            "last_joined_on": max((r["joined_on"] for r in kept if r["joined_on"]), default=None), "top_villages": _top(villages)}}
    return enrich


# ---- orders ------------------------------------------------------------------------------------------------

def order_row(raw: dict[str, Any], today: date) -> dict[str, Any]:
    placed = om._day(raw.get("order_date"))
    return {"order_number": _text(raw.get("sales_order_number") or raw.get("order_number")), "status": _text(raw.get("status")),
            "ordered_on": placed.isoformat() if placed else None, "days_since_order": (today - placed).days if placed and placed <= today else None,
            "num_products": raw.get("num_products") if isinstance(raw.get("num_products"), int) else None,
            "quantity": _money(raw.get("quantity")), "order_value": _money(raw.get("order_value"))}


def add_order_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    rows[:] = [r for r in rows if isinstance(r, dict)]
    slim = [order_row(r, today) for r in rows]
    for raw, fresh in zip(rows, slim):
        _replace(raw, fresh)
    return {"page_totals": {"scope": "only the orders on this page; use rows_total for the full count and admin_get_end_user_order_totals "
                                     "for totals over every order", "orders": len(slim), "order_value": round(sum(r["order_value"] for r in slim), 2),
                            "quantity": round(sum(r["quantity"] for r in slim), 2)}}
