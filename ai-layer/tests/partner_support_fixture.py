"""A small, made-up partner support-ticket book and a fake backend that serves it.

Rows have every field the real routes send (support_service/router.py `_fmt`), so what the tools keep, drop and add is tested
against the full shape, including a customer's phone number and email in the free text. "Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import httpx

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)          # 10:30 in India, a Tuesday

CATEGORIES = [{"id": "CAT01", "name": "Orders"}, {"id": "CAT02", "name": "Payments"}, {"id": "CAT03", "name": "Product"},
              {"id": "CAT04", "name": "Technical"}]
PRIORITIES = [{"id": "PR01", "name": "High"}, {"id": "PR02", "name": "Medium"}, {"id": "PR03", "name": "Low"}]
STATUSES = [{"id": f"IS0{i}", "name": n} for i, n in
            enumerate(["Open", "Assigned", "In Progress", "Pending Customer", "Resolved", "Closed", "Reopened"], 1)]
LOOKUPS = {"categories": CATEGORIES, "priorities": PRIORITIES, "statuses": STATUSES,
           "resolution_types": [{"id": "RT01", "name": "Fixed"}, {"id": "RT02", "name": "Rejected"}],
           "help_topics": [{"id": "HT01", "name": "Orders help"}, {"id": "HT02", "name": "Payments help"}]}
LABEL = {s["id"]: s["name"] for s in STATUSES}
CAT = {c["name"]: c["id"] for c in CATEGORIES}
PRI = {p["name"]: p["id"] for p in PRIORITIES}

CONTACT = {"customerCare": {"phone": "1800-120-4567", "displayHours": "Mon-Sat, 9 AM - 6 PM"},
           "email": {"address": "support@agripurchase.in", "responseTimeNote": "Replies within 24 hours"},
           "businessHours": [{"days": "Mon - Sat", "hours": "9:00 AM - 6:00 PM"}, {"days": "Sun", "hours": "Closed"}]}


def comment(day: str, by: str, org: str, message: str, internal: bool = False) -> dict:
    return {"comment_id": f"c-{day}-{org}", "message": message, "is_internal_note": internal, "commented_by_user_id": f"u-{org}",
            "commented_by_user_name": by, "commented_by_org_type": org, "can_edit": False, "created_at": f"{day}T09:00:00+00:00"}


# number, raised by, subject, category, priority, status, created, updated, resolved, closed, assigned org, assigned user, comments, escalations, description
SPECS = [
    ("SUP-2026-0001", "Green Agro", "Payment not reflected", "Payments", "High", "IS01", "2026-11-20", "2026-11-20", None, None, None, None, [], 0,
     "Paid 5000 yesterday. Call me on 9876543210 or mail ravi.kumar@example.com. PAN ABCDE1234F"),
    ("SUP-2026-0002", "Sunrise Traders", "Wrong product delivered", "Orders", "Medium", "IS02", "2026-11-25", "2026-11-26", None, None, "Geetha Partner", "Asha Rao",
     [comment("2026-11-26", "Asha Rao", "PARTNER", "We are checking the dispatch record.")], 0, "Received DAP instead of Urea."),
    ("SUP-2026-0003", "Kisan Mart", "Login problem", "Technical", "High", "IS03", "2026-11-10", "2026-11-30", None, None, "Geetha Partner", "Asha Rao",
     [comment("2026-11-11", "Asha Rao", "PARTNER", "Please share a screenshot."), comment("2026-11-12", "Kisan Owner", "DEALER", "Sent, my mobile is +91 98765 43210."),
      comment("2026-11-30", "Asha Rao", "PARTNER", "Reset done, try again.", True)], 1, "Cannot log in since Monday."),
    ("SUP-2026-0004", "Green Agro", "Invoice query", "Payments", "Low", "IS04", "2026-11-15", "2026-11-28", None, None, "Geetha Partner", "Ravi Patil",
     [comment("2026-11-16", "Ravi Patil", "PARTNER", "Which invoice do you mean?")], 0, "Question about a tax amount."),
    ("SUP-2026-0005", "Sunrise Traders", "Stock not updated", "Product", "High", "IS05", "2026-11-01", "2026-11-04", "2026-11-04", None, "Geetha Partner", "Asha Rao",
     [comment("2026-11-02", "Asha Rao", "PARTNER", "Fixed the sync.")], 0, "Stock shows zero."),
    ("SUP-2026-0006", "Kisan Mart", "Return pickup", "Orders", "Medium", "IS06", "2026-10-20", "2026-10-28", "2026-10-25", "2026-10-28", "Geetha Partner", "Asha Rao",
     [comment("2026-10-21", "Asha Rao", "PARTNER", "Pickup booked.")], 0, "Need a pickup for a return."),
    ("SUP-2026-0007", "Green Agro", "App crash", "Technical", "Low", "IS07", "2026-10-05", "2026-11-29", "2026-10-08", None, "Geetha Partner", "Ravi Patil",
     [comment("2026-10-06", "Ravi Patil", "PARTNER", "Update the app.")], 2, "The app closes on the orders page."),
    ("SUP-2026-0008", "Sunrise Traders", "Discount missing", "Payments", "Medium", "IS01", "2026-12-01", "2026-12-01", None, None, None, None, [], 0, "The coupon was not applied."),
    ("SUP-2026-0009", "Kisan Mart", "Credit limit", "Payments", "High", "IS02", "2026-11-27", "2026-11-27", None, None, "Geetha Partner", None, [], 0, "Please raise my limit."),
    ("SUP-2026-0010", "Green Agro", "Catalog price", "Product", "Medium", "IS05", "2026-11-18", "2026-11-20", "2026-11-20", None, "Geetha Partner", "Asha Rao",
     [comment("2026-11-19", "Asha Rao", "PARTNER", "Price corrected.")], 0, "Wrong price shown."),
]
CODES = {"Green Agro": "DC001", "Sunrise Traders": "DC002", "Kisan Mart": "DC003"}


def build_tickets() -> list[dict]:
    rows = []
    for i, (num, who, subject, cat, pri, status, created, updated, resolved, closed, a_org, a_user, comments, esc, desc) in enumerate(SPECS, 1):
        rows.append({
            "ticket_id": f"tttttttt-0000-0000-0000-{i:012d}", "ticket_number": num, "subject": subject, "description": desc,
            "raised_by_org_type": "DEALER", "raised_by_org_id": f"org-{CODES[who]}", "raised_by_name": who, "raised_by_code": CODES[who],
            "raised_by_user_name": f"{who} Owner", "attachment_url": f"https://storage.example.com/{num}.pdf" if i in (1, 3) else None,
            "category_id": CAT[cat], "priority_id": PRI[pri], "status_id": status, "status_label": LABEL[status],
            "resolution_type_id": "RT01" if resolved else None, "resolution_type_name": "Fixed" if resolved else None,
            "resolution_notes": "Resolved after the data fix. Contact 9123456789." if resolved else None, "help_topic_id": "HT01",
            "assigned_role": "PARTNER" if a_org else None, "assigned_org_id": "PRT00001" if a_org else None, "assigned_name": a_org,
            "assigned_code": "PRT00001" if a_org else None, "assigned_user_name": a_user, "freescout_conversation_id": 9000 + i,
            "created_at": f"{created}T08:00:00+00:00", "updated_at": f"{updated}T08:00:00+00:00",
            "resolved_at": f"{resolved}T08:00:00+00:00" if resolved else None, "closed_at": f"{closed}T08:00:00+00:00" if closed else None,
            "comments": comments,
            "escalations": [{"escalation_id": f"e{n}", "from_role": "DEALER", "to_role": "PARTNER", "reason": "No reply, call 9000000001",
                             "escalated_at": f"{updated}T07:00:00+00:00"} for n in range(esc)],
        })
    return rows


TICKETS = build_tickets()
BY_ID = {t["ticket_id"]: t for t in TICKETS}
BY_NUMBER = {t["ticket_number"]: t for t in TICKETS}


def dashboard() -> dict:
    n = lambda s: sum(t["status_id"] == s for t in TICKETS)
    return {"total": len(TICKETS), "open": n("IS01"), "assigned": n("IS02"), "in_progress": n("IS03"), "resolved": n("IS05"), "closed": n("IS06")}


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if path.endswith("/support/contact"):
        return ok(CONTACT)
    route = path.split("/support/tickets", 1)[1].strip("/")
    if route == "lookups":
        return ok(LOOKUPS)
    if route == "dashboard":
        return ok(dashboard())
    if route == "":
        rows = [t for t in TICKETS if (not q.get("status_id") or t["status_id"] == q["status_id"])
                and (not q.get("priority_id") or t["priority_id"] == q["priority_id"])
                and (not q.get("category_id") or t["category_id"] == q["category_id"])]
        rows = sorted(rows, key=lambda t: t["created_at"], reverse=True)
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 20))
        return ok(rows[skip:skip + limit], len(rows))
    t = BY_ID.get(route)
    return ok(t) if t else httpx.Response(404, json={"detail": "not found"})
