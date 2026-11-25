"""Dashboard (PRT001): partner_service/router.py."""
from typing import Literal, Optional

from langchain_core.runnables import RunnableConfig
from pydantic import Field
from typing import Annotated

from .._base import Num, call, partner_tool


@partner_tool(module="PRT001")
async def get_dashboard_overview(
    config: RunnableConfig,
    trend_period: Annotated[
        Optional[Literal[7, 30, 90, 365]],
        Field(description="Trend window in days: 7 week, 30 month, 90 quarter, 365 year")] = None,
    indent_limit: Num("How many pending indents to include, 1 to 50", ge=1, le=50) = None,
):
    """The partner's own dashboard in one call: headline numbers, the sales trend, stock
    health and the latest pending dealer indents. Use for broad questions like "how is my
    business doing" or "what needs attention"."""
    return await call(config, "/partners/dashboard-overview", locals())
