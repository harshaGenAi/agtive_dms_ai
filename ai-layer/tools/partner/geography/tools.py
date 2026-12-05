"""Child geography: the partner's own zones and divisions, plus global master lookups.

Module id: PRT013 (Territory). Geography has no menu entry of its own (main.py's module list does
not carry PRT013 either; the id exists in the DB), so these tools follow Territory.

Partner-scoped (admin_service/geo_ownership.py, bound by the router-level bind_geo_owner): custom
zones (/admin/custom-zone) and divisions (/admin/division). A partner user only sees rows it created.
Global master data, no tenant filter and no login needed: states and districts (/admin/state,
/admin/district). Only small lookups are exposed, to give the ids list_territories filters on.

Every tool keeps the fields a question needs and adds worked-out ones (see geography_metrics.py). The fields left out, and
why, are in tasks/2026-12-01/partner-geography-territory-prt013/.

Not exposed: every create, update and delete; /admin/geography/reference-tree (whole country tree,
too large and meant for pickers); country, pincode, mandal and village lists (bulk master data);
/admin/zone (global master zones, no auth); /admin/territory/dropdown (form picker, duplicate of
list_territories); /admin/territory/by-pincode/{code} (backend gap: get_by_pincode in
territory_repository.py:250 has no owner filter, so it can return another partner's territory);
geofence routes.
"""
from typing import Annotated, Any

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from tools._base import Limit, Skip, Text, call, package_result, partner_tool
from tools.partner.geography.metrics import (DIVISION_SCAN_FIELDS, PARTNER_CUSTOM_ZONE_FIELDS, PARTNER_DISTRICT_FIELDS, PARTNER_DIVISION_FIELDS,
                                PARTNER_STATE_FIELDS, ZONE_SCAN_FIELDS, add_division_figures, add_zone_figures,
                                summarise_zones_and_divisions)
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit (the backend's own default is 50). States and districts are small
# master lookups, so they ask for 100 and a whole state list fits in one answer.
DEFAULT_PAGE = 25
LOOKUP_PAGE = 100


@partner_tool(module="PRT013")
async def list_custom_zones(
    config: RunnableConfig,
    search: Text("Zone name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The partner's own custom zones, the top level of its territory hierarchy (zone, then division, then territory), 25
    unless you pass a limit (at most 100, with the total). Each has zone code, name, status, the states it covers, how many
    districts, mandals and villages, who created it, and state_count and days_since_created. Use for "what zones do we have"
    or "which states are in zone X". For one zone use get_custom_zone; for counts and what is empty use
    get_geography_totals."""
    return await call(config, "/admin/custom-zone/", dict(search=search, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_CUSTOM_ZONE_FIELDS, enrich=add_zone_figures)


@partner_tool(module="PRT013")
async def get_custom_zone(
    config: RunnableConfig,
    custom_zone_id: Annotated[int, Field(description="Zone id as shown in list_custom_zones")],
):
    """Detail of one of the partner's own custom zones: code, name, status, the states it covers, district, mandal and village
    counts, creator, and state_count and days_since_created. Use for "which states are in this zone". Needs the zone id
    from list_custom_zones."""
    return await call(config, "/admin/custom-zone/{custom_zone_id}", dict(custom_zone_id=custom_zone_id),
                      fields=PARTNER_CUSTOM_ZONE_FIELDS, enrich=add_zone_figures, record=True)


@partner_tool(module="PRT013")
async def list_divisions(
    config: RunnableConfig,
    search: Text("Division name") = None,
    state_id: Text("State id from list_states, for example STA-001") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The partner's own divisions, the level between zone and territory, 25 unless you pass a limit (at most 100, with the
    total). Each has division code, name, state, status, district, mandal and village counts, who created it, and
    district_names (the districts its mandals are in) and days_since_created. Use for "what divisions do we have in this
    state". For one division use get_division; for counts per state use get_geography_totals."""
    return await call(config, "/admin/division/", dict(search=search, state_id=state_id, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_DIVISION_FIELDS, enrich=add_division_figures)


@partner_tool(module="PRT013")
async def get_division(
    config: RunnableConfig,
    division_id: Annotated[int, Field(description="Division id as shown in list_divisions")],
):
    """Detail of one of the partner's own divisions: code, name, state, status, district, mandal and village counts, creator,
    and district_names. Use to look closer at a single division. Needs the division id from list_divisions."""
    return await call(config, "/admin/division/{division_id}", dict(division_id=division_id),
                      fields=PARTNER_DIVISION_FIELDS, enrich=add_division_figures, record=True)


@partner_tool(module="PRT013")
async def list_states(
    config: RunnableConfig,
    search: Text("State name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """States from the master geography (not partner specific) with state id, name and status, up to 100 unless you pass a
    limit. Use to find a state id for list_territories, list_divisions or the network map. Not for the partner's own zones;
    use list_custom_zones."""
    return await call(config, "/admin/state/", dict(search=search, skip=skip, limit=limit or LOOKUP_PAGE),
                      fields=PARTNER_STATE_FIELDS)


@partner_tool(module="PRT013")
async def list_districts(
    config: RunnableConfig,
    state_id: Text("State id from list_states") = None,
    search: Text("District name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Districts from the master geography (not partner specific) with district id, name, state, status and in_use (a territory
    already references it), optionally for one state, up to 100 unless you pass a limit. Use to find a district id for
    list_territories. For states use list_states."""
    return await call(config, "/admin/district/", dict(state_id=state_id, search=search, skip=skip, limit=limit or LOOKUP_PAGE),
                      fields=PARTNER_DISTRICT_FIELDS)


@partner_tool(module="PRT013")
async def get_geography_totals(config: RunnableConfig):
    """Totals over ALL the partner's custom zones and divisions, not one page: how many zones and divisions there are and how
    many are active, the states the zones cover, zones that cover no state, divisions per state, divisions with no mandals, and
    the mandals covered by each. Use for "how many zones and divisions do we have", "which states do our zones cover" or
    "which divisions are empty". For territories use get_territory_totals. If the note says scan.complete is false, only the
    newest rows were read."""
    zones, failure = await scan_orders(config, "/admin/custom-zone/", {}, fields=ZONE_SCAN_FIELDS)
    if failure:
        return failure
    divisions, failure = await scan_orders(config, "/admin/division/", {}, fields=DIVISION_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = summarise_zones_and_divisions(zones.rows, divisions.rows)
    note = {"zones_scan": zones.note()["scan"], "divisions_scan": divisions.note()["scan"]}
    return package_result({"data": data}, zones.source, record=True, note=note)
