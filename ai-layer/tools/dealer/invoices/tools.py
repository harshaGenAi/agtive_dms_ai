"""Dealer invoicing (DLR009, analytics DLR010): invoices (order_service/invoice_router.py), credit notes and debit notes.

A dealer is on both sides: it RECEIVES invoices from its partner (it owes them) and ISSUES invoices to its sub-dealers
(they owe it), so every list takes `view` and every row carries a worked-out `direction`, `counterparty_name` and
`counterparty_code` (see dealer_invoice_metrics.py, which reuses the partner arithmetic in tools/partner/invoice_metrics.py).
The `dealer_id` filter and the geography filters are not exposed (see orders.py). Not exposed: the exports (files), the
writes (record a payment, issue or cancel a note), the financial audit log (a Partner Admin screen) and the pickers that
only feed the issue forms. The fields left out, and why, are listed in tasks/2026-12-01/dealer-invoices-dlr009/.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     dealer_tool, package_result)
from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.partner.orders.scan import scan_orders
from tools.dealer.invoices import metrics as dm
from tools.dealer.invoices import totals as dt

VIEW = "received = invoices from my partner that I owe, issued = invoices I raised to my sub-dealers"
NOTE_VIEW = "received = notes from my partner, issued = notes I issued to my sub-dealers"

# Rows a list tool asks for when the model gives no limit (the backend's own default is 10, 20 for the notes).
DEFAULT_PAGE = 25

_PAYMENT_LINES = ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"])
_FLAGS = (*pm.INVOICE_FLAG_FIELDS, *dm.DIRECTION_FIELDS)
_INVOICE_LIST_SCAN: list[Any] = [
    *[f for f in dm.DEALER_INVOICE_LIST_FIELDS if f not in _FLAGS],
    "dealer_name", "dealer_code", "seller_name", "seller_code", "parent_type", _PAYMENT_LINES]
_NOTE_IDENTITY = ["parent_type", "dealer_name", "dealer_code", "issuer_name", "issuer_code"]
_CN_SCAN: list[Any] = [*[f for f in dm.DEALER_CREDIT_NOTE_FIELDS if f not in (*pm.CREDIT_NOTE_FLAG_FIELDS, *dm.DIRECTION_FIELDS)],
                       *_NOTE_IDENTITY]
_DN_SCAN: list[Any] = [*[f for f in dm.DEALER_DEBIT_NOTE_LIST_FIELDS if f not in (*pm.DEBIT_NOTE_FLAG_FIELDS, *dm.DIRECTION_FIELDS)],
                       *_NOTE_IDENTITY, ("payments", ["payment_date", "created_at", "payment_mode"])]


def _has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


# ---- invoices -------------------------------------------------------------------------------------
@dealer_tool(module="DLR009")
async def get_my_invoice_summary(
    config: RunnableConfig,
    view: Choice(VIEW, "received", "issued") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Counts of the dealer's invoices by status: total, issued, paid, partially paid and overdue, plus the cash paid.
    Already worked out: unpaid (issued + partially paid + overdue), paid_pct, overdue_pct and each status's share. View
    received counts the invoices my partner raised to me (what I owe), issued the ones I raised to my sub-dealers; with no
    view both are counted together, so ask for one view when the question is about one side. The backend flags an invoice
    overdue once a day, so one just past its due date can still count as issued. For the amounts owed use
    get_my_invoice_totals. To see the invoices use list_my_invoices."""
    return await call(config, "/orders/invoices/summary", dict(view=view, date_from=date_from, date_to=date_to),
                      enrich=dm.add_dealer_invoice_summary_figures, record=True)


@dealer_tool(module="DLR009")
async def list_my_invoices(
    config: RunnableConfig,
    view: Choice(VIEW, "received", "issued") = None,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    payment_mode: Choice("Payment mode", "NEFT", "RTGS", "Cheque", "DD", "Cash", "UPI", "Credit",
                         "Bank Transfer") = None,
    unpaid_only: Flag("Only invoices with a balance still to pay or collect") = None,
    past_due_only: Flag("Only unpaid invoices past their due date (by the date, not the backend's overdue flag)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at, due_date or balance_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the dealer's invoices, one page (newest first, 25 unless you pass a limit, at most 100, with the total), each
    with number, order, dates, amounts (total, paid, credited, balance), status and worked-out figures: direction
    (received = I owe my partner, issued = my sub-dealers owe me), counterparty_name and counterparty_code (the partner or
    the sub-dealer), is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count,
    last_payment_on, payment_modes and days_to_pay. The note has page_totals (invoices, total, outstanding, past due, by
    status and by direction) for this page only. unpaid_only and past_due_only make the tool read every matching invoice
    and filter here, so the total is exact. Use for "my unpaid invoices", "what do I owe my partner" (view received) or
    "which sub-dealers are overdue" (view issued). When more match than are shown, ask for a bigger limit or the next skip
    before listing "all" of them. For counts use get_my_invoice_summary; for sums use get_my_invoice_totals."""
    if unpaid_only or past_due_only:
        scan, failure = await scan_orders(config, "/orders/invoices/list", dict(
                view=view, status=status, search=search, payment_mode=payment_mode, date_from=date_from,
                date_to=date_to, sort_by=sort_by, sort_dir=sort_dir), fields=_INVOICE_LIST_SCAN)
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
                              dm.DEALER_INVOICE_LIST_FIELDS, dm.add_dealer_invoice_list_figures, note=scan.note())
    return await call(config, "/orders/invoices/list", dict(
            view=view, status=status, search=search, payment_mode=payment_mode, date_from=date_from,
            date_to=date_to, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=dm.DEALER_INVOICE_LIST_FIELDS, enrich=dm.add_dealer_invoice_list_figures)


@dealer_tool(module="DLR009")
async def get_my_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_invoices")):
    """Full detail of one invoice: lines (billed quantity, rate, GST), amounts, the payments made or received, the credit
    notes applied, the issuer, and the credit position. Already worked out: direction, counterparty_name,
    i_owe_this / owed_to_me, is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count,
    last_payment_on, payment_modes, days_to_pay, and from the lines qty_ordered, qty_billed, has_short_billing and
    line_count. Use for "show invoice X in full", "how much of it is paid" or "how late is it". Needs the invoice id from
    list_my_invoices. For the invoice of an order use get_my_invoice_by_order."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id),
                      fields=dm.DEALER_INVOICE_DETAIL_FIELDS, enrich=dm.add_dealer_invoice_detail_figures, record=True)


@dealer_tool(module="DLR009")
async def get_my_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_orders")):
    """The invoice raised against one order: number, dates, amounts, lines, payments and the same worked-out figures as
    get_my_invoice (direction, is_past_due, days_overdue, paid_pct, has_short_billing and so on). The backend does not name
    the issuer on this route, so counterparty_name is empty for an invoice I received; list_my_invoices names it. Use for
    "which invoice belongs to order X" or "has order X been paid". Needs the order id from list_my_orders (the order_id, not
    the order number). To browse invoices use list_my_invoices."""
    return await call(config, "/orders/invoices/by-order/{order_id}", dict(order_id=order_id),
                      fields=dm.DEALER_INVOICE_BY_ORDER_FIELDS, enrich=dm.add_dealer_invoice_detail_figures, record=True)


@dealer_tool(module="DLR010")
async def get_my_invoice_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_dealers_limit: Num("How many sub-dealers to list in dealer outstanding, 1 to 50 (default 5)", ge=1, le=50) = None,
):
    """Invoice analytics for the dealer's OWN SALES to its sub-dealers (the backend does not include the invoices the
    partner raised to the dealer), with the dates it covers in `period`: summary (invoiced, paid, pending, overdue,
    credited, collection rate and outstanding), the last six months' invoiced value with a summary, the status mix by
    amount, outstanding by age with shares, the sub-dealers owing most (with rank and share) and receivables against
    payables. payables here are only the debit notes my partner issued to me, NOT the invoices I owe the partner. With no
    dates the summary covers the last 30 days; the trend, ageing, sub-dealer outstanding and receivables are as of today.
    Use for "how much do my sub-dealers owe me" or "what is my collection rate". For what I owe my partner use
    get_my_invoice_totals with view received. For counts use get_my_invoice_summary."""
    return await call(config, "/orders/invoices/analytics", dict(
            date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit),
            fields=DEALER_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: _analytics_note(pm.add_invoice_analytics_figures(rows, date_from, date_to)))


_DEALER_ROW = [f for f in pm._DEALER_ROW if f != "dealer_id"]
DEALER_ANALYTICS_FIELDS: list[Any] = [
    ("dealer_outstanding", _DEALER_ROW) if isinstance(f, tuple) and f[0] == "dealer_outstanding" else f
    for f in pm.PARTNER_INVOICE_ANALYTICS_FIELDS]


def _analytics_note(note: dict[str, Any]) -> dict[str, Any]:
    note["definitions"] = {
        **note.get("definitions", {}),
        "scope": "invoices the dealer raised to its sub-dealers (issued); invoices received from the partner are not in "
                 "any figure here",
        "dealer_outstanding": "sub-dealers (the dealer's own buyers) with the most outstanding",
        "receivables_vs_payables": "receivables = unpaid balance of the issued invoices; payables = unpaid debit notes "
                                   "received from the partner (not the received invoices)",
    }
    return note


@dealer_tool(module="DLR009")
async def get_my_invoice_totals(
    config: RunnableConfig,
    view: Choice(VIEW, "received", "issued") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the dealer's invoices in a period (invoice dates), not one page, worked out separately for received
    (what I owe my partner) and issued (what my sub-dealers owe me), plus `position` (I owe, I am owed, net). Each side
    has: invoiced, average invoice value, tax, discount, paid in cash, settled by credit notes and collection rate; unpaid
    count and outstanding; past due (count, amount, oldest days overdue, how many the backend has not flagged overdue yet);
    outstanding by age from the due date; by status, by month, by payment mode, average days to pay; and by_counterparty
    (the partner, or the top sub-dealers by outstanding, with who owes most, has most past due, is longest overdue). Give
    compare_from and compare_to for an earlier period and the change. With no dates it covers every invoice. Use for "how
    much do I owe my partner", "how much is overdue", "which sub-dealer owes me most", "invoiced this month against last".
    If the note says scan.complete is false, only the newest invoices were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(view=view, date_from=date_from, date_to=date_to, status=status)
    scan, failure = await scan_orders(config, "/orders/invoices/list", args, fields=dm.DEALER_INVOICE_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **dt.summarise_dealer_invoices(scan.rows, view)}
    data["position"] = dt.position(data)
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/orders/invoices/list",
                                             {**args, "date_from": compare_from, "date_to": compare_to},
                                             fields=dm.DEALER_INVOICE_SCAN_FIELDS)
        if failure:
            return failure
        before = dt.summarise_dealer_invoices(earlier.rows, view)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **dt.compare_directions({d: data[d] for d in dt.DIRECTIONS if d in data}, before)}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@dealer_tool(module="DLR009")
async def list_my_available_credit_notes(config: RunnableConfig, invoice_id: Required("Invoice id of an invoice I issued, from list_my_invoices")):
    """For an invoice the dealer ISSUED to a sub-dealer: the credit notes that could pay it, with number, amount, when
    issued, the reason and can_apply (a note is spent whole, so can_apply is false when it is more than the invoice's
    balance). The note totals how many can be applied and their value. Use for "can a credit note be used on invoice X".
    Refused for an invoice I received."""
    return await call(config, "/orders/invoices/{invoice_id}/available-credit-notes", dict(invoice_id=invoice_id),
                      fields=pm.AVAILABLE_CREDIT_NOTE_FIELDS, enrich=pm.add_available_credit_note_figures)


# ---- credit and debit note summaries --------------------------------------------------------------
async def _note_summary(config, path: str, view: str, scan_fields, complete):
    """The backend's two-number summary for one view, plus the split by status read from the notes. Returns the parsed body,
    or (None, failure)."""
    first = await call(config, path, dict(view=view), record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return None, first
    scan, _failed = await scan_orders(config, path.replace("/summary", "/"), dict(view=view), fields=scan_fields)
    if scan is None:
        body["note"]["split"] = "the notes could not be read, so the split by status is not here"
        return body, None
    complete(body["data"], scan.rows)
    body["note"].update(scan.note())
    return body, None


async def _both_sides(config, path: str, view: str | None, scan_fields, complete):
    if view:
        body, failure = await _note_summary(config, path, view, scan_fields, complete)
        return failure or _result(body)
    received, failure = await _note_summary(config, path, "received", scan_fields, complete)
    if failure:
        return failure
    issued, failure = await _note_summary(config, path, "issued", scan_fields, complete)
    if failure:
        return failure
    received["data"] = {"received": received["data"], "issued": issued["data"]}
    received["note"]["scan_issued"] = issued["note"].get("scan")
    received["note"]["scope"] = "no view was given, so both sides are here: received (from my partner) and issued (to my sub-dealers)"
    return _result(received)


@dealer_tool(module="DLR009")
async def get_my_credit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """The number and total value of the dealer's credit notes. The backend's two figures count every note, cancelled ones
    included, so this also reads the notes and adds by_status (count and value per status: Issued, Applied, Cancelled),
    active_count and active_value (not cancelled), and available_count and available_value (Issued notes: credit not yet
    spent). View received is notes from my partner, issued is notes I issued to my sub-dealers; with no view both sides
    are returned, under received and issued. Use for "how many credit notes do I have" or "how much unspent credit". For
    the notes themselves use list_my_credit_notes."""
    return await _both_sides(config, "/credit-notes/summary", view, dm.DEALER_CREDIT_NOTE_SCAN_FIELDS,
                             pm.complete_credit_note_summary)


@dealer_tool(module="DLR009")
async def get_my_debit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """The number and total value of the dealer's debit notes. The backend's two figures cover every note, so this also
    reads the notes and adds by_status (count and value per status: Issued, Partially Paid, Paid), unpaid_count,
    outstanding_value (still owed) and paid_value. View received is notes from my partner (what I owe), issued is notes I
    issued to my sub-dealers; with no view both sides are returned, under received and issued. Use for "how many debit
    notes do I have" or "how much do I owe on debit notes". For the notes themselves use list_my_debit_notes."""
    return await _both_sides(config, "/debit-notes/summary", view, dm.DEALER_DEBIT_NOTE_SCAN_FIELDS,
                             pm.complete_debit_note_summary)


# ---- credit notes ---------------------------------------------------------------------------------
@dealer_tool(module="DLR009")
async def list_my_credit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    search: Text("Part of a credit note number, party name, invoice number, return number or reason") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the dealer's credit notes, one page (25 unless you pass a limit, at most 100, with the total), each with
    number, return, invoice, reason, amounts, status, dates, the invoice it was spent on, its lines, and direction,
    counterparty_name, is_available (Issued, not yet spent), days_since_issued, days_to_apply and item_count. View received
    (the default) is notes from my partner, issued is notes I issued to my sub-dealers. The note has page_totals (count,
    value, available value, by status) for this page only. status 'Applied' shows as 'Approved' in status_label. search
    makes the tool read every note and filter here, so the total is exact. Use for "my credit notes" or "which credit
    notes are still unapplied". For totals use get_my_credit_note_summary; for one return's note use
    get_my_credit_note_by_return."""
    side = view or "received"
    enrich = lambda rows: dm.add_dealer_credit_note_list_figures(rows, side)
    if search:
        scan, failure = await scan_orders(config, "/credit-notes/", dict(view=side, status=status), fields=_CN_SCAN)
        if failure:
            return failure
        kept = [r for r in scan.rows if _has(r, search, "credit_note_number", "dealer_name", "issuer_name", "invoice_number",
                                              "return_number", "reason")]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              dm.DEALER_CREDIT_NOTE_FIELDS, enrich, note=scan.note())
    return await call(config, "/credit-notes/", dict(view=side, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=dm.DEALER_CREDIT_NOTE_FIELDS, enrich=enrich)


@dealer_tool(module="DLR009")
async def get_my_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_my_credit_notes")):
    """Full detail of one credit note: lines, reason, amounts, status, dates, the return it came from and the invoice it
    was spent on, plus direction, counterparty_name, is_available, days_since_issued, days_to_apply and item_count. Use
    for "show this credit note". Needs the credit note id from list_my_credit_notes."""
    return await call(config, "/credit-notes/{credit_note_id}", dict(credit_note_id=credit_note_id),
                      fields=dm.DEALER_CREDIT_NOTE_FIELDS, enrich=dm.add_dealer_credit_note_figures, record=True)


@dealer_tool(module="DLR009")
async def get_my_credit_note_by_return(config: RunnableConfig, return_id: Required("Return id as shown in list_my_returns")):
    """The credit note tied to one return, with lines, amount and the invoice it was spent on, plus direction,
    is_available and days_since_issued. Empty data means no credit note exists for that return yet. Use for "which credit
    note was issued for return X". Needs the return id."""
    return await call(config, "/credit-notes/by-return/{return_id}", dict(return_id=return_id),
                      fields=dm.DEALER_CREDIT_NOTE_FIELDS, enrich=dm.add_dealer_credit_note_figures, record=True)


# ---- debit notes ----------------------------------------------------------------------------------
@dealer_tool(module="DLR009")
async def list_my_debit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Text("Debit note status: Issued, Partially Paid or Paid") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    search: Text("Part of a debit note number, party name, invoice number or reason") = None,
    unpaid_only: Flag("Only debit notes with a balance still owed") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the dealer's debit notes, one page (25 unless you pass a limit, at most 100, with the total), each with number,
    invoice, reason, amounts (total, paid, balance), status, issue date and worked-out figures: direction,
    counterparty_name, is_unpaid, days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on and
    payment_modes. View received (the default) is notes from my partner (what I owe), issued is notes I issued to my
    sub-dealers. The note has page_totals (count, value, paid, outstanding, by status) for this page only. search and
    unpaid_only make the tool read every matching note and filter here, so the total is exact. A list filtered by invoice
    has no payment lines, so its payment figures are empty. Use for "my debit notes" or "debit notes on invoice X". For
    counts use get_my_debit_note_summary."""
    side = view or "received"
    enrich = lambda rows: dm.add_dealer_debit_note_list_figures(rows, side)
    if search or unpaid_only:
        scan, failure = await scan_orders(config, "/debit-notes/", dict(view=side, status=status, invoice_id=invoice_id),
                                          fields=_DN_SCAN)
        if failure:
            return failure
        kept = []
        for r in scan.rows:
            if not _has(r, search, "debit_note_number", "dealer_name", "issuer_name", "invoice_number", "reason"):
                continue
            if unpaid_only and not (float(r.get("balance_amount") or 0) > 0.005 and str(r.get("status")) != "Paid"):
                continue
            kept.append(r)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              dm.DEALER_DEBIT_NOTE_LIST_FIELDS, enrich, note=scan.note())
    return await call(config, "/debit-notes/", dict(view=side, status=status, invoice_id=invoice_id, skip=skip,
                                                     limit=limit or DEFAULT_PAGE),
                      fields=dm.DEALER_DEBIT_NOTE_LIST_FIELDS, enrich=enrich)


@dealer_tool(module="DLR009")
async def get_my_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_my_debit_notes")):
    """Full detail of one debit note: number, invoice, reason, particulars, amounts, status, the payments, plus direction,
    counterparty_name, is_unpaid, days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on and
    payment_modes. Use for "show this debit note" or "has debit note X been paid". Needs the debit note id from
    list_my_debit_notes."""
    return await call(config, "/debit-notes/{debit_note_id}", dict(debit_note_id=debit_note_id),
                      fields=dm.DEALER_DEBIT_NOTE_FIELDS, enrich=dm.add_dealer_debit_note_figures, record=True)
