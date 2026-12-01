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
    """Returns counts and amounts of the retailer's invoices by status: total, issued, paid, partially paid, overdue and total paid, optionally for a date range. Use for "how much do I owe my supplier" or "do I have overdue invoices". To see the invoices themselves use list_retailer_invoices."""
    return await call(config, "/orders/invoices/summary", dict(date_from=date_from, date_to=date_to))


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
    """Returns the invoices the retailer received: invoice number, order number, supplier, status, amounts and dates, one page with the total. Use for "my unpaid invoices"; status over_due gives overdue ones. For counts and totals use get_retailer_invoice_summary; for one invoice use get_retailer_invoice."""
    return await call(config, "/orders/invoices/list", dict(
            status=status, search=search, payment_mode=payment_mode, date_from=date_from, date_to=date_to,
            sort_by=sort_by, sort_dir=sort_dir, skip=skip, limit=limit))


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice(config: RunnableConfig, invoice_id: Required("Invoice id as shown in list_retailer_invoices")):
    """Returns the full detail of one invoice: lines, taxes, amount, payments, paid amount and balance. Use for "how much is left to pay on this invoice". Needs the invoice id from list_retailer_invoices; if you only have an order, use get_retailer_invoice_by_order."""
    return await call(config, "/orders/invoices/{invoice_id}", dict(invoice_id=invoice_id))


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_invoice_by_order(config: RunnableConfig, order_id: Required("Order id as shown in list_retailer_orders")):
    """Returns the invoice raised against one of the retailer's orders: invoice number, status, amounts and supplier. Use for "which invoice belongs to this order". Needs the order id from list_retailer_orders. For a search across invoices use list_retailer_invoices."""
    return await call(config, "/orders/invoices/by-order/{order_id}", dict(order_id=order_id))


# ---- credit notes ----
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note_summary(config: RunnableConfig):
    """Returns the total count and total value of the credit notes the retailer received. Use for "how many credit notes do I have" or "what is the total credit I got". To see the credit notes themselves use list_retailer_credit_notes."""
    return await call(config, "/credit-notes/summary")


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_credit_notes(
    config: RunnableConfig,
    status: Choice("Credit note status", "Issued", "Applied", "Cancelled") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the credit notes the retailer received: number, linked return and invoice, status and amount, one page with the total. Filter by status (Issued, Applied, Cancelled). Use for "my credit notes". For totals use get_retailer_credit_note_summary; for one note use get_retailer_credit_note."""
    return await call(config, "/credit-notes/", dict(status=status, skip=skip, limit=limit))


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note(config: RunnableConfig, credit_note_id: Required("Credit note id as shown in list_retailer_credit_notes")):
    """Returns the full detail of one credit note: items, amount, status and the invoice it was applied to. Use for "what is in this credit note". Needs the credit note id from list_retailer_credit_notes; for the note of a return use get_retailer_credit_note_by_return."""
    return await call(config, "/credit-notes/{credit_note_id}", dict(credit_note_id=credit_note_id))


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_credit_note_by_return(config: RunnableConfig, return_id: Required("Return id as shown in list_retailer_returns")):
    """Returns the credit note tied to one of the retailer's returns, if any: number, status, amount and linked invoice. Use for "did I get a credit note for this return". Needs the return id from list_retailer_returns. For a note you already have an id for use get_retailer_credit_note."""
    return await call(config, "/credit-notes/by-return/{return_id}", dict(return_id=return_id))


# ---- debit notes ----
@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_debit_note_summary(config: RunnableConfig):
    """Returns the total count and total value of the debit notes the retailer received. Use for "how many debit notes do I have". To see the debit notes themselves use list_retailer_debit_notes."""
    return await call(config, "/debit-notes/summary")


@retailer_tool(module="RET004", roles=ROLES)
async def list_retailer_debit_notes(
    config: RunnableConfig,
    status: Text("Debit note status as shown in get_retailer_debit_note_summary") = None,
    invoice_id: Text("Only debit notes linked to this invoice") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the debit notes the retailer received: number, linked invoice, issuer, status and amount, one page with the total. Filter by status or by one invoice. Use for "my debit notes". For totals use get_retailer_debit_note_summary; for one note use get_retailer_debit_note."""
    return await call(config, "/debit-notes/", dict(status=status, invoice_id=invoice_id, skip=skip, limit=limit))


@retailer_tool(module="RET004", roles=ROLES)
async def get_retailer_debit_note(config: RunnableConfig, debit_note_id: Required("Debit note id as shown in list_retailer_debit_notes")):
    """Returns the full detail of one debit note: number, linked invoice, issuer, status and amount. Use for "show this debit note". Needs the debit note id from list_retailer_debit_notes. For totals use get_retailer_debit_note_summary."""
    return await call(config, "/debit-notes/{debit_note_id}", dict(debit_note_id=debit_note_id))
