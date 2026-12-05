"""End users (Farmer, Influencer, Fpo and other mobile user types), seen by the Super Admin: user_service /users/end-users/*.

The routes are platform-wide (no organisation filter) and gated Super Admin only (SUPER_ADMIN_ONLY, plus Super Admin or the user
themselves for the detail route). Because of that gate the tools below may take a caller-supplied user id: the backend refuses
anyone else. type_name is the user type as the backend names it (Farmer, Influencer, Fpo) and is NOT checked against the user id:
the type in the path is ignored by every {user_id} route (backend problem AD-E5).

These rows are consumers, so every answer is rebuilt from a whitelist (super_admin_end_users_metrics.py): no phone, email, PAN,
Aadhaar, bank or UPI detail, address block, GPS, document link or password hash is returned, only yes/no facts ("national_id_on_file")
and names. Free text is masked. Totals over all users and all orders are read page by page inside the tool
(super_admin_end_users_totals.py, up to 30 pages of 100) and the tool says when the cap is hit.

Not exposed: create, update (PUT), land and crop deletes, the suspend/reactivate PATCH (writes), and count-by-org (any logged-in user).
The fields left out, and why, are in tasks/2026-12-04/super_admin-end_users-admend_users/.
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, Text, call, package_result, super_admin_tool
from tools.super_admin.end_users import metrics as em
from tools.super_admin.end_users import totals as et

TypeName = Required("User type name, e.g. Farmer, Influencer, Fpo")
UserId = Required("User id (UUID) from admin_list_end_users")
Rows = Num("Rows to show, 1 to 100 (25 when not given); the totals always cover every row", ge=1, le=100)
_ACCOUNT = "all (every account incl. deactivated), active, inactive (suspended + deactivated), suspended or deactivated; omitted = every non-deactivated account"


@super_admin_tool()
async def admin_list_end_users(
    config: RunnableConfig, type_name: TypeName, search: Text("Name, phone or email to look for (never shown in the answer)") = None,
    kyc_status: Text("KYC status, e.g. pending or verified") = None, territory_id: Num("Territory id") = None,
    is_active: Flag("Only active (true) or inactive (false) users") = None,
    org_id: Text("Only users linked to this partner id") = None,
    account_status: Text(_ACCOUNT) = None,
    sort_by: Choice("Sort field", "name", "created_at") = None, sort_order: Choice("Sort direction", "asc", "desc") = None,
    skip: Skip = None, limit: Limit = None,
):
    """One page of end users of one type (Farmer, Influencer, Fpo) across the platform, newest first, 25 unless you pass a limit (at most 100), with the total. Each has user_id, name, account_status (active, suspended, deactivated), deactivation_reason, KYC status, state, village, FPO name, mapped dealer name and territory, member_since and member_days, plus worked-out flags: kyc_complete, needs_kyc (active but KYC not done) and has_dealer. The note has this page's counts. No phone, email, ID number or address is returned. Use for "which farmers are suspended" or "farmers waiting for KYC". Filter by search, KYC status, territory, partner or account status. For counts over every user (by state, dealer, month) use admin_get_end_user_totals; for the headline numbers use admin_get_end_user_metrics."""
    return await call(config, "/users/end-users/{type_name}", dict(
        type_name=type_name, search=search, kyc_status=kyc_status, territory_id=territory_id, is_active=is_active, org_id=org_id,
        account_status=account_status, sort_by=sort_by, sort_order=sort_order, skip=skip, limit=limit or em.DEFAULT_PAGE),
        fields=em.LIST_FIELDS, enrich=em.add_list_figures)


@super_admin_tool()
async def admin_get_end_user_totals(
    config: RunnableConfig, type_name: TypeName, account_status: Text(_ACCOUNT + "; default all") = None,
    kyc_status: Text("Only this KYC status") = None, territory_id: Num("Only this territory id") = None,
    org_id: Text("Only users linked to this partner id") = None,
    date_from: DateFrom = None, date_to: DateTo = None,
):
    """Counts over ALL end users of one type (not one page): users, by account status (active, suspended, deactivated), by KYC status, active users still needing KYC, with a mapped dealer, FPO members and their shares, by state (top 15), top dealers and top FPOs by users, joined this month and in the last 30 days, joined by month (last 12) and the first and last join dates. date_from and date_to narrow to users who joined in that period. Use for "how many farmers per state", "which dealer has the most farmers" or "how many farmers joined last month". Counts all accounts including deactivated unless you set account_status. If note.scan.complete is false only the newest users were read and the figures are partial. For the platform's own headline cards use admin_get_end_user_metrics."""
    scan, failure = await et.scan_all(config, "/users/end-users/{type_name}", dict(
        type_name=type_name, account_status=account_status or "all", kyc_status=kyc_status, territory_id=territory_id, org_id=org_id),
        fields=em.USER_SCAN_FIELDS)
    if failure:
        return failure
    rows = scan.rows
    if date_from or date_to:
        rows = [r for r in rows if (day := em.day_iso(r.get("created_at"))) and (not date_from or day >= date_from) and (not date_to or day <= date_to)]
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(type=type_name, account_status=account_status or "all", kyc_status=kyc_status,
                                                            territory_id=territory_id, org_id=org_id, date_from=date_from, date_to=date_to).items() if v},
                            **et.summarise_end_users(rows)}
    return package_result({"data": data}, scan.source, record=True, note=et.scan_note(scan, "users"))


@super_admin_tool()
async def admin_get_end_user_metrics(config: RunnableConfig, type_name: TypeName):
    """The platform's headline counts for one end-user type (Farmer, Fpo, Influencer): total_users, active_users, suspended_users, deactivated_users, inactive_users with active_pct and inactive_pct, pending_verification (KYC pending), new_this_month, growth_rate_pct and activity_participation_pct. The note-style field means explains what each counts, and not_tracked lists the engagement figures the platform does not record (daily and monthly active users, average rating, repeat purchases and others, which the backend always sends empty). Use for "how many farmers are active" or "how many are waiting for verification". For the users themselves use admin_list_end_users; for splits by state or dealer use admin_get_end_user_totals."""
    return await call(config, "/users/end-users/{type_name}/metrics", dict(type_name=type_name), fields=em.METRICS_FIELDS,
                      enrich=em.add_metrics_figures, record=True)


@super_admin_tool()
async def admin_get_end_user(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """One end user's profile in safe form: name, display id, account status and deactivation reason, member since, gender, age, state and village, KYC status with kyc_complete, yes/no facts national_id_on_file (Aadhaar saved), tax_id_on_file (PAN saved), bank_account_on_file and documents_uploaded, FPO membership, mapped dealer, onboarding progress, subscription, and worked out: land_parcels, land_area by unit, crops_grown. FPOs add licenses, certifications and authorized_persons counts; influencers add farmers supported, working area and payout_method_set. Phone, email, ID numbers, bank details, address and GPS are never returned. Needs the type name and the user id from admin_list_end_users. Use for "show details of this farmer" or "is this farmer's KYC done"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}", dict(type_name=type_name, user_id=user_id), fields=em.DETAIL_FIELDS,
                      enrich=em.add_detail_figures, record=True)


@super_admin_tool()
async def admin_list_end_user_activities(config: RunnableConfig, type_name: TypeName, user_id: UserId, limit: Rows = None):
    """The activities (demos, trainings, events) one end user took part in, newest first, 25 unless you pass a limit: activity_id, name, location, date, days_ago and is_upcoming. Matched by mobile number, so best effort. The note has activity_totals over all of them: how many, upcoming and past, first and last date, days since the last one, by year and the top locations. The rating column is dropped (the backend never fills it). Needs the type name and the user id from admin_list_end_users. Use for "what activities has this farmer attended". For one activity's detail use admin_get_end_user_activity."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/activities", dict(type_name=type_name, user_id=user_id),
                      fields=em.ACTIVITY_FIELDS, enrich=em.make_activities_enrich(limit or em.DEFAULT_PAGE))


@super_admin_tool()
async def admin_get_end_user_activity(
    config: RunnableConfig, type_name: TypeName, user_id: UserId,
    activity_id: Required("Activity id from admin_list_end_user_activities"),
):
    """One activity in detail: name, type and category, status, timing (upcoming, ongoing, ended), start, end and duration, geography down to cluster, crop, objective, budget, organiser name and designation, target network types, the names of target dealers and their count, participants_count, deadlines, the approval history (action, who, role, remarks, date) and which sections it has. Participants' phone numbers, the organiser's phone and email, the venue address and GPS are never returned. The backend does not check that this user took part, any activity id works. Needs the type name, the user id and the activity id from admin_list_end_user_activities."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/activities/{activity_id}",
                      dict(type_name=type_name, user_id=user_id, activity_id=activity_id), fields=em.ACTIVITY_DETAIL_FIELDS,
                      enrich=em.add_activity_detail_figures, record=True)


@super_admin_tool()
async def admin_list_end_user_feedback(config: RunnableConfig, type_name: TypeName, user_id: UserId, limit: Rows = None):
    """Reviews one end user received: overall_rating, total_reviews, the rating_distribution with distribution_pct, positive_pct (4 and 5 stars), negative_pct (1 and 2 stars), the latest review date and the newest reviews (25 unless you pass a limit): product, rating, review text (contacts masked), order number and date. Needs the type name and the user id from admin_list_end_users. Use for "what ratings has this farmer received" or "any bad reviews"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/feedback", dict(type_name=type_name, user_id=user_id),
                      fields=em.FEEDBACK_FIELDS, enrich=em.make_feedback_enrich(limit or em.DEFAULT_PAGE), record=True)


@super_admin_tool()
async def admin_list_end_user_groups(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """The group(s) one end user belongs to, for an FPO: group_name, leader (a name), members_count and created_on. The backend has no group table, so an FPO always has exactly one group that holds all its members. Needs the type name and the user id from admin_list_end_users. Use for "how many members does this FPO have". For the members use admin_list_end_user_members."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/groups", dict(type_name=type_name, user_id=user_id),
                      fields=em.GROUP_FIELDS, enrich=em.add_group_figures)


@super_admin_tool()
async def admin_list_end_user_members(
    config: RunnableConfig, type_name: TypeName, user_id: UserId, search: Text("Part of a member's name") = None,
    is_active: Flag("Only active (true) or inactive (false) members") = None, limit: Rows = None,
):
    """The farmers who are members of one FPO, newest first, 25 unless you pass a limit: name, village, is_active, joined_on and days_since_joined. Phone numbers and ids are never returned. The note has member_totals over every matching member: how many, active and inactive, joined in the last 30 days, first and last join dates and the top villages. Needs the type name and the user id from admin_list_end_users. Use for "who are the members of this FPO" or "how many of its members are inactive"."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/members", dict(type_name=type_name, user_id=user_id),
                      fields=em.MEMBER_FIELDS, enrich=em.make_members_enrich(limit or em.DEFAULT_PAGE, search, is_active))


@super_admin_tool()
async def admin_list_end_user_orders(
    config: RunnableConfig, type_name: TypeName, user_id: UserId, skip: Skip = None, limit: Limit = None,
):
    """One page of orders placed by one end user, newest first, 25 unless you pass a limit (at most 100), with the total: order_number, status, ordered_on, days_since_order, num_products, quantity and order_value. The note has this page's totals. Needs the type name and the user id from admin_list_end_users. Use for "what did this farmer order". For totals over every order (value, by status and month, cancelled share) use admin_get_end_user_order_totals; for platform-wide order figures use admin_get_order_analytics."""
    return await call(config, "/users/end-users/{type_name}/{user_id}/orders", dict(
        type_name=type_name, user_id=user_id, skip=skip, limit=limit or em.DEFAULT_PAGE), fields=em.ORDER_FIELDS, enrich=em.add_order_figures)


@super_admin_tool()
async def admin_get_end_user_order_totals(config: RunnableConfig, type_name: TypeName, user_id: UserId):
    """Totals over ALL the orders one end user placed (not one page): orders, orders_excluding_cancelled, order_value (cancelled left out and reported apart with its share), avg_order_value, total_quantity, by status and by month (last 12), the largest order, first and last order dates, days since the last order and orders in the last 30 days. Needs the type name and the user id from admin_list_end_users. Use for "how much has this farmer spent", "when did they last order" or "how many orders were cancelled". If note.scan.complete is false only the newest orders were read and the figures are partial."""
    scan, failure = await et.scan_all(config, "/users/end-users/{type_name}/{user_id}/orders", dict(type_name=type_name, user_id=user_id),
                                      fields=em.ORDER_SCAN_FIELDS)
    if failure:
        return failure
    return package_result({"data": et.summarise_end_user_orders(scan.rows)}, scan.source, record=True, note=et.scan_note(scan, "orders"))
