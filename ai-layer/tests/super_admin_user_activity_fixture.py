"""Made-up Super Admin live-activity data for tests/test_super_admin_user_activity.py, behind a fake backend.

130 open sessions from 110 people (20 people are logged in twice), so the totals tool must read two pages of 100. Rows carry an IP address,
a session id, a user id, the raw login location and a name with a phone number: none of them may reach the model. "Now" is 2026-12-04 10:00 UTC.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
PHONE_IN_NAME = "9811122233"
TYPES = ("dealers", "sub_dealers", "retailers", "end_users")
STATES = ("Telangana", "Karnataka", "Maharashtra", None)


def user_of(i: int) -> int:
    return i if i < 110 else i - 20


def make_sessions(n=130):
    rows = []
    for i in range(n):
        u = user_of(i)
        rows.append({
            "session_id": f"sess-{i}", "user_id": f"user-{u}", "user_name": f"Person {u} {PHONE_IN_NAME}" if u == 3 else f"Person {u}",
            "user_type": TYPES[u % 4], "city": f"City{u % 5}" if STATES[u % 4] else None, "state": STATES[u % 4],
            "login_location": f"City{u % 5}, Region, India", "registered_city": "Home", "registered_state": "Home State",
            "last_active_at": (NOW - timedelta(minutes=i, seconds=30)).isoformat(), "status": "Online" if i <= 2 else "Active",
            "device": "Chrome on Windows" if i % 2 else "Android app", "ip_address": f"10.1.{i}.7",
        })
    return rows


SESSIONS = make_sessions()
SUMMARY = {"window_minutes": 15, "total_active": 11, "total_change_pct": 10.0,
           "tiles": {"dealers": {"label": "Active Dealers", "count": 5, "change_pct": 25.0, "pct_of_total": 45.5},
                     "sub_dealers": {"label": "Active Sub Dealers", "count": 0, "change_pct": 0.0, "pct_of_total": 0.0},
                     "retailers": {"label": "Active Retailers", "count": 2, "change_pct": -50.0, "pct_of_total": 18.2},
                     "end_users": {"label": "Active End Users", "count": 4, "change_pct": 0.0, "pct_of_total": 36.4}},
           "by_type": [{"type": "End Users", "count": 4}, {"type": "Dealers", "count": 5}]}


def make_trend(n=60):
    pts = []
    for i in range(n):
        total = 10 + (i % 7) + (20 if i == 41 else 0)
        pts.append({"captured_at": (NOW - timedelta(minutes=5 * (n - 1 - i) + (30 if i <= 30 else 0))).isoformat(), "total_active": total,
                    "dealers": total // 2, "sub_dealers": 1, "retailers": 2, "end_users": total - total // 2 - 3})
    return pts


TREND = {"range": "6h", "points": make_trend()}
GEO = {"group_by": "state", "data": [{"group": f"State {i:02d}", "active_users": 30 - i, "pct_of_total": 0} for i in range(30)],
       "total": sum(30 - i for i in range(30)), "withoutLocation": 15}


class Backend:
    def __init__(self, sessions=None):
        self.calls = []
        self.sessions = SESSIONS if sessions is None else sessions

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/user-activity/summary"):
            return httpx.Response(200, json={"data": SUMMARY})
        if path.endswith("/user-activity/trend"):
            return httpx.Response(200, json={"data": TREND})
        if path.endswith("/user-activity/geography"):
            return httpx.Response(200, json={"data": GEO})
        if path.endswith("/user-activity/live"):
            rows = [r for r in self.sessions if (not q.get("user_type") or r["user_type"] == q["user_type"])
                    and (not q.get("search") or q["search"].lower() in r["user_name"].lower())]
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 5))
            return httpx.Response(200, json={"data": {"data": rows[skip: skip + limit], "total": len(rows)}})
        return httpx.Response(404, json={})
