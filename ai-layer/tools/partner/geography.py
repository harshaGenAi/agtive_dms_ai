"""Child geography: the partner's own zones and divisions, plus global master lookups.

Module id: PRT013 (Territory). Geography has no menu entry of its own (main.py's module list does
not carry PRT013 either; the id exists in the DB), so these tools follow Territory.

Partner-scoped (admin_service/geo_ownership.py, bound by the router-level bind_geo_owner): custom
zones (/admin/custom-zone) and divisions (/admin/division). A partner user only sees rows it created.
Global master data, no tenant filter and no login needed: states and districts (/admin/state,
/admin/district). Only small lookups are exposed, to give the ids list_territories filters on.

Not exposed: every create, update and delete; /admin/geography/reference-tree (whole country tree,
too large and meant for pickers); country, pincode, mandal and village lists (bulk master data);
/admin/zone (global master zones, no auth); /admin/territory/dropdown (form picker, duplicate of
list_territories); /admin/territory/by-pincode/{code} (backend gap: get_by_pincode in
territory_repository.py:250 has no owner filter, so it can return another partner's territory);
geofence routes.
"""
from typing import Annotated

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from .._base import Limit, Skip, Text, call, partner_tool


@partner_tool(module="PRT013")
async def list_custom_zones(
    config: RunnableConfig,
    search: Text("Zone name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's own custom zones (the top level of its territory hierarchy:
    zone, then division, then territory)."""
    return await call(config, "/admin/custom-zone/", locals())


@partner_tool(module="PRT013")
async def get_custom_zone(
    config: RunnableConfig,
    custom_zone_id: Annotated[int, Field(description="Zone id as shown in list_custom_zones")],
):
    """Detail of one of the partner's own custom zones. Needs the zone id."""
    return await call(config, "/admin/custom-zone/{custom_zone_id}", locals())


@partner_tool(module="PRT013")
async def list_divisions(
    config: RunnableConfig,
    search: Text("Division name") = None,
    state_id: Text("State id from list_states, for example STA-001") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's own divisions (the level between zone and territory), optionally
    for one state."""
    return await call(config, "/admin/division/", locals())


@partner_tool(module="PRT013")
async def get_division(
    config: RunnableConfig,
    division_id: Annotated[int, Field(description="Division id as shown in list_divisions")],
):
    """Detail of one of the partner's own divisions. Needs the division id."""
    return await call(config, "/admin/division/{division_id}", locals())


@partner_tool(module="PRT013")
async def list_states(
    config: RunnableConfig,
    search: Text("State name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List states from the master geography (not partner specific), with their ids. Use to
    find a state id for list_territories, list_divisions or the network map."""
    return await call(config, "/admin/state/", locals())


@partner_tool(module="PRT013")
async def list_districts(
    config: RunnableConfig,
    state_id: Text("State id from list_states") = None,
    search: Text("District name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List districts from the master geography (not partner specific), optionally for one
    state. Use to find a district id for list_territories."""
    return await call(config, "/admin/district/", locals())
