"""Influencer support tickets: support_service/router.py (menu code: none, see
tasks/2026-12-04/influencer-support-infsupport/).

An influencer's org id is its own user_id and it has no descendants (support_service/router.py `_org`: FARMER, FPO and INFLUENCER
are treated alike), so the list, dashboard and detail routes cover only the tickets the influencer raised or that are assigned to
it (repo.can_view checks the same on the detail route). An influencer raises its tickets to a Retailer (service.py
B2C_TARGET_ROLE), so assigned_role is RETAILER and assigned_name is that shop's business name. Role: "Influencer".

The routes are the same as the farmer and FPO ones, so the partner helpers do the arithmetic and the FPO field lists are reused
(fpo_support_metrics: the caller's own tickets, so who raised them is left out). A ticket's free text is never returned by a list
tool; the single-ticket tool returns it with phone numbers, emails and ID numbers masked and cut short.

Not exposed: raise ticket, comments, ticket edit, escalate, status and assign (writes); /support/tickets/targets (a list of
retailers, other businesses, for the create form); the ticket upload and WebSocket routes.
"""
import asyncio
import json

from langchain_core.runnables import RunnableConfig

from tools._base import (DateFrom, DateTo, Flag, Num, Required, Skip, Text, _fail, _result, call, influencer_tool,
                     package_result)
from tools.farmer.account.totals import scan_list
from tools.fpo.content_support import metrics as sm
from tools.partner.orders import metrics as om
from tools.partner.support.tools import _lookups, _resolve
from tools.partner.support.metrics import (PARTNER_SUPPORT_CONTACT_FIELDS, TICKET_SCAN_FIELDS, add_contact_figures,
                                        add_lookup_figures, add_ticket_flags, add_ticket_list_figures,
                                        complete_support_dashboard, make_ticket_detail_figures, summarise_tickets)

ROLES = ("Influencer",)
DEFAULT_PAGE = 25


async def _filters(config: RunnableConfig, status, priority, category, status_id=None, priority_id=None, category_id=None):
    """(lookups, backend filter dict, None) or (None, None, failure): names given by the model become ids."""
    lookups = await _lookups(config)
    wanted = {}
    for group, text, ident in (("statuses", status, status_id), ("priorities", priority, priority_id),
                               ("categories", category, category_id)):
        value, problem = _resolve(lookups, group, text or ident)
        if problem:
            return None, None, _fail(problem, {})
        wanted[group] = value
    return lookups, dict(status_id=wanted["statuses"], priority_id=wanted["priorities"], category_id=wanted["categories"]), None


@influencer_tool(roles=ROLES)
async def get_influencer_ticket_dashboard(config: RunnableConfig):
    """Support ticket counts for the signed-in influencer: total, open, assigned, in progress, resolved and closed. The backend leaves out two statuses, so this also reads them: pending_customer and reopened are exact, with unresolved (everything not resolved or closed), resolved_or_closed_pct and each status's share. split_check is false when the counts do not add up to the total. Use for "how many tickets are open". For the ticket rows use list_influencer_tickets; for ages and resolution times use get_influencer_ticket_totals."""
    first = await call(config, "/support/tickets/dashboard", record=True)
    try:
        body = json.loads(first[0])
    except (ValueError, TypeError):
        return first
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    pending, reopened = await asyncio.gather(call(config, "/support/tickets/", dict(status_id="IS04", limit=1)),
                                             call(config, "/support/tickets/", dict(status_id="IS07", limit=1)))
    counts = [json.loads(x[0]) for x in (pending, reopened)]
    if not all(c.get("ok") and isinstance((c.get("note") or {}).get("rows_total"), int) for c in counts):
        body.setdefault("note", {})["split"] = "pending customer and reopened could not be read, so they are not split here"
        return _result(body)
    complete_support_dashboard(body["data"], counts[0]["note"]["rows_total"], counts[1]["note"]["rows_total"])
    return _result(body)


@influencer_tool(roles=ROLES)
async def get_influencer_ticket_lookups(config: RunnableConfig):
    """The ticket categories, priorities, statuses, resolution types and help topics with ids and names, and `counts` of how many options each has. You do not need it to filter list_influencer_tickets: that tool takes a status, priority or category by name. Call it to see which names exist. It does not list tickets."""
    return await call(config, "/support/tickets/lookups", enrich=add_lookup_figures, record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_tickets(
    config: RunnableConfig,
    status: Text("Ticket status by name, for example Open, In Progress, Resolved") = None,
    priority: Text("Priority by name, for example High") = None,
    category: Text("Category by name") = None,
    open_only: Flag("Only tickets not yet resolved or closed") = None,
    older_than_days: Num("Only open tickets raised more than this many days ago", ge=0, le=3650) = None,
    status_id: Text("Status id, as an alternative to status: IS01 Open, IS02 Assigned, IS03 In Progress, IS04 Pending Customer, IS05 Resolved, IS06 Closed, IS07 Reopened") = None,
    priority_id: Text("Priority id, as an alternative to priority") = None,
    category_id: Text("Category id, as an alternative to category") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The support tickets the signed-in influencer raised, newest first, 25 unless you pass a limit (at most 100, with the total). Each has ticket number, subject, status, who it is assigned to (the retailer's business name), dates, and worked-out figures: category and priority names, is_open, age_days, days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count, has_attachment. The text of the ticket is not in a list: use get_influencer_ticket. Status, priority and category take names. open_only and older_than_days read every ticket and filter here, so the total is exact. Use for "my open tickets" or "tickets waiting more than a week". For counts use get_influencer_ticket_dashboard; for ages and groupings use get_influencer_ticket_totals."""
    lookups, backend, failure = await _filters(config, status, priority, category, status_id, priority_id, category_id)
    if failure:
        return failure
    if open_only or older_than_days is not None:
        scan, failure = await scan_list(config, "/support/tickets/", backend, TICKET_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in sm.dicts(scan.rows):
            probe = dict(row)
            add_ticket_flags(probe, today, lookups)
            if open_only and not probe["is_open"]:
                continue
            if older_than_days is not None and not (probe["is_open"] and (probe["age_days"] or 0) > older_than_days):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              sm.FPO_TICKET_LIST_FIELDS, lambda rows: add_ticket_list_figures(rows, lookups),
                              note=sm.scan_note(scan, "tickets"))
    return await call(config, "/support/tickets/", dict(**backend, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=sm.FPO_TICKET_LIST_FIELDS, enrich=lambda rows: add_ticket_list_figures(rows, lookups))


@influencer_tool(roles=ROLES)
async def get_influencer_ticket(
    config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_influencer_tickets"),
):
    """One of the influencer's support tickets in full: subject, description, status, who it is assigned to, the replies (who and when, with the text), escalations and dates, with worked-out figures (category and priority names, age_days, days_to_resolve, first_response_hours, last_comment_by, comment_count). Texts are shown with phone numbers, emails and ID numbers masked, each cut to 400 characters (text_shortened says if any was cut). Needs the ticket id from list_influencer_tickets. Use for "what is the update on my ticket"."""
    lookups = await _lookups(config)
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id), fields=sm.FPO_TICKET_DETAIL_FIELDS,
                      enrich=make_ticket_detail_figures(lookups), record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_ticket_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only this status, by name") = None,
    priority: Text("Only this priority, by name") = None,
    category: Text("Only this category, by name") = None,
):
    """Totals over ALL the influencer's support tickets (the dates are the day each was raised), not one page: tickets, open, resolved or closed (with the share), reopened, escalated; the open ones by age (0-2, 3-7, 8-14, 15-30, 31+ days), unassigned, older than 7 days and with no update for 7 days, and the oldest; resolution (average days to resolve, fastest, slowest, average first response in hours); and by status, priority, category and month. Use for "how many of my tickets are open", "how long have my tickets been waiting" and "how long did support take". If note.scan.complete is false the figures are partial."""
    lookups, backend, failure = await _filters(config, status, priority, category)
    if failure:
        return failure
    scan, failure = await scan_list(config, "/support/tickets/", backend, TICKET_SCAN_FIELDS)
    if failure:
        return failure
    figures = summarise_tickets(sm.within(scan.rows, "created_at", date_from, date_to), lookups)
    for who in ("top_raisers", "open_by_assignee"):      # the influencer is the only raiser; the handler's names stay out
        figures.pop(who, None)
    data = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status, priority=priority,
                                             category=category).items() if v}, **figures}
    return package_result({"data": data}, scan.source, record=True, note=sm.scan_note(scan, "tickets"))


@influencer_tool(roles=ROLES)
async def get_influencer_support_contact(config: RunnableConfig):
    """The platform's customer care phone number and hours, support email and response time, and business hours, with open_now (is support open right now, India time) and today_hours. This is the company's public customer care line, not a person's number. Use for "how do I contact support", "what is the helpline number" or "is support open now". It returns no tickets: for the influencer's own tickets use list_influencer_tickets."""
    return await call(config, "/support/contact", None, fields=PARTNER_SUPPORT_CONTACT_FIELDS, enrich=add_contact_figures, record=True)
