"""Farmer orders, invoices and returns: what the farmer bought from retailers.

Routes: order_service/router.py (/orders/order-summary, list-orders, get-order, tracking) and
invoice_router.py (/orders/invoices/...), returns_service/router.py (/returns/list-returns, get-return).
For org_type FARMER every one of these replaces org_id with the caller's own user_id (the order's
dealer_id is the farmer's user_id) and get/tracking re-check ownership, so a farmer sees only their own.
Every row is a purchase from a retailer, so there is no bought/sold direction. The worked-out figures are in
farmer_orders_metrics.py (built on the partner helpers) and the totals in farmer_orders_totals.py.

The backend never names the seller for a farmer in the lists, so the order tools look the retailer's name up from one
order per retailer (retailer_name, at most 10 lookups). The `dealer_id` filter is offered as `retailer_id`: for a
FARMER the backend reads it as the seller (partner_id), and it only narrows the farmer's own orders. sort_by is not offered.

Not exposed: checkout/cancel/reorder/return-create (writes), exports and PDF downloads, order audit-logs
(network-wide), order analytics, cancellation reasons (create-form picker), return pickers
(/returns/warehouses, /returns/products, /returns/orders) and influencer-only /orders/influencer/...
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, _fail, _result, call,
                     farmer_tool, package_result)
from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders as _scan_orders
from tools.partner.orders.totals import compare as compare_orders
from tools.partner.orders.totals import complete_summary
from tools.partner.returns.tools import _name_the_orders, _through
from tools.farmer.orders import metrics as fm
from tools.farmer.orders import totals as ft

ROLES = ("Farmer",)

DEFAULT_PAGE = 25
MAX_NAMED = 10
_PERIOD = "Start of an earlier period to compare with, YYYY-MM-DD"


async def scan_orders(config: RunnableConfig, path: str, args: dict[str, Any], fields: list[Any] | None = None):
    """The partner scan, but an answer in an unexpected shape (no list of rows) becomes a failure for the model, not an error."""
    try:
        scan, failure = await _scan_orders(config, path, args, fields=fields)
    except (TypeError, KeyError, ValueError, AttributeError):
        return None, _fail("The backend returned an answer this tool could not read.", {})
    if scan is not None:
        scan.rows = [r for r in scan.rows if isinstance(r, dict)]
    return scan, failure


def _compare_pair(compare_from: str | None, compare_to: str | None):
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    return None


async def _retailer_names(config: RunnableConfig, order_of: dict[str, str]) -> dict[str, str | None]:
    """retailer_id -> name, from one order per retailer (the list routes do not name the seller for a farmer, get-order does
    in dealer_info). At most MAX_NAMED lookups; a failed one leaves the name empty."""
    wanted = list(order_of.items())[:MAX_NAMED]
    results = await asyncio.gather(*(call(config, "/orders/get-order/{order_id}", dict(order_id=oid),
                                          fields=[("dealer_info", ["name"])], record=True) for _rid, oid in wanted))
    names: dict[str, str | None] = {}
    for (rid, _oid), result in zip(wanted, results):
        body = json.loads(result[0])
        data = body.get("data") if body.get("ok") else None
        info = data.get("dealer_info") if isinstance(data, dict) else None
        names[rid] = info.get("name") if isinstance(info, dict) else None
    return names


async def _name_rows(config: RunnableConfig, result):
    """Add retailer_name to each order of a list result."""
    body = json.loads(result[0])
    if not body.get("ok") or not isinstance(body.get("data"), list):
        return result
    rows = [r for r in body["data"] if isinstance(r, dict)]
    order_of: dict[str, str] = {}
    for r in rows:
        if r.get("retailer_id") and r.get("order_id"):
            order_of.setdefault(str(r["retailer_id"]), str(r["order_id"]))
    names = await _retailer_names(config, order_of)
    for r in rows:
        r["retailer_name"] = names.get(str(r.get("retailer_id")))
    if len(order_of) > MAX_NAMED:
        body["note"]["retailer_names"] = f"only {MAX_NAMED} of {len(order_of)} retailers were named"
    return _result(body)


def _has_product(row: dict[str, Any], product: str | None) -> bool:
    needle = (product or "").strip().lower()
    return not needle or any(needle in str(i.get("product_name") or "").lower() for i in row.get("items") or [] if isinstance(i, dict))


# ---- orders ----------------------------------------------------------------------------------------
@farmer_tool(roles=ROLES)
async def get_my_farmer_order_summary(config: RunnableConfig):
    """Counts of ALL the farmer's own orders by status: total, sales order created, invoice, collected, order closed and
    total value. Already worked out: pending_approval, completed, completion_rate_pct and each status's share. It also
    reads the statuses the backend summary leaves out, so approved, ready_for_pickup (orders waiting for the farmer to
    collect) and cancelled are exact, with open_orders, cancel_rate_pct, cancelled_value and sales_value (the total value
    without cancelled orders). It has no date filter: for spend in a period use get_my_farmer_order_totals. Use for "how
    many orders are ready for pickup" or "how many orders have I placed". For the orders themselves use
    list_my_farmer_orders."""
    first = await call(config, "/orders/order-summary", enrich=fm.add_farmer_summary_figures)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    approved, ready, (cancelled, _failed) = await asyncio.gather(
        call(config, "/orders/list-orders", dict(status="APPROVED", limit=1)),
        call(config, "/orders/list-orders", dict(status=fm.READY, limit=1)),
        scan_orders(config, "/orders/list-orders", dict(status="CANCELLED"), fields=["order_id", "net_amount", "order_status"]),
    )
    counts = [json.loads(x[0]) for x in (approved, ready)]
    if cancelled is None or not all(c.get("ok") and "rows_total" in c.get("note", {}) for c in counts):
        body["note"]["split"] = "approved, ready for pickup and cancelled could not be read, so they are not split here"
        return _result(body)
    complete_summary(body["data"], counts[0]["note"]["rows_total"], counts[1]["note"]["rows_total"], cancelled.rows, cancelled.total)
    body["note"].update(cancelled.note())
    return _result(body)


@farmer_tool(roles=ROLES)
async def get_my_farmer_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only orders in this status, or 'processing' for every open order, or 'completed'") = None,
    retailer_id: Text("Only orders from this retailer (the retailer_id of an order row)") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text(_PERIOD) = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the farmer's own orders in a period (the day each was placed), not one page: how much the farmer
    spent (sales.net_amount, cancelled orders left out and reported apart), number of orders, average order value, the
    discount, coupon and reward-point savings, tax, by status, month, payment terms, retailer (top 10, with name) and
    product (top 15 by quantity), plus awaiting_pickup (orders ready to collect, with the days the oldest has waited).
    Give compare_from and compare_to for an earlier period. Use for "how much did I spend this month", "how much did I
    save with coupons", "which retailer do I buy from most", "how many kg of Urea did I buy". If note.scan.complete is
    false the figures are partial."""
    if failure := _compare_pair(compare_from, compare_to):
        return failure
    args = dict(date_from=date_from, date_to=date_to, status=status, dealer_id=retailer_id)
    scan, failure = await scan_orders(config, "/orders/list-orders", args, fields=fm.FARMER_ORDER_SCAN_FIELDS)
    if failure:
        return failure
    summary = ft.summarise_farmer_orders(scan.rows, product)
    top = summary["by_retailer"]["top_by_spend"]
    names = await _retailer_names(config, {g["retailer_id"]: g["_order_id"] for g in top if g["_order_id"]})
    for g in top:
        g["retailer_name"] = names.get(g["retailer_id"])
        g.pop("_order_id", None)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, status=status,
                                                            retailer_id=retailer_id).items() if v}, **summary}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/orders/list-orders", {**args, "date_from": compare_from, "date_to": compare_to},
                                             fields=fm.FARMER_ORDER_SCAN_FIELDS)
        if failure:
            return failure
        before = ft.summarise_farmer_orders(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **compare_orders(summary, before), "earlier_spend": before["sales"]["net_amount"]}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@farmer_tool(roles=ROLES)
async def list_my_farmer_orders(
    config: RunnableConfig,
    search: Text("Order number") = None,
    status: Text("Order status: Sales Order Created, APPROVED, Invoice, Ready for Pickup, Collected, Order Closed or CANCELLED. "
                 "Or 'processing' for every open order, or 'completed' for finished ones") = None,
    retailer_id: Text("Only orders from this retailer (the retailer_id of an order row)") = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the farmer's own orders, one page (at most 100 rows, with the total), newest first: order number, date,
    status and status_label, the retailer (retailer_name), lines with quantity and price, amounts with the discount,
    coupon (coupon_discount, coupon_code) and reward points (points_discount), tax and net amount, the invoice number.
    Already worked out: is_open, is_ready_for_pickup, days_waiting_for_pickup, is_collected, is_overdue, days_open,
    and page_totals in the note (orders, open, ready for pickup, net amount, savings, per status) for this page only.
    product makes the tool read every matching order and filter here, so the total is exact. It returns 25 orders
    unless you pass a limit (at most 100): when the total is more than the rows returned, ask for a bigger limit or the
    next skip, or say how many are not shown. Use for "what did I order", "which orders are ready for pickup" (status
    Ready for Pickup) or "orders from last month". For counts use get_my_farmer_order_summary; for spend use
    get_my_farmer_order_totals."""
    args = dict(search=search, status=status, dealer_id=retailer_id, date_from=date_from, date_to=date_to, sort_dir=sort_dir)
    if product:
        scan, failure = await scan_orders(config, "/orders/list-orders", args, fields=fm.FARMER_ORDER_SCAN_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if _has_product(r, product)]
        first = skip or 0
        result = package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                                fm.FARMER_ORDER_LIST_FIELDS, fm.add_farmer_order_figures, note=scan.note())
    else:
        result = await call(config, "/orders/list-orders", dict(**args, skip=skip, limit=limit or DEFAULT_PAGE),
                            fields=fm.FARMER_ORDER_LIST_FIELDS, enrich=fm.add_farmer_order_figures)
    return await _name_rows(config, result)


@farmer_tool(roles=ROLES)
async def get_my_farmer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """Everything about one of the farmer's own orders: lines with quantity, price, discount and GST, the product,
    coupon (coupon_discount, coupon_code) and reward-point (points_discount) savings, GST, net amount, retailer_name,
    pickup_warehouse, status and status_label, delivery details and the invoice if one was issued. Already worked out:
    is_open, is_ready_for_pickup, days_waiting_for_pickup, is_collected, quantity totals, delivered_on_time,
    delivery_delay_days, days_to_deliver and discount_pct. Use when the farmer names an order or after
    list_my_farmer_orders. Needs the order id (the order_id field from list_my_farmer_orders, not the order number). For
    the step-by-step progress use track_my_farmer_order."""
    return await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id),
                      fields=fm.FARMER_ORDER_DETAIL_FIELDS, enrich=fm.add_farmer_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def track_my_farmer_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """The progress of one of the farmer's own orders: the status history (each status, when reached, days_in_status),
    the retailer_name, and worked out: current_label, steps_completed, current_status_since, days_in_current_status,
    days_since_placed, approved_on and days_to_approve, ready_for_pickup_on, days_waiting_for_pickup (ready and not yet
    collected), collected_on and days_to_collect, is_cancelled with cancel_reason, and is_terminal (the order is
    finished). Use for "where is my order", "has it been approved", "when was it ready for pickup" or "why was it
    cancelled". Needs the order id (the order_id field from list_my_farmer_orders, not the order number). For prices and
    items use get_my_farmer_order."""
    return await call(config, "/orders/tracking/{order_id}", dict(order_id=order_id),
                      fields=fm.FARMER_ORDER_TRACKING_FIELDS, enrich=fm.add_farmer_tracking_figures, record=True)


# ---- invoices --------------------------------------------------------------------------------------
@farmer_tool(roles=ROLES)
async def get_my_farmer_invoice_summary(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Counts of the farmer's own invoices by status: total, issued, paid, partially paid and overdue, plus the cash paid.
    Already worked out: unpaid (issued + partially paid + overdue), paid_pct, overdue_pct and each status's share.
    The backend flags an invoice overdue once a day, so one just past its due date can still count as issued. For the
    amounts owed use get_my_farmer_invoice_totals. To see the invoices use list_my_farmer_invoices."""
    return await call(config, "/orders/invoices/summary", dict(date_from=date_from, date_to=date_to),
                      enrich=fm.add_farmer_invoice_summary_figures, record=True)


@farmer_tool(roles=ROLES)
async def list_my_farmer_invoices(
    config: RunnableConfig,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    unpaid_only: Flag("Only invoices with a balance still to pay") = None,
    past_due_only: Flag("Only unpaid invoices past their due date (by the date, not the backend's overdue flag)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the invoices issued to the farmer for their orders, one page (newest first, 25 unless you pass a limit, at
    most 100, with the total): invoice number, order number, dates, amounts (total, paid, credited, balance), status and
    worked-out figures: is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count,
    last_payment_on, payment_modes and days_to_pay. The note has page_totals (invoices, total, outstanding, past due, by
    status) for this page only. unpaid_only and past_due_only make the tool read every matching invoice and filter here,
    so the total is exact. Use for "my unpaid invoices" or "what do I owe". When more match than are shown, ask for a
    bigger limit or the next skip before listing "all" of them. For counts use get_my_farmer_invoice_summary; for sums
    use get_my_farmer_invoice_totals."""
    args = dict(status=status, search=search, date_from=date_from, date_to=date_to, sort_dir=sort_dir)
    if unpaid_only or past_due_only:
        scan, failure = await scan_orders(config, "/orders/invoices/list", args, fields=fm.FARMER_INVOICE_LIST_SCAN)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            pm.add_invoice_flags(probe, today)
            if (not unpaid_only or probe["is_unpaid"]) and (not past_due_only or probe["is_past_due"]):
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              fm.FARMER_INVOICE_LIST_FIELDS, pm.add_invoice_list_figures, note=scan.note())
    return await call(config, "/orders/invoices/list", dict(**args, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=fm.FARMER_INVOICE_LIST_FIELDS, enrich=pm.add_invoice_list_figures)


@farmer_tool(roles=ROLES)
async def get_my_farmer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_farmer_invoices")):
    """One of the farmer's own invoices in full: lines (billed quantity, rate, GST), amounts, the payments made, the credit
    notes applied, and worked out: is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct,
    payment_count, last_payment_on, payment_modes, days_to_pay, and from the lines qty_ordered, qty_billed,
    has_short_billing and line_count. Use for "show invoice X in full" or "how much of it is paid". Needs the invoice id
    from list_my_farmer_invoices. For the invoice of an order use get_my_farmer_invoice_by_order."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id),
                      fields=fm.FARMER_INVOICE_DETAIL_FIELDS, enrich=pm.add_invoice_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_farmer_orders")):
    """The invoice raised against one of the farmer's orders: number, dates, amounts, lines, payments and the same
    worked-out figures as get_my_farmer_invoice (is_unpaid, is_past_due, days_overdue, paid_pct and so on). Use for
    "which invoice belongs to order X" or "has order X been paid". Needs the order id (the order_id, not the order
    number). To browse invoices use list_my_farmer_invoices."""
    return await call(config, "/orders/invoices/by-order/{order_id}", dict(order_id=order_id),
                      fields=fm.FARMER_INVOICE_BY_ORDER_FIELDS, enrich=pm.add_invoice_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_invoice_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    compare_from: Text(_PERIOD) = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the farmer's own invoices in a period (invoice dates), not one page: invoiced, average invoice value,
    tax, discount, paid in cash, settled by credit notes and collection rate; unpaid count and outstanding (what the
    farmer still owes); past due (count, amount, oldest days overdue, how many the backend has not flagged overdue yet);
    outstanding by age from the due date; by status, by month, by payment mode and average days to pay. Give compare_from
    and compare_to for an earlier period and the change. With no dates it covers every invoice. Use for "how much do I
    owe", "how much is overdue" or "how much was invoiced this year". If the note says scan.complete is false, only the
    newest invoices were read and the figures are partial."""
    if failure := _compare_pair(compare_from, compare_to):
        return failure
    args = dict(date_from=date_from, date_to=date_to, status=status)
    scan, failure = await scan_orders(config, "/orders/invoices/list", args, fields=fm.FARMER_INVOICE_SCAN_FIELDS)
    if failure:
        return failure
    summary = ft.summarise_farmer_invoices(scan.rows)
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **summary}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/orders/invoices/list", {**args, "date_from": compare_from, "date_to": compare_to},
                                             fields=fm.FARMER_INVOICE_SCAN_FIELDS)
        if failure:
            return failure
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **ft.compare_invoices(summary, ft.summarise_farmer_invoices(earlier.rows))}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


# ---- returns ---------------------------------------------------------------------------------------
@farmer_tool(roles=ROLES)
async def list_my_farmer_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    return_reason: Choice("Reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    return_mode: Choice("What was asked for", "CREDIT_NOTE", "REPLACEMENT", "REFUND") = None,
    product: Text("Only returns with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the product returns the farmer has raised to a retailer, one page (newest first, 25 unless you pass a limit, at
    most 100, with the total): return number, retailer_name, reason, mode, status, amounts, lines, who approved it and when,
    and worked-out figures: is_open, is_waiting_for_decision (the retailer has not decided yet), days_waiting, decision,
    decided_on, days_to_decision, item_count and has_evidence. The note has page_totals (with by_status and by_reason) for
    this page only. return_mode and product make the tool read every matching return and filter here, so the total is
    exact. Dates are the day the return was raised (date_to is included). Use for "my returns", "was my return approved"
    or "damaged returns". For counts and totals use get_my_farmer_return_totals; for one return use get_my_farmer_return."""
    base = dict(search=search, status=status, return_reason=return_reason, date_from=date_from, date_to=_through(date_to))
    if return_mode or product:
        scan, failure = await scan_orders(config, "/returns/list-returns", base, fields=fm.FARMER_RETURN_LIST_SCAN)
        if failure:
            return failure
        kept = [r for r in scan.rows
                if (not return_mode or str(r.get("return_mode")) == return_mode) and _has_product(r, product)]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              fm.FARMER_RETURN_LIST_FIELDS, fm.add_farmer_return_list_figures, note=scan.note())
    return await call(config, "/returns/list-returns", dict(**base, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=fm.FARMER_RETURN_LIST_FIELDS, enrich=fm.add_farmer_return_list_figures)


@farmer_tool(roles=ROLES)
async def get_my_farmer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_my_farmer_returns")):
    """One of the farmer's own returns in full: lines (product, batch, expiry, quantity, price, damage), reason, mode, status,
    the retailer, the status history, evidence files and the credit note if one was issued, and worked-out figures:
    is_open, is_waiting_for_decision, days_waiting, decision, decided_on, days_to_decision, submitted_on,
    days_in_current_status, highest_damage_severity, damage_types, batch_count and has_credit_note. Use for "what is in
    return X" or "why was it rejected". Needs the return id from list_my_farmer_returns."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id),
                      fields=fm.FARMER_RETURN_DETAIL_FIELDS, enrich=fm.add_farmer_return_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_return_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    product: Text("A product name, to also get its units and value wherever it ranks") = None,
    compare_from: Text(_PERIOD) = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the farmer's own returns in a period (the day each was raised; date_to is included), not one page.
    Only returns that went through (submitted, approved, completed) are counted; drafts, rejected and cancelled ones are
    reported apart. Gives returns (count, units, value, average), waiting_for_decision (count, value, oldest days: what the
    retailer has not decided yet), decisions (approved, rejected, approval rate, average days to decide), by status,
    reason, mode, month, damage severity, retailer, product (top 15 by units, plus the one asked for), category and
    order. Give compare_from and compare_to for an earlier period. Use for "how many returns have I raised", "how much
    value did I return", "how many were approved". If note.scan.complete is false the figures are partial."""
    if failure := _compare_pair(compare_from, compare_to):
        return failure
    base = dict(status=status, return_reason=return_reason)

    async def read(start, end):
        return await scan_orders(config, "/returns/list-returns", {**base, "date_from": start, "date_to": _through(end)},
                                 fields=fm.FARMER_RETURN_SCAN_FIELDS)

    scan, failure = await read(date_from, date_to)
    if failure:
        return failure
    summary = ft.summarise_farmer_returns(scan.rows, product)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(date_from=date_from, date_to=date_to, return_reason=return_reason,
                                                            status=status).items() if v}, **summary}
    note = scan.note()
    await _name_the_orders(config, data["by_order"], whole_book=False)
    if compare_from:
        earlier, failure = await read(compare_from, compare_to)
        if failure:
            return failure
        before = ft.summarise_farmer_returns(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **ft.compare_returns(summary, before)}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)
