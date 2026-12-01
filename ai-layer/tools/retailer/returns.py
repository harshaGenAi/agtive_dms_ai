"""Retailer returns (RET008): returns_service/router.py.

A retailer has two roles here: the returns it raised to its parent, and the returns farmers raised
to it (the backend list includes both). get-return checks the caller is the requester or the
approver (returns service.get_return).

Not exposed: warehouses and products-by-warehouse (create-form pickers); orders-for-return IS exposed (scoped to the caller),
export (binary), the category-coverage routes that take a partner or dealer id from the caller,
the influencer routes, and create/update/resubmit/approve/reject/attachments (writes).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET008", roles=ROLES)
async def list_retailer_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED",
                   "CANCELLED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the retailer's returns, both those it raised to its supplier and those farmers raised to it: number, type, reason, mode, status and dates, one page with the total. Use for "my submitted returns" or "returns waiting for my approval". For one return use get_retailer_return."""
    return await call(config, "/returns/list-returns", dict(
            search=search, status=status, return_reason=return_reason, date_from=date_from, date_to=date_to,
            skip=skip, limit=limit))


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_retailer_returns")):
    """Returns the full detail of one return: items, batches, quantities, reason, mode (credit note or replacement) and status history. Use for "what happened to this return". Needs the return id from list_retailer_returns. For its credit note use get_retailer_credit_note_by_return."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id))


@retailer_tool(module="RET008", roles=ROLES)
async def list_retailer_returnable_orders(config: RunnableConfig):
    """Returns the retailer's delivered orders, each with its products and batches: batch number, expiry date, quantity left and whether the batch is already expired. Use for "which orders can I return" or "which delivered batches have expired". For existing returns use list_retailer_returns."""
    return await call(config, "/returns/orders")


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_retailer_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """Returns all products of one delivered order with batches, quantities, prices and any return already raised against it. Pass return_reason EXPIRED to see only expired products. Needs the order id from list_retailer_returnable_orders. For order detail unrelated to returns use get_retailer_order."""
    return await call(config, "/returns/orders/{order_id}", dict(order_id=order_id, return_reason=return_reason))
