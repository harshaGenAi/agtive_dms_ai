"""Influencer farmer roster: influencer_service/routers/farmer_router.py.

Guarded by INFLUENCER_ONLY (org_type INFLUENCER); the service is keyed on current_user.user_id and
reads only farmers mapped to that influencer.

Not exposed: POST/PUT /influencer/farmers (writes), and GET /influencer/farmers/{farmer_id}: it
returns the farmer's full end-user profile (KYC documents, bank and identity data), which is
another person's sensitive data. Note the roster rows themselves carry the farmer's name and
mobile (a backend decision, see the report).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Num, Text, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_hub_summary(config: RunnableConfig):
    """Returns totals for the influencer's own farmer roster: total farmers, farmers onboarded this month and the most recently onboarded farmers. Use for "how many farmers have I onboarded". For the full roster use list_influencer_farmers."""
    return await call(config, "/influencer/farmer-management/summary")


@influencer_tool(roles=ROLES)
async def list_influencer_farmers(
    config: RunnableConfig,
    filter: Choice("all or recently_onboarded", "all", "recently_onboarded") = None,
    search: Text("Farmer name or display id") = None,
    page: Num("Page number, from 1", ge=1) = None,
    pageSize: Num("Rows per page, 1 to 100", ge=1, le=100) = None,
):
    """Lists the farmers the influencer has onboarded onto their own roster, with name, display id, village, location, land area, status and source. Use for "show my farmers". Filter by search text or recently onboarded. For only a count use get_influencer_farmer_hub_summary."""
    return await call(config, "/influencer/farmers", dict(filter=filter, search=search, page=page, pageSize=pageSize))
