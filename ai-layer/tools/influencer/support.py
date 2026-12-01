"""Influencer support tickets: support_service/router.py. An influencer's org id is their own
user_id (see _org in that router), so list, dashboard and detail only cover tickets they raised or
that are assigned to them (repo.can_view checks this on the detail route).

Not exposed: raise ticket, comments, escalate, status, assign, upload (writes), the ticket
WebSocket, and GET /support/tickets/targets (a list of retailers, other businesses).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def get_influencer_ticket_dashboard(config: RunnableConfig):
    """Returns the influencer's support ticket counts: total, open, assigned, in progress, resolved and closed. Use for "how many tickets are open". To see the tickets themselves use list_influencer_tickets."""
    return await call(config, "/support/tickets/dashboard")


@influencer_tool(roles=ROLES)
async def get_influencer_ticket_lookups(config: RunnableConfig):
    """Returns the status, priority and category ids and names used by support tickets, plus resolution types and help topics. Call it before filtering list_influencer_tickets by an id, for example to find the id for "open" or "high priority"."""
    return await call(config, "/support/tickets/lookups")


@influencer_tool(roles=ROLES)
async def list_influencer_tickets(
    config: RunnableConfig,
    status_id: Text("Status id from get_influencer_ticket_lookups") = None,
    priority_id: Text("Priority id from get_influencer_ticket_lookups") = None,
    category_id: Text("Category id from get_influencer_ticket_lookups") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists the support tickets the influencer raised, with ticket number, subject and status, paged with a total. Use for "show my tickets" or "my open complaints". Filter by status, priority or category id from get_influencer_ticket_lookups. For counts only use get_influencer_ticket_dashboard."""
    return await call(config, "/support/tickets/", dict(
            status_id=status_id, priority_id=priority_id, category_id=category_id, skip=skip, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_ticket(
    config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_influencer_tickets"),
):
    """Returns one of the influencer's support tickets with its subject, description, comments and history. Needs the ticket id from list_influencer_tickets. Use for "what is the update on my ticket". To find tickets use list_influencer_tickets."""
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id))
