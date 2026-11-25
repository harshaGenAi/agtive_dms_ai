"""Employee management (PRT002): user_service/router.py. The backend forces the org to the
caller's own, so a partner only ever lists its own users.

Not exposed: /users/{id} and /users/portal-user (login only, no org check), /users/roles
(unscoped, doc 6), /users/me/details, /end-users routes and every write.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Limit, Skip, SortDir, Text, call, partner_tool


@partner_tool(module="PRT002")
async def list_employees(
    config: RunnableConfig,
    search: Text("Name, email or mobile") = None,
    role_id: Text("Only users with this role id") = None,
    team_id: Text("Only users in this team") = None,
    status: Text("User status as shown in the employee list, for example Active or Inactive") = None,
    sort_by: Text("Sort column") = None,
    sort_order: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's own employees (users) with role, team and status. Use for "who
    works for me", "which employees are inactive", or to find users by role."""
    return await call(config, "/users/", locals())


@partner_tool(module="PRT002")
async def get_employee_summary(config: RunnableConfig):
    """Counts of the partner's employees by status (active, inactive, deactivated)."""
    return await call(config, "/users/summary")


@partner_tool(module="PRT002")
async def list_employee_teams(config: RunnableConfig):
    """All teams with their team_id. Call this to turn a team name into the team_id that
    list_employees filters on."""
    return await call(config, "/users/teams/dropdown")


@partner_tool(module="PRT002")
async def list_employee_statuses(config: RunnableConfig):
    """All account statuses with their ids. Call this to find the status value that
    list_employees filters on."""
    return await call(config, "/users/status-dropdown")


@partner_tool(module="PRT002")
async def list_reporting_managers(config: RunnableConfig):
    """All reporting managers (id and name), as used on employee records."""
    return await call(config, "/users/reporting-managers/dropdown")


@partner_tool(module="PRT002")
async def get_my_profile(config: RunnableConfig):
    """The signed-in user's own profile: name, role, team, reporting manager and contact
    details. Use for "what is my role" or "which team am I in"."""
    return await call(config, "/users/me")


@partner_tool(module="PRT002")
async def get_employee_login_history(
    config: RunnableConfig,
    user_id: Text("Only this employee's logins, user id from list_employees") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Login and session history of the partner's own employees: device, location, login time,
    last seen and whether the session is active or revoked. Admin only. Use for "when did X last
    log in" or "who is logged in now"."""
    return await call(config, "/users/login-history", locals())


@partner_tool(module="PRT002")
async def get_employee_audit_logs(
    config: RunnableConfig,
    action_type: Text("Kind of change, for example a user created, updated or deactivated") = None,
    search: Text("Acting user's name or email, or the affected user's name") = None,
    role: Text("Only actions by users with this role name") = None,
    status: Choice("Outcome of the action", "SUCCESS", "FAILED") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Audit trail of employee-management changes in the partner's own org: who created,
    updated, activated or deactivated a user, and when. Use for "who deactivated X" or "what
    user changes happened this week"."""
    return await call(config, "/users/audit-logs", locals())
