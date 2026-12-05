"""Retailer indents (RET007): indent_service/router.py.

A retailer is a pure requester for indents: the backend lists only the indents it raised to its supplier (a dealer or
sub-dealer), and get-indent checks that it is the requester or the addressed approver. Every tool keeps only the fields a question
needs and adds worked-out ones (see retailer_indents_metrics.py, which builds on the partner and dealer helpers). The fields left
out, and why, are listed in tasks/2026-12-04/retailer-indents-ret007/.

Differences from the dealer tools, checked in the backend: one direction only; the supplier's stock is hidden from a retailer on
get-indent (so no stock check), but parent-products does send the supplier's available quantity; /my-parents repeats the retailer's
OWN credit on every supplier row.

Not exposed here: /indents/analytics (the reports module, RET005, has get_retailer_indent_analytics), the dealer_id filter and requester_type (ignored for a retailer), my-partners/my-children/child-products/all-parents
(other tiers or pickers), export (binary), and create/update/submit/cancel/accept/respond (writes).
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, _fail, _result, call, package_result,
                     retailer_tool)
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import INDENT_AUDIT_FIELDS, add_indent_audit_figures, compare
from tools.retailer.indents import metrics as im
from tools.retailer.dashboard.totals import scan_list, scan_note

ROLES = ("Retailer Admin", "Retailer")
DEFAULT_PAGE = 25            # the backend's own default is 10
LIST = "/indents/list-indents"


def _scan_note(scan: Any) -> dict[str, Any]:
    return scan_note(scan, "indents")


@retailer_tool(module="RET007", roles=ROLES)
async def get_retailer_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the retailer's own indents by status: total, pending, partially approved, pending dealer response, approved,
    rejected, modified, cancelled and completed, optionally for a date range (the date raised). Already worked out: awaiting_supplier
    (pending and modified), awaiting_me (pending dealer response: the supplier changed the quantities and the retailer has to
    accept or answer), open_indents, approved_total, decided, approval_rate_pct, rejection_rate_pct and the share of each status.
    Use for "how many of my indents are pending" or "how many indents wait for me". To see the indents use list_retailer_indents;
    for values, products and ageing use get_retailer_indent_totals."""
    return await call(config, "/indents/indent-summary", dict(date_from=date_from, date_to=date_to),
                      enrich=im.add_retailer_summary_figures, record=True)


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_indents(
    config: RunnableConfig,
    search: Text("Indent id or territory") = None,
    status: Choice("Indent status", *im.STATUSES) = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    territory: Text("Territory name") = None,
    parent_id: Text("Only indents raised to this supplier id, from list_retailer_indent_approvers") = None,
    supplier: Text("Only indents raised to a supplier whose name contains this") = None,
    open_only: Flag("Only indents not yet decided (pending, modified or waiting for my reply)") = None,
    waiting_on_me: Flag("Only indents that wait for me to accept or answer the supplier's changes") = None,
    awaiting_order: Flag("Only approved indents that have not become an order yet") = None,
    product: Text("Only indents with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The indents the retailer raised to its supplier, one page (newest first, 25 unless you pass a limit, at most 100, with the
    total). Each has indent id, supplier (name, code), status, priority, dates, quantities, values, the order made from it, its
    lines, and worked-out figures: is_open, waiting_on (Supplier or Me), waiting_on_me, days_open, days_since_update,
    days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved and approved_qty_pct (how much of
    the quantity asked the supplier agreed to). The note has page_totals for this page only. supplier, open_only, waiting_on_me,
    awaiting_order and product make the tool read every matching indent and filter here, so the total is exact. Use for "my pending
    indents", "which indents need my reply", "indents to supplier X" or "largest indents this month". When more match than are shown,
    ask for a bigger limit or the next skip before listing "all" of them. For counts use get_retailer_indent_summary; for one indent
    use get_retailer_indent."""
    sort = "grand_total" if sort_by == "total_value" else sort_by      # the backend has no total_value column and falls back to created_at
    args = dict(search=search, status=status, priority=priority, territory=territory, parent_id=parent_id,
                date_from=date_from, date_to=date_to, sort_by=sort, sort_dir=sort_dir)
    if open_only or waiting_on_me or awaiting_order or product or supplier:
        scan, failure = await scan_list(config, LIST, args, im.RETAILER_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        needle, who = (product or "").strip().lower(), (supplier or "").strip().lower()
        for row in (r for r in scan.rows if isinstance(r, dict)):
            probe = dict(row)
            im.add_retailer_flags(probe, today)
            if (open_only and not probe["is_open"]) or (waiting_on_me and not probe["waiting_on_me"]) \
                    or (awaiting_order and not probe["awaiting_order"]):
                continue
            if who and who not in str(row.get("parent_name") or "").lower():
                continue
            if needle and not any(needle in str(i.get("product_name") or "").lower() for i in row.get("items") or [] if isinstance(i, dict)):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              im.RETAILER_INDENT_LIST_FIELDS, im.add_retailer_list_figures, note=_scan_note(scan))
    return await call(config, LIST, {**args, "skip": skip, "limit": limit or DEFAULT_PAGE},
                      fields=im.RETAILER_INDENT_LIST_FIELDS, enrich=im.add_retailer_list_figures)


@retailer_tool(module="RET007", roles=ROLES)
async def get_retailer_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_retailer_indents")):
    """The full detail of one of the retailer's indents: lines (requested and approved quantity, price, GST), the retailer's own
    credit card (limit, outstanding, available), who it was raised to, ship-to, warehouse, status and dates. Already worked out:
    waiting_on, waiting_on_me, is_open, days_open, days_since_update, days_to_decide, order_raised, awaiting_order,
    is_past_expected_date, qty_requested, qty_approved and approved_qty_pct. The supplier's stock is not shown to a retailer, so
    "can the supplier fulfil it" cannot be answered here (list_retailer_parent_products has the supplier's available quantity).
    Use for "what is in indent X" or "why was it partly approved". Needs the indent id from list_retailer_indents."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id),
                      fields=im.RETAILER_INDENT_DETAIL_FIELDS, enrich=im.add_retailer_detail_figures, record=True)


@retailer_tool(module="RET007", roles=ROLES)
async def get_retailer_indent_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Only this status", *im.STATUSES) = None,
    product: Text("A product name, to also get its requested quantity and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the retailer's indents in a period (the date raised), read here because no route totals them: the indents
    (count, value, average value, requested quantity, approval and rejection rate, average days to decide), open ones (count,
    value, waiting on the supplier, waiting on me, past the expected date, the oldest), approved ones with no order yet, open
    indents by age (0-7, 7-15, 15-30, 30+ days), by status, by month, by supplier (top 10: most indents, value, open and rejected)
    and by product (top 15 by requested quantity, plus the product asked for). Give compare_from and compare_to for an earlier
    period and the change. With no dates it covers every indent. Use for "which products do I indent most", "how old are my pending
    indents", "which supplier do I order from most" and "this month against last". If the note says scan.complete is false, only the
    newest indents were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    scan, failure = await scan_list(config, LIST, args, im.RETAILER_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **im.summarise_retailer_indents(scan.rows, product)}
    note = _scan_note(scan)
    if compare_from:
        earlier, failure = await scan_list(config, LIST, {**args, "date_from": compare_from, "date_to": compare_to}, im.RETAILER_SCAN_FIELDS)
        if failure:
            return failure
        before = im.summarise_retailer_indents(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare(data, before)}
        note["earlier_scan"] = _scan_note(earlier)["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_indent_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "UPDATE", "SUBMIT", "CANCEL", "ACCEPT", "APPROVE", "PARTIAL_APPROVE", "RESPOND", "REJECT") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The audit trail of events on the retailer's own indents, newest first (25 unless you pass a limit): the action, who did it,
    their role and when. Each entry also has indent_number, reject_reason (for a rejection, read from the description), created_on and
    days_ago, and the note has page_totals for this page only. It cannot be filtered by indent, so to find one indent's entries narrow
    by date and action and match indent_number. Use for "who approved indent X" or "why was indent X rejected". For the indent itself
    use get_retailer_indent."""
    return await call(config, "/indents/audit-logs", dict(action=action, date_from=date_from, date_to=date_to, skip=skip,
                                                          limit=limit or DEFAULT_PAGE),
                      fields=INDENT_AUDIT_FIELDS, enrich=add_indent_audit_figures)


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_indent_approvers(config: RunnableConfig):
    """The suppliers (dealers and sub-dealers) the retailer is approved to raise indents to: id, type, name, dealer code, city and
    state. The retailer's OWN credit is on every row (my_credit_limit, my_credit_available, my_credit_used and my_credit_used_pct):
    it is one limit for the retailer, not a limit per supplier. Use for "who can I order from" or "how much credit do I have left".
    Its ids feed list_retailer_parent_products and the parent filter of list_retailer_indents."""
    return await call(config, "/indents/my-parents", fields=im.PARENT_FIELDS, enrich=im.add_parent_figures)


@retailer_tool(module="RET007", roles=ROLES)
async def list_retailer_parent_products(
    config: RunnableConfig,
    parent_id: Required("Id of the dealer or sub-dealer to order from, as shown in list_retailer_indent_approvers"),
    search: Text("Part of a product name, SKU code or category") = None,
    in_stock_only: Flag("Only products the supplier has stock of") = None,
    priced_only: Flag("Only products with a price for me (the ones I can indent)") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The products a dealer or sub-dealer has mapped to this retailer, 25 unless you pass a limit (the backend sends them all at
    once, so the total is exact): name, SKU, category, unit, pack size, the retailer's buying price (dealer_price), MRP, margin_pct
    (what the retailer earns selling at the MRP: (mrp - my price) / mrp), discount, minimum order quantity, GST, the supplier's
    available quantity, in_stock and priced (unpriced products are listed without a price and cannot be indented). The note has
    page_totals for the rows returned. Use for "what can I order from my dealer", "what is my price for X" or "which products
    does my supplier have in stock". Needs the supplier id from list_retailer_indent_approvers."""
    got = await call(config, "/indents/parent-products", dict(parent_id=parent_id), fields=im.PARENT_PRODUCT_FIELDS,
                     enrich=im.add_parent_product_figures)
    body = json.loads(got[0])
    if not body.get("ok") or not isinstance(body.get("data"), list):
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
