"""Sub-Dealer settings (SDL006): auth_service settings_router and /auth/sessions. Every route reads the
caller's own account from the login and has no role check, so both Sub-Dealer roles are listed.

Not exposed: all writes (enable/disable 2FA, update notification or language preference, change or
reset password, logout-others); login, OTP, token and logout routes (credentials and tokens);
/auth/menu and /auth/debug-menu; /auth/sessions (device and IP detail, low value in chat);
/settings/language and /legal/* (static preferences and documents); the org profile
(GET /dealers/{id} returns PAN, Aadhaar and bank details, dealer_service/router.py:977, so it is not
wrapped). No sub-dealer org-settings route exists in the backend.
"""
from langchain_core.runnables import RunnableConfig

from .._base import call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL006", roles=BOTH)
async def get_sub_dealer_notification_preferences(config: RunnableConfig):
    """The signed-in user's notification settings: which channels (email, push and so on) are on and
    which notification types are enabled. Use for "which notifications do I get". For the
    notifications themselves use list_sub_dealer_notifications."""
    return await call(config, "/settings/notifications")


@sub_dealer_tool(module="SDL006", roles=BOTH)
async def get_sub_dealer_two_factor_settings(config: RunnableConfig):
    """Two-step verification status for the signed-in user: enabled or not, method, available methods,
    last login time and trusted devices. Use for "is 2FA on for my account". Does not show codes or
    secrets."""
    return await call(config, "/settings/2fa")
