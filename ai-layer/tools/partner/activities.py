"""Activity management (PRT006, PRT017): activity_service/router.py, scoped to the partner.

Not exposed: media list and download routes (any logged-in user can read any activity's media
by id, doc 13).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, DateFrom, DateTo, Flag, Limit, Required, Skip, SortDir, Text, call, partner_tool


@partner_tool(module="PRT006")
async def get_activity_summary(config: RunnableConfig):
    """Counts of the partner's field activities by status (upcoming, ongoing, completed and so on)."""
    return await call(config, "/activities/summary")


@partner_tool(module="PRT006")
async def list_activities(
    config: RunnableConfig,
    search: Text("Activity id or name") = None,
    status_id: Text("Activity status id, from list_activity_statuses") = None,
    type_id: Text("Activity type id, from list_activity_types") = None,
    territory: Text("Territory name") = None,
    completion_requested: Flag("true = only activities waiting for completion approval") = None,
    sort_by: Choice("Sort column", "name", "status_id", "created_at", "start_datetime") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List the partner's activities (demos, meetings, field campaigns) by status, type or territory."""
    return await call(config, "/activities/", locals())


@partner_tool(module="PRT006")
async def get_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_activities, for example ACT00001")):
    """Full detail of one activity: schedule, location, assignees and status. Needs the activity id."""
    return await call(config, "/activities/{activity_id}", locals())


@partner_tool(module="PRT006")
async def get_activity_enrollments(config: RunnableConfig, activity_id: Required("Activity id as shown in list_activities, for example ACT00001")):
    """Which dealers enrolled in one activity, with each dealer's enrollment, attendance and
    feedback status. Also lists invited dealers who have not enrolled yet. Use for "who
    enrolled", "who attended" or "who gave feedback". Needs the activity id."""
    return await call(config, "/activities/{activity_id}/enrollments", locals())


@partner_tool(module="PRT006")
async def get_activity_history(config: RunnableConfig, activity_id: Required("Activity id as shown in list_activities, for example ACT00001")):
    """Approval timeline of one activity: each action (submitted, approved, rejected, completion
    requested and so on) with who did it, their role, remarks and when. Use for "who approved
    this" or "why was it rejected". Needs the activity id."""
    return await call(config, "/activities/{activity_id}/history", locals())


@partner_tool(module="PRT006")
async def list_activity_types(config: RunnableConfig):
    """All activity types (demo, meeting, field campaign and so on) with their type_id and
    category. Call this to turn a type name into the type_id that list_activities and
    get_activity_analytics filter on."""
    return await call(config, "/activities/types")


@partner_tool(module="PRT006")
async def list_activity_statuses(config: RunnableConfig):
    """All activity statuses (upcoming, ongoing, completed and so on) with their status_id.
    Call this to turn a status name into the status_id that list_activities filters on."""
    return await call(config, "/activities/statuses")


@partner_tool(module="PRT017")
async def get_activity_analytics(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    type_id: Text("Activity type id") = None,
    trend_grouping: Choice("Trend bucket", "day", "week", "month", "quarter") = None,
):
    """Activity analytics for a period: counts, completion, attendance and per-employee
    figures with a trend. Use for "how are my field activities performing"."""
    return await call(config, "/activities/reports/analytics", locals())
