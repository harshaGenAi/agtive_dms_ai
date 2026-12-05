"""Account settings (PRT010): auth_service/router.py (settings_router, sessions) and
app_config_service legal routes. Every route reads the caller's own account from the login.

Every tool keeps the fields a question needs and adds worked-out ones (see settings_metrics.py). The fields left out, and why, are
in tasks/2026-12-01/partner-settings-prt010/. Session and device ids and IP addresses are never returned.

Not exposed: all writes (enable/disable 2FA, change 2FA method, remove trusted device, update
notification, inventory or language preference, logout-others, change/reset/forgot password); login, OTP, token
refresh, signup and logout routes (credentials and tokens); /auth/menu and /auth/debug-menu (the chat
already reads the menu, debug-menu leaks module internals); /admin/roles, /admin/settings, /admin/
app-config and /admin/legal (Super Admin only); public /app-config (mobile launch config, needs
platform and build number); /legal/{type}/view (HTML) and /legal/{type}/accept (write). No partner
org-settings route exists in the backend: org profile lives in the dealer/partner modules.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Required, _result, call, partner_tool
from tools.partner.settings.metrics import (PARTNER_INVENTORY_PREFERENCE_FIELDS, PARTNER_LANGUAGE_FIELDS, PARTNER_LEGAL_FIELDS,
                               PARTNER_NOTIFICATION_FIELDS, PARTNER_SESSION_FIELDS, PARTNER_TWO_FACTOR_FIELDS,
                               add_inventory_preference_figures, add_language_figures, add_legal_figures, add_notification_figures,
                               add_session_figures, add_two_factor_figures, settings_overview)


@partner_tool(module="PRT010")
async def get_notification_preferences(config: RunnableConfig):
    """Returns the signed-in user's own notification settings: the four channels (app notifications, WhatsApp, SMS, email) and
    every kind of notification by category, each on or off. Already worked out: enabled_channels, disabled_channels,
    notification_types_total, notification_types_enabled, disabled_notifications (each as 'Category: label') and all_on. Use for
    "which notifications do I get" or "is WhatsApp on". It changes nothing."""
    return await call(config, "/settings/notifications", fields=PARTNER_NOTIFICATION_FIELDS, enrich=add_notification_figures, record=True)


@partner_tool(module="PRT010")
async def get_language_preference(config: RunnableConfig):
    """Returns the signed-in user's selected language (its code and its name, for example Telugu) and the languages available
    (code and name). Use for "what language is my portal in". For content languages use list_content_languages."""
    return await call(config, "/settings/language", fields=PARTNER_LANGUAGE_FIELDS, enrich=add_language_figures, record=True)


@partner_tool(module="PRT010")
async def get_two_factor_settings(config: RunnableConfig):
    """Returns the signed-in user's two-step verification status: enabled or not, the method, available methods, last login
    time and the trusted devices (name, whether it is this one, last login). Already worked out: is_enabled, device_count,
    other_device_count and days_since_last_login. Use for "is 2FA on for me". Does not show codes, secrets or device ids."""
    return await call(config, "/settings/2fa", fields=PARTNER_TWO_FACTOR_FIELDS, enrich=add_two_factor_figures, record=True)


@partner_tool(module="PRT010")
async def list_my_login_sessions(config: RunnableConfig):
    """Lists the signed-in user's active login sessions: device, location, when started, last seen and which one is the current
    session, with started_days_ago, last_seen_days_ago and is_stale (not used for 30 days). The note has session_totals
    (sessions, other sessions, devices, stale). IP addresses and session ids are not shown. Use for "where am I logged in" or
    "do I have old sessions". For other employees use get_employee_login_history."""
    return await call(config, "/auth/sessions", fields=PARTNER_SESSION_FIELDS, enrich=add_session_figures)


@partner_tool(module="PRT010")
async def get_legal_document_info(
    config: RunnableConfig,
    doc_type: Required("Document: privacy_policy or terms_conditions"),
):
    """Returns the title, current version, effective date and link of the published Privacy Policy
    (privacy_policy) or Terms and Conditions (terms_conditions), with is_published and days_since_effective. Use for "what is
    the latest privacy policy version". It gives details and the link, not the full text."""
    return await call(config, "/legal/{doc_type}", dict(doc_type=doc_type), fields=PARTNER_LEGAL_FIELDS,
                      enrich=add_legal_figures, record=True)


@partner_tool(module="PRT010")
async def get_inventory_preferences(config: RunnableConfig):
    """Returns the signed-in user's own stock alert settings: whether low stock, critical stock, expired stock, overstock and
    out of stock alerts are on or off, with enabled_alerts, disabled_alerts and all_on. Use for "which stock alerts do I get".
    It changes nothing. For the stock itself use get_critical_stock_alerts."""
    return await call(config, "/settings/inventory-preferences", fields=PARTNER_INVENTORY_PREFERENCE_FIELDS,
                      enrich=add_inventory_preference_figures, record=True)


@partner_tool(module="PRT010")
async def get_my_settings_overview(config: RunnableConfig):
    """Summarises the signed-in user's own account settings in one answer: two-step verification (on or off, method, other
    devices), the portal language, which notification channels are on and off and how many notification kinds are on (with the
    ones that are off), which stock alerts are on and off, and how many login sessions are open (and how many are not this
    one). If a part could not be read the note lists it under unavailable. Use for "what are my settings" or "is my account
    secure". It changes nothing; for the detail of one part use the matching tool."""
    reads = {
        "notifications": ("/settings/notifications", PARTNER_NOTIFICATION_FIELDS, add_notification_figures, True),
        "language": ("/settings/language", PARTNER_LANGUAGE_FIELDS, add_language_figures, True),
        "two_factor": ("/settings/2fa", PARTNER_TWO_FACTOR_FIELDS, add_two_factor_figures, True),
        "inventory_alerts": ("/settings/inventory-preferences", PARTNER_INVENTORY_PREFERENCE_FIELDS, add_inventory_preference_figures, True),
        "sessions": ("/auth/sessions", PARTNER_SESSION_FIELDS, add_session_figures, False),
    }
    results = await asyncio.gather(*(call(config, path, fields=fields, enrich=enrich, record=record)
                                     for path, fields, enrich, record in reads.values()))
    parts: dict[str, Any] = {}
    source: dict[str, Any] = {}
    for name, result in zip(reads, results):
        body = json.loads(result[0])
        source = source or body.get("source") or {}
        if not body.get("ok"):
            parts[name] = None
        elif name == "sessions":
            # a user with no open session has no rows, so no totals: that is zero sessions, not a failed read
            note = body.get("note")
            parts[name] = (note.get("session_totals") if isinstance(note, dict) else None) or {"sessions": 0, "other_sessions": 0, "devices": 0, "stale": 0}
        else:
            parts[name] = body.get("data")
    if all(v is None for v in parts.values()):
        return results[0]                       # nothing could be read: hand back the first failure as it is
    data = settings_overview(parts)
    return _result({"ok": True, "data": data, "note": {"unavailable": data["unavailable"]}, "source": source})
