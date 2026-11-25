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
    overdue). Use for "how much do I owe my parent" or "which of my retailers are overdue"."""
    return await call(config, "/orders/invoices/summary", locals())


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
    """List the sub-dealer's invoices with filters. Use status over_due for overdue invoices."""
    return await call(config, "/orders/invoices/list", locals())


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_sub_dealer_invoices")):
    """Full detail of one invoice: lines, taxes, amount, paid, balance and payment history. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", locals())


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_sub_dealer_orders")):
    """The invoice raised against one order. Needs the order id."""
    return await call(config, "/orders/invoices/by-order/{order_id}", locals())


# ---- credit notes ----
@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_credit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """Counts and amounts of the sub-dealer's credit notes by status (Issued, Applied, Cancelled)."""
    return await call(config, "/credit-notes/summary", locals())


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def list_sub_dealer_credit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's credit notes with status and amount."""
    return await call(config, "/credit-notes/", locals())


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_sub_dealer_credit_notes")):
    """Full detail of one credit note: items, amount and the invoice it was applied to. Needs the credit note id."""
    return await call(config, "/credit-notes/{credit_note_id}", locals())


# ---- debit notes ----
@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_debit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """Counts and amounts of the sub-dealer's debit notes by status."""
    return await call(config, "/debit-notes/summary", locals())


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def list_sub_dealer_debit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Text("Debit note status as shown in get_sub_dealer_debit_note_summary") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's debit notes with status and amount, optionally for one invoice."""
    return await call(config, "/debit-notes/", locals())


@sub_dealer_tool(module="SDL008", roles=BOTH)
async def get_sub_dealer_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_sub_dealer_debit_notes")):
    """Full detail of one debit note. Needs the debit note id."""
    return await call(config, "/debit-notes/{debit_note_id}", locals())
