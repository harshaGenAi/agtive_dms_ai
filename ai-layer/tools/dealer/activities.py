"""Dealer activities (DLR012): activity_service/router.py, the /activities/dealer/... routes.
These are tied to the caller's own entity (doc 13).

Note: the code seed gives DLR012 to both "Activity Management" and "Non-Partner Catalog" (doc 1).
Check a real dealer menu to see which one the database kept.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, dealer_tool


@dealer_tool(module="DLR012")
async def get_my_activity_summary(config: RunnableConfig):
    """Counts of the activities the dealer is enrolled in, by status (upcoming, ongoing, completed, missed)."""
    return await call(config, "/activities/dealer/my-activities/summary")


@dealer_tool(module="DLR012")
async def list_my_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    type_id: Text("Activity type id") = None,
    status: Text("Comma-separated tabs: upcoming, ongoing, completed, missed. 'completed' includes "
                 "attended activities still awaiting feedback.") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The activities (demos, trainings, events) the dealer is enrolled in, with colour-coded
    status. Use for "what activities do I have this month"."""
    return await call(config, "/activities/dealer/my-activities", locals())


@dealer_tool(module="DLR012")
async def get_my_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_activities, for example ACT00001")):
    """Full detail of one activity the dealer is enrolled in: schedule, location and status. Needs the activity id."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", locals())


@dealer_tool(module="DLR012")
async def list_upcoming_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Events and activities the dealer can see and join."""
    return await call(config, "/activities/dealer/events", locals())
