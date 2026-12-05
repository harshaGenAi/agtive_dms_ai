"""Live and recent user activity: admin_service /admin/user-activity/*.

"Active" means seen within window_minutes (default 15). user_type is one of dealers, sub_dealers, retailers, end_users. Geography
filters take ids from the geography masters. Rows describe people, so session ids, user ids and IP addresses are never returned
(super_admin_user_activity_metrics.py). Every field left out is listed in tasks/2026-12-04/super_admin-user_activity-admuser_activity/.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Limit, Num, Skip, Text, call, package_result, super_admin_tool
from tools.super_admin.user_activity.totals import scan_live
from tools.super_admin.user_activity.metrics import (GEOGRAPHY_FIELDS, LIVE_FIELDS, LIVE_SCAN_FIELDS, SUMMARY_FIELDS, TREND_FIELDS,
                                                add_live_page_figures, add_summary_figures, add_trend_figures,
                                                make_geography_figures, summarise_live)

UserType = Choice("Kind of user", "dealers", "sub_dealers", "retailers", "end_users")
Window = Num("Count users seen in the last N minutes (default 15)", ge=1, le=1440)
StateId = Text("State id")
TerritoryId = Num("Territory id")
DivisionId = Num("Division id")
ZoneId = Num("Custom zone id")
DEFAULT_PAGE = 25


@super_admin_tool()
async def admin_get_active_users_summary(
    config: RunnableConfig, window_minutes: Window = None, user_type: UserType = None,
    state_id: StateId = None, territory_id: TerritoryId = None, division_id: DivisionId = None, zone_id: ZoneId = None,
):
    """How many people are active right now (seen in the last N minutes, default 15): total, change against the window before, and for dealers, sub dealers, retailers and end users each the count, change and share, plus the largest group and the groups with nobody active. One count per person. Partner staff and admins are not counted. Use for "how many users are online". Filter by user type or location. For the people use admin_list_live_user_activity."""
    return await call(config, "/admin/user-activity/summary", dict(
            window_minutes=window_minutes, user_type=user_type, state_id=state_id, territory_id=territory_id,
            division_id=division_id, zone_id=zone_id), fields=SUMMARY_FIELDS, record=True, enrich=add_summary_figures)


@super_admin_tool()
async def admin_get_active_users_trend(
    config: RunnableConfig, range: Choice("Time range", "15min", "30min", "1h", "6h", "24h") = None,
):
    """Active users over time for a chosen range (15min to 24h, default 1h): at most 48 evenly spaced snapshot points with counts per user type, plus a summary over every snapshot (first, latest, peak, lowest, average, change, per-type average and peak, gaps between snapshots). Use for "how did active users change today" or "when was the peak". No location filter exists. For the current number use admin_get_active_users_summary."""
    return await call(config, "/admin/user-activity/trend", dict(range=range), fields=TREND_FIELDS, record=True, enrich=add_trend_figures)


@super_admin_tool()
async def admin_list_live_user_activity(
    config: RunnableConfig, window_minutes: Window = None, user_type: UserType = None,
    search: Text("User or organisation name") = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None, skip: Skip = None, limit: Limit = None,
):
    """One page (25 by default) of open login sessions, newest first, one row each: masked name, kind of user, city and state of the login, device, last seen, minutes since, online flag (seen in the last 2 minutes). A person on two devices shows twice. No phone, id or IP address. The note has this page's counts and the total. Use for "who is online" or "which dealers are active". Filter by user type, name search or location. For counts over everyone use admin_get_live_activity_totals or admin_get_active_users_summary."""
    return await call(config, "/admin/user-activity/live", dict(
            window_minutes=window_minutes, user_type=user_type, search=search, state_id=state_id,
            territory_id=territory_id, division_id=division_id, zone_id=zone_id, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=LIVE_FIELDS, enrich=add_live_page_figures)


@super_admin_tool()
async def admin_get_active_users_by_geography(
    config: RunnableConfig, window_minutes: Window = None, group_by: Choice("Group by", "state", "city") = None,
    user_type: UserType = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None,
    limit: Num("How many groups to return, default 25", ge=1, le=100) = None,
):
    """Active people right now grouped by state or city (25 groups by default, ranked), each with its count and share, plus the people with no known location, the total of all active people, the top group and the users in groups not shown. Use for "which states have the most active users". Filter by user type or area. For the overall count use admin_get_active_users_summary."""
    return await call(config, "/admin/user-activity/geography", dict(
            window_minutes=window_minutes, group_by=group_by, user_type=user_type, state_id=state_id,
            territory_id=territory_id, division_id=division_id, zone_id=zone_id),
            fields=GEOGRAPHY_FIELDS, record=True, enrich=make_geography_figures(limit or DEFAULT_PAGE))


@super_admin_tool()
async def admin_get_live_activity_totals(
    config: RunnableConfig, window_minutes: Window = None, user_type: UserType = None,
    search: Text("User or organisation name") = None, state_id: StateId = None, territory_id: TerritoryId = None,
    division_id: DivisionId = None, zone_id: ZoneId = None,
):
    """Counts over EVERY open session in the window (up to 2,000 read, the note says when cut), not one page: sessions, distinct people, people online right now (last 2 minutes), people with more than one session, split by kind of user, state, city (top 15) and device (top 10), people with no state, and how many were seen within 2, 5, 10 and 15 minutes. No names, ids or IP addresses are returned. Use for "how many dealers are online right now", "which states are online" or "what devices are in use". Filter like admin_list_live_user_activity."""
    args = dict(window_minutes=window_minutes, user_type=user_type, search=search, state_id=state_id,
                territory_id=territory_id, division_id=division_id, zone_id=zone_id)
    scan, failure = await scan_live(config, "/admin/user-activity/live", args, fields=LIVE_SCAN_FIELDS)
    if failure:
        return failure
    data = {"window_minutes": window_minutes or 15, **summarise_live(scan.rows),
            "meaning": "sessions are open logins; distinct_people counts each person once, as the summary does"}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())
