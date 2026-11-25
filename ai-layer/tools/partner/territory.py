"""Territory (PRT013): admin_service/routers/territory_routers.py. Rows are filtered to the
partner's own in the repositories (doc 14), with two exceptions below.

Backend gaps (admin_service): get_territory_overview is NOT partner scoped (it counts every
territory, dealer and partner: services/territory_performance_service.py:140-165), and
get_top_territories is NOT either (repositories/territory_performance_repository.py:21-28 has no
owner filter, so it can show other partners' territories and sales). Treat both as platform-wide
until the backend is fixed.

Not exposed: create, update, delete, split and refresh-performance (writes); /dropdown (form
picker, duplicate of list_territories); /by-pincode/{code} (get_by_pincode in
territory_repository.py:250 has no owner filter, so it can return another partner's territory).
Zones and divisions that sit above territories are in geography.py.
"""
from typing import Annotated

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from .._base import Choice, Num, Text, call, partner_tool


@partner_tool(module="PRT013")
async def get_territory_overview(config: RunnableConfig):
    """Headline counts for the partner's territories (total, active, dealers covered)."""
    return await call(config, "/admin/territory/overview")


@partner_tool(module="PRT013")
async def list_territories(
    config: RunnableConfig,
    search: Text("Territory name or id") = None,
    level: Choice("Territory level", "TERRITORY", "SUBZONE", "REGION") = None,
    state_id: Text("State id") = None,
    zone_id: Text("Zone id") = None,
    district_id: Text("District id") = None,
):
    """List the partner's territories with level, parent, dealers and status."""
    return await call(config, "/admin/territory/", locals())


@partner_tool(module="PRT013")
async def get_top_territories(config: RunnableConfig, limit: Num("How many territories, 1 to 50", ge=1, le=50) = None):
    """Top performing territories of the partner."""
    return await call(config, "/admin/territory/top-performing", locals())


@partner_tool(module="PRT013")
async def get_territory(
    config: RunnableConfig,
    territory_id: Annotated[int, Field(description="Territory id as shown in list_territories")],
):
    """Detail of one territory: geography covered, assigned dealers and team. Needs the territory id."""
    return await call(config, "/admin/territory/{territory_id}", locals())
