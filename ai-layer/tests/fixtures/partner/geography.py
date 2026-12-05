"""A small, made-up partner geography (territories, custom zones, divisions, states, districts) and a fake backend that serves it.

Rows carry every field the real routes send (territory_service._enrich, the zone and division schemas), so what a tool keeps
and drops is tested against the full shape. The top-performing route carries other partners' territories too, as the real one
does (it has no owner filter). "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)

STATES = [
    {"state_id": "STA-001", "name": "Telangana", "country_id": "IN", "status_id": "ACTIVE", "is_active": True, "is_deleted": False,
     "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"},
    {"state_id": "STA-002", "name": "Andhra Pradesh", "country_id": "IN", "status_id": "ACTIVE", "is_active": True, "is_deleted": False,
     "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"},
    {"state_id": "STA-003", "name": "Karnataka", "country_id": "IN", "status_id": "ACTIVE", "is_active": True, "is_deleted": False,
     "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"},
]
DISTRICTS = [
    {"district_id": "DIS-001", "name": "Hyderabad", "state_id": "STA-001", "status_id": "ACTIVE", "is_active": True, "in_use": True,
     "is_deleted": False, "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"},
    {"district_id": "DIS-002", "name": "Warangal", "state_id": "STA-001", "status_id": "ACTIVE", "is_active": True, "in_use": True,
     "is_deleted": False, "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"},
    {"district_id": "DIS-003", "name": "Guntur", "state_id": "STA-002", "status_id": "ACTIVE", "is_active": True, "in_use": False,
     "is_deleted": False, "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"},
]


def dealer(name: str, code: str) -> dict:
    return {"dealer_id": f"id-{code}", "dealer_name": name, "dealer_code": code}


# id, code, name, level, parent, state, zone, divisions, districts, mandals, villages, dealers, subs, retailers, active, created
SPECS = [
    (1, "TRT-001", "Hyderabad Central", "TERRITORY", None, "STA-001", "South Zone", ["Hyderabad Division"], ["Hyderabad"], 5, 120,
     [dealer("Green Agro", "DC001"), dealer("Sunrise Traders", "DC002")], 3, 6, True, "2026-06-01"),
    (2, "TRT-002", "Hyderabad North", "SUBZONE", 1, "STA-001", "South Zone", ["Hyderabad Division"], ["Hyderabad"], 3, 40,
     [dealer("Kisan Mart", "DC003")], 1, 2, True, "2026-07-15"),
    (3, "TRT-003", "Vijayawada", "TERRITORY", None, "STA-002", "South Zone", ["Coastal Division"], ["Guntur"], 4, 80, [], 0, 0, True, "2026-08-01"),
    (4, "TRT-004", "Guntur", "TERRITORY", None, "STA-002", "South Zone", [], [], 0, 0, [], 0, 0, True, "2026-09-10"),
    (5, "TRT-005", "Bengaluru East", "REGION", None, "STA-003", "West Zone", ["Karnataka Division"], ["Bengaluru"], 2, 30,
     [dealer("Bangalore Agro", "DC005")], 0, 1, True, "2026-10-05"),
    (6, "TRT-006", "Warangal", "TERRITORY", None, "STA-001", "South Zone", ["Hyderabad Division"], ["Warangal"], 2, 25,
     [dealer("Warangal Traders", "DC006")], 2, 0, False, "2026-05-20"),
]
STATE_NAME = {s["state_id"]: s["name"] for s in STATES}


def build_territories() -> list[dict]:
    rows = []
    for tid, code, name, level, parent, state, zone, divisions, districts, mandals, villages, dealers, subs, retailers, active, created in SPECS:
        rows.append({
            "territory_id": tid, "territory_code": code, "name": name, "state_id": state, "zone_id": None, "custom_zone_id": 10,
            "district_id": None, "pincode_id": None, "division_id": 20 if divisions else None, "level": level,
            "parent_territory_id": parent, "created_by": "user-1", "is_active": active, "is_deleted": False,
            "created_at": f"{created}T08:00:00+00:00", "updated_at": f"{created}T09:00:00+00:00",
            "state_name": STATE_NAME[state], "district_name": districts[0] if districts else None, "zone_name": None,
            "pincode_code": None, "division_name": divisions[0] if divisions else None, "division_ids": [20] if divisions else [],
            "division_names": divisions, "custom_zone_name": zone, "district_ids": [f"DIS-{tid}"] * len(districts),
            "district_names": districts, "mandal_ids": [f"M-{tid}-{i}" for i in range(mandals)],
            "mandal_names": [f"Mandal {tid}.{i}" for i in range(mandals)], "district_mandals": {d: [f"M-{tid}-0"] for d in districts},
            "district_count": len(districts), "mandal_count": mandals, "village_count": villages,
            "selected_village_ids": ["v1"], "selected_village_names": ["Village One"], "selected_village_count": 1,
            "dealers": dealers, "dealer": dealers[0] if dealers else None, "status": "Assigned" if dealers else "Unassigned",
            "sub_dealer_count": subs, "retailer_count": retailers, "created_by_name": "Asha Rao",
        })
    return rows


TERRITORIES = build_territories()
BY_ID = {t["territory_id"]: t for t in TERRITORIES}

OVERVIEW = {
    "active_territories": 5, "total_dealers": 5, "total_partners": 1,
    "state_coverage": [
        {"state_id": "STA-001", "state_name": "Telangana", "dealer_count": 4, "percentage": 80.0},
        {"state_id": "STA-003", "state_name": "Karnataka", "dealer_count": 1, "percentage": 20.0},
        {"state_id": "STA-002", "state_name": "Andhra Pradesh", "dealer_count": 0, "percentage": 0},
    ],
}
# The platform-wide ranking: ids 901 and 902 belong to other partners
TOP = [
    {"territory_id": 901, "territory_name": "Other Partner North", "territory_code": "TRT-901", "partners": 4, "orders": 90, "sales": 900000.0, "growth_pct": 12.0},
    {"territory_id": 1, "territory_name": "Hyderabad Central", "territory_code": "TRT-001", "partners": 2, "orders": 40, "sales": 500000.0, "growth_pct": 8.5},
    {"territory_id": 902, "territory_name": "Other Partner South", "territory_code": "TRT-902", "partners": 3, "orders": 50, "sales": 450000.0, "growth_pct": None},
    {"territory_id": 2, "territory_name": "Hyderabad North", "territory_code": "TRT-002", "partners": 1, "orders": 10, "sales": 200000.0, "growth_pct": -3.0},
    {"territory_id": 5, "territory_name": "Bengaluru East", "territory_code": "TRT-005", "partners": 1, "orders": 0, "sales": 100000.0, "growth_pct": 0.0},
]

ZONES = [
    {"custom_zone_id": 10, "zone_code": "CZN-0010", "name": "South Zone", "is_active": True, "state_ids": ["STA-001", "STA-002"],
     "state_names": ["Telangana", "Andhra Pradesh"], "created_by": "user-1", "created_by_name": "Asha Rao", "district_count": 3,
     "mandal_count": 14, "village_count": 265, "is_deleted": False, "created_at": "2026-04-01T08:00:00+00:00", "updated_at": "2026-04-02T08:00:00+00:00"},
    {"custom_zone_id": 11, "zone_code": "CZN-0011", "name": "West Zone", "is_active": True, "state_ids": ["STA-003"], "state_names": ["Karnataka"],
     "created_by": "user-1", "created_by_name": "Asha Rao", "district_count": 1, "mandal_count": 2, "village_count": 30, "is_deleted": False,
     "created_at": "2026-04-05T08:00:00+00:00", "updated_at": "2026-04-05T08:00:00+00:00"},
    {"custom_zone_id": 12, "zone_code": "CZN-0012", "name": "Empty Zone", "is_active": False, "state_ids": [], "state_names": [],
     "created_by": "user-1", "created_by_name": "Ravi Patil", "district_count": 0, "mandal_count": 0, "village_count": 0, "is_deleted": False,
     "created_at": "2026-11-20T08:00:00+00:00", "updated_at": "2026-11-20T08:00:00+00:00"},
]
DIVISIONS = [
    {"division_id": 20, "division_code": "DIV-0020", "name": "Hyderabad Division", "state_id": "STA-001", "state_name": "Telangana", "is_active": True,
     "created_by": "user-1", "created_by_name": "Asha Rao", "mandal_ids": ["m1", "m2"], "district_count": 2, "mandal_count": 8, "village_count": 160,
     "district_mandals": {"Hyderabad": ["m1"], "Warangal": ["m2"]}, "is_deleted": False, "created_at": "2026-04-10T08:00:00+00:00",
     "updated_at": "2026-04-10T08:00:00+00:00"},
    {"division_id": 21, "division_code": "DIV-0021", "name": "Coastal Division", "state_id": "STA-002", "state_name": "Andhra Pradesh", "is_active": True,
     "created_by": "user-1", "created_by_name": "Asha Rao", "mandal_ids": ["m3"], "district_count": 1, "mandal_count": 4, "village_count": 80,
     "district_mandals": {"Guntur": ["m3"]}, "is_deleted": False, "created_at": "2026-05-10T08:00:00+00:00", "updated_at": "2026-05-10T08:00:00+00:00"},
    {"division_id": 22, "division_code": "DIV-0022", "name": "Spare Division", "state_id": "STA-001", "state_name": "Telangana", "is_active": False,
     "created_by": "user-1", "created_by_name": "Ravi Patil", "mandal_ids": [], "district_count": 0, "mandal_count": 0, "village_count": 0,
     "district_mandals": {}, "is_deleted": False, "created_at": "2026-11-25T08:00:00+00:00", "updated_at": "2026-11-25T08:00:00+00:00"},
]


def _page(rows: list, q: dict, default: int) -> list:
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", default))
    return rows[skip:skip + limit]


def _search(rows: list, q: dict, *keys: str) -> list:
    s = (q.get("search") or "").lower()
    return [r for r in rows if not s or any(s in str(r.get(k) or "").lower() for k in keys)]


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if "/admin/territory" in path:
        route = path.split("/admin/territory", 1)[1].strip("/")
        if route == "overview":
            return ok(OVERVIEW)
        if route == "top-performing":
            limit = int(q.get("limit", 10))
            return ok({"items": TOP[:limit], "last_updated_on": "2026-12-01T00:30:00+00:00", "period_label": "This Month"})
        if route:
            t = BY_ID.get(int(route)) if route.isdigit() else None
            return ok(t) if t else httpx.Response(404, json={"detail": "not found"})
        rows = _search(TERRITORIES, q, "name", "territory_code")
        for key, col in (("state_id", "state_id"), ("level", "level"), ("status", "status")):
            if q.get(key):
                rows = [r for r in rows if r[col] == q[key]]
        if q.get("division_id"):
            rows = [r for r in rows if int(q["division_id"]) in r["division_ids"]]
        if q.get("parent_territory_id"):
            rows = [r for r in rows if r["parent_territory_id"] == int(q["parent_territory_id"])]
        rows = sorted(rows, key=lambda r: r["name"])
        return ok(_page(rows, q, 50), len(rows))
    if "/admin/custom-zone" in path:
        route = path.split("/admin/custom-zone", 1)[1].strip("/")
        if route:
            z = next((z for z in ZONES if str(z["custom_zone_id"]) == route), None)
            return ok(z) if z else httpx.Response(404, json={"detail": "not found"})
        rows = _search(ZONES, q, "name")
        return ok(_page(rows, q, 50), len(rows))
    if "/admin/division" in path:
        route = path.split("/admin/division", 1)[1].strip("/")
        if route:
            d = next((d for d in DIVISIONS if str(d["division_id"]) == route), None)
            return ok(d) if d else httpx.Response(404, json={"detail": "not found"})
        rows = _search(DIVISIONS, q, "name")
        if q.get("state_id"):
            rows = [r for r in rows if r["state_id"] == q["state_id"]]
        return ok(_page(rows, q, 50), len(rows))
    if "/admin/state" in path:
        rows = _search(STATES, q, "name")
        return ok(_page(rows, q, 50), len(rows))
    if "/admin/district" in path:
        rows = _search(DISTRICTS, q, "name")
        if q.get("state_id"):
            rows = [r for r in rows if r["state_id"] == q["state_id"]]
        return ok(_page(rows, q, 50), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})
