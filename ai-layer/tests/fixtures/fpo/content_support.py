"""Made-up FPO tickets, contact and content for tests/test_fpo_content_support.py, behind a fake backend.

An FPO raises its tickets to a Partner, so assigned_role is PARTNER. The ticket rows have every field support_service/router.py `_fmt`
sends, with contacts in the free text. Content comes from tests/farmer_learn_fixture.py (the routes are shared). "Today" is 2026-12-04.
"""
from __future__ import annotations

from datetime import date, timedelta

import httpx

from tests.fixtures.farmer.learn import ARTICLE, CONTENT

TODAY = date(2026, 12, 4)
PHONE = "9876543210"
EMAIL = "fpo.head@example.com"
STATUS_NAMES = ["Open", "Assigned", "In Progress", "Pending Customer", "Resolved", "Closed", "Reopened"]
STATUSES = [{"id": f"IS0{i}", "name": n} for i, n in enumerate(STATUS_NAMES, 1)]
LABEL = {s["id"]: s["name"] for s in STATUSES}
LOOKUPS = {"categories": [{"id": "CAT01", "name": "Orders"}, {"id": "CAT02", "name": "Payments"}],
           "priorities": [{"id": "PR01", "name": "High"}, {"id": "PR02", "name": "Low"}], "statuses": STATUSES,
           "resolution_types": [], "help_topics": []}
CONTACT = {"customerCare": {"phone": "1800-120-4567", "displayHours": "Mon-Sat, 9 AM - 6 PM"},
           "email": {"address": "support@agripurchase.in", "responseTimeNote": "Replies within 24 hours"},
           "businessHours": [{"days": "Mon - Sat", "hours": "9:00 AM - 6:00 PM"}, {"days": "Sun", "hours": "Closed"}]}


def day(offset: int) -> str:
    return (TODAY - timedelta(days=offset)).isoformat()


def ticket(n, status, created, cat, pri, assigned=True, comments=(), resolved=None, escalations=0):
    return {"ticket_id": f"t-{n}", "ticket_number": f"SUP-{n:04d}", "subject": f"Problem {n}",
            "description": f"Call me on {PHONE}, mail {EMAIL}. PAN ABCDE1234F", "raised_by_org_type": "FPO",
            "raised_by_org_id": "user-fpo", "raised_by_name": "Green Valley FPO", "raised_by_code": "FPO001",
            "raised_by_user_name": "Suresh", "attachment_url": None, "category_id": cat, "priority_id": pri, "status_id": status,
            "status_label": LABEL[status], "resolution_type_id": None, "resolution_type_name": None, "resolution_notes": None,
            "help_topic_id": None, "assigned_role": "PARTNER" if assigned else None, "assigned_org_id": "p-1" if assigned else None,
            "assigned_name": "Agri Partner Ltd" if assigned else None, "assigned_code": "P1",
            "assigned_user_name": {"name": "Desk", "email": EMAIL} if assigned else None, "freescout_conversation_id": None,
            "created_at": f"{day(created)}T08:00:00+00:00", "updated_at": f"{day(max(created - 1, 0))}T08:00:00+00:00",
            "resolved_at": f"{day(resolved)}T08:00:00+00:00" if resolved is not None else None, "closed_at": None,
            "comments": list(comments),
            "escalations": [{"escalation_id": "e", "from_role": "PARTNER", "to_role": "SUPER_ADMIN", "reason": "slow",
                             "escalated_at": f"{day(created)}T09:00:00+00:00"}] * escalations}


def comment(offset, org, message):
    return {"comment_id": "c", "message": message, "is_internal_note": False, "commented_by_user_id": "u2", "commented_by_user_name": "Desk",
            "commented_by_org_type": org, "can_edit": False, "created_at": f"{day(offset)}T11:00:00+00:00"}


def make_tickets(extra=125):
    """Five hand-set tickets plus `extra` older closed ones, so the list is longer than one page of 100."""
    rows = [ticket(1, "IS01", 12, "CAT02", "PR01", assigned=False),
            ticket(2, "IS03", 6, "CAT01", "PR01", comments=[comment(5, "PARTNER", f"We will ring {PHONE} tomorrow")], escalations=1),
            ticket(3, "IS05", 20, "CAT01", "PR02", resolved=17, comments=[comment(19, "PARTNER", "Fixed")]),
            ticket(4, "IS02", 1, "CAT02", "PR02"), ticket(5, "IS07", 40, "CAT01", "PR02")]
    rows += [ticket(100 + i, "IS06", 60 + i, "CAT02" if i % 2 else "CAT01", "PR02", resolved=58 + i) for i in range(extra)]
    rows.sort(key=lambda t: t["created_at"], reverse=True)
    return rows


TICKETS = make_tickets()


def paged(rows, q, default=10):
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", default))
    return {"data": rows[skip:skip + limit], "total": len(rows)}


def dashboard(rows):
    n = lambda *ids: sum(t["status_id"] in ids for t in rows)
    # the real route has no bucket for Pending Customer or Reopened
    return {"total": len(rows), "open": n("IS01"), "assigned": n("IS02"), "in_progress": n("IS03"), "resolved": n("IS05"), "closed": n("IS06")}


class Backend:
    """The fake backend. `calls` keeps every request path and query."""

    def __init__(self, tickets=None, broken_dashboard=False):
        self.calls = []
        self.tickets = TICKETS if tickets is None else tickets
        self.broken_dashboard = broken_dashboard

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/support/contact"):
            return httpx.Response(200, json={"data": CONTACT})
        if path.endswith("/tickets/lookups"):
            return httpx.Response(200, json={"data": LOOKUPS})
        if path.endswith("/tickets/dashboard"):
            return httpx.Response(500, json={}) if self.broken_dashboard else httpx.Response(200, json={"data": dashboard(self.tickets)})
        if path.endswith("/support/tickets/"):
            rows = [t for t in self.tickets if all(not q.get(k) or t[k] == q[k] for k in ("status_id", "priority_id", "category_id"))]
            return httpx.Response(200, json=paged(rows, q))
        if "/support/tickets/" in path:
            found = next((t for t in self.tickets if t["ticket_id"] == path.rsplit("/", 1)[1]), None)
            return httpx.Response(200, json={"data": found}) if found else httpx.Response(404, json={})
        if path.endswith("/content/c1"):
            return httpx.Response(200, json={"data": ARTICLE})
        if path.endswith("/content/"):
            rows = [r for r in CONTENT if not q.get("content_type_id") or r["content_type_id"] == q["content_type_id"]]
            if q.get("sort_by") == "view_count":
                rows = sorted(rows, key=lambda r: -r["view_count"])
            return httpx.Response(200, json=paged(rows, q, 50))
        return httpx.Response(404, json={})
