"""Dealer invoicing (DLR009): invoices (order_service/invoice_router.py), credit notes and debit notes.

A dealer is on both sides: it RECEIVES invoices from its partner and ISSUES invoices to its
sub-dealers, so every list takes `view`. The `dealer_id` filter is not exposed (see orders.py).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, dealer_tool

VIEW = "received = invoices from my partner that I owe, issued = invoices I raised to my sub-dealers"
NOTE_VIEW = "received = notes from my partner, issued = notes I issued to my sub-dealers"


@dealer_tool(module="DLR009")
async def get_my_invoice_summary(
    config: RunnableConfig,
    view: Choice(VIEW, "received", "issued") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
):
    """Counts and amounts of the dealer's invoices by status (issued, paid, partially paid,
    overdue). Use for "how much do I owe my partner" or "which of my sub-dealers are overdue"."""
    return await call(config, "/orders/invoices/summary", locals())


@dealer_tool(module="DLR009")
async def list_my_invoices(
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
    """List the dealer's invoices with filters. Use status over_due for overdue invoices."""
    return await call(config, "/orders/invoices/list", locals())


@dealer_tool(module="DLR009")
async def get_my_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_my_invoices")):
    """Full detail of one invoice: lines, taxes, amount, paid and balance. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", locals())


@dealer_tool(module="DLR009")
async def get_my_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_my_orders")):
    """Invoices raised against one order. Needs the order id."""
    return await call(config, "/orders/invoices/by-order/{order_id}", locals())


@dealer_tool(module="DLR010")
async def get_my_invoice_analytics(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Invoice analytics for the dealer for a period: billed, collected, outstanding and overdue."""
    return await call(config, "/orders/invoices/analytics", locals())


# ---- credit notes ----
@dealer_tool(module="DLR009")
async def get_my_credit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """Counts and amounts of the dealer's credit notes by status (Issued, Applied, Cancelled)."""
    return await call(config, "/credit-notes/summary", locals())


@dealer_tool(module="DLR009")
async def list_my_credit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the dealer's credit notes with status and amount."""
    return await call(config, "/credit-notes/", locals())


@dealer_tool(module="DLR009")
async def get_my_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_my_credit_notes")):
    """Full detail of one credit note: items, amount and the invoice it was applied to. Needs the credit note id."""
    return await call(config, "/credit-notes/{credit_note_id}", locals())


# ---- debit notes ----
@dealer_tool(module="DLR009")
async def get_my_debit_note_summary(config: RunnableConfig, view: Choice(NOTE_VIEW, "received", "issued") = None):
    """Counts and amounts of the dealer's debit notes by status."""
    return await call(config, "/debit-notes/summary", locals())


@dealer_tool(module="DLR009")
async def list_my_debit_notes(
    config: RunnableConfig,
    view: Choice(NOTE_VIEW, "received", "issued") = None,
    status: Text("Debit note status as shown in get_my_debit_note_summary") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the dealer's debit notes with status and amount, optionally for one invoice."""
    return await call(config, "/debit-notes/", locals())


@dealer_tool(module="DLR009")
async def get_my_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_my_debit_notes")):
    """Full detail of one debit note. Needs the debit note id."""
    return await call(config, "/debit-notes/{debit_note_id}", locals())
