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
    """Returns the influencer's own attendance summary across activities: totals for upcoming, ongoing, attended, feedback pending, completed and missed, plus the attendance percentage. Use for "how many activities did I attend" or "what is my attendance". For the individual activities use list_influencer_activities."""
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
    """Lists the influencer's own activities calendar (demos, trainings, events) with calendar status, whether attendance was marked and whether feedback was submitted. Use for "what activities do I have this week" or "which did I miss". Filter by search text, type or status tab. For events open to join use list_influencer_upcoming_events."""
    return await call(config, "/activities/dealer/my-activities", dict(
            search=search, type_id=type_id, status=status, skip=skip, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_activity(
    config: RunnableConfig, activity_id: Required("Activity id as shown in list_influencer_activities, for example ACT00001"),
):
    """Returns the full detail of one of the influencer's activities: schedule, location, enrollment status and the influencer's own participation details. Needs the activity id from list_influencer_activities. Use for "tell me about activity ACT00001". For a summary of counts use get_influencer_activity_summary."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id))


@influencer_tool(roles=ROLES)
async def list_influencer_upcoming_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Lists events the influencer can see and join, with name, type, organizer, objective, start and end time and address. Use for "which events can I join" or "any events near me". For activities the influencer is already enrolled in use list_influencer_activities."""
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit))


@influencer_tool(roles=ROLES)
async def get_influencer_event(
    config: RunnableConfig, activity_id: Required("Event id as shown in list_influencer_upcoming_events"),
):
    """Returns the detail of one event the influencer can join, including their own details and whether they are enrolled (with enrollment date). Needs the event id from list_influencer_upcoming_events. Use for "am I enrolled in this event". To browse events use list_influencer_upcoming_events."""
    return await call(config, "/activities/dealer/events/{activity_id}", dict(activity_id=activity_id))
