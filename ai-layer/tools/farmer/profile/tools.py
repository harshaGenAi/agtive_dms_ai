"""Farmer profile: the signed-in farmer's own account, land and crops.

Route: user_service/router.py, GET /users/me/details (guarded by get_current_user only; it reads the
caller's own current_user.user_id, no id is accepted from the request). The `fields` query parameter
is fixed inside each tool so bank details, PAN and Aadhaar numbers (also in that payload) are never fetched, and
farmer_profile_metrics slims the answer again (no phone, email, ids, GPS or document links).

Not exposed: /users/me (raw user row), /users/me/documents (KYC files), bank details, anything that
edits the profile (PUT/PATCH), and /users/end-users/... (Super Admin only).
"""
from langchain_core.runnables import RunnableConfig

from tools._base import call, farmer_tool
from tools.farmer.profile.metrics import (LAND_FIELDS, LAND_QUERY, PROFILE_FIELDS, PROFILE_QUERY, add_land_figures,
                                     add_profile_figures)

ROLES = ("Farmer",)


@farmer_tool(roles=ROLES)
async def get_my_farmer_profile(config: RunnableConfig):
    """The farmer's own profile: name, gender, age, account and KYC status, member since, registered address (village, city, state, pincode), language, FPO membership, the dealer picked, and a short farm summary (parcels, total acres, crops). Phone, email and ids are not returned. Use for "what details do you have for me", "my registered address" or "is my KYC done". For parcel-by-parcel land and crops use get_my_farm_land_and_crops."""
    return await call(config, "/users/me/details", {"fields": PROFILE_QUERY}, fields=PROFILE_FIELDS,
                      enrich=add_profile_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farm_land_and_crops(config: RunnableConfig):
    """The farmer's own land and crops as saved in the profile. Each parcel has ownership, area with the unit and in acres, irrigation, water sources, village or city, state, pincode, survey number and lease end with days left; each crop has area, acres, season, soil and irrigation. Already worked out: land_summary (parcels, total_acres and hectares, acres by ownership, irrigation and state, leases expired or ending within 90 days) and crop_summary (crop names, count, acres per crop and season). Use for "how much land do I have", "how many acres of paddy", "which crops did I register" or "when does my lease end". For name or address use get_my_farmer_profile; for the crop catalogue use list_farmer_crops."""
    return await call(config, "/users/me/details", {"fields": LAND_QUERY}, fields=LAND_FIELDS,
                      enrich=add_land_figures, record=True)
