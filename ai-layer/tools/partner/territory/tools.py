"""Territory (PRT013): admin_service/routers/territory_routers.py. Rows are filtered to the
partner's own in the repositories (doc 14), with one exception below.

Backend gaps (admin_service): get_top_territories is NOT partner scoped
(repositories/territory_performance_repository.py:21-28 has no owner filter, so it carries other partners' territories and
their sales); the tool keeps only the partner's own territories (it reads them and filters), so nothing from another partner
reaches the model. get_territory_overview WAS unscoped, but the repository code now scopes it to the caller
(services/territory_performance_service.py:150-189, visible_to_caller): not yet checked live.

Every tool keeps the fields a question needs and adds worked-out ones (see geography_metrics.py). The fields left out, and why,
are in tasks/2026-12-01/partner-geography-territory-prt013/.

Not exposed: create, update, delete, split and refresh-performance (writes); /dropdown (form
picker, duplicate of list_territories); /by-pincode/{code} (get_by_pincode in
territory_repository.py:250 has no owner filter, so it can return another partner's territory).
Zones and divisions that sit above territories are in geography.py.
"""
import json
from typing import Annotated, Any

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from tools._base import Choice, Limit, Num, Skip, Text, call, package_result, partner_tool
from tools.partner.geography.metrics import (PARTNER_TERRITORY_DETAIL_FIELDS, PARTNER_TERRITORY_LIST_FIELDS, PARTNER_TERRITORY_OVERVIEW_FIELDS,
                                TERRITORY_SCAN_FIELDS, TOP_TERRITORY_FIELDS, add_overview_figures, add_territory_figures,
                                add_territory_list_figures, own_top_territories, summarise_territories)
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit (the backend's own default is 50, with no maximum).
DEFAULT_PAGE = 25
TOP_READ = 50          # the most the backend's top-performing route returns


@partner_tool(module="PRT013")
async def get_territory_overview(config: RunnableConfig):
    """Returns the headline territory numbers for the partner: active territories, total dealers, and the state coverage (dealers
    and share of all dealers per state). Already worked out: states_covered, states_without_dealers, top_state and
    dealers_per_territory. Use for "how many territories do I have" or "which state has the most dealers". To see the
    territories use list_territories; for counts by level, unassigned territories and coverage use get_territory_totals."""
    return await call(config, "/admin/territory/overview", fields=PARTNER_TERRITORY_OVERVIEW_FIELDS,
                      enrich=add_overview_figures, record=True)


@partner_tool(module="PRT013")
async def list_territories(
    config: RunnableConfig,
    search: Text("Territory name or id") = None,
    level: Choice("Territory level", "TERRITORY", "SUBZONE", "REGION") = None,
    state_id: Text("State id from list_states, for example STA-001") = None,
    zone_id: Text("Zone id") = None,
    district_id: Text("District id") = None,
    division_id: Num("Division id from list_divisions") = None,
    parent_territory_id: Num("Only territories split off this territory id") = None,
    status: Choice("Whether a dealer is mapped", "Assigned", "Unassigned") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the partner's territories by name, 25 unless you pass a limit (at most 100, with the total), each with code, level
    (TERRITORY, SUBZONE or REGION), state, custom zone, divisions, district names, district, mandal and village counts, the
    dealers mapped to it, status (Assigned when a dealer is mapped), sub-dealer and retailer counts, and worked-out
    dealer_count, network_size, is_split_child and days_since_created. The note has page_totals (counts by level and status,
    dealers, sub-dealers, retailers) for this page only. Use for "show my territories in state X" or "which territories have no
    dealer" (status Unassigned). When more match than are shown, ask for a bigger limit or the next skip. For one territory use
    get_territory; for totals use get_territory_totals; for rankings use get_top_territories."""
    return await call(config, "/admin/territory/", dict(
            search=search, level=level, state_id=state_id, zone_id=zone_id, district_id=district_id, division_id=division_id,
            parent_territory_id=parent_territory_id, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_TERRITORY_LIST_FIELDS, enrich=add_territory_list_figures)


@partner_tool(module="PRT013")
async def get_top_territories(config: RunnableConfig, limit: Num("How many territories, 1 to 50", ge=1, le=50) = None):
    """Returns the partner's own top performing territories this month, best first: partners, orders, sales and growth, with the
    period and when it was last updated. Each has its rank among the partner's own, its share of their sales and the average
    order value. The backend ranks every partner's territories together, so the tool reads the top 50 and keeps only the
    partner's own; a territory outside the platform's top 50 is not shown (the note says how many were dropped). Use for "which
    territories perform best". For a plain list or counts use list_territories or get_territory_overview."""
    first = await call(config, "/admin/territory/top-performing", dict(limit=TOP_READ), record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, failure = await scan_orders(config, "/admin/territory/", {}, fields=["territory_id"])
    if failure:                      # without the partner's own ids nothing can be told apart, so nothing is shown
        return failure
    data = own_top_territories(body["data"], {r.get("territory_id") for r in scan.rows})
    dropped = len(body["data"].get("items") or []) - len(data["items"])
    data["items"] = data["items"][: limit or 10]
    note = {"only_my_territories": f"{dropped} territories of other partners were left out; only the platform's top {TOP_READ} are read",
            **scan.note()}
    return package_result({"data": data}, scan.source, record=True, note=note,
                          fields=[("items", TOP_TERRITORY_FIELDS), "last_updated_on", "period_label", "total_sales"])


@partner_tool(module="PRT013")
async def get_territory(
    config: RunnableConfig,
    territory_id: Annotated[int, Field(description="Territory id as shown in list_territories")],
):
    """Returns the detail of one territory: code, name, level, parent, state, custom zone, divisions, districts, the mandals it
    covers, district, mandal and village counts, the dealers mapped to it, status, sub-dealer and retailer counts, creator, and
    dealer_count, network_size, is_split_child and days_since_created. Use for "what does territory X cover" or "who is the
    dealer in territory X". Needs the numeric territory id from list_territories."""
    return await call(config, "/admin/territory/{territory_id}", dict(territory_id=territory_id),
                      fields=PARTNER_TERRITORY_DETAIL_FIELDS, enrich=add_territory_figures, record=True)


@partner_tool(module="PRT013")
async def get_territory_totals(
    config: RunnableConfig,
    state_id: Text("Only this state, from list_states") = None,
    level: Choice("Territory level", "TERRITORY", "SUBZONE", "REGION") = None,
    division_id: Num("Only this division, from list_divisions") = None,
):
    """Totals over ALL the partner's territories, not one page: how many there are, active, assigned (a dealer is mapped) and
    unassigned with the percentage and the names of the unassigned ones (up to 20), split children, counts by level, by state and
    by custom zone (territories, assigned, dealers, mandals), the dealers, sub-dealers and retailers mapped, dealers per
    territory and the territories with the most dealers, and coverage (districts, mandals, villages, and territories that cover no
    mandal). Use for "how many territories have no dealer", "which state has the most territories", "how many dealers per
    territory". If the note says scan.complete is false, only the newest territories were read and the figures are partial."""
    args = dict(state_id=state_id, level=level, division_id=division_id)
    scan, failure = await scan_orders(config, "/admin/territory/", args, fields=TERRITORY_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **summarise_territories(scan.rows)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())
