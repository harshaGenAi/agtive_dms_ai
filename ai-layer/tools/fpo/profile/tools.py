"""FPO organisation profile: fpo_service/router.py, /fpo/organization/... routes.

Every route is guarded by FPO_ONLY (org_type FPO) and reads the caller's own FPO record, keyed on
the login's user_id; no id is taken from the model. Role: "Fpo" (case-insensitive; the backend
creates FPO users with the role named after the org type, auth_service/service.py _create_mobile_user).

Privacy: each answer is rebuilt from a whitelist (fpo_profile_metrics.py). Contacts give names and designations
only, never phone numbers or emails. Tax gives whether a PAN or GST registration is on file, the GST jurisdiction and
dates and the certificate status, never the PAN or GST number and never a document link. GPS points, logo and
document links, contact numbers and crop ids are dropped everywhere. The registration number (a public corporate
id, not a personal one) is kept in the basic details.

Not exposed: every PUT/PATCH/POST under /fpo/organization (writes), tax document upload,
submit-for-approval, and GET /users/me/details (full self profile, includes identity and bank fields).
The fields left out, and why, are in tasks/2026-12-04/fpo-profile-fpoprofile/.
"""
import json

from langchain_core.runnables import RunnableConfig

from tools._base import _result, call, fpo_tool
from tools.fpo.profile.metrics import (ADDRESS_FIELDS, BASIC_FIELDS, CONTACT_FIELDS, OPERATIONAL_FIELDS, TAX_FIELDS,
                                  add_address_figures, add_basic_figures, add_contact_figures, add_operational_figures,
                                  add_tax_figures, record_call)

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def get_my_fpo_basic_details(config: RunnableConfig):
    """The signed-in FPO's own basic details: organisation name, display name, registration number and date (with years since registration), firm type, when the profile was submitted (and days ago), verification status, a verified yes/no and the reviewer's remarks. The logo link is not returned. Use for "show my FPO profile", "is my FPO verified" or "why was my profile sent back". For addresses, contacts, tax or farmers and crops use the other profile tools."""
    return await record_call(config, "/fpo/organization/basic-details", None, BASIC_FIELDS, add_basic_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_contacts(config: RunnableConfig):
    """The names and designations of the FPO's authorized person and contact person, and whether the contact person is the same as the authorized person. Phone numbers and email addresses are NOT given by this tool (privacy); only whether a phone is on file. Use for "who is my authorized person" or "who is my contact person". For addresses use get_my_fpo_addresses."""
    return await record_call(config, "/fpo/organization/contacts", None, CONTACT_FIELDS, add_contact_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_addresses(config: RunnableConfig):
    """The FPO's own registered address and correspondence address (address line, landmark, city, district, state, pincode, country, and one written line each), and whether the two are the same. GPS points are not returned. Use for "what address do you have for my FPO" or "is my correspondence address the same as registered". For contact persons use get_my_fpo_contacts."""
    return await record_call(config, "/fpo/organization/addresses", None, ADDRESS_FIELDS, add_address_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_operational_details(config: RunnableConfig):
    """The FPO's own operational details as typed in its profile: the declared number of farmers, the declared land in acres and the crops it deals in with the area for each (acres worked out, total crop acres, acres per crop, crop names), plus the roster count of farmers actually on the member list for comparison. No contact number or crop ids. Use for "how much land do my farmers have", "which crops do I deal in" or "does my declared farmer count match my members". For the member farmers use list_my_fpo_farmers; for member totals by village or status use get_my_fpo_member_totals."""
    result = await record_call(config, "/fpo/organization/operational-details", None, OPERATIONAL_FIELDS, add_operational_figures)
    try:
        body = json.loads(result[0])
        if not body.get("ok") or not isinstance(body.get("data"), dict):
            return result
        summary = json.loads((await call(config, "/users/me/farmer-management/summary", fields=["totalFarmers"], record=True))[0])
        on_roster = summary["data"].get("totalFarmers") if summary.get("ok") and isinstance(summary.get("data"), dict) else None
        declared = body["data"].get("declared_farmers")
        roster = {"farmers_on_roster": on_roster}
        if isinstance(on_roster, int) and isinstance(declared, (int, float)) and not isinstance(declared, bool):
            roster["declared_minus_roster"] = int(declared) - on_roster
        body["data"]["roster"] = roster
        return _result(body)
    except (TypeError, ValueError, KeyError):
        return result


@fpo_tool(roles=ROLES)
async def get_my_fpo_tax_details(config: RunnableConfig):
    """Whether the FPO's tax details are complete: if a PAN is on file and the PAN card uploaded, if it is GST registered, the GST jurisdiction and registration date, the GST certificate status and upload date, when it was verified, and a list of what is missing. The PAN number and the GST number themselves are NEVER given by this tool, and no document links either. Use for "is my GST registered", "is my GST certificate verified" or "what tax documents are missing". For other profile details use get_my_fpo_basic_details."""
    return await record_call(config, "/fpo/organization/tax-details", None, TAX_FIELDS, add_tax_figures)
