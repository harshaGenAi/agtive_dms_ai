"""Farmer profile: the signed-in farmer's own account, land and crops.

Route: user_service/router.py, GET /users/me/details (guarded by get_current_user only; it reads the
caller's own current_user.user_id, no id is accepted from the request). The `fields` query parameter
is fixed inside each tool so bank details, PAN and Aadhaar numbers (also in that payload) are never fetched.

Not exposed: /users/me (raw user row), /users/me/documents (KYC files), bank details, anything that
edits the profile (PUT/PATCH), and /users/end-users/... (Super Admin only).
"""
from langchain_core.runnables import RunnableConfig

from .._base import call, farmer_tool

ROLES = ("Farmer",)


@farmer_tool(roles=ROLES)
async def get_my_farmer_profile(config: RunnableConfig):
    """The farmer's own profile: name, mobile, email, farmer id, village/city/state/pincode and account status. Use for "what details do you have for me" or "my registered address". For land and crops use get_my_farm_land_and_crops."""
    fields = "name,firstName,lastName,mobile,email,status,orgType,gender,address,city,state,country,pincode"
    return await call(config, "/users/me/details", {"fields": fields})


@farmer_tool(roles=ROLES)
async def get_my_farm_land_and_crops(config: RunnableConfig):
    """The farmer's own land holdings (area, ownership, irrigation) and the crops they grow, as saved in their profile. Use for "how much land do I have" or "which crops did I register". For name or address use get_my_farmer_profile; for the crop catalogue use list_farmer_crops."""
    fields = "land_holdings,crop_details"
    return await call(config, "/users/me/details", {"fields": fields})
