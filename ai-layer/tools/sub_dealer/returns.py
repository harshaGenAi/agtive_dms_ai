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
    """List the sub-dealer's returns, raised to its parent or raised by its retailers, with number,
    type, reason, mode and status. Use for "my returns" or "submitted returns waiting for my
    approval". Filter by status, reason or dates. For one return use get_sub_dealer_return."""
    return await call(config, "/returns/list-returns", dict(
            search=search, status=status, return_reason=return_reason, date_from=date_from, date_to=date_to,
            skip=skip, limit=limit))


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def get_sub_dealer_return(config: RunnableConfig, return_id: Required("Return id as shown in list_sub_dealer_returns")):
    """Full detail of one return: items, batches, quantities, reason, mode (credit note or
    replacement), status history and any credit note. Needs the return id from
    list_sub_dealer_returns. Use for "show return X"."""
    return await call(config, "/returns/get-return/{return_id}", dict(return_id=return_id))


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def list_sub_dealer_returnable_orders(config: RunnableConfig):
    """The sub-dealer's delivered orders with their products and batches (batch number, expiry date,
    quantity left, whether expired). Use for "which orders can I return" or "which delivered batches
    have expired". For existing returns use list_sub_dealer_returns."""
    return await call(config, "/returns/orders")


@sub_dealer_tool(module="SDL011", roles=BOTH)
async def get_sub_dealer_returnable_order(
    config: RunnableConfig,
    order_id: Required("Order id as shown in list_sub_dealer_returnable_orders"),
    return_reason: Choice("EXPIRED keeps only products with a batch already past its expiry date; "
                          "OTHER shows everything", "EXPIRED", "OTHER") = None,
):
    """All products of one delivered order with batches, quantities, prices and any return already
    raised against it. Needs the order id from list_sub_dealer_returnable_orders. Pass return_reason
    EXPIRED to see only expired products."""
    return await call(config, "/returns/orders/{order_id}", dict(order_id=order_id, return_reason=return_reason))
