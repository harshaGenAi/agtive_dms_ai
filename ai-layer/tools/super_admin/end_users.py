"""End users (Farmer, Influencer, FPO and other mobile user types): user_service /users/end-users/*.

type_name is the user type as the backend names it (e.g. Farmer, Influencer, Fpo). Not org scoped.
Not exposed: create, update, status and delete routes.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Num, Required, Skip, Text, call, super_admin_tool

TypeName = Required("User type name, e.g. Farmer, Influencer, Fpo")
UserId = Required("User id (UUID) from admin_list_end_users")


@super_admin_tool()
async def admin_list_end_users(
    config: RunnableConfig, type_name: TypeName, search: Text("Name, phone or email") = None,
    kyc_status: Text("KYC status") = None, territory_id: Num("Territory id") = None,
    is_active: Flag("Only active (true) or inactive (false) users") = None,
    org_id: Text("Only users linked to this partner id") = None,
    account_status: Text("all, active or inactive") = None,
    sort_by: Text("Sort field") = None, sort_order: Choice("Sort direction", "asc", "desc") = None,
    skip: Skip = None, limit: Limit = None,
):
    """One page of end users of one type (for example Farmer, Influencer, Fpo) across the platform, with account status and mapped dealer. Use for "which farmers are inactive". Filter by search, KYC status, territory, active state or partner. For counts use admin_get_end_user_metrics."""
    return await call(config, "/users/end-users/{type_name}", dict(
            type_name=type_name, search=search, kyc_status=kyc_status, territory_id=territory_id,
            is_active=is_active, org_id=org_id, account_status=account_status, sort_by=sort_by,
            sort_order=sort_order, skip=skip, limit=limit))


@super_admin_tool()
async def admin_get_end_user_metrics(config: RunnableConfig, type_name: TypeName):
    """Headline counts for one end-user type (for example Farmer, Fpo): user level and engagement figures across the platform. Use for "how many farmers are active". For the actual users use admin_list_end_users."""
    return await call(config, "/users/end-users/{type_name}/metrics", dict(type_name=type_name))


@super_admin_tool()
async def admin_get_end_user(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """One end user's full detail: name, email, mobile (masked), active and account status, deactivation reason and created date. Needs the type name and the user id from admin_list_end_users. Use for "show details of this farmer"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}", dict(type_name=type_name, user_id=user_id))


@super_admin_tool()
async def admin_list_end_user_activities(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """One end user's activities: activity id, name, location, date and rating. Needs the type name and the user id from admin_list_end_users. Use for "what activities has this farmer done". For one activity's detail use admin_get_end_user_activity."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/activities", dict(
            type_name=type_name, user_id=user_id))


@super_admin_tool()
async def admin_get_end_user_activity(
    config: RunnableConfig, type_name: TypeName, user_id: UserId,
    activity_id: Required("Activity id from admin_list_end_user_activities"),
):
    """One activity of an end user in detail: target dealers, completion request, history, sections and details. Needs the type name, user id from admin_list_end_users and the activity id from admin_list_end_user_activities. Use for "show this activity"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/activities/{activity_id}", dict(
            type_name=type_name, user_id=user_id, activity_id=activity_id))


@super_admin_tool()
async def admin_list_end_user_feedback(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Feedback for one end user: overall rating, rating distribution, total reviews and the reviews. Needs the type name and the user id from admin_list_end_users. Use for "what ratings has this farmer received"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/feedback", dict(type_name=type_name, user_id=user_id))


@super_admin_tool()
async def admin_list_end_user_groups(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Groups one end user belongs to: group name, leader, members count and created date. Needs the type name and the user id from admin_list_end_users. Use for "which groups is this farmer in"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/groups", dict(type_name=type_name, user_id=user_id))


@super_admin_tool()
async def admin_list_end_user_members(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Members linked to one end user, for example an FPO's farmers: name, mobile (masked), village, active flag and joined date. Needs the type name and the user id from admin_list_end_users. Use for "who are the members of this FPO"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/members", dict(type_name=type_name, user_id=user_id))


@super_admin_tool()
async def admin_list_end_user_orders(
    config: RunnableConfig, type_name: TypeName, user_id: UserId, skip: Skip = None, limit: Limit = None,
):
    """One page of orders placed by one end user: order number, products, quantity, value, date and status. Needs the type name and the user id from admin_list_end_users. Use for "what did this farmer order". For platform-wide order figures use admin_get_order_analytics."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/orders", dict(
            type_name=type_name, user_id=user_id, skip=skip, limit=limit))
