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
    """End users of one type, with filters."""
    return await call(config, "/users/end-users/{type_name}", locals())


@super_admin_tool()
async def admin_get_end_user_metrics(config: RunnableConfig, type_name: TypeName):
    """Headline counts for one end-user type."""
    return await call(config, "/users/end-users/{type_name}/metrics", locals())


@super_admin_tool()
async def admin_get_end_user(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """One end user's full detail."""
    return await call(config, "/users/end-users/{type_name}/{user_id}", locals())


@super_admin_tool()
async def admin_list_end_user_activities(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """One end user's activities."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/activities", locals())


@super_admin_tool()
async def admin_get_end_user_activity(
    config: RunnableConfig, type_name: TypeName, user_id: UserId,
    activity_id: Required("Activity id from admin_list_end_user_activities"),
):
    """One activity of an end user, in detail."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/activities/{activity_id}", locals())


@super_admin_tool()
async def admin_list_end_user_feedback(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Feedback given by or about one end user."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/feedback", locals())


@super_admin_tool()
async def admin_list_end_user_groups(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Groups one end user belongs to."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/groups", locals())


@super_admin_tool()
async def admin_list_end_user_members(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Members linked to one end user (for example an FPO's members)."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/members", locals())


@super_admin_tool()
async def admin_list_end_user_orders(
    config: RunnableConfig, type_name: TypeName, user_id: UserId, skip: Skip = None, limit: Limit = None,
):
    """Orders placed by one end user."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/orders", locals())
