"""Dashboard (PRT001): partner_service/router.py /partners/dashboard-overview.

The one read route behind the partner's own dashboard. The tool exposes all of its window controls (preset range, custom
dates, month, year, trend grouping) and flattens the payload to named figures (see dashboard_metrics.py).
"""
from typing import Annotated, Literal, Optional

from langchain_core.runnables import RunnableConfig
from pydantic import Field

from tools._base import Choice, DateFrom, DateTo, Num, call, partner_tool
from tools.partner.dashboard.metrics import PARTNER_DASHBOARD_FIELDS, add_dashboard_figures


@partner_tool(module="PRT001")
async def get_dashboard_overview(
    config: RunnableConfig,
    range: Choice("Preset window; overrides every other window choice", "this_month", "last_month", "last_3_months") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    timeframe: Choice("month or year = a calendar month or year chosen with month and year; day or week = the last 1 or 7 days", "day", "week", "month", "year") = None,
    month: Num("Calendar month 1 to 12", ge=1, le=12) = None,
    year: Num("Calendar year, for example 2026", ge=2000, le=2100) = None,
    group_by: Choice("How the trend is bucketed", "day", "week", "month") = None,
    trend_period: Annotated[
        Optional[Literal[7, 30, 90, 365]],
        Field(description="Rolling window in days when no other window is given: 7 week, 30 month, 90 quarter, 365 year")] = None,
    indent_limit: Num("How many pending indents to include, 0 to 50 (default 5)", ge=0, le=50) = None,
):
    """The partner's own dashboard in one call: how many dealers, sub-dealers and retailers it has (with the change), revenue
    for today, this week, this month and this year against the one before, the sales and order trend with its total, average
    order value and best bucket, stock health (healthy, low and out of stock SKUs with shares) and the latest pending dealer
    indents with how long each has waited. Pick the window with range (this_month, last_month, last_3_months), with
    date_from and date_to together (up to 366 days, not in the future), with timeframe plus month and year, or with
    trend_period; the default is the last 30 days. group_by sets the trend buckets. Use for "how is my business doing",
    "what needs attention", "sales last month" or "how many dealers do I have". For one specific list ask the specific tool
    instead: orders, invoices, indents or stock."""
    return await call(config, "/partners/dashboard-overview", dict(
        range=range, from_date=date_from, to_date=date_to, timeframe=timeframe, month=month, year=year, group_by=group_by,
        period=trend_period, indent_limit=indent_limit), fields=PARTNER_DASHBOARD_FIELDS, enrich=add_dashboard_figures, record=True)
