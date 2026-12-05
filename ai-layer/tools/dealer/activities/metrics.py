"""What the dealer activity tools return, and the figures worked out for them (DLR012 My Activities and Events).

The dealer routes (/activities/dealer/...) are not the partner's activity routes: a dealer sees only the activities it is
enrolled in (the "calendar") and the events open to join. The backend works the calendar status out per row (IST days):
  UPCOMING          the start day is after today
  ONGOING           today is between the start day and the end day (the only status in which attendance can be marked)
  FEEDBACK_PENDING  over, attended, no feedback yet (the screen shows it under the Completed tab)
  COMPLETED         over, attended, feedback given
  MISSED            over, attendance never marked
So "attended" = FEEDBACK_PENDING + COMPLETED, and the attendance percentage is attended of (attended + missed).

Worked out here (the model never compares dates): days_to_start, days_left, days_since_end, duration_hours, starts_today,
status_label and needs_action. The fields left out, and why, are in tasks/2026-12-01/dealer-activities-dlr012/.
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _pct

STATUS_LABELS = {
    "UPCOMING": "Upcoming", "ONGOING": "Ongoing", "FEEDBACK_PENDING": "Attended, feedback pending",
    "COMPLETED": "Completed", "MISSED": "Missed",
}
ACTIONS = {"ONGOING": "Mark attendance", "FEEDBACK_PENDING": "Give feedback"}

_FLAGS = ("status_label", "days_to_start", "days_left", "days_since_end", "duration_hours", "starts_today", "needs_action")
_EVENT_KEPT = ["activity_id", "name", "type_id", "type_name", "organized_by", "objective", "start_datetime", "end_datetime",
               "geo_address", "territory"]

# my-activities rows
DEALER_ACTIVITY_LIST_FIELDS: list[Any] = [*_EVENT_KEPT, "status_id", "calendar_status", "attendance_marked", "feedback_submitted", *_FLAGS]
# what a scan keeps from each calendar row (figures are worked out afterwards)
ACTIVITY_SCAN_FIELDS: list[Any] = [*_EVENT_KEPT, "status_id", "calendar_status", "attendance_marked", "feedback_submitted"]
# events open to join
DEALER_EVENT_FIELDS: list[Any] = [*_EVENT_KEPT, "days_to_start", "days_left", "duration_hours", "starts_today", "is_ongoing"]
DEALER_EVENT_DETAIL_FIELDS: list[Any] = [*DEALER_EVENT_FIELDS, "is_enrolled", "enrolled_at", "registration_closed"]


def _rows(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _hours(row: dict[str, Any]) -> float | None:
    start, end = om._stamp(row.get("start_datetime")), om._stamp(row.get("end_datetime"))
    if not start or not end:
        return None
    return round(max((end - start).total_seconds(), 0) / 3600, 1)


def add_activity_flags(row: dict[str, Any], today) -> None:
    """The _FLAGS of one calendar row, set in place."""
    status = str(row.get("calendar_status") or "").upper()
    start_day = _day(row.get("start_datetime"))
    end_day = _day(row.get("end_datetime")) or start_day
    over = status in ("FEEDBACK_PENDING", "COMPLETED", "MISSED")
    since = (today - end_day).days if over and end_day else None
    row.update(
        status_label=STATUS_LABELS.get(status, status.replace("_", " ").capitalize() or None),
        days_to_start=(start_day - today).days if status == "UPCOMING" and start_day else None,
        days_left=max((end_day - today).days, 0) if status == "ONGOING" and end_day else None,
        days_since_end=since if since is not None and since >= 0 else None,
        duration_hours=_hours(row),
        starts_today=bool(start_day and start_day == today),
        needs_action=ACTIONS.get(status) if not (status == "ONGOING" and row.get("attendance_marked")) else None,
    )


def add_activity_list_figures(rows: list[Any]) -> dict[str, Any]:
    """Flags on each activity, and this page's totals for the tool note."""
    today = om._today()
    acts = _rows(rows)
    by_status: dict[str, int] = {}
    needs = 0
    for a in acts:
        add_activity_flags(a, today)
        by_status[a["status_label"] or "Unknown"] = by_status.get(a["status_label"] or "Unknown", 0) + 1
        needs += bool(a["needs_action"])
    return {"page_totals": {
        "scope": "only the activities on this page, not every match; use rows_total for the full count",
        "activities": len(acts), "by_status": by_status, "needs_action": needs,
    }}


# ---- get_my_activity_summary --------------------------------------------------------------------------

SUMMARY_FIELDS: list[Any] = [
    "totalActivities", "upcoming", "ongoing", "attended", "feedbackPending", "completed", "missed", "attendancePercentage",
    "finished", "still_to_come", "missed_pct", "status_share_pct", "split_check",
]
SUMMARY_DEFINITIONS = {
    "attended": "completed + feedbackPending (the activities whose attendance was marked and that are over)",
    "attendancePercentage": "attended of (attended + missed), so upcoming and ongoing activities are not counted; empty until one has finished",
    "feedbackPending": "attended, over, and no feedback given yet: the dealer still has something to do",
    "ongoing": "running today: attendance can still be marked on these",
}


def _count(record: dict[str, Any], key: str) -> int:
    value = record.get(key)
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def add_activity_summary_figures(records: list[Any]) -> dict[str, Any]:
    """finished, still_to_come, missed_pct, status_share_pct and split_check, in place.

    finished        attended + missed: the activities that are over
    still_to_come   upcoming + ongoing
    missed_pct      missed of finished
    status_share_pct   each calendar status as a share of all
    split_check     false when the five statuses do not add up to the total
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    total = _count(record, "totalActivities")
    keys = ("upcoming", "ongoing", "feedbackPending", "completed", "missed")
    attended, missed = _count(record, "attended"), _count(record, "missed")
    record["finished"] = attended + missed
    record["still_to_come"] = _count(record, "upcoming") + _count(record, "ongoing")
    record["missed_pct"] = _pct(missed, attended + missed)
    record["status_share_pct"] = {k: _pct(_count(record, k), total) for k in keys}
    record["split_check"] = sum(_count(record, k) for k in keys) == total and attended == _count(record, "completed") + _count(record, "feedbackPending")
    return {"definitions": SUMMARY_DEFINITIONS}


# ---- get_my_activity (the detail) ---------------------------------------------------------------------

DEALER_ACTIVITY_DETAIL_FIELDS: list[Any] = [
    *_EVENT_KEPT, "status_id", "calendar_status", "enrolled_at", *_FLAGS,
    "attended", "attendance_marked_at", "location_captured", "feedback_submitted", "feedback_given_at", "feedback_rating",
    "feedback_products_interested", "feedback_high_demand_product", "feedback_suggestion",
    "crop_focus", "products_to_promote", "product_count", "material_count", "photo_count",
]


def _label(value: Any) -> str | None:
    """A short name out of a value that may be a string or an object, never the whole object."""
    if isinstance(value, dict):
        for key in ("product_name", "name", "crop", "crop_name", "title"):
            if value.get(key):
                return str(value[key])
        return None
    text = str(value).strip() if value not in (None, "") else ""
    return text or None


def _names(items: Any) -> list[str]:
    if isinstance(items, str):
        items = [i for i in items.split(",")]
    return [n for n in (_label(i) for i in (items if isinstance(items, list) else [])) if n]


def add_activity_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Flags, and the nested attendance, feedback, product and media parts flattened to the few facts a question needs.

    attended                 attendance was marked
    location_captured        a GPS point was recorded with the attendance (the point itself is not returned)
    feedback_*               the dealer's own feedback; free text is masked and cut short
    products_to_promote      name, brand and quantity of each product shown at the activity
    material_count, photo_count   how many materials (posters, videos) and photos are attached (the links are not returned)
    """
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    from tools.partner.support.metrics import clean_text      # local import: it imports app.bulk, which imports the tools
    attendance = record.get("attendance") if isinstance(record.get("attendance"), dict) else {}
    feedback = record.get("feedback") if isinstance(record.get("feedback"), dict) else {}
    record["attended"] = bool(attendance.get("marked") or record.get("attendance_marked"))
    record["attendance_marked"] = record["attended"]
    add_activity_flags(record, om._today())
    record["attendance_marked_at"] = attendance.get("marked_at")
    record["location_captured"] = bool(attendance.get("gps_captured"))
    record["feedback_submitted"] = bool(feedback.get("submitted"))
    record["feedback_given_at"] = feedback.get("submitted_at")
    rating = feedback.get("rating")
    record["feedback_rating"] = rating if isinstance(rating, (int, float)) and not isinstance(rating, bool) else None
    record["feedback_products_interested"] = clean_text(", ".join(_names(feedback.get("products_interested"))) or None, 300)[0]
    record["feedback_high_demand_product"] = clean_text(feedback.get("high_demand_product"), 200)[0]
    record["feedback_suggestion"] = clean_text(feedback.get("suggestion"), 400)[0]
    record["crop_focus"] = _names(record.get("crop_focus"))
    showcase = [p for p in (record.get("product_showcase") or []) if isinstance(p, dict)]
    record["products_to_promote"] = [{"product_name": p.get("product_name") or p.get("name"), "brand_name": p.get("brand_name"),
                                      "quantity": p.get("quantity")} for p in showcase]
    record["product_count"] = len(record["products_to_promote"])
    media = [m for m in (record.get("media") or []) if isinstance(m, dict)]
    record["photo_count"] = sum(1 for m in media if str(m.get("mediaType") or "").upper() == "PHOTO")
    record["material_count"] = len(media) - record["photo_count"]
    return {}


# ---- list_upcoming_events and get_upcoming_event -------------------------------------------------------

def add_event_flags(row: dict[str, Any], today) -> None:
    """days_to_start, days_left, duration_hours, starts_today and is_ongoing of one open event, set in place."""
    start_day = _day(row.get("start_datetime"))
    end_day = _day(row.get("end_datetime")) or start_day
    started = bool(start_day and start_day <= today)
    row.update(
        days_to_start=(start_day - today).days if start_day and start_day > today else None,
        days_left=max((end_day - today).days, 0) if started and end_day else None,
        duration_hours=_hours(row),
        starts_today=bool(start_day and start_day == today),
        is_ongoing=started,
        registration_closed=bool(row.get("registrationClosed")),
    )


def add_event_list_figures(rows: list[Any]) -> dict[str, Any]:
    today = om._today()
    events = _rows(rows)
    for e in events:
        add_event_flags(e, today)
    coming = [e["days_to_start"] for e in events if e["days_to_start"] is not None]
    by_type: dict[str, int] = {}
    for e in events:
        by_type[str(e.get("type_name") or "Other")] = by_type.get(str(e.get("type_name") or "Other"), 0) + 1
    return {"page_totals": {
        "scope": "only the events on this page, not every match; use rows_total for the full count",
        "events": len(events), "starting_today": sum(e["starts_today"] for e in events), "already_started": sum(e["is_ongoing"] for e in events),
        "next_starts_in_days": min(coming) if coming else None, "by_type": by_type,
    }}


def add_event_detail_figures(records: list[Any]) -> dict[str, Any]:
    """Event flags, and whether the dealer has joined. The dealer's own contact details in the answer are dropped by the field list."""
    record = next((r for r in records if isinstance(r, dict)), None)
    if record is None:
        return {}
    add_event_flags(record, om._today())
    record["is_enrolled"] = bool(record.get("is_enrolled"))
    return {}


# ---- the totals (every row of the calendar) -----------------------------------------------------------

def _bump(table: dict[str, dict[str, int]], key: str, status: str) -> None:
    row = table.setdefault(key, {"activities": 0, "attended": 0, "missed": 0, "upcoming_or_ongoing": 0})
    row["activities"] += 1
    if status in ("FEEDBACK_PENDING", "COMPLETED"):
        row["attended"] += 1
    elif status == "MISSED":
        row["missed"] += 1
    else:
        row["upcoming_or_ongoing"] += 1


def _ranked(table: dict[str, dict[str, int]], limit: int) -> list[dict[str, Any]]:
    out = [{"name": k, **v, "attendance_pct": _pct(v["attended"], v["attended"] + v["missed"])} for k, v in table.items()]
    out.sort(key=lambda r: (-r["activities"], r["name"]))
    return out[:limit]


def summarise_activities(rows: list[dict[str, Any]], date_from: str | None = None, date_to: str | None = None) -> dict[str, Any]:
    """Counts and groupings over every calendar row read (optionally only those starting inside a period).

    Every row carries the raw backend fields of ACTIVITY_SCAN_FIELDS; the flags are worked out here.
    """
    today = om._today()
    kept: list[dict[str, Any]] = []
    for r in _rows(rows):
        day = _day(r.get("start_datetime"))
        if (date_from or date_to) and not (day and (not date_from or day.isoformat() >= date_from) and (not date_to or day.isoformat() <= date_to)):
            continue
        add_activity_flags(r, today)
        kept.append(r)
    by_status = {s: 0 for s in STATUS_LABELS}
    by_type: dict[str, dict[str, int]] = {}
    by_organiser: dict[str, dict[str, int]] = {}
    by_month: dict[str, dict[str, int]] = {}
    hours = 0.0
    for r in kept:
        status = str(r.get("calendar_status") or "").upper()
        by_status[status] = by_status.get(status, 0) + 1
        _bump(by_type, str(r.get("type_name") or r.get("type_id") or "Other"), status)
        _bump(by_organiser, str(r.get("organized_by") or "Unknown"), status)
        day = _day(r.get("start_datetime"))
        _bump(by_month, day.strftime("%Y-%m") if day else "no date", status)
        if status in ("FEEDBACK_PENDING", "COMPLETED"):
            hours += r.get("duration_hours") or 0
    attended = by_status["FEEDBACK_PENDING"] + by_status["COMPLETED"]
    missed = by_status["MISSED"]

    def brief(r: dict[str, Any]) -> dict[str, Any]:
        return {k: r.get(k) for k in ("activity_id", "name", "type_name", "start_datetime", "end_datetime", "territory", "status_label",
                                       "days_to_start", "days_left", "days_since_end", "needs_action")}

    upcoming = sorted((r for r in kept if r["calendar_status"] in ("UPCOMING", "ONGOING")), key=lambda r: str(r.get("start_datetime")))
    recent_missed = sorted((r for r in kept if r["calendar_status"] == "MISSED"), key=lambda r: str(r.get("start_datetime")), reverse=True)
    needs = [r for r in kept if r["needs_action"]]
    return {
        "activities": len(kept),
        "by_status": {STATUS_LABELS.get(k, k): v for k, v in by_status.items()},
        "attended": attended, "missed": missed, "finished": attended + missed,
        "attendance_pct": _pct(attended, attended + missed), "feedback_given_pct": _pct(by_status["COMPLETED"], attended),
        "hours_attended": round(hours, 1),
        "needs_action": {"count": len(needs), "activities": [brief(r) for r in needs[:10]]},
        "next_up": [brief(r) for r in upcoming[:5]],
        "recent_missed": [brief(r) for r in recent_missed[:5]],
        "by_type": _ranked(by_type, 15),
        "by_organiser": _ranked(by_organiser, 10),
        "by_month": sorted(({"month": k, **v} for k, v in by_month.items()), key=lambda r: r["month"]),
    }
