"""What the FPO profile tools return, and the figures worked out for them (fpo_service /fpo/organization/... routes).

Every answer is rebuilt from a whitelist, so nothing personal reaches the model even if the deployed backend adds keys:
 - contacts: names and designations only (no phone numbers, no emails);
 - tax: only whether a PAN or GST registration is on file, the GST jurisdiction and dates, and the certificate status
   (never the PAN or GST number, never a document link);
 - addresses: the written address (no GPS points); operational details: no contact number, no crop ids.

Worked out here: submitted-on and registration age, a verified flag, tax and contact completeness, a one-line address,
whether the two addresses are the same, crop acres in acres (unit-converted) and per crop, and the declared farmers
against the roster. The fields left out, and why, are in tasks/2026-12-04/fpo-profile-fpoprofile/.
Every helper tolerates a missing or odd shape: it leaves an empty record rather than raising.
"""
from __future__ import annotations

import json
from typing import Any

from tools._base import call, package_result
from tools.farmer.profile.metrics import to_acres
from tools.partner.orders import metrics as om

BASIC_FIELDS: list[Any] = ["fpo_name", "display_name", "registration_number", "registration_date", "registered_years", "firm_type",
                           "submitted_on", "days_since_submitted", "verification_status", "is_verified", "remarks"]
CONTACT_FIELDS: list[Any] = ["authorized_person", "contact_person", "contact_summary"]
ADDRESS_FIELDS: list[Any] = ["registered_address", "correspondence_address", "same_address", "address_summary"]
OPERATIONAL_FIELDS: list[Any] = ["declared_farmers", "declared_land_acres", "crops_count", "crop_names", "crops", "crop_summary",
                                 "roster"]
TAX_FIELDS: list[Any] = ["pan_on_file", "pan_card_uploaded", "gst_registered", "gst_jurisdiction", "gst_registration_date",
                         "gst_certificate_status", "gst_certificate_uploaded_on", "verified_on", "is_verified", "missing",
                         "privacy_note"]


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if value not in (None, "") and not isinstance(value, (list, tuple)) else ""
    return text or None


def _flag(value: Any) -> bool:
    return value not in (None, "", False, 0, [], {})


def _full_name(first: Any, last: Any) -> str | None:
    return _text(" ".join(t for t in (_text(first), _text(last)) if t))


def _num(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") and not isinstance(value, bool) else None
    except (TypeError, ValueError):
        return None


def _record(rows: list[Any]) -> dict[str, Any] | None:
    return rows[0] if rows and isinstance(rows[0], dict) else None


def _replace(rec: dict[str, Any], fresh: dict[str, Any]) -> dict[str, Any]:
    rec.clear()
    rec.update(fresh)
    return {}


def _years_since(value: Any) -> float | None:
    day, today = om._day(value), om._today()
    if not day or day > today:
        return None
    return round((today - day).days / 365.25, 1)


# --- basic details ---------------------------------------------------------------------------
def add_basic_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    status = _text(rec.get("verificationStatus"))
    submitted = om._day(rec.get("createdAt"))
    return _replace(rec, {
        "fpo_name": _text(rec.get("fpoName")), "display_name": _text(rec.get("profileDisplayName")),
        "registration_number": _text(rec.get("registrationNumber")),
        "registration_date": str(om._day(rec.get("registrationDate")) or "") or None,
        "registered_years": _years_since(rec.get("registrationDate")), "firm_type": _text(rec.get("firmType")),
        "submitted_on": submitted.isoformat() if submitted else None,
        "days_since_submitted": (om._today() - submitted).days if submitted else None,
        "verification_status": status, "is_verified": (status or "").lower() in ("verified", "approved"),
        "remarks": _text(rec.get("remarks")),
    })


# --- contacts --------------------------------------------------------------------------------
def _person(value: Any, first: str = "firstName", last: str = "lastName") -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return {"name": _text(value), "designation": None, "has_phone": False} if _text(value) else None
    name = _full_name(value.get(first), value.get(last)) or _text(value.get("name"))
    if not name and not _text(value.get("designation")):
        return None
    return {"name": name, "designation": _text(value.get("designation")),
            "has_phone": _flag(value.get("contactNumber") or value.get("mobile"))}


def add_contact_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    authorized = _person(rec.get("authorizedPerson"))
    cp_raw = rec.get("contactPerson")
    contact = _person(cp_raw) if isinstance(cp_raw, dict) else None
    same = bool(cp_raw.get("sameAsAuthorized")) if isinstance(cp_raw, dict) else False
    if contact is not None:
        contact["same_as_authorized"] = same
    return _replace(rec, {
        "authorized_person": authorized, "contact_person": contact,
        "contact_summary": {"authorized_person_on_file": authorized is not None, "contact_person_on_file": contact is not None,
                            "contact_person_same_as_authorized": same,
                            "phone_numbers_and_emails": "not returned, for privacy"},
    })


# --- addresses -------------------------------------------------------------------------------
def _address(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    out = {"address_line": _text(raw.get("addressLine1")), "landmark": _text(raw.get("landmark")), "city": _text(raw.get("city")),
           "district": _text(raw.get("district")), "state": _text(raw.get("state")), "pincode": _text(raw.get("pincode")),
           "country": _text(raw.get("country"))}
    out["one_line"] = ", ".join(t for t in (out["address_line"], out["landmark"], out["city"], out["district"], out["state"],
                                            out["pincode"]) if t) or None
    return out if any(v for v in out.values()) else None


def add_address_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    reg, corr = _address(rec.get("registeredAddress")), _address(rec.get("correspondenceAddress"))
    same = bool(reg and corr and reg["one_line"] == corr["one_line"])
    return _replace(rec, {
        "registered_address": reg, "correspondence_address": corr, "same_address": same,
        "address_summary": {"registered_on_file": reg is not None, "correspondence_on_file": corr is not None,
                            "registered_state": reg["state"] if reg else None, "registered_city": reg["city"] if reg else None},
    })


# --- operational details ---------------------------------------------------------------------
def add_operational_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    land = rec.get("farmersAndLand") if isinstance(rec.get("farmersAndLand"), dict) else {}
    raw_crops = rec.get("crops") if isinstance(rec.get("crops"), list) else []
    crops = []
    for c in raw_crops:
        if not isinstance(c, dict):
            continue
        acres = to_acres(c.get("landAreaAcres"), c.get("unit"))
        crops.append({"crop": _text(c.get("name")), "area": c.get("landAreaAcres"), "unit": _text(c.get("unit")), "acres": acres})
    counted = [c for c in crops if c["acres"] is not None]
    by_crop = {c["crop"] or "Not set": round(c["acres"], 2) for c in sorted(counted, key=lambda c: -c["acres"])}
    declared_land = _num(land.get("totalLandAreaAcres"))
    crop_total = round(sum(c["acres"] for c in counted), 2)
    return _replace(rec, {
        "declared_farmers": land.get("totalFarmers"), "declared_land_acres": declared_land,
        "crops_count": len(crops), "crop_names": sorted({c["crop"] for c in crops if c["crop"]}), "crops": crops,
        "crop_summary": {"total_crop_acres": crop_total, "acres_by_crop": by_crop,
                         "crops_without_area": len(crops) - len(counted),
                         "share_of_declared_land_pct": om._pct(crop_total, declared_land) if declared_land else None,
                         "note": "figures are the ones the FPO typed in its profile, not counted from the member list"},
    })


# --- tax details -----------------------------------------------------------------------------
def add_tax_figures(rows: list[Any]) -> dict[str, Any]:
    rec = _record(rows)
    if rec is None:
        return {}
    cert = rec.get("gstCertificate") if isinstance(rec.get("gstCertificate"), dict) else {}
    pan, gst = _flag(rec.get("panNumber")), _flag(rec.get("gstRegistrationNumber"))
    status = _text(cert.get("status"))
    verified = om._day(rec.get("verifiedOn"))
    uploaded = om._day(cert.get("uploadedAt"))
    registered = om._day(rec.get("gstRegistrationDate"))
    missing = [label for label, ok in (("PAN number", pan), ("PAN card upload", _flag(rec.get("panCardUrl"))),
                                        ("GST registration number", gst), ("GST certificate", bool(cert))) if not ok]
    return _replace(rec, {
        "pan_on_file": pan, "pan_card_uploaded": _flag(rec.get("panCardUrl")), "gst_registered": gst,
        "gst_jurisdiction": _text(rec.get("gstJurisdiction")),
        "gst_registration_date": registered.isoformat() if registered else None,
        "gst_certificate_status": status, "gst_certificate_uploaded_on": uploaded.isoformat() if uploaded else None,
        "verified_on": verified.isoformat() if verified else None, "is_verified": (status or "").upper() == "VERIFIED",
        "missing": missing,
        "privacy_note": "the PAN number, the GST number and document links are never returned by this tool",
    })


async def record_call(config, path: str, args: dict[str, Any] | None, fields: list[Any], enrich):
    """One record route. An answer that is not an object (a list, text) is replaced by an empty record, so raw backend rows
    can never reach the model through a shape the enrich step does not know."""
    result = await call(config, path, args, fields=fields, enrich=enrich, record=True)
    try:
        body = json.loads(result[0])
    except (TypeError, ValueError, IndexError):
        return result
    if body.get("ok") and not isinstance(body.get("data"), dict):
        return package_result({"data": {}}, body.get("source") or {}, fields, None, True)
    return result
