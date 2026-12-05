"""What the partner account-settings tools return, and the figures worked out for them (PRT010).

Every route reads the signed-in user's own account. Nothing here is a credential: the 2FA settings carry no codes or secrets and
the sessions no tokens. What is still left out is listed in tasks/2026-12-01/partner-settings-prt010/ so it can be added back
if it is really needed: session and device ids (a trusted device id is a session id), IP addresses, the native-script
language names, and the keys and ids that only the portal screens use.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day

STALE_SESSION_DAYS = 30

# ---- notifications ------------------------------------------------------------------------------

NOTIFICATION_FLAG_FIELDS = ("channel_settings", "enabled_channels", "disabled_channels", "notification_types_total",
                            "notification_types_enabled", "disabled_notifications", "all_on")

# The backend's `channels` map is NOT kept: it has a key called "email", and the trimmer masks any key of that name as a contact, which
# turns the true/false toggle into the text "True" (and false into blank). `channel_settings` carries the same four switches as a list.
PARTNER_NOTIFICATION_FIELDS: list[Any] = [
    ("categories", ["name", ("preferences", ["label", "enabled"])]),
    *NOTIFICATION_FLAG_FIELDS,
]


def add_notification_figures(records: list[Any]) -> dict[str, Any]:
    """channel_settings                         the four channels as a list of {channel, enabled} (see the note above)
    enabled_channels / disabled_channels   which of the four channels are on and off
    notification_types_total / _enabled        how many kinds of notification there are, and how many are on
    disabled_notifications                     'Category: label' of every kind that is off
    all_on                                     every channel and every kind is on"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    channels = record.get("channels") if isinstance(record.get("channels"), dict) else {}
    kinds = [(c.get("name"), p) for c in (record.get("categories") or []) if isinstance(c, dict)
             for p in (c.get("preferences") or []) if isinstance(p, dict)]
    off = [f"{cat}: {p.get('label')}" for cat, p in kinds if not p.get("enabled")]
    record.update(
        channel_settings=[{"channel": k, "enabled": bool(v)} for k, v in channels.items()],
        enabled_channels=sorted(k for k, v in channels.items() if v), disabled_channels=sorted(k for k, v in channels.items() if not v),
        notification_types_total=len(kinds), notification_types_enabled=len(kinds) - len(off), disabled_notifications=off,
        all_on=bool(channels) and all(channels.values()) and not off,
    )
    return {}


# ---- language ------------------------------------------------------------------------------------

PARTNER_LANGUAGE_FIELDS: list[Any] = ["selectedLanguage", ("languages", ["code", "name"]), "selected_language_name", "language_count"]


def add_language_figures(records: list[Any]) -> dict[str, Any]:
    """selected_language_name   the name of the selected language ('Telugu'), not only its code
    language_count             how many languages the portal offers"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    langs = [l for l in (record.get("languages") or []) if isinstance(l, dict)]
    chosen = next((l.get("name") for l in langs if l.get("code") == record.get("selectedLanguage")), None)
    record.update(selected_language_name=chosen, language_count=len(langs))
    return {}


# ---- two-factor ----------------------------------------------------------------------------------

PARTNER_TWO_FACTOR_FIELDS: list[Any] = [
    "status", "method", "availableMethods", "lastLoginAt", ("trustedDevices", ["name", "isCurrentDevice", "lastLoginAt"]),
    "is_enabled", "device_count", "other_device_count", "days_since_last_login",
]


def add_two_factor_figures(records: list[Any]) -> dict[str, Any]:
    """is_enabled              2FA is on
    device_count / other_device_count   trusted devices, and how many are not this one
    days_since_last_login      days from the last login to today"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    devices = [d for d in (record.get("trustedDevices") or []) if isinstance(d, dict)]
    last = _day(record.get("lastLoginAt"))
    record.update(
        is_enabled=str(record.get("status") or "").upper() == "ENABLED", device_count=len(devices),
        other_device_count=len([d for d in devices if not d.get("isCurrentDevice")]),
        days_since_last_login=(om._today() - last).days if last else None,
    )
    return {}


# ---- login sessions ------------------------------------------------------------------------------

SESSION_FLAG_FIELDS = ("started_days_ago", "last_seen_days_ago", "is_stale")
PARTNER_SESSION_FIELDS: list[Any] = ["device", "location", "created_at", "last_seen_at", "is_current", *SESSION_FLAG_FIELDS]


def add_session_figures(rows: list[Any]) -> dict[str, Any]:
    """started_days_ago / last_seen_days_ago   how long ago it began and was last used
    is_stale                                    not used for 30 days or more
    The note counts the sessions, the ones that are not this one, the devices and the stale ones."""
    today = om._today()
    sessions = [r for r in rows if isinstance(r, dict)]
    for s in sessions:
        started, seen = _day(s.get("created_at")), _day(s.get("last_seen_at"))
        s["started_days_ago"] = (today - started).days if started else None
        s["last_seen_days_ago"] = (today - seen).days if seen else None
        s["is_stale"] = bool(s["last_seen_days_ago"] is not None and s["last_seen_days_ago"] >= STALE_SESSION_DAYS)
    return {"session_totals": {
        "sessions": len(sessions), "other_sessions": len([s for s in sessions if not s.get("is_current")]),
        "devices": len({str(s.get("device")) for s in sessions}), "stale": len([s for s in sessions if s["is_stale"]]),
    }}


# ---- legal document ------------------------------------------------------------------------------

PARTNER_LEGAL_FIELDS: list[Any] = ["type", "title", "url", "version", "effective_date", "is_published", "days_since_effective"]


def add_legal_figures(records: list[Any]) -> dict[str, Any]:
    """is_published         a version has been published (the backend sends no version until the first publish)
    days_since_effective    days from the effective date to today (negative when it starts in the future)"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    effective = _day(record.get("effective_date"))
    record.update(is_published=record.get("version") is not None,
                  days_since_effective=(om._today() - effective).days if effective else None)
    return {}


# ---- inventory alert preferences -----------------------------------------------------------------

PARTNER_INVENTORY_PREFERENCE_FIELDS: list[Any] = ["preferences", "enabled_alerts", "disabled_alerts", "all_on"]


def add_inventory_preference_figures(records: list[Any]) -> dict[str, Any]:
    """enabled_alerts / disabled_alerts   which stock alerts (low, critical, expired, overstock, out of stock) are on and off
    all_on                                every alert is on"""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    prefs = record.get("preferences") if isinstance(record.get("preferences"), dict) else {}
    record.update(enabled_alerts=sorted(k for k, v in prefs.items() if v), disabled_alerts=sorted(k for k, v in prefs.items() if not v),
                  all_on=bool(prefs) and all(prefs.values()))
    return {}


# ---- the whole picture ---------------------------------------------------------------------------

def settings_overview(parts: dict[str, Any]) -> dict[str, Any]:
    """One answer from the five settings reads. `parts` holds each read's already worked-out data, or None when that read failed."""
    parts = {k: (v if isinstance(v, dict) else None) for k, v in (parts if isinstance(parts, dict) else {}).items()}
    n, lang, tf = parts.get("notifications"), parts.get("language"), parts.get("two_factor")
    inv, sess = parts.get("inventory_alerts"), parts.get("sessions")
    out: dict[str, Any] = {}
    if tf is not None:
        out["two_factor"] = {"enabled": tf.get("is_enabled"), "method": tf.get("method"), "other_devices": tf.get("other_device_count")}
    if lang is not None:
        out["language"] = {"selected": lang.get("selected_language_name"), "code": lang.get("selectedLanguage")}
    if n is not None:
        out["notifications"] = {"channels_on": n.get("enabled_channels"), "channels_off": n.get("disabled_channels"),
                                "types_on": n.get("notification_types_enabled"), "types_total": n.get("notification_types_total"),
                                "types_off": n.get("disabled_notifications")}
    if inv is not None:
        out["stock_alerts"] = {"on": inv.get("enabled_alerts"), "off": inv.get("disabled_alerts")}
    if sess is not None:
        out["sessions"] = sess
    out["unavailable"] = sorted(k for k, v in parts.items() if v is None)
    return out

