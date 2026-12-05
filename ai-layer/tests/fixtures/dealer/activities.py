"""A made-up dealer calendar and event list for tests/test_dealer_activities.py. "Today" is 2026-11-30 (India)."""
from __future__ import annotations

from typing import Any

TODAY_ISO = "2026-11-30"


def act(activity_id, name, start, end, status, *, type_id="PRODDEMO", type_name="Product Demo", by="Agtive Partner", attended=False,
        feedback=False, territory="Nashik"):
    return {
        "activity_id": activity_id, "name": name, "type_id": type_id, "type_name": type_name, "organized_by": by,
        "objective": f"Objective of {name}", "start_datetime": f"{start}T10:00:00+05:30", "end_datetime": f"{end}T16:00:00+05:30",
        "geo_address": "Main road, Nashik", "pincode": "422001", "territory": territory, "enrollment_deadline": None,
        "registrationClosed": False, "status_id": "COMPLETED" if status in ("COMPLETED", "MISSED") else "APPROVED",
        "image_url": "/media/x.png", "enrollment_id": f"enr-{activity_id}", "calendar_status": status,
        "attendance_marked": attended, "feedback_submitted": feedback,
    }


CALENDAR: list[dict[str, Any]] = [
    act("ACT01", "Soil Health Training", "2026-12-05", "2026-12-05", "UPCOMING", type_id="TRAINING", type_name="Training"),
    act("ACT02", "Seed Demo Week", "2026-11-29", "2026-12-01", "ONGOING"),
    act("ACT03", "Field Day", "2026-11-30", "2026-11-30", "ONGOING", attended=True, type_id="FLDINSP", type_name="Field Inspection"),
    act("ACT04", "Fertiliser Demo", "2026-11-20", "2026-11-20", "FEEDBACK_PENDING", attended=True),
    act("ACT05", "Crop Training", "2026-11-10", "2026-11-10", "COMPLETED", attended=True, feedback=True, type_id="TRAINING", type_name="Training"),
    act("ACT06", "Pesticide Safety", "2026-11-05", "2026-11-05", "MISSED", type_id="TRAINING", type_name="Training", by="Other Partner"),
    act("ACT07", "Irrigation Training", "2026-10-20", "2026-10-20", "MISSED", type_id="TRAINING", type_name="Training"),
    act("ACT08", "Drone Demo", "2026-10-02", "2026-10-02", "COMPLETED", attended=True, feedback=True),
]

EVENTS: list[dict[str, Any]] = [
    {**act("EVT01", "Harvest Meet", "2026-11-30", "2026-12-02", "UPCOMING"), "enrollment_id": None},
    {**act("EVT02", "Winter Crop Workshop", "2026-12-04", "2026-12-04", "UPCOMING", type_id="TRAINING", type_name="Training"), "enrollment_id": None},
    {**act("EVT03", "Spring Expo", "2027-02-01", "2027-02-02", "UPCOMING"), "enrollment_id": None},
]

DETAIL = {
    **act("ACT04", "Fertiliser Demo", "2026-11-20", "2026-11-20", "FEEDBACK_PENDING", attended=True),
    "enrolled_at": "2026-11-01T08:00:00+00:00", "participant_name": "Green Agro", "participant_code": "DLR00007",
    "participant_mobile": "9876543210", "participant_email": "dealer@example.com", "participant_territory": "Nashik",
    "crop_focus": ["Cotton", {"crop": "Onion"}], "product_showcase": [
        {"product_name": "Booster", "brand_name": "Agtive", "quantity": 20, "id": "x"}, {"product_name": "Seed", "brand_name": "Agtive", "quantity": 5}],
    "media": [{"mediaType": "PHOTO", "url": "https://store/x.png"}, {"mediaType": "VIDEO", "url": "https://store/y.mp4"},
              {"mediaType": "POSTER", "url": "https://store/z.png"}],
    "attendance": {"marked": True, "marked_at": "2026-11-20T10:30:00+05:30", "qr_image_url": "/media/qr.png", "gps_captured": True,
                   "gps_lat": 19.99, "gps_lng": 73.78},
    "feedback": {"submitted": False, "submitted_at": None, "rating": None, "products_interested": None, "high_demand_product": None,
                 "suggestion": "Call me on 98765 43210 for more"},
}


def summary_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What the backend's own summary route would say, worked out in plain code from the calendar."""
    n = lambda s: sum(1 for r in rows if r["calendar_status"] == s)
    attended = n("COMPLETED") + n("FEEDBACK_PENDING")
    finished = attended + n("MISSED")
    return {"totalActivities": len(rows), "upcoming": n("UPCOMING"), "ongoing": n("ONGOING"), "attended": attended,
            "feedbackPending": n("FEEDBACK_PENDING"), "completed": n("COMPLETED"), "missed": n("MISSED"),
            "attendancePercentage": round(attended * 100 / finished, 1) if finished else None}
