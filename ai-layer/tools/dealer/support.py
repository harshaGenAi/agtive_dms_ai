"""Dealer support tickets (DLR014): support_service/router.py. Visibility is by org scope (doc 19).

Not exposed: the ticket WebSocket (does not check ticket access).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, dealer_tool


@dealer_tool(module="DLR014")
async def get_my_ticket_dashboard(config: RunnableConfig):
    """Support ticket counts for the dealer by status and priority."""
    return await call(config, "/support/tickets/dashboard")


@dealer_tool(module="DLR014")
async def get_my_ticket_lookups(config: RunnableConfig):
    """The status, priority and category ids and names used by support tickets. Call this before
    filtering list_my_tickets."""
    return await call(config, "/support/tickets/lookups")


@dealer_tool(module="DLR014")
async def list_my_tickets(
    config: RunnableConfig,
    status_id: Text("Ticket status id from get_my_ticket_lookups") = None,
    priority_id: Text("Priority id from get_my_ticket_lookups") = None,
    category_id: Text("Category id from get_my_ticket_lookups") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the support tickets the dealer raised or that are assigned to it, by status, priority or category."""
    return await call(config, "/support/tickets/", locals())


@dealer_tool(module="DLR014")
async def get_my_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_tickets")):
    """One support ticket with its comments and history. Needs the ticket id."""
    return await call(config, "/support/tickets/{ticket_id}", locals())
