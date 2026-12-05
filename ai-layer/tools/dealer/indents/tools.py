"""Dealer indents (DLR004, analytics DLR010): indent_service/router.py.

A dealer is on both sides of an indent: indents it raised to its partner ("raised by me") and indents its sub-dealers,
retailers and FPOs raised to it ("raised to me"). The backend scopes both by the login. Every tool keeps only the fields a
question needs and adds worked-out ones (see dealer_indent_metrics.py, which builds on the partner helpers). The fields left out,
and why, are listed in tasks/2026-12-01/dealer-indents-dlr004/.

Not exposed: write routes (create, update, submit, approve, reject, cancel); exports (downloads); /all-parents, /my-children,
/child-products, /parent-products (pickers that feed create forms); the dealer_id filter (a dealer's list never names another
dealer, and the sub-dealer name is found with `search`).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call, dealer_tool,
                     package_result)
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import INDENT_AUDIT_FIELDS, add_indent_audit_figures, compare, summarise_indents
from tools.partner.orders.scan import scan_orders
from tools.dealer.indents.metrics import (DEALER_INDENT_DETAIL_FIELDS, DEALER_INDENT_LIST_FIELDS, DEALER_SCAN_FIELDS, DIRECTION_TO_REQUESTER,
                                    PARTNER_FIELDS, PARTNER_PRODUCT_FIELDS, RAISED_BY_ME, RAISED_TO_ME, STATUSES, add_dealer_detail_figures,
                                    add_dealer_flags, add_dealer_list_figures, add_partner_figures, add_partner_product_figures,
                                    direction_counts, summarise_dealer_indents)

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10.
DEFAULT_PAGE = 25
DIRECTION = Choice("Raised by me = indents I raised to my partner; Raised to me = indents my sub-dealers, retailers or FPOs "
                   "raised to me. Omit for both.", RAISED_BY_ME, RAISED_TO_ME)


def _requester(direction: str | None, raised_by: str | None) -> str | None:
    """The backend's requester_type: DEALER (mine), a tier (raised to me by that tier) or REQUESTED (raised to me by anyone)."""
    if raised_by:
        return raised_by
    return DIRECTION_TO_REQUESTER.get(direction or "")


@dealer_tool(module="DLR004")
async def get_my_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the dealer's indents by status (total, pending, partially approved, pending dealer response, approved, rejected,
    modified, cancelled and completed), for the indents it raised AND the ones raised to it together (the backend does not split
    them). The tool adds `by_direction`: indents, value and the counts by status for each of "Raised by me" and "Raised to me",
    and `waiting_on_me` (how many wait for me to act, and the oldest). Use for "how many of my indents are pending" or "how many
    indents are waiting for me". For the indents themselves use list_my_indents; for values, products and ageing use
    get_my_indent_totals."""
    first = await call(config, "/indents/indent-summary", dict(date_from=date_from, date_to=date_to), record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, _failed = await scan_orders(config, "/indents/list-indents", dict(date_from=date_from, date_to=date_to), fields=DEALER_SCAN_FIELDS)
    if scan is None:
        body["note"]["by_direction"] = "the indents could not be read, so the split by direction is not here"
        return _result(body)
    body["data"]["by_direction"] = direction_counts(scan.rows)
    body["note"].update(scan.note())
    return _result(body)


@dealer_tool(module="DLR004")
async def list_my_indents(
    config: RunnableConfig,
    direction: DIRECTION = None,
    raised_by: Choice("Only indents raised to me by this kind of requester", "SUB_DEALER", "RETAILER", "FPO") = None,
    search: Text("Indent id, requester name or code, or territory") = None,
    status: Choice("Indent status", *STATUSES) = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    parent_id: Text("Only indents raised to this approver id (a partner id from list_my_partners)") = None,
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
    """Lists the dealer's indents, one page (newest first, 25 unless you pass a limit, at most 100, with the total), both the ones
    it raised to its partner and the ones raised to it. Each has indent id, direction, counterparty (the partner, or who raised it
    to me), status, priority, dates, quantities, values, the order made from it, its lines, and worked-out figures: is_open,
    waiting_on (Me, Partner or Requester), waiting_on_me, days_open, days_since_update, days_to_decide, order_raised,
    awaiting_order, is_past_expected_date, qty_requested, qty_approved and approved_qty_pct. The note has page_totals (indents,
    value, open, waiting on me, by direction and status) for this page only. open_only, waiting_on_me, awaiting_order and product
    make the tool read every matching indent and filter here, so the total is exact. Use for "show my pending indents", "which
    indents need my approval" or "largest indents this month". When more match than are shown, ask for a bigger limit or the next
    skip before listing "all" of them. For counts use get_my_indent_summary."""
    sort = "grand_total" if sort_by == "total_value" else sort_by      # the backend has no total_value column and falls back to created_at
    args = dict(requester_type=_requester(direction, raised_by), search=search, status=status, priority=priority, territory=territory,
                parent_id=parent_id, date_from=date_from, date_to=date_to, sort_by=sort, sort_dir=sort_dir)
    if open_only or waiting_on_me or awaiting_order or product:
        scan, failure = await scan_orders(config, "/indents/list-indents", args, fields=DEALER_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        needle = (product or "").strip().lower()
        for row in scan.rows:
            probe = dict(row)
            add_dealer_flags(probe, today)
            if (open_only and not probe["is_open"]) or (waiting_on_me and not probe["waiting_on_me"]) \
                    or (awaiting_order and not probe["awaiting_order"]):
                continue
            if needle and not any(needle in str(i.get("product_name") or "").lower() for i in row.get("items") or [] if isinstance(i, dict)):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              DEALER_INDENT_LIST_FIELDS, add_dealer_list_figures, note=scan.note())
    return await call(config, "/indents/list-indents", {**args, "skip": skip, "limit": limit or DEFAULT_PAGE},
                      fields=DEALER_INDENT_LIST_FIELDS, enrich=add_dealer_list_figures)


@dealer_tool(module="DLR004")
async def get_my_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_my_indents")):
    """Returns the full detail of one indent: lines (requested and approved quantity, price, GST, and the stock available to approve
    it), the requester card with credit, who it was raised to, ship-to, warehouse, status and dates. Already worked out: direction,
    counterparty, waiting_on, waiting_on_me, is_open, days_open, days_since_update, days_to_decide, order_raised, awaiting_order,
    is_past_expected_date, qty_requested, qty_approved, approved_qty_pct, and from the stock figures lines_short_of_stock,
    short_units and can_fulfil_from_stock (does the approver's stock cover every line: my partner's when I raised it, mine when it
    was raised to me). Use for "what is in indent X" or "can I fulfil indent X". Needs the indent id from list_my_indents."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id),
                      fields=DEALER_INDENT_DETAIL_FIELDS, enrich=add_dealer_detail_figures, record=True)


@dealer_tool(module="DLR004")
async def get_my_indent_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Only this status", *STATUSES) = None,
    product: Text("A product name, to also get its requested quantity and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the dealer's indents in a period (the date raised), both directions, read here because no route totals them:
    for `raised_by_me` and for `raised_to_me` separately, the indents (count, value, average value, requested quantity, approval
    and rejection rate, average days to decide), open ones (count, value, waiting on the other side, past expected date, the
    oldest), approved ones with no order yet, open indents by age (0-7, 7-15, 15-30, 30+ days), by status, by month, by
    counterparty (top 10: the partner I raised to, or who raised to me; with the most indents, value, open and rejected) and by
    product (top 15 by requested quantity, plus the product asked for). `waiting_on_me` counts what needs my action. Give
    compare_from and compare_to for an earlier period and the change in each direction. With no dates it covers every indent. Use
    for "which products do I indent most", "how old are my pending indents", "which sub-dealer raises the most" and "this month
    against last". If the note says scan.complete is false, only the newest indents were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    scan, failure = await scan_orders(config, "/indents/list-indents", args, fields=DEALER_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **summarise_dealer_indents(scan.rows, product)}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/indents/list-indents", {**args, "date_from": compare_from, "date_to": compare_to},
                                             fields=DEALER_SCAN_FIELDS)
        if failure:
            return failure
        before = summarise_dealer_indents(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **{k: compare(data[k], before[k]) for k in ("raised_by_me", "raised_to_me")}}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@dealer_tool(module="DLR004")
async def list_my_indent_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "UPDATE", "SUBMIT", "CANCEL", "ACCEPT", "APPROVE", "PARTIAL_APPROVE", "RESPOND", "REJECT") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail of events on the dealer's indents (raised by it and raised to it), newest first (25 unless you pass a
    limit): the action, who did it, their role and when. Each entry also has indent_number, reject_reason (for a rejection, read
    from the description), created_on and days_ago, and the note has page_totals (entries, indents touched, counts by action and
    person) for this page only. It cannot be filtered by indent, so to find one indent's entries narrow by date and action and
    match indent_number. Use for "who approved indent X" or "why was indent X rejected". For the indent itself use get_my_indent."""
    return await call(config, "/indents/audit-logs", dict(action=action, date_from=date_from, date_to=date_to, skip=skip,
                                                          limit=limit or DEFAULT_PAGE),
                      fields=INDENT_AUDIT_FIELDS, enrich=add_indent_audit_figures)


@dealer_tool(module="DLR004")
async def list_my_indent_approvers(config: RunnableConfig):
    """The partners (approvers) the dealer can raise indents to, with name, code, city, state, the approved credit limit, the credit
    left, and worked-out credit_used and credit_used_pct. Use for "who can I raise an indent to". It is the same list as
    list_my_partners."""
    return await call(config, "/indents/my-parents", fields=PARTNER_FIELDS, enrich=add_partner_figures)


@dealer_tool(module="DLR010")
async def get_my_indent_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    parent_id: Text("Only indents raised to this approver id (a partner id from list_my_partners)") = None,
    territory: Text("Territory name") = None,
    top_products_limit: Num("How many top products to list, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """The backend's indent analytics for the indents the dealer RAISED (not the ones raised to it), for a period (the last 30 days
    with no dates): summary (total, pending, approved, rejected, conversion rate, each against the period before), the indent-
    against-order trend, status share, top indented products and the aging of pending indents. Use for "which products do I
    indent most" or "how many of my indents became orders". For both directions, values, oldest indents or the counterparties use
    get_my_indent_totals; for counts use get_my_indent_summary."""
    return await call(config, "/indents/analytics", dict(date_from=date_from, date_to=date_to, parent_id=parent_id, territory=territory,
                                                         top_products_limit=top_products_limit), record=True)


@dealer_tool(module="DLR004")
async def list_my_partners(config: RunnableConfig):
    """The partners mapped to this dealer, with partner id, name, code, city, state, approved credit limit, available credit left and
    worked-out credit_used and credit_used_pct. Use for "how much credit do I have left" or "who are my partners". For products a
    partner offers use list_my_partner_products."""
    return await call(config, "/indents/my-partners", fields=PARTNER_FIELDS, enrich=add_partner_figures)


@dealer_tool(module="DLR004")
async def list_my_partner_products(
    config: RunnableConfig,
    partner_id: Required("Partner id as shown in list_my_partners"),
    search: Text("Part of a product name, SKU code or category") = None,
    in_stock_only: Flag("Only products the partner has stock of") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Products a partner has mapped and priced to this dealer, 25 unless you pass a limit (the backend sends them all at once, so
    the total is exact): product name, SKU, category, unit, pack size, price (dealer_price), MRP, margin_pct (what I earn selling at
    the MRP), minimum order quantity, GST, the partner's available quantity and in_stock. The note has page_totals. Use for "what
    can I order from my partner", "what is the price of X for me" or "which products does my partner have in stock". Needs the
    partner id from list_my_partners."""
    got = await call(config, "/indents/partner-products", dict(partner_id=partner_id), fields=PARTNER_PRODUCT_FIELDS,
                     enrich=add_partner_product_figures)
    body = json.loads(got[0])
    if not body.get("ok") or not isinstance(body.get("data"), list):
        return got
    rows = body["data"]
    needle = (search or "").strip().lower()
    if needle:
        rows = [r for r in rows if any(needle in str(r.get(k) or "").lower() for k in ("product_name", "sku_code", "category"))]
    if in_stock_only:
        rows = [r for r in rows if r.get("in_stock")]
    first = skip or 0
    body["data"] = rows[first:first + (limit or DEFAULT_PAGE)]
    body["note"]["rows_total"] = len(rows)
    return _result(body)
