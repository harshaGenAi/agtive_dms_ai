# Farmer learn (no menu code: `frmlearn`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Farmers have no menu modules (`@farmer_tool(roles=("Farmer",))`). Helpers: `ai-layer/tools/farmer/learn/metrics.py` (content, FAQs, farmer field lists), `farmer_learn_scan.py` (safe page scan); activities and events reuse `tools/dealer/activities/metrics.py` (imported, not changed). Tests: `ai-layer/tests/tools/farmer/test_farmer_learn.py` (+ `farmer_learn_fixture.py`; activities reuse `dealer_activities_fixture.py`). Twins: `tasks/2026-12-01/partner-content-prt020/` (content), `tasks/2026-12-01/dealer-activities-dlr012/` (activities).

## 1. Goal and scope

Answer what a farmer asks when learning and joining things: advice on a crop, an article read aloud as text, short FAQ answers, which trainings or demos are coming up (this week), which ones the farmer joined, missed, or still owes feedback for. **Out:** enrolling, marking attendance and giving feedback (writes), exports, likes, saves and comments, the feedback question set (feeds a form), media downloads and QR images, content languages and segments (create-form pickers), partner-side activity routes.

## 2. Base endpoint

`{BASE}/api/v1/content/...` (admin_service content and FAQ routers, open to any caller, non-admins get PUBLISHED and active only) and `{BASE}/api/v1/activities/dealer/...` (activity_service; farmers are allowed and scoped by their own user id, `_dealer_svc`). Header `Authorization: Bearer <token>`.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Learn, content list | `GET /content/` (content_type_id, search, crop_id, zone_id, language_id, category_id, lang, sort_by, sort_dir, skip, limit up to 100) | Tool (`list_farmer_content`; category_id, lang, sort_by are new inputs; zone_id not exposed) |
| Article page | `GET /content/{content_id}` (lang) | Tool (`get_farmer_content`) |
| Content topics | `GET /content/categories` | Tool, new (`list_farmer_content_categories`) |
| FAQs | `GET /content/faqs` (search, crop_id, zone_id, language_id, faq_category_id, lang, skip, limit up to 100) | Tool (`list_farmer_faqs`; lang is new) |
| One FAQ, FAQ categories | `GET /content/faqs/{id}`, `/content/faq-categories` | Skipped (the list has every answer; the four category ids are fixed and written in the tool) |
| Languages, segments | `GET /content/languages`, `/content/segments` | Skipped (create-form pickers) |
| Content writes, likes, saves, comments | `POST/PUT/DELETE /content/...` | Skipped (writes) |
| Enroll for Event | `GET /activities/dealer/events` | Tool (`list_farmer_open_events`; starts_within_days is new) |
| Event detail | `GET /activities/dealer/events/{id}` | Tool (`get_farmer_open_event`) |
| My Activities header | `GET /activities/dealer/my-activities/summary` | Tool (`get_my_farmer_activity_summary`) |
| My Activities | `GET /activities/dealer/my-activities` | Tool (`list_my_farmer_activities` and, new, `get_my_farmer_activity_totals`) |
| Activity detail | `GET /activities/dealer/my-activities/{id}` | Tool (`get_my_farmer_activity`) |
| Attendance, feedback, enrol, export, notifications | `POST .../attendance`, `.../feedback`, `.../enroll`, `GET .../export`, `/dealer/notifications` | Skipped (writes, a file, not a learn screen) |

## 4. Tools before the rework (8)

`list_farmer_content`, `get_farmer_content`, `list_farmer_faqs`, `list_farmer_open_events`, `get_farmer_open_event`, `get_my_farmer_activity_summary`, `list_my_farmer_activities`, `get_my_farmer_activity`. None had a field list, so the model received the whole content row (image and SEO links, author id, tag and category objects with ids, nested detail blocks), raw HTML descriptions, the FAQ rows with creator ids, and for an activity detail the farmer's own `participant_mobile` and `participant_email`. List tools asked the backend for its default page (50 for content, 10 for events). Nothing was worked out: no days to start, no needs-action, no attendance totals.

## 5. Tool by tool

### `list_farmer_content`
- **Endpoint and inputs:** `GET /content/`. Inputs: content_type_id, search, crop_id, language_id, skip, limit (**25 when not given**, at most 100); **new:** category_id, lang (en, hi, te, ta), sort_by (published_at by default, view_count, title). Not exposed: zone_id (region ids), sort_dir, status_id (admin only).
- **Total fields from the backend:** 34 per row for a non-admin (the reader shape; an admin gets 45).
- **Kept (20):** content_id, content_type_id, article_type, title, sub_title, description (plain text, cut at 300), author_name, language_name, published_on, view_count, like_count, category_name, tag_names, crop_names, key_takeaway, reading_time_minutes, duration_minutes, has_video, days_since_published, text_shortened.
- **Removed (not added):** SEO fields (slug, meta_title, meta_description); storage links (image_url, preview_url, every video, thumbnail and document link); ids (author_id, language_id, tag and category and crop ids); visibility; counters a farmer cannot use (share_count, download_count, comment_count); the farmer's own flags (is_liked_by_me, is_saved_by_me); created_at (published_on is the date a farmer sees); the raw blog_detail, knowledge_detail, video_detail blocks (their useful values are lifted); overview_items, faqs and documents (only in the detail tool); the objects tags, category and crops (names kept).
- **Added after processing:** `published_on`, `days_since_published`, `category_name`, `tag_names`, `crop_names`, `key_takeaway`, `reading_time_minutes`, `duration_minutes`, `has_video`, `text_shortened`; note `page_totals` (items, by_type, newest, most_viewed; this page only) and the backend total in `rows_total`.
- **Result in numbers:** 20 against 34.
- **Notes and open points:** FL1 (descriptions are HTML), FL3 (no way to count by type without a filter; `rows_total` with `content_type_id` gives it).

### `get_farmer_content`
- **Endpoint and inputs:** `GET /content/{content_id}`. Inputs: content_id (required); **new:** lang.
- **Total fields from the backend:** 34, with nested blocks (blog_detail 4, knowledge_detail 3, video_detail 4, each overview item 4, each FAQ 15, each document 6).
- **Kept (20):** the list fields without `description`, plus `text` (the article as plain text, cut at 6,000 characters), overview (name and value, in order), faq_list (question and answer), faq_count, documents (file name and size), document_count.
- **Removed (not added):** everything removed from the list; item_id, faq_id, document_id and the creator ids inside the nested lists; file_url of each document; video_url and thumbnail_url (a gap if farmers want the link, see FL2).
- **Added after processing:** `text` (HTML turned into plain text: tags removed, list items as "- ", entities decoded, phone numbers, emails and ID numbers masked), `overview`, `faq_list`, `documents`, `has_video`, `duration_minutes`.
- **Result in numbers:** about 22 against 34 plus the nested lists.
- **Tool note:** says when the text was cut.
- **Notes and open points:** FL1.

### `list_farmer_faqs`
- **Endpoint and inputs:** `GET /content/faqs`. Inputs: search, faq_category_id (ORDERS, PRODUCTS, PAYMENTS, REWARDS), crop_id, skip, limit (**25 when not given**, at most 100); **new:** lang. Not exposed: zone_id, language_id, status_id.
- **Total fields from the backend:** 15 per row.
- **Kept (7):** question, answer (plain text, cut at 400), category (name), faq_category_id, crop_id, published_on, answer_shortened.
- **Removed (not added):** faq_id, content_id, zone_id, language_id (ids and internal routing); status_id (always PUBLISHED); created_by, created_by_name, updated_by, published_by (people); sort_order.
- **Added after processing:** category (the readable name), published_on, answer_shortened; note `page_totals` (faqs, by_category) and `rows_total`.
- **Result in numbers:** 7 against 15.
- **Notes and open points:** FL4 (no FAQ id is returned, so an answer cut at 400 characters cannot be fetched whole; raise the question text in `search`).

### `list_farmer_open_events`
- **Endpoint and inputs:** `GET /activities/dealer/events`. Inputs: search, skip, limit (**25 when not given**, at most 100); **new:** starts_within_days (7 is "this week"). When it is given the tool reads every open event (100 a page) and filters, so the total is exact.
- **Total fields from the backend:** 15 per row.
- **Kept (10 plus 5 worked out):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address (venue), territory; days_to_start, days_left, duration_hours, starts_today, is_ongoing.
- **Removed (not added):** pincode (address block), enrollment_deadline (never set), registrationClosed (false on every listed event), status_id (always APPROVED), enrollment_id (empty here), image_url, calendar_status and the two attendance flags (empty for events not joined).
- **Added after processing:** days_to_start, days_left, duration_hours, starts_today, is_ongoing; note `page_totals` (events, starting_today, already_started, next_starts_in_days, by_type) and `scan`.
- **Result in numbers:** 15 against 15 (10 kept, 5 added, 5 removed).
- **Notes and open points:** FL5.

### `get_farmer_open_event`
- **Endpoint and inputs:** `GET /activities/dealer/events/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** 17 (15 event fields, is_enrolled, enrolled_at) plus `your_details` (5: the farmer's own name, code, territory, mobile, email) and enrollment_id.
- **Kept:** the list's 10, the 5 worked out, is_enrolled, enrolled_at, registration_closed.
- **Removed (not added):** `your_details` (the farmer's own contact details), enrollment_id, pincode, enrollment_deadline, status_id, image_url.
- **Added after processing:** the same five as the list, and `registration_closed`.
- **Result in numbers:** 18 against 17 plus `your_details`.

### `get_my_farmer_activity_summary`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/summary`. No inputs.
- **Total fields from the backend:** 8. **Kept:** all 8 (totalActivities, upcoming, ongoing, attended, feedbackPending, completed, missed, attendancePercentage). **Removed:** none.
- **Added after processing:** `finished` (attended + missed), `still_to_come` (upcoming + ongoing), `missed_pct`, `status_share_pct`, `split_check`; the definitions in the note.
- **Result in numbers:** 13 against 8.

### `list_my_farmer_activities`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities`. Inputs: search, status, type_id, skip, limit (**25 when not given**, at most 100); **new:** needs_action, start_from, start_to, upcoming_days (these make the tool read every joined event and filter, so the total is exact).
- **Total fields from the backend:** 19 per row (plus a `summary` the tool does not use).
- **Kept (13 plus 7 worked out):** activity_id, name, type_id, type_name, organized_by, objective, start_datetime, end_datetime, geo_address, territory, status_id, calendar_status, attendance_marked, feedback_submitted; status_label, days_to_start, days_left, days_since_end, duration_hours, starts_today, needs_action.
- **Removed (not added):** pincode, enrollment_deadline, registrationClosed, image_url, enrollment_id.
- **Added after processing:** the seven above; note `page_totals` (by_status, needs_action) and `scan`.
- **Result in numbers:** 21 against 19.
- **Notes and open points:** FL5.

### `get_my_farmer_activity`
- **Endpoint and inputs:** `GET /activities/dealer/my-activities/{activity_id}`. Input: activity_id.
- **Total fields from the backend:** 28 at the top level (15 event fields, 8 enrolment fields including `participant_mobile` and `participant_email`, crop_focus, product_showcase, media, attendance with 6, feedback with 6).
- **Kept:** the event fields, status, enrolled_at, the seven worked-out figures, attended, attendance_marked_at, location_captured, feedback_submitted, feedback_given_at, feedback_rating, feedback_products_interested, feedback_high_demand_product, feedback_suggestion, crop_focus (names), products_shown (name and brand only), products_shown_count, material_count, photo_count.
- **Removed (not added):** the farmer's own contact details (participant_mobile, participant_email, participant_name, participant_territory), participant_code, enrollment_id, pincode, enrollment_deadline, registrationClosed, every storage link (image_url, media urls, qr_image_url), the GPS point (only `location_captured` stays), the product quantity (a dealer figure, not a farmer's).
- **Added after processing:** the figures of the dealer helper, with free feedback text masked and cut.
- **Result in numbers:** about 33 against 28.

## 6. New tools

### `get_my_farmer_activity_totals`
- **Reason:** "how many trainings did I attend this year", "which type do I miss most", "what do I need to do now" need totals over every joined event, not one page.
- **Endpoint and inputs:** reads every page of `GET /activities/dealer/my-activities` (100 a page, at most 20 pages). Inputs: date_from, date_to (by start day), type_id, search.
- **Total fields from the backend:** 19 per row, 6 kept for the scan.
- **Added:** activities, by_status, attended, missed, finished, attendance_pct, feedback_given_pct, hours_attended, needs_action (count and the first ten), next_up (five), recent_missed (five), by_type, by_organiser, by_month; note `scan`.

### `list_farmer_content_categories`
- **Reason:** `list_farmer_content` takes a `category_id` (a UUID) and the farmer needs the topic names to choose one.
- **Endpoint and inputs:** `GET /content/categories`. No inputs.
- **Total fields from the backend:** 3 (category_id, name, created_at). **Kept:** category_id, name. **Removed:** created_at.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How do I control pests in paddy? Latest advisories | Tool | list_farmer_content (crop_id, search) |
| Show only videos / blogs | Tool | content_type_id |
| What are the most read articles? | Tool | sort_by view_count |
| Read me that advisory / what does it say about dosage | Tool | get_farmer_content (plain text) |
| Show it in Hindi or Telugu | Tool | lang |
| What topics can I read about? | Tool | list_farmer_content_categories |
| How many videos are there? | Compute | rows_total with content_type_id VIDEO |
| How do reward points work? How do I return a product? | Tool | list_farmer_faqs |
| Any trainings or demos this week? | Compute | list_farmer_open_events (starts_within_days 7) |
| What is the next event and how many days away? | Compute | days_to_start, next_starts_in_days |
| Is the event free / where is it? | Tool | get_farmer_open_event (venue, territory) |
| Have I already joined event X? | Tool | get_farmer_open_event (is_enrolled) |
| How many trainings did I attend? What is my attendance? | Tool | get_my_farmer_activity_summary |
| Which events am I enrolled in? What did I miss? | Tool | list_my_farmer_activities (status) |
| What needs my feedback or attendance now? | Compute | needs_action |
| What is coming up next week in my calendar? | Compute | upcoming_days |
| Which type of event do I miss most? Which month was my attendance lowest? | Compute | get_my_farmer_activity_totals |
| When and where is my demo? Did I give feedback? | Tool | get_my_farmer_activity |
| Enrol me / mark my attendance / give feedback | Skipped | writes |
| Give me the video link or the download link | Gap | links are not returned (FL2) |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| FL1 | Content and FAQ descriptions are stored as HTML, so every consumer has to strip tags. | Low | Open | The tool converts to plain text and masks contact details. |
| FL2 | Video and document links are plain storage URLs; the AI layer cannot tell whether a link is signed or private, so it returns none. A farmer cannot be given the link to a video. | Medium | To verify | Names, sizes and durations only. |
| FL3 | The content list returns no counts by type, category or crop, only a total for the current filter. | Low | Open | `rows_total` with a filter. |
| FL4 | FAQ rows are cut at 400 characters in the list and the AI layer drops `faq_id`, so a long answer cannot be fetched whole. The detail route `/content/faqs/{id}` exists but is not exposed. | Low | Open | Answers are cut at 400; the model can search with the question text. |
| FL5 | `/activities/dealer/events` has no date filter; `/dealer/my-activities` has none either. Calendar status is computed in Python per request. | Medium | Open | Every page is read inside the tool and filtered here. |
| FL6 | The activity detail returns the farmer's own phone and email (`participant_mobile`, `participant_email`) and the event detail returns them in `your_details`. | Medium | Open | Dropped by the field list. |
| FL7 | An admin gets 45 fields per content row; a reader gets 34. The deployed backend may differ from the repo. | Low | To verify | The tool names the keys it keeps; missing keys are left out, not an error. |
| FL8 | The activity routes are named `/dealer/...` and shared by farmers, dealers, FPOs and influencers; a farmer's `territory`, `organized_by` and event visibility rules are not documented for farmers. | Low | To verify | The dealer helper is reused unchanged. |

## 9. Checklist and result

- [x] All 8 tools reworked, 2 added; no phone, email, ids, SEO fields, links or GPS in the answers (asserted in the tests).
- [x] Every activity and event total reads every page (cap 20 pages of 100; the note says when it is hit).
- [x] Article text readable (HTML to text, masked, cut and flagged).
- [x] Offline check with a fake backend, expected values from plain code: `tests/tools/farmer/test_farmer_learn.py`, 14 tests passed.
- [x] Odd shapes (empty list, text, null data, wrong types, 500) do not raise (`farmer_learn_scan.safe_scan` wraps the shared scan, which raises on `"data": null`).
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
