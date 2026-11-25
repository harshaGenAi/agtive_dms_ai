"""Influencer events and activities: activity_service/router.py, the /activities/dealer/... routes.

_dealer_svc identifies an influencer by their own user_id (not an org id) and the router serves
INFLUENCER through the farmer-side service methods: approved activities (demos, trainings, events)
and the caller's own enrollments.

Not exposed: enroll, attendance, feedback submit and notification read/dismiss routes (writes),
exports, the activity notification routes (overlap with notifications.py) and the admin/partner
activity routes.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, influencer_tool

ROLES = ("Influencer",)


@influencer_tool(roles=ROLES)
async def get_influencer_activity_summary(config: RunnableConfig):
    """Attendance summary of the influencer's activities: attended, missed and attendance percentage."""
    return await call(config, "/activities/dealer/my-activities/summary")


@influencer_tool(roles=ROLES)
async def list_influencer_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    type_id: Text("Activity type id") = None,
    status: Text("Comma-separated tabs: upcoming, ongoing, completed, missed") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The influencer's activities calendar (demos, trainings, events) with status."""
    return await call(config, "/activities/dealer/my-activities", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_activity(
    config: RunnableConfig, activity_id: Required("Activity id as shown in list_influencer_activities, for example ACT00001"),
):
    """Full detail of one activity: schedule, location and the influencer's own participation. Needs the activity id."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", locals())


@influencer_tool(roles=ROLES)
async def list_influencer_upcoming_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Events the influencer can see and join."""
    return await call(config, "/activities/dealer/events", locals())


@influencer_tool(roles=ROLES)
async def get_influencer_event(
    config: RunnableConfig, activity_id: Required("Event id as shown in list_influencer_upcoming_events"),
):
    """Detail of one event the influencer can join, and whether they are enrolled. Needs the event id."""
    return await call(config, "/activities/dealer/events/{activity_id}", locals())
