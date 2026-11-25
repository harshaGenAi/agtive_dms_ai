"""Account settings (PRT010): auth_service/router.py (settings_router, sessions) and
app_config_service legal routes. Every route reads the caller's own account from the login.

Not exposed: all writes (enable/disable 2FA, change 2FA method, remove trusted device, update
notification or language preference, logout-others, change/reset/forgot password); login, OTP, token
refresh, signup and logout routes (credentials and tokens); /auth/menu and /auth/debug-menu (the chat
already reads the menu, debug-menu leaks module internals); /admin/roles, /admin/settings, /admin/
app-config and /admin/legal (Super Admin only); public /app-config (mobile launch config, needs
platform and build number); /legal/{type}/view (HTML) and /legal/{type}/accept (write). No partner
org-settings route exists in the backend: org profile lives in the dealer/partner modules.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Required, call, partner_tool


@partner_tool(module="PRT010")
async def get_notification_preferences(config: RunnableConfig):
    """The signed-in user's notification settings: which channels (email, push and so on) are on and
    which notification types are enabled."""
    return await call(config, "/settings/notifications")


@partner_tool(module="PRT010")
async def get_language_preference(config: RunnableConfig):
    """The signed-in user's selected language and the languages available."""
    return await call(config, "/settings/language")


@partner_tool(module="PRT010")
async def get_two_factor_settings(config: RunnableConfig):
    """Two-step verification status for the signed-in user: enabled or not, the method, available
    methods, last login and the trusted devices. Does not show codes or secrets."""
    return await call(config, "/settings/2fa")


@partner_tool(module="PRT010")
async def list_my_login_sessions(config: RunnableConfig):
    """The signed-in user's active login sessions: device, location, IP address, when started, last
    seen and which one is the current session. Use for 'where am I logged in'."""
    return await call(config, "/auth/sessions")


@partner_tool(module="PRT010")
async def get_legal_document_info(
    config: RunnableConfig,
    doc_type: Required("Document: privacy_policy or terms_conditions"),
):
    """Title, current version, effective date and link of the published Privacy Policy or Terms and
    Conditions."""
    return await call(config, "/legal/{doc_type}", locals())
