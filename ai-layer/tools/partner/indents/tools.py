"""Indent management (PRT005): indent_service/router.py. Scoped by org in the backend.

Every tool keeps only the fields a question needs and adds worked-out ones (see indent_metrics.py). The fields left out, and
why, are listed in tasks/2026-12-01/partner-indent-stock-prt005/.

Not exposed: write routes (create/approve/reject/cancel/...); exports (binary downloads);
/indents/my-partners, /my-parents, /my-children, /parent-products, /partner-products,
/child-products (dealer/requester-only pickers that feed create-indent forms, not usable by a partner).
/indents/analytics is for dealers, sub-dealers and retailers only (it answers Forbidden for a partner), so
get_indent_analytics is built here from the indent list instead.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, _fail, call, package_result, partner_tool
from tools.partner.indents.metrics import (INDENT_AUDIT_FIELDS, INDENT_FLAG_FIELDS, INDENT_SCAN_FIELDS, PARTNER_INDENT_DETAIL_FIELDS,
                             PARTNER_INDENT_LIST_FIELDS, add_indent_audit_figures, add_indent_detail_figures, add_indent_flags,
                             add_indent_list_figures, add_indent_summary_figures, compare, summarise_indents)
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10.
DEFAULT_PAGE = 25

INDENT_STATUSES = ("Pending", "Modified", "Pending Dealer Response", "Partially Approved", "Approved", "Rejected", "Cancelled", "Completed")
# The scan reads the list fields without the worked-out ones.
_LIST_SCAN: list[Any] = [f for f in PARTNER_INDENT_LIST_FIELDS if f not in INDENT_FLAG_FIELDS]


@partner_tool(module="PRT005")
async def get_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns counts of dealer indents by status: total, pending, partially approved, pending dealer response, approved,
    rejected, modified, cancelled and completed, optionally for a date range (the date it was raised). Already worked out:
    awaiting_partner (pending + modified: the partner has to act), awaiting_dealer, open_indents, approved_total,
    approval_rate_pct and rejection_rate_pct (of decided indents), not_in_a_bucket and each status's share. Use for
    "how many indents are pending" or "what is my approval rate". To see the indents themselves use list_indents; for
    values, products and ageing use get_indent_analytics."""
    return await call(config, "/indents/indent-summary", dict(date_from=date_from, date_to=date_to),
                      enrich=add_indent_summary_figures, record=True)


@partner_tool(module="PRT005")
async def list_indents(
    config: RunnableConfig,
    search: Text("Indent id, dealer name, dealer code or territory") = None,
    status: Choice("Indent status", *INDENT_STATUSES) = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    dealer_id: Text("Only indents raised by this dealer id") = None,
    open_only: Flag("Only indents not yet decided (pending, modified or waiting for the dealer)") = None,
    awaiting_order: Flag("Only approved indents that have not become an order yet") = None,
    product: Text("Only indents with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists dealer indents, one page (newest first, 25 unless you pass a limit, at most 100, with the total), each with
    indent id, dealer, status, priority, dates, quantities, values, the order made from it, its lines, and worked-out
    figures: is_open, waiting_on (Partner or Dealer), days_open, days_since_update, days_to_decide, order_raised,
    awaiting_order, is_past_expected_date, qty_requested, qty_approved and approved_qty_pct. The note has page_totals
    (indents, value, open, approved without an order, by status and priority) for this page only. open_only,
    awaiting_order and product make the tool read every matching indent and filter here, so the total is exact. Use for
    "show pending indents", "largest indents this month" or "approved indents with no order". When more match than are
    shown, ask for a bigger limit or the next skip before listing "all" of them. For counts use get_indent_summary."""
    sort = "grand_total" if sort_by == "total_value" else sort_by        # the backend has no total_value column and falls back to created_at
    if open_only or awaiting_order or product:
        scan, failure = await scan_orders(config, "/indents/list-indents", dict(
                search=search, status=status, priority=priority, territory=territory, dealer_id=dealer_id, date_from=date_from,
                date_to=date_to, sort_by=sort, sort_dir=sort_dir), fields=_LIST_SCAN)
        if failure:
            return failure
        today, kept = om._today(), []
        needle = (product or "").strip().lower()
        for row in scan.rows:
            probe = dict(row)
            add_indent_flags(probe, today)
            if open_only and not probe["is_open"]:
                continue
            if awaiting_order and not probe["awaiting_order"]:
                continue
            if needle and not any(needle in str(i.get("product_name") or "").lower() for i in row.get("items") or [] if isinstance(i, dict)):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_INDENT_LIST_FIELDS, add_indent_list_figures, note=scan.note())
    return await call(config, "/indents/list-indents", dict(
            search=search, status=status, priority=priority, territory=territory, dealer_id=dealer_id,
            date_from=date_from, date_to=date_to, sort_by=sort, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_INDENT_LIST_FIELDS, enrich=add_indent_list_figures)


@partner_tool(module="PRT005")
async def get_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_indents")):
    """Returns the full detail of one indent: lines (requested and approved quantity, price, GST, and the stock available
    to approve it), dealer, credit position, ship-to, warehouse, status and dates. Already worked out: is_open, waiting_on,
    days_open, days_since_update, days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested,
    qty_approved, approved_qty_pct, and from the stock figures lines_short_of_stock, short_units and can_fulfil_from_stock
    (can the partner's stock cover every line). Use for "what is in indent X" or "can I fulfil indent X". Needs the indent
    id from list_indents."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id),
                      fields=PARTNER_INDENT_DETAIL_FIELDS, enrich=add_indent_detail_figures, record=True)


@partner_tool(module="PRT009")
async def get_indent_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    dealer_id: Text("Only indents raised by this dealer id") = None,
    territory: Text("Territory name") = None,
    status: Choice("Only this status", *INDENT_STATUSES) = None,
    product: Text("A product name, to also get its requested quantity and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Analytics over ALL the indents raised to the partner in a period (the date raised), worked out here because the
    backend's own indent analytics route refuses a partner: indents (count, value, average value, requested quantity,
    approval and rejection rate, average days to decide), open ones (count, value, waiting on partner or dealer, past
    expected date, the oldest), approved ones with no order yet, open indents by age (0-7, 7-15, 15-30, 30+ days), by status,
    by month, by dealer (top 10, plus the most indents, value, open and rejected) and by product (top 15 by requested
    quantity, plus the product asked for). Give compare_from and compare_to for an earlier period and the change. With no
    dates it covers every indent. Use for "which products are indented most", "how old are my pending indents", "which dealer
    raises the most indents" and "this month against last". If the note says scan.complete is false, only the newest
    indents were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, dealer_id=dealer_id, territory=territory, status=status)
    scan, failure = await scan_orders(config, "/indents/list-indents", args, fields=INDENT_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **summarise_indents(scan.rows, product)}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/indents/list-indents", {**args, "date_from": compare_from, "date_to": compare_to},
                                             fields=INDENT_SCAN_FIELDS)
        if failure:
            return failure
        before = summarise_indents(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare(data, before),
                           "earlier": {"indents": before["indents"], "open": before["open"]}}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@partner_tool(module="PRT005")
async def list_indent_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "UPDATE", "SUBMIT", "CANCEL", "ACCEPT", "APPROVE",
                   "PARTIAL_APPROVE", "RESPOND", "REJECT") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail of indent events across the partner's network, newest first (25 unless you pass a limit): the
    action, who did it, their role and when. Each entry also has indent_number, reject_reason (for a rejection, read from the
    description), created_on and days_ago, and the note has page_totals (entries, indents touched, counts by action and
    person) for this page only. It cannot be filtered by indent, so to find one indent's entries narrow by date and action
    and match indent_number. Use for "who approved indent X", "why was indent X rejected" or "what happened to indents this
    week". For the indent itself use get_indent."""
    return await call(config, "/indents/audit-logs", dict(
            action=action, date_from=date_from, date_to=date_to, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=INDENT_AUDIT_FIELDS, enrich=add_indent_audit_figures)
