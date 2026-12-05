"""What the partner support-ticket tools return, and the figures worked out for them (PRT015).

Same idea as order_metrics.py and invoice_metrics.py: the backend sends 30 fields per ticket (with the whole comment thread),
so each tool keeps what a question needs and adds a few ready-made figures. The fields left out are listed, with the reason,
in tasks/2026-12-01/partner-support-prt015/.

Privacy decision (written down on purpose):
  - A ticket's FREE TEXT (description, comments, resolution notes, escalation reasons) is not returned by the list tools at
    all, only its length and the counts.
  - The single-ticket tool returns that text, but scrubbed (emails, phone numbers, PAN, GST and Aadhaar numbers masked by
    the project's own scrubber) and cut to a fixed length, so "what is the latest update on ticket X" can be answered
    without a customer's phone number reaching the model.
  - Attachment links, internal ids and the helpdesk conversation id never leave the tool.

Rules used here:
  open        any status except Resolved (IS05) and Closed (IS06): Open, Assigned, In Progress, Pending Customer, Reopened
  today       the India calendar day
  age         whole days from the day the ticket was raised
"""
from __future__ import annotations

import re
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _pct, _person, _top

FINISHED_STATUSES = frozenset({"IS05", "IS06"})
STATUS_NAMES = {"IS01": "Open", "IS02": "Assigned", "IS03": "In Progress", "IS04": "Pending Customer",
                "IS05": "Resolved", "IS06": "Closed", "IS07": "Reopened"}

_GROUPED_DIGITS = re.compile(r"(?<![\w*])\+?\d[\d\s-]{8,}\d(?!\w)")
_TEXT_LIMIT = 400        # characters kept of one comment, note or reason
_DESCRIPTION_LIMIT = 600   # characters kept of the ticket description
AGE_BUCKETS = ("0-2 days", "3-7 days", "8-14 days", "15-30 days", "31+ days")


def clean_text(value: Any, limit: int = _TEXT_LIMIT) -> tuple[str | None, bool]:
    """Free text made safe for the model: personal identifiers masked by the project's scrubber, white space collapsed, and
    cut to `limit` characters. Returns (text, was_cut)."""
    if not value:
        return None, False
    from app.files.bulk import scrub          # local import: app.bulk imports the tools package
    # the shared scrubber misses numbers written in groups ("98765 43210", "98765-43210"): mask any 10+ digit run with separators
    text = _GROUPED_DIGITS.sub(lambda m: "***" + re.sub(r"\D", "", m.group(0))[-4:] if len(re.sub(r"\D", "", m.group(0))) >= 10 else m.group(0),
                               scrub(str(value)))
    text = " ".join(text.split())
    return (text[: limit - 1].rstrip() + "…", True) if len(text) > limit else (text, False)


def _lookup_name(lookups: dict[str, Any] | None, group: str, ident: Any) -> str | None:
    if not ident:
        return None
    for item in (lookups or {}).get(group) or []:
        if isinstance(item, dict) and str(item.get("id")) == str(ident):
            return item.get("name")
    return None


def age_bucket(days: int) -> str:
    if days <= 2:
        return AGE_BUCKETS[0]
    if days <= 7:
        return AGE_BUCKETS[1]
    if days <= 14:
        return AGE_BUCKETS[2]
    if days <= 30:
        return AGE_BUCKETS[3]
    return AGE_BUCKETS[4]


def _visible_comments(ticket: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in (ticket.get("comments") or []) if isinstance(c, dict)]


def add_ticket_flags(ticket: dict[str, Any], today, lookups: dict[str, Any] | None = None) -> None:
    """The figures every ticket row carries, set in place. Needs the raw backend row (with comments and escalations).

    category, priority   the names (the row only has ids; the names come from the lookups)
    is_open              not Resolved or Closed
    age_days             days since it was raised (open tickets only)
    days_to_resolve      days from raised to resolved or closed (finished tickets only)
    days_since_update    days since the ticket last changed (open tickets only)
    comment_count        replies visible to the partner; last_comment_on the day of the latest one
    escalation_count     times it was escalated
    description_length   characters in the description (the text itself is not returned in a list)
    has_attachment       a file was attached (the link is never returned)
    """
    status = str(ticket.get("status_id") or "")
    is_open = status not in FINISHED_STATUSES
    raised = _day(ticket.get("created_at"))
    ended = _day(ticket.get("resolved_at")) or _day(ticket.get("closed_at"))
    changed = _day(ticket.get("updated_at"))
    comments = _visible_comments(ticket)
    last = max((d for d in (_day(c.get("created_at")) for c in comments) if d), default=None)
    ticket.update(
        category=_lookup_name(lookups, "categories", ticket.get("category_id")),
        priority=_lookup_name(lookups, "priorities", ticket.get("priority_id")),
        is_open=is_open,
        age_days=(today - raised).days if is_open and raised else None,
        days_to_resolve=(ended - raised).days if not is_open and ended and raised else None,
        days_since_update=(today - changed).days if is_open and changed else None,
        comment_count=len(comments), last_comment_on=last.isoformat() if last else None,
        escalation_count=len([e for e in (ticket.get("escalations") or []) if isinstance(e, dict)]),
        description_length=len(str(ticket.get("description") or "")),
        has_attachment=bool(ticket.get("attachment_url")),
    )


# ---- list_support_tickets ------------------------------------------------------------------------

TICKET_FLAG_FIELDS = ("category", "priority", "is_open", "age_days", "days_to_resolve", "days_since_update", "comment_count",
                      "last_comment_on", "escalation_count", "description_length", "has_attachment")

PARTNER_TICKET_LIST_FIELDS: list[Any] = [
    "ticket_id", "ticket_number", "subject", "raised_by_org_type", "raised_by_name", "raised_by_code", "raised_by_user_name",
    "category_id", "priority_id", "status_id", "status_label", "resolution_type_name", "assigned_role", "assigned_name",
    "assigned_user_name", "created_at", "updated_at", "resolved_at", "closed_at",
    *TICKET_FLAG_FIELDS,
]


def add_ticket_list_figures(rows: list[Any], lookups: dict[str, Any] | None = None) -> dict[str, Any]:
    """Flags on each ticket, and this page's counts for the tool note."""
    today = om._today()
    tickets = [r for r in rows if isinstance(r, dict)]
    by_status: dict[str, int] = {}
    ages: list[int] = []
    for t in tickets:
        add_ticket_flags(t, today, lookups)
        label = str(t.get("status_label") or t.get("status_id") or "Unknown")
        by_status[label] = by_status.get(label, 0) + 1
        if t["age_days"] is not None:
            ages.append(t["age_days"])
    return {"page_totals": {
        "scope": "only the tickets on this page, not every match; use rows_total for the full count",
        "tickets": len(tickets), "open": sum(t["is_open"] for t in tickets), "by_status": by_status,
        "oldest_open_days": max(ages, default=None),
        "unassigned": len([t for t in tickets if t["is_open"] and not t.get("assigned_name") and not t.get("assigned_user_name")]),
    }}


# ---- get_support_ticket --------------------------------------------------------------------------

DETAIL_FLAG_FIELDS = (*TICKET_FLAG_FIELDS, "first_response_hours", "last_comment_by", "text_shortened")

PARTNER_TICKET_DETAIL_FIELDS: list[Any] = [
    "ticket_id", "ticket_number", "subject", "description", "raised_by_org_type", "raised_by_name", "raised_by_code",
    "raised_by_user_name", "category_id", "priority_id", "status_id", "status_label", "resolution_type_name", "resolution_notes",
    "assigned_role", "assigned_name", "assigned_user_name", "created_at", "updated_at", "resolved_at", "closed_at",
    ("comments", ["message", "is_internal_note", "commented_by_user_name", "commented_by_org_type", "created_at"]),
    ("escalations", ["from_role", "to_role", "reason", "escalated_at"]),
    *DETAIL_FLAG_FIELDS,
]


def make_ticket_detail_figures(lookups: dict[str, Any] | None = None):
    """The enrich function of get_support_ticket: flags, the response time, and the free text made safe."""
    def enrich(records: list[Any]) -> dict[str, Any]:
        t = next((r for r in records if isinstance(r, dict)), None)
        if t is None:
            return {}
        add_ticket_flags(t, om._today(), lookups)
        # the first reply from anyone other than the side that raised the ticket
        raised_at, raiser = om._stamp(t.get("created_at")), t.get("raised_by_org_type")
        replies = sorted((c for c in _visible_comments(t) if c.get("commented_by_org_type") != raiser and om._stamp(c.get("created_at"))),
                         key=lambda c: om._stamp(c.get("created_at")))
        t["first_response_hours"] = round(max((om._stamp(replies[0]["created_at"]) - raised_at).total_seconds(), 0) / 3600, 1) \
            if raised_at and replies else None
        comments = _visible_comments(t)
        t["last_comment_by"] = (max(comments, key=lambda c: str(c.get("created_at") or "")).get("commented_by_org_type")
                                if comments else None)
        shortened = False
        t["description"], cut = clean_text(t.get("description"), _DESCRIPTION_LIMIT)
        shortened |= cut
        t["resolution_notes"], cut = clean_text(t.get("resolution_notes"))
        shortened |= cut
        for c in comments:
            c["message"], cut = clean_text(c.get("message"))
            shortened |= cut
        for e in t.get("escalations") or []:
            if isinstance(e, dict):
                e["reason"], cut = clean_text(e.get("reason"))
                shortened |= cut
        t["text_shortened"] = shortened
        # a person's name may arrive as an object ({name, email, avatar_url}); only the name is kept
        for key in ("raised_by_user_name", "assigned_user_name"):
            t[key] = _person(t.get(key))
        for c in comments:
            c["commented_by_user_name"] = _person(c.get("commented_by_user_name"))
        return {"text": "descriptions, notes and replies are shown with phone numbers, emails and ID numbers masked, "
                        f"each cut to {_TEXT_LIMIT} characters ({_DESCRIPTION_LIMIT} for the description)"}
    return enrich


# ---- the dashboard counts ------------------------------------------------------------------------

def complete_support_dashboard(counts: dict[str, Any], pending_customer: int, reopened: int) -> None:
    """The backend counts leave out two statuses, so the buckets never add up to `total`. Fill them in, from two extra reads.

    pending_customer, reopened   exact counts of the two statuses the dashboard has no bucket for
    split_check                  false if the seven counts do not add up to total (the data moved between the reads)
    unresolved                   everything not resolved or closed
    resolved_or_closed_pct       resolved and closed as a share of all tickets
    status_share_pct             each status as a share of all tickets
    """
    n = lambda k: int(om._money(counts.get(k)))
    total = n("total")
    split = {"open": n("open"), "assigned": n("assigned"), "in_progress": n("in_progress"), "pending_customer": pending_customer,
             "resolved": n("resolved"), "closed": n("closed"), "reopened": reopened}
    counts.update(
        pending_customer=pending_customer, reopened=reopened, split_check=sum(split.values()) == total,
        unresolved=max(total - n("resolved") - n("closed"), 0), resolved_or_closed_pct=_pct(n("resolved") + n("closed"), total),
        status_share_pct={k: _pct(v, total) for k, v in split.items()},
    )


def add_lookup_figures(records: list[Any]) -> dict[str, Any]:
    """How many options each lookup list has."""
    t = next((r for r in records if isinstance(r, dict)), None)
    if t is not None:
        t["counts"] = {k: len(v) for k, v in t.items() if isinstance(v, list)}
    return {}


# ---- the contact screen --------------------------------------------------------------------------

_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_HOURS = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", re.IGNORECASE)


def _hour(match: re.Match[str]) -> float:
    h, m, ap = int(match.group(1)) % 12, int(match.group(2) or 0), match.group(3).lower()
    return h + (12 if ap == "pm" else 0) + m / 60


def _day_range(text: str) -> set[int] | None:
    parts = [p.strip()[:3].lower() for p in re.split(r"\s*(?:-|–|to)\s*", text.strip(), maxsplit=1) if p.strip()]
    if not parts or any(p not in _DAYS for p in parts):
        return None
    first = _DAYS.index(parts[0])
    last = _DAYS.index(parts[-1])
    return set(range(first, last + 1)) if first <= last else set(range(first, 7)) | set(range(0, last + 1))


def add_contact_figures(records: list[Any]) -> dict[str, Any]:
    """Is support open right now (India time), and today's hours, from the published business hours.

    open_now     true or false, empty when the published hours could not be read
    today_hours  the hours for today as published ("9:00 AM - 6:00 PM" or "Closed")
    """
    t = next((r for r in records if isinstance(r, dict)), None)
    if t is None:
        return {}
    now = om._now().astimezone(om._IST)
    today_hours, open_now = None, None
    for slot in t.get("businessHours") or []:
        days = _day_range(str(slot.get("days") or ""))
        if days is None or now.weekday() not in days:
            continue
        today_hours = str(slot.get("hours") or "")
        spans = list(_HOURS.finditer(today_hours))
        if len(spans) >= 2:
            open_now = _hour(spans[0]) <= now.hour + now.minute / 60 < _hour(spans[1])
        elif "closed" in today_hours.lower():
            open_now = False
        break
    t["open_now"], t["today_hours"] = open_now, today_hours
    care = t.get("customerCare") if isinstance(t.get("customerCare"), dict) else {}
    # the trimmer masks any key named "phone"; this is the platform's public care line, so it goes out under another name
    t["customer_care_number"], t["customer_care_hours"] = care.get("phone"), care.get("displayHours")
    mail = t.get("email") if isinstance(t.get("email"), dict) else {}
    t["support_email"], t["email_response_time"] = mail.get("address"), mail.get("responseTimeNote")
    return {"as_of": now.strftime("%Y-%m-%d %H:%M India time")}


PARTNER_SUPPORT_CONTACT_FIELDS: list[Any] = [
    "customer_care_number", "customer_care_hours",
    "support_email", "email_response_time",
    ("businessHours", ["days", "hours"]),
    "open_now", "today_hours",
]


# ---- totals --------------------------------------------------------------------------------------

# What a scan reads from each ticket: the list fields plus the minimum of the thread (when and by whom, never the text).
TICKET_SCAN_FIELDS: list[Any] = [
    *[f for f in PARTNER_TICKET_LIST_FIELDS if f not in TICKET_FLAG_FIELDS], "description", "attachment_url",
    ("comments", ["created_at", "commented_by_org_type", "is_internal_note"]),
    ("escalations", ["escalated_at"]),
]


def summarise_tickets(rows: list[dict[str, Any]], lookups: dict[str, Any] | None = None, today=None) -> dict[str, Any]:
    """Everything the totals tool reports for one set of tickets."""
    today = today or om._today()
    tickets = []
    for r in rows:
        probe = dict(r)
        add_ticket_flags(probe, today, lookups)
        tickets.append(probe)
    open_ = [t for t in tickets if t["is_open"]]
    finished = [t for t in tickets if not t["is_open"]]
    spans = [t["days_to_resolve"] for t in finished if t["days_to_resolve"] is not None]

    def counts(key: str, items: list[dict[str, Any]], missing: str = "Not set") -> dict[str, int]:
        out: dict[str, int] = {}
        for t in items:
            out[str(t.get(key) or missing)] = out.get(str(t.get(key) or missing), 0) + 1
        return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))

    ages = {b: 0 for b in AGE_BUCKETS}
    for t in open_:
        if t["age_days"] is not None:
            ages[age_bucket(t["age_days"])] += 1
    months: dict[str, dict[str, Any]] = {}
    for t in tickets:
        d = _day(t.get("created_at"))
        key = d.strftime("%Y-%m") if d else "unknown"
        m = months.setdefault(key, {"month": key, "raised": 0, "resolved": 0})
        m["raised"] += 1
        m["resolved"] += not t["is_open"]
    oldest = max((t for t in open_ if t["age_days"] is not None), key=lambda t: t["age_days"], default=None)

    raisers: dict[str, dict[str, int]] = {}
    for t in tickets:
        g = raisers.setdefault(str(t.get("raised_by_name") or "Unknown"), {"tickets": 0, "open": 0})
        g["tickets"] += 1
        g["open"] += t["is_open"]
    top_raisers = [{"raised_by": k, **v} for k, v in sorted(raisers.items(), key=lambda kv: (-kv[1]["tickets"], kv[0]))[:10]]

    assignees: dict[str, int] = {}
    for t in open_:
        who = _person(t.get("assigned_user_name")) or _person(t.get("assigned_name"))
        if who:
            assignees[who] = assignees.get(who, 0) + 1

    # first response: the first reply from a side other than the raiser
    replies = []
    for t in tickets:
        raised_at = om._stamp(t.get("created_at"))
        first = sorted((om._stamp(c.get("created_at")) for c in _visible_comments(t)
                        if c.get("commented_by_org_type") != t.get("raised_by_org_type") and om._stamp(c.get("created_at"))))
        if raised_at and first:
            replies.append(max((first[0] - raised_at).total_seconds(), 0) / 3600)

    return {
        "tickets": {"count": len(tickets), "open": len(open_), "resolved_or_closed": len(finished),
                    "resolved_or_closed_pct": _pct(len(finished), len(tickets)), "reopened": len([t for t in tickets if t.get("status_id") == "IS07"]),
                    "escalated": len([t for t in tickets if t["escalation_count"]]), "with_attachment": len([t for t in tickets if t["has_attachment"]])},
        "open": {"count": len(open_), "unassigned": len([t for t in open_ if not t.get("assigned_name") and not t.get("assigned_user_name")]),
                 "older_than_7_days": len([t for t in open_ if (t["age_days"] or 0) > 7]),
                 "no_update_for_7_days": len([t for t in open_ if (t["days_since_update"] or 0) > 7]),
                 "by_age": ages,
                 "oldest": {"ticket_number": oldest["ticket_number"], "age_days": oldest["age_days"], "status": oldest.get("status_label")} if oldest else None},
        "resolution": {"resolved_count": len(spans), "avg_days_to_resolve": round(sum(spans) / len(spans), 1) if spans else None,
                       "fastest_days": min(spans, default=None), "slowest_days": max(spans, default=None),
                       "resolved_within_3_days_pct": _pct(len([s for s in spans if s <= 3]), len(spans)),
                       "avg_first_response_hours": round(sum(replies) / len(replies), 1) if replies else None,
                       "tickets_with_a_reply": len(replies)},
        "by_status": counts("status_label", tickets), "by_priority": counts("priority", tickets), "by_category": counts("category", tickets),
        "by_month": [months[k] for k in sorted(months)], "top_raisers": top_raisers,
        "open_by_assignee": dict(_top(assignees)),
    }


def compare_tickets(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    """How one period moved against another. A change is empty, not 0, when the earlier value is zero."""
    def move(now: Any, before: Any) -> dict[str, Any]:
        return {"now": now, "before": before, "change_pct": None if not before or now is None else round((now - before) * 100 / before, 1)}

    return {
        "raised": move(current["tickets"]["count"], earlier["tickets"]["count"]),
        "still_open": move(current["tickets"]["open"], earlier["tickets"]["open"]),
        "avg_days_to_resolve": move(current["resolution"]["avg_days_to_resolve"], earlier["resolution"]["avg_days_to_resolve"]),
    }
