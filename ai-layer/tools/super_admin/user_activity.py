"""Live and recent user activity: admin_service /admin/user-activity/*.

"Active" means seen within window_minutes (default 15). user_type is one of dealers, sub_dealers,
retailers, end_users. Geography filters take ids from the geography masters.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Num, Skip, Text, call, super_admin_tool

UserType = Choice("Kind of user", "dealers", "sub_dealers", "retailers", "end_users")
Window = Num("Count users seen in the last N minutes (default 15)", ge=1, le=1440)
StateId = Text("State id")
TerritoryId = Num("Territory id")
DivisionId = Num("Division id")
ZoneId = Num("Custom zone id")


@super_admin_tool()
async def admin_get_active_users_summary(
    config: RunnableConfig, window_minutes: Window = None, user_type: UserType = None,
    state_id: StateId = None, territory_id: TerritoryId = None, division_id: DivisionId = None, zone_id: ZoneId = None,
):
    """How many users are active right now, with the split by user type."""
    return await call(config, "/admin/user-activity/summary", locals())


@super_admin_tool()
async def admin_get_active_users_trend(
    config: RunnableConfig, range: Choice("Time range", "15min", "30min", "1h", "6h", "24h") = None,
):
    """Active users over time, as a trend for the chosen range."""
    return await call(config, "/admin/user-activity/trend", locals())


@super_admin_tool()
async def admin_list_live_user_activity(
    config: RunnableConfig, window_minutes: Window = None, user_type: UserType = None,
    search: Text("User name or phone") = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None, skip: Skip = None, limit: Limit = None,
):
    """The users who are active right now, one row each."""
    return await call(config, "/admin/user-activity/live", locals())


@super_admin_tool()
async def admin_get_active_users_by_geography(
    config: RunnableConfig, window_minutes: Window = None, group_by: Choice("Group by", "state", "city") = None,
    user_type: UserType = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None,
):
    """Active users grouped by state or city."""
    return await call(config, "/admin/user-activity/geography", locals())
