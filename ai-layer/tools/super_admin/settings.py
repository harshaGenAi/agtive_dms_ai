"""System and app configuration: admin_service /admin/settings, /admin/app-config/*, referral settings,
and the audit-log filter lists.

Not exposed: PUT /admin/settings and POST /admin/app-config/publish (writes).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Num, Required, Skip, Text, call, super_admin_tool


@super_admin_tool()
async def admin_get_system_settings(config: RunnableConfig):
    """The platform's system settings: platform name, session timeout, file upload size limit, default page size and language, log retention days, maintenance mode and whether registration is allowed. Use for "is maintenance mode on". For app config use admin_get_current_app_config."""
    return await call(config, "/admin/settings")


@super_admin_tool()
async def admin_get_current_app_config(config: RunnableConfig):
    """The mobile app configuration that is live now: config version, minimum supported version, maintenance, app update, what's new, feature flags, remote settings and localization. Says so if nothing is published. For older versions use admin_list_app_config_history."""
    return await call(config, "/admin/app-config/current")


@super_admin_tool()
async def admin_list_app_config_history(
    config: RunnableConfig, skip: Skip = None, limit: Num("Rows to return, 1 to 100", ge=1, le=100) = None,
):
    """One page of every published app-config version, newest first, with version number, feature flags, maintenance and update settings. Use for "what app config versions were published". For the live one use admin_get_current_app_config."""
    return await call(config, "/admin/app-config/history", dict(skip=skip, limit=limit))


@super_admin_tool()
async def admin_get_app_config_version(
    config: RunnableConfig, version: Required("Version number (an integer) from admin_list_app_config_history"),
):
    """One published app-config version in full: feature flags, maintenance, app update, what's new, remote settings and localization. Needs the version number (an integer) from admin_list_app_config_history. For the live version use admin_get_current_app_config."""
    return await call(config, "/admin/app-config/{version}", dict(version=version))


@super_admin_tool()
async def admin_get_referral_settings(config: RunnableConfig):
    """The platform-wide referral reward settings: referrer reward points, referee reward points, points expiry days and whether the program is active. Use for "how many points does a referral earn". For reward usage figures use admin_get_reward_analytics."""
    return await call(config, "/referral/settings")


@super_admin_tool()
async def admin_get_audit_log_filters(
    config: RunnableConfig, actor_user_id: Text("Narrow to one person's audit logs, user id") = None,
):
    """The entity types, actions and statuses that actually appear in the audit logs, optionally for one person's logs. Use to find valid filter values before searching audit logs, for example "what kinds of actions are logged". It returns filter options, not log entries."""
    return await call(config, "/audit-logs/filters", dict(actor_user_id=actor_user_id))
