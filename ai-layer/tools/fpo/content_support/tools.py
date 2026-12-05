"""FPO content and support: admin_service/routers/content_routers.py, support_service/router.py (menu code: none, see
tasks/2026-12-04/fpo-content-support-fpocontentsupport/).

Content reads are open to every user and return PUBLISHED content only (ContentService trims the fields for non-admins; content
aimed at a restricted audience segment is shown only to that segment's org type). Support tickets are scoped by the caller's org;
for an FPO the org id is its own user_id and it has no descendants (support_service/router.py _org), so it sees only its own
tickets, exactly as a farmer does. An FPO raises its tickets to a Partner (verified) or a Dealer (not yet verified), so
assigned_role is that tier. Role: "Fpo".

Every tool keeps the fields an FPO question needs and adds worked-out ones, reusing the farmer and partner helpers
(farmer_learn_metrics, partner/support_metrics); only the FPO field lists live in fpo_support_metrics.py. Ticket and content
text is turned into plain text with phone numbers, emails and ID numbers masked. The fields left out, and why, are in
tasks/2026-12-04/fpo-content-support-fpocontentsupport/.

Not exposed: raise ticket, comments, ticket edit, escalate, status and assign (writes); /support/tickets/targets (create form
picker); the ticket upload and WebSocket routes; content create/engagement/comment routes and saved-content (writes or per-user
bookmarks); content languages/segments pickers; the FAQ routes (no FPO tool asks for them; the farmer has list_farmer_faqs).
"""
import asyncio
import json

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Flag, Num, Required, Skip, Text, _fail, _result, call, fpo_tool, package_result
from tools.farmer.account.totals import scan_list
from tools.farmer.learn.metrics import (CONTENT_DETAIL_FIELDS, CONTENT_LIST_FIELDS, add_content_detail_figures,
                                           add_content_list_figures)
from tools.partner.orders import metrics as om
from tools.partner.support.tools import _lookups, _resolve
from tools.partner.support.metrics import (PARTNER_SUPPORT_CONTACT_FIELDS, TICKET_SCAN_FIELDS, add_contact_figures, add_ticket_flags,
                                        add_ticket_list_figures, complete_support_dashboard, make_ticket_detail_figures,
                                        summarise_tickets)
from tools.fpo.content_support import metrics as sm

ROLES = ("Fpo", "FPO")
DEFAULT_PAGE = 25
LANG = Text("Reader language: en, hi, te or ta (only content published in that language is translated; English otherwise)")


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


# --- content ----------------------------------------------------------------------------------------------------------
@fpo_tool(roles=ROLES)
async def list_fpo_content(
    config: RunnableConfig,
    content_type_id: Text("Type: BLOG, ARTICLE, VIDEO, ADVISORY or ANNOUNCE") = None,
    search: Text("Title text") = None,
    crop_id: Text("Crop id from list_fpo_crops") = None,
    category_id: Text("Content category id") = None,
    lang: LANG = None,
    sort_by: Text("Sort by: published_at (newest, the default), view_count (most viewed) or title") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Published advisories, blogs, articles, videos and announcements for farmers and FPOs, newest first, 25 unless you pass a limit (at most 100, with the total in rows_total). Each has the content id, type, title, sub title, a short plain-text description, author, language, publish date, days since published, views, likes, category, tags, crops, key takeaway, reading time or video length. Image links, SEO fields and counters of no use to an FPO are not returned. The note has page_totals for this page only. Use for "any advisories for paddy", "latest announcements" or "most read articles"; filter by type, crop, category or title text; sort_by view_count for the most read. For the full text use get_fpo_content_item."""
    return await call(config, "/content/", dict(
            content_type_id=content_type_id, search=search, crop_id=crop_id, category_id=category_id, lang=lang,
            sort_by=sort_by or "published_at", skip=skip, limit=limit or DEFAULT_PAGE),
            fields=CONTENT_LIST_FIELDS, enrich=add_content_list_figures)


@fpo_tool(roles=ROLES)
async def get_fpo_content_item(
    config: RunnableConfig,
    content_id: Required("Content id (UUID) from list_fpo_content"),
    lang: LANG = None,
):
    """One published article, advisory, blog, video page or announcement as readable plain text (up to 6,000 characters, the note says when cut): title, type, author, publish date, key takeaway, reading time, the quick-overview rows, the questions and answers inside it, and the names of attached documents. Links to images, videos and files are not returned. Needs the content id from list_fpo_content. Use to read an item in full, e.g. "read me that advisory" or "what does it say about dosage"."""
    return await call(config, "/content/{content_id}", dict(content_id=content_id, lang=lang),
                      fields=CONTENT_DETAIL_FIELDS, enrich=add_content_detail_figures, record=True)


# --- support tickets --------------------------------------------------------------------------------------------------
@fpo_tool(roles=ROLES)
async def get_my_fpo_ticket_dashboard(config: RunnableConfig):
    """Support ticket counts for the signed-in FPO: total, open, assigned, in progress, resolved and closed. The backend leaves out two statuses, so this also reads them: pending_customer and reopened are exact, with unresolved (everything not resolved or closed), resolved_or_closed_pct and each status's share. split_check is false when the counts do not add up to the total. Use for "how many open tickets do I have". For the ticket rows use list_my_fpo_tickets; for ages and resolution times use get_my_fpo_ticket_totals."""
    first = await call(config, "/support/tickets/dashboard", record=True)
    try:
        body = json.loads(first[0])
    except ValueError:
        return first
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    pending, reopened = await asyncio.gather(call(config, "/support/tickets/", dict(status_id="IS04", limit=1)),
                                             call(config, "/support/tickets/", dict(status_id="IS07", limit=1)))
    counts = [json.loads(x[0]) for x in (pending, reopened)]
    if not all(c.get("ok") and isinstance(c.get("note", {}).get("rows_total"), int) for c in counts):
        body["note"]["split"] = "pending customer and reopened could not be read, so they are not split here"
        return _result(body)
    complete_support_dashboard(body["data"], counts[0]["note"]["rows_total"], counts[1]["note"]["rows_total"])
    return _result(body)


@fpo_tool(roles=ROLES)
async def list_my_fpo_tickets(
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
    """The support tickets the signed-in FPO raised, newest first, 25 unless you pass a limit (at most 100, with the total). Each has ticket number, subject, status, who it is assigned to, dates, and worked-out figures: category and priority names, is_open, age_days, days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count, has_attachment. The text of the ticket is not in a list: use get_my_fpo_ticket. Status, priority and category take names. open_only and older_than_days read every ticket and filter here, so the total is exact. Use for "my open tickets" or "tickets waiting more than a week". For counts use get_my_fpo_ticket_dashboard; for ages and groupings use get_my_fpo_ticket_totals."""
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


@fpo_tool(roles=ROLES)
async def get_my_fpo_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_fpo_tickets")):
    """One of the FPO's support tickets in full: subject, description, status, who it is assigned to, the replies (who and when, with the text), escalations and dates, with worked-out figures (category and priority names, age_days, days_to_resolve, first_response_hours, last_comment_by, comment_count). Texts are shown with phone numbers, emails and ID numbers masked, each cut to 400 characters (text_shortened says if any was cut). Needs the ticket id from list_my_fpo_tickets. Use for "what is the reply on my ticket"."""
    lookups = await _lookups(config)
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id), fields=sm.FPO_TICKET_DETAIL_FIELDS,
                      enrich=make_ticket_detail_figures(lookups), record=True)


@fpo_tool(roles=ROLES)
async def get_my_fpo_ticket_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only this status, by name") = None,
    priority: Text("Only this priority, by name") = None,
    category: Text("Only this category, by name") = None,
):
    """Totals over ALL the FPO's support tickets (the dates are the day each was raised), not one page: tickets, open, resolved or closed (with the share), reopened, escalated; the open ones by age (0-2, 3-7, 8-14, 15-30, 31+ days), unassigned, older than 7 days and with no update for 7 days, and the oldest; resolution (average days to resolve, fastest, slowest, average first response in hours); and by status, priority, category and month. Use for "how many of my tickets are open", "how long have my tickets been waiting" and "how long did support take". If note.scan.complete is false the figures are partial."""
    lookups, backend, failure = await _filters(config, status, priority, category)
    if failure:
        return failure
    scan, failure = await scan_list(config, "/support/tickets/", backend, TICKET_SCAN_FIELDS)
    if failure:
        return failure
    figures = summarise_tickets(sm.within(scan.rows, "created_at", date_from, date_to), lookups)
    for who in ("top_raisers", "open_by_assignee"):      # the FPO is the only raiser; the handler's staff names stay out
        figures.pop(who, None)
    data = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status, priority=priority,
                                             category=category).items() if v}, **figures}
    return package_result({"data": data}, scan.source, record=True, note=sm.scan_note(scan, "tickets"))


@fpo_tool(roles=ROLES)
async def get_fpo_support_contact(config: RunnableConfig):
    """The platform's customer care phone number and hours, support email and response time, and business hours, with open_now (is support open right now, India time) and today_hours. This is the company's public customer care line, not a person's number. Use for "how do I contact support", "what is the helpline number" or "is support open now". It returns no tickets: for the FPO's own tickets use list_my_fpo_tickets."""
    return await call(config, "/support/contact", None, fields=PARTNER_SUPPORT_CONTACT_FIELDS, enrich=add_contact_figures, record=True)
