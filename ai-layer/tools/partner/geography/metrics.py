"""What the partner geography and territory tools return, and the figures worked out for them (PRT013).

Same idea as invoice_metrics.py: each tool keeps the fields a question needs and adds a few ready-made ones. The fields left
out are listed in tasks/2026-12-01/partner-geography-territory-prt013/, so one can be added back when it is really needed.

Rules: a territory is Assigned when at least one dealer is mapped to it (the backend derives `status` that way). "Today" is
the India calendar day.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _money, _pct, _top

# ---- territories ---------------------------------------------------------------------------------

TERRITORY_FLAG_FIELDS = ("dealer_count", "network_size", "is_split_child", "days_since_created")

PARTNER_TERRITORY_LIST_FIELDS: list[Any] = [
    "territory_id", "territory_code", "name", "level", "parent_territory_id", "state_id", "state_name", "custom_zone_name",
    "division_names", "district_names", "district_count", "mandal_count", "village_count",
    ("dealers", ["dealer_name", "dealer_code"]),
    "status", "sub_dealer_count", "retailer_count", "is_active", "created_by_name", "created_at",
    *TERRITORY_FLAG_FIELDS,
]

# One territory also lists the mandals it covers and the legacy master zone and district names.
PARTNER_TERRITORY_DETAIL_FIELDS: list[Any] = [
    *PARTNER_TERRITORY_LIST_FIELDS[:-len(TERRITORY_FLAG_FIELDS)],
    "zone_name", "district_name", "mandal_names", "selected_village_count",
    *TERRITORY_FLAG_FIELDS,
]


def add_territory_flags(row: dict[str, Any], today) -> None:
    """dealer_count         dealers mapped to the territory
    network_size            dealers + sub-dealers + retailers
    is_split_child          the territory was split off a parent territory
    days_since_created      days from creation to today"""
    dealers = [d for d in (row.get("dealers") or []) if isinstance(d, dict)]
    created = _day(row.get("created_at"))
    row.update(
        dealer_count=len(dealers),
        network_size=len(dealers) + int(_money(row.get("sub_dealer_count"))) + int(_money(row.get("retailer_count"))),
        is_split_child=row.get("parent_territory_id") is not None,
        days_since_created=(today - created).days if created else None,
    )


def add_territory_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    territories = [r for r in rows if isinstance(r, dict)]
    by_level: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for t in territories:
        add_territory_flags(t, today)
        by_level[str(t.get("level") or "Unknown")] = by_level.get(str(t.get("level") or "Unknown"), 0) + 1
        by_status[str(t.get("status") or "Unknown")] = by_status.get(str(t.get("status") or "Unknown"), 0) + 1
    return {"page_totals": {
        "scope": "only the territories on this page, not every match; use rows_total for the full count",
        "territories": len(territories), "by_level": by_level, "by_status": by_status,
        "dealers": sum(t["dealer_count"] for t in territories),
        "sub_dealers": sum(int(_money(t.get("sub_dealer_count"))) for t in territories),
        "retailers": sum(int(_money(t.get("retailer_count"))) for t in territories),
        "mandals": sum(int(_money(t.get("mandal_count"))) for t in territories),
        "villages": sum(int(_money(t.get("village_count"))) for t in territories),
    }}


def add_territory_figures(records: list[Any]) -> dict[str, Any]:
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is not None:
        add_territory_flags(record, om._today())
    return {}


# ---- overview and top performing -----------------------------------------------------------------

PARTNER_TERRITORY_OVERVIEW_FIELDS: list[Any] = [
    "active_territories", "total_dealers",
    ("state_coverage", ["state_id", "state_name", "dealer_count", "percentage"]),
    "states_covered", "states_without_dealers", "top_state", "dealers_per_territory",
]


def add_overview_figures(records: list[Any]) -> dict[str, Any]:
    """states_covered         states where the partner has territories
    states_without_dealers    of those, how many have no dealer yet
    top_state                 the state with the most dealers (name and count), empty when none has any
    dealers_per_territory     total dealers over active territories"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    states = [s for s in (record.get("state_coverage") or []) if isinstance(s, dict)]
    best = max(states, key=lambda s: _money(s.get("dealer_count")), default=None)
    territories = int(_money(record.get("active_territories")))
    record.update(
        states_covered=len(states), states_without_dealers=len([s for s in states if not _money(s.get("dealer_count"))]),
        top_state={"state_name": best.get("state_name"), "dealer_count": int(_money(best.get("dealer_count")))}
        if best and _money(best.get("dealer_count")) else None,
        dealers_per_territory=round(_money(record.get("total_dealers")) / territories, 1) if territories else None,
    )
    return {"note": "The backend also sends total_partners, which is always 1 for a partner, so it is left out."}


TOP_TERRITORY_FIELDS: list[Any] = ["territory_id", "territory_name", "territory_code", "partners", "orders", "sales", "growth_pct",
                                   "rank", "share_of_my_sales_pct", "avg_order_value"]


def own_top_territories(payload: dict[str, Any], own_ids: set[Any]) -> dict[str, Any]:
    """The platform-wide top list cut down to the partner's own territories. The route has no owner filter, so it carries other
    partners' territories and their sales; only rows whose id is in `own_ids` are kept. Adds rank among the partner's own,
    each one's share of the listed sales and the average order value."""
    items = [i for i in (payload.get("items") or []) if isinstance(i, dict)]
    mine = [dict(i) for i in items if i.get("territory_id") in own_ids]
    total_sales = sum(_money(i.get("sales")) for i in mine)
    for rank, i in enumerate(mine, start=1):
        i["rank"] = rank
        i["share_of_my_sales_pct"] = _pct(_money(i.get("sales")), total_sales)
        i["avg_order_value"] = round(_money(i.get("sales")) / _money(i.get("orders")), 2) if _money(i.get("orders")) else None
    return {"items": mine, "last_updated_on": payload.get("last_updated_on"), "period_label": payload.get("period_label"),
            "total_sales": round(total_sales, 2)}


# ---- zones, divisions, states, districts ---------------------------------------------------------

ZONE_FLAG_FIELDS = ("state_count", "days_since_created")
PARTNER_CUSTOM_ZONE_FIELDS: list[Any] = [
    "custom_zone_id", "zone_code", "name", "is_active", "state_names", "created_by_name", "district_count", "mandal_count",
    "village_count", "created_at", *ZONE_FLAG_FIELDS,
]

DIVISION_FLAG_FIELDS = ("district_names", "days_since_created")
PARTNER_DIVISION_FIELDS: list[Any] = [
    "division_id", "division_code", "name", "state_id", "state_name", "is_active", "created_by_name", "district_count",
    "mandal_count", "village_count", "created_at", *DIVISION_FLAG_FIELDS,
]

PARTNER_STATE_FIELDS: list[Any] = ["state_id", "name", "is_active"]
PARTNER_DISTRICT_FIELDS: list[Any] = ["district_id", "name", "state_id", "is_active", "in_use"]


def add_zone_figures(rows: list[Any]) -> dict[str, Any]:
    """state_count           states the zone covers
    days_since_created       days from creation to today"""
    today = om._today()
    for z in (r for r in rows if isinstance(r, dict)):
        created = _day(z.get("created_at"))
        z["state_count"] = len([s for s in (z.get("state_names") or []) if s])
        z["days_since_created"] = (today - created).days if created else None
    return {}


def add_division_figures(rows: list[Any]) -> dict[str, Any]:
    """district_names        the districts its mandals sit in (the keys of the backend's district_mandals map)
    days_since_created       days from creation to today"""
    today = om._today()
    for d in (r for r in rows if isinstance(r, dict)):
        created = _day(d.get("created_at"))
        mapping = d.get("district_mandals")
        d["district_names"] = sorted(mapping) if isinstance(mapping, dict) else []
        d["days_since_created"] = (today - created).days if created else None
    return {}


# ---- totals over every territory -----------------------------------------------------------------

TERRITORY_SCAN_FIELDS: list[Any] = [
    "territory_id", "territory_code", "name", "level", "parent_territory_id", "state_id", "state_name", "custom_zone_name",
    "division_names", "district_count", "mandal_count", "village_count", ("dealers", ["dealer_name", "dealer_code"]),
    "status", "sub_dealer_count", "retailer_count", "is_active",
]
ZONE_SCAN_FIELDS: list[Any] = ["custom_zone_id", "name", "is_active", "state_names", "district_count", "mandal_count", "village_count"]
DIVISION_SCAN_FIELDS: list[Any] = ["division_id", "name", "state_name", "is_active", "district_count", "mandal_count", "village_count"]

_TOP = 10


def summarise_territories(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Every figure the territory totals tool reports, over all the territories it read."""
    by_level: dict[str, int] = {}
    by_state: dict[str, dict[str, Any]] = {}
    by_zone: dict[str, dict[str, Any]] = {}
    unassigned: list[str] = []
    dealers = subs = retailers = 0
    for r in rows:
        level = str(r.get("level") or "Unknown")
        by_level[level] = by_level.get(level, 0) + 1
        count = len([d for d in (r.get("dealers") or []) if isinstance(d, dict)])
        dealers += count
        subs += int(_money(r.get("sub_dealer_count")))
        retailers += int(_money(r.get("retailer_count")))
        if not count:
            unassigned.append(str(r.get("name")))
        for table, key in ((by_state, r.get("state_name") or "No state"), (by_zone, r.get("custom_zone_name") or "No zone")):
            g = table.setdefault(str(key), {"territories": 0, "assigned": 0, "dealers": 0, "mandals": 0})
            g["territories"] += 1
            g["assigned"] += bool(count)
            g["dealers"] += count
            g["mandals"] += int(_money(r.get("mandal_count")))
    ranked = sorted(rows, key=lambda r: (-len(r.get("dealers") or []), str(r.get("name"))))
    return {
        "territories": {"count": len(rows), "active": len([r for r in rows if r.get("is_active")]),
                        "assigned": len(rows) - len(unassigned), "unassigned": len(unassigned),
                        "unassigned_pct": _pct(len(unassigned), len(rows)),
                        "split_children": len([r for r in rows if r.get("parent_territory_id") is not None])},
        "unassigned_names": sorted(unassigned)[:20],
        "by_level": by_level,
        "by_state": {k: by_state[k] for k in sorted(by_state, key=lambda k: -by_state[k]["territories"])},
        "by_zone": {k: by_zone[k] for k in sorted(by_zone, key=lambda k: -by_zone[k]["territories"])},
        "network": {"dealers": dealers, "sub_dealers": subs, "retailers": retailers,
                    "dealers_per_territory": round(dealers / len(rows), 1) if rows else None,
                    "most_dealers": [{"territory": r.get("name"), "dealers": len(r.get("dealers") or [])}
                                     for r in ranked[:5] if r.get("dealers")]},
        "coverage": {"districts": sum(int(_money(r.get("district_count"))) for r in rows),
                     "mandals": sum(int(_money(r.get("mandal_count"))) for r in rows),
                     "villages": sum(int(_money(r.get("village_count"))) for r in rows),
                     "territories_with_no_mandals": len([r for r in rows if not _money(r.get("mandal_count"))])},
    }


def summarise_zones_and_divisions(zones: list[dict[str, Any]], divisions: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts of the partner's custom zones and divisions, with the states they sit in and what is empty."""
    states: dict[str, int] = {}
    for d in divisions:
        key = str(d.get("state_name") or "No state")
        states[key] = states.get(key, 0) + 1
    zone_states = sorted({s for z in zones for s in (z.get("state_names") or []) if s})
    return {
        "zones": {"count": len(zones), "active": len([z for z in zones if z.get("is_active")]),
                  "states_covered": zone_states, "zones_with_no_states": len([z for z in zones if not z.get("state_names")]),
                  "mandals": sum(int(_money(z.get("mandal_count"))) for z in zones),
                  "villages": sum(int(_money(z.get("village_count"))) for z in zones)},
        "divisions": {"count": len(divisions), "active": len([d for d in divisions if d.get("is_active")]),
                      "per_state": dict(_top(states, 50)),
                      "divisions_with_no_mandals": len([d for d in divisions if not _money(d.get("mandal_count"))]),
                      "mandals": sum(int(_money(d.get("mandal_count"))) for d in divisions)},
    }
