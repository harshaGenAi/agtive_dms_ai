"""Made-up influencer notification feeds and a fake backend for tests/test_influencer_notifications.py. "Today" is 2026-12-04 (India).

own  /influencer/notifications/  rows as NotificationService._to_dict sends them (body, reference_type, reference_id, source)
all  /notifications/             rows as UnifiedNotificationService._to_dict sends them (type, message)
Texts hold a farmer's phone number and an email on purpose.
"""
from __future__ import annotations

from datetime import date, timedelta

import httpx

TODAY = date(2026, 12, 4)
PHONE = "9876543210"
EMAIL = "ravi.kumar@example.com"
OWN_SOURCES = ["CAMPAIGN", "PAYOUT", "COMMISSION", "ONBOARDING", "ORDER_REFERRAL", "ORDER_BEHALF"]
ALL_SOURCES = ["CAMPAIGN", "ORDER", "INDENT", "ACTIVITY"]


def stamp(offset: int) -> str:
    return (TODAY - timedelta(days=offset)).isoformat() + "T06:30:00+00:00"


def own(i: int) -> dict:
    source = OWN_SOURCES[i % 6]
    body = {"PAYOUT": "Your payout of Rs 1500 was approved", "ORDER_BEHALF": f"Order placed for Ravi Kumar, call {PHONE} or mail {EMAIL}"}.get(source, f"Update {i}")
    return {"notification_id": f"n-{i}", "title": f"{source.title()} alert {i}", "body": body, "reference_type": source, "reference_id": f"ref-{i}",
            "source": source, "created_at": stamp(i % 60), "is_read": i % 4 == 0}


def unified(i: int) -> dict:
    source = ALL_SOURCES[i % 4]
    return {"notification_id": f"u-{i}", "source": source, "type": f"{source}_TYPE_{i % 2}", "title": f"{source} notice {i}",
            "message": f"Reminder {i}, contact {PHONE}" if i == 2 else f"Message {i}", "is_read": i % 3 == 0, "created_at": stamp(i % 45)}


OWN = [own(i) for i in range(130)]
ALL = [unified(i) for i in range(60)]


def make_backend():
    seen: list[tuple[str, dict]] = []

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        seen.append((path, q))
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        feed = OWN if "/influencer/notifications" in path else ALL
        if path.endswith("/unread-count"):
            return httpx.Response(200, json={"data": {"unread_count": sum(not n["is_read"] for n in feed)}})
        if path.endswith("/notifications/"):
            rows = [n for n in feed if q.get("source") in (None, n["source"]) and (q.get("is_read") is None or (q["is_read"] == "true") == n["is_read"])]
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend
