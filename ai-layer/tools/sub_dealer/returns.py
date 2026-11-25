"""Sub-Dealer returns (SDL011): returns_service/router.py.

A requester sees the returns it raised; an approver sees the returns raised against it. A sub-dealer
is both: it returns goods to its parent and approves returns from its retailers. get-return checks
the caller is the requester or the approver (returns_service/service.py:377). Roles: no role check on
these GET routes, so both Sub-Dealer roles are listed.

Not exposed: /returns/warehouses and /products (create-form pickers). /orders and /orders/{id} ARE exposed as returnable-orders reads (scoped to the caller);
/{id}/export and /export (downloads); /returns/audit-logs; /partner/{id} and /dealer/{id} category
coverage (login-only with a caller-supplied id); the /influencer/... routes; all POST/PUT/DELETE
routes (create, update, approve, reject, complete, evidence upload). Credit notes raised for returns
are under Invoice Management (SDL008).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Required, Skip, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def list_sub_dealer_returns(
    config: RunnableConfig,
    search: Text("Return number") = None,
    status: Choice("Return status", "DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "COMPLETED", "CANCELLED") = None,
    return_reason: Choice("Return reason", "EXPIRED", "DAMAGED", "OTHER") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the sub-dealer's returns: the ones it raised to its parent and the ones its retailers
    raised to it. Use to find returns by status or reason, for example submitted returns waiting for
    the sub-dealer's approval."""
    return await call(config, "/returns/list-returns", locals())


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def get_sub_dealer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_sub_dealer_returns")):
    """Full detail of one return: items, batches, quantities, reason, mode (credit note,
    replacement), status history and any credit note. Needs the return id."""
    return await call(config, "/returns/get-return/{return_id}", locals())


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def list_sub_dealer_returnable_orders(config: RunnableConfig):
    """The sub-dealer's delivered orders, each with its products and batches (batch number,
    expiry date, quantity left, whether the batch is already expired). Use for "which orders can I
    return" or "which of my delivered batches have expired"."""
    return await call(config, "/returns/orders")


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def get_sub_dealer_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_sub_dealer_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """All products of one delivered order with batches, quantities, prices and the return already
    raised against it, if any. Pass return_reason EXPIRED to see only the expired products.
    Needs the order id."""
    return await call(config, "/returns/orders/{order_id}", locals())
