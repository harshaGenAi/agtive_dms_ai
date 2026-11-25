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
    """Support ticket counts for the retailer by status."""
    return await call(config, "/support/tickets/dashboard")


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_ticket_lookups(config: RunnableConfig):
    """The status, priority and category ids and names used by support tickets. Call this before
    filtering list_retailer_tickets."""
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
    """List the support tickets the retailer raised or that are assigned to it, by status, priority or category."""
    return await call(config, "/support/tickets/", locals())


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_retailer_tickets")):
    """One support ticket with its comments and history. Needs the ticket id."""
    return await call(config, "/support/tickets/{ticket_id}", locals())


@retailer_tool(module="RET009", roles=ROLES)
async def get_retailer_support_contact(config: RunnableConfig):
    """Customer care phone, support email and business hours. Use for "how do I contact support"."""
    return await call(config, "/support/contact")
