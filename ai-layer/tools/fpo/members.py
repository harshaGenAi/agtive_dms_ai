"""FPO farmer management: fpo_service/router.py (/fpo/farmers, /fpo/farmer-groups, join requests).

All routes are FPO_ONLY and scoped to the caller's own roster (FpoMemberMap keyed on the login's
user_id; a farmer outside the roster is a 404). Role: "Fpo".

Not exposed: farmer create/update, group create, join-request approve/reject, onboard farmer,
request-to-join and new-FPO requests (writes). The /end-users/{type}/{id}/members, /groups, /orders
and /feedback routes are Super Admin only, so they are not wrapped.
Sensitive: get_my_fpo_farmer returns the member's full profile (land, crops, bank detail). The
backend allows it because the FPO manages its own members; the FPO is the only caller.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Num, Required, Text, call, fpo_tool

ROLES = ("Fpo", "FPO")
Page = Num("Page number, starting at 1", ge=1)
PageSize = Num("Rows per page, 1 to 100", ge=1, le=100)


@fpo_tool(roles=ROLES)
async def get_my_fpo_farmer_summary(config: RunnableConfig):
    """Farmer management hub for the signed-in FPO: total farmers, total farmer groups, farmers in groups, groups created this month and recently onboarded farmers. Use for "how many farmers do I have". For the farmer rows use list_my_fpo_farmers."""
    return await call(config, "/users/me/farmer-management/summary")


@fpo_tool(roles=ROLES)
async def list_my_fpo_farmers(
    config: RunnableConfig,
    filter: Choice("Which members", "all", "not_in_group", "recently_onboarded") = None,
    search: Text("Farmer name or phone") = None,
    page: Page = None,
    pageSize: PageSize = None,
):
    """The farmers that are members of the signed-in FPO, with their group. Use for "which farmers are not in a group" or "who joined recently". Filter by all, not in a group or recently onboarded, or search name or phone. For only totals use get_my_fpo_farmer_summary."""
    return await call(config, "/fpo/farmers", dict(filter=filter, search=search, page=page, pageSize=pageSize))


@fpo_tool(roles=ROLES)
async def get_my_fpo_farmer(config: RunnableConfig, farmer_id: Required("Farmer id (UUID) from list_my_fpo_farmers")):
    """Full profile of one member farmer of the FPO: account status, land holding, crops, and bank detail status. Only works for the FPO's own members. Needs the farmer id from list_my_fpo_farmers."""
    return await call(config, "/fpo/farmers/{farmer_id}", dict(farmer_id=farmer_id))


@fpo_tool(roles=ROLES)
async def list_my_fpo_join_requests(config: RunnableConfig, page: Page = None, pageSize: PageSize = None):
    """Farmers who asked to join the signed-in FPO and are waiting for approval. Use for "any pending join requests". For farmers already members use list_my_fpo_farmers."""
    return await call(config, "/fpo/farmers/join-requests", dict(page=page, pageSize=pageSize))


@fpo_tool(roles=ROLES)
async def list_my_fpo_farmer_groups(config: RunnableConfig, page: Page = None, pageSize: PageSize = None):
    """The farmer groups of the signed-in FPO, with group name, leader and member count, plus totals. Use for "my farmer groups". For the farmers inside one group use list_my_fpo_farmer_group_members."""
    return await call(config, "/fpo/farmer-groups", dict(page=page, pageSize=pageSize))


@fpo_tool(roles=ROLES)
async def get_my_fpo_farmer_group(config: RunnableConfig, group_id: Required("Group id or display code like FG-001, from list_my_fpo_farmer_groups")):
    """One farmer group of the FPO: name, status, leader, member count and creation date. Needs the group id or code like FG-001 from list_my_fpo_farmer_groups. For the member farmers use list_my_fpo_farmer_group_members."""
    return await call(config, "/fpo/farmer-groups/{group_id}", dict(group_id=group_id))


@fpo_tool(roles=ROLES)
async def list_my_fpo_farmer_group_members(
    config: RunnableConfig,
    group_id: Required("Group id or display code like FG-001, from list_my_fpo_farmer_groups"),
    page: Page = None,
    pageSize: PageSize = None,
):
    """The farmers in one of the FPO's groups. Use for "who is in group FG-001". Needs the group id or code like FG-001 from list_my_fpo_farmer_groups. For group details only use get_my_fpo_farmer_group."""
    return await call(config, "/fpo/farmer-groups/{group_id}/members", dict(group_id=group_id, page=page, pageSize=pageSize))
