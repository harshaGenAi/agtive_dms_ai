"""Dealer returns (DLR007): returns_service/router.py.

A requester sees the returns it raised; an approver sees the returns raised against it. A dealer
is both: it returns goods to its partner and approves returns from its sub-dealers.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, Text, call, dealer_tool


@dealer_tool(module="DLR007")
async def list_my_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the dealer's returns: the ones it raised to its partner and the ones its sub-dealers
    raised to it. Use to find returns by status or reason, for example submitted returns waiting
    for the dealer's approval."""
    return await call(config, "/returns/list-returns", locals())


@dealer_tool(module="DLR007")
async def get_my_return(config: RunnableConfig, return_id: Required("Return id as shown in list_my_returns")):
    """Full detail of one return: items, batches, quantities, reason, mode (credit note,
    replacement) and status. Needs the return id."""
    return await call(config, "/returns/get-return/{return_id}", locals())


@dealer_tool(module="DLR007")
async def list_my_returnable_orders(config: RunnableConfig):
    """The dealer's delivered orders, each with its products and batches (batch number, expiry
    date, quantity left, whether the batch is already expired). Use for "which orders can I return"
    or "which of my delivered batches have expired"."""
    return await call(config, "/returns/orders")


@dealer_tool(module="DLR007")
async def get_my_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_my_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """All products of one delivered order with batches, quantities, prices and the return already
    raised against it, if any. Pass return_reason EXPIRED to see only the expired products.
    Needs the order id."""
    return await call(config, "/returns/orders/{order_id}", locals())
