"""Farmer content and events: published advisories/blogs/FAQs and activities (demos, trainings) to join.

Routes: admin_service/routers/content_routers.py (/content/, /content/{id}, /content/categories) and faq_routers.py
(/content/faqs): for any non-Super-Admin caller the backend returns only PUBLISHED, active content, so
status_id is not offered. activity_service/router.py: /activities/dealer/events, /events/{id},
/my-activities, /my-activities/summary, /my-activities/{id} go through _require_dealer / _dealer_svc,
which allow FARMER and scope by dealer_id=str(user_id), so only the farmer's own enrolments show.

Every tool keeps the fields a farmer question needs and adds worked-out ones (see farmer_learn_metrics.py, which reuses the
dealer activity helper for the events). The fields left out, and why, are in tasks/2026-12-04/farmer-learn-frmlearn/.

Not exposed: enrol, attendance, feedback submit (writes), exports, content likes/saves/comments,
partner-side /activities/ routes (partner only), activity media downloads, content languages/segments
(create-form pickers), QR code images, the feedback question set (it feeds the feedback form).
"""
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import DateFrom, DateTo, Flag, Num, Required, Skip, Text, call, farmer_tool, package_result
from tools.dealer.activities import metrics as dam
from tools.partner.orders import metrics as om
from tools.farmer.learn.scan import safe_scan
from tools.farmer.learn.metrics import (CONTENT_CATEGORY_FIELDS, CONTENT_DETAIL_FIELDS, CONTENT_LIST_FIELDS, FARMER_ACTIVITY_DETAIL_FIELDS,
                                   FARMER_ACTIVITY_LIST_FIELDS, FARMER_EVENT_DETAIL_FIELDS, FARMER_EVENT_FIELDS, FAQ_FIELDS,
                                   add_content_category_figures, add_content_detail_figures, add_content_list_figures,
                                   add_farmer_activity_detail_figures, add_faq_figures)

ROLES = ("Farmer",)
DEFAULT_PAGE = 25
LANG = Text("Reader language: en, hi, te or ta (only content published in that language is translated; English otherwise)")
_STATUS_DESC = ("Comma-separated tabs: upcoming, ongoing, completed, missed (feedback_pending also works on its own). "
                "'completed' includes attended activities still awaiting feedback.")


def _scan_note(scan) -> dict[str, Any]:
    note = scan.note()["scan"]
    return {"scan": {"activities_read": note["orders_read"], "activities_matching": note["orders_matching"],
                     **{k: v for k, v in note.items() if k in ("complete", "warning")}}}


def _day_ok(row: dict[str, Any], start: str | None, end: str | None) -> bool:
    day = om._day(row.get("start_datetime"))
    return bool(day) and (not start or day.isoformat() >= start) and (not end or day.isoformat() <= end)


# --- content and FAQs -------------------------------------------------------------------------------------------------
@farmer_tool(roles=ROLES)
async def list_farmer_content(
    config: RunnableConfig,
    content_type_id: Text("Type: BLOG, ARTICLE, VIDEO, ADVISORY or ANNOUNCE") = None,
    search: Text("Title text") = None,
    crop_id: Text("Crop id from list_farmer_crops") = None,
    category_id: Text("Content category id from list_farmer_content_categories") = None,
    language_id: Text("Language id") = None,
    lang: LANG = None,
    sort_by: Text("Sort by: published_at (newest, the default), view_count (most viewed) or title") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Published advisories, blogs, articles and videos for farmers, newest first, 25 unless you pass a limit (at most 100, with the total in rows_total). Each has the content id, type, title, sub title, a short plain-text description, author, language, publish date, days since published, views, likes, category, tags, crops, key takeaway, reading time or video length. Image links, SEO fields and counters of no use to a farmer are not returned. Use for "how do I control pests in paddy" or "latest advisories"; filter by type, crop, category or title text; sort_by view_count for the most read. For the full text use get_farmer_content; for short questions use list_farmer_faqs."""
    return await call(config, "/content/", dict(
            content_type_id=content_type_id, search=search, crop_id=crop_id, category_id=category_id, language_id=language_id, lang=lang,
            sort_by=sort_by or "published_at", skip=skip, limit=limit or DEFAULT_PAGE),
            fields=CONTENT_LIST_FIELDS, enrich=add_content_list_figures)


@farmer_tool(roles=ROLES)
async def get_farmer_content(
    config: RunnableConfig,
    content_id: Required("Content id as shown in list_farmer_content"),
    lang: LANG = None,
):
    """One published article, advisory, blog or video page as readable plain text (up to 6,000 characters, the note says when cut): title, type, author, publish date, key takeaway, reading time, the quick-overview rows, the questions and answers inside it, and the names of attached documents. Links to images, videos and files are not returned. Needs the content id from list_farmer_content. Use when the farmer picks an item, e.g. "read me that advisory" or "what does it say about dosage"."""
    return await call(config, "/content/{content_id}", dict(content_id=content_id, lang=lang),
                      fields=CONTENT_DETAIL_FIELDS, enrich=add_content_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def list_farmer_content_categories(config: RunnableConfig):
    """The content categories (topics) that advisories, blogs and articles are filed under, with their ids. Use to get a category_id for list_farmer_content, or for "what topics can I read about"."""
    return await call(config, "/content/categories", fields=CONTENT_CATEGORY_FIELDS, enrich=add_content_category_figures)


@farmer_tool(roles=ROLES)
async def list_farmer_faqs(
    config: RunnableConfig,
    search: Text("Question or answer text") = None,
    faq_category_id: Text("FAQ category: ORDERS, PRODUCTS, PAYMENTS or REWARDS") = None,
    crop_id: Text("Crop id") = None,
    lang: LANG = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Published frequently asked questions with their answers (plain text, cut at 400 characters), the category name (Orders, Products, Payments, Rewards), crop and publish date, with the total in rows_total. Filterable by text, category or crop. Use for "how do reward points work" or "how do I return a product". For longer crop advice use list_farmer_content."""
    return await call(config, "/content/faqs", dict(
            search=search, faq_category_id=faq_category_id, crop_id=crop_id, lang=lang, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=FAQ_FIELDS, enrich=add_faq_figures)


# --- events open to join ----------------------------------------------------------------------------------------------
@farmer_tool(roles=ROLES)
async def list_farmer_open_events(
    config: RunnableConfig,
    search: Text("Event name") = None,
    starts_within_days: Num("Only events that start within this many days (events already running count as 0); 7 is 'this week'", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Events, demos and trainings open to the farmer to join (approved, not over, not yet joined), soonest first, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory and worked-out figures: days_to_start, days_left (a running event), duration_hours, starts_today and is_ongoing. starts_within_days makes the tool read every open event and filter here, so the total is exact. Use for "any upcoming trainings", "which demos can I join" or "anything this week". For events already joined use list_my_farmer_activities; for one event use get_farmer_open_event."""
    if starts_within_days is not None:
        scan, failure = await safe_scan(config, "/activities/dealer/events", dict(search=search), fields=dam.ACTIVITY_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in (r for r in scan.rows if isinstance(r, dict)):
            day = om._day(row.get("start_datetime"))
            if day is None or (day - today).days <= starts_within_days:
                kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              FARMER_EVENT_FIELDS, dam.add_event_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/events", dict(search=search, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=FARMER_EVENT_FIELDS, enrich=dam.add_event_list_figures)


@farmer_tool(roles=ROLES)
async def get_farmer_open_event(config: RunnableConfig, activity_id: Required("Activity id as shown in list_farmer_open_events, for example ACT00001")):
    """One event the farmer can join: name, type, organiser, objective, start and end, venue, territory, worked-out timing (days_to_start, days_left, duration_hours, is_ongoing), whether registration is closed, and whether the farmer has already joined (is_enrolled, enrolled_at). The farmer's own contact details are not returned. Needs the activity id from list_farmer_open_events. For an event already joined use get_my_farmer_activity."""
    return await call(config, "/activities/dealer/events/{activity_id}", dict(activity_id=activity_id),
                      fields=FARMER_EVENT_DETAIL_FIELDS, enrich=dam.add_event_detail_figures, record=True)


# --- the farmer's own activities ----------------------------------------------------------------------------------------
@farmer_tool(roles=ROLES)
async def get_my_farmer_activity_summary(config: RunnableConfig):
    """Counts of the farmer's joined events by status: total, upcoming, ongoing, completed, missed, plus attended, feedback pending and the attendance percentage. Already worked out: finished (attended + missed), still_to_come (upcoming + ongoing), missed_pct, each status's share and split_check. Use for "how many trainings did I attend" or "what is my attendance". For the events themselves use list_my_farmer_activities; for groupings by type or month and what needs doing now use get_my_farmer_activity_totals."""
    return await call(config, "/activities/dealer/my-activities/summary", fields=dam.SUMMARY_FIELDS,
                      enrich=dam.add_activity_summary_figures, record=True)


@farmer_tool(roles=ROLES)
async def list_my_farmer_activities(
    config: RunnableConfig,
    search: Text("Name, activity type or location") = None,
    status: Text(_STATUS_DESC) = None,
    type_id: Text("Activity type id") = None,
    needs_action: Flag("true = only events that need the farmer to act: ongoing ones not yet attended, and attended ones awaiting feedback") = None,
    start_from: DateFrom = None,
    start_to: DateTo = None,
    upcoming_days: Num("Only events not yet started that start within this many days", ge=0, le=3650) = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """The events (demos, trainings, field days) the farmer has joined, soonest first, 25 unless you pass a limit (at most 100, with the total). Each has id, name, type, organiser, objective, start and end, venue, territory, the calendar status (UPCOMING, ONGOING, FEEDBACK_PENDING, COMPLETED, MISSED), whether attendance was marked and feedback given, and worked-out figures: status_label, days_to_start, days_left, days_since_end, duration_hours, starts_today and needs_action (Mark attendance or Give feedback). needs_action, start_from, start_to and upcoming_days make the tool read every joined event and filter here, so the total is exact. Use for "what events am I enrolled in", "my missed trainings", "what is coming up next week" or "which need my feedback". For counts use get_my_farmer_activity_summary; for events still open use list_farmer_open_events."""
    if any(v is not None for v in (needs_action, start_from, start_to, upcoming_days)):
        scan, failure = await safe_scan(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id, status=status),
                                          fields=dam.ACTIVITY_SCAN_FIELDS)
        if failure:
            return failure
        today, kept = om._today(), []
        for row in (r for r in scan.rows if isinstance(r, dict)):
            probe = dict(row)
            dam.add_activity_flags(probe, today)
            if needs_action and not probe["needs_action"]:
                continue
            if (start_from or start_to) and not _day_ok(row, start_from, start_to):
                continue
            if upcoming_days is not None and not (probe["days_to_start"] is not None and probe["days_to_start"] <= upcoming_days):
                continue
            kept.append(row)
        first = skip or 0
        return package_result({"data": kept[first:first + (limit or DEFAULT_PAGE)], "total": len(kept)}, scan.source,
                              FARMER_ACTIVITY_LIST_FIELDS, dam.add_activity_list_figures, note=_scan_note(scan))
    return await call(config, "/activities/dealer/my-activities", dict(
            search=search, type_id=type_id, status=status, skip=skip, limit=limit or DEFAULT_PAGE),
            fields=FARMER_ACTIVITY_LIST_FIELDS, enrich=dam.add_activity_list_figures)


@farmer_tool(roles=ROLES)
async def get_my_farmer_activity(config: RunnableConfig, activity_id: Required("Activity id as shown in list_my_farmer_activities, for example ACT00001")):
    """Full detail of one event the farmer joined: schedule, venue, status, worked-out timing (days_to_start, days_left, days_since_end, needs_action), whether attendance was marked and when, the farmer's own feedback (rating, products of interest, suggestion), the crop focus, the products shown at the event, and how many materials and photos are attached. Phone, email, links and GPS points are not returned. Needs the activity id from list_my_farmer_activities. Use for "when and where is my demo" or "did I give feedback"."""
    return await call(config, "/activities/dealer/my-activities/{activity_id}", dict(activity_id=activity_id),
                      fields=FARMER_ACTIVITY_DETAIL_FIELDS, enrich=add_farmer_activity_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def get_my_farmer_activity_totals(
    config: RunnableConfig,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    type_id: Text("Activity type id") = None,
    search: Text("Name, activity type or location") = None,
):
    """Totals over every event the farmer joined (every page is read, the note says how many): counts by status, attended, missed, attendance_pct, feedback_given_pct, hours attended, what needs doing now (ongoing not attended, feedback pending), the next five coming up with days_to_start, the five latest missed, and groupings by type, by organiser and by month, each with attended, missed and attendance_pct. date_from and date_to pick events by the day they start. Use for "how many trainings did I attend this year", "which type do I miss most" or "what do I need to do now". For the plain counts use get_my_farmer_activity_summary."""
    scan, failure = await safe_scan(config, "/activities/dealer/my-activities", dict(search=search, type_id=type_id), fields=dam.ACTIVITY_SCAN_FIELDS)
    if failure:
        return failure
    figures = dam.summarise_activities(scan.rows, date_from, date_to)
    figures["period"] = {"date_from": date_from, "date_to": date_to, "by": "the day the event starts"}
    return package_result({"data": figures}, scan.source, record=True, note=_scan_note(scan))
