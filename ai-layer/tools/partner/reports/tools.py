"""Reports and analytics (PRT009): reports_service/router.py. Scoped from the login; no partner
id can be passed (doc 18). Order, invoice, indent and inventory analytics live with their modules.

Each tool flattens the backend's screen-shaped payload to named figures and adds shares and ratios (see report_metrics.py);
warehouse ids, colours and display labels are dropped.

Not exposed: /admin/analytics/* (Super Admin analytics, not partner scoped) and its export (binary).
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Num, Text, call, partner_tool
from tools.partner.reports.metrics import (PARTNER_FILTER_FIELDS, PARTNER_INVENTORY_FIELDS, PARTNER_REWARD_FIELDS, add_filter_figures,
                             add_inventory_figures, add_reward_figures)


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
    """Returns the partner's inventory report for a period (default this month): total inventory value, active SKUs, low
    and out of stock counts and turnover rate, each with its change against the period before; stock positions in, low and out
    of stock with the share at risk; inventory value by category with shares; the fast moving and slow moving items (slow ones
    with stock on hand and age, and how many sold nothing); stock aging by bucket with shares, the share older than 90 days and
    the split by warehouse; and the backend's insights. Filters by geography and category; geography applies only with
    warehouseScope network. limit sets the rows in the fast and slow lists (default 5). For plain stock quantities use
    get_stock_report."""
    return await call(config, "/reports/partner/inventory", dict(
            stateId=stateId, territoryId=territoryId, divisionId=divisionId, zoneId=zoneId,
            customZoneId=customZoneId, fromDate=fromDate, toDate=toDate, categoryId=categoryId,
            agingCriteria=agingCriteria, agingMetric=agingMetric, warehouseScope=warehouseScope,
            valuationBasis=valuationBasis, limit=limit), fields=PARTNER_INVENTORY_FIELDS, enrich=add_inventory_figures, record=True)


@partner_tool(module="PRT009")
async def get_rewards_report(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns the partner's own loyalty and rewards figures for a period (default last 30 days): points issued and redeemed,
    active members and redemption rate, each with its change against the period before, net points and points per member;
    the points trend, the top redeemed rewards with their share, members and share per tier, and each program's issued and
    redeemed points with its redemption rate. Use for "how are my reward points doing" or "which reward is redeemed most"."""
    return await call(config, "/reports/partner/rewards", dict(date_from=date_from, date_to=date_to),
                      fields=PARTNER_REWARD_FIELDS, enrich=add_reward_figures, record=True)


@partner_tool(module="PRT009")
async def get_report_filters(
    config: RunnableConfig,
    stateId: Text("Narrow territories, divisions and zones to this state id") = None,
    scope: Choice("network = only geography the partner has entities in (default); all = every master", "network", "all") = None,
    warehouseScope: Choice("Scope the category options are drawn from", "own", "network") = None,
):
    """Returns the filter options for the partner's reports: states, territories, divisions, zones,
    custom zones, product categories and aging choices, with their ids. Call it to find the ids to
    pass to get_inventory_report; it holds no report figures. The note has the count of each list."""
    return await call(config, "/reports/partner/filters", dict(stateId=stateId, scope=scope, warehouseScope=warehouseScope),
                      fields=PARTNER_FILTER_FIELDS, enrich=add_filter_figures, record=True)
