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
    """Support ticket counts for the influencer by status."""
    return await call(config, "/support/tickets/dashboard")


@influencer_tool(roles=ROLES)
async def get_influencer_ticket_lookups(config: RunnableConfig):
    """The status, priority and category ids and names used by support tickets. Call before filtering list_influencer_tickets."""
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
    """The support tickets the influencer raised, by status, priority or category."""
    return await call(config, "/support/tickets/", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_ticket(
    config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_influencer_tickets"),
):
    """One of the influencer's support tickets with its comments and history. Needs the ticket id."""
    return await call(config, "/support/tickets/{ticket_id}", locals())
