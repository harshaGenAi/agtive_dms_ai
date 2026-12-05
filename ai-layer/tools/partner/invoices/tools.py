"""Invoice management (PRT004): invoices (order_service/invoice_router.py), credit notes
(credit_note_service) and debit notes (debit_note_service).

Every tool keeps only the fields a question needs and adds worked-out ones (see invoice_metrics.py). The fields left out,
and why, are listed in tasks/2026-12-01/partner-invoices-prt004/. Not exposed: the exports (files), the writes (record a
payment, issue or cancel a note) and the pickers that only feed the issue forms (/credit-notes/receivers, /products,
/returns and /debit-notes/receivers).
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     package_result, partner_tool)
from tools.partner.invoices.metrics import (AVAILABLE_CREDIT_NOTE_FIELDS, INVOICE_AUDIT_FIELDS, INVOICE_FLAG_FIELDS,
                              PARTNER_CREDIT_NOTE_FIELDS, PARTNER_DEBIT_NOTE_FIELDS, PARTNER_DEBIT_NOTE_LIST_FIELDS,
                              PARTNER_INVOICE_ANALYTICS_FIELDS, PARTNER_INVOICE_BY_ORDER_FIELDS,
                              PARTNER_INVOICE_DETAIL_FIELDS, PARTNER_INVOICE_LIST_FIELDS, add_available_credit_note_figures,
                              add_credit_note_figures, add_credit_note_list_figures, add_debit_note_figures,
                              add_debit_note_list_figures, add_invoice_analytics_figures, add_invoice_audit_figures,
                              add_invoice_detail_figures, add_invoice_flags, add_invoice_list_figures,
                              add_invoice_summary_figures, complete_credit_note_summary, complete_debit_note_summary)
from tools.partner.invoices.totals import CREDIT_NOTE_SCAN_FIELDS, DEBIT_NOTE_SCAN_FIELDS, INVOICE_SCAN_FIELDS, compare, summarise_invoices
from tools.partner.orders.scan import scan_orders
from tools.partner.orders import metrics as om

NOTE_VIEW = ("received", "issued")

# Rows a list tool asks for when the model gives no limit. The backend's own default is 10 (20 for the notes).
DEFAULT_PAGE = 25

# The scans read the list fields plus the payment lines (the flags need them).
_PAYMENT_LINES = ("payments", ["payment_date", "amount_paid", "payment_mode", "created_at"])
_INVOICE_LIST_SCAN: list[Any] = [*[f for f in PARTNER_INVOICE_LIST_FIELDS if f not in INVOICE_FLAG_FIELDS], _PAYMENT_LINES]


def _has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


# ---- invoices --------------------------------------------------------------------------------------
@partner_tool(module="PRT004")
async def get_invoice_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Returns counts of invoices by status: total, issued, paid, partially paid and overdue, plus the total paid in
    cash, optionally for an invoice-date range. Already worked out: unpaid (issued + partially paid + overdue), paid_pct,
    overdue_pct and each status's share. The backend flags an invoice overdue once a day, so an invoice just past its due
    date can still be counted as issued; get_invoice_totals counts by the due date. For amounts outstanding or overdue use
    get_invoice_totals. To see the invoices use list_invoices."""
    return await call(config, "/orders/invoices/summary", dict(date_from=date_from, date_to=date_to),
                      enrich=add_invoice_summary_figures, record=True)


@partner_tool(module="PRT004")
async def list_invoices(
    config: RunnableConfig,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    dealer_id: Text("Only invoices for this dealer id") = None,
    payment_mode: Choice("Payment mode", "NEFT", "RTGS", "Cheque", "DD", "Cash", "UPI", "Credit",
                         "Bank Transfer") = None,
    unpaid_only: Flag("Only invoices with a balance still to collect") = None,
    past_due_only: Flag("Only unpaid invoices past their due date (by the date, not the backend's overdue flag)") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at, due_date or balance_amount") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists invoices, one page (newest first, 25 unless you pass a limit, at most 100, with the total), each with number,
    order, dealer, dates, amounts (total, paid, credited, balance), status and worked-out figures: is_unpaid, is_past_due,
    days_overdue, days_to_due, aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes and days_to_pay. The
    note has page_totals (invoices, total, outstanding, past due, by status) for this page only. unpaid_only and
    past_due_only make the tool read every matching invoice and filter here, so the total is exact. Use for "show overdue
    invoices", "invoices for dealer X" or "what is unpaid". When more match than are shown, ask for a bigger limit or the
    next skip before listing "all" of them. For counts use get_invoice_summary; for sums use get_invoice_totals."""
    if unpaid_only or past_due_only:
        scan, failure = await scan_orders(config, "/orders/invoices/list", dict(
                status=status, search=search, dealer_id=dealer_id, payment_mode=payment_mode, date_from=date_from,
                date_to=date_to, sort_by=sort_by, sort_dir=sort_dir), fields=_INVOICE_LIST_SCAN)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            add_invoice_flags(probe, today)
            if (not unpaid_only or probe["is_unpaid"]) and (not past_due_only or probe["is_past_due"]):
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_INVOICE_LIST_FIELDS, add_invoice_list_figures, note=scan.note())
    return await call(config, "/orders/invoices/list", dict(
            status=status, search=search, dealer_id=dealer_id, payment_mode=payment_mode, date_from=date_from,
            date_to=date_to, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=PARTNER_INVOICE_LIST_FIELDS, enrich=add_invoice_list_figures)


@partner_tool(module="PRT004")
async def get_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_invoices")):
    """Returns the full detail of one invoice: lines (billed quantity, rate, GST), amounts, the payments received, the
    credit notes applied, the dealer's credit position and dates. Already worked out: is_unpaid, is_past_due, days_overdue,
    days_to_due, aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes, days_to_pay, and from the lines
    qty_ordered, qty_billed, has_short_billing and line_count. Use for "what is on invoice X", "how much has been paid" or
    "how late is it". Needs the invoice id from list_invoices."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id),
                      fields=PARTNER_INVOICE_DETAIL_FIELDS, enrich=add_invoice_detail_figures, record=True)


@partner_tool(module="PRT004")
async def get_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_orders")):
    """Returns the invoice raised against one order: number, dealer, dates, amounts, lines, payments received and the
    same worked-out figures as get_invoice (is_past_due, days_overdue, paid_pct, has_short_billing and so on). Use for
    "what is the invoice for order X" or "has order X been paid". Needs the order id from list_orders (the order_id, not
    the order number). To browse invoices use list_invoices."""
    return await call(config, "/orders/invoices/by-order/{order_id}", dict(order_id=order_id),
                      fields=PARTNER_INVOICE_BY_ORDER_FIELDS, enrich=add_invoice_detail_figures, record=True)


@partner_tool(module="PRT009")
async def get_invoice_analytics(
    config: RunnableConfig,
    dealer_id: Text("Only this dealer's invoices") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    top_dealers_limit: Num("How many dealers to list in dealer outstanding, 1 to 50 (default 5)", ge=1, le=50) = None,
    risk_bucket: Choice("Only dealers whose oldest unpaid invoice is this many days past due: 0 = due today, 15 = 1-14 days, "
                        "30 = 15-29 days, 60 = 30-59 days", "0", "15", "30", "60") = None,
    territory_name: Text("Territory name") = None,
    zone_name: Text("Zone: North, South, East, West or Central") = None,
):
    """Returns invoice analytics, with the dates it covers in `period`: summary (invoiced, paid, pending, overdue,
    credited, collection rate and outstanding), the last six months' invoiced value with a summary, the status mix by
    amount, outstanding by age (0-30, 31-60, 61-90, 90+ days) with shares, the dealers owing most (with rank and share)
    and receivables against payables. With no dates the summary covers the last 30 days; the trend, aging, dealer
    outstanding and receivables are always as of today. Use for "how much is outstanding", "who owes me most" or "what is
    my collection rate". The backend flags overdue once a day, so for exact past-due figures use get_invoice_totals. For
    counts use get_invoice_summary."""
    return await call(config, "/orders/invoices/analytics", dict(
            dealer_id=dealer_id, date_from=date_from, date_to=date_to, top_dealers_limit=top_dealers_limit,
            risk_bucket=risk_bucket, territory_name=territory_name, zone_name=zone_name),
            fields=PARTNER_INVOICE_ANALYTICS_FIELDS, record=True,
            enrich=lambda rows: add_invoice_analytics_figures(rows, date_from, date_to))


@partner_tool(module="PRT004")
async def get_invoice_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    dealer_id: Text("Only this dealer's invoices") = None,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the partner's invoices in a period (invoice dates), not one page: invoiced, average invoice value,
    tax, discount, paid in cash, settled by credit notes and collection rate; unpaid count and outstanding; past due
    (count, amount, oldest days overdue, and how many the backend has not yet flagged overdue); outstanding by age counted
    from the due date; by status, by month, by payment mode and average days to pay; and by dealer (top 10 by outstanding,
    plus the dealer owing most, with most past due and longest overdue). Give compare_from and compare_to for an earlier
    period and the change. With no dates it covers every invoice. Use for "how much is outstanding", "how much is overdue",
    "which dealer owes most", "invoiced this month against last", "how long do dealers take to pay". If the note says
    scan.complete is false, only the newest invoices were read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, dealer_id=dealer_id, status=status)
    scan, failure = await scan_orders(config, "/orders/invoices/list", args, fields=INVOICE_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v}, **summarise_invoices(scan.rows)}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_orders(config, "/orders/invoices/list", {**args, "date_from": compare_from, "date_to": compare_to},
                                             fields=INVOICE_SCAN_FIELDS)
        if failure:
            return failure
        before = summarise_invoices(earlier.rows)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to}, **compare(data, before),
                           "earlier": {"invoices": before["invoices"], "unpaid": before["unpaid"], "past_due": before["past_due"]}}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


@partner_tool(module="PRT004")
async def list_invoice_audit_logs(
    config: RunnableConfig,
    entity_type: Choice("Kind of document", "INVOICE", "CREDIT_NOTE", "DEBIT_NOTE") = None,
    action: Choice("Audit action", "CREATE", "PAYMENT_RECORDED", "APPLIED", "CANCEL", "UPDATE") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the audit trail of invoices, credit notes and debit notes, newest first: what was done (issued, payment
    recorded, credit note applied, cancelled), the amount, who did it, their role and when. Each entry also has
    document_number (read from the description), created_on and days_ago, and the note has page_totals (counts by action,
    document type and person, and the payments recorded with their amount) for this page only. It cannot be filtered by
    document, so to find one document's entries narrow by date and action and match document_number. Use for "who recorded
    the payment on invoice X" or "what changed on invoices this week"."""
    return await call(config, "/orders/invoices/audit-logs", dict(
            entity_type=entity_type, action=action, date_from=date_from, date_to=date_to, skip=skip,
            limit=limit or DEFAULT_PAGE), fields=INVOICE_AUDIT_FIELDS, enrich=add_invoice_audit_figures)


@partner_tool(module="PRT004")
async def list_available_credit_notes(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_invoices")):
    """Lists the credit notes that could pay one invoice: number, amount, when issued, the reason and can_apply (a note is
    spent whole, so can_apply is false when it is more than the invoice's balance). The note totals how many can be
    applied and their value. Use for "can a credit note be used on invoice X". Needs the invoice id from list_invoices."""
    return await call(config, "/orders/invoices/{invoice_id}/available-credit-notes", dict(invoice_id=invoice_id),
                      fields=AVAILABLE_CREDIT_NOTE_FIELDS, enrich=add_available_credit_note_figures)


# ---- credit notes ----------------------------------------------------------------------------------
@partner_tool(module="PRT004")
async def get_credit_note_summary(
    config: RunnableConfig,
    view: Choice("received = notes the partner received, issued = notes the partner issued", *NOTE_VIEW) = None,
):
    """Returns the number and total value of credit notes. The backend's two figures count every note, cancelled ones
    included, so this also reads the notes and adds by_status (count and value per status: Issued, Applied, Cancelled),
    active_count and active_value (not cancelled), and available_count and available_value (Issued notes: credit not yet
    spent). Use for "how many credit notes" or "how much unspent credit is there". To see the notes use
    list_credit_notes."""
    first = await call(config, "/credit-notes/summary", dict(view=view), record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, _failed = await scan_orders(config, "/credit-notes/", dict(view=view), fields=CREDIT_NOTE_SCAN_FIELDS)
    if scan is None:
        body["note"]["split"] = "the notes could not be read, so the split by status is not here"
        return _result(body)
    complete_credit_note_summary(body["data"], scan.rows)
    body["note"].update(scan.note())
    return _result(body)


@partner_tool(module="PRT004")
async def list_credit_notes(
    config: RunnableConfig,
    view: Choice("received or issued by the partner", *NOTE_VIEW) = None,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    search: Text("Part of a credit note number, dealer name, invoice number, return number or reason") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists credit notes, one page (25 unless you pass a limit, at most 100, with the total), each with number, return,
    invoice, dealer, reason, amounts, status, dates, the invoice it was spent on, its lines, and is_available (Issued, not
    yet spent), days_since_issued, days_to_apply and item_count. The note has page_totals (count, value, available value,
    by status) for this page only. status 'Applied' shows as 'Approved' in status_label. search makes the tool read every
    note and filter here, so the total is exact. Use for "credit notes issued to dealers" or "credit notes for dealer X".
    For one return's note use get_credit_note_by_return; for counts use get_credit_note_summary."""
    if search:
        scan, failure = await scan_orders(config, "/credit-notes/", dict(view=view, status=status),
                                          fields=[f for f in PARTNER_CREDIT_NOTE_FIELDS if f not in ("is_available", "days_since_issued", "days_to_apply", "item_count")])
        if failure:
            return failure
        kept = [r for r in scan.rows if _has(r, search, "credit_note_number", "dealer_name", "invoice_number", "return_number", "reason")]
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_CREDIT_NOTE_FIELDS, add_credit_note_list_figures, note=scan.note())
    return await call(config, "/credit-notes/", dict(view=view, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_CREDIT_NOTE_FIELDS, enrich=add_credit_note_list_figures)


@partner_tool(module="PRT004")
async def get_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_credit_notes")):
    """Returns the full detail of one credit note: lines, reason, amounts, status, dates, the return it came from and the
    invoice it was spent on, plus is_available, days_since_issued, days_to_apply and item_count. Use for "what is on
    credit note X". Needs the credit note id from list_credit_notes."""
    return await call(config, "/credit-notes/{credit_note_id}", dict(credit_note_id=credit_note_id),
                      fields=PARTNER_CREDIT_NOTE_FIELDS, enrich=add_credit_note_figures, record=True)


@partner_tool(module="PRT004")
async def get_credit_note_by_return(config: RunnableConfig, return_id: Required("Return id as shown in the returns list")):
    """Returns the credit note tied to one return, with lines, amount and the invoice it was spent on, plus is_available
    and days_since_issued. Empty data means no credit note exists for that return yet. Use for "which credit note was
    issued for return X". Needs the return id."""
    return await call(config, "/credit-notes/by-return/{return_id}", dict(return_id=return_id),
                      fields=PARTNER_CREDIT_NOTE_FIELDS, enrich=add_credit_note_figures, record=True)


# ---- debit notes -----------------------------------------------------------------------------------
@partner_tool(module="PRT004")
async def get_debit_note_summary(
    config: RunnableConfig,
    view: Choice("received or issued by the partner", *NOTE_VIEW) = None,
):
    """Returns the number and total value of debit notes. The backend's two figures cover every note, so this also reads
    the notes and adds by_status (count and value per status: Issued, Partially Paid, Paid), unpaid_count,
    outstanding_value (still owed) and paid_value. Use for "how many debit notes" or "how much is owed on debit notes".
    To see the notes use list_debit_notes."""
    first = await call(config, "/debit-notes/summary", dict(view=view), record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, _failed = await scan_orders(config, "/debit-notes/", dict(view=view), fields=DEBIT_NOTE_SCAN_FIELDS)
    if scan is None:
        body["note"]["split"] = "the notes could not be read, so the split by status is not here"
        return _result(body)
    complete_debit_note_summary(body["data"], scan.rows)
    body["note"].update(scan.note())
    return _result(body)


@partner_tool(module="PRT004")
async def list_debit_notes(
    config: RunnableConfig,
    view: Choice("received or issued by the partner", *NOTE_VIEW) = None,
    status: Text("Debit note status: Issued, Partially Paid or Paid") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    search: Text("Part of a debit note number, dealer name, invoice number or reason") = None,
    unpaid_only: Flag("Only debit notes with a balance still owed") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists debit notes, one page (25 unless you pass a limit, at most 100, with the total), each with number, invoice,
    dealer, reason, amounts (total, paid, balance), status, issue date and worked-out figures: is_unpaid,
    days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on and payment_modes. The note has
    page_totals (count, value, paid, outstanding, by status) for this page only. search and unpaid_only make the tool read
    every matching note and filter here, so the total is exact. Use for "debit notes on invoice X" or "which debit notes
    are unpaid". For counts use get_debit_note_summary."""
    if search or unpaid_only:
        scan, failure = await scan_orders(config, "/debit-notes/", dict(view=view, status=status, invoice_id=invoice_id),
                                          fields=[*PARTNER_DEBIT_NOTE_FIELDS[:-7], ("payments", ["payment_date", "created_at", "payment_mode"])])
        if failure:
            return failure
        kept = []
        for r in scan.rows:
            if not _has(r, search, "debit_note_number", "dealer_name", "invoice_number", "reason"):
                continue
            if unpaid_only and not (float(r.get("balance_amount") or 0) > 0.005 and str(r.get("status")) != "Paid"):
                continue
            kept.append(r)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              PARTNER_DEBIT_NOTE_LIST_FIELDS, add_debit_note_list_figures, note=scan.note())
    return await call(config, "/debit-notes/", dict(view=view, status=status, invoice_id=invoice_id, skip=skip,
                                                     limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_DEBIT_NOTE_LIST_FIELDS, enrich=add_debit_note_list_figures)


@partner_tool(module="PRT004")
async def get_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_debit_notes")):
    """Returns the full detail of one debit note: number, invoice, dealer, reason, particulars, amounts, status, the
    payments received, plus is_unpaid, days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on and
    payment_modes. Use for "what is on debit note X" or "has debit note X been paid". Needs the debit note id from
    list_debit_notes."""
    return await call(config, "/debit-notes/{debit_note_id}", dict(debit_note_id=debit_note_id),
                      fields=PARTNER_DEBIT_NOTE_FIELDS, enrich=add_debit_note_figures, record=True)
