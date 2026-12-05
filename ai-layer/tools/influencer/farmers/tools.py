"""Influencer farmer roster: influencer_service/routers/farmer_router.py.

Guarded by INFLUENCER_ONLY (org_type INFLUENCER); the service is keyed on current_user.user_id and
reads only farmers mapped to that influencer (member_status active).

Privacy: the roster rows carry the farmer's mobile (twice). Every answer is rebuilt from a whitelist
(influencer_farmers_metrics.py): name, farmer code, village, state, land and status only. No phone, email or other
personal detail is returned.

Totals: the list route returns at most 100 rows a page, so get_influencer_farmer_totals and list_influencer_farmers (with a
village) read every page inside the tool (up to 20 pages of 100) and say when the cap is hit.

Not exposed: POST/PUT /influencer/farmers (writes), and GET /influencer/farmers/{farmer_id}: it returns the farmer's full
end-user profile (KYC documents, bank and identity data), which is another person's sensitive data.
The fields left out, and why, are in tasks/2026-12-04/influencer-farmers-inffarmers/.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Choice, Num, Text, call, influencer_tool, package_result
from tools.influencer.farmers import metrics as fm
from tools.influencer.farmers import totals as ft

ROLES = ("Influencer",)
DEFAULT_PAGE = 25          # the backend's own default is 20


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_hub_summary(config: RunnableConfig):
    """Returns totals for the influencer's own farmer roster: total_farmers, farmers_onboarded_this_month and the farmers onboarded in the last 24 hours (new_in_last_24_hours, with name and farmer code). No phone numbers. Use for "how many farmers have I onboarded" or "who joined today". For new farmers in the last 7 or 30 days, by month, by village or by land use get_influencer_farmer_totals; for the full roster use list_influencer_farmers."""
    return await call(config, "/influencer/farmer-management/summary", fields=fm.SUMMARY_FIELDS, enrich=fm.add_summary_figures,
                      record=True)


@influencer_tool(roles=ROLES)
async def list_influencer_farmers(
    config: RunnableConfig,
    filter: Choice("all, or recently_onboarded (joined in the last 24 hours)", "all", "recently_onboarded") = None,
    search: Text("Farmer name or farmer code (not a phone number)") = None,
    village: Text("Village, part of the name is enough") = None,
    page: Num("Page number, from 1", ge=1) = None,
    pageSize: Num("Rows per page, 1 to 100 (25 when left out)", ge=1, le=100) = None,
):
    """Lists the farmers the influencer has onboarded, one page (25 unless you pass pageSize, with the total). Each has farmer_id, name, farmer code (display_id), village, state, land in acres, status, source, onboarded_on, days_since_onboarded and is_new (joined in the last 30 days). Phone numbers are not returned. Filter by name or farmer code (phone numbers cannot be searched), joined in the last 24 hours (not "this month"; use get_influencer_farmer_totals for that), or village (reads every farmer and filters here, so the total is exact). Use for "show my farmers", "farmers in Khed" or "find farmer Ramesh". For only counts use get_influencer_farmer_hub_summary or get_influencer_farmer_totals. The farmer_id is the filter for list_influencer_placed_orders."""
    args = dict(filter=filter, search=search)
    size, at = pageSize or DEFAULT_PAGE, page or 1
    if village:
        scan, failure = await ft.scan_roster(config, args)
        if failure:
            return failure
        kept = [r for r in scan.rows if fm.village_matches(r, village)]
        data = {"farmers": kept[(at - 1) * size:at * size], "total": len(kept), "page": at, "total_pages": -(-len(kept) // size)}
        return package_result({"data": data}, scan.source, [("farmers", fm.ROW_FIELDS), "total", "page", "total_pages"], None,
                              True, note={"rows_shown": len(data["farmers"]), "rows_total": len(kept), **scan.note("farmers")})
    return await call(config, "/influencer/farmers", dict(args, page=at, pageSize=size), fields=fm.ROW_FIELDS,
                      enrich=fm.add_roster_figures)


@influencer_tool(roles=ROLES)
async def get_influencer_farmer_totals(config: RunnableConfig):
    """Counts and totals over ALL the farmers the influencer has onboarded (not one page): how many, active and inactive, by status and by source; new farmers this month, in the last 7 and 30 days and by month; land in total, average and by size band, farmers with no land and the largest holders (names only); and farmers and acres per village and per state. No phone numbers. Use for "how many farmers per village", "who has the most land", "how many joined this month" or "how many farmers have no land". If the note says scan.complete is false, only the first farmers were read and the figures are partial."""
    scan, failure = await ft.scan_roster(config, {})
    if failure:
        return failure
    return package_result({"data": ft.summarise_roster(scan.rows)}, scan.source, None, None, True, note=scan.note("farmers"))
