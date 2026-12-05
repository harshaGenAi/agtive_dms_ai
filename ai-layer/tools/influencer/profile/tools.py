"""Influencer profile, onboarding and referral rewards (menu code: none, see tasks/2026-12-04/influencer-profile-infprofile/).

- GET /admin/influencers/{user_id} (influencer_router.py): the gate _admin_or_self_by_user_id lets an influencer through only when
  the path user_id equals their own user_id; the id comes from the {user_id} placeholder (the login), never from the model.
- GET /influencer/onboarding: INFLUENCER_ONLY, keyed on current_user.user_id.
- GET /referral/...: referral_service/router.py, all keyed on current_user.user_id.

The profile and onboarding routes send phone numbers, email, Aadhaar and PAN numbers and document links, bank accounts and UPI ids,
the full address and GPS. None of that reaches the model: influencer_profile_metrics works out yes/no facts from the raw record
(is KYC complete, is a bank account on file) and the field list keeps only those and a few non-identifying details.

Not exposed: PATCH/PUT/POST profile, bank-account and document routes (writes), the admin influencer list, summary and export,
/admin/influencer-activity/* (Super Admin only), GET /influencer/onboarding/sub-dealers (a picker over other businesses),
/referral/usage-history/me and /referral/wallet-summary (the wallet tools cover points), and the referral apply, redeem,
use-points and settings routes (writes or admin).
"""
import json

from langchain_core.runnables import RunnableConfig

from tools._base import Num, call, influencer_tool
from tools.influencer.profile import metrics as pm

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def get_influencer_my_profile(config: RunnableConfig):
    """The influencer's own profile in safe form: name, account status, onboarding status, member since, gender, age, state and district, KYC status with kyc_complete, and yes/no facts: national_id_on_file (Aadhaar saved), tax_id_on_file (PAN saved), documents_uploaded, bank_account_on_file (and how many), payout_method_set. Also working area, farmers supported, crops, languages, content focus, platforms and the linked dealer. Phone, email, address, Aadhaar, PAN, bank and UPI details are never returned, only whether they are on file. profile_check is false when the account is active but KYC is not complete. Use for "show my profile" or "is my KYC done". For approval progress and steps left use get_influencer_my_onboarding."""
    return await call(config, "/admin/influencers/{user_id}", fields=pm.PROFILE_FIELDS, enrich=pm.add_profile_figures, record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_my_onboarding(config: RunnableConfig):
    """The influencer's own onboarding status: influencer code (empty until approved), account and verification status, approval status with submitted and reviewed dates, the reviewer's remarks (contacts masked), KYC status, and progress: completed_steps of total_steps, completion_percent, next_incomplete_step, steps_left, missing_mandatory_fields and the steps with the fields each still lacks. The values entered in the form (phone, address, Aadhaar, PAN, bank, UPI) are not returned, only whether they are on file. Use for "is my account approved" or "what is left to complete". For general profile details use get_influencer_my_profile."""
    return await call(config, "/influencer/onboarding", fields=pm.ONBOARDING_FIELDS, enrich=pm.add_onboarding_figures, record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_my_referral_code(config: RunnableConfig):
    """The influencer's own referral code and ready-made share message, with referral points earned, used and available (points_check is false when earned minus used is not the available balance) and has_code. Use for "what is my referral code" or "share my code". For how many people joined use get_influencer_referral_summary; for campaign product links use list_influencer_referral_links."""
    return await call(config, "/referral/me", None, fields=pm.REFERRAL_CODE_FIELDS, enrich=pm.add_referral_code_figures, record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_referral_summary(config: RunnableConfig):
    """The influencer's referral reward totals: points earned, used and available, how many people joined (member_count), pending and awarded referrals, not_yet_awarded and awarded_pct, with points_check. Use for "how many reward points do I have" or "how many referral rewards have I received". For the people and a split by status use get_influencer_referral_member_stats."""
    return await call(config, "/referral/summary/me", None, fields=pm.REFERRAL_SUMMARY_FIELDS,
                      enrich=pm.add_referral_summary_figures, record=True)


@influencer_tool(roles=ROLES)
async def get_influencer_referral_member_stats(
    config: RunnableConfig,
    limit: Num("Members to list, 1 to 100 (25 when not given); the counts always cover every member", ge=1, le=100) = None,
):
    """How many people the influencer referred: total, pending, signed up and awarded, not_yet_awarded, awarded_pct, points_awarded, a split by user type and the latest referral date, all over EVERY member. Lists the newest members (25 unless you pass a limit, at most 100) with name, user type, referral date, status, reward status and points; members_shown and members_listed_of say how many of how many. No phone, email, id or photo is returned. Use for "how many people did I refer" or "who joined through me". For reward points use get_influencer_referral_summary."""
    return await call(config, "/referral/members/me", None, fields=pm.MEMBER_STATS_FIELDS,
                      enrich=pm.make_member_stats_figures(limit or pm.DEFAULT_MEMBERS), record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_referral_history(config: RunnableConfig):
    """The influencer's own referral records, newest first, each with the referred person's name, the code entered, referral status, reward status and points, is_rewarded, validated and rewarded dates, days_to_reward and days_since_referred. The note's all_records_totals has the totals over every record: records, rewarded, not_yet_rewarded, points_awarded and a split by referral status. Use for "was my referral rewarded" or "which referrals are still waiting for a reward". For headline counts use get_influencer_referral_member_stats."""
    names = await _member_names(config)
    return await call(config, "/referral/history/me", None, fields=pm.HISTORY_FIELDS, enrich=pm.make_history_figures(names))


async def _member_names(config: RunnableConfig) -> dict[str, str]:
    """user id -> name of every referred person, from the member route (ids are used only to join and are never returned)."""
    got = await call(config, "/referral/members/me", None, fields=[("members", ["user_id", "name"])], record=True)
    try:
        body = json.loads(got[0])
        members = body["data"]["members"] if body.get("ok") else []
        return {str(m["user_id"]): str(m["name"]) for m in members if isinstance(m, dict) and m.get("user_id") and m.get("name")}
    except (ValueError, TypeError, KeyError, AttributeError):
        return {}

