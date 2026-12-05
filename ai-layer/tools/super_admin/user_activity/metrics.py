"""What the Super Admin live-activity tools return, and the figures worked out for them (module `user_activity`).

The routes read open login sessions (auth.login_session). A live row is one SESSION, and describes a person (an end user, or a dealer
tier login shown by its organisation's name). So rows keep only a masked display name, the kind of user, a coarse city and state, the
device label, the last-seen time and the status. Left out on purpose: session_id, user_id, ip_address (a person's network address),
login_location (the raw "city, region, country" string) and the registered city and state. Nothing here calls the backend.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from tools.partner.orders.metrics import _money, _pct

ONLINE_MINUTES = 2          # the backend calls a session Online when it was seen in the last 2 minutes
MAX_TREND_POINTS = 48
TYPE_LABELS = {"dealers": "Dealers", "sub_dealers": "Sub dealers", "retailers": "Retailers", "end_users": "End users"}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_DIGITS = re.compile(r"\d[\d\s().+-]{5,}\d")


def safe_name(value: Any) -> str | None:
    """A display name with anything shaped like an email or a phone number blanked out, cut to 80 characters."""
    if value is None:
        return None
    text = _DIGITS.sub("***", _EMAIL.sub("***", str(value))).strip()
    return text[:80] or None


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _record(records: list[Any]) -> dict[str, Any] | None:
    return next((r for r in records if isinstance(r, dict)), None)


def _when(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---- summary -----------------------------------------------------------------------------------------

ACTIVE_MEANING = ("active = a person with an open login seen within the window (one count per person, not per session). Only dealers, "
                  "sub dealers, retailers and end users (farmers, FPOs, influencers) are counted: partner staff, admins and "
                  "super admins are not in any tile")

SUMMARY_FIELDS: list[Any] = [
    "window_minutes", "total_active", "total_change_pct",
    ("tiles", ["dealers", "sub_dealers", "retailers", "end_users"]),
    "largest_group", "groups_with_nobody_active", "meaning",
]


def add_summary_figures(records: list[Any]) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    tiles = record.get("tiles") if isinstance(record.get("tiles"), dict) else {}
    counts = {k: _money(v.get("count")) for k, v in tiles.items() if isinstance(v, dict)}
    for key, tile in tiles.items():
        if isinstance(tile, dict):
            tile.pop("label", None)
            tile["name"] = TYPE_LABELS.get(key, key)
    if counts:
        top = max(counts, key=counts.__getitem__)
        record["largest_group"] = {"name": TYPE_LABELS.get(top, top), "count": int(counts[top])} if counts[top] else None
        record["groups_with_nobody_active"] = [TYPE_LABELS.get(k, k) for k, c in counts.items() if not c]
    record["meaning"] = ACTIVE_MEANING
    return {}


# ---- trend -------------------------------------------------------------------------------------------

TREND_FIELDS: list[Any] = [
    "range", ("points", ["captured_at", "total_active", "dealers", "sub_dealers", "retailers", "end_users"]),
    "points_total", "points_shown", "summary", "meaning",
]
_TREND_MEANING = ("each point is a saved snapshot of the 15-minute active count, taken every few minutes; the trend cannot be filtered "
                  "by location; a gap means no snapshot was saved then")


def _downsample(points: list[dict[str, Any]], cap: int) -> list[dict[str, Any]]:
    if len(points) <= cap:
        return points
    step = (len(points) - 1) / (cap - 1)
    return [points[round(i * step)] for i in range(cap)]


def add_trend_figures(records: list[Any]) -> dict[str, Any]:
    record = _record(records)
    if record is None:
        return {}
    points = _rows(record.get("points"))
    record["points_total"] = len(points)
    summary: dict[str, Any] = {"snapshots": len(points)}
    if points:
        totals = [_money(p.get("total_active")) for p in points]
        peak, low = max(range(len(points)), key=totals.__getitem__), min(range(len(points)), key=totals.__getitem__)
        summary.update(
            first={"captured_at": points[0].get("captured_at"), "total_active": int(totals[0])},
            latest={"captured_at": points[-1].get("captured_at"), "total_active": int(totals[-1])},
            peak={"captured_at": points[peak].get("captured_at"), "total_active": int(totals[peak])},
            lowest={"captured_at": points[low].get("captured_at"), "total_active": int(totals[low])},
            average_active=round(sum(totals) / len(totals), 1), change_first_to_latest=int(totals[-1] - totals[0]),
            by_type={k: {"average": round(sum(_money(p.get(k)) for p in points) / len(points), 1),
                         "peak": int(max(_money(p.get(k)) for p in points))} for k in TYPE_LABELS},
        )
        stamps = [t for t in (_when(p.get("captured_at")) for p in points) if t]
        gaps = [(b - a).total_seconds() / 60 for a, b in zip(stamps, stamps[1:])]
        if gaps:
            summary["typical_gap_minutes"] = round(sorted(gaps)[len(gaps) // 2], 1)
            summary["largest_gap_minutes"] = round(max(gaps), 1)
    else:
        summary["note"] = "no snapshots were saved in this range"
    record["summary"] = summary
    record["points"] = _downsample(points, MAX_TREND_POINTS)
    record["points_shown"] = len(record["points"])
    record["meaning"] = _TREND_MEANING
    return {}


# ---- geography ---------------------------------------------------------------------------------------

GEOGRAPHY_FIELDS: list[Any] = [
    "group_by", ("data", ["rank", "group", "active_users", "pct_of_total"]), "total", "withoutLocation", "total_active",
    "without_location_pct", "groups_total", "groups_shown", "users_in_groups_not_shown", "top_group", "meaning",
]
_GEO_MEANING = ("one count per person; the place is the user's saved address (state and city cleaned of spelling variants). A user "
                "with no usable address is counted in withoutLocation, not in any group; total is the users WITH a place")


def make_geography_figures(limit: int):
    def add(records: list[Any]) -> dict[str, Any]:
        record = _record(records)
        if record is None:
            return {}
        groups = _rows(record.get("data"))
        total, missing = _money(record.get("total")), _money(record.get("withoutLocation"))
        for i, g in enumerate(groups, start=1):
            g["rank"] = i
        record["groups_total"] = len(groups)
        record["data"] = groups[:limit]
        record["groups_shown"] = len(record["data"])
        record["users_in_groups_not_shown"] = int(sum(_money(g.get("active_users")) for g in groups[limit:]))
        record["total_active"] = int(total + missing)
        record["without_location_pct"] = _pct(missing, total + missing)
        record["top_group"] = ({"group": groups[0].get("group"), "active_users": groups[0].get("active_users"),
                                "pct_of_total": groups[0].get("pct_of_total")} if groups else None)
        record["meaning"] = _GEO_MEANING
        return {}
    return add


# ---- live list ---------------------------------------------------------------------------------------

LIVE_FIELDS: list[Any] = ["user_name", "user_type", "type_label", "city", "state", "status", "is_online", "last_active_at",
                          "minutes_since_active", "device"]
# What the totals tool reads: the list fields plus user_id, used only to count each person once and never returned.
LIVE_SCAN_FIELDS: list[Any] = [*LIVE_FIELDS, "user_id"]


def add_live_flags(row: dict[str, Any], now: datetime | None = None) -> None:
    """type_label, is_online, minutes_since_active and a masked user_name on one live row, in place."""
    now = now or _now()
    seen = _when(row.get("last_active_at"))
    minutes = max((now - seen).total_seconds() / 60, 0) if seen else None
    row["user_name"] = safe_name(row.get("user_name"))
    row["type_label"] = TYPE_LABELS.get(str(row.get("user_type")), row.get("user_type"))
    row["is_online"] = str(row.get("status")) == "Online" or (minutes is not None and minutes <= ONLINE_MINUTES)
    row["minutes_since_active"] = round(minutes, 1) if minutes is not None else None


def _counts(rows: list[dict[str, Any]], key: str, top: int | None = None) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        label = str(r.get(key) or "Unknown")
        out[label] = out.get(label, 0) + 1
    ordered = sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))
    return dict(ordered[:top] if top else ordered)


def add_live_page_figures(rows: list[Any]) -> dict[str, Any]:
    now = _now()
    people = [r for r in rows if isinstance(r, dict)]
    for r in people:
        add_live_flags(r, now)
    return {"page_totals": {
        "scope": "only the sessions on this page, not every match; use rows_total for the full count or admin_get_live_activity_totals",
        "sessions": len(people), "online_now": sum(r["is_online"] for r in people),
        "by_type": _counts(people, "type_label"), "by_state": _counts(people, "state", 8),
    }, "meaning": "one row per open session: a person logged in on two devices appears twice, so rows_total can exceed the summary's total_active"}


def summarise_live(sessions: list[dict[str, Any]], now: datetime | None = None) -> dict[str, Any]:
    """Counts over every open session read: sessions, distinct people, online now, and groupings."""
    now = now or _now()
    for r in sessions:
        add_live_flags(r, now)
    people: dict[str, dict[str, Any]] = {}
    per_person: dict[str, int] = {}
    for r in sessions:
        uid = str(r.get("user_id") or f"anon:{id(r)}")
        per_person[uid] = per_person.get(uid, 0) + 1
        have = people.get(uid)
        if have is None or (r.get("minutes_since_active") or 0) < (have.get("minutes_since_active") or 0):
            people[uid] = r
    unique = list(people.values())
    return {
        "sessions": len(sessions), "distinct_people": len(unique), "people_online_now": sum(r["is_online"] for r in unique),
        "people_with_more_than_one_session": sum(1 for n in per_person.values() if n > 1),
        "by_type": _counts(unique, "type_label"), "by_state": _counts(unique, "state", 15), "by_city": _counts(unique, "city", 15),
        "by_device": _counts(sessions, "device", 10),
        "people_with_no_state": sum(1 for r in unique if not r.get("state")),
        "last_seen_within_minutes": {str(m): sum(1 for r in unique if (r.get("minutes_since_active") if r.get("minutes_since_active") is not None else 1e9) <= m)
                                     for m in (2, 5, 10, 15)},
    }
