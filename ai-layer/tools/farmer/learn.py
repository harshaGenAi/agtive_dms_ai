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
    """Published advisories, blogs, articles and videos for farmers: title, type, short description and content id. Use for "how do I control pests in paddy" or "latest advisories"; filter by type, crop or title text. One page, at most 100 shown. For the full text use get_farmer_content; for short questions use list_farmer_faqs."""
    return await call(config, "/content/", dict(
            content_type_id=content_type_id, search=search, crop_id=crop_id, language_id=language_id, skip=skip,
            limit=limit))


@farmer_tool(roles=ROLES)
async def get_farmer_content(config: RunnableConfig, content_id: Required("Content id as shown in list_farmer_content")):
    """The full text of one published article, advisory or blog, with its title and type. Needs the content id from list_farmer_content. Use when the farmer picks an item, e.g. "read me that advisory"."""
    return await call(config, "/content/{content_id}", dict(content_id=content_id))


@farmer_tool(roles=ROLES)
async def list_farmer_faqs(
    config: RunnableConfig,
    search: Text("Question or answer text") = None,
    faq_category_id: Text("FAQ category: ORDERS, PRODUCTS, PAYMENTS or REWARDS") = None,
    crop_id: Text("Crop id") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Published frequently asked questions with their answers, filterable by category (orders, products, payments, rewards) or crop. Use for "how do reward points work" or "how do I return a product". For longer crop advice use list_farmer_content."""
    return await call(config, "/content/faqs", dict(
            search=search, faq_category_id=faq_category_id, crop_id=crop_id, skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def list_farmer_open_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """Events, demos and trainings open for the farmer to join: name, type, organizer, start and end date and address. Use for "any upcoming trainings" or "which demos can I join". For events already joined use list_my_farmer_activities."""
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def get_farmer_open_event(config: RunnableConfig, activity_id: Required("Activity id as shown in list_farmer_open_events, for example ACT00001")):
    """Details of one event open to join: date, venue, type and description, and whether the farmer is already enrolled. Needs the activity id from list_farmer_open_events. For an event already joined use get_my_farmer_activity."""
    return await call(config, "/activities/dealer/events/{activity_id}", dict(activity_id=activity_id))


@farmer_tool(roles=ROLES)
async def get_my_farmer_activity_summary(config: RunnableConfig):
    """The farmer's attendance summary across events: total, upcoming, ongoing, attended, missed and completed counts, feedback pending and attendance percentage. Use for "how many trainings did I attend". Numbers only: for the events themselves use list_my_farmer_activities."""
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
    """The events the farmer has joined, with status (upcoming, ongoing, completed, missed) and whether attendance and feedback are done. Use for "what events am I enrolled in" or "my missed trainings"; filter by status. For counts use get_my_farmer_activity_summary; for events still open use list_farmer_open_events."""
    return await call(config, "/activities/dealer/my-activities", dict(
            search=search, status=status, type_id=type_id, skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def get_my_farmer_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_farmer_activities, for example ACT00001")):
    """Full detail of one event the farmer joined: schedule, venue, attendance status and the farmer's own enrolment details. Needs the activity id from list_my_farmer_activities. Use for "when and where is my demo"."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id))
