"""What the Super Admin settings tools return, and the figures worked out for them.

Routes: admin_service /admin/settings (8 plain values, Super Admin only), app_config_service /admin/app-config/* (current, history, one version),
referral_service /referral/settings and common/audit_log /audit-logs/filters. Each tool keeps what a question needs and adds ready-made
figures. Every field left out is listed in tasks/2026-12-04/super_admin-settings-admsettings/.

PRIVACY. This portal may hold anything an operator typed into a config. Rules applied to every output here:
  - The system settings route returns eight plain values and no secret; the tool still keeps ONLY those eight names, so a secret added to
    that route later (an SMTP password, a gateway key) can never reach the model.
  - The app config is a loose document. support_email and support_phone are dropped (only `has_support_contact` says one is set), every
    URL (update links, deep links, icons, the three endpoint overrides) is dropped (only the names of the overridden endpoints are kept),
    free text (maintenance and what's-new titles, messages and item text) is masked for contacts and cut short, and feature flags are
    reduced to names with on or off: a flag whose name looks like a secret is counted, never named, and a flag with a value that is not
    true or false is listed by name only.
Nothing here calls the backend. Helpers tolerate a missing or odd shape.
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.audit.metrics import clean_text
from tools.partner.orders.metrics import _day

TEXT_CHARS = 300
_SECRET_NAME = re.compile(r"(password|passwd|secret|token|api_?key|apikey|credential|private_?key|auth|smtp|webhook|salt|signature|otp\b|hash)", re.I)
_MAX_FLAG_NAMES = 60

# ---- system settings --------------------------------------------------------------------------------

SYSTEM_KEPT = ["platform_name", "session_timeout_minutes", "file_upload_size_limit_mb", "default_list_page_size", "default_language",
               "log_retention_days", "maintenance_mode", "allow_registration"]
SYSTEM_FIELDS: list[Any] = [*SYSTEM_KEPT, "session_timeout_hours", "attention"]


def _num(value: Any) -> float | None:
    try:
        return None if value is None or isinstance(value, bool) else float(value)
    except (TypeError, ValueError):
        return None


def add_system_figures(records: list[Any]) -> dict[str, Any]:
    """session_timeout_hours, and `attention`: what a super admin would want to know first (maintenance on, registration closed)."""
    row = next((r for r in records if isinstance(r, dict)), None)
    if row is None:
        return {}
    minutes = _num(row.get("session_timeout_minutes"))
    notes = []
    if row.get("maintenance_mode") is True:
        notes.append("maintenance mode is ON")
    if row.get("allow_registration") is False:
        notes.append("new registration is closed")
    row.update(session_timeout_hours=round(minutes / 60, 2) if minutes is not None else None, attention=notes)
    if isinstance(row.get("platform_name"), str):
        row["platform_name"] = clean_text(row["platform_name"])
    return {}


# ---- the app config document ------------------------------------------------------------------------

def _text(value: Any) -> str | None:
    if value is None or value == "":
        return None
    out = clean_text(value)
    return out if len(out) <= TEXT_CHARS else out[:TEXT_CHARS] + "..."


def _d(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _flag_summary(flags: Any) -> dict[str, Any]:
    """Feature flags as names: enabled, disabled, other (a value that is not true or false) and a count of hidden ones."""
    on, off, other, hidden = [], [], [], 0
    for name, value in _d(flags).items():
        name = str(name)
        if _SECRET_NAME.search(name):
            hidden += 1
        elif value is True:
            on.append(name)
        elif value is False:
            off.append(name)
        else:
            other.append(name)
    return {"enabled_flags": sorted(on)[:_MAX_FLAG_NAMES], "disabled_flags": sorted(off)[:_MAX_FLAG_NAMES],
            "other_flag_names": sorted(other)[:_MAX_FLAG_NAMES], "flags_enabled": len(on), "flags_disabled": len(off),
            "flags_total": len(on) + len(off) + len(other) + hidden, "flags_hidden": hidden}


CONFIG_MAINTENANCE = ["is_active", "type", "title", "message", "start_time", "end_time", "affected_services", "retry_after_seconds"]
CONFIG_PLATFORM = ["minimum_supported_version", "minimum_supported_build_number", "latest_version", "has_update_url"]
CONFIG_WHATS_NEW = ["show_popup", "campaign_id", "display_once", "min_version_to_show", "max_display_count", "title", "headlines", "item_count",
                    "cta_text"]
CONFIG_REMOTE = ["session_timeout_minutes", "max_upload_size_mb", "api_request_timeout_seconds", "has_support_contact"]
CONFIG_LOCALE = ["supported_locales", "force_locale"]

CONFIG_FIELDS: list[Any] = [
    "config_version", "min_supported_config_version", "ttl_seconds", "is_current", "created_at", "updated_at",
    ("maintenance", CONFIG_MAINTENANCE), ("app_update", [("ios", CONFIG_PLATFORM), ("android", CONFIG_PLATFORM)]),
    ("whats_new", CONFIG_WHATS_NEW), ("remote_settings", CONFIG_REMOTE), ("localization", CONFIG_LOCALE),
    "enabled_flags", "disabled_flags", "other_flag_names", "flags_enabled", "flags_disabled", "flags_total", "flags_hidden",
    "maintenance_active", "has_endpoint_override", "overridden_endpoints", "supported_locale_count", "whats_new_item_count", "days_since_published",
]


def _platform(value: Any) -> dict[str, Any]:
    v = _d(value)
    return {"minimum_supported_version": v.get("minimum_supported_version"), "minimum_supported_build_number": v.get("minimum_supported_build_number"),
            "latest_version": v.get("latest_version"), "has_update_url": bool(v.get("update_url"))}


def sanitise_config(row: dict[str, Any], today=None) -> dict[str, Any]:
    """The safe, worked-out view of one app-config version (see the module note). Returns a NEW dict; the input is not changed."""
    today = today or om._today()
    m, upd, wn, rs, ep, loc = (_d(row.get(k)) for k in ("maintenance", "app_update", "whats_new", "remote_settings", "endpoints_override", "localization"))
    items = [i for i in (wn.get("items") if isinstance(wn.get("items"), list) else []) if isinstance(i, dict)]
    overridden = sorted(str(k) for k, v in ep.items() if v)
    published = _day(row.get("created_at"))
    out: dict[str, Any] = {k: row.get(k) for k in ("config_version", "min_supported_config_version", "ttl_seconds", "is_current", "created_at", "updated_at")}
    out["maintenance"] = {**{k: m.get(k) for k in CONFIG_MAINTENANCE}, "title": _text(m.get("title")), "message": _text(m.get("message")),
                          "affected_services": [str(s)[:60] for s in (m.get("affected_services") if isinstance(m.get("affected_services"), list) else [])][:20]}
    out["app_update"] = {"ios": _platform(upd.get("ios")), "android": _platform(upd.get("android"))}
    out["whats_new"] = {**{k: wn.get(k) for k in ("show_popup", "campaign_id", "display_once", "min_version_to_show", "max_display_count")},
                        "title": _text(wn.get("title")), "headlines": [_text(i.get("headline")) for i in items][:10], "item_count": len(items),
                        "cta_text": _text(wn.get("cta_text"))}
    out["remote_settings"] = {**{k: rs.get(k) for k in ("session_timeout_minutes", "max_upload_size_mb", "api_request_timeout_seconds")},
                              "has_support_contact": bool(rs.get("support_email") or rs.get("support_phone"))}
    locales = loc.get("supported_locales") if isinstance(loc.get("supported_locales"), list) else []
    out["localization"] = {"supported_locales": [str(x)[:20] for x in locales][:50], "force_locale": loc.get("force_locale")}
    out.update(_flag_summary(row.get("feature_flags")))
    out.update(maintenance_active=bool(m.get("is_active")), has_endpoint_override=bool(overridden), overridden_endpoints=overridden,
               supported_locale_count=len(locales), whats_new_item_count=len(items),
               days_since_published=(today - published).days if published else None)
    return out


def add_config_figures(records: list[Any]) -> dict[str, Any]:
    """Replace each version in place with its safe view (the raw document, with its URLs and contacts, is gone after this)."""
    for r in records:
        if isinstance(r, dict):
            safe = sanitise_config(r)
            r.clear()
            r.update(safe)
    return {}


# ---- history ----------------------------------------------------------------------------------------

HISTORY_FIELDS: list[Any] = [
    "config_version", "is_current", "created_at", "min_supported_config_version", "ttl_seconds", "maintenance_active", "flags_enabled",
    "flags_disabled", "flags_total", "ios_min_version", "android_min_version", "force_locale", "days_since_published", "has_endpoint_override",
    "changed_from_previous",
]


def _changed_sections(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """What differs between a version and the one before it: flags turned on or off, flags added or removed, and which sections changed."""
    nf, of = _d(new.get("feature_flags")), _d(old.get("feature_flags"))
    sections = [k for k in ("maintenance", "app_update", "whats_new", "feature_flags", "remote_settings", "endpoints_override", "localization")
                if new.get(k) != old.get(k)]
    if new.get("min_supported_config_version") != old.get("min_supported_config_version"):
        sections.append("min_supported_config_version")
    ok = lambda n: not _SECRET_NAME.search(str(n))
    return {
        "previous_version": old.get("config_version"), "sections_changed": sections,
        "flags_turned_on": sorted(str(k) for k, v in nf.items() if ok(k) and v is True and of.get(k) is not True and k in of),
        "flags_turned_off": sorted(str(k) for k, v in nf.items() if ok(k) and v is False and of.get(k) is not False and k in of),
        "flags_added": sorted(str(k) for k in nf if ok(k) and k not in of), "flags_removed": sorted(str(k) for k in of if ok(k) and k not in nf),
    }


def add_history_figures(rows: list[Any]) -> dict[str, Any]:
    """Each version becomes a slim summary with what changed since the version before it on this page (the oldest row of the page has no
    comparison, so changed_from_previous is empty there unless the next page is read)."""
    versions = [r for r in rows if isinstance(r, dict)]
    raw = [dict(v) for v in versions]
    for i, v in enumerate(versions):
        safe = sanitise_config(raw[i])
        diff = _changed_sections(raw[i], raw[i + 1]) if i + 1 < len(raw) else None
        v.clear()
        v.update({k: safe.get(k) for k in ("config_version", "is_current", "created_at", "min_supported_config_version", "ttl_seconds",
                                            "maintenance_active", "flags_enabled", "flags_disabled", "flags_total", "days_since_published",
                                            "has_endpoint_override")},
                 ios_min_version=safe["app_update"]["ios"]["minimum_supported_version"],
                 android_min_version=safe["app_update"]["android"]["minimum_supported_version"],
                 force_locale=safe["localization"]["force_locale"], changed_from_previous=diff)
    return {"page_totals": {
        "scope": "only the versions on this page; use rows_total for how many were ever published",
        "versions": len(versions), "with_maintenance_on": sum(bool(v.get("maintenance_active")) for v in versions),
        "current": next((v.get("config_version") for v in versions if v.get("is_current")), None),
    }}


def compare_versions(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """A safe diff of two app-config versions, `old` to `new`: sections changed, flags turned on or off, added and removed, and the changes
    to the plain values (maintenance switch, minimum app versions, timeouts, locales). Free text and URLs are never shown."""
    diff = _changed_sections(new, old)
    a, b = sanitise_config(old), sanitise_config(new)
    plain = []

    def add(label: str, x: Any, y: Any) -> None:
        if x != y:
            plain.append({"field": label, "from": x, "to": y})

    add("maintenance.is_active", a["maintenance"]["is_active"], b["maintenance"]["is_active"])
    add("maintenance.type", a["maintenance"]["type"], b["maintenance"]["type"])
    for os_ in ("ios", "android"):
        add(f"{os_}.minimum_supported_version", a["app_update"][os_]["minimum_supported_version"], b["app_update"][os_]["minimum_supported_version"])
        add(f"{os_}.latest_version", a["app_update"][os_]["latest_version"], b["app_update"][os_]["latest_version"])
    for key in ("session_timeout_minutes", "max_upload_size_mb", "api_request_timeout_seconds"):
        add(f"remote_settings.{key}", a["remote_settings"][key], b["remote_settings"][key])
    add("localization.force_locale", a["localization"]["force_locale"], b["localization"]["force_locale"])
    add("localization.supported_locales", a["localization"]["supported_locales"], b["localization"]["supported_locales"])
    add("whats_new.show_popup", a["whats_new"]["show_popup"], b["whats_new"]["show_popup"])
    add("overridden_endpoints", a["overridden_endpoints"], b["overridden_endpoints"])
    return {"from_version": old.get("config_version"), "to_version": new.get("config_version"), **{k: v for k, v in diff.items() if k != "previous_version"},
            "value_changes": plain, "anything_changed": bool(diff["sections_changed"] or plain)}


# ---- referral ---------------------------------------------------------------------------------------

REFERRAL_FIELDS: list[Any] = ["referrer_reward_points", "referee_reward_points", "points_expiry_days", "is_active", "points_per_referral",
                              "rewards_are_zero", "is_effectively_on"]


def add_referral_figures(records: list[Any]) -> dict[str, Any]:
    """points_per_referral (referrer + referee), rewards_are_zero, and is_effectively_on (active AND at least one reward above zero: the
    backend's reset sets both rewards to 0 yet leaves is_active true)."""
    row = next((r for r in records if isinstance(r, dict)), None)
    if row is None:
        return {}
    a, b = _num(row.get("referrer_reward_points")) or 0, _num(row.get("referee_reward_points")) or 0
    zero = a <= 0 and b <= 0
    row.update(points_per_referral=int(a + b), rewards_are_zero=zero, is_effectively_on=bool(row.get("is_active")) and not zero)
    return {}


# ---- audit-log filter lists -------------------------------------------------------------------------

FILTER_FIELDS: list[Any] = ["entity_types", "actions", "statuses", "entity_type_count", "action_count", "status_count"]


def add_filter_figures(records: list[Any]) -> dict[str, Any]:
    """Counts of each list. The *_options lists (value plus display label) repeat the plain lists and are dropped."""
    row = next((r for r in records if isinstance(r, dict)), None)
    if row is None:
        return {}
    for key in ("entity_types", "actions", "statuses"):
        row[key] = [str(x)[:80] for x in row.get(key) or []] if isinstance(row.get(key), list) else []
    row.update(entity_type_count=len(row["entity_types"]), action_count=len(row["actions"]), status_count=len(row["statuses"]))
    return {}
