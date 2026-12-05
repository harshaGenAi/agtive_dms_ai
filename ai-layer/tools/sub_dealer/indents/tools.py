"""Sub-Dealer indents (SDL009): indent_service/router.py.

A sub-dealer has a dual role: indents it raised UP to its parent (a dealer) and indents its retailers raised DOWN to it. The backend
scopes both by the login (repository.py `list`, `_scope_conditions`); `requester_type` narrows to one of the two. Every tool keeps only
the fields a question needs and adds worked-out ones (see sub_dealer_indent_metrics.py, which builds on the partner and dealer
helpers). The fields left out, and why, are listed in tasks/2026-12-04/sub_dealer-indents-sdl009/.

Roles: none of these GET routes has a role check (only an org-type check that SUB_DEALER passes), so both Sub-Dealer roles are listed.

Not exposed: /partner-products, /my-partners, /my-children, /child-products and /all-parents (pickers for create forms); /export routes
(downloads); /indents/analytics (the reports module, SDL005); all POST/PUT/DELETE routes (create, approve, reject, cancel).
/indents/parent-products takes a caller-supplied parent id and the backend also lists that parent's catalog and stock for any id, so the
tool first checks that the id is one of the sub-dealer's own approvers (SD-D4).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, _fail, _result, call, package_result,
                     sub_dealer_tool)
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import INDENT_AUDIT_FIELDS, add_indent_audit_figures, compare
from tools.retailer.dashboard.totals import scan_list, scan_note
from tools.sub_dealer.indents import metrics as im

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")
DEFAULT_PAGE = 25            # the backend's own default is 10 (20 for the audit log)
LIST = "/indents/list-indents"
DIRECTION = Choice("Raised by me = indents I raised to my parent; Raised to me = indents my retailers raised to me. Omit for both.",
                   im.RAISED_BY_ME, im.RAISED_TO_ME)


def _scan_note(scan: Any) -> dict[str, Any]:
    return scan_note(scan, "indents")


def _requester(direction: str | None, requester_type: str | None) -> str | None:
    """The backend's requester_type: SUB_DEALER (mine) or RETAILER (raised to me); the direction wins when both are given."""
    return im.DIRECTION_TO_REQUESTER.get(direction or "") or requester_type


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def get_sub_dealer_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the sub-dealer's indents by status (total, pending, partially approved, pending dealer response, approved, rejected,
    modified, cancelled and completed), for the indents it raised AND the ones its retailers raised to it together (the backend does
    not split them). The tool adds `by_direction`: indents, value and the counts by status for each of "Raised by me" and "Raised to
    me", and `waiting_on_me` (how many wait for me to act, and the oldest). Use for "how many indents are pending" or "how many
    indents are waiting for me". For the indents themselves use list_sub_dealer_indents; for values, products and ageing use
    get_sub_dealer_indent_totals."""
    first = await call(config, "/indents/indent-summary", dict(date_from=date_from, date_to=date_to), record=True)
    try:
        body = json.loads(first[0])
    except (TypeError, ValueError):
        return first
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, _failed = await scan_list(config, LIST, dict(date_from=date_from, date_to=date_to), im.SD_SCAN_FIELDS)
    if scan is None:
        body["note"]["by_direction"] = "the indents could not be read, so the split by direction is not here"
        return _result(body)
    body["data"]["by_direction"] = im.direction_counts(scan.rows)
    body["note"].update(_scan_note(scan))
    return _result(body)


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_indents(
    config: RunnableConfig,
    requester_type: Choice("SUB_DEALER = indents I raised to my parent, RETAILER = indents my retailers raised to me. Omit for both.",
                           "SUB_DEALER", "RETAILER") = None,
    search: Text("Indent id, requester name or code, or territory") = None,
    status: Choice("Indent status", *im.STATUS_CHOICES) = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    parent_id: Text("Only indents raised to this approver id, from list_sub_dealer_indent_approvers") = None,
    parent: Text("Only indents I raised to a parent whose name contains this") = None,
    open_only: Flag("Only indents not yet decided (pending, modified or waiting for a reply)") = None,
    waiting_on_me: Flag("Only indents that wait for me to act") = None,
    awaiting_order: Flag("Only approved indents that have not become an order yet") = None,
    product: Text("Only indents with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the sub-dealer's indents, one page (newest first, 25 unless you pass a limit, at most 100, with the total), both the ones
    it raised to its parent and the ones its retailers raised to it. Each has indent id, direction, counterparty (the parent, or the
    retailer who raised it), status, priority, dates, quantities, values, the order made from it, its lines, and worked-out figures:
    is_open, waiting_on (Me, Parent or Retailer), waiting_on_me, days_open, days_since_update, days_to_decide, order_raised,
    awaiting_order, is_past_expected_date, qty_requested, qty_approved and approved_qty_pct. The note has page_totals (indents, value,
    open, waiting on me, by direction and status) for this page only. open_only, waiting_on_me, awaiting_order, product and parent make
    the tool read every matching indent and filter here, so the total is exact. Use for "my pending indents", "which indents need my
    approval" or "largest indents this month". When more match than are shown, ask for a bigger limit or the next skip before listing
    "all" of them. For counts use get_sub_dealer_indent_summary."""
    sort = "grand_total" if sort_by == "total_value" else sort_by      # the backend has no total_value column and falls back to created_at
    args = dict(requester_type=requester_type, search=search, status=status, priority=priority, territory=territory,
                parent_id=parent_id, date_from=date_from, date_to=date_to, sort_by=sort, sort_dir=sort_dir)
    if open_only or waiting_on_me or awaiting_order or product or parent:
        scan, failure = await scan_list(config, LIST, args, im.SD_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        needle, who = (product or "").strip().lower(), (parent or "").strip().lower()
        for row in (r for r in scan.rows if isinstance(r, dict)):
            probe = dict(row)
            im.add_sd_flags(probe, today)
            if (open_only and not probe["is_open"]) or (waiting_on_me and not probe["waiting_on_me"]) \
                    or (awaiting_order and not probe["awaiting_order"]):
                continue
            if who and (probe["direction"] != im.RAISED_BY_ME or who not in str(row.get("parent_name") or "").lower()):
                continue
            if needle and not any(needle in str(i.get("product_name") or "").lower() for i in (row.get("items") if isinstance(row.get("items"), list) else []) if isinstance(i, dict)):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              im.SD_INDENT_LIST_FIELDS, im.add_sd_list_figures, note=_scan_note(scan))
    return await call(config, LIST, {**args, "skip": skip, "limit": limit or DEFAULT_PAGE},
                      fields=im.SD_INDENT_LIST_FIELDS, enrich=im.add_sd_list_figures)


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def get_sub_dealer_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_sub_dealer_indents")):
    """The full detail of one indent: lines (requested and approved quantity, price, GST, and the stock available to approve it), the
    requester card with credit (limit, outstanding, available), who it was raised to, ship-to, warehouse, status and dates. Already
    worked out: direction, counterparty, waiting_on, waiting_on_me, is_open, days_open, days_since_update, days_to_decide,
    order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved, approved_qty_pct, and from the stock figures
    lines_short_of_stock, short_units and can_fulfil_from_stock (does the approver's stock cover every line: my parent's when I raised
    it, mine when a retailer raised it to me). Use for "what is in indent X" or "can I fulfil indent X". Needs the indent id from
    list_sub_dealer_indents."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id),
                      fields=im.SD_INDENT_DETAIL_FIELDS, enrich=im.add_sd_detail_figures, record=True)


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def get_sub_dealer_indent_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Only this status", *im.STATUS_CHOICES) = None,
    product: Text("A product name, to also get its requested quantity and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the sub-dealer's indents in a period (the date raised), both directions, read here because no route totals
    them: for `raised_by_me` and for `raised_to_me` separately, the indents (count, value, average value, requested quantity,
    approval and rejection rate, average days to decide), open ones (count, value, waiting on the other side, past expected date, the
    oldest), approved ones with no order yet, open indents by age (0-7, 7-15, 15-30, 30+ days), by status, by month, by counterparty
    (top 10: the parent I raised to, or the retailer who raised to me; with the most indents, value, open and rejected) and by
    product (top 15 by requested quantity, plus the product asked for). `waiting_on_me` counts what needs my action. Give
    compare_from and compare_to for an earlier period and the change in each direction. With no dates it covers every indent. Use for
    "which products do my retailers indent most", "how old are my pending indents", "which retailer raises the most" and "this month
    against last". If the note says scan.complete is false, only the newest indents were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    scan, failure = await scan_list(config, LIST, args, im.SD_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **im.summarise_sd_indents(scan.rows, product)}
    note = _scan_note(scan)
    if compare_from:
        earlier, failure = await scan_list(config, LIST, {**args, "date_from": compare_from, "date_to": compare_to}, im.SD_SCAN_FIELDS)
        if failure:
            return failure
        before = im.summarise_sd_indents(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **{k: compare(data[k], before[k]) for k in ("raised_by_me", "raised_to_me")}}
        note["earlier_scan"] = _scan_note(earlier)["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


def _audit_figures(rows: list[Any]) -> dict[str, Any]:
    note = add_indent_audit_figures(rows)
    im.mask_audit_text(rows)
    return note


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_indent_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "UPDATE", "SUBMIT", "CANCEL", "ACCEPT", "APPROVE", "PARTIAL_APPROVE", "RESPOND", "REJECT") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail of events on the sub-dealer's indents (raised by it and raised to it), newest first (25 unless you pass
    a limit): the action, who did it (a name), their role and when. Each entry also has indent_number, reject_reason (for a rejection,
    read from the description), created_on and days_ago, and the note has page_totals (entries, indents touched, counts by action and
    person) for this page only. It cannot be filtered by indent, so to find one indent's entries narrow by date and action and match
    indent_number. Use for "who approved indent X" or "why was indent X rejected". For the indent itself use get_sub_dealer_indent."""
    return await call(config, "/indents/audit-logs", dict(action=action, date_from=date_from, date_to=date_to, skip=skip,
                                                          limit=limit or DEFAULT_PAGE),
                      fields=INDENT_AUDIT_FIELDS, enrich=_audit_figures)


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_indent_approvers(config: RunnableConfig):
    """The parents (dealers) this sub-dealer is approved to raise indents to: id, type, name, dealer code, city and state. The
    sub-dealer's OWN credit is on every row (my_credit_limit, my_credit_available, my_credit_used and my_credit_used_pct): it is one
    limit for the sub-dealer, not a limit per parent. Use for "who can I raise an indent to" or "how much credit do I have left with my
    dealer". Its ids feed list_sub_dealer_parent_products and the parent filter of list_sub_dealer_indents."""
    return await call(config, "/indents/my-parents", fields=im.PARENT_FIELDS, enrich=im.add_parent_figures)


async def _own_parent_ids(config: RunnableConfig) -> set[str] | None:
    """The ids of this sub-dealer's approvers, or None when they could not be read (then the check is skipped)."""
    try:
        body = json.loads((await call(config, "/indents/my-parents", fields=["parent_id"]))[0])
    except (TypeError, ValueError):
        return None
    data = body.get("data") if isinstance(body, dict) and body.get("ok") else None
    if not isinstance(data, list):
        return None
    return {str(r["parent_id"]) for r in data if isinstance(r, dict) and r.get("parent_id")}


@sub_dealer_tool(module="SDL009", roles=BOTH)
async def list_sub_dealer_parent_products(
    config: RunnableConfig,
    parent_id: Required("Id of the dealer to order from, as shown in list_sub_dealer_indent_approvers"),
    search: Text("Part of a product name, SKU code or category") = None,
    in_stock_only: Flag("Only products the parent has stock of") = None,
    priced_only: Flag("Only products with a price for me (the ones I can indent)") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products a dealer has mapped to this sub-dealer, 25 unless you pass a limit (the backend sends them all at once, so the
    total is exact): name, SKU, category, unit, pack size, the sub-dealer's buying price (dealer_price), MRP, margin_pct (what the
    sub-dealer earns selling at the MRP: (mrp - my price) / mrp), discount, minimum order quantity, GST, the parent's available
    quantity, in_stock and priced (unpriced products are listed without a price and cannot be indented). The note has page_totals for
    the rows returned. Use for "what can I order from my dealer", "my price for X" or "which products does my dealer have in stock".
    Needs the parent id from list_sub_dealer_indent_approvers; an id that is not one of my approvers is refused."""
    mine = await _own_parent_ids(config)
    if mine and str(parent_id) not in mine:
        return _fail("That id is not one of this sub-dealer's approvers. Use an id from list_sub_dealer_indent_approvers.", {})
    got = await call(config, "/indents/parent-products", dict(parent_id=parent_id), fields=im.PARENT_PRODUCT_FIELDS,
                     enrich=im.add_parent_product_figures)
    try:
        body = json.loads(got[0])
    except (TypeError, ValueError):
        return got
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("data"), list):
        return got
    rows = [r for r in body["data"] if isinstance(r, dict)]
    needle = (search or "").strip().lower()
    if needle:
        rows = [r for r in rows if any(needle in str(r.get(k) or "").lower() for k in ("product_name", "sku_code", "category"))]
    if in_stock_only:
        rows = [r for r in rows if r.get("in_stock")]
    if priced_only:
        rows = [r for r in rows if r.get("priced")]
    first = skip or 0
    body["data"] = rows[first:first + (limit or DEFAULT_PAGE)]
    body["note"]["rows_total"] = len(rows)
    return _result(body)
