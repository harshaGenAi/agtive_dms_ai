"""FPO orders, invoices and indents: order_service/router.py, invoice_router.py, indent_service/router.py.

For an FPO caller these routes switch the scope to the login's own user_id (order._org, invoice._org, indent._org): an FPO sees only
the orders, invoices and indents it placed or was billed for, role "Fpo". An FPO is always the BUYER: it raises indents from its cart to
a Partner (a verified FPO) or a Dealer (an unverified one), the supplier approves them, an order is made at approval, the goods are
dispatched to the FPO, the supplier invoices it and the FPO pays. Nothing is sold by an FPO, so there is no second direction (see
fpo_orders_metrics.py for the checks). Every row carries a worked-out `direction` and the SUPPLIER (supplier_name, supplier_code,
supplier_type): the order and invoice routes do not name it for an FPO, so it is looked up from the order's indent
(fpo_orders_scan.py). The fields left out, and why, are in tasks/2026-12-04/fpo-orders-fpoorders/.

Not exposed: reorder, cancel, the approver steps, the fpo-checkout routes and every write; export routes (files); order analytics
(the totals tool answers the same from the orders) and invoice analytics (empty for an FPO: it is scoped to what the caller issued);
the financial audit log (financial_audit has no FPO scope); order audit-logs (network-wide); retailer-parent-orders, my-products and the
manual-order pickers (seller tools); the dealer_id, territory and requester_type filters (the FPO itself, or never set); invoice
by-order (the order row carries invoice_id and list_my_fpo_invoices takes the number); indent analytics (Dealer, Sub-Dealer and
Retailer only), my-partners, my-parents and parent-products (pickers for other tiers).
Privacy: no phone, email, GST number, address, delivery PIN (dealer_otp), nor the supplier's stock or contact card.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call, fpo_tool,
                     package_result)
from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.indents.metrics import INDENT_AUDIT_FIELDS, add_indent_audit_figures, compare as compare_indents
from tools.partner.orders.totals import complete_summary
from tools.fpo.orders import metrics as fm
from tools.fpo.orders import scan as fs
from tools.fpo.orders import totals as ft

ROLES = ("Fpo", "FPO")
DEFAULT_PAGE = 25            # the backend's own default is 10
_ORDERS, _HISTORY, _INVOICES, _INDENTS = "/orders/list-orders", "/orders/order-history", "/orders/invoices/list", "/indents/list-indents"
_NO_NAMES = {"supplier_names": "the supplier names could not be read, so they are left empty"}


# ---- small helpers ----------------------------------------------------------------------------------

def _has_text(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


def _has_product(row: dict[str, Any], product: str | None) -> bool:
    needle = (product or "").strip().lower()
    return not needle or any(needle in str(i.get("product_name") or "").lower()
                             for i in row.get("items") or [] if isinstance(i, dict))


def _page(rows: list, skip, limit) -> list:
    first = skip or 0
    return rows[first:first + (limit or DEFAULT_PAGE)]


def _parse(result: tuple[str, dict[str, Any]]):
    """(body, None) for an ok reply, or (None, result) to hand back as the failure."""
    try:
        body = json.loads(result[0])
    except (ValueError, TypeError):
        return None, result
    return (body, None) if isinstance(body, dict) and body.get("ok") else (None, result)


def _rows_total(body: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    data = body.get("data")
    rows = [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []
    note = body.get("note") if isinstance(body.get("note"), dict) else {}
    try:
        total = int(note.get("rows_total") if note.get("rows_total") is not None else len(rows))
    except (TypeError, ValueError):
        total = len(rows)
    return rows, total


async def _page_of(config, path: str, args: dict[str, Any], fields: list[Any], skip, limit):
    """One backend page as (rows, total, source, None), or (None, 0, {}, failure)."""
    body, failure = _parse(await call(config, path, {**args, "skip": skip, "limit": limit or DEFAULT_PAGE}, fields=fields))
    if failure:
        return None, 0, {}, failure
    rows, total = _rows_total(body)
    return rows, total, body.get("source") or {}, None


async def _name_orders(config, rows: list[dict[str, Any]]) -> dict[str, Any]:
    return await fs.name_orders(config, rows)


async def _name_invoices(config, rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [r for r in rows if isinstance(r, dict)]
    suppliers, note = await fs.order_suppliers(config)
    for r in rows:
        fs.put_supplier(r, suppliers.get(str(r.get("order_number"))))
    return note


# ---- orders -----------------------------------------------------------------------------------------

@fpo_tool(roles=ROLES)
async def get_my_fpo_order_summary(config: RunnableConfig):
    """Counts of the orders the signed-in FPO placed with its supplier (a Partner or Dealer) by status: total, sales order (waiting for
    the supplier to approve), invoice, dispatch, in transit, delivered, order closed, total value, with pending_approval, in_fulfilment,
    completed, completion_rate_pct and each status's share. It also reads the statuses the backend summary leaves out, so approved and
    cancelled are exact, with open_orders, cancel_rate_pct, cancelled_value and sales_value. An FPO's goods are shipped to it, so
    collected is always 0. No date filter: for periods use get_my_fpo_order_totals. Use for "how many orders are in transit" or "how many
    orders wait for approval". For the order rows use list_my_fpo_orders."""
    first = await call(config, "/orders/order-summary", enrich=fm.add_order_summary_figures)
    body, failure = _parse(first)
    if failure or not isinstance(body.get("data"), dict):
        return first
    approved, cancelled = await asyncio.gather(
        call(config, _ORDERS, dict(status="APPROVED", limit=1), fields=["order_id"]),
        fs.scan(config, _ORDERS, dict(status="CANCELLED"), fields=fm.FPO_ORDER_SCAN_FIELDS))
    note = body.setdefault("note", {})
    counted, miss = _parse(approved)
    scan, scan_failure = cancelled
    if miss or scan is None or scan_failure:
        note["split"] = "approved and cancelled could not be read, so they are not split here"
    else:
        complete_summary(body["data"], (counted.get("note") or {}).get("rows_total") or 0, 0, scan.rows, scan.total)
        note.update(fs.scan_note(scan, "orders"))
    return _result(body)


@fpo_tool(roles=ROLES)
async def list_my_fpo_orders(
    config: RunnableConfig,
    search: Text("Order number or indent id") = None,
    status: Text("Order status: Sales Order Created, APPROVED, Invoice, Dispatched, In Transit, Delivered, Order Closed or CANCELLED. "
                 "Or 'processing' for every open order, or 'completed'") = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    supplier: Text("Part of the supplier's name") = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    on_the_way_only: Flag("Only orders dispatched or in transit (goods on the way to the FPO)") = None,
    overdue_only: Flag("Only open orders past their expected delivery date") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at or net_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The orders the signed-in FPO placed with its supplier (purchases), one page (at most 100 rows, with the total), newest first: order
    number, the indent it came from, supplier (supplier_name, supplier_code, supplier_type: Partner or Dealer), status and status_label,
    dates, amounts, invoice number and lines with sales quantity and dispatched and delivered quantities. Already worked out: direction
    (always bought: an FPO sells nothing), goods_on_the_way, is_received, is_waiting_for_supplier, is_open, is_overdue, days_late,
    days_open, days_since_update, and page_totals in the note (orders, open, overdue, on the way, net_amount, by status and by supplier)
    for this page only. supplier, product, on_the_way_only and overdue_only make the tool read every matching order and filter
    here, so the total is exact. It returns 25 orders unless you pass a limit: when the total is more than the rows returned, ask for a
    bigger limit or the next skip, or say how many are not shown. Use for "my orders this month" or "which orders are on the way". For
    counts use get_my_fpo_order_summary; for sums use get_my_fpo_order_totals; for completed orders only list_my_fpo_order_history."""
    args = dict(search=search, status=status, priority=priority, date_from=date_from, date_to=date_to, sort_by=sort_by, sort_dir=sort_dir)
    if supplier or product or on_the_way_only or overdue_only:
        found, failure = await fs.scan(config, _ORDERS, args, fm.FPO_ORDER_SCAN_FIELDS)
        if failure:
            return failure
        names = await _name_orders(config, found.rows)
        today, kept = om._today(), []
        for row in found.rows:
            probe = dict(row)
            om._add_status_flags(probe, today)
            if not _has_text(row, supplier, "supplier_name", "supplier_code") or not _has_product(row, product):
                continue
            if on_the_way_only and str(row.get("order_status")) not in fm.ON_THE_WAY:
                continue
            if overdue_only and not probe["is_overdue"]:
                continue
            kept.append(row)
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, found.source, fm.FPO_ORDER_LIST_FIELDS,
                              fm.add_order_list_figures, note={**fs.scan_note(found, "orders"), **names})
    rows, total, source, failure = await _page_of(config, _ORDERS, args, fm.FPO_ORDER_SCAN_FIELDS, skip, limit)
    if failure:
        return failure
    names = await _name_orders(config, rows)
    return package_result({"data": rows, "total": total}, source, fm.FPO_ORDER_LIST_FIELDS, fm.add_order_list_figures, note=names)


@fpo_tool(roles=ROLES)
async def list_my_fpo_order_history(
    config: RunnableConfig,
    search: Text("Order number or indent id") = None,
    supplier: Text("Part of the supplier's name") = None,
    product: Text("Only orders with a line for this product (part of the name)") = None,
    received_short_only: Flag("Only orders where less arrived than was ordered") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The FPO's completed orders (delivered or closed), one page (25 unless you pass a limit, at most 100, with the total), newest first:
    order number, supplier (supplier_name, supplier_code, supplier_type), status, amounts, lines, and worked-out delivery figures:
    delivered_on, delivered_on_time, delivery_delay_days, days_to_deliver, qty_ordered, qty_delivered, qty_shortage, delivered_pct and
    has_shortage. The note has page_totals (orders, net amount, on time, late, average days to deliver, orders with shortage, by supplier)
    for this page only. date_from and date_to filter the day the order was PLACED. supplier, product, received_short_only make the tool
    read every matching order and filter here, so the total is exact. Use for "my past orders", "which deliveries came short" or "how
    long does supplier X take". For orders still in progress use list_my_fpo_orders."""
    args = dict(search=search, date_from=date_from, date_to=date_to, sort_dir=sort_dir)
    if supplier or product or received_short_only:
        found, failure = await fs.scan(config, _HISTORY, args, fm.FPO_ORDER_HISTORY_READ_FIELDS)
        if failure:
            return failure
        names = await _name_orders(config, found.rows)
        kept = []
        for row in found.rows:
            items = [i for i in row.get("items") or [] if isinstance(i, dict)]
            short = sum(om._money(i.get("shortage_qty")) for i in items) > 0 or bool(row.get("isShortDispatched"))
            if (_has_text(row, supplier, "supplier_name", "supplier_code") and _has_product(row, product)
                    and (not received_short_only or short)):
                kept.append(row)
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, found.source, fm.FPO_ORDER_HISTORY_FIELDS,
                              fm.add_order_history_figures, note={**fs.scan_note(found, "orders"), **names})
    rows, total, source, failure = await _page_of(config, _HISTORY, args, fm.FPO_ORDER_HISTORY_READ_FIELDS, skip, limit)
    if failure:
        return failure
    names = await _name_orders(config, rows)
    return package_result({"data": rows, "total": total}, source, fm.FPO_ORDER_HISTORY_FIELDS, fm.add_order_history_figures, note=names)


@fpo_tool(roles=ROLES)
async def get_my_fpo_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_fpo_orders")):
    """Full detail of one of the FPO's own orders: lines (sales quantity and unit, ordered, dispatched, delivered and short quantities,
    rate, GST), status, amounts, the supplier (supplier_name, supplier_code, supplier_type), the indent it came from, the invoice, the
    dispatch details (transport partner, vehicle, LR number, warehouse the goods left from) and the delivery details. Already worked
    out: direction (always bought), status_label, goods_on_the_way, is_received, is_open, is_overdue, days_late, days_open, quantity
    totals and percentages, has_shortage, delivered_on_time, delivery_delay_days, days_to_deliver and discount_pct. Phones, addresses,
    GST numbers and the delivery PIN are never shown. Use for "what is in order X" or "did order X arrive in full". Needs the order id
    from list_my_fpo_orders. For delivery progress use get_my_fpo_order_tracking; for its invoice use list_my_fpo_invoices."""
    body, failure = _parse(await call(config, "/orders/get-order/{order_id}", dict(order_id=order_id),
                                      fields=fm.FPO_ORDER_DETAIL_READ_FIELDS, record=True))
    if failure:
        return failure
    record = body.get("data") if isinstance(body.get("data"), dict) else {}
    names = await fs.name_orders(config, [record]) if record else {}
    return package_result({"data": record}, body.get("source") or {}, fm.FPO_ORDER_DETAIL_FIELDS, fm.add_order_detail_figures,
                          record=True, note=names)


@fpo_tool(roles=ROLES)
async def get_my_fpo_order_tracking(config: RunnableConfig, order_id: Required("Order id as shown in list_my_fpo_orders")):
    """Tracking of one of the FPO's own orders: the status history (each status, when reached, note, days_in_status) and worked-out
    figures: direction, status_label, current_label, steps_completed, current_status_since, days_in_current_status, days_since_placed,
    days_to_finish, is_cancelled, cancel_reason, the supplier (supplier_name, supplier_code, supplier_type), goods_on_the_way, and the
    shipping steps dispatched_on, in_transit_on, delivered_on, days_to_dispatch and days_in_transit. Use for "where is my order", "how
    long has it been in this status", "when was it dispatched" and "why was it cancelled". Who did each step is not shown. Needs the order
    id from list_my_fpo_orders. For items and amounts use get_my_fpo_order."""
    tracked, detail = await asyncio.gather(
        call(config, "/orders/tracking/{order_id}", dict(order_id=order_id), fields=fm.FPO_ORDER_TRACKING_READ_FIELDS, record=True),
        call(config, "/orders/get-order/{order_id}", dict(order_id=order_id), fields=["source_indent_id", "parent_type"], record=True))
    body, failure = _parse(tracked)
    if failure:
        return failure
    record = body.get("data") if isinstance(body.get("data"), dict) else {}
    link, _ = _parse(detail)
    linked = link.get("data") if link and isinstance(link.get("data"), dict) else {}
    names: dict[str, Any] = {}
    if record:
        record["source_indent_id"], record["parent_type"] = linked.get("source_indent_id"), linked.get("parent_type")
        names = await fs.name_orders(config, [record])
        record.pop("source_indent_id", None)
        record.pop("parent_type", None)
    return package_result({"data": record}, body.get("source") or {}, fm.FPO_ORDER_TRACKING_FIELDS, fm.add_order_tracking_figures,
                          record=True, note=names)


@fpo_tool(roles=ROLES)
async def get_my_fpo_order_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Text("Only orders in this status, or 'processing' for every open order, or 'completed'") = None,
    supplier: Text("Only this supplier (part of the name)") = None,
    product: Text("A product name, to also get its quantity and amount wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the orders the FPO placed with its supplier in a period (placed dates), not one page: orders, net amount, average
    order value, discount, tax, cancelled orders and rate, open and overdue counts, by status, month, supplier (top 10) and product (top 15
    by quantity), and `receipt`: what is waiting for the supplier to approve, invoiced and not dispatched, on the way (and the longest
    wait in days), and received (with how many came short, units short, on time, late and average days to deliver). Cancelled orders are
    reported apart and left out of the purchase and product totals. Give compare_from and compare_to for an earlier period. Use for "how
    much did we buy this month", "which supplier do we buy most from", "units of Urea bought", "how much is on the way" and "how many
    deliveries came short". If note.scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    found, failure = await fs.scan(config, _ORDERS, args, fm.FPO_ORDER_SCAN_FIELDS)
    if failure:
        return failure
    earlier = None
    if compare_from:
        earlier, failure = await fs.scan(config, _ORDERS, {**args, "date_from": compare_from, "date_to": compare_to}, fm.FPO_ORDER_SCAN_FIELDS)
        if failure:
            return failure
    names = await _name_orders(config, found.rows + (earlier.rows if earlier else []))
    pick = [r for r in found.rows if _has_text(r, supplier, "supplier_name", "supplier_code")]
    out = ft.summarise_fpo_orders(pick, product)
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(args, supplier=supplier).items() if v}, **out}
    note = {**fs.scan_note(found, "orders"), **names}
    if earlier:
        before = ft.summarise_fpo_orders([r for r in earlier.rows if _has_text(r, supplier, "supplier_name", "supplier_code")], product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **ft.compare_purchases(out, before), "earlier_purchases": before["purchases"]}
        note["earlier_scan"] = fs.scan_note(earlier, "orders")["scan"]
    return package_result({"data": data}, found.source, record=True, note=note)


# ---- invoices ---------------------------------------------------------------------------------------

@fpo_tool(roles=ROLES)
async def get_my_fpo_invoice_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the invoices the FPO's suppliers raised to it, by status: total, issued, paid, partially paid and overdue, plus the cash
    paid, optionally for a date range (the invoice date). Already worked out: unpaid (issued + partially paid + overdue), paid_pct,
    overdue_pct and each status's share. The backend flags an invoice overdue once a day, so one just past its due date can still count
    as issued. For the amounts owed use get_my_fpo_invoice_totals. To see the invoices use list_my_fpo_invoices."""
    return await call(config, "/orders/invoices/summary", dict(date_from=date_from, date_to=date_to),
                      enrich=fm.add_invoice_summary_figures, record=True)


@fpo_tool(roles=ROLES)
async def list_my_fpo_invoices(
    config: RunnableConfig,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    payment_mode: Choice("Payment mode", "NEFT", "RTGS", "Cheque", "DD", "Cash", "UPI", "Credit", "Bank Transfer") = None,
    supplier: Text("Part of the supplier's name") = None,
    unpaid_only: Flag("Only invoices with a balance still to pay") = None,
    past_due_only: Flag("Only unpaid invoices past their due date (by the date, not the backend's overdue flag)") = None,
    due_within_days: Num("Only unpaid invoices not yet due that fall due within this many days, 0 to 365", ge=0, le=365) = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at, due_date or balance_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The invoices the FPO's suppliers raised to it, one page (newest first, 25 unless you pass a limit, at most 100, with the total):
    number, order, dates, amounts (total, paid, credited, balance), status, the supplier (supplier_name, supplier_code, supplier_type)
    and worked-out figures: direction (always received: what the FPO owes), is_unpaid, is_past_due, days_overdue, days_to_due,
    aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes and days_to_pay. The note has page_totals (invoices, total,
    outstanding, past due, by status, outstanding by supplier) for this page only. supplier, unpaid_only, past_due_only and due_within_days
    make the tool read every matching invoice and filter here, so the total is exact. Use for "my unpaid invoices", "what do we owe
    supplier X" or "what falls due this week". When more match than are shown, ask for a bigger limit or the next skip before listing "all"
    of them. For counts use get_my_fpo_invoice_summary; for sums use get_my_fpo_invoice_totals."""
    args = dict(status=status, search=search, payment_mode=payment_mode, date_from=date_from, date_to=date_to, sort_by=sort_by,
                sort_dir=sort_dir)
    if supplier or unpaid_only or past_due_only or due_within_days is not None:
        found, failure = await fs.scan(config, _INVOICES, args, fm.FPO_INVOICE_SCAN_FIELDS)
        if failure:
            return failure
        names = await _name_invoices(config, found.rows)
        today, kept = om._today(), []
        for row in found.rows:
            probe = dict(row)
            pm.add_invoice_flags(probe, today)
            if not _has_text(row, supplier, "supplier_name", "supplier_code"):
                continue
            if unpaid_only and not probe["is_unpaid"]:
                continue
            if past_due_only and not probe["is_past_due"]:
                continue
            if due_within_days is not None and not (probe["is_unpaid"] and not probe["is_past_due"] and probe["days_to_due"] is not None
                                                    and probe["days_to_due"] <= due_within_days):
                continue
            kept.append(row)
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, found.source, fm.FPO_INVOICE_LIST_FIELDS,
                              fm.add_invoice_list_figures, note={**fs.scan_note(found, "invoices"), **names})
    rows, total, source, failure = await _page_of(config, _INVOICES, args, fm.FPO_INVOICE_SCAN_FIELDS, skip, limit)
    if failure:
        return failure
    names = await _name_invoices(config, rows)
    return package_result({"data": rows, "total": total}, source, fm.FPO_INVOICE_LIST_FIELDS, fm.add_invoice_list_figures, note=names)


@fpo_tool(roles=ROLES)
async def get_my_fpo_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_fpo_invoices")):
    """Full detail of one invoice the supplier raised to the FPO: lines (billed quantity, rate, GST), amounts, the payments (date,
    amount, mode, reference), the credit notes applied, and the supplier (supplier_name, supplier_code, supplier_type). Already worked
    out: direction (always received), i_owe_this, is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct,
    payment_count, last_payment_on, payment_modes, days_to_pay, and from the lines qty_ordered, qty_billed, has_short_billing and
    line_count. The FPO's own GST number, address and contact are not shown. An FPO has no credit line, so there is no credit figure.
    Use for "show invoice X in full", "how much of it is paid" or "how late is it". Needs the invoice id from list_my_fpo_invoices."""
    body, failure = _parse(await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id),
                                      fields=fm.FPO_INVOICE_DETAIL_READ_FIELDS, record=True))
    if failure:
        return failure
    record = body.get("data") if isinstance(body.get("data"), dict) else {}
    if record:
        fs.put_supplier(record, await fs.supplier_of_order_number(config, record.get("order_number")))
    return package_result({"data": record}, body.get("source") or {}, fm.FPO_INVOICE_DETAIL_FIELDS, fm.add_invoice_detail_figures,
                          record=True)


@fpo_tool(roles=ROLES)
async def get_my_fpo_invoice_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Only this status", "issue", "paid", "partial_paid", "over_due") = None,
    supplier: Text("Only this supplier (part of the name)") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the invoices the FPO's suppliers raised to it in a period (invoice dates), not one page: invoices, invoiced value,
    paid in cash, settled by credit notes, collection rate, unpaid count and outstanding amount (i_owe: what the FPO owes), past due (count,
    amount, oldest days), outstanding by age (not yet due, 1-30, 31-60, 61-90, 90+ days), by status, month, payment mode and supplier
    (top 10 by outstanding), average days to pay. Give compare_from and compare_to for an earlier period. Use for "how much do we owe",
    "what is overdue", "which supplier do we owe most" and "how much did we pay this month". If note.scan.complete is false the figures are
    partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    found, failure = await fs.scan(config, _INVOICES, args, fm.FPO_INVOICE_SCAN_FIELDS)
    if failure:
        return failure
    earlier = None
    if compare_from:
        earlier, failure = await fs.scan(config, _INVOICES, {**args, "date_from": compare_from, "date_to": compare_to}, fm.FPO_INVOICE_SCAN_FIELDS)
        if failure:
            return failure
    names = await _name_invoices(config, found.rows + (earlier.rows if earlier else []))
    out = ft.summarise_fpo_invoices([r for r in found.rows if _has_text(r, supplier, "supplier_name", "supplier_code")])
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(args, supplier=supplier).items() if v}, **out}
    note = {**fs.scan_note(found, "invoices"), **names}
    if earlier:
        before = ft.summarise_fpo_invoices([r for r in earlier.rows if _has_text(r, supplier, "supplier_name", "supplier_code")])
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **ft.compare_invoices(out, before)}
        note["earlier_scan"] = fs.scan_note(earlier, "invoices")["scan"]
    return package_result({"data": data}, found.source, record=True, note=note)


# ---- indents ----------------------------------------------------------------------------------------

@fpo_tool(roles=ROLES)
async def get_my_fpo_indent_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the purchase indents (requests to buy from the FPO's supplier, raised from its cart) the signed-in FPO raised, by status:
    total, pending, partially approved, pending dealer response, approved, rejected, modified, cancelled and completed, optionally for a
    date range (the date raised). Already worked out: awaiting_supplier (pending and modified), awaiting_me (pending dealer response: the
    supplier changed the quantities and the FPO has to accept or reject), cancellable (the FPO can still cancel these), open_indents,
    approved_total, decided, approval_rate_pct, rejection_rate_pct and each status's share. Completed means every order from the indent
    was received in full. Use for "how many indents are pending" or "which wait for me". For the indent rows use list_my_fpo_indents; for
    values, products and ageing use get_my_fpo_indent_totals."""
    return await call(config, "/indents/indent-summary", dict(date_from=date_from, date_to=date_to),
                      enrich=fm.add_indent_summary_figures, record=True)


@fpo_tool(roles=ROLES)
async def list_my_fpo_indents(
    config: RunnableConfig,
    search: Text("Indent id") = None,
    status: Choice("Indent status", *fm.STATUSES) = None,
    priority: Choice("Priority", "High", "Medium", "Low") = None,
    supplier: Text("Only indents raised to a supplier whose name contains this") = None,
    open_only: Flag("Only indents not yet decided (pending, modified or waiting for my reply)") = None,
    waiting_on_me: Flag("Only indents that wait for the FPO to accept or reject the supplier's changed quantities") = None,
    awaiting_order: Flag("Only approved indents that have not become an order yet") = None,
    product: Text("Only indents with a line for this product (part of the name)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Choice("Sort column", "created_at", "total_value", "priority") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The purchase indents the signed-in FPO raised to its supplier (a Partner or Dealer), one page (newest first, 25 unless you pass a
    limit, at most 100, with the total). Each has indent id, supplier (supplier_name, supplier_code, supplier_type), status, priority,
    dates, quantities, values, the order made from it, its lines, and worked-out figures: direction (always bought), is_open, waiting_on
    (Supplier or Me), waiting_on_me, can_cancel (still Pending, Pending Dealer Response or Modified), days_open, days_since_update,
    days_to_decide, order_raised, awaiting_order, is_past_expected_date, qty_requested, qty_approved and approved_qty_pct. The note has
    page_totals for this page only. supplier, open_only, waiting_on_me, awaiting_order and product make the tool read every
    matching indent and filter here, so the total is exact. Use for "my pending indents", "which indents need my reply", "indents to
    supplier X" or "largest indents this month". When more match than are shown, ask for a bigger limit or the next skip before listing
    "all" of them. For counts use get_my_fpo_indent_summary; for one indent use get_my_fpo_indent; for what has arrived use
    get_my_fpo_indent_fulfilment."""
    sort = "grand_total" if sort_by == "total_value" else sort_by      # the backend has no total_value column and falls back to created_at
    args = dict(search=search, status=status, priority=priority, date_from=date_from, date_to=date_to, sort_by=sort, sort_dir=sort_dir)
    if open_only or waiting_on_me or awaiting_order or product or supplier:
        found, failure = await fs.scan(config, _INDENTS, args, fm.FPO_INDENT_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in found.rows:
            probe = dict(row)
            fm.indent_flags(probe, today)
            if (open_only and not probe["is_open"]) or (waiting_on_me and not probe["waiting_on_me"]) \
                    or (awaiting_order and not probe["awaiting_order"]):
                continue
            if not _has_text(row, supplier, "parent_name", "parent_code") or not _has_product(row, product):
                continue
            kept.append(row)
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, found.source, fm.FPO_INDENT_LIST_FIELDS,
                              fm.add_indent_list_figures, note=fs.scan_note(found, "indents"))
    return await call(config, _INDENTS, {**args, "skip": skip, "limit": limit or DEFAULT_PAGE},
                      fields=fm.FPO_INDENT_LIST_FIELDS, enrich=fm.add_indent_list_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent(config: RunnableConfig, indent_id: Required("Indent id as shown in list_my_fpo_indents")):
    """The full detail of one of the FPO's own indents: lines (requested and approved quantity, price, GST), the supplier it was raised to
    (supplier_name, supplier_code, supplier_type), status, remarks, dates and the order made from it. Already worked out: direction
    (always bought), waiting_on, waiting_on_me, can_cancel, is_open, days_open, days_since_update, days_to_decide, order_raised,
    awaiting_order, is_past_expected_date, qty_requested, qty_approved and approved_qty_pct. The supplier's stock, the supplier's contact
    card and the FPO's own address are not shown, so "can the supplier fulfil it" is not answered here. Use for "what is in indent X" or
    "why was it partly approved". Needs the indent id from list_my_fpo_indents. For what has arrived use get_my_fpo_indent_fulfilment."""
    return await call(config, "/indents/get-indent/{indent_id}", dict(indent_id=indent_id),
                      fields=fm.FPO_INDENT_DETAIL_FIELDS, enrich=fm.add_indent_detail_figures, record=True)


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Only this status", *fm.STATUSES) = None,
    product: Text("A product name, to also get its requested quantity and value wherever it ranks") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the FPO's indents in a period (the date raised), read here because no route totals them: the indents (count, value,
    average value, requested quantity, approval and rejection rate, average days to decide), open ones (count, value, waiting on the
    supplier, waiting on me, past the expected date, the oldest), approved ones with no order yet, how many can still be cancelled, open
    indents by age (0-7, 7-15, 15-30, 30+ days), by status, by month, by supplier (top 10) and by product (top 15 by requested quantity,
    plus the product asked for). Give compare_from and compare_to for an earlier period and the change. With no dates it covers every
    indent. Use for "how much have we indented this season", "which products do we indent most", "how old are my pending indents" and "this
    month against last". If the note says scan.complete is false, only the newest indents were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    found, failure = await fs.scan(config, _INDENTS, args, fm.FPO_INDENT_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **ft.summarise_fpo_indents(found.rows, product)}
    note = fs.scan_note(found, "indents")
    if compare_from:
        earlier, failure = await fs.scan(config, _INDENTS, {**args, "date_from": compare_from, "date_to": compare_to}, fm.FPO_INDENT_SCAN_FIELDS)
        if failure:
            return failure
        before = ft.summarise_fpo_indents(earlier.rows, product)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare_indents(data, before)}
        note["earlier_scan"] = fs.scan_note(earlier, "indents")["scan"]
    return package_result({"data": data}, found.source, record=True, note=note)


@fpo_tool(roles=ROLES)
async def get_my_fpo_indent_fulfilment(
    config: RunnableConfig,
    indent_id: Text("Only this indent, as shown in list_my_fpo_indents") = None,
    supplier: Text("Only indents raised to a supplier whose name contains this") = None,
    pending_only: Flag("Only indents with goods still to arrive (not received in full)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    limit: Limit = None,
):
    """How much of each approved indent has arrived, read from the indents and the orders made from them: per indent (25 unless you pass a
    limit, newest first) the quantity requested, approved and ordered, how much was delivered, how much came short, how much is still to
    arrive (to_arrive_qty), arrived_pct, the orders made from it (numbers and statuses), all_received and no_live_order; and the totals:
    indents approved, fully received, still to receive, with shortage, approved without an order, units still to arrive and units short.
    Use for "did indent X arrive in full", "what have I not received yet" and "which indents came short". It reads every matching indent
    and order, so the totals are exact; if note.scan.complete is false they are partial. For the order itself use get_my_fpo_order."""
    args = dict(search=indent_id, date_from=date_from, date_to=date_to)
    indents, failure = await fs.scan(config, _INDENTS, args, fm.FPO_INDENT_SCAN_FIELDS)
    if failure:
        return failure
    orders, failure = await fs.scan(config, _ORDERS, dict(search=indent_id), fm.FPO_ORDER_SCAN_FIELDS)
    if failure:
        return failure
    rows = [r for r in indents.rows if (not indent_id or str(r.get("indent_id")) == indent_id)
            and _has_text(r, supplier, "parent_name", "parent_code")]
    out = ft.fulfilment(rows, orders.rows)
    shown = out["indents"]
    if pending_only:
        shown = [r for r in shown if not r["all_received"]]
    out["indents"] = shown[:limit or DEFAULT_PAGE]
    out["indents_matching"] = len(shown)
    note = {**fs.scan_note(indents, "indents"), "orders_scan": fs.scan_note(orders, "orders")["scan"]}
    return package_result({"data": out}, indents.source, record=True, note=note)


@fpo_tool(roles=ROLES)
async def list_my_fpo_indent_audit_logs(
    config: RunnableConfig,
    action: Choice("Audit action", "CREATE", "UPDATE", "SUBMIT", "CANCEL", "ACCEPT", "APPROVE", "PARTIAL_APPROVE", "RESPOND", "REJECT") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The audit trail of events on the FPO's own indents, newest first (25 unless you pass a limit): the action, who did it, their role
    and when. Each entry also has indent_number, reject_reason (for a rejection, read from the description), created_on and days_ago, and
    the note has page_totals for this page only. It cannot be filtered by indent, so to find one indent's entries narrow by date and action
    and match indent_number. Use for "who approved indent X" or "why was indent X rejected". For the indent itself use get_my_fpo_indent."""
    return await call(config, "/indents/audit-logs", dict(action=action, date_from=date_from, date_to=date_to, skip=skip,
                                                          limit=limit or DEFAULT_PAGE),
                      fields=INDENT_AUDIT_FIELDS, enrich=add_indent_audit_figures)
