"""Invoice management (PRT004): invoices (order_service/invoice_router.py), credit notes
(credit_note_service) and debit notes (debit_note_service)."""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, partner_tool

NOTE_VIEW = ("received", "issued")


@partner_tool(module="PRT004")
async def get_invoice_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts and amounts of invoices by status (issued, paid, partially paid, overdue).
    Use for 'how many invoices are overdue' questions."""
    return await call(config, "/orders/invoices/summary", locals())


@partner_tool(module="PRT004")
async def list_invoices(
    config: RunnableConfig,
    status: Choice("Invoice status", "issue", "paid", "partial_paid", "over_due") = None,
    search: Text("Invoice number") = None,
    dealer_id: Text("Only invoices for this dealer id") = None,
    payment_mode: Choice("Payment mode", "NEFT", "RTGS", "Cheque", "DD", "Cash", "UPI", "Credit",
                         "Bank Transfer") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    sort_by: Text("Sort column, for example created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List invoices with filters. Use status over_due for overdue invoices, and dealer_id
    for one dealer's invoices."""
    return await call(config, "/orders/invoices/list", locals())


@partner_tool(module="PRT004")
async def get_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_invoices")):
    """Full detail of one invoice: lines, taxes, amount, paid and balance. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", locals())


@partner_tool(module="PRT004")
async def get_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_orders")):
    """Invoices raised against one order. Needs the order id."""
    return await call(config, "/orders/invoices/by-order/{order_id}", locals())


@partner_tool(module="PRT009")
async def get_invoice_analytics(
    config: RunnableConfig,
    dealer_id: Text("Only this dealer's invoices") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Invoice analytics for the partner's network for a period: billed, collected,
    outstanding and overdue. Use dealer_id to drill into one dealer."""
    return await call(config, "/orders/invoices/analytics", locals())


# ---- credit notes ----
@partner_tool(module="PRT004")
async def get_credit_note_summary(
    config: RunnableConfig,
    view: Choice("received = notes the partner received, issued = notes the partner issued", *NOTE_VIEW) = None,
):
    """Counts and amounts of credit notes by status (Issued, Applied, Cancelled)."""
    return await call(config, "/credit-notes/summary", locals())


@partner_tool(module="PRT004")
async def list_credit_notes(
    config: RunnableConfig,
    view: Choice("received or issued by the partner", *NOTE_VIEW) = None,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List credit notes with status and amount. Use for credit notes issued to dealers
    after approved returns."""
    return await call(config, "/credit-notes/", locals())


@partner_tool(module="PRT004")
async def get_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_credit_notes")):
    """Full detail of one credit note: items, amount and the invoice it was applied to.
    Needs the credit note id."""
    return await call(config, "/credit-notes/{credit_note_id}", locals())


@partner_tool(module="PRT004")
async def get_credit_note_by_return(config: RunnableConfig, return_id: Required("Return id as shown in the returns list")):
    """The credit note tied to one return, with items, amount and the invoice it was applied to.
    Empty data means no credit note exists for that return yet. Use for "which credit note was
    issued for return X". Needs the return id."""
    return await call(config, "/credit-notes/by-return/{return_id}", locals())


# ---- debit notes ----
@partner_tool(module="PRT004")
async def get_debit_note_summary(
    config: RunnableConfig,
    view: Choice("received or issued by the partner", *NOTE_VIEW) = None,
):
    """Counts and amounts of debit notes by status."""
    return await call(config, "/debit-notes/summary", locals())


@partner_tool(module="PRT004")
async def list_debit_notes(
    config: RunnableConfig,
    view: Choice("received or issued by the partner", *NOTE_VIEW) = None,
    status: Text("Debit note status as shown in get_debit_note_summary") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List debit notes with status and amount, optionally for one invoice."""
    return await call(config, "/debit-notes/", locals())


@partner_tool(module="PRT004")
async def get_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_debit_notes")):
    """Full detail of one debit note. Needs the debit note id."""
    return await call(config, "/debit-notes/{debit_note_id}", locals())
