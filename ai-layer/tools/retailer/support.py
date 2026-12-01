"""Retailer support tickets (RET009): support_service/router.py. Visibility is by org scope in the
backend (repository.can_view / list use the caller's org and its descendants). No role restriction.

The contact route (/support/contact) is global, non-tenant master data (phone, email, hours).

Not exposed: the ticket WebSocket (does not check ticket access), /tickets/targets (create-form
picker), photo upload (binary), and raise/comment/escalate/status/assign routes (writes).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, retailer_tool

ROLES = ("Retailer Admin", "Retailer")


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_ticket_dashboard(config: RunnableConfig):
    """Returns the retailer's support ticket counts: total, open, assigned, in progress, resolved and closed. Use for "how many support tickets are open". To see the tickets themselves use list_retailer_tickets."""
    return await call(config, "/support/tickets/dashboard")


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_ticket_lookups(config: RunnableConfig):
    """Returns the categories, priorities, statuses, resolution types and help topics, with their ids and names, used by support tickets. Call this before filtering list_retailer_tickets by status, priority or category, to get the right ids."""
    return await call(config, "/support/tickets/lookups")


@retailer_tool(module="RET009", roles=ROLES)
async def list_retailer_tickets(
    config: RunnableConfig,
    status_id: Text("Ticket status id from get_retailer_ticket_lookups") = None,
    priority_id: Text("Priority id from get_retailer_ticket_lookups") = None,
    category_id: Text("Category id from get_retailer_ticket_lookups") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Returns the support tickets the retailer raised or that are assigned to it: number, subject, status, priority and dates, one page with the total. Use for "my open tickets". Filter by status, priority or category ids from get_retailer_ticket_lookups. For counts use get_retailer_ticket_dashboard."""
    return await call(config, "/support/tickets/", dict(
            status_id=status_id, priority_id=priority_id, category_id=category_id, skip=skip, limit=limit))


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_retailer_tickets")):
    """Returns one support ticket with its subject, description, status, comments and history. Use for "what is the latest on this ticket". Needs the ticket id from list_retailer_tickets. For a list of tickets use list_retailer_tickets."""
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id))


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_support_contact(config: RunnableConfig):
    """Returns the customer care phone number, support email and business hours. Use for "how do I contact support" or "what are the support hours". For the status of an existing ticket use list_retailer_tickets or get_retailer_ticket."""
    return await call(config, "/support/contact")
