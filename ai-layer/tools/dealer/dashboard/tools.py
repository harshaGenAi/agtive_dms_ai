"""Dealer dashboard (DLR001): dealer_service/router.py.

The {org_id} in these paths is the logged-in dealer's own id, filled from the login. The
backend only lets a dealer open its own dashboard (admins or self), and the other two routes
check only that you are logged in, so the id must never come from the model.

What the backend calls "sales" here is what the dealer BOUGHT from its partner (see dealer_dashboard_metrics.py), so the
figures are named bought_value and bought_orders. The fields left out, and why, are listed in
tasks/2026-12-01/dealer-dashboard-dlr001/.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Num, Text, call, dealer_tool
from tools.dealer.dashboard.metrics import (DEALER_DASHBOARD_FIELDS, DEALER_PERFORMANCE_FIELDS, add_dashboard_figures,
                                       add_performance_figures)


@dealer_tool(module="DLR001")
async def get_my_dashboard(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7 week, 30 month, 90 quarter, 365 year", ge=7, le=365) = None,
    child_id: Text("Only this sub-dealer or retailer under the dealer") = None,
    state: Text("Only this state") = None,
    territory_id: Num("Only this territory id") = None,
    indent_limit: Num("How many pending indent requests to include, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """The dealer's own dashboard in one call. Over the window (default 30 days): what the dealer BOUGHT from its partner
    (bought_value and bought_orders, each with the change against the window before and that window's value, cancelled orders
    included), average order value, the trend by day, week or month with its total, best bucket and latest change, stock
    health (healthy, low and out of stock SKUs with shares), the money its sub-dealers and retailers owe it with the ageing
    (not due, past due, more than 30 and more than 60 days late) and the indents they raised that wait for its decision, each
    with how long it has waited. What the dealer SOLD is not on the dashboard: for sales to its network use
    get_my_order_totals. child_id, state and territory_id narrow only the receivables and the indents. Use for "how is my
    business doing", "what needs attention", "how much do my sub-dealers owe me" or "how many indents are waiting". For the
    purchases by product use get_my_performance; for one list ask the specific tool (orders, invoices, indents, stock)."""
    window = period or 30
    return await call(config, "/dealers/{org_id}/dashboard-overview", dict(
            period=period, child_id=child_id, state=state, territory_id=territory_id, indent_limit=indent_limit),
            fields=DEALER_DASHBOARD_FIELDS, enrich=lambda rows: add_dashboard_figures(rows, window), record=True)


@dealer_tool(module="DLR001")
async def get_my_performance(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7, 30, 90 or 365 (it sets only the weekly chart)", ge=7, le=365) = None,
):
    """The dealer's own purchase performance. `lifetime` holds the all-time figures (everything the dealer ever bought from its
    partner, cancelled orders included, the indents it ever raised, and the deliveries made today); the weekly chart covers
    the period with its total, best week and latest change; the product trends compare this month so far with last month for
    the ten products bought most, each with change_qty, change_pct and up, down, new, stopped or flat, plus the biggest riser and
    faller. Satisfaction is always empty on the backend, so it is not returned. Use for "which products am I buying more of" or
    "how were my purchases over the last 90 days". For sales to the dealer's network use get_my_order_totals; for the wider
    business overview use get_my_dashboard."""
    window = period or 30
    return await call(config, "/dealers/{org_id}/performance", dict(period=period),
                      fields=DEALER_PERFORMANCE_FIELDS, enrich=lambda rows: add_performance_figures(rows, window), record=True)
