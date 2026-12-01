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
    """Returns the influencer's own full profile: name, email, mobile, status, onboarding status, date of birth, address, KYC document status and bank accounts. Use for "show my profile" or "is my KYC done". For onboarding approval progress use get_influencer_my_onboarding."""
    return await call(config, "/admin/influencers/{user_id}")


@influencer_tool(roles=ROLES)
async def get_influencer_my_onboarding(config: RunnableConfig):
    """Returns the influencer's own onboarding application: saved details, account and verification status, remarks and per-step completion. Use for "is my account approved" or "what is left to complete". For general profile details use get_influencer_my_profile."""
    return await call(config, "/influencer/onboarding")


@influencer_tool(roles=ROLES)
async def get_influencer_my_referral_code(config: RunnableConfig):
    """Returns the influencer's own referral code, the share message to send and the reward points balance (earned, used, available). Use for "what is my referral code" or "share my code". For campaign product links use list_influencer_referral_links."""
    return await call(config, "/referral/me")


@influencer_tool(roles=ROLES)
async def get_influencer_referral_summary(config: RunnableConfig):
    """Returns the influencer's referral reward totals: total earned, used and available points, plus member count, pending referrals and awarded referrals. Use for "how many reward points do I have". For a status breakdown use get_influencer_referral_member_stats."""
    return await call(config, "/referral/summary/me")


@influencer_tool(roles=ROLES)
async def get_influencer_referral_member_stats(config: RunnableConfig):
    """Returns how many users the influencer referred, split into pending, signed up and awarded members, with the member list. Use for "how many people did I refer". For reward points use get_influencer_referral_summary."""
    return await call(config, "/referral/members/me")


@influencer_tool(roles=ROLES)
async def list_influencer_referral_history(config: RunnableConfig):
    """Lists the influencer's own referral records, each with the entered referral code, referral status, reward status, reward points and validation and reward dates. Use for "was my referral rewarded". For only counts use get_influencer_referral_member_stats."""
    return await call(config, "/referral/history/me")
