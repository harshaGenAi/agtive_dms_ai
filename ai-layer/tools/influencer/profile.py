"""Influencer profile, onboarding and referral rewards.

- GET /admin/influencers/{user_id} (influencer_router.py): the gate _admin_or_self_by_user_id lets
  an influencer through only when the path user_id equals their own user_id; the id comes from the
  {user_id} placeholder (the login), never from the model.
- GET /influencer/onboarding: INFLUENCER_ONLY, keyed on current_user.user_id.
- GET /referral/...: referral_service/router.py, all keyed on current_user.user_id.

Not exposed: PATCH/PUT/POST profile, bank-account and document routes (writes), the admin
influencer list, summary and export, /admin/influencer-activity/* (Super Admin only),
GET /influencer/onboarding/sub-dealers (a picker over other businesses), and the referral
apply, redeem, use-points and settings routes (writes or admin).
"""
from langchain_core.runnables import RunnableConfig

from .._base import call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def get_influencer_my_profile(config: RunnableConfig):
    """The influencer's own full profile: personal details, KYC document status and bank accounts."""
    return await call(config, "/admin/influencers/{user_id}")


@influencer_tool(roles=ROLES)
async def get_influencer_my_onboarding(config: RunnableConfig):
    """The influencer's own onboarding application: saved details, approval status, remarks and
    per-step completion. Use for "is my account approved" or "what is left to complete"."""
    return await call(config, "/influencer/onboarding")


@influencer_tool(roles=ROLES)
async def get_influencer_my_referral_code(config: RunnableConfig):
    """The influencer's own referral code, share message and reward wallet balance."""
    return await call(config, "/referral/me")


@influencer_tool(roles=ROLES)
async def get_influencer_referral_summary(config: RunnableConfig):
    """Referral reward totals for the influencer: available points and referral counts."""
    return await call(config, "/referral/summary/me")


@influencer_tool(roles=ROLES)
async def get_influencer_referral_member_stats(config: RunnableConfig):
    """How many users the influencer referred and the breakdown by referral status."""
    return await call(config, "/referral/members/me")


@influencer_tool(roles=ROLES)
async def list_influencer_referral_history(config: RunnableConfig):
    """The influencer's referral records with referral status, reward status and points."""
    return await call(config, "/referral/history/me")
