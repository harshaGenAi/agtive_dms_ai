"""A small, made-up sub-dealer ticket book and a fake backend that serves it (SDL012).

Some tickets were raised by the sub-dealer to its dealer, some by its retailers, one by someone else (assigned to the sub-dealer).
The free text carries phone numbers, an email and a PAN so tests can check it is masked. "Today" is 2026-12-01.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import httpx

from tests.fixtures.partner.support import CONTACT, LABEL, LOOKUPS, comment

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)
SECRETS = ["9876543210", "ravi.kumar@example.com", "98765 43210", "ABCDE1234F", "1800-120-4567", "support@agripurchase.in"]

# number, raised-by type, raised-by name, status, created, updated, assigned role, priority, category, description, comments
SPECS = [
    ("T-1", "SUB_DEALER", "Self SD", "IS01", "2026-11-20", "2026-11-20", "DEALER", "PR01", "CAT02", "Call 9876543210 mail ravi.kumar@example.com PAN ABCDE1234F", []),
    ("T-2", "RETAILER", "Green Retail", "IS02", "2026-11-25", "2026-11-26", "SUB_DEALER", "PR02", "CAT01", "Wrong product",
     [comment("2026-11-26", "Me", "SUB_DEALER", "Checking, ring +91 98765 43210")]),
    ("T-3", "RETAILER", "Kisan Mart", "IS03", "2026-11-10", "2026-11-30", "SUB_DEALER", "PR01", "CAT01", "Late delivery",
     [comment("2026-11-11", "Me", "SUB_DEALER", "On it"), comment("2026-11-12", "Kisan Owner", "RETAILER", "Thanks")]),
    ("T-4", "RETAILER", "Green Retail", "IS05", "2026-11-01", "2026-11-04", "SUB_DEALER", "PR03", "CAT03", "Stock", []),
    ("T-5", "SUB_DEALER", "Self SD", "IS06", "2026-10-20", "2026-10-28", "DEALER", "PR02", "CAT04", "App", []),
    ("T-6", "FARMER", "Ramu", "IS01", "2026-11-28", "2026-11-28", "SUB_DEALER", "PR01", "CAT01", "Farmer query", []),
    ("T-7", "RETAILER", "Kisan Mart", "IS04", "2026-11-15", "2026-11-28", "RETAILER", "PR03", "CAT02", "Waiting on retailer", []),
    ("T-8", "SUB_DEALER", "Self SD", "IS07", "2026-10-05", "2026-11-29", "DEALER", "PR02", "CAT02", "Reopened", []),
]


def build():
    rows = []
    for i, (num, kind, who, status, created, updated, role, pri, cat, desc, comments) in enumerate(SPECS, 1):
        rows.append({"ticket_id": f"tid{i}", "ticket_number": num, "subject": f"Subject {num}", "description": desc,
                     "raised_by_org_type": kind, "raised_by_org_id": f"org-{i}", "raised_by_name": who, "raised_by_code": f"C{i}",
                     "raised_by_user_name": {"name": f"{who} Owner", "email": "ravi.kumar@example.com"} if i == 1 else f"{who} Owner",
                     "attachment_url": f"https://blob/{num}.pdf", "category_id": cat, "priority_id": pri, "status_id": status,
                     "status_label": LABEL[status], "assigned_role": role, "assigned_org_id": "X", "assigned_name": role,
                     "assigned_user_name": "Asha", "created_at": f"{created}T08:00:00+00:00", "updated_at": f"{updated}T08:00:00+00:00",
                     "resolved_at": f"{updated}T08:00:00+00:00" if status in ("IS05", "IS06") else None, "closed_at": None,
                     "comments": comments, "escalations": []})
    return rows


TICKETS = build()
BY_ID = {t["ticket_id"]: t for t in TICKETS}


class Backend:
    def __init__(self, tickets=None):
        self.tickets = list(TICKETS if tickets is None else tickets)
        self.requests: list[httpx.Request] = []

    def __call__(self, request):
        self.requests.append(request)
        path, q = request.url.path, dict(request.url.params)
        if path.endswith("/support/contact"):
            return httpx.Response(200, json={"data": CONTACT})
        route = path.split("/support/tickets", 1)[1].strip("/")
        if route == "lookups":
            return httpx.Response(200, json={"data": LOOKUPS})
        if route == "dashboard":
            def n(s):
                return sum(t["status_id"] == s for t in self.tickets)
            return httpx.Response(200, json={"data": {"total": len(self.tickets), "open": n("IS01"), "assigned": n("IS02"),
                                                      "in_progress": n("IS03"), "resolved": n("IS05"), "closed": n("IS06")}})
        if route == "":
            rows = [t for t in self.tickets if (not q.get("status_id") or t["status_id"] == q["status_id"])
                    and (not q.get("priority_id") or t["priority_id"] == q["priority_id"])
                    and (not q.get("category_id") or t["category_id"] == q["category_id"])]
            rows = sorted(rows, key=lambda t: t["created_at"], reverse=True)
            skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", 20)), 100)
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        t = BY_ID.get(route)
        return httpx.Response(200, json={"data": t}) if t else httpx.Response(404, json={"detail": "not found"})
