"""What the farmer profile tools return, and the figures worked out for them (farmer Profile, GET /users/me/details).

The backend merges the user row, the user-details row and (for a farmer) the land parcels, crops and bank detail into one
payload. Each tool asks only for the top-level keys it needs, and this module slims what comes back again, so nothing
personal that is not needed (phone, email, ids, bank, PAN, Aadhaar, GPS points, document links) reaches the model even if
the deployed backend ignores the `fields` filter.

Worked out here: land totals in acres, the split by ownership and irrigation, leases that are about to end, the crops list
and the area per crop and season, the age, and the address as village / city / state / pincode.
The fields left out, and why, are in tasks/2026-12-04/farmer-profile-frmprofile/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om

# one unit to acres (the backend stores a free-text unit, default "Acre")
_TO_ACRE = {"acre": 1.0, "acres": 1.0, "ac": 1.0, "hectare": 2.47105, "hectares": 2.47105, "ha": 2.47105,
            "guntha": 0.025, "gunta": 0.025, "gunthas": 0.025, "cent": 0.01, "cents": 0.01,
            "sqm": 0.000247105, "sq m": 0.000247105, "sq.m": 0.000247105, "sqft": 0.0000229568, "sq ft": 0.0000229568}
LEASE_SOON_DAYS = 90

# top-level keys requested from the backend (never the bank, PAN, Aadhaar, documents or GPS keys)
PROFILE_QUERY = ("name,firstName,lastName,gender,dateOfBirth,status,orgType,address,city,state,pincode,country,createdAt,"
                 "kycStatus,onboardingCompleted,languagePreferred,isFpoMember,fpoName,servicesInterested,selectedDealer,"
                 "land_holdings,crop_details")
LAND_QUERY = "name,land_holdings,crop_details"

PROFILE_FIELDS: list[Any] = ["name", "gender", "age_years", "status", "kyc_status", "member_since", "address", "language",
                             "fpo_member_of", "preferred_dealer", "services_interested", "onboarding_completed", "farm_summary"]
LAND_FIELDS: list[Any] = [
    "farmer_name",
    ("land_holdings", ["ownership_type", "area", "area_unit", "acres", "irrigation_type", "water_sources", "borewell_count",
                       "borewell_size", "river_name", "village_city", "state", "pincode", "survey_number", "lease_expiry_date",
                       "lease_days_left"]),
    ("crop_details", ["crop", "area", "area_unit", "acres", "season", "soil_type", "irrigation_type"]),
    "land_summary", "crop_summary",
]


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if value not in (None, "") else ""
    return text or None


def _number(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def to_acres(area: Any, unit: Any) -> float | None:
    """The area in acres, or None when the area is missing or the unit is one we cannot convert."""
    value = _number(area)
    if value is None:
        return None
    factor = _TO_ACRE.get(str(unit or "Acre").strip().lower())
    return round(value * factor, 3) if factor is not None else None


def _acres(value: float) -> float:
    return round(value, 2)


def _group(rows: list[dict[str, Any]], key: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("acres") is not None:
            label = _text(r.get(key)) or "Not set"
            out[label] = out.get(label, 0.0) + r["acres"]
    return {k: _acres(v) for k, v in sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))}


def slim_land(rows: Any) -> list[dict[str, Any]]:
    """Each parcel with its area in acres and the lease days left, and the address cut to village/city, state, pincode."""
    today, out = om._today(), []
    for r in _rows(rows):
        expiry = om._day(r.get("lease_expiry_date"))
        out.append({
            "ownership_type": _text(r.get("ownership_type")), "area": r.get("area"), "area_unit": _text(r.get("area_unit")),
            "acres": to_acres(r.get("area"), r.get("area_unit")), "irrigation_type": _text(r.get("irrigation_type")),
            "water_sources": r.get("water_sources"), "borewell_count": r.get("borewell_count"),
            "borewell_size": _text(r.get("borewell_size")), "river_name": _text(r.get("river_name")),
            "village_city": _text(r.get("city_district")), "state": _text(r.get("state")), "pincode": _text(r.get("pincode")),
            "survey_number": _text(r.get("survey_number")),
            "lease_expiry_date": str(expiry) if expiry else None,
            "lease_days_left": (expiry - today).days if expiry else None,
        })
    return out


def slim_crops(rows: Any) -> list[dict[str, Any]]:
    return [{"crop": _text(r.get("crop")), "area": r.get("area"), "area_unit": _text(r.get("area_unit")),
             "acres": to_acres(r.get("area"), r.get("area_unit")), "season": _text(r.get("season")),
             "soil_type": _text(r.get("soil_type")), "irrigation_type": _text(r.get("irrigation_type"))}
            for r in _rows(rows)]


def land_summary(land: list[dict[str, Any]]) -> dict[str, Any]:
    """Totals over every parcel: acres in all, by ownership, by irrigation, parcels whose area cannot be added, leases ending."""
    counted = [p for p in land if p["acres"] is not None]
    total = sum(p["acres"] for p in counted)
    leases = [p for p in land if p["lease_days_left"] is not None and (p["ownership_type"] or "").lower() != "own"]
    return {
        "parcels": len(land), "total_acres": _acres(total), "total_hectares": round(total / 2.47105, 2),
        "parcels_without_area": len(land) - len(counted),
        "acres_by_ownership": _group(land, "ownership_type"), "acres_by_irrigation": _group(land, "irrigation_type"),
        "acres_by_state": _group(land, "state"),
        "leases_expired": sum(p["lease_days_left"] < 0 for p in leases),
        "leases_ending_soon": [{"village_city": p["village_city"], "acres": p["acres"], "lease_expiry_date": p["lease_expiry_date"],
                                "lease_days_left": p["lease_days_left"]}
                               for p in sorted(leases, key=lambda p: p["lease_days_left"])
                               if 0 <= p["lease_days_left"] <= LEASE_SOON_DAYS],
        "ending_soon_means": f"lease ends within {LEASE_SOON_DAYS} days",
    }


def crop_summary(crops: list[dict[str, Any]]) -> dict[str, Any]:
    """The crops the farmer grows: names, how many, acres in all, and the acres per crop, per season and per irrigation type."""
    names = sorted({c["crop"] for c in crops if c["crop"]})
    counted = [c for c in crops if c["acres"] is not None]
    return {
        "crops_count": len(crops), "crop_names": names, "total_crop_acres": _acres(sum(c["acres"] for c in counted)),
        "acres_by_crop": _group(crops, "crop"), "acres_by_season": _group(crops, "season"),
        "acres_by_irrigation": _group(crops, "irrigation_type"),
        "note": "crop acres can add up to more than the land when a parcel carries more than one season",
    }


def _age(dob: Any) -> int | None:
    born, today = om._day(dob), om._today()
    if not born or born > today:
        return None
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def _address(rec: dict[str, Any]) -> dict[str, Any]:
    return {"village": _text(rec.get("address")), "city": _text(rec.get("city")), "state": _text(rec.get("state")),
            "pincode": _text(rec.get("pincode"))}


def _name(rec: dict[str, Any]) -> str | None:
    full = _text(rec.get("name"))
    if full:
        return full
    return _text(" ".join(str(rec.get(k)) for k in ("firstName", "lastName") if rec.get(k)))


def _record(rows: list[Any]) -> dict[str, Any] | None:
    return rows[0] if rows and isinstance(rows[0], dict) else None


def add_profile_figures(rows: list[Any]) -> dict[str, Any]:
    """Rebuild the record as the profile answer, in place: name, age, status, address as village/city/state/pincode, the
    dealer the farmer picked (name only) and a short farm summary."""
    rec = _record(rows)
    if rec is None:
        return {}
    land, crops = slim_land(rec.get("land_holdings")), slim_crops(rec.get("crop_details"))
    dealer = rec.get("selectedDealer")
    farm = {"parcels": len(land), "total_acres": land_summary(land)["total_acres"], "crops_count": len(crops),
            "crop_names": sorted({c["crop"] for c in crops if c["crop"]})}
    fresh = {
        "name": _name(rec), "gender": _text(rec.get("gender")), "age_years": _age(rec.get("dateOfBirth")),
        "status": _text(rec.get("status")), "kyc_status": _text(rec.get("kycStatus")),
        "member_since": str(om._day(rec.get("createdAt")) or "") or None, "address": _address(rec),
        "language": _text(rec.get("languagePreferred")),
        "fpo_member_of": _text(rec.get("fpoName")) if rec.get("isFpoMember") else None,
        "preferred_dealer": _text(dealer.get("name") if isinstance(dealer, dict) else dealer),
        "services_interested": rec.get("servicesInterested") if isinstance(rec.get("servicesInterested"), (list, str)) else None,
        "onboarding_completed": rec.get("onboardingCompleted"), "farm_summary": farm,
    }
    rec.clear()
    rec.update(fresh)
    return {}


def add_land_figures(rows: list[Any]) -> dict[str, Any]:
    """Rebuild the record as the land-and-crops answer, in place: slim parcels and crops plus the two summaries."""
    rec = _record(rows)
    if rec is None:
        return {}
    land, crops = slim_land(rec.get("land_holdings")), slim_crops(rec.get("crop_details"))
    name = _name(rec)
    rec.clear()
    rec.update(farmer_name=name, land_holdings=land, crop_details=crops, land_summary=land_summary(land),
               crop_summary=crop_summary(crops))
    return {}
