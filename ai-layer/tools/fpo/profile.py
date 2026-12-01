"""FPO organisation profile: fpo_service/router.py, /fpo/organization/... routes.

Every route is guarded by FPO_ONLY (org_type FPO) and reads the caller's own FPO record, keyed on
the login's user_id; no id is taken from the model. Role: "Fpo" (case-insensitive; the backend
creates FPO users with the role named after the org type, auth_service/service.py _create_mobile_user).

Not exposed: every PUT/PATCH/POST under /fpo/organization (writes), tax document upload,
submit-for-approval, and GET /users/me/details (full self profile, includes identity and bank fields).
"""
from langchain_core.runnables import RunnableConfig

from .._base import call, fpo_tool

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def get_my_fpo_basic_details(config: RunnableConfig):
    """The signed-in FPO's own basic details: organisation name, registration number and date, firm type, verification status and remarks. Use for "show my FPO profile". For addresses, contacts or tax details use the other profile tools."""
    return await call(config, "/fpo/organization/basic-details")


@fpo_tool(roles=ROLES)
async def get_my_fpo_contacts(config: RunnableConfig):
    """The FPO's own registered authorized person and contact person details (name, phone, email). Use for "who is my contact person". For addresses use get_my_fpo_addresses."""
    return await call(config, "/fpo/organization/contacts")


@fpo_tool(roles=ROLES)
async def get_my_fpo_addresses(config: RunnableConfig):
    """The FPO's own registered address and correspondence address. Use for "what address do you have for my FPO" or "my registered address". For contact persons use get_my_fpo_contacts."""
    return await call(config, "/fpo/organization/addresses")


@fpo_tool(roles=ROLES)
async def get_my_fpo_operational_details(config: RunnableConfig):
    """The FPO's own operational details: farmers and land under the FPO and the crops grown. Use for "how much land do my farmers have". For the member farmers list use list_my_fpo_farmers."""
    return await call(config, "/fpo/organization/operational-details")


@fpo_tool(roles=ROLES)
async def get_my_fpo_tax_details(config: RunnableConfig):
    """The FPO's own PAN number, GST registration number, jurisdiction and date, and GST certificate status. Use for "what is my GST number". For other profile details use get_my_fpo_basic_details."""
    return await call(config, "/fpo/organization/tax-details")
