"""Employee management (PRT002): user_service/router.py. The backend forces the org to the caller's own, so a partner only
ever lists its own users.

Privacy first: a user row can carry a password hash, an OTP setting, contact details and preferences. Every tool keeps only
what a question about staff needs and masks the contact (see employee_metrics.py). The fields left out, and why, are listed in
tasks/2026-12-01/partner-employees-prt002/.

Not exposed: /users/{id} and /users/portal-user (login only, no org check), /users/me/details and /me/documents (personal
details and files), /users/export and /audit-logs/export (files), /end-users routes (other portals), every write.
"""
import asyncio
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Flag, Limit, Num, Required, Skip, SortDir, Text, call, package_result, partner_tool
from tools.partner.orders import metrics as om
from tools.partner.employees.metrics import (AUDIT_FIELDS, DEFAULT_PAGE, EMPLOYEE_LIST_FIELDS, LOGIN_FIELDS, MANAGER_FIELDS, PROFILE_FIELDS,
                               ROLE_FIELDS, STATUS_FIELDS, TEAM_FIELDS, add_audit_figures, add_employee_figures,
                               add_employee_summary_figures, add_login_figures, add_login_flags, add_manager_figures,
                               add_profile_figures, add_role_figures, add_status_figures, build_employee, matches_login)
from tools.partner.employees.totals import EMPLOYEE_SCAN_FIELDS, summarise_employees
from tools.partner.orders.scan import scan_orders

# What the login-history scan reads: the session without its email, IP address or session id.
_LOGIN_SCAN: list[Any] = ["user_id", "employee_name", "device", "location", "login_at", "last_seen_at", "logged_out_at", "status",
                          "is_current"]
_EMPLOYEE_STATUSES = ("active", "inactive", "pending")


async def _lookups(config: RunnableConfig) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Role, team and reporting-manager names by id. The employee rows carry only the ids. A lookup that fails leaves its map
    empty, so the rows come back without that name instead of failing."""
    roles, teams, managers = await asyncio.gather(
        call(config, "/users/roles", dict(status_id="ALL")), call(config, "/users/teams/dropdown"),
        call(config, "/users/reporting-managers/dropdown"))

    def rows(result) -> list[dict[str, Any]]:
        body = json.loads(result[0])
        return [r for r in (body.get("data") or []) if isinstance(r, dict)] if body.get("ok") else []

    return ({str(r["role_id"]): r.get("name") for r in rows(roles) if r.get("role_id")},
            {str(r["team_id"]): r.get("team_name") for r in rows(teams) if r.get("team_id")},
            {str(r["user_id"]): r.get("manager_name") for r in rows(managers) if r.get("user_id")})


def _ids_for(names: dict[str, str], text: str | None) -> list[str]:
    """The ids whose name is `text` (any case), else those whose name contains it. An id given as the text matches itself."""
    needle = (text or "").strip().lower()
    if not needle:
        return []
    if needle in {k.lower() for k in names}:
        return [k for k in names if k.lower() == needle]
    exact = [k for k, v in names.items() if str(v).lower() == needle]
    return exact or [k for k, v in names.items() if needle in str(v).lower()]


def _empty(note: dict[str, Any]):
    """A successful answer with no rows, for a role or team name that matches nothing."""
    return package_result({"data": [], "total": 0}, {}, note=note)


# ---- employees -------------------------------------------------------------------------------------
@partner_tool(module="PRT002")
async def list_employees(
    config: RunnableConfig,
    search: Text("Part of a name or email") = None,
    role: Text("Role name, for example Accountant (the tool finds its id)") = None,
    team: Text("Team name, for example Sales (the tool finds its id)") = None,
    role_id: Text("Only users with this role id") = None,
    team_id: Text("Only users in this team id") = None,
    status: Choice("Account state: active, inactive, pending or deactivated", "active", "inactive", "pending", "deactivated") = None,
    is_manager: Flag("Only reporting managers") = None,
    reports_to: Text("Only people who report to this manager, by name") = None,
    never_logged_in: Flag("Only people who have never logged in") = None,
    inactive_for_days: Num("Only people who have not logged in for at least this many days (or never)", ge=1, le=3650) = None,
    sort_by: Choice("Sort column", "name", "email", "role", "team", "status", "created_at", "last_login") = None,
    sort_order: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of the partner's own employees (25 unless you pass a limit, at most 100, with the total), each with name, role
    and team (by name), status (Active, Inactive, Pending or Deactivated), reporting manager, last login, 2FA on or off and a
    masked email and mobile. Worked out: days_since_login, never_logged_in, login_recency and days_since_created. The note has
    page_totals for this page only. Full email and mobile numbers are never returned: if asked for one, say it is not given
    out. role and team take names. is_manager, reports_to, never_logged_in, inactive_for_days and status deactivated make the tool read
    every employee and filter here, so the total is exact. The list leaves out the signed-in user. Use for "who works for
    me", "who is in the Sales team" or "who has not logged in for 30 days". For counts use get_employee_summary or
    get_employee_totals. The last_login sort works only when the backend keeps staff in the shared database."""
    roles, teams, managers = await _lookups(config)
    role_ids = [role_id] if role_id else _ids_for(roles, role)
    team_ids = [team_id] if team_id else _ids_for(teams, team)
    if (role and not role_id and not role_ids) or (team and not team_id and not team_ids):
        return _empty({"not_found": f"no {'role' if role and not role_ids else 'team'} matches that name",
                       "roles": sorted(roles.values()) if role and not role_ids else None,
                       "teams": sorted(teams.values()) if team and not team_ids else None})
    enrich = lambda rows: add_employee_figures(rows, roles, teams, managers)
    args = dict(search=search, role_id=role_ids[0] if len(role_ids) == 1 else None,
                team_id=team_ids[0] if len(team_ids) == 1 else None,
                status=status if status in _EMPLOYEE_STATUSES else None, sort_by=sort_by, sort_order=sort_order)
    if (is_manager or reports_to or never_logged_in or inactive_for_days or status == "deactivated" or len(role_ids) > 1
            or len(team_ids) > 1):
        scan, failure = await scan_orders(config, "/users/", args, fields=EMPLOYEE_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in scan.rows:
            e = build_employee(row, today, roles, teams, managers)
            if ((not is_manager or e["is_manager"]) and matches_login(e, never_logged_in, inactive_for_days)
                    and (not reports_to or reports_to.strip().lower() in str(e["manager_name"] or "").lower())
                    and (status != "deactivated" or e["status_label"] == "Deactivated")
                    and (len(role_ids) <= 1 or str(e["role_id"]) in role_ids) and (len(team_ids) <= 1 or str(e["team_id"]) in team_ids)):
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              EMPLOYEE_LIST_FIELDS, enrich, note=scan.note())
    return await call(config, "/users/", dict(**args, skip=skip, limit=limit or DEFAULT_PAGE), fields=EMPLOYEE_LIST_FIELDS,
                      enrich=enrich)


@partner_tool(module="PRT002")
async def get_employee_summary(config: RunnableConfig):
    """Counts of the partner's employees by status: total, active, inactive, pending and deactivated, as the backend counts
    them. They can overlap: a person deactivated while their status still says active is in both active and deactivated, so
    buckets_total can be more than total (buckets_overlap says by how much). The counts leave out the signed-in user and
    system accounts. For exact counts that count each person once, use get_employee_totals (by_status, active_pct). Use this
    for "how many employees do I have". For the people themselves use list_employees."""
    return await call(config, "/users/summary", enrich=add_employee_summary_figures, record=True)


@partner_tool(module="PRT002")
async def get_employee_totals(
    config: RunnableConfig,
    role: Text("Only employees with this role, by name") = None,
    team: Text("Only employees in this team, by name") = None,
):
    """Counts over ALL the partner's employees, not one page: by status, by role, by team, the reporting managers (names),
    people without a reporting manager, login recency (today, within 7 days, within 30 days, over 30 days, never) with the
    names of those who never logged in or have not logged in for over 30 days, the share who logged in in the last 7 days,
    who has 2FA off or must reset at next login, and how many joined in the last 30 and 90 days. Names only, never emails or
    mobile numbers. Leaves out the signed-in user. Use for "how many people are in each team", "who has never logged in",
    "who has 2FA switched off" or "how many managers do I have". If the note says scan.complete is false, only the first
    employees were read."""
    roles, teams, managers = await _lookups(config)
    role_ids, team_ids = _ids_for(roles, role), _ids_for(teams, team)
    if (role and not role_ids) or (team and not team_ids):
        return _empty({"not_found": f"no {'role' if role and not role_ids else 'team'} matches that name"})
    scan, failure = await scan_orders(config, "/users/", dict(role_id=role_ids[0] if len(role_ids) == 1 else None,
                                                                team_id=team_ids[0] if len(team_ids) == 1 else None),
                                      fields=EMPLOYEE_SCAN_FIELDS)
    if failure:
        return failure
    rows = [r for r in scan.rows if (len(role_ids) <= 1 or str(build_employee(r, om._today())["role_id"]) in role_ids)
            and (len(team_ids) <= 1 or str(build_employee(r, om._today())["team_id"]) in team_ids)]
    data = {"scope": {k: v for k, v in dict(role=role, team=team).items() if v}, **summarise_employees(rows, roles, teams, managers)}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())


@partner_tool(module="PRT002")
async def list_employee_roles(
    config: RunnableConfig,
    include_inactive: Flag("Also list inactive roles") = None,
):
    """The roles an employee of the partner can have, with role_id, name, description, whether active and whether it is the
    partner's own custom role. Only the partner's roles are shown (the backend lists every organisation's). Use to answer "what
    roles do we have" or to turn a role name into a role_id. For how many people hold each role use get_employee_totals."""
    ctx = (config.get("configurable") or {}).get("user_ctx")
    org_id = getattr(ctx, "org_id", None)
    return await call(config, "/users/roles", dict(status_id="ALL" if include_inactive else None), fields=ROLE_FIELDS,
                      enrich=lambda rows: add_role_figures(rows, org_id))


@partner_tool(module="PRT002")
async def list_employee_teams(config: RunnableConfig):
    """All teams with team_id and team name. The backend lists every team on the platform, not only the partner's. Use to turn a
    team name into the team_id that list_employees filters on (list_employees also takes the team name). Not for employee records
    themselves; use list_employees."""
    return await call(config, "/users/teams/dropdown", fields=TEAM_FIELDS)


@partner_tool(module="PRT002")
async def list_employee_statuses(config: RunnableConfig):
    """All account statuses with status_id, name and filter_value (the lower-case word list_employees takes for it: the
    backend filters on that word, not on status_id). Not for employee data or counts; use list_employees or
    get_employee_summary."""
    return await call(config, "/users/status-dropdown", fields=STATUS_FIELDS, enrich=add_status_figures)


@partner_tool(module="PRT002")
async def list_reporting_managers(config: RunnableConfig):
    """The partner's reporting managers with user_id, name and a masked email, as used on employee records. Use for "who are
    the managers". For all employees use list_employees; for how many managers use get_employee_totals."""
    return await call(config, "/users/reporting-managers/dropdown", fields=MANAGER_FIELDS, enrich=add_manager_figures)


@partner_tool(module="PRT002")
async def get_my_profile(config: RunnableConfig):
    """The signed-in user's own profile: name, role, team, reporting manager, status, 2FA on or off, when the account was
    created (account_age_days) and a masked email and mobile. The full email and mobile are not given out, and nothing about
    the password or preferences. Use for "what is my role" or "which team am I in". For other employees use list_employees."""
    return await call(config, "/users/me", fields=PROFILE_FIELDS, enrich=add_profile_figures, record=True)


# ---- login history and audit -----------------------------------------------------------------------
@partner_tool(module="PRT002", roles=("Partner Admin",))
async def get_employee_login_history(
    config: RunnableConfig,
    user_id: Text("Only this employee's logins, user id from list_employees") = None,
    employee: Text("Part of an employee's name") = None,
    active_only: Flag("Only sessions that are still active") = None,
    days: Num("Only logins in the last this many days", ge=1, le=3650) = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Login history of the partner's own employees, newest first (25 unless you pass a limit, at most 100, with the total):
    employee name, device, location, login time, last seen, logout time, status (Active, Expired or Revoked) and worked-out
    login_on, days_ago, minutes_active and is_active_now. The note has page_totals (sessions, active now, by employee, device
    and place) for this page only. IP addresses and emails are not returned. employee, active_only and days make the tool read
    every session and filter here, so the total is exact. Admin only. Use for "when did X last log in" or "who is logged in
    now"."""
    if employee or active_only or days:
        scan, failure = await scan_orders(config, "/users/login-history", dict(user_id=user_id), fields=_LOGIN_SCAN)
        if failure:
            return failure
        today, needle, kept = om._today(), (employee or "").strip().lower(), []
        for row in scan.rows:
            probe = dict(row)
            add_login_flags(probe, today)
            if ((not needle or needle in probe["employee_name"].lower()) and (not active_only or probe["is_active_now"])
                    and (not days or (probe["days_ago"] is not None and probe["days_ago"] < days))):
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source, LOGIN_FIELDS,
                              add_login_figures, note=scan.note())
    return await call(config, "/users/login-history", dict(user_id=user_id, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=LOGIN_FIELDS, enrich=add_login_figures)


@partner_tool(module="PRT002")
async def get_employee_audit_logs(
    config: RunnableConfig,
    action_type: Text("Action code: USER_CREATED, USER_UPDATED, USER_ACTIVATED, USER_DEACTIVATED, USER_DELETED, ROLE_CREATED, "
                      "ROLE_UPDATED, ROLE_DELETED, LOGIN, LOGIN_FAILED or LOGOUT") = None,
    search: Text("Part of the acting user's name or email, or the target's name") = None,
    role: Text("Only actions by users with this role, by name") = None,
    status: Choice("Outcome of the action", "SUCCESS", "FAILED") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of employee-management changes in the partner's own org, newest first (25 unless you pass a limit, at most
    100, with the total): who (name and role) did what to whom, when, whether it succeeded, with action_label, created_on,
    days_ago and is_failed. Emails and phone numbers in the text are masked and the actor's email is not returned. The note has
    page_totals (failed, by action, person and role) for this page only. It covers actions by the partner's own users, so a
    platform admin's changes to them are not in it. Use for "who deactivated X", "who created this user" or "were there failed
    logins". For other records use list_audit_logs."""
    role_id = None
    if role:
        roles, _teams, _managers = await _lookups(config)
        found = _ids_for(roles, role)
        if not found:
            return _empty({"not_found": "no role matches that name", "roles": sorted(roles.values())})
        role_id = found[0]
    return await call(config, "/users/audit-logs", dict(
            action_type=action_type, search=search, role=role_id, status=status, date_from=date_from, date_to=date_to, skip=skip,
            limit=limit or DEFAULT_PAGE), fields=AUDIT_FIELDS, enrich=add_audit_figures)
