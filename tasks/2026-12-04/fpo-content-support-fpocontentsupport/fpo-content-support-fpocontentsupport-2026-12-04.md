# FPO content and support (no menu code: `fpocontentsupport`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. FPOs have no menu modules (`@fpo_tool(roles=("Fpo", "FPO"))`). Code: `ai-layer/tools/fpo/content_support/tools.py`, helper `ai-layer/tools/fpo/content_support/metrics.py` (field lists, scan note, day filter); the arithmetic is reused from `tools/partner/support/metrics.py` and `tools/farmer/learn/metrics.py` (imported, not changed). Tests: `ai-layer/tests/tools/fpo/test_fpo_content_support.py` (+ `fpo_content_support_fixture.py`). Twins: `tasks/2026-12-04/farmer-learn-frmlearn/` (content), `tasks/2026-12-04/farmer-account-frmaccount/` (support), `tasks/2026-12-01/partner-support-prt015/`.

## 1. Goal and scope

Answer what an FPO asks about reading material and its own support tickets: which advisories exist for a crop, what does an article say, how many tickets are open, how old, who has them, what did support reply, how do I reach support. **Out:** every write (raise, reply, edit, escalate, status, assign, upload), the create-form picker `/support/tickets/targets`, the ticket WebSocket, content create/engage/comment/saved routes, FAQ routes (no FPO tool asks for them), content language and segment pickers.

## 2. Base endpoint

`{BASE}/api/v1/` + `content` (admin_service content_routers), `support/tickets` and `support/contact` (support_service). Header `Authorization: Bearer <token>`.

How `org_type == FPO` is scoped (read in the backend, not assumed):
- **Tickets.** `support_service/router.py _org()`: for FARMER, FPO and INFLUENCER the org id is the login's own `user_id`, so an FPO sees exactly its own tickets, as a farmer does (no descendants). The FPO raises tickets to a **Partner** when verified, or a **Dealer** when not yet verified (`service.py B2C_TARGET_ROLE`, the targets route), so `assigned_role` is PARTNER or DEALER, not RETAILER as for a farmer. Ticket rows carry the FPO's own name and user name as the raiser: dropped.
- **Content.** `content_routers.py` and `ContentService.list_contents`: everyone except Super Admin and Partner Admin gets PUBLISHED, active content only, with the trimmed reader field set. Content aimed at a restricted audience segment is shown only when the segment name equals the viewer's `org_type` (`content_repository._audience_filter`), so an FPO also sees content targeted at "FPO". No other FPO-specific rule.
- **Contact.** `/support/contact` is global company data (no login scope).

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Content list | `GET /content/` (content_type_id, search, crop_id, zone_id, language_id, category_id, sort_by, sort_dir, lang, skip, limit up to 100) | Tool `list_fpo_content` (category_id, lang, sort_by are new inputs) |
| Content page | `GET /content/{content_id}` (lang) | Tool `get_fpo_content_item` (lang new) |
| Ticket counts | `GET /support/tickets/dashboard` | Tool `get_my_fpo_ticket_dashboard` |
| Ticket list | `GET /support/tickets/` (status_id, priority_id, category_id, skip, limit up to 100) | Tool `list_my_fpo_tickets` |
| Ticket page | `GET /support/tickets/{ticket_id}` | Tool `get_my_fpo_ticket` |
| Ticket totals | `GET /support/tickets/` read page by page, `GET /support/tickets/lookups` | Tool, new `get_my_fpo_ticket_totals` |
| Contact | `GET /support/contact` | Tool `get_fpo_support_contact` |
| Lookups | `GET /support/tickets/lookups` | Used inside the tools (names to ids); no separate tool |
| Content pickers | `GET /content/categories`, `/languages`, `/segments`; `GET /content/faqs` | Skipped (the farmer has `list_farmer_content_categories` and `list_farmer_faqs`; an FPO tool can be added if asked) |
| Raise and reply | `POST /support/tickets/`, `POST .../comments`, `PUT/DELETE .../comments/{id}`, `PATCH .../escalate`, `.../status`, `.../assign`, `POST /support/tickets/upload-photo` | Skipped (writes) |
| Target picker | `GET /support/tickets/targets` | Skipped (feeds the raise form) |
| Ticket WebSocket | `/support/tickets/ws/{ticket_id}` | Skipped |
| Content writes | `POST/PUT/DELETE /content/...`, publish, availability, uploads, engagement, comments, saved | Skipped (writes, per-user state) |

## 4. Tools before the rework (6)

`list_fpo_content`, `get_fpo_content_item`, `get_my_fpo_ticket_dashboard`, `list_my_fpo_tickets`, `get_my_fpo_ticket`, `get_fpo_support_contact`. None had a field list: the raw backend rows went through (45 fields per content row with image, SEO and author ids; 30 per ticket with the raiser's names and the assignee's user object, which holds an email), limits were the backend default of 10, and nothing was totalled.

## 5. Tool by tool

### `list_fpo_content`
- **Endpoint and inputs:** `GET /content/`. Inputs: content_type_id, search, crop_id, skip, limit (1 to 100; **25 when not given**), **new:** category_id, lang, sort_by (published_at default, view_count, title). Not exposed: status_id (Super Admin only), zone_id, language_id, sort_dir.
- **Total fields from the backend:** about 45 per row (plus nested tags, category, crops, blog/knowledge/video detail).
- **Kept (20):** content_id, content_type_id, article_type, title, sub_title, description (plain text, 300 characters, text_shortened), author_name, language_name, published_on, view_count, like_count, category_name, tag_names, crop_names, key_takeaway (masked), reading_time_minutes, duration_minutes, has_video, text_shortened; plus days_since_published.
- **Removed (not added):** image, preview, video and document links; SEO fields (slug, meta title, meta description); user ids (author_id, created_by); language_id, visibility, status fields; counters an FPO cannot act on (share, download, comment counts); the reader's own liked and saved flags; created_at; nested blog/knowledge/video blocks beyond the three facts above.
- **Added after processing:** days_since_published; note `page_totals` (items, by_type, newest, most_viewed) for the page only.
- **Result in numbers:** 20 kept or added, against about 45.
- **Tool note:** `rows_total` is the backend total; `page_totals` says it covers this page only.
- **Notes and open points:** FPO-S4 (audience segments), FPO-S5 (HTML in the description).

### `get_fpo_content_item`
- **Endpoint and inputs:** `GET /content/{content_id}`. Inputs: content_id, **new:** lang.
- **Total fields from the backend:** about 45, plus overview rows, FAQ rows (9 each) and documents (7 each).
- **Kept:** the list fields except `description`, plus `text` (the page as plain text, 6,000 characters), overview (name, value), faq_list (question, answer), faq_count, documents (file name, size), document_count.
- **Removed (not added):** as for the list, plus every file link, FAQ ids and authors, document ids and upload times.
- **Added after processing:** text (HTML turned into lines and list items, scripts removed, entities decoded, phone numbers, emails and ID numbers masked), counts.
- **Result in numbers:** about 27 against about 60.
- **Tool note:** says when the text was cut to 6,000 characters.
- **Notes and open points:** FPO-S5.

### `get_my_fpo_ticket_dashboard`
- **Endpoint and inputs:** `GET /support/tickets/dashboard` plus two `GET /support/tickets/?status_id=IS04` and `IS07` (limit 1) reads for the totals. No inputs.
- **Total fields from the backend:** 6 (total, open, assigned, in_progress, resolved, closed).
- **Kept (6):** all of them.
- **Removed (not added):** none.
- **Added after processing (6):** pending_customer and reopened (exact), unresolved (not resolved or closed), resolved_or_closed_pct, status_share_pct (seven statuses), split_check (false if the seven counts do not add up to total).
- **Result in numbers:** 12 against 6.
- **Notes and open points:** FPO-S1 (the dashboard has no buckets for Pending Customer and Reopened). If the extra reads fail the note says so and the six backend counts are still returned.

### `list_my_fpo_tickets`
- **Endpoint and inputs:** `GET /support/tickets/`. Inputs: status_id, priority_id, category_id, skip, limit (25 default, at most 100), **new:** status, priority, category (by name, turned into ids from the lookups), open_only, older_than_days. The last two (and nothing else) make the tool read every page and filter here, so the total is exact.
- **Total fields from the backend:** 30 per ticket, 8 per comment, 5 per escalation.
- **Kept (12):** ticket_id, ticket_number, subject, status_id, status_label, resolution_type_name, assigned_role, assigned_name, created_at, updated_at, resolved_at, closed_at.
- **Removed (not added):** description and comments (the list never carries ticket text), raised_by_* (5 fields: the FPO itself), assigned_user_name (an object with a staff name and email), assigned_org_id and assigned_code, attachment_url, freescout_conversation_id, help_topic_id, resolution_type_id and resolution_notes, category_id, priority_id (replaced by names), escalation rows (counted).
- **Added after processing (10):** category, priority (names), is_open, age_days, days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count, has_attachment.
- **Result in numbers:** 22 against 30.
- **Tool note:** `page_totals` (tickets, open, by status, oldest open, unassigned) for the page; `scan` (tickets_read, tickets_matching, complete) when a filter reads every page.
- **Notes and open points:** FPO-S2, FPO-S3. An unknown status or category name returns the list of valid names.

### `get_my_fpo_ticket`
- **Endpoint and inputs:** `GET /support/tickets/{ticket_id}`. Input: ticket_id.
- **Total fields from the backend:** 30, plus comments (8 each) and escalations (5 each).
- **Kept (about 20):** the list fields plus description, resolution_notes, comments (message, commented_by_org_type, created_at) and escalations (from_role, to_role, reason, escalated_at).
- **Removed (not added):** as for the list, and per comment the author's id and name, comment id, can_edit, is_internal_note.
- **Added after processing:** the ten list figures plus first_response_hours, last_comment_by, text_shortened. Every text is masked (phone numbers, emails, ID numbers) and cut to 400 characters.
- **Result in numbers:** about 30 against 30 plus nested.
- **Notes and open points:** FPO-S2. Internal notes are never returned to the raiser by the backend.

### `get_my_fpo_ticket_totals` (new)
- **Why:** "how many of my tickets are open", "how old", "how long did support take" need every ticket, and the dashboard has neither ages nor groupings.
- **Endpoint and inputs:** `GET /support/tickets/` read page by page (up to the scan cap), `GET /support/tickets/lookups`. Inputs: date_from, date_to (the day the ticket was raised), status, priority, category (names).
- **Returns:** tickets (count, open, resolved_or_closed and share), reopened, escalated; the open ones by age (0-2, 3-7, 8-14, 15-30, 31+ days), unassigned, older than 7 days, no update for 7 days, the oldest; resolution (average, fastest, slowest days to resolve, average first response in hours); by status, priority, category and month. `top_raisers` and `open_by_assignee` are removed (the FPO is the only raiser; handler staff names stay out).
- **Tool note:** `scan` with tickets_read, tickets_matching, complete and a warning when the cap is hit.

### `get_fpo_support_contact`
- **Endpoint and inputs:** `GET /support/contact`. No inputs.
- **Total fields from the backend:** customerCare (phone, display hours), email (address, response time note), businessHours (days, hours), plus ids and flags.
- **Kept (7):** customer_care_number, customer_care_hours, support_email, email_response_time, businessHours (days, hours), open_now, today_hours.
- **Removed (not added):** ids, flags, timestamps.
- **Added after processing:** open_now and today_hours (India time).
- **Notes and open points:** this is the company's public customer care line, the one contact the tool returns on purpose.

## 6. New tools

Only `get_my_fpo_ticket_totals` (above). The dashboard was extended in place (two statuses added), not duplicated.

## 7. Questions

| # | Question | Tool | Status | Check |
|---|---|---|---|---|
| 1 | Any advisories for paddy this season? | `list_fpo_content` (crop_id from `list_fpo_crops`) | Tool | filter reaches backend |
| 2 | Show the latest announcements | `list_fpo_content` (type ANNOUNCE) | Tool | ok |
| 3 | Which article is read the most? | `list_fpo_content` sort_by view_count | Tool | ok |
| 4 | What does that advisory say about dosage? | `get_fpo_content_item` | Tool | plain text, no links, no contacts |
| 5 | How many open tickets do we have? | `get_my_fpo_ticket_dashboard` | Compute | counts equal a plain count of the fixture, split_check true |
| 6 | Which tickets are older than a week and still open? | `list_my_fpo_tickets` older_than_days | Compute | every page read (130 tickets, 2 pages); equals plain filter |
| 7 | How many tickets were raised this month, and how many are resolved? | `get_my_fpo_ticket_totals` date_from/date_to | Compute | equals plain count |
| 8 | Which category has the most tickets? | `get_my_fpo_ticket_totals` by_category | Compute | equals plain Counter |
| 9 | How long does support take to resolve? | `get_my_fpo_ticket_totals` resolution | Compute | ok |
| 10 | What was the reply on SUP-0002? | `list_my_fpo_tickets` then `get_my_fpo_ticket` | Combine | text masked, last_comment_by PARTNER |
| 11 | Who is handling my ticket? | `list_my_fpo_tickets` assigned_role, assigned_name | Tool | Partner name, no staff names |
| 12 | What is the helpline number and is it open now? | `get_fpo_support_contact` | Tool | open_now computed |
| 13 | Show my tickets by a person who raised them | none | Gap (skipped) | the FPO is the only raiser |
| 14 | Raise or reply to a ticket | none | Skipped (write) | out of scope |

Result of the offline check (`tests/tools/fpo/test_fpo_content_support.py`, 13 tests, plain-code ground truth over 130 tickets): no WRONG. The scan-cap test (2,205 tickets) shows `complete: false` with a warning.

## 8. Backend fixes

| ID | Problem | Where | Impact | Status | What the AI layer does today |
|---|---|---|---|---|---|
| FPO-S1 | The dashboard has no bucket for Pending Customer (IS04) and Reopened (IS07), so its buckets never add up to total | `support_service` dashboard | Medium | Open | two extra count reads, `split_check` |
| FPO-S2 | Ticket description and comments are free text and can hold phone numbers, emails and ID numbers | `support_service/router.py _fmt` | Medium | Open | masked and cut to 400 characters; never in a list |
| FPO-S3 | An FPO's own list repeats its own name, code and user name on every row, and the assignee's user object carries an email | `_fmt` raised_by_*, assigned_user_name | Low | Open | dropped by the field list |
| FPO-S4 | Content restricted to a segment shows only when the segment name equals the org type; this is invisible to the caller, so "why can I not see X" has no answer | `content_repository._audience_filter` | Low | To verify | none (documented) |
| FPO-S5 | Content descriptions and FAQ answers are stored as HTML | content rows | Low | Open | converted to plain text |

## 9. Checklist

- [x] Endpoints collected (routers read, writes and other portals' routes noted)
- [x] Tools recorded, field counts per row, kept and removed lists written
- [x] 1 new tool (ticket totals); dashboard completed in place
- [x] List tools ask for 25 rows; totals read every page up to the cap and say when it is hit
- [x] Privacy: no phone, email, PAN, bank or staff names; ticket text masked
- [x] Tests: `tests/tools/fpo/test_fpo_content_support.py` 13 passed; `test_core.py`, `test_new_reads.py` pass
- [x] `tools-md-rows.md` written (the lead merges it; `tools/fpo/TOOLS.md` not edited)
- [ ] Not committed (by instruction)

Note for the lead: `tests/tools/fpo/test_fpo_tools.py::test_fpo_tools_exist` asserts at most 45 FPO tools; the count is now 48 with the other FPO modules, so the upper bound needs raising.
