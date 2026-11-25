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
    """The signed-in FPO's own basic details: organisation name, registration, type and
    verification status. Use for "show my FPO profile"."""
    return await call(config, "/fpo/organization/basic-details")


@fpo_tool(roles=ROLES)
async def get_my_fpo_contacts(config: RunnableConfig):
    """The FPO's own registered contact persons and phone/email details."""
    return await call(config, "/fpo/organization/contacts")


@fpo_tool(roles=ROLES)
async def get_my_fpo_addresses(config: RunnableConfig):
    """The FPO's own registered and correspondence addresses."""
    return await call(config, "/fpo/organization/addresses")


@fpo_tool(roles=ROLES)
async def get_my_fpo_operational_details(config: RunnableConfig):
    """The FPO's own operational details: crops grown, member farmers and land under the FPO."""
    return await call(config, "/fpo/organization/operational-details")


@fpo_tool(roles=ROLES)
async def get_my_fpo_tax_details(config: RunnableConfig):
    """The FPO's own PAN and GST registration details and GST certificate status."""
    return await call(config, "/fpo/organization/tax-details")
