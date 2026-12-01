"""Sub-Dealer support tickets (SDL012): support_service/router.py. Visibility is by org scope
(support_service/service.py:52 checks can_view). Roles: no role check on these GET routes, so both
Sub-Dealer roles are listed.

Not exposed: the ticket WebSocket (does not check ticket access); /support/tickets/targets (picker
for the raise form); /support/contact; all POST/PUT/PATCH/DELETE routes (raise, reply, edit,
escalate, status, assign) and /upload-photo.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, sub_dealer_tool

BOTH = ("Sub-Dealer Admin", "Sub-Dealer")


@sub_dealer_tool(module="SDL012", roles=BOTH)
async def get_sub_dealer_ticket_dashboard(config: RunnableConfig):
    """Support ticket counts for the sub-dealer by status (total, open, assigned, in progress,
    resolved, closed). Use for "how many support tickets are open". To see the tickets use
    list_sub_dealer_tickets."""
    return await call(config, "/support/tickets/dashboard")


@sub_dealer_tool(module="SDL012", roles=BOTH)
async def get_sub_dealer_ticket_lookups(config: RunnableConfig):
    """The status, priority and category ids and names used by support tickets, with resolution types
    and help topics. Call this before filtering list_sub_dealer_tickets, which takes ids rather than
    names. Use for "what ticket categories are there"."""
    return await call(config, "/support/tickets/lookups")


@sub_dealer_tool(module="SDL012", roles=BOTH)
async def list_sub_dealer_tickets(
    config: RunnableConfig,
    status_id: Text("Ticket status id from get_sub_dealer_ticket_lookups") = None,
    priority_id: Text("Priority id from get_sub_dealer_ticket_lookups") = None,
    category_id: Text("Category id from get_sub_dealer_ticket_lookups") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List support tickets the sub-dealer raised or that sit under it (for example from its
    retailers), with number, subject, raised-by and status. Use for "my open tickets". Filter by
    status, priority or category id from get_sub_dealer_ticket_lookups. For counts use
    get_sub_dealer_ticket_dashboard."""
    return await call(config, "/support/tickets/", dict(
            status_id=status_id, priority_id=priority_id, category_id=category_id, skip=skip, limit=limit))


@sub_dealer_tool(module="SDL012", roles=BOTH)
async def get_sub_dealer_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_sub_dealer_tickets")):
    """One support ticket with its subject, description, comments and history. Needs the ticket id from
    list_sub_dealer_tickets. Use for "what is the update on ticket X"."""
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id))
