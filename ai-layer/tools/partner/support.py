"""Support tickets (PRT015): support_service/router.py. Visibility is by org scope (doc 19).

Not exposed: the ticket WebSocket (does not check ticket access), /tickets/targets (only feeds
the raise-a-ticket form, and is for Farmer/Influencer/FPO), and all write routes (raise, reply,
assign, escalate, status, edit/delete comment, photo upload).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, partner_tool


@partner_tool(module="PRT015")
async def get_support_dashboard(config: RunnableConfig):
    """Support ticket counts for the partner by status and priority."""
    return await call(config, "/support/tickets/dashboard")


@partner_tool(module="PRT015")
async def get_support_ticket_lookups(config: RunnableConfig):
    """The status, priority and category ids and names used by support tickets. Call this
    before filtering list_support_tickets."""
    return await call(config, "/support/tickets/lookups")


@partner_tool(module="PRT015")
async def list_support_tickets(
    config: RunnableConfig,
    status_id: Text("Ticket status id from get_support_ticket_lookups") = None,
    priority_id: Text("Priority id from get_support_ticket_lookups") = None,
    category_id: Text("Category id from get_support_ticket_lookups") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List support tickets raised by or assigned to the partner, by status, priority or category."""
    return await call(config, "/support/tickets/", locals())


@partner_tool(module="PRT015")
async def get_support_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_support_tickets")):
    """One support ticket with its comments and history. Needs the ticket id."""
    return await call(config, "/support/tickets/{ticket_id}", locals())


@partner_tool(module="PRT015")
async def get_support_contact(config: RunnableConfig):
    """The platform's customer care phone, support email and business hours. Use when the
    user asks how to reach support."""
    return await call(config, "/support/contact")
