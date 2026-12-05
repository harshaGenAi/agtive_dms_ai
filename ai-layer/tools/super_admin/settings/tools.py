"""System and app configuration: admin_service /admin/settings, /admin/app-config/*, referral settings, and the audit-log filter lists.

Routes and who may call them: /admin/settings is Super Admin only; /admin/app-config/current, /history and /{version} are Super Admin,
Platform Admin and Admin; /referral/settings is Super Admin only; /audit-logs/filters is Super Admin, Platform Admin and Admin. The tools are
gated to Super Admin. /audit-logs/filters takes a person's user id from the model: fine here because the whole portal is Super Admin only and
the answer is a list of filter values, not log rows.

PRIVACY. Nothing secret is ever returned, only whether something is configured. /admin/settings sends eight plain values and the tool keeps
only those eight names, so a secret added to that route later cannot reach the model. The app config is a loose document, so it is rebuilt
into a safe view first (super_admin_settings_metrics.py): support email and phone, every URL and the endpoint overrides are dropped (names of
the overridden endpoints and a has_support_contact flag are kept), free text is masked and cut short, and feature flags are reduced to names
with on or off. The fields left out, and why, are listed in tasks/2026-12-04/super_admin-settings-admsettings/.

Not exposed: PUT /admin/settings and POST /admin/app-config/publish (writes), the referral update and reset routes (writes), the public
branding and upload-limit reads (no extra data), /admin/stats (not a setting), and the legal document routes.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Num, Required, Skip, Text, _result, call, super_admin_tool
from tools.super_admin.settings import metrics as sm

DEFAULT_PAGE = 25


@super_admin_tool()
async def admin_get_system_settings(config: RunnableConfig):
    """The platform's system settings: platform name, session timeout (minutes and hours), file upload size limit, default page size and
    language, log retention days, maintenance mode and whether registration is allowed, with `attention` naming anything notable (maintenance
    on, registration closed). Only these plain values exist here; no keys, passwords or gateway secrets are held in this route or shown. Use for
    "is maintenance mode on". For the whole picture in one call use admin_get_settings_overview; for the mobile app config use
    admin_get_current_app_config."""
    return await call(config, "/admin/settings", fields=sm.SYSTEM_FIELDS, enrich=sm.add_system_figures, record=True)


@super_admin_tool()
async def admin_get_current_app_config(config: RunnableConfig):
    """The mobile app configuration that is live now, as a safe summary: config version, minimum supported config version, maintenance (switch,
    type, title, message, times, affected services), the minimum and latest app version for iOS and Android, what's new (popup on or off,
    headlines), feature flags as enabled_flags and disabled_flags lists with counts, remote timeouts and limits, locales, and
    days_since_published. URLs, support contacts and endpoint overrides are never shown: has_endpoint_override and overridden_endpoints say
    only whether and which were set. Says so if nothing is published. For older versions use admin_list_app_config_history."""
    return await call(config, "/admin/app-config/current", fields=sm.CONFIG_FIELDS, enrich=sm.add_config_figures, record=True)


@super_admin_tool()
async def admin_list_app_config_history(
    config: RunnableConfig, skip: Skip = None, limit: Num("Rows to return, 1 to 100", ge=1, le=100) = None,
):
    """Published app-config versions, newest first, one page (25 unless you pass a limit, at most 100, with the total): version number, which is
    current, when it was published and days_since_published, whether maintenance was on, how many feature flags were on and off, the minimum
    iOS and Android versions and the forced locale. Each row also has changed_from_previous: which sections changed since the version before
    it, and which flags were turned on, turned off, added or removed (the last row of a page has none). Use for "what app config versions were
    published" or "when was this flag turned on". For one version in full use admin_get_app_config_version; to compare two versions use
    admin_compare_app_config_versions."""
    return await call(config, "/admin/app-config/history", dict(skip=skip, limit=limit or DEFAULT_PAGE), fields=sm.HISTORY_FIELDS,
                      enrich=sm.add_history_figures)


@super_admin_tool()
async def admin_get_app_config_version(
    config: RunnableConfig, version: Required("Version number (an integer) from admin_list_app_config_history"),
):
    """One published app-config version as a safe summary (same fields as admin_get_current_app_config): maintenance, minimum and latest app
    versions, what's new headlines, feature flags as enabled and disabled lists, remote timeouts, locales, and which endpoints were
    overridden (names only, no URLs, no contacts). Needs the version number (an integer) from admin_list_app_config_history. For the live
    version use admin_get_current_app_config."""
    return await call(config, "/admin/app-config/{version}", dict(version=version), fields=sm.CONFIG_FIELDS, enrich=sm.add_config_figures,
                      record=True)


@super_admin_tool()
async def admin_compare_app_config_versions(
    config: RunnableConfig, version_a: Required("One version number (an integer)"), version_b: Required("The other version number (an integer)"),
):
    """What changed between two published app-config versions (the older one is taken as the start): sections changed, feature flags turned
    on, turned off, added and removed, and from-to for the plain values (maintenance switch and type, minimum and latest app versions, timeouts,
    locales, what's new popup, which endpoints are overridden). Free text, URLs and contacts are never shown. Needs two version numbers from
    admin_list_app_config_history. Use for "what changed in app config version 7" (compare 6 and 7)."""
    a, b = await asyncio.gather(*(call(config, "/admin/app-config/{version}", dict(version=v), record=True) for v in (version_a, version_b)))
    bodies = [json.loads(x[0]) for x in (a, b)]
    for res, body in zip((a, b), bodies):
        if not body.get("ok") or not isinstance(body.get("data"), dict):
            return res
    old, new = sorted((bodies[0]["data"], bodies[1]["data"]), key=lambda d: sm._num(d.get("config_version")) or 0)
    return _result({"ok": True, "data": sm.compare_versions(old, new), "note": {}, "source": bodies[0]["source"]})


@super_admin_tool()
async def admin_get_referral_settings(config: RunnableConfig):
    """The platform-wide referral reward settings: referrer reward points, referee reward points, points expiry days and whether the program is
    active, with points_per_referral (both rewards added), rewards_are_zero and is_effectively_on (active and at least one reward above zero).
    Use for "how many points does a referral earn" or "is the referral program on". For reward usage figures use admin_get_reward_analytics."""
    return await call(config, "/referral/settings", fields=sm.REFERRAL_FIELDS, enrich=sm.add_referral_figures, record=True)


@super_admin_tool()
async def admin_get_audit_log_filters(
    config: RunnableConfig, actor_user_id: Text("Narrow to one person's audit logs, user id") = None,
):
    """The entity types, actions and statuses that actually appear in the audit logs (with a count of each list), optionally for one person's
    logs. Use to find valid filter values before searching audit logs, for example "what kinds of actions are logged". It returns filter
    options, not log entries."""
    return await call(config, "/audit-logs/filters", dict(actor_user_id=actor_user_id), fields=sm.FILTER_FIELDS, enrich=sm.add_filter_figures,
                      record=True)


@super_admin_tool()
async def admin_get_settings_overview(config: RunnableConfig):
    """The platform's settings in one answer: system settings (maintenance mode, registration, session timeout, upload limit, language), the
    referral program (rewards and whether it is effectively on) and the live mobile app config (version, maintenance, how many feature flags
    are on, days since published), plus `attention` listing what a super admin should look at (maintenance on, registration closed, referral
    off or paying nothing, app maintenance on, a config with no publish). Use for "is anything in maintenance" or "give me the platform
    settings". Nothing secret is shown. For one area use the single tools."""
    paths = (("system", "/admin/settings", sm.SYSTEM_FIELDS, sm.add_system_figures), ("referral", "/referral/settings", sm.REFERRAL_FIELDS,
                                                                                      sm.add_referral_figures),
             ("app_config", "/admin/app-config/current", sm.CONFIG_FIELDS, sm.add_config_figures))
    results = await asyncio.gather(*(call(config, p, fields=f, enrich=e, record=True) for _, p, f, e in paths))
    bodies = [json.loads(r[0]) for r in results]
    if not any(b.get("ok") for b in bodies):
        return results[0]
    data: dict[str, Any] = {}
    unavailable: dict[str, str] = {}
    for (name, *_), body in zip(paths, bodies):
        if body.get("ok") and isinstance(body.get("data"), dict):
            data[name] = body["data"]
        else:
            unavailable[name] = str(body.get("error") or "could not be read")[:120]
    attention = list((data.get("system") or {}).get("attention") or [])
    ref, cfg = data.get("referral"), data.get("app_config")
    if ref is not None and not ref.get("is_effectively_on"):
        attention.append("the referral program is off or pays nothing")
    if cfg is not None and cfg.get("maintenance_active"):
        attention.append("the mobile app is in maintenance")
    if "app_config" in unavailable:
        attention.append("no app config is available (not published, or could not be read)")
    data.update(attention=attention, unavailable=unavailable)
    source = next(b["source"] for b in bodies if b.get("ok"))
    return _result({"ok": True, "data": data, "note": {}, "source": source})
