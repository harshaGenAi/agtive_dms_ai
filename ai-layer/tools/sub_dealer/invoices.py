"""Sub-Dealer invoicing (SDL008): invoices (order_service/invoice_router.py), credit notes
(credit_note_service/router.py) and debit notes (debit_note_service/router.py).

A sub-dealer is on both sides: it RECEIVES invoices from its parent and ISSUES invoices to its
retailers (invoice_repository.py:279 ORs both, `view` narrows to one). Roles: none of these GET routes
has a role check (access is by org), so both Sub-Dealer roles are listed. The `dealer_id` filter is
not exposed (see orders.py).

Not exposed: /orders/invoices/audit-logs (scoped by actor, not entity); /export routes and the
credit/debit note PDF routes (downloads); /credit-notes/receivers, /products, /returns and
/debit-notes/receivers (create-form pickers); /credit-notes/by-return/{id}; all POST routes (record
payment, issue or cancel a note). Invoice analytics is under Reports (SDL005).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, sub_dealer_tool

VIEW = "received = invoices from my parent that I owe, issued = invoices I raised to my retailers"
NOTE_VIEW = "received = notes from my parent, issued = notes I issued to my retailers"
BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_invoice_summary(
    config: RunnableConfig,
    view: Choice(VIEW, "received", "issued") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Counts and amounts of the sub-dealer's invoices by status (issued, paid, partially paid,
    overdue). Use for "how much do I owe my parent" or "how many retailer invoices are overdue".
    Choose received (from my parent) or issued (to my retailers). For the invoices themselves use
    list_sub_dealer_invoices."""
    return await call(config, "/orders/invoices/summary", dict(view=view, date_from=date_from, date_to=date_to))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def list_sub_dealer_invoices(
    config: RunnableConfig,
    view: Choice(VIEW, "received", "issued") = None,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    payment_mode: Choice("Payment mode", "NEFT", "RTGS", "Cheque", "DD", "Cash", "UPI", "Credit",
                         "Bank Transfer") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's invoices with number, party, amount and status. Use for "my unpaid
    invoices" or "overdue invoices" (status over_due). Choose received (from my parent) or issued
    (to my retailers); filter by status, payment mode or dates. For totals use
    get_sub_dealer_invoice_summary."""
    return await call(config, "/orders/invoices/list", dict(
            view=view, status=status, search=search, payment_mode=payment_mode, date_from=date_from,
            date_to=date_to, sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_sub_dealer_invoices")):
    """Full detail of one invoice: lines, taxes, amount, paid, balance and payment history. Needs the
    invoice id from list_sub_dealer_invoices. Use for "show invoice X". If you only have the order,
    use get_sub_dealer_invoice_by_order."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """The invoice raised against one order, with invoice number, party, amount and status. Needs the
    order id from list_sub_dealer_orders. Use for "the invoice for order X". If you already have the
    invoice id use get_sub_dealer_invoice."""
    return await call(config, "/orders/invoices/by-order/{order_id}", dict(order_id=order_id))


# ---- credit notes ----
@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_credit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """Counts and total value of the sub-dealer's credit notes. Choose received (from my parent) or
    issued (to my retailers). Use for "how many credit notes do I have". To see the credit notes use
    list_sub_dealer_credit_notes."""
    return await call(config, "/credit-notes/summary", dict(view=view))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def list_sub_dealer_credit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's credit notes with number, linked return and invoice, status and amount.
    Use for "my credit notes" or "applied credit notes". Choose received (from my parent) or issued
    (to my retailers); filter by status. For totals use get_sub_dealer_credit_note_summary."""
    return await call(config, "/credit-notes/", dict(view=view, status=status, skip=skip, limit=limit))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_sub_dealer_credit_notes")):
    """Full detail of one credit note: items, amount, linked return and the invoice it was applied to.
    Needs the credit note id from list_sub_dealer_credit_notes. Use for "show credit note X"."""
    return await call(config, "/credit-notes/{credit_note_id}", dict(credit_note_id=credit_note_id))


# ---- debit notes ----
@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_debit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """Counts and total value of the sub-dealer's debit notes. Choose received (from my parent) or
    issued (to my retailers). Use for "how many debit notes do I have". To see the debit notes use
    list_sub_dealer_debit_notes."""
    return await call(config, "/debit-notes/summary", dict(view=view))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def list_sub_dealer_debit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Text("Debit note status as shown in get_sub_dealer_debit_note_summary") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's debit notes with number, linked invoice, status and amount, optionally for
    one invoice. Use for "my debit notes". Choose received (from my parent) or issued (to my
    retailers). For totals use get_sub_dealer_debit_note_summary."""
    return await call(config, "/debit-notes/", dict(view=view, status=status, invoice_id=invoice_id, skip=skip, limit=limit))


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_sub_dealer_debit_notes")):
    """Full detail of one debit note: number, linked invoice, parties, status and amount. Needs the
    debit note id from list_sub_dealer_debit_notes. Use for "show debit note X"."""
    return await call(config, "/debit-notes/{debit_note_id}", dict(debit_note_id=debit_note_id))
