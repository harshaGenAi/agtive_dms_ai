"""Reports and analytics (PRT009): reports_service/router.py. Scoped from the login; no partner
id can be passed (doc 18). Order, invoice, indent and inventory analytics live with their modules.

Not exposed: /admin/analytics/* (Super Admin analytics, not partner scoped) and its export (binary).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Num, Text, call, partner_tool


@partner_tool(module="PRT009")
async def get_inventory_report(
    config: RunnableConfig,
    stateId: Text("State id; omit for all states") = None,
    territoryId: Num("Territory id; omit for all") = None,
    divisionId: Num("Division id; omit for all") = None,
    zoneId: Text("Zone id, from get_report_filters; omit for all") = None,
    customZoneId: Num("Custom zone id, when the territory uses one") = None,
    fromDate: Text("Period start, YYYY-MM-DD; default 1st of this month") = None,
    toDate: Text("Period end, YYYY-MM-DD; default today") = None,
    categoryId: Text("Product category id, from get_report_filters") = None,
    agingCriteria: Choice("Slow moving report: no movement for at least this many days", "30+", "60+", "90+", "120+") = None,
    agingMetric: Choice("Stock aging measure", "value", "quantity") = None,
    warehouseScope: Choice("own = only the partner's own warehouses (default); network = the partner plus every dealer, sub-dealer and retailer under it", "own", "network") = None,
    valuationBasis: Choice("Price used to value stock", "selling", "standard") = None,
    limit: Num("Rows per ranked report (fast and slow moving), 1 to 50", ge=1, le=50) = None,
):
    """Inventory report for the partner: KPI cards, stock valuation, fast and slow moving items, stock
    aging and generated insights. Geography filters only apply with warehouseScope=network."""
    return await call(config, "/reports/partner/inventory", locals())


@partner_tool(module="PRT009")
async def get_rewards_report(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """The partner's own loyalty and rewards figures for a period (default last 30 days)."""
    return await call(config, "/reports/partner/rewards", locals())


@partner_tool(module="PRT009")
async def get_report_filters(
    config: RunnableConfig,
    stateId: Text("Narrow territories, divisions and zones to this state id") = None,
    scope: Choice("network = only geography the partner has entities in (default); all = every master", "network", "all") = None,
    warehouseScope: Choice("Scope the category options are drawn from", "own", "network") = None,
):
    """Filter options for the partner's reports: states, territories, divisions, zones, product
    categories and aging choices, with their ids. Use to find ids to pass to get_inventory_report."""
    return await call(config, "/reports/partner/filters", locals())
