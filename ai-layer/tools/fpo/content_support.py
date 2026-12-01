"""FPO content and support: admin_service/routers/content_routers.py, support_service/router.py.

Content reads are open to every user and return PUBLISHED content only (ContentService trims the
fields for non-admins). Support tickets are scoped by the caller's org; for an FPO the org id is its
own user_id and it has no descendants (support _org / get_descendant_org_ids), so it sees only its
own tickets. Role: "Fpo".

Not exposed: raise ticket, comments, ticket edit/close (writes); /support/tickets/targets (create
form picker); the ticket upload and WebSocket routes; content create/engagement/comment routes and
saved-content (writes or per-user bookmarks); content languages/segments/categories pickers.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, fpo_tool

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def list_fpo_content(
    config: RunnableConfig,
    content_type_id: Text("Content type, e.g. BLOG, ARTICLE, VIDEO, ADVISORY, ANNOUNCE") = None,
    search: Text("Title text") = None,
    crop_id: Text("Crop id from list_fpo_crops") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Published advisories, articles, blogs, videos and announcements for farmers and FPOs: title, type and description. Use for "any advisories for paddy". Filter by content type, title text or crop. Returns one page with the total. For the full body use get_fpo_content_item."""
    return await call(config, "/content/", dict(
            content_type_id=content_type_id, search=search, crop_id=crop_id, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def get_fpo_content_item(config: RunnableConfig, content_id: Required("Content id (UUID) from list_fpo_content")):
    """One published content item with its title, description and full body. Use to read an article or advisory in full. Needs the content id from list_fpo_content."""
    return await call(config, "/content/{content_id}", dict(content_id=content_id))


@fpo_tool(roles=ROLES)
async def get_my_fpo_ticket_dashboard(config: RunnableConfig):
    """Counts of the signed-in FPO's own support tickets by status: total, open, assigned, in progress, resolved and closed. Use for "how many open tickets do I have". For the ticket rows use list_my_fpo_tickets."""
    return await call(config, "/support/tickets/dashboard")


@fpo_tool(roles=ROLES)
async def list_my_fpo_tickets(
    config: RunnableConfig,
    status_id: Text("Ticket status id") = None,
    priority_id: Text("Priority id") = None,
    category_id: Text("Category id") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The support tickets the signed-in FPO raised: ticket number, subject, status and priority. Use for "my open tickets". Filter by status, priority or category id. Returns one page with the total. For counts use get_my_fpo_ticket_dashboard."""
    return await call(config, "/support/tickets/", dict(
            status_id=status_id, priority_id=priority_id, category_id=category_id, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def get_my_fpo_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_fpo_tickets")):
    """One of the FPO's support tickets with its description and comment thread. Use for "what is the reply on my ticket". Needs the ticket id from list_my_fpo_tickets."""
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id))


@fpo_tool(roles=ROLES)
async def get_fpo_support_contact(config: RunnableConfig):
    """Customer care phone number, email and business hours. Use for "how do I contact support" or "what is the helpline number". To check the FPO's own tickets use list_my_fpo_tickets."""
    return await call(config, "/support/contact")
