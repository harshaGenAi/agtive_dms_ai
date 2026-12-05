# Influencer support (no menu code: `infsupport`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Influencers have no menu modules (`@influencer_tool(roles=("Influencer",))`), so the folder uses `inf` + module name. Backend-fix id prefix: **IN-S**. Helpers reused, not copied: `tools/partner/support/metrics.py` (figures, masking, totals), `tools/partner/support/tools.py` (`_lookups`, `_resolve`), `tools/fpo/content_support/metrics.py` (field lists for a caller's own tickets, scan note, day filter) and `tools/farmer/account/totals.py` (`scan_list`). Tests: `ai-layer/tests/tools/influencer/test_influencer_support.py` (+ `influencer_support_fixture.py`, which adapts the FPO fixture). Tools: `ai-layer/tools/influencer/support/tools.py`.

## 1. Goal and scope

Answer what an influencer asks about their own support tickets: how many are open, which are waiting, how long they have waited, what the reply was, how long support takes, and how to reach support. **Out:** every write (raise, reply, edit, escalate, status, assign), the ticket WebSocket, uploads, the target picker.

## 2. Base endpoint

`{BASE}/api/v1/support/tickets/...` and `{BASE}/api/v1/support/contact` (support_service/router.py, mounted at `/support`). Header `Authorization: Bearer <token>`. An influencer's org id is its own `user_id` and it has no descendants (`router.py:27`-`:33`, `_org`: FARMER, FPO and INFLUENCER are treated alike), so list, dashboard and detail cover only tickets the influencer raised or that are assigned to it; `repo.can_view` applies the same rule on the detail route. An influencer raises tickets to a Retailer (`service.py:15`, `B2C_TARGET_ROLE`), so `assigned_role` is RETAILER and `assigned_name` the shop's business name.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Ticket counts | `GET /support/tickets/dashboard` | Tool |
| Filters | `GET /support/tickets/lookups` | Tool |
| Ticket list | `GET /support/tickets/` (`skip`, `limit`, `status_id`, `priority_id`, `category_id`) | Tool (and every page for totals) |
| One ticket | `GET /support/tickets/{ticket_id}` | Tool |
| Contact support | `GET /support/contact` (platform master data) | Tool (new) |
| Raise a ticket picker | `GET /support/tickets/targets` | Skipped (a list of retailers, other businesses) |
| Raise, comment, edit, escalate, status, assign, upload | `POST/PUT/PATCH/DELETE /support/tickets/...` | Skipped (writes) |
| Live updates | ticket WebSocket | Skipped (does not check ticket access) |

## 4. Tools before the rework (4)

`get_influencer_ticket_dashboard`, `get_influencer_ticket_lookups`, `list_influencer_tickets`, `get_influencer_ticket`. No field lists: each ticket row had about 30 fields (raised-by name, org id, code and user name, assigned org id and a user object with an email, attachment link, FreeScout id) and the detail carried the whole comment thread with commenter names. The dashboard lacked two statuses; the list had no age, no open filter and the backend default of 20 rows; nothing totalled tickets across pages.

## 5. Tool by tool

### `get_influencer_ticket_dashboard`
- **Endpoint and inputs:** `GET /support/tickets/dashboard`, plus two one-row reads of `GET /support/tickets/?status_id=IS04` and `IS07` for the statuses the backend leaves out. No inputs.
- **Total fields from the backend:** 6 (total, open, assigned, in_progress, resolved, closed).
- **Kept:** all 6.
- **Removed (not added):** none.
- **Added after processing:** `pending_customer` and `reopened` (exact), `unresolved`, `resolved_or_closed_pct`, each status's share, `split_check` (false if the seven counts do not add up).
- **Result in numbers:** 6 kept and 9 added, against 6.
- **Tool note:** `split` text if the two extra reads failed.
- **Notes and open points:** IN-S1.

### `get_influencer_ticket_lookups`
- **Endpoint and inputs:** `GET /support/tickets/lookups`. No inputs.
- **Total fields from the backend:** categories, priorities, statuses, resolution types, help topics (id and name each).
- **Kept:** all.
- **Removed (not added):** none.
- **Added after processing:** `counts` of options per group.
- **Result in numbers:** 5 lists kept and 1 added.
- **Tool note:** none.
- **Notes and open points:** the list tool takes names, so this is only to see which names exist.

### `list_influencer_tickets`
- **Endpoint and inputs:** `GET /support/tickets/`. Inputs: status, priority, category (by name, resolved to ids from the lookups; new), status_id, priority_id, category_id, open_only (new), older_than_days (new), skip, limit (default 25, was the backend's 20).
- **Total fields from the backend:** about 30 per ticket (ids, number, subject, description, raised-by org type, id, name, code and user name, attachment link, category, priority and status ids, status label, resolution type id and name and notes, help topic, assigned role, org id, name, code and user object, FreeScout id, dates, comments, escalations).
- **Kept (12):** ticket_id, ticket_number, subject, status_id, status_label, resolution_type_name, assigned_role, assigned_name, created_at, updated_at, resolved_at, closed_at.
- **Removed (not added):** description and comments (free text, in the detail tool), raised_by_* (the influencer is always the raiser), assigned_org_id, assigned_code, assigned_user_name (a person object with an email), attachment_url, freescout_conversation_id, category_id, priority_id, help_topic_id, resolution_type_id, resolution_notes.
- **Added after processing:** `category` and `priority` names, `is_open`, `age_days`, `days_to_resolve`, `days_since_update`, `comment_count`, `last_comment_on`, `escalation_count`, `description_length`, `has_attachment`; the note's `page_totals` for the page. `open_only` and `older_than_days` read every ticket and filter in the tool, so the total is exact; the note's `scan` says how many were read.
- **Result in numbers:** 12 kept and 10 added, against about 30.
- **Tool note:** page_totals; `scan` when every page was read.
- **Notes and open points:** a status name that does not exist returns the list of valid names.

### `get_influencer_ticket`
- **Endpoint and inputs:** `GET /support/tickets/{ticket_id}`. Input: ticket_id (from the list; the route checks the caller can view it).
- **Total fields from the backend:** about 30 per ticket plus per comment 9 (id, message, internal flag, commenter user id and name, commenter org type, can_edit, created_at) and per escalation 5.
- **Kept:** subject, description, status, resolution type and notes, assigned role and name, dates; per comment message, commenter org type, created_at; per escalation from_role, to_role, reason, escalated_at.
- **Removed (not added):** the same ids and person fields as the list, plus commented_by_user_id and name, is_internal_note rows are hidden by the figures, can_edit.
- **Added after processing:** `category`, `priority`, `age_days`, `days_to_resolve`, `days_since_update`, `first_response_hours`, `last_comment_by`, `comment_count`, `escalation_count`, `text_shortened`. Free text (description, comments, notes, reasons) is masked for phone numbers, emails and ID numbers and cut to 400 characters (600 for the description).
- **Result in numbers:** about 25 kept or added, against about 30 plus the nested lists.
- **Tool note:** none.
- **Notes and open points:** IN-S2.

## 6. New tools

### `get_influencer_ticket_totals` (new)
- **Reason:** "how many of my tickets are open", "how long have they waited", "how long does support take" need every ticket.
- **Endpoint and inputs:** `GET /support/tickets/`, every page (100 a page, up to 20 pages). Inputs: date_from, date_to (the day each ticket was raised), status, priority, category.
- **Kept:** no rows, only totals.
- **Removed (not added):** `top_raisers` and `open_by_assignee` (the influencer is the only raiser; the handler's names stay out).
- **Added after processing:** tickets, open, resolved or closed with share, reopened, escalated; open by age (0-2, 3-7, 8-14, 15-30, 31+ days), unassigned, older than 7 days, no update for 7 days, oldest; resolution (average days, fastest, slowest, average first response hours); by status, priority, category and month.
- **Result in numbers:** about 30 figures.
- **Tool note:** `scan` (tickets_read, tickets_matching, complete, warning when the cap is hit).
- **Notes and open points:** none.

### `get_influencer_support_contact` (new)
- **Reason:** "how do I contact support", "is support open now" had no tool.
- **Endpoint and inputs:** `GET /support/contact` (global platform data, not per user). No inputs.
- **Total fields from the backend:** customer care (phone, hours), email (address, response time), business hours.
- **Kept:** the care number and hours, support email and response time, business hours. This is the company's public care line, returned under non-masked key names on purpose.
- **Removed (not added):** none.
- **Added after processing:** `open_now` (India time) and `today_hours`.
- **Result in numbers:** about 8 fields.
- **Tool note:** none.
- **Notes and open points:** it is the only place a phone number or email is returned in this module, and it is the platform's, not a person's.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many tickets do I have open? | Tool | get_influencer_ticket_dashboard |
| How many tickets are pending my reply or reopened? | Tool | dashboard (`pending_customer`, `reopened`) |
| Show my tickets. My open complaints. | Tool | list_influencer_tickets |
| Tickets about payments with high priority | Tool | list_influencer_tickets (names) |
| Tickets open for more than a week | Compute | list_influencer_tickets (`older_than_days`) |
| What is the update on ticket SUP-123? | Tool | get_influencer_ticket |
| Who is handling my ticket? | Tool | assigned_name (the retailer's business name) |
| How long have my tickets been waiting? Oldest open ticket? | Compute | get_influencer_ticket_totals |
| How long does support take to resolve? First response? | Compute | get_influencer_ticket_totals (resolution) |
| Tickets by category or month | Compute | get_influencer_ticket_totals |
| How do I contact support? Is support open now? | Tool | get_influencer_support_contact |
| Raise a ticket, reply, escalate, close | Skipped | writes |
| Which retailers can I raise a ticket to? | Skipped | other businesses |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| IN-S1 | `GET /support/tickets/dashboard` has no Pending Customer or Reopened count (`support_service/repository.py:403`-`:410`), so its buckets do not add up to the total. | Medium | Open | The tool reads the two statuses with a one-row list call each and says when the split does not add up. |
| IN-S2 | Ticket descriptions, comments and notes are free text and can hold phone numbers, emails and ID numbers; the detail route also sends an assigned-user object with an email (`router.py:144`). | Medium | Open | Free text masked and cut; the person object is not in the field list. |
| IN-S3 | `GET /support/tickets/targets` lists every active retailer to any influencer (a list of other businesses with no relationship to the caller) (`router.py:239`-`:250`, `service.py:188`-`:195`). | Low | Open | Not exposed. |
| IN-S4 | The dashboard and list routes use `skip` and `limit` with a default of 20 and a cap of 100; there is no filter for open tickets, age or a date range. | Low | Open | The tools read every page and filter. |

## 9. Checklist and result

- [x] All 4 tools reworked; 2 new tools (totals, support contact).
- [x] No raised-by, org id, assigned org id, assigned user object, attachment link or FreeScout id in any answer; ticket text masked (asserted in the tests, including contacts hidden in the text and a person's name).
- [x] Totals read every page (130 tickets) and say when the page cap is hit.
- [x] Offline check on a fake backend with plain-code expected values: `tests/tools/influencer/test_influencer_support.py`, 8 tests passed.
- [x] Odd shapes and backend errors do not raise.
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
