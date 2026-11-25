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
    """List the retailer's returns: the ones it raised to its supplier and the ones farmers raised
    to it. Use to find returns by status or reason, for example submitted returns waiting for the
    retailer's approval."""
    return await call(config, "/returns/list-returns", locals())


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_retailer_returns")):
    """Full detail of one return: items, batches, quantities, reason, mode (credit note,
    replacement), status history. Needs the return id."""
    return await call(config, "/returns/get-return/{return_id}", locals())


@retailer_tool(module="RET008", roles=ROLES)
async def list_retailer_returnable_orders(config: RunnableConfig):
    """The retailer's delivered orders, each with its products and batches (batch number, expiry
    date, quantity left, whether the batch is already expired). Use for "which orders can I return"
    or "which of my delivered batches have expired"."""
    return await call(config, "/returns/orders")


@retailer_tool(module="RET008", roles=ROLES)
async def get_retailer_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_retailer_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """All products of one delivered order with batches, quantities, prices and the return already
    raised against it, if any. Pass return_reason EXPIRED to see only the expired products.
    Needs the order id."""
    return await call(config, "/returns/orders/{order_id}", locals())
