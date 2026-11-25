"""System and app configuration: admin_service /admin/settings, /admin/app-config/*, referral settings,
and the audit-log filter lists.

Not exposed: PUT /admin/settings and POST /admin/app-config/publish (writes).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Num, Required, Skip, Text, call, super_admin_tool


@super_admin_tool()
async def admin_get_system_settings(config: RunnableConfig):
    """The platform's system settings."""
    return await call(config, "/admin/settings")


@super_admin_tool()
async def admin_get_current_app_config(config: RunnableConfig):
    """The app configuration that is live now. Says so if nothing has been published yet."""
    return await call(config, "/admin/app-config/current")


@super_admin_tool()
async def admin_list_app_config_history(
    config: RunnableConfig, skip: Skip = None, limit: Num("Rows to return, 1 to 100", ge=1, le=100) = None,
):
    """Every published app-config version, newest first."""
    return await call(config, "/admin/app-config/history", locals())


@super_admin_tool()
async def admin_get_app_config_version(
    config: RunnableConfig, version: Required("Version number (an integer) from admin_list_app_config_history"),
):
    """One published app-config version."""
    return await call(config, "/admin/app-config/{version}", locals())


@super_admin_tool()
async def admin_get_referral_settings(config: RunnableConfig):
    """The platform-wide referral reward settings."""
    return await call(config, "/referral/settings")


@super_admin_tool()
async def admin_get_audit_log_filters(
    config: RunnableConfig, actor_user_id: Text("Narrow to one person's audit logs, user id") = None,
):
    """The entity types, actions and statuses that actually appear in the audit logs."""
    return await call(config, "/audit-logs/filters", locals())
