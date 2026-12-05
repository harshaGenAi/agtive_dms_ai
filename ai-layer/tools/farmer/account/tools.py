"""Farmer cart, wishlist, coupons, notifications, referral and reward points, support tickets and QR scans (menu code: none,
see tasks/2026-12-04/farmer-account-frmaccount/).

Routes (all keyed to the caller's own user id by the backend, nothing taken from the request):
cart_service/router.py GET /cart/, /cart/coupons (source is not exposed, so it stays LOYALTY; source=LOCAL
is admin only); wishlist_service/router.py GET /wishlist/; common/notification_router.py GET /notifications/ and
/notifications/unread-count; products/qr_router.py GET /products/qr/my-scans (matched on the caller scanner id;
partner_code override not exposed); referral_service/router.py GET /referral/me, /summary/me, /wallet-summary;
support_service/router.py GET /support/tickets/ (scoped via _org: FARMER uses own user_id), /lookups, /{id} and
GET /support/contact (global, the company's customer care).

Not exposed: cart/wishlist/coupon/referral/ticket writes, mark-read, /cart/influencer/{farmer_id} (influencer only),
/cart/coupons/{id} (admin), /cart/validate-points (compute), /cart/loyalty-tiers and /cart/coupon-usage-history/me (todo),
/referral/members/me (lists referred people with email and mobile), /referral/history/me, /referral/usage-history/me (todo),
wishlist share links, the loyalty service routes (they need a partner-code header, covered by the wallet summary),
referral settings (Super Admin), ticket targets (create-form picker), the ticket WebSocket.

Totals: the cart and wishlist routes send everything at once, so the totals are exact. Notifications, tickets and QR scans
are paged: the three *_totals tools read every page (up to a cap, and say when it is hit).
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, Text, _fail, call, farmer_tool, package_result
from tools.partner.orders import metrics as om
from tools.partner.support.tools import DEFAULT_PAGE, _lookups, _matches, _resolve
from tools.partner.support.metrics import (PARTNER_SUPPORT_CONTACT_FIELDS, TICKET_FLAG_FIELDS, TICKET_SCAN_FIELDS, add_contact_figures,
                                        add_lookup_figures, add_ticket_flags, add_ticket_list_figures, make_ticket_detail_figures,
                                        DETAIL_FLAG_FIELDS, summarise_tickets)
from tools.farmer.account import metrics as fm
from tools.farmer.account.totals import count_qr_scans, scan_list, scan_qr_pages

ROLES = ("Farmer",)

FARMER_TICKET_LIST_FIELDS: list[Any] = [
    "ticket_id", "ticket_number", "subject", "status_id", "status_label", "resolution_type_name", "assigned_role", "assigned_name",
    "created_at", "updated_at", "resolved_at", "closed_at", *TICKET_FLAG_FIELDS]
FARMER_TICKET_DETAIL_FIELDS: list[Any] = [
    "ticket_id", "ticket_number", "subject", "description", "status_id", "status_label", "resolution_type_name", "resolution_notes",
    "assigned_role", "assigned_name", "created_at", "updated_at", "resolved_at", "closed_at",
    ("comments", ["message", "commented_by_org_type", "created_at"]),
    ("escalations", ["from_role", "to_role", "reason", "escalated_at"]),
    *DETAIL_FLAG_FIELDS]
FARMER_LOOKUP_FIELDS: list[Any] = [("categories", ["id", "name"]), ("priorities", ["id", "name"]), ("statuses", ["id", "name"]), "counts"]
DEFAULT_ROWS = 25


def _scan_note(scan: Any, what: str) -> dict[str, Any]:
    """The tool note for a scan of every page of a paged list (notifications, tickets)."""
    return {"scan": {f"{what}_read": len(scan.rows), f"{what}_matching": scan.total, "complete": scan.complete,
                     **({} if scan.complete else {"warning": f"only the newest {len(scan.rows)} of {scan.total} {what} were read, "
                                                           "so the figures are partial"})}}


def _within(rows: list[dict[str, Any]], key: str, start: str | None, end: str | None) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        day = om._day(r.get(key))
        if (not start or (day and day.isoformat() >= start)) and (not end or (day and day.isoformat() <= end)):
            out.append(r)
    return out


# ---- cart and wishlist ---------------------------------------------------------------------------

@farmer_tool(roles=ROLES)
async def get_my_farmer_cart(config: RunnableConfig):
    """The farmer's cart right now: each line with product, brand, pack, quantity, list price, price charged, line total and
    saving, the bill (total price, product discount, GST, coupon and points discount, net price, total savings), the applied
    coupon, any price changes, and a summary (lines, total quantity, net payable, you_save, is_empty). Use for "what is in my
    cart", "how much is my cart" or "how much am I saving". For saved products use get_my_farmer_wishlist."""
    return await call(config, "/cart/", None, fields=fm.CART_FIELDS, enrich=fm.add_cart_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_wishlist(
    config: RunnableConfig,
    stock: Choice("Only products in stock or out of stock; default all", "all", "in_stock", "out_of_stock") = None,
    sort_by: Choice("Order of the list; default newest saved first", "newest", "oldest", "price_asc", "price_desc", "name_asc") = None,
):
    """The products the farmer saved to the wishlist: name, brand, pack size, list price, price, retailer, in stock, already in
    the cart, the date saved and the discount. The note has wishlist_totals over every product (products, in stock, out of
    stock, already in cart, on discount, total price of one unit of each). Use for "what is on my wishlist", "how many products
    did I save" or "which saved products are out of stock". For items in the cart use get_my_farmer_cart."""
    return await call(config, "/wishlist/", dict(stock=stock, sort_by=sort_by), fields=fm.WISHLIST_FIELDS,
                      enrich=fm.add_wishlist_figures)


# ---- coupons -------------------------------------------------------------------------------------

@farmer_tool(roles=ROLES)
async def list_my_farmer_coupons(
    config: RunnableConfig,
    status: Text("usable (or active), used, expired, or a backend status such as LOCKED; default all") = None,
):
    """The coupons issued to the farmer: code, name, value ("10% off" or "Rs 100 off"), minimum order value, partner, status,
    validity dates, and worked-out is_usable_now, is_expired, days_to_expiry and expires_soon. The note has coupon_totals over
    ALL the coupons whatever the filter (coupons, usable now, expiring within 7 days, used, expired, the rupee value of usable
    flat coupons, usable by partner, next to expire, saved with used ones). Use for "do I have any coupons", "which coupon is
    about to expire" or "how much can my coupons save". For reward points use get_my_farmer_reward_points."""
    first = await call(config, "/cart/coupons", None)
    body = json.loads(first[0])
    if not body.get("ok"):
        return first
    rows = fm._dicts(body.get("data"))
    today = om._today()
    for r in rows:
        fm.add_coupon_flags(r, today)
    note = fm.coupon_totals(rows)
    seen, sent = body["note"].get("rows_shown"), body["note"].get("rows_total")
    if isinstance(seen, int) and isinstance(sent, int) and sent > seen:
        note["warning"] = f"only the first {seen} of {sent} coupons were read, so the totals are partial"
    keep = fm.coupon_status_filter(status)
    shown = [r for r in rows if keep(r)] if keep else rows
    return package_result({"data": shown, "total": len(shown)}, body["source"], fm.COUPON_FIELDS, note=note)


# ---- notifications -------------------------------------------------------------------------------

@farmer_tool(roles=ROLES)
async def list_my_farmer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Text("One source only: CAMPAIGN, ORDER, INDENT or ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The farmer's notifications, newest first, 25 unless you pass a limit (at most 100, with the total): title, message
    (phone numbers and emails masked, cut to 300 characters), source (order, activity, campaign, indent), type, read or unread,
    date and age in days. Filter by read state or source. The note has page_totals for this page only. Use for "any new
    notifications" or "show my unread alerts". For how many are unread, and by source, use get_my_farmer_notification_totals."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source.strip().upper() if source else None, skip=skip,
                                                       limit=limit or DEFAULT_ROWS),
                      fields=fm.NOTIFICATION_FIELDS, enrich=fm.add_notification_figures)


@farmer_tool(roles=ROLES)
async def get_my_farmer_notification_totals(
    config: RunnableConfig,
    source: Text("Only this source: CAMPAIGN, ORDER, INDENT or ACTIVITY") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Totals over ALL the farmer's notifications, not one page: how many, unread and read, the unread share, by source (with
    the unread count of each), by type (top 10), received today and in the last 7 days, and how long the oldest unread one has
    waited. unread_count_backend is the backend's own unread count for cross-checking. Use for "how many unread notifications",
    "unread order alerts" or "did anything come in this week". If note.scan.complete is false the figures are partial."""
    args = dict(source=source.strip().upper() if source else None)
    scan, failure = await scan_list(config, "/notifications/", args, fm.NOTIFICATION_SCAN_FIELDS)
    if failure:
        return failure
    rows = _within(scan.rows, "created_at", date_from, date_to)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(source=source, date_from=date_from, date_to=date_to).items() if v},
                            **fm.summarise_notifications(rows)}
    if not (date_from or date_to):
        unread = json.loads((await call(config, "/notifications/unread-count", record=True))[0])
        count = unread.get("data", {}).get("unread_count") if unread.get("ok") and isinstance(unread.get("data"), dict) else None
        data["unread_count_backend"] = count
        data["unread_matches"] = None if count is None or source else count == data["unread"]
    return package_result({"data": data}, scan.source, record=True, note=_scan_note(scan, "notifications"))


# ---- referral and reward points ------------------------------------------------------------------

@farmer_tool(roles=ROLES)
async def get_my_farmer_referral_code(config: RunnableConfig):
    """The farmer's own referral code and ready-made share message, with referral points earned, used and available (points_check
    is false if earned minus used is not available). Use for "what is my referral code" or "how do I invite friends". For how many
    people were referred use get_my_farmer_referral_summary."""
    return await call(config, "/referral/me", None, fields=fm.REFERRAL_CODE_FIELDS, enrich=fm.add_referral_code_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_referral_summary(config: RunnableConfig):
    """The farmer's referral totals: points earned, used and available, how many people joined (member_count), how many referrals
    are pending or awarded, not_yet_awarded and awarded_pct. Use for "how many people have I referred" or "how many referral
    rewards have I received". For the code itself use get_my_farmer_referral_code; for loyalty plus referral points use
    get_my_farmer_reward_points."""
    return await call(config, "/referral/summary/me", None, fields=fm.REFERRAL_SUMMARY_FIELDS,
                      enrich=fm.add_referral_summary_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_reward_points(config: RunnableConfig):
    """The farmer's combined reward wallet: loyalty points (available, earned, redeemed, locked) in total and per partner
    programme, referral points, and the total reward points. `summary` gives total_available (loyalty plus referral points that
    can be used now), locked, total earned and used ever, and the number of partners. Use for "how many reward points do I have"
    or "my loyalty balance". For referral-only details use get_my_farmer_referral_summary."""
    return await call(config, "/referral/wallet-summary", None, fields=fm.WALLET_FIELDS, enrich=fm.add_wallet_figures, record=True)


# ---- support -------------------------------------------------------------------------------------

@farmer_tool(roles=ROLES)
async def list_my_farmer_support_tickets(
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
    limit: Limit = None,
):
    """The support tickets the farmer raised, newest first, 25 unless you pass a limit (at most 100, with the total). Each has
    ticket number, subject, status, who it is assigned to, dates, and worked-out figures: category and priority names, is_open,
    age_days, days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count, has_attachment. The text of the
    ticket is not in a list: use get_my_farmer_support_ticket. Status, priority and category take names. open_only and
    older_than_days read every ticket and filter here, so the total is exact. Use for "my open complaints" or "what is the status
    of my ticket". For counts and ages use get_my_farmer_support_totals."""
    lookups = await _lookups(config)
    wanted = {}
    for group, text, ident in (("statuses", status, status_id), ("priorities", priority, priority_id),
                               ("categories", category, category_id)):
        value, problem = _resolve(lookups, group, text or ident)
        if problem:
            return _fail(problem, {})
        wanted[group] = value
    backend = dict(status_id=wanted["statuses"], priority_id=wanted["priorities"], category_id=wanted["categories"])
    if open_only or older_than_days is not None:
        scan, failure = await scan_list(config, "/support/tickets/", backend, TICKET_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in fm._dicts(scan.rows):
            probe = dict(row)
            add_ticket_flags(probe, today, lookups)
            if open_only and not probe["is_open"]:
                continue
            if older_than_days is not None and not (probe["is_open"] and (probe["age_days"] or 0) > older_than_days):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              FARMER_TICKET_LIST_FIELDS, lambda rows: add_ticket_list_figures(rows, lookups),
                              note=_scan_note(scan, "tickets"))
    return await call(config, "/support/tickets/", dict(**backend, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=FARMER_TICKET_LIST_FIELDS, enrich=lambda rows: add_ticket_list_figures(rows, lookups))


@farmer_tool(roles=ROLES)
async def get_my_farmer_support_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_farmer_support_tickets")):
    """One of the farmer's support tickets in full: subject, description, status, who it is assigned to, the replies (who and
    when, with the text), escalations and dates, with worked-out figures (category and priority names, age_days, days_to_resolve,
    first_response_hours, last_comment_by, comment_count). Texts are shown with phone numbers, emails and ID numbers masked, each
    cut to 400 characters (text_shortened says if any was cut). Needs the ticket id from list_my_farmer_support_tickets. Use for
    "what did support reply on my ticket"."""
    lookups = await _lookups(config)
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id), fields=FARMER_TICKET_DETAIL_FIELDS,
                      enrich=make_ticket_detail_figures(lookups), record=True)


@farmer_tool(roles=ROLES)
async def get_farmer_support_lookups(config: RunnableConfig):
    """The ticket categories, priorities and statuses with their ids and names, and `counts` of how many options each has. You do
    not need it to filter list_my_farmer_support_tickets: that tool takes a status, priority or category by name. Call it to see
    which names exist. It returns no tickets and no contact details."""
    return await call(config, "/support/tickets/lookups", None, fields=FARMER_LOOKUP_FIELDS, enrich=add_lookup_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_farmer_support_contact(config: RunnableConfig):
    """The platform's customer care phone number and hours, support email and response time, and business hours, with open_now (is
    support open right now, India time) and today_hours. This is the company's public customer care line, not a person's number.
    Use for "how do I contact support", "customer care number" or "is support open now". It returns no tickets: for the farmer's own
    tickets use list_my_farmer_support_tickets."""
    return await call(config, "/support/contact", None, fields=PARTNER_SUPPORT_CONTACT_FIELDS, enrich=add_contact_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_support_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only this status, by name") = None,
    priority: Text("Only this priority, by name") = None,
    category: Text("Only this category, by name") = None,
):
    """Totals over ALL the farmer's support tickets (the dates are the day each was raised), not one page: tickets, open, resolved
    or closed (with the share), reopened, escalated; the open ones by age (0-2, 3-7, 8-14, 15-30, 31+ days), unassigned, older than
    7 days and with no update for 7 days, and the oldest; resolution (average days to resolve, fastest, slowest, average first
    response in hours); and by status, priority, category and month. Use for "how many of my tickets are open", "how long have my
    complaints been waiting" and "how long did support take". If note.scan.complete is false the figures are partial."""
    lookups = await _lookups(config)
    wanted = {}
    for group, text in (("statuses", status), ("priorities", priority), ("categories", category)):
        value, problem = _resolve(lookups, group, text)
        if problem:
            return _fail(problem, {})
        wanted[group] = value
    backend = dict(status_id=wanted["statuses"], priority_id=wanted["priorities"], category_id=wanted["categories"])
    scan, failure = await scan_list(config, "/support/tickets/", backend, TICKET_SCAN_FIELDS)
    if failure:
        return failure
    figures = summarise_tickets(_within(scan.rows, "created_at", date_from, date_to), lookups)
    for who in ("top_raisers", "open_by_assignee"):      # the farmer is the only raiser; the handler's staff names stay out
        figures.pop(who, None)
    data = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status, priority=priority,
                                             category=category).items() if v}, **figures}
    return package_result({"data": data}, scan.source, record=True, note=_scan_note(scan, "tickets"))


# ---- QR scans ------------------------------------------------------------------------------------

@farmer_tool(roles=ROLES)
async def list_my_farmer_qr_scans(
    config: RunnableConfig,
    status: Text("Result: genuine, duplicate or blacklisted (comma-separated for several); default all") = None,
    page: Num("Page number, from 1", ge=1) = None,
    page_size: Num("Rows per page, 1 to 100; default 25", ge=1, le=100) = None,
):
    """The product QR codes the farmer scanned to check authenticity, newest first, 25 a page with the total: each scan with
    result (Genuine, Duplicate or Blacklisted), message, product name and code, batch, serial number, date, days ago, city and
    state, suspicious and alert flags, expiry date and whether the product is expired. Filter by result. The note has page_totals
    for this page only. Use for "was the product I scanned genuine" or "my QR scan history". For counts over every scan use
    get_my_farmer_qr_scan_totals."""
    got = await call(config, "/products/qr/my-scans", dict(status=fm.qr_status_arg(status), page=page, page_size=page_size or DEFAULT_ROWS))
    body = json.loads(got[0])
    if not body.get("ok"):
        return got
    rows, total, pages = fm.qr_items_of(body)
    return package_result({"data": rows, "total": total if total is not None else len(rows)}, body["source"], fm.QR_SCAN_FIELDS,
                          fm.add_qr_page_figures, note={"paging": {"page": page or 1, "page_size": page_size or DEFAULT_ROWS,
                                                                   "total_pages": pages}})


@farmer_tool(roles=ROLES)
async def get_my_farmer_qr_scan_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Totals over ALL the farmer's QR scans, not one page: how many, by result (Genuine, Duplicate, Blacklisted), the genuine
    share, problem scans (duplicate plus blacklisted), suspicious and alert counts, scans of expired products, distinct products
    and codes, codes scanned more than once, by product (top 10) and by month, scans in the last 30 days and the first and last
    scan. exact_by_result is the backend's own count for each result (without a date range). Use for "how many of my scans were
    genuine", "did I scan any fake product" or "which product did I scan most". If note.scan.complete is false the figures are
    partial."""
    scan, failure = await scan_qr_pages(config)
    if failure:
        return failure
    rows = _within(scan.rows, "scanned_on", date_from, date_to)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to).items() if v},
                            **fm.summarise_qr_scans(rows)}
    if not (date_from or date_to):
        counts = await asyncio.gather(*(count_qr_scans(config, s) for s in fm.SCAN_STATUSES))
        data["exact_by_result"] = {fm.RESULT_NAMES[s]: c for s, c in zip(fm.SCAN_STATUSES, counts)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())
