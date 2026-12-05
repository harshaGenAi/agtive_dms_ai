"""FPO farmer management: fpo_service/router.py (/fpo/farmers, /fpo/farmer-groups, join requests).

All routes are FPO_ONLY and scoped to the caller's own roster (FpoMemberMap keyed on the login's
user_id; a farmer outside the roster is a 404). Role: "Fpo".

Privacy: every answer is rebuilt from a whitelist (fpo_members_metrics.py). A member is identified by name and farmer code
only. Phone numbers, emails, PAN, Aadhaar, bank details, documents, GPS points and ids other than the farmer id (needed to open
one farmer) are never returned. get_my_fpo_farmer reads the full member record the backend allows the FPO to see, and keeps
land, crops, KYC progress and only whether bank details are on file.

Totals: the list routes return at most 100 rows a page, so get_my_fpo_member_totals, list_my_fpo_farmers (with a village) and
list_my_fpo_farmer_group_members read every page inside the tool (up to 20 pages of 100) and say when the cap is hit.

Not exposed: farmer create/update, group create/update/remove-member, join-request approve/reject, onboard farmer,
request-to-join and new-FPO requests (writes). The /end-users/{type}/{id}/members, /groups, /orders
and /feedback routes are Super Admin only, so they are not wrapped.
The fields left out, and why, are in tasks/2026-12-04/fpo-members-fpomembers/.
"""
import asyncio
import json

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Flag, Num, Required, Text, _result, call, fpo_tool, package_result
from tools.fpo.members.metrics import (DETAIL_FIELDS, FARMER_ROW_FIELDS, GROUP_FIELDS, GROUP_ROW_FIELDS, MEMBER_ROW_FIELDS,
                                  REQUEST_ROW_FIELDS, SUMMARY_FIELDS, add_detail_figures, add_group_figures,
                                  add_group_list_figures, add_summary_figures, group_lookup, make_rows_enrich, village_matches)
from tools.fpo.members.totals import crop_totals, group_totals, scan_pages, summarise_members
from tools.fpo.profile.metrics import record_call

ROLES = ("Fpo", "FPO")
DEFAULT_PAGE = 25          # the backend's own default is 20
Page = Num("Page number, starting at 1", ge=1)
PageSize = Num("Rows per page, 1 to 100 (25 when left out)", ge=1, le=100)
_PAGING = ["total", "page", "total_pages"]


def _size(page_size) -> int:
    return page_size or DEFAULT_PAGE


async def _groups(config: RunnableConfig) -> dict:
    """The group code and name behind each group id, so a farmer row can say which group it is in. Empty when unreadable."""
    scan, failure = await scan_pages(config, "/fpo/farmer-groups", {}, "groups", "group", max_pages=5)
    return group_lookup(scan.rows) if scan else {}


async def _count_of(config: RunnableConfig, path: str, key: str, kind: str, args: dict | None = None) -> int | None:
    """How many rows a list route has (asks for one row)."""
    result = await call(config, path, {**(args or {}), "page": 1, "pageSize": 1}, enrich=make_rows_enrich(key, kind), record=True)
    body = json.loads(result[0])
    data = body.get("data") if body.get("ok") else None
    return data.get("total") if isinstance(data, dict) and isinstance(data.get("total"), int) else None


@fpo_tool(roles=ROLES)
async def get_my_fpo_farmer_summary(config: RunnableConfig):
    """Farmer management hub for the signed-in FPO: total farmers, total active farmer groups, farmers in groups and not in a group (with the percentage in groups), groups created this month, pending join requests, and the farmers onboarded in the last 24 hours (name and farmer code). No phone numbers or emails. Use for "how many farmers do I have", "how many are not in a group" or "any pending join requests". For new members this month, by village, by status or by land use get_my_fpo_member_totals; for the farmer rows use list_my_fpo_farmers."""
    result = await record_call(config, "/users/me/farmer-management/summary", None, SUMMARY_FIELDS, add_summary_figures)
    body = json.loads(result[0])
    if not body.get("ok") or not isinstance(body.get("data"), dict):
        return result
    pending, loose = await asyncio.gather(_count_of(config, "/fpo/farmers/join-requests", "requests", "request"),
                                          _count_of(config, "/fpo/farmers", "farmers", "farmer", {"filter": "not_in_group"}))
    body["data"]["pending_join_requests"] = pending
    if loose is not None:
        body["data"]["farmers_not_in_group"] = loose
    return _result(body)


@fpo_tool(roles=ROLES)
async def get_my_fpo_member_totals(config: RunnableConfig,
                                   with_crops: Flag("true = also count the members' crops (reads each farmer's record, the 150 with the most land)") = None):
    """Counts and totals over ALL the FPO's member farmers (not one page): how many members, active and inactive, by status; in a group and not; new members this month, in the last 7 and 30 days and by month; land in total, average and by size band, farmers with no land and the largest holders (names only); farmers and acres per village and per state; the groups (by status, empty ones, largest, average size); and the join requests (pending, waiting over 7 days, oldest, by village). Set with_crops to also get farmers and acres per crop. No phone numbers or emails. Use for "how many farmers per village", "who has the most land", "how many joined this month", "how many farmers grow onion" or "how long have join requests been waiting". If the note says scan.complete is false, only the first farmers were read and the figures are partial."""
    farmers, failure = await scan_pages(config, "/fpo/farmers", {}, "farmers", "farmer", await _groups(config))
    if failure:
        return failure
    groups, _ = await scan_pages(config, "/fpo/farmer-groups", {}, "groups", "group", max_pages=5)
    requests, _ = await scan_pages(config, "/fpo/farmers/join-requests", {}, "requests", "request", max_pages=5)
    out = summarise_members(farmers.rows, groups.rows if groups else [], requests.rows if requests else [])
    if with_crops:
        out["crops"] = await crop_totals(config, farmers.rows)
    return package_result({"data": out}, farmers.source, None, None, True, note=farmers.note("farmers"))


@fpo_tool(roles=ROLES)
async def list_my_fpo_farmers(
    config: RunnableConfig,
    filter: Choice("Which members: all, not in any group, or joined in the last 24 hours", "all", "not_in_group", "recently_onboarded") = None,
    search: Text("Farmer name or farmer code (not a phone number)") = None,
    village: Text("Village, part of the name is enough") = None,
    page: Page = None,
    pageSize: PageSize = None,
):
    """The farmers that are members of the signed-in FPO, one page (25 unless you pass pageSize, with the total). Each has name, farmer code, village, state, land in acres, whether in a group and which (code and name), status, joined date, days since joined and is_new (joined in the last 30 days). Phone numbers and emails are not returned. Filter by not in a group, joined in the last 24 hours (not "this month"; use get_my_fpo_member_totals for that), name or farmer code (phone numbers cannot be searched), or village (reads every member and filters here, so the total is exact). Use for "which farmers are not in a group", "farmers in Khed" or "find farmer Ramesh". For only totals use get_my_fpo_farmer_summary or get_my_fpo_member_totals; for one farmer's land and crops use get_my_fpo_farmer."""
    args = dict(filter=filter, search=search)
    groups = {} if filter == "not_in_group" else await _groups(config)
    if village:
        scan, failure = await scan_pages(config, "/fpo/farmers", args, "farmers", "farmer", groups)
        if failure:
            return failure
        kept = [r for r in scan.rows if village_matches(r, village)]
        size, at = _size(pageSize), page or 1
        data = {"farmers": kept[(at - 1) * size:at * size], "total": len(kept), "page": at, "total_pages": -(-len(kept) // size)}
        return package_result({"data": data}, scan.source, [("farmers", FARMER_ROW_FIELDS), *_PAGING], None, True,
                              note={"rows_shown": len(data["farmers"]), "rows_total": len(kept), **scan.note("farmers")})
    return await record_call(config, "/fpo/farmers", dict(args, page=page, pageSize=_size(pageSize)),
                             [("farmers", FARMER_ROW_FIELDS), *_PAGING], make_rows_enrich("farmers", "farmer", groups))


@fpo_tool(roles=ROLES)
async def get_my_fpo_farmer(config: RunnableConfig, farmer_id: Required("Farmer id (UUID) from list_my_fpo_farmers")):
    """Profile of one member farmer of the FPO: name, farmer code, gender, age, account and KYC status, KYC progress, registered address (village, city, state, pincode), language, the dealer picked, whether bank details are on file and verified (never the details), every land parcel (ownership, area, acres, irrigation, lease end) with land_summary, and the crops (area, acres, season) with crop_summary. Phone, email, PAN, Aadhaar and bank details are NOT given by this tool. Only works for the FPO's own members. Needs the farmer id from list_my_fpo_farmers. Use for "how much land does Ramesh have" or "what does farmer FRM0001 grow"."""
    return await record_call(config, "/fpo/farmers/{farmer_id}", dict(farmer_id=farmer_id), DETAIL_FIELDS, add_detail_figures)


@fpo_tool(roles=ROLES)
async def list_my_fpo_join_requests(config: RunnableConfig, page: Page = None, pageSize: PageSize = None):
    """Farmers who asked to join the signed-in FPO and are waiting, newest first, one page (25 unless you pass pageSize, with the total). Each has name, farmer code, village, state, land in acres, source, the request date, days_waiting and waiting_over_7_days. Phone numbers and emails are not returned. Use for "any pending join requests", "who asked to join" or "which requests have waited longest" (for the oldest and counts by village use get_my_fpo_member_totals). For farmers already members use list_my_fpo_farmers."""
    return await record_call(config, "/fpo/farmers/join-requests", dict(page=page, pageSize=_size(pageSize)),
                             [("requests", REQUEST_ROW_FIELDS), *_PAGING], make_rows_enrich("requests", "request"))


@fpo_tool(roles=ROLES)
async def list_my_fpo_farmer_groups(config: RunnableConfig, page: Page = None, pageSize: PageSize = None):
    """The farmer groups of the signed-in FPO, newest first, one page (25 unless you pass pageSize, with the total). Each has group code (like FG-001), name, status, leader name, member count, land in acres, average acres per member, created date, days since created and is_empty. Also total_groups (active groups), farmers_in_groups, groups_created_this_month and the page's members and acres. No phone numbers. Use for "my farmer groups", "which group is biggest" or "any empty groups". For the farmers inside one group use list_my_fpo_farmer_group_members."""
    return await record_call(config, "/fpo/farmer-groups", dict(page=page, pageSize=_size(pageSize)),
                             [("groups", GROUP_ROW_FIELDS), *_PAGING, "total_groups", "farmers_in_groups", "groups_created_this_month",
                              "page_land_acres", "page_members"], add_group_list_figures)


@fpo_tool(roles=ROLES)
async def get_my_fpo_farmer_group(config: RunnableConfig, group_id: Required("Group id or display code like FG-001, from list_my_fpo_farmer_groups")):
    """One farmer group of the FPO: group code, name, status, leader name, member count, created date, days since created and is_empty. Needs the group id or code like FG-001 from list_my_fpo_farmer_groups. For the member farmers and their land totals use list_my_fpo_farmer_group_members."""
    return await record_call(config, "/fpo/farmer-groups/{group_id}", dict(group_id=group_id), GROUP_FIELDS, add_group_figures)


@fpo_tool(roles=ROLES)
async def list_my_fpo_farmer_group_members(
    config: RunnableConfig,
    group_id: Required("Group id or display code like FG-001, from list_my_fpo_farmer_groups"),
    page: Page = None,
    pageSize: PageSize = None,
):
    """The farmers in one of the FPO's groups, one page (25 unless you pass pageSize), plus group_totals over EVERY member of the group: members, total land acres, average acres, farmers with no land, by status, joined in the last 30 days and by village. Each member has name, farmer code, village, state, land in acres, status and joined date. No phone numbers or emails. Use for "who is in group FG-001" or "how much land does group FG-001 have". Needs the group id or code like FG-001 from list_my_fpo_farmer_groups. For group details only use get_my_fpo_farmer_group."""
    head = await record_call(config, "/fpo/farmer-groups/{group_id}", dict(group_id=group_id), GROUP_FIELDS, add_group_figures)
    head_body = json.loads(head[0])
    if not head_body.get("ok"):
        return head
    scan, failure = await scan_pages(config, "/fpo/farmer-groups/{group_id}/members", dict(group_id=group_id), "members", "member")
    if failure:
        return failure
    size, at = _size(pageSize), page or 1
    shown = scan.rows[(at - 1) * size:at * size]
    data = {"group": head_body.get("data"), "group_totals": group_totals(scan.rows), "members": shown, "total": len(scan.rows),
            "page": at, "total_pages": -(-len(scan.rows) // size)}
    return package_result({"data": data}, scan.source, ["group", "group_totals", ("members", MEMBER_ROW_FIELDS), *_PAGING], None, True,
                          note={"rows_shown": len(shown), "rows_total": len(scan.rows), **scan.note("members")})
