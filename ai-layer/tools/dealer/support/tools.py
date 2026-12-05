"""Dealer support tickets (DLR014): support_service/router.py. Visibility is by org scope (doc 19): the tickets the
dealer raised, the ones raised by its network that reach it, and the ones assigned to it.

Same routes as the partner portal (PRT015), so the partner helpers (support_metrics, order_scan) do the arithmetic.
A ticket's free text is never returned by a list tool; the single-ticket tool returns it masked and cut short.

Not exposed: the ticket WebSocket (does not check ticket access), /tickets/targets (feeds the raise-a-ticket form),
and every write route (raise, reply, assign, escalate, status, edit/delete comment, photo upload).
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Flag, Limit, Num, Required, Skip, Text, _fail, _result, call, dealer_tool, package_result
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders
from tools.partner.support.tools import DEFAULT_PAGE, _lookups, _matches, _resolve
from tools.partner.support.metrics import (PARTNER_SUPPORT_CONTACT_FIELDS, PARTNER_TICKET_DETAIL_FIELDS,
                                        PARTNER_TICKET_LIST_FIELDS, TICKET_SCAN_FIELDS, add_contact_figures,
                                        add_lookup_figures, add_ticket_flags, add_ticket_list_figures, compare_tickets,
                                        complete_support_dashboard, make_ticket_detail_figures, summarise_tickets)


@dealer_tool(module="DLR014")
async def get_my_ticket_dashboard(config: RunnableConfig):
    """Support ticket counts for the dealer: total, open, assigned, in progress, resolved and closed. The backend
    leaves out two statuses, so this also reads them: pending_customer and reopened are exact, with unresolved
    (everything not resolved or closed), resolved_or_closed_pct and each status's share. split_check is false when the
    counts do not add up to the total. Use for "how many tickets are open". For the tickets use list_my_tickets; for
    ages, resolution times and groupings use get_my_ticket_totals."""
    first = await call(config, "/support/tickets/dashboard", record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    pending, reopened = await asyncio.gather(call(config, "/support/tickets/", dict(status_id="IS04", limit=1)),
                                             call(config, "/support/tickets/", dict(status_id="IS07", limit=1)))
    counts = [json.loads(x[0]) for x in (pending, reopened)]
    if not all(c.get("ok") for c in counts):
        body["note"]["split"] = "pending customer and reopened could not be read, so they are not split here"
        return _result(body)
    complete_support_dashboard(body["data"], counts[0]["note"]["rows_total"], counts[1]["note"]["rows_total"])
    return _result(body)


@dealer_tool(module="DLR014")
async def get_my_ticket_lookups(config: RunnableConfig):
    """The ticket categories, priorities, statuses, resolution types and help topics with ids and names, and `counts`
    of how many options each has. You do not need it to filter list_my_tickets: that tool takes a status, priority or
    category by name. Call it to see which names exist. It does not list tickets."""
    return await call(config, "/support/tickets/lookups", enrich=add_lookup_figures, record=True)


@dealer_tool(module="DLR014")
async def list_my_tickets(
    config: RunnableConfig,
    status: Text("Ticket status by name, for example Open, In Progress, Resolved") = None,
    priority: Text("Priority by name, for example High") = None,
    category: Text("Category by name") = None,
    open_only: Flag("Only tickets not yet resolved or closed") = None,
    search: Text("Part of a ticket number, subject, who raised it, category or priority") = None,
    raised_by: Text("Part of the name of who raised it") = None,
    older_than_days: Num("Only open tickets raised more than this many days ago", ge=0, le=3650) = None,
    status_id: Text("Status id, as an alternative to status") = None,
    priority_id: Text("Priority id, as an alternative to priority") = None,
    category_id: Text("Category id, as an alternative to category") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the support tickets the dealer raised, that its network raised to it, or that are assigned to it, newest
    first, 25 unless you pass a limit (at most 100, with the total). Each has ticket number, subject, who raised it,
    category, priority, status, who it is assigned to, dates and worked-out figures: is_open, age_days,
    days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count and has_attachment. The text
    of the ticket is not in a list: use get_my_ticket. The note has page_totals (tickets, open, by status, oldest
    open, unassigned) for this page only. open_only, search, raised_by and older_than_days make the tool read every
    matching ticket and filter here, so the total is exact. Use for "my open tickets" or "tickets open for more than
    a week". For counts use get_my_ticket_dashboard; for ages and groupings use get_my_ticket_totals."""
    lookups = await _lookups(config)
    wanted = {}
    for group, text, ident in (("statuses", status, status_id), ("priorities", priority, priority_id),
                               ("categories", category, category_id)):
        value, problem = _resolve(lookups, group, text or ident)
        if problem:
            return _fail(problem, {})
        wanted[group] = value
    backend = dict(status_id=wanted["statuses"], priority_id=wanted["priorities"], category_id=wanted["categories"])
    if open_only or search or raised_by or older_than_days is not None:
        scan, failure = await scan_orders(config, "/support/tickets/", backend, fields=TICKET_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            add_ticket_flags(probe, today, lookups)
            if open_only and not probe["is_open"]:
                continue
            if older_than_days is not None and not (probe["is_open"] and (probe["age_days"] or 0) > older_than_days):
                continue
            if raised_by and raised_by.strip().lower() not in " ".join(
                    str(probe.get(k) or "") for k in ("raised_by_name", "raised_by_user_name")).lower():
                continue
            if _matches(probe, search):
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_TICKET_LIST_FIELDS, lambda rows: add_ticket_list_figures(rows, lookups), note=scan.note())
    return await call(config, "/support/tickets/", dict(**backend, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_TICKET_LIST_FIELDS, enrich=lambda rows: add_ticket_list_figures(rows, lookups))


@dealer_tool(module="DLR014")
async def get_my_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_tickets")):
    """One support ticket: subject, description, replies, escalations, who raised it and who it is assigned to, status
    and dates, with worked-out figures (category and priority names, age_days, days_to_resolve, days_since_update,
    first_response_hours, last_comment_by, comment_count, escalation_count). The description, replies and notes are
    shown with phone numbers, emails and ID numbers masked, each cut to 400 characters (text_shortened says if any was
    cut). Use for "what is the update on ticket X". Needs the ticket id from list_my_tickets."""
    lookups = await _lookups(config)
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id), fields=PARTNER_TICKET_DETAIL_FIELDS,
                      enrich=make_ticket_detail_figures(lookups), record=True)


@dealer_tool(module="DLR014")
async def get_my_support_contact(config: RunnableConfig):
    """The platform's customer care phone number and hours, support email and response time, and business hours, with
    open_now (is support open right now, India time) and today_hours. Use for "how do I contact support" or "is
    support open now". It does not look up tickets; for those use list_my_tickets."""
    return await call(config, "/support/contact", fields=PARTNER_SUPPORT_CONTACT_FIELDS, enrich=add_contact_figures, record=True)


@dealer_tool(module="DLR014")
async def get_my_ticket_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only this status, by name") = None,
    priority: Text("Only this priority, by name") = None,
    category: Text("Only this category, by name") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the dealer's support tickets (the dates are the day each was raised), not one page: tickets,
    open, resolved or closed (with the share), reopened, escalated; the open ones by age (0-2, 3-7, 8-14, 15-30, 31+
    days), unassigned, older than 7 days and with no update for 7 days, and the oldest; resolution (average days to
    resolve, fastest, slowest, share resolved within 3 days, average first response in hours); and by status,
    priority, category, month, who raised them (top 10) and open tickets per assignee. Give compare_from and
    compare_to for an earlier period. Use for "how many tickets are older than a week", "average resolution time" and
    "tickets by category". If note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    lookups = await _lookups(config)
    wanted = {}
    for group, text in (("statuses", status), ("priorities", priority), ("categories", category)):
        value, problem = _resolve(lookups, group, text)
        if problem:
            return _fail(problem, {})
        wanted[group] = value
    backend = dict(status_id=wanted["statuses"], priority_id=wanted["priorities"], category_id=wanted["categories"])
    scan, failure = await scan_orders(config, "/support/tickets/", backend, fields=TICKET_SCAN_FIELDS)
    if failure:
        return failure

    def within(rows: list[dict[str, Any]], start: str | None, end: str | None) -> list[dict[str, Any]]:
        out = []
        for r in rows:
            day = om._day(r.get("created_at"))
            if (not start or (day and day.isoformat() >= start)) and (not end or (day and day.isoformat() <= end)):
                out.append(r)
        return out

    rows = within(scan.rows, date_from, date_to)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status,
                                                             priority=priority, category=category).items() if v},
                            **summarise_tickets(rows, lookups)}
    if compare_from:
        before = summarise_tickets(within(scan.rows, compare_from, compare_to), lookups)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare_tickets(data, before)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())
