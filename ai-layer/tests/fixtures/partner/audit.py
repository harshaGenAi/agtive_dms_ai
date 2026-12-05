"""A small, made-up audit trail and a fake backend that serves it the way common/audit_log/router.py does.

Rows carry every field the real route sends (service._serialize: 22 fields), including the actor's email and picture, the raw
old and new values, the endpoint and the event metadata, so a test can check none of the private data reaches the model. A few
values hold personal data on purpose: a phone number and an email in a description, a PAN in a changed value (upper and lower
case). "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)


def row(n: int, when: str, who: str, role: str, action: str, etype: str, eid: str, ename: str | None, status: str = "SUCCESS",
        old=None, new=None, description: str | None = None, target: str | None = None) -> dict:
    return {
        "log_id": f"log-{n:03d}", "created_at": f"{when}:00+00:00", "user_id": f"user-{who[:3].lower()}", "user_name": who,
        "user_email": f"{who.split()[0].lower()}@example.com", "user_avatar_url": "https://img.example.com/a.png", "user_role": role,
        "user_org_type": "PARTNER", "user_org_id": "PRT00001", "action": action, "status": status, "http_method": "PUT",
        "endpoint": f"/api/v1/{etype.lower()}s/{eid}", "entity_type": etype, "entity_id": eid, "entity_name": ename,
        "target_user_id": f"user-{target[:3].lower()}" if target else None, "target_user_name": target, "old_value": old,
        "new_value": new, "description": description, "event_metadata": {"entity_name": ename, "ip": "49.205.10.20"},
    }


AUDIT = [
    row(1, "2026-12-01T05:30", "Asha Rao", "Partner Admin", "LOGIN", "USER", "u1", "Asha Rao", description="Signed in"),
    row(2, "2026-12-01T04:00", "Asha Rao", "Partner Admin", "UPDATE", "ORDER", "o7", "SO-2026-00007", status="FAILED",
        old={"status": "Invoice"}, new={"status": "Dispatched"}, description="Could not dispatch order SO-2026-00007: insufficient stock"),
    row(3, "2026-11-30T10:00", "Asha Rao", "Partner Admin", "UPDATE", "ORDER", "o10", "SO-2026-00010",
        old={"status": "Invoice", "tax": 10, "approved_by_id": None}, new={"status": "APPROVED", "tax": 10, "approved_by_id": "user-asa", "approved_by_id_name": "Asha Rao"},
        description="Approved order SO-2026-00010 for customer 9876543210"),
    row(4, "2026-11-29T09:15", "Asha Rao", "Partner Admin", "CREATE", "INDENT", "i77", "IND-2026-77",
        new={"indent_value": 500, "contact_email": "x@y.com", "dealer_id": "d1", "items": [1, 2]}, description="Created indent IND-2026-77"),
    row(5, "2026-11-29T08:00", "Ravi Patil", "Warehouse Manager", "APPROVE", "RETURN", "r1", "RET-2026-001", target="Asha Rao",
        description="Approved return RET-2026-001"),
    row(6, "2026-11-28T11:00", "Asha Rao", "Partner Admin", "UPDATE", "DEALER", "dl1", "Green Agro", status="FAILED",
        old={"pan_number": "ABCDE1234F", "credit_limit": 1000}, new={"pan_number": "abcde9999z", "credit_limit": 2000},
        description="Updated dealer Green Agro, PAN abcde9999z, mail asha@example.com"),
    row(7, "2026-11-20T12:00", "Ravi Patil", "Warehouse Manager", "DELETE", "PRODUCT", "p1", "Urea 50kg", description="Deleted product Urea 50kg"),
]


def backend(request: httpx.Request) -> httpx.Response:
    if "/audit-logs" not in request.url.path:
        return httpx.Response(404, json={"detail": "fixture has no such route"})
    q = dict(request.url.params)
    rows = list(AUDIT)
    for key, col in (("entity_type", "entity_type"), ("action", "action"), ("status", "status"), ("entity_id", "entity_id"), ("role", "user_role")):
        if q.get(key):
            rows = [r for r in rows if r[col] == q[key]]
    if q.get("search"):
        s = q["search"].lower()
        rows = [r for r in rows if any(s in str(r.get(k) or "").lower() for k in ("action", "description", "entity_id", "user_name"))]
    if q.get("date_from"):
        rows = [r for r in rows if r["created_at"][:10] >= q["date_from"][:10]]
    if q.get("date_to"):
        rows = [r for r in rows if r["created_at"][:10] <= q["date_to"][:10]]
    rows = sorted(rows, key=lambda r: r["created_at"], reverse=True)
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 20))
    return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
