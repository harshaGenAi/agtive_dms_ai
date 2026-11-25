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
    """Totals for the influencer's own farmer roster and the most recently onboarded farmers."""
    return await call(config, "/influencer/farmer-management/summary")


@influencer_tool(roles=ROLES)
async def list_influencer_farmers(
    config: RunnableConfig,
    filter: Choice("all or recently_onboarded", "all", "recently_onboarded") = None,
    search: Text("Farmer name or display id") = None,
    page: Num("Page number, from 1", ge=1) = None,
    pageSize: Num("Rows per page, 1 to 100", ge=1, le=100) = None,
):
    """The farmers the influencer has onboarded onto their own roster."""
    return await call(config, "/influencer/farmers", locals())
