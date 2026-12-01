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
    """How many users are active right now (seen in the last N minutes, default 15): total, change percent and split by user type. Use for "how many users are online". Filter by user type or location. For the people use admin_list_live_user_activity."""
    return await call(config, "/admin/user-activity/summary", dict(
            window_minutes=window_minutes, user_type=user_type, state_id=state_id, territory_id=territory_id,
            division_id=division_id, zone_id=zone_id))


@super_admin_tool()
async def admin_get_active_users_trend(
    config: RunnableConfig, range: Choice("Time range", "15min", "30min", "1h", "6h", "24h") = None,
):
    """Active users over time as a trend for a chosen range (15min to 24h): time points with counts. Use for "how did active users change today". For the current number use admin_get_active_users_summary."""
    return await call(config, "/admin/user-activity/trend", dict(range=range))


@super_admin_tool()
async def admin_list_live_user_activity(
    config: RunnableConfig, window_minutes: Window = None, user_type: UserType = None,
    search: Text("User name or phone") = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None, skip: Skip = None, limit: Limit = None,
):
    """One page of the users who are active right now, one row each, seen within the last N minutes (default 15), with the total. Use for "who is online". Filter by user type, search or location. For counts use admin_get_active_users_summary."""
    return await call(config, "/admin/user-activity/live", dict(
            window_minutes=window_minutes, user_type=user_type, search=search, state_id=state_id,
            territory_id=territory_id, division_id=division_id, zone_id=zone_id, skip=skip, limit=limit))


@super_admin_tool()
async def admin_get_active_users_by_geography(
    config: RunnableConfig, window_minutes: Window = None, group_by: Choice("Group by", "state", "city") = None,
    user_type: UserType = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None,
):
    """Active users right now grouped by state or city, with totals and the count without a known location. Use for "which states have the most active users". Filter by user type or area. For the overall count use admin_get_active_users_summary."""
    return await call(config, "/admin/user-activity/geography", dict(
            window_minutes=window_minutes, group_by=group_by, user_type=user_type, state_id=state_id,
            territory_id=territory_id, division_id=division_id, zone_id=zone_id))
