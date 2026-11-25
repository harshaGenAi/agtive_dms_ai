"""Dealer dashboard (DLR001): dealer_service/router.py.

The {org_id} in these paths is the logged-in dealer's own id, filled from the login. The
backend only lets a dealer open its own dashboard (admins or self), and the other two routes
check only that you are logged in, so the id must never come from the model.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Num, Text, call, dealer_tool


@dealer_tool(module="DLR001")
async def get_my_dashboard(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7 week, 30 month, 90 quarter, 365 year", ge=7, le=365) = None,
    child_id: Text("Only this sub-dealer or retailer under the dealer") = None,
    state: Text("Only this state") = None,
    territory_id: Num("Only this territory id") = None,
    indent_limit: Num("How many pending indent requests to include, 1 to 50", ge=1, le=50) = None,
):
    """The dealer's own dashboard in one call: KPIs, sales and order trend, stock health,
    receivables ageing and pending indent requests from sub-dealers. Use for broad questions like
    "how is my business doing" or "what needs attention"."""
    return await call(config, "/dealers/{org_id}/dashboard-overview", locals())


@dealer_tool(module="DLR001")
async def get_my_performance(
    config: RunnableConfig,
    period: Num("Window in days, 7 to 365: 7, 30, 90 or 365", ge=7, le=365) = None,
):
    """The dealer's own performance figures for a period: sales, orders, collections and
    growth against the previous period."""
    return await call(config, "/dealers/{org_id}/performance", locals())
