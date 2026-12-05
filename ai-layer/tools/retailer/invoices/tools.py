"""Retailer invoicing (RET004): invoices (order_service/invoice_router.py), credit notes and debit notes.

A retailer BUYS from its parent (dealer, sub-dealer or partner) and SELLS to farmers, but the list and summary routes only
ever return the documents it RECEIVED: invoice_repository._scope_query pins a retailer to dealer_id = itself, and the
credit-note and debit-note services treat a retailer as a pure receiver, so `view` is ignored and is not exposed. The invoices
the retailer raised to farmers are in no list; they are reachable by id or by order and their money is in the invoice
analytics (RET005). Every row therefore carries a worked-out `direction`, `counterparty_name`, `counterparty_code` and
`counterparty_type` (the supplier for a received row, the buyer for an issued one); see retailer_invoices_metrics.py, which
reuses the partner arithmetic. The seller fields the partner tools dropped as empty ARE filled for a retailer's list.

The backend's debit-note summary returns zero for a retailer (debit_note_service get_summary), so that tool reads the notes
instead. Not exposed: the dealer_id filter, the exports (files), the writes (record a payment, issue or cancel a note),
the available-credit-notes route (issuer only, 403 for a retailer), the receiver and product pickers (issue forms) and the
financial audit log. The fields left out, and why, are in tasks/2026-12-04/retailer-invoices-ret004/.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import (Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, _fail, _result, call,
                     package_result, retailer_tool)
from tools.partner.invoices import metrics as pm
from tools.partner.orders import metrics as om
from tools.retailer.invoices import metrics as rm
from tools.retailer.invoices import totals as rt
from tools.retailer.invoices.scan import scan_list

ROLES = ("Retailer Admin", "Retailer")

# Rows a list tool asks for when the model gives no limit (the backend's own default is 10, 20 for the notes).
DEFAULT_PAGE = 25
_INV = "/orders/invoices/list"


def _has(row: dict[str, Any], text: str | None, *keys: str) -> bool:
    needle = (text or "").strip().lower()
    return not needle or any(needle in str(row.get(k) or "").lower() for k in keys)


def _page(rows: list, skip, limit) -> list:
    first = skip or 0
    return rows[first:first + (limit or DEFAULT_PAGE)]


# ---- invoices -------------------------------------------------------------------------------------
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts of the invoices my supplier (dealer, sub-dealer or partner) raised to the retailer, by status: total, issued,
    paid, partially paid and overdue, plus the cash paid. Already worked out: unpaid (issued + partially paid + overdue),
    paid_pct, overdue_pct and each status's share. Invoices the retailer raised to farmers are not counted. The backend flags
    an invoice overdue once a day, so one just past its due date can still count as issued. For the amounts owed use
    get_retailer_invoice_totals; for the whole money position use get_retailer_account_position. To see the invoices use
    list_retailer_invoices."""
    return await call(config, "/orders/invoices/summary", dict(date_from=date_from, date_to=date_to),
                      enrich=rm.add_invoice_summary_figures, record=True)


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_invoices(
    config: RunnableConfig,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    payment_mode: Choice("Payment mode", "NEFT", "RTGS", "Cheque", "DD", "Cash", "UPI", "Credit",
                         "Bank Transfer") = None,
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
    """Lists the invoices my supplier raised to the retailer, one page (newest first, 25 unless you pass a limit, at most 100,
    with the total), each with number, order, dates, amounts (total, paid, credited, balance), status and worked-out figures:
    direction (always received, the list holds only what I owe), counterparty_name, counterparty_code and counterparty_type
    (the supplier and its tier), is_unpaid, is_past_due, days_overdue, days_to_due, aging_bucket, paid_pct, payment_count,
    last_payment_on, payment_modes and days_to_pay. The note has page_totals (invoices, total, outstanding, past due, by
    status) for this page only. unpaid_only, past_due_only and due_within_days make the tool read every matching invoice and
    filter here, so the total is exact. Use for "my unpaid invoices", "what do I owe my dealer" or "what falls due this week".
    When more match than are shown, ask for a bigger limit or the next skip before listing "all" of them. Invoices I raised
    to farmers are not listed. For counts use get_retailer_invoice_summary; for sums use get_retailer_invoice_totals."""
    if unpaid_only or past_due_only or due_within_days is not None:
        scan, failure = await scan_list(config, _INV, dict(
                status=status, search=search, payment_mode=payment_mode, date_from=date_from, date_to=date_to,
                sort_by=sort_by, sort_dir=sort_dir), fields=rm.RETAILER_INVOICE_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            probe = dict(row)
            pm.add_invoice_flags(probe, today)
            if unpaid_only and not probe["is_unpaid"]:
                continue
            if past_due_only and not probe["is_past_due"]:
                continue
            if due_within_days is not None and not (probe["is_unpaid"] and not probe["is_past_due"]
                                                    and probe["days_to_due"] is not None
                                                    and probe["days_to_due"] <= due_within_days):
                continue
            kept.append(row)
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, scan.source,
                              rm.RETAILER_INVOICE_LIST_FIELDS, rm.add_invoice_list_figures, note=scan.note())
    return await call(config, _INV, dict(
            status=status, search=search, payment_mode=payment_mode, date_from=date_from, date_to=date_to,
            sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=rm.RETAILER_INVOICE_LIST_FIELDS, enrich=rm.add_invoice_list_figures)


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_retailer_invoices")):
    """Full detail of one invoice (one the supplier raised to me, or one I raised to a farmer): lines (billed quantity,
    rate, GST), amounts, the payments, the credit notes applied, the seller, and the retailer's credit position. Already
    worked out: direction, counterparty_name, i_owe_this / owed_to_me, is_unpaid, is_past_due, days_overdue, days_to_due,
    aging_bucket, paid_pct, payment_count, last_payment_on, payment_modes, days_to_pay, and from the lines qty_ordered,
    qty_billed, has_short_billing and line_count. Use for "show invoice X in full", "how much of it is paid" or "how late is
    it". Needs the invoice id from list_retailer_invoices. For the invoice of an order use get_retailer_invoice_by_order."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id),
                      fields=rm.RETAILER_INVOICE_DETAIL_FIELDS, enrich=rm.add_invoice_detail_figures, record=True)


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """The invoice raised against one order: number, dates, amounts, lines, payments and the same worked-out figures as
    get_retailer_invoice (direction, is_past_due, days_overdue, paid_pct, has_short_billing and so on). The backend does not
    name the seller on this route, so counterparty_name is empty for an invoice I received; list_retailer_invoices or
    get_retailer_invoice name it. Use for "which invoice belongs to order X" or "has order X been paid". Needs the order id
    from list_retailer_orders (the order_id, not the order number). To browse invoices use list_retailer_invoices."""
    return await call(config, "/orders/invoices/by-order/{order_id}", dict(order_id=order_id),
                      fields=rm.RETAILER_INVOICE_BY_ORDER_FIELDS, enrich=rm.add_invoice_detail_figures, record=True)


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the invoices my supplier raised to the retailer in a period (invoice dates), not one page: invoiced,
    average invoice value, tax, discount, paid in cash, settled by credit notes and collection rate; unpaid count and
    outstanding (what I owe); past due (count, amount, oldest days overdue, how many the backend has not flagged overdue
    yet); outstanding by age from the due date; by status, by month, by payment mode, average days to pay; and
    by_counterparty (each supplier with what I owe it, past due and longest overdue). Give compare_from and compare_to for
    an earlier period and the change. With no dates it covers every invoice. Use for "how much do I owe my dealer", "how
    much is overdue", "which supplier do I owe most" or "invoiced this month against last". Invoices I raised to farmers are
    not here (use get_retailer_invoice_analytics). If the note says scan.complete is false, only the newest invoices were
    read and the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    args = dict(date_from=date_from, date_to=date_to, status=status)
    scan, failure = await scan_list(config, _INV, args, fields=rm.RETAILER_INVOICE_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"scope": {k: v for k, v in args.items() if v},
                            "direction": "received: invoices my supplier raised to me (what I owe)",
                            **rt.summarise_retailer_invoices(scan.rows)}
    note = scan.note()
    if compare_from:
        earlier, failure = await scan_list(config, _INV, {**args, "date_from": compare_from, "date_to": compare_to},
                                           fields=rm.RETAILER_INVOICE_SCAN_FIELDS)
        if failure:
            return failure
        before = rt.summarise_retailer_invoices(earlier.rows)
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **rt.compare_periods(data, before)}
        note["earlier_scan"] = earlier.note()["scan"]
    return package_result({"data": data}, scan.source, record=True, note=note)


# ---- the money position ---------------------------------------------------------------------------
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_account_position(config: RunnableConfig):
    """The retailer's whole money position today in one answer: what I owe (outstanding invoices from my supplier, how much
    of that is past due, plus unpaid debit notes, and the total payable), the credit notes I have not spent yet, the payable
    after that credit, and what farmers owe me (receivables on the invoices I raised to farmers, from the invoice analytics).
    Reads every invoice and note, not one page. Use for "how much do I owe in total", "what is my net position" or "what do
    I owe and what am I owed". If the note says a scan is incomplete the figures are partial; owed_to_me_by_farmers is empty
    when the analytics could not be read."""
    inv, failure = await scan_list(config, _INV, {}, fields=rm.RETAILER_INVOICE_SCAN_FIELDS)
    if failure:
        return failure
    cns, failure = await scan_list(config, "/credit-notes/", {}, fields=rm.RETAILER_CREDIT_NOTE_SCAN_FIELDS)
    if failure:
        return failure
    dns, failure = await scan_list(config, "/debit-notes/", {}, fields=rm.RETAILER_DEBIT_NOTE_SCAN_FIELDS)
    if failure:
        return failure
    receivables, why = None, None
    reply = await call(config, "/orders/invoices/analytics", {}, record=True,
                       fields=[("receivables_vs_payables", ["receivables", "payables"])])
    body = json.loads(reply[0])
    rvp = body.get("data", {}).get("receivables_vs_payables") if body.get("ok") and isinstance(body.get("data"), dict) else None
    if isinstance(rvp, dict):
        receivables = rvp.get("receivables")
    else:
        why = "the invoice analytics could not be read, so what farmers owe me is not here"
    data = rt.position(rt.summarise_retailer_invoices(inv.rows), rt.note_totals(cns.rows, dns.rows), receivables)
    note = {"scan_invoices": inv.note()["scan"], "scan_credit_notes": cns.note()["scan"],
            "scan_debit_notes": dns.note()["scan"],
            "owed_to_me_by_farmers": "unpaid balance of the invoices I raised to farmers, as of today"}
    if why:
        note["warning"] = why
    return package_result({"data": data}, inv.source, record=True, note=note)


# ---- credit notes ---------------------------------------------------------------------------------
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note_summary(config: RunnableConfig):
    """The number and total value of the credit notes the retailer received. The backend's two figures count every note,
    cancelled ones included, so this also reads the notes and adds by_status (count and value per status: Issued, Applied,
    Cancelled), active_count and active_value (not cancelled), and available_count and available_value (Issued notes: credit
    not yet spent). Use for "how many credit notes do I have" or "how much unspent credit". For the notes themselves use
    list_retailer_credit_notes."""
    first = await call(config, "/credit-notes/summary", record=True)
    body = json.loads(first[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return first
    scan, _failed = await scan_list(config, "/credit-notes/", {}, fields=rm.RETAILER_CREDIT_NOTE_SCAN_FIELDS)
    if scan is None:
        body["note"]["split"] = "the notes could not be read, so the split by status is not here"
        return _result(body)
    pm.complete_credit_note_summary(body["data"], scan.rows)
    body["note"].update(scan.note())
    return _result(body)


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_credit_notes(
    config: RunnableConfig,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    search: Text("Part of a credit note number, supplier name, invoice number, return number or reason") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the credit notes the retailer received, one page (25 unless you pass a limit, at most 100, with the total), each
    with number, return, invoice, reason, amounts, status, dates, the invoice it was spent on, its lines, and direction,
    counterparty_name (the supplier that issued it), counterparty_type, is_available (Issued, not yet spent),
    days_since_issued, days_to_apply and item_count. The note has page_totals (count, value, available value, by status) for
    this page only. status 'Applied' shows as 'Approved' in status_label. search makes the tool read every note and filter
    here, so the total is exact. Use for "my credit notes" or "which credit notes are still unapplied". For totals use
    get_retailer_credit_note_summary; for one return's note use get_retailer_credit_note_by_return."""
    if search:
        scan, failure = await scan_list(config, "/credit-notes/", dict(status=status), fields=rm.CN_SEARCH_FIELDS)
        if failure:
            return failure
        kept = [r for r in scan.rows if _has(r, search, "credit_note_number", "issuer_name", "invoice_number",
                                              "return_number", "reason")]
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, scan.source,
                              rm.RETAILER_CREDIT_NOTE_FIELDS, rm.add_credit_note_list_figures, note=scan.note())
    return await call(config, "/credit-notes/", dict(status=status, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=rm.RETAILER_CREDIT_NOTE_FIELDS, enrich=rm.add_credit_note_list_figures)


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_retailer_credit_notes")):
    """Full detail of one credit note: lines, reason, amounts, status, dates, the return it came from and the invoice it was
    spent on, plus direction, counterparty_name (the issuer), is_available, days_since_issued, days_to_apply and item_count.
    Use for "show this credit note". Needs the credit note id from list_retailer_credit_notes."""
    return await call(config, "/credit-notes/{credit_note_id}", dict(credit_note_id=credit_note_id),
                      fields=rm.RETAILER_CREDIT_NOTE_FIELDS, enrich=rm.add_credit_note_figures, record=True)


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note_by_return(config: RunnableConfig, return_id: Required("Return id as shown in list_retailer_returns")):
    """The credit note tied to one return, with lines, amount and the invoice it was spent on, plus direction, is_available
    and days_since_issued. Empty data means no credit note exists for that return yet. Use for "did I get a credit note for
    return X". Needs the return id from list_retailer_returns."""
    return await call(config, "/credit-notes/by-return/{return_id}", dict(return_id=return_id),
                      fields=rm.RETAILER_CREDIT_NOTE_FIELDS, enrich=rm.add_credit_note_figures, record=True)


# ---- debit notes ----------------------------------------------------------------------------------
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_debit_note_summary(config: RunnableConfig):
    """The number and total value of the debit notes the retailer received, with by_status (count and value per status:
    Issued, Partially Paid, Paid), unpaid_count, outstanding_value (still owed) and paid_value. The backend's own summary
    route always answers zero for a retailer, so this reads every debit note instead. Use for "how many debit notes do I
    have" or "how much do I owe on debit notes". For the notes themselves use list_retailer_debit_notes."""
    scan, failure = await scan_list(config, "/debit-notes/", {}, fields=rm.RETAILER_DEBIT_NOTE_SCAN_FIELDS)
    if failure:
        return failure
    data: dict[str, Any] = {"total_count": scan.total,
                            "total_value": round(sum(om._money(r.get("total_amount")) for r in scan.rows), 2)}
    pm.complete_debit_note_summary(data, scan.rows)
    return package_result({"data": data}, scan.source, record=True,
                          note={**scan.note(), "basis": "worked out from the debit notes, because the backend summary "
                                                        "returns zero for a retailer"})


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_debit_notes(
    config: RunnableConfig,
    status: Text("Debit note status: Issued, Partially Paid or Paid") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    search: Text("Part of a debit note number, supplier name, invoice number or reason") = None,
    unpaid_only: Flag("Only debit notes with a balance still owed") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the debit notes the retailer received, one page (25 unless you pass a limit, at most 100, with the total), each
    with number, invoice, reason, amounts (total, paid, balance), status, issue date and worked-out figures: direction,
    counterparty_name (the issuer), counterparty_type, is_unpaid, days_since_issued, days_outstanding, paid_pct,
    payment_count, last_payment_on and payment_modes. The note has page_totals (count, value, paid, outstanding, by status)
    for this page only. search and unpaid_only make the tool read every matching note and filter here, so the total is
    exact. A list filtered by invoice has no payment lines or issuer type, so those figures are empty. Use for "my debit
    notes" or "debit notes on invoice X". For counts use get_retailer_debit_note_summary."""
    if search or unpaid_only:
        scan, failure = await scan_list(config, "/debit-notes/", dict(status=status, invoice_id=invoice_id),
                                        fields=rm.DN_SEARCH_FIELDS)
        if failure:
            return failure
        kept = []
        for r in scan.rows:
            if not _has(r, search, "debit_note_number", "issuer_name", "invoice_number", "reason"):
                continue
            if unpaid_only and not (om._money(r.get("balance_amount")) > 0.005 and str(r.get("status")) != "Paid"):
                continue
            kept.append(r)
        return package_result({"data": _page(kept, skip, limit), "total": len(kept)}, scan.source,
                              rm.RETAILER_DEBIT_NOTE_LIST_FIELDS, rm.add_debit_note_list_figures, note=scan.note())
    return await call(config, "/debit-notes/", dict(status=status, invoice_id=invoice_id, skip=skip,
                                                     limit=limit or DEFAULT_PAGE),
                      fields=rm.RETAILER_DEBIT_NOTE_LIST_FIELDS, enrich=rm.add_debit_note_list_figures)


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_retailer_debit_notes")):
    """Full detail of one debit note: number, invoice, reason, particulars, amounts, status, the payments, plus direction,
    counterparty_name (the issuer), is_unpaid, days_since_issued, days_outstanding, paid_pct, payment_count, last_payment_on
    and payment_modes. Use for "show this debit note" or "has debit note X been paid". Needs the debit note id from
    list_retailer_debit_notes."""
    return await call(config, "/debit-notes/{debit_note_id}", dict(debit_note_id=debit_note_id),
                      fields=rm.RETAILER_DEBIT_NOTE_FIELDS, enrich=rm.add_debit_note_figures, record=True)
