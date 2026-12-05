"""What the influencer profile, onboarding and referral tools return, and the figures worked out for them (influencer Profile).

The profile route (GET /admin/influencers/{user_id}) sends the whole record: phone, email, WhatsApp and alternate numbers, the
Aadhaar and PAN numbers and document links, bank accounts (account number, IFSC, UPI id), the full address, GPS, the father or
spouse name, a signature and a photo link. The onboarding route sends the same application as a flat form. A question about an
influencer's own profile needs none of that, so these helpers work out yes/no facts from the raw record first (is KYC complete,
is a bank account on file, how many documents were uploaded) and the tool's field list then keeps only the facts and a few
non-identifying details. The raw values never reach the model, even if the deployed backend adds keys.

Referral helpers: the code and summary tools reuse the farmer's field lists and figures (same route, same shape); the member list
keeps a name, status and reward per member and drops id, phone, email and photo.
The fields left out, and why, are in tasks/2026-12-04/influencer-profile-infprofile/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from tools.farmer.account.metrics import (REFERRAL_CODE_FIELDS, REFERRAL_SUMMARY_FIELDS, add_referral_code_figures,
                                            add_referral_summary_figures)
from tools.partner.orders import metrics as om
from tools.partner.support.metrics import clean_text

DEFAULT_MEMBERS = 25
KYC_DONE = {"VERIFIED", "APPROVED", "COMPLETE", "COMPLETED"}

# the profile answer: facts and non-identifying details only (everything else is dropped by the field list)
PROFILE_FIELDS: list[Any] = [
    "name", "status", "onboarding_status", "onboarding_source", "member_since", "member_days", "gender", "age_years",
    "state", "district", "kyc_status", "kyc_complete", "national_id_on_file", "tax_id_on_file", "documents_uploaded",
    "bank_account_on_file", "bank_accounts", "payout_method_set", "working_area", "area_allocated", "farmers_supported_count",
    "crops_dealt", "languages_spoken", "primary_content_focus", "platforms_used", "linked_sub_dealer", "linked_dealer",
    "profile_check"]

ONBOARDING_FIELDS: list[Any] = [
    "influencer_code", "has_code", "account_status", "verification_status", "approval_status", "submitted_at", "reviewed_at",
    "remarks", "remarks_shortened", "kyc_status", "kyc_complete", "onboarding_completed", "current_step", "next_incomplete_step",
    "completed_steps", "total_steps", "completion_percent", "steps_left", "missing_mandatory_fields",
    ("steps", ["step", "label", "completed", "missing_fields"]), "national_id_on_file", "tax_id_on_file", "identity_documents_uploaded",
    "photo_on_file", "bank_details_on_file", "declaration_accepted"]

MEMBER_FIELDS: list[Any] = ["name", "org_type", "referral_time", "referral_status", "reward_status", "reward_points"]
MEMBER_STATS_FIELDS: list[Any] = [
    "total_members", "pending_members", "signed_up_members", "awarded_members", "not_yet_awarded", "awarded_pct",
    "points_awarded", "by_org_type", "latest_referral_on", "members_shown", "members_listed_of", ("members", MEMBER_FIELDS)]
HISTORY_FIELDS: list[Any] = [
    "referral_tracking_id", "farmer_name", "entered_referral_code", "referral_status", "reward_status", "reward_points",
    "is_rewarded", "validated_at", "rewarded_at", "days_to_reward", "days_since_referred"]


def _d(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if value not in (None, "") else ""
    return text or None


def _has(value: Any) -> bool:
    """A value that counts as filled in: not empty, not a blank string, not False."""
    if value is None or value is False:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict, tuple, set)):
        return bool(value)
    return True


def _names(value: Any) -> list[str]:
    """A list of plain names from a list of strings, a list of objects with a name, or a comma-separated text."""
    if isinstance(value, str):
        value = [p for p in value.split(",")]
    if isinstance(value, dict):
        value = list(value.values())
    out: list[str] = []
    for item in value if isinstance(value, (list, tuple)) else []:
        text = _text(item) if not isinstance(item, (list, dict)) else _text(_d(item).get("name") or _d(item).get("label"))
        if text:
            out.append(text)
    return out


def _day(value: Any) -> date | None:
    return om._day(value)


def _age(born: Any, today: date) -> int | None:
    d = _day(born)
    if not d or d > today:
        return None
    return today.year - d.year - ((today.month, today.day) < (d.month, d.day))


def _replace(rec: dict[str, Any], new: dict[str, Any]) -> None:
    rec.clear()
    rec.update(new)


def _kyc_done(status: Any) -> bool:
    return str(status or "").strip().upper() in KYC_DONE


def _doc_count(documents: Any) -> int:
    """Identity documents with a file or a number: the Aadhaar and PAN entries (and any other) of the documents object."""
    return sum(1 for v in _d(documents).values() if _has(v))


def _bank_summary(accounts: Any) -> tuple[int, bool]:
    rows = _rows(accounts)
    on_file = [r for r in rows if any(_has(r.get(k)) for k in ("account_number", "bank_account_number", "upi_id"))]
    method = any(_has(r.get("payment_mode")) or _has(r.get("upi_id")) or _has(r.get("account_number")) for r in rows)
    return len(on_file), method


def add_profile_figures(records: list[Any]) -> dict[str, Any]:
    """Rebuild the record as the profile answer, in place.

    kyc_complete        KYC status is VERIFIED (or an equivalent)
    national_id_on_file     an Aadhaar number is saved (the number itself is never returned); tax_id_on_file the same for PAN
    documents_uploaded  identity documents on file (Aadhaar, PAN and any other)
    bank_account_on_file / bank_accounts   a bank account or UPI id is saved, and how many accounts (no numbers)
    payout_method_set   a payment mode, UPI id or account is on file
    age_years, member_since, member_days   from the date of birth and the creation date
    state, district     the only location kept: no address, village, pincode or GPS
    profile_check       false when the account is active but KYC is not complete (something to chase)
    """
    rec = next((r for r in records if isinstance(r, dict)), None)
    if rec is None:
        return {}
    today = om._today()
    accounts, payout = _bank_summary(rec.get("bank_facilities_data"))
    created = _day(rec.get("created_at"))
    kyc = _text(rec.get("kyc_status"))
    status = _text(rec.get("status"))
    new = {
        "name": _text(rec.get("name")), "status": status, "onboarding_status": _text(rec.get("onboarding_status")),
        "onboarding_source": _text(rec.get("onboarding_source")),
        "member_since": created.isoformat() if created else None,
        "member_days": (today - created).days if created and created <= today else None,
        "gender": _text(rec.get("gender")), "age_years": _age(rec.get("date_of_birth"), today),
        "state": _text(rec.get("state")), "district": _text(rec.get("district")),
        "kyc_status": kyc, "kyc_complete": _kyc_done(kyc),
        "national_id_on_file": _has(rec.get("aadhar_number")) or _has(_d(_d(rec.get("documents")).get("aadhaar")).get("number")),
        "tax_id_on_file": _has(rec.get("pan_number")) or _has(_d(_d(rec.get("documents")).get("pan")).get("number")),
        "documents_uploaded": _doc_count(rec.get("documents")),
        "bank_account_on_file": accounts > 0, "bank_accounts": accounts, "payout_method_set": payout,
        "working_area": _text(rec.get("working_area")), "area_allocated": _names(rec.get("area_allocated")),
        "farmers_supported_count": rec.get("farmers_supported_count"),
        "crops_dealt": _names(rec.get("crops_dealt")), "languages_spoken": _names(rec.get("languages_spoken")),
        "primary_content_focus": _names(rec.get("primary_content_focus")), "platforms_used": _names(rec.get("platforms_used")),
        "linked_sub_dealer": _text(rec.get("linked_sub_dealer")), "linked_dealer": _text(rec.get("linked_dealer")),
    }
    new["profile_check"] = not (str(status or "").lower() == "active" and not new["kyc_complete"])
    _replace(rec, new)
    return {}


def add_onboarding_figures(records: list[Any]) -> dict[str, Any]:
    """Rebuild the application as the onboarding answer, in place: the status and progress only, no form values.

    steps_left   steps not completed; the step list says which fields each is missing (field names, not values)
    remarks      the reviewer's remark with phone numbers, emails and ID numbers masked and cut to 400 characters
    """
    rec = next((r for r in records if isinstance(r, dict)), None)
    if rec is None:
        return {}
    reg, board = _d(rec.get("registration")), _d(rec.get("onboarding"))
    remarks, cut = clean_text(reg.get("remarks"))
    steps = [{"step": _text(s.get("step")), "label": _text(s.get("label")), "completed": bool(s.get("completed")),
              "missing_fields": [str(f) for f in s.get("missingFields") or [] if isinstance(f, (str, int))]}
             for s in _rows(board.get("steps"))]
    kyc = _text(reg.get("kycStatus"))
    code = _text(rec.get("influencerCode") or reg.get("influencerCode"))
    docs = rec.get("aadhaarDocuments"), rec.get("panDocuments"), rec.get("additionalIdDocuments")
    new = {
        "influencer_code": code, "has_code": bool(code), "account_status": _text(reg.get("status") or rec.get("accountStatus")),
        "verification_status": _text(reg.get("verificationStatusLabel") or rec.get("verificationStatus")),
        "approval_status": _text(reg.get("approvalStatus")), "submitted_at": _text(reg.get("submittedAt")),
        "reviewed_at": _text(reg.get("reviewedAt")), "remarks": remarks, "remarks_shortened": cut,
        "kyc_status": kyc, "kyc_complete": _kyc_done(kyc), "onboarding_completed": bool(board.get("completed", rec.get("onboardingCompleted"))),
        "current_step": _text(board.get("currentStep")), "next_incomplete_step": _text(board.get("nextIncompleteStep")),
        "completed_steps": board.get("completedSteps"), "total_steps": board.get("totalSteps"),
        "completion_percent": board.get("completionPercent"),
        "steps_left": len([s for s in steps if not s["completed"]]) if steps else None,
        "missing_mandatory_fields": [str(f) for f in board.get("missingMandatoryFields") or [] if isinstance(f, (str, int))],
        "steps": steps,
        "national_id_on_file": _has(rec.get("aadharNumber")), "tax_id_on_file": _has(rec.get("panNumber")),
        "identity_documents_uploaded": sum(1 for d in docs if _has(d)), "photo_on_file": _has(rec.get("photoUrl")),
        "bank_details_on_file": any(_has(rec.get(k)) for k in ("bankAccountNumber", "upiId")),
        "declaration_accepted": bool(rec.get("declarationAccepted")),
    }
    _replace(rec, new)
    return {}


def make_member_stats_figures(limit: int):
    """Rebuild the member stats in place: counts, awarded share and points over ALL members, and the newest `limit` members."""
    def enrich(records: list[Any]) -> dict[str, Any]:
        rec = next((r for r in records if isinstance(r, dict)), None)
        if rec is None:
            return {}
        members = _rows(rec.get("members"))
        members.sort(key=lambda m: str(m.get("referral_time") or ""), reverse=True)
        total = int(_num(rec.get("total_members")) or len(members))
        awarded = int(_num(rec.get("awarded_members")))
        by_type: dict[str, int] = {}
        for m in members:
            key = str(m.get("org_type") or "Unknown")
            by_type[key] = by_type.get(key, 0) + 1
        latest = next((str(m["referral_time"])[:10] for m in members if m.get("referral_time")), None)
        shown = [{"name": _text(m.get("name")), "org_type": _text(m.get("org_type")), "referral_time": m.get("referral_time"),
                  "referral_status": _text(m.get("referral_status")), "reward_status": _text(m.get("reward_status")),
                  "reward_points": int(_num(m.get("reward_points")))} for m in members[:limit]]
        _replace(rec, {
            "total_members": total, "pending_members": int(_num(rec.get("pending_members"))),
            "signed_up_members": int(_num(rec.get("signed_up_members"))), "awarded_members": awarded,
            "not_yet_awarded": max(total - awarded, 0), "awarded_pct": round(awarded * 100 / total, 1) if total else None,
            "points_awarded": int(sum(_num(m.get("reward_points")) for m in members)), "by_org_type": by_type,
            "latest_referral_on": latest, "members_shown": len(shown), "members_listed_of": len(members), "members": shown})
        return {}
    return enrich


def _num(value: Any) -> float:
    try:
        return float(value) if value not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def make_history_figures(names: dict[str, str]):
    """History rows with the referred farmer's name (looked up from the member list by id; the ids themselves are dropped),
    whether it was rewarded, days from validation to reward and days since the referral was validated.
    The note gives totals over every record the route returned."""
    def enrich(rows: list[Any]) -> dict[str, Any]:
        today = om._today()
        records = _rows(rows)
        for r in records:
            validated, rewarded = _day(r.get("validated_at")), _day(r.get("rewarded_at"))
            r["farmer_name"] = names.get(str(r.get("new_user_id")))
            r["is_rewarded"] = str(r.get("reward_status") or "").upper() == "AWARDED"
            r["days_to_reward"] = (rewarded - validated).days if validated and rewarded and rewarded >= validated else None
            r["days_since_referred"] = (today - validated).days if validated and validated <= today else None
        by_status: dict[str, int] = {}
        for r in records:
            by_status[str(r.get("referral_status") or "Unknown")] = by_status.get(str(r.get("referral_status") or "Unknown"), 0) + 1
        rewarded_rows = [r for r in records if r["is_rewarded"]]
        return {"all_records_totals": {
            "records": len(records), "rewarded": len(rewarded_rows), "not_yet_rewarded": len(records) - len(rewarded_rows),
            "points_awarded": int(sum(_num(r.get("reward_points")) for r in rewarded_rows)), "by_referral_status": by_status}}
    return enrich


__all__ = ["PROFILE_FIELDS", "ONBOARDING_FIELDS", "MEMBER_STATS_FIELDS", "HISTORY_FIELDS", "REFERRAL_CODE_FIELDS",
           "REFERRAL_SUMMARY_FIELDS", "add_referral_code_figures", "add_referral_summary_figures", "add_profile_figures",
           "add_onboarding_figures", "make_member_stats_figures", "make_history_figures", "DEFAULT_MEMBERS"]
