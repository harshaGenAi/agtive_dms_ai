"""Farmer content and events: published advisories/blogs/FAQs and activities (demos, trainings) to join.

Routes: admin_service/routers/content_routers.py (/content/, /content/{id}) and faq_routers.py
(/content/faqs): for any non-Super-Admin caller the backend returns only PUBLISHED, active content, so
status_id is not offered. activity_service/router.py: /activities/dealer/events, /events/{id},
/my-activities, /my-activities/summary, /my-activities/{id} go through _require_dealer / _dealer_svc,
which allow FARMER and scope by dealer_id=str(user_id), so only the farmer's own enrolments show.

Not exposed: enrol, attendance, feedback submit (writes), exports, content likes/saves/comments,
partner-side /activities/ routes (partner only), activity media downloads, content languages/segments
(create-form pickers), QR code images.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, farmer_tool

ROLES = ("Farmer",)


@farmer_tool(roles=ROLES)
async def list_farmer_content(
    config: RunnableConfig,
    content_type_id: Text("Type: BLOG, ARTICLE, VIDEO, ADVISORY or ANNOUNCE") = None,
    search: Text("Title text") = None,
    crop_id: Text("Crop id from list_farmer_crops") = None,
    language_id: Text("Language id") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Published advisories, blogs, articles and videos for farmers, filterable by crop. Use for crop advice."""
    return await call(config, "/content/", locals())


@farmer_tool(roles=ROLES)
async def get_farmer_content(config: RunnableConfig, content_id: Required("Content id as shown in list_farmer_content")):
    """The full text of one published article, advisory or blog."""
    return await call(config, "/content/{content_id}", locals())


@farmer_tool(roles=ROLES)
async def list_farmer_faqs(
    config: RunnableConfig,
    search: Text("Question or answer text") = None,
    faq_category_id: Text("FAQ category: ORDERS, PRODUCTS, PAYMENTS or REWARDS") = None,
    crop_id: Text("Crop id") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Published frequently asked questions and answers."""
    return await call(config, "/content/faqs", locals())


@farmer_tool(roles=ROLES)
async def list_farmer_open_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Events, demos and trainings open for the farmer to join."""
    return await call(config, "/activities/dealer/events", locals())


@farmer_tool(roles=ROLES)
async def get_farmer_open_event(config: RunnableConfig, activity_id: Required("Activity id as shown in list_farmer_open_events, for example ACT00001")):
    """Details of one event open to join: date, venue, type and description."""
    return await call(config, "/activities/dealer/events/{activity_id}", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_activity_summary(config: RunnableConfig):
    """The farmer's attendance summary: attended and missed counts and attendance percentage."""
    return await call(config, "/activities/dealer/my-activities/summary")


@farmer_tool(roles=ROLES)
async def list_my_farmer_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    status: Text("Comma-separated tabs: upcoming, ongoing, completed, missed") = None,
    type_id: Text("Activity type id") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The events the farmer has joined, with status. Use for "what events am I enrolled in"."""
    return await call(config, "/activities/dealer/my-activities", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_farmer_activities, for example ACT00001")):
    """Full detail of one event the farmer joined: schedule, venue, attendance status."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", locals())
