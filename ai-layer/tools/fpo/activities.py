"""FPO activities and notifications: activity_service/router.py (/activities/dealer/...) and
common/notification_router.py (/notifications).

_require_dealer / _dealer_svc accept org_type FPO and key the service on the login's own user_id
(dealer_id=str(user_id)), so an FPO sees only its own enrolments. The events list shows approved,
open events. Notifications are keyed on the login's user_id. Role: "Fpo".

Not exposed: enroll, attendance, feedback submit, notification mark-read/dismiss (writes); the
my-activities export and the QR code (files); the feedback read routes (low value for chat); the
partner-only /activities/... routes (_require_partner rejects an FPO); /activities/dealer/notifications
(the unified /notifications feed already includes ACTIVITY items).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Flag, Limit, Required, Skip, Text, call, fpo_tool

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def get_my_fpo_activity_summary(config: RunnableConfig):
    """Counts of the activities (events, demos, trainings) the signed-in FPO enrolled in: total, upcoming, ongoing, attended, missed, feedback pending and attendance percentage. Use for "how many trainings did I attend". For the actual activity rows use list_my_fpo_activities."""
    return await call(config, "/activities/dealer/my-activities/summary")


@fpo_tool(roles=ROLES)
async def list_my_fpo_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    status: Text("Comma-separated tabs: upcoming, ongoing, completed, missed") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The activities the signed-in FPO is enrolled in, with calendar status, whether attendance was marked and whether feedback was given. Use for "what events do I have coming up". Filter by status tab or search text. For only counts use get_my_fpo_activity_summary; for events not yet joined use list_fpo_open_events."""
    return await call(config, "/activities/dealer/my-activities", dict(search=search, status=status, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def get_my_fpo_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_fpo_activities, for example ACT00001")):
    """Full detail of one activity the FPO is enrolled in: calendar status, enrolment date, participant details, crop focus and product showcase. Use for "details of ACT00001". Needs the activity id from list_my_fpo_activities."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id))


@fpo_tool(roles=ROLES)
async def list_fpo_open_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Events and activities the FPO can see and enrol in: name, type, organiser, objective, start and end time and address. Use for "which events can I join". For events the FPO is already enrolled in use list_my_fpo_activities."""
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit))


@fpo_tool(roles=ROLES)
async def list_my_fpo_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Choice("Notification source", "CAMPAIGN", "ORDER", "INDENT", "ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The signed-in FPO's own notifications: title, message, source (order, indent, activity or campaign), read or unread and date. Use for "my unread notifications". Filter by read state or source. Returns one page; the total is shown."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit))
