"""Retailer invoicing (RET004): invoices (order_service/invoice_router.py), credit notes and debit notes.

A retailer only RECEIVES invoices and notes from its parent, so the `view` filter is not exposed.
The backend scopes lists by the caller's org and detail routes check ownership
(invoice_service._check_invoice_access, credit_note_service._check_access,
debit_note_service._check_access). Nothing is role-restricted for reads.

Not exposed: the dealer_id drill-down filter, export/PDF routes (binary), record-payment and
create/cancel routes (writes), the credit/debit-note receivers and product pickers (create-form
pickers for issuers) and the financial audit-log route (Partner Admin, network-wide).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice_summary(config: RunnableConfig, date_from: DateFrom = None, date_to: DateTo = None):
    """Counts and amounts of the retailer's invoices by status (issued, paid, partially paid,
    overdue). Use for "how much do I owe my supplier" or "do I have overdue invoices"."""
    return await call(config, "/orders/invoices/summary", locals())


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_invoices(
    config: RunnableConfig,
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
    """List the invoices the retailer received, with filters. Use status over_due for overdue invoices."""
    return await call(config, "/orders/invoices/list", locals())


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_retailer_invoices")):
    """Full detail of one invoice: lines, taxes, amount, payments, paid and balance. Needs the invoice id."""
    return await call(config, "/orders/invoices/{invoice_id}", locals())


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """The invoice raised against one of the retailer's orders. Needs the order id."""
    return await call(config, "/orders/invoices/by-order/{order_id}", locals())


# ---- credit notes ----
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note_summary(config: RunnableConfig):
    """Counts and amounts of the credit notes the retailer received, by status (Issued, Applied, Cancelled)."""
    return await call(config, "/credit-notes/summary")


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_credit_notes(
    config: RunnableConfig,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the credit notes the retailer received, with status and amount."""
    return await call(config, "/credit-notes/", locals())


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_retailer_credit_notes")):
    """Full detail of one credit note: items, amount and the invoice it was applied to. Needs the credit note id."""
    return await call(config, "/credit-notes/{credit_note_id}", locals())


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note_by_return(config: RunnableConfig, return_id: Required("Return id as shown in list_retailer_returns")):
    """The credit note tied to one of the retailer's returns, if any. Needs the return id."""
    return await call(config, "/credit-notes/by-return/{return_id}", locals())


# ---- debit notes ----
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_debit_note_summary(config: RunnableConfig):
    """Counts and amounts of the debit notes the retailer received, by status."""
    return await call(config, "/debit-notes/summary")


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_debit_notes(
    config: RunnableConfig,
    status: Text("Debit note status as shown in get_retailer_debit_note_summary") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the debit notes the retailer received, with status and amount, optionally for one invoice."""
    return await call(config, "/debit-notes/", locals())


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_retailer_debit_notes")):
    """Full detail of one debit note. Needs the debit note id."""
    return await call(config, "/debit-notes/{debit_note_id}", locals())
