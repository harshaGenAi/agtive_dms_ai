# Partner support tickets (PRT015): module file (2026-12-01)

Menu module PRT015 "Support Tickets". Backend: `support_service` (`router.py`, `service.py`, `repository.py`, mounted at `/api/v1/support`). Tools: `ai-layer/tools/partner/support/tools.py`; helper `support_metrics.py`; tests `ai-layer/tests/tools/partner/test_partner_support.py` and `test_partner_support_questions.py`, fixture `partner_support_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Make every read question a partner can ask about support tickets (their own and those of the dealers, sub-dealers and retailers under them) answerable from the tools, with the numbers already worked out, and write down every field left out so it can be added back.

**In scope:** the read routes: list, one ticket, dashboard counts, lookups and the contact route.
**Out of scope:** writes (raise, reply, edit/delete comment, escalate, status, assign, photo upload); `/tickets/targets` (feeds the raise-a-ticket form, for Farmer/Influencer/FPO); the ticket WebSocket (it does not check ticket access, see SU2).

## 2. Privacy decision (ticket text)

A ticket's free text (description, replies, resolution notes, escalation reasons) is where customers type phone numbers and emails. Decision:
- **List tools and totals never return any free text** (only its length, the number of replies and the date of the last one).
- **`get_support_ticket` returns the text, scrubbed** (emails, phones, PAN, GST and Aadhaar masked by the project's `app.bulk.scrub`, plus our own mask for numbers written in groups such as `98765 43210`, which that scrubber misses) **and cut** to 600 characters for the description and 400 for each reply, note or reason. `text_shortened` says when anything was cut. This keeps "what is the update on ticket X" answerable.
- Attachment links, internal ids and the helpdesk conversation id are never returned. Person names are kept (`raised_by_user_name`, `assigned_user_name`, `commented_by_user_name`); if a name arrives as an object `{name, email, avatar_url}` only the name is kept.
- The trimmer is not relied on: it masks only keys named exactly mobile, email, phone or contact_number.

## 3. All backend endpoints

| # | Method | Path | What it is | Status |
|---|---|---|---|---|
| 1 | GET | `/support/tickets/` | List visible tickets (3 filters, 20 a page, 100 max) | Tool `list_support_tickets` |
| 2 | GET | `/support/tickets/{ticket_id}` | One ticket with replies and escalations | Tool `get_support_ticket` |
| 3 | GET | `/support/tickets/dashboard` | Counts by status (6 of the 7 statuses, SU1) | Tool `get_support_dashboard` (completes it) |
| 4 | GET | `/support/tickets/lookups` | Categories, priorities, statuses, resolution types, help topics | Tool `get_support_ticket_lookups` |
| 5 | GET | `/support/contact` | Care phone, email, business hours | Tool `get_support_contact` |
| 6 | GET | `/support/tickets/targets` | Raise-a-ticket picker | Skipped (Farmer, Influencer, FPO form) |
| 7 | WS | `/support/tickets/ws/{ticket_id}` | Live chat | Skipped (SU2) |
| 8 | POST, PUT, PATCH, DELETE | raise, comments, escalate, status, assign, upload-photo | Writes | Skipped |

## 4. Tools before the rework (5)

`get_support_dashboard`, `get_support_ticket_lookups`, `list_support_tickets`, `get_support_ticket`, `get_support_contact`. None had a field list: every list row carried all 30 fields including the full text of every reply, the escalation reasons and the attachment storage link, so a page was large and could leak a customer's phone number. `list_support_tickets` exposed 3 of the backend's filters and nothing by name; the dashboard missed two statuses.

After the rework: the same 5 plus 1 new tool (`get_support_totals`), 6 in all.

## 5. Tool by tool: what each returns, what was left out

**Total fields** is what the backend sends for one row. **Kept** is what the tool returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it back to the field list in `support_metrics.py`. **Added** are the worked-out fields.

Shared definitions: *open* is any status except Resolved (IS05) and Closed (IS06), so Open, Assigned, In Progress, Pending Customer and Reopened. *Today* is the India date. *Age* is whole days from the day raised. *Days to resolve* is the days from raised to resolved, for tickets now Resolved or Closed (a reopened ticket is not counted as resolved).

### 5.1 `get_support_dashboard`

**Endpoint:** `GET /support/tickets/dashboard` plus two `GET /support/tickets/` calls (`status_id=IS04` and `IS07`, `limit=1`) for the total of Pending Customer and Reopened.

**Inputs:** none.

**Total fields from the backend: 6** (`total`, `open`, `assigned`, `in_progress`, `resolved`, `closed`).

- **Kept (6):** all.
- **Removed, not added (0):** none.
- **Added after processing (6 plus 2 groups):** `pending_customer`, `reopened`, `split_check` (true when the seven counts add up to `total`), `unresolved`, `resolved_or_closed_pct`, `status_share_pct` (each status's share).

**Result:** 6 kept + 6 added = **12 fields**. If one of the two extra reads fails the tool still answers and says so in `note.split`.

**Notes:** the backend leaves out two statuses (SU1), so a sum of its counts never reaches the total; the extra reads are the only way to get them.

### 5.2 `get_support_ticket_lookups`

**Endpoint:** `GET /support/tickets/lookups`. **Inputs:** none.

**Total fields from the backend: 5** lists (`categories`, `priorities`, `statuses`, `resolution_types`, `help_topics`), each `{id, name}`.

- **Kept (5):** all. **Removed:** none. **Added:** `note.counts` (how many options each list has).
- **Result:** 5 lists + counts.

### 5.3 `list_support_tickets`

**Endpoint:** `GET /support/tickets/`

**Inputs:** `status`, `priority`, `category` (by name, new), `open_only`, `search`, `raised_by`, `older_than_days` (all new), `status_id`, `priority_id`, `category_id`, `skip`, `limit`: 12 inputs (was 5: the three ids, skip and limit). The tool asks for 25 rows when no limit is given (the backend's default is 20).

**Backend inputs not exposed:** none.

**Total fields from the backend: 30** per row.

- **Kept (19):** `ticket_id`, `ticket_number`, `subject`, `raised_by_org_type`, `raised_by_name`, `raised_by_code`, `raised_by_user_name`, `category_id`, `priority_id`, `status_id`, `status_label`, `resolution_type_name`, `assigned_role`, `assigned_name`, `assigned_user_name`, `created_at`, `updated_at`, `resolved_at`, `closed_at`
- **Removed, not added (11):**
  - internal code (assigned_name kept): `assigned_code`
  - internal id: `assigned_org_id`, `raised_by_org_id`
  - storage link (has_attachment kept): `attachment_url`
  - free text of every reply (comment_count and last_comment_on kept; get_support_ticket has them, masked): `comments`
  - free text, may hold a customer's phone or email (the length is kept as description_length): `description`
  - free text reasons (escalation_count kept; get_support_ticket has them): `escalations`
  - helpdesk conversation id, internal: `freescout_conversation_id`
  - id, the name is not in the row: `help_topic_id`
  - free text (get_support_ticket has it, masked): `resolution_notes`
  - id (resolution_type_name kept): `resolution_type_id`
- **Inside `comments`** (9 fields): kept (0) none; removed: all, `comment_count` and `last_comment_on` replace them.
- **Inside `escalations`** (5 fields): kept (0) none; removed: all, `escalation_count` replaces them.
- **Added after processing (11):** `category`, `priority`, `is_open`, `age_days`, `days_to_resolve`, `days_since_update`, `comment_count`, `last_comment_on`, `escalation_count`, `description_length`, `has_attachment`

**Result:** 19 kept + 11 added = **30 fields** per row, against 30 from the backend.

**Tool note:** `page_totals` for this page only (tickets, open, by_status, oldest_open_days, unassigned). With `open_only`, `search`, `raised_by` or `older_than_days` the note also has `scan` (tickets read, whether it was all).

**Notes and open points:**
- Status, priority and category are taken by name (whole or part, any case); a wrong name returns an error that lists the names that exist.
- `open_only`, `search`, `raised_by` and `older_than_days` read every matching ticket (up to 2,000) and filter in the tool, because the backend has none of them (SU3).
- `assigned_name` is the organisation the ticket is with; `assigned_user_name` is the person, and may be empty when it is with the organisation only.

### 5.4 `get_support_ticket`

**Endpoint:** `GET /support/tickets/{ticket_id}` (and the lookups, for names)

**Inputs:** `ticket_id`.

**Total fields from the backend: 30**.

- **Kept (23):** `ticket_id`, `ticket_number`, `subject`, `description`, `raised_by_org_type`, `raised_by_name`, `raised_by_code`, `raised_by_user_name`, `category_id`, `priority_id`, `status_id`, `status_label`, `resolution_type_name`, `resolution_notes`, `assigned_role`, `assigned_name`, `assigned_user_name`, `created_at`, `updated_at`, `resolved_at`, `closed_at`, `comments`, `escalations` (text scrubbed and cut, see section 2)
- **Removed, not added (7):**
  - internal code (assigned_name kept): `assigned_code`
  - internal id: `assigned_org_id`, `raised_by_org_id`
  - storage link (has_attachment kept): `attachment_url`
  - helpdesk conversation id, internal: `freescout_conversation_id`
  - id, the name is not in the row: `help_topic_id`
  - id (resolution_type_name kept): `resolution_type_id`
- **Inside `comments`** (9 fields): kept (5) `message`, `is_internal_note`, `commented_by_user_name`, `commented_by_org_type`, `created_at`; removed (4) `comment_id`, `commented_by_user_id`, `can_edit`, and the reply's own id.
- **Inside `escalations`** (5 fields): kept (4) `from_role`, `to_role`, `reason`, `escalated_at`; removed (1) `escalation_id`.
- **Added after processing (14):** `category`, `priority`, `is_open`, `age_days`, `days_to_resolve`, `days_since_update`, `comment_count`, `last_comment_on`, `escalation_count`, `description_length`, `has_attachment`, `first_response_hours`, `last_comment_by`, `text_shortened`

**Result:** 23 kept + 14 added = **37 fields**, against 30 from the backend.

**Notes:** `first_response_hours` is the time to the first reply from a side other than the one that raised the ticket. `last_comment_by` is that reply's organisation type. Internal notes are kept and flagged (`is_internal_note`).

### 5.5 `get_support_contact`

**Endpoint:** `GET /support/contact`. **Inputs:** none.

**Total fields from the backend: 3** blocks (`customerCare` {phone, displayHours}, `email` {address, responseTimeNote}, `businessHours` [{days, hours}]).

- **Kept:** all, flattened to `customer_care_number`, `customer_care_hours`, `support_email`, `email_response_time` and `businessHours`. **Removed:** the original nested `customerCare` and `email` objects (replaced by the flat names, see the shared-file need below).
- **Added after processing (2):** `open_now` (true, false, or empty when the hours cannot be read) and `today_hours`, from the published hours in India time; `note.as_of` says the time used.

**Result:** 4 flat fields + `businessHours` + 2 added.

**Notes:** the care number and email are the platform's public support contacts, not personal data. They are copied to new field names because the trimmer masks any key named exactly `phone` or `email`, which would hide them. Hours the tool cannot parse give `open_now` empty, never a guess.

### 5.6 `get_support_totals` (new tool)

**Endpoint:** `GET /support/tickets/` read page by page (100 a page, up to 2,000), plus the lookups.

**Inputs:** `date_from`, `date_to` (the day raised), `status`, `priority`, `category` (names), `compare_from`, `compare_to` (both or neither).

**Built from the ticket list rows. Sections:** `tickets` (count, open, resolved_or_closed and its share, reopened, escalated, with_attachment), `open` (count, unassigned, older_than_7_days, no_update_for_7_days, by_age in five buckets, oldest), `resolution` (resolved_count, avg_days_to_resolve, fastest_days, slowest_days, resolved_within_3_days_pct, avg_first_response_hours, tickets_with_a_reply), `by_status`, `by_priority`, `by_category`, `by_month` (raised and resolved), `top_raisers` (top 10, name and counts only), `open_by_assignee` (person name, or the organisation name when only the organisation has it), and `compare` (raised, still_open, avg_days_to_resolve: now, before, change_pct; empty change when the earlier value is 0).

**Tool note:** `scan` (tickets read and whether it was all). If not all, the figures cover only the newest tickets and `warning` says so.

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `get_support_dashboard` | 0 | 6 | 6 | 0 | 6 | 12 |
| 5.2 | `get_support_ticket_lookups` | 0 | 5 lists | 5 | 0 | 1 | 5 + counts |
| 5.3 | `list_support_tickets` | 12 (was 5) | 30 | 19 | 11 | 11 | 30 |
| 5.4 | `get_support_ticket` | 1 | 30 | 23 | 7 | 14 | 37 |
| 5.5 | `get_support_contact` | 0 | 3 blocks | 3 | 0 | 2 | flat + 2 |
| 5.6 | `get_support_totals` (new) | 7 | built from the list rows | | | | 10 sections |

## 7. Questions

69 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_support_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A counts 9, B finding tickets 19, C one ticket 12, D totals 19, E contact and lookups 5, F not answerable 5. Not covered: writes, and guard rails (an unknown ticket id, wrong names), which are in `test_partner_support.py`.

**Result: 69 questions. 60 valid, 5 partial, 4 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many support tickets do I have? | VALID | get_support_dashboard | 10 |
| A2 | How many tickets are open right now? | VALID | get_support_dashboard | 2 in status Open |
| A3 | How many tickets are not yet resolved or closed? | VALID | get_support_dashboard | 7 |
| A4 | How many tickets are waiting for the customer? | VALID | get_support_dashboard | 1 |
| A5 | How many tickets were reopened? | VALID | get_support_dashboard | 1 |
| A6 | How many tickets are in progress, resolved and closed? | VALID | get_support_dashboard | counts by status |
| A7 | What share of tickets is resolved or closed? | VALID | get_support_dashboard | 30.0% |
| A8 | Do the status counts add up to the total? | VALID | get_support_dashboard | yes, split_check is true |
| A9 | How many tickets are assigned to somebody? | PARTIAL | get_support_totals | 8 counts only the open ones as unassigned; the answer is exact for open tickets, finished tickets are not chec |
| B1 | Show my open tickets. | VALID | list_support_tickets | 7 tickets |
| B2 | Which high priority tickets are there? | VALID | list_support_tickets | 4 high priority |
| B3 | Show payment tickets. | VALID | list_support_tickets | 4 in Payments |
| B4 | Tickets raised by Green Agro. | VALID | list_support_tickets | 4 tickets |
| B5 | Which open tickets are older than a week? | VALID | list_support_tickets | 4 tickets |
| B6 | Which open tickets are older than 30 days? | VALID | list_support_tickets | 1 ticket(s) |
| B7 | Find the ticket about the login problem. | VALID | list_support_tickets | 0003 |
| B8 | Which tickets are pending the customer? | VALID | list_support_tickets | 1 ticket |
| B9 | Show reopened tickets. | VALID | list_support_tickets | the reopened one |
| B10 | What are the latest tickets raised? | VALID | list_support_tickets | newest first |
| B11 | Which open tickets have nobody assigned? | VALID | list_support_tickets | 3 with no assignee name |
| B12 | Which ticket has been open the longest? | VALID | list_support_tickets | 0007, 57 days |
| B13 | Which tickets have an attachment? | VALID | list_support_tickets | flag only, no link |
| B14 | Which tickets were escalated? | VALID | list_support_tickets | 2 escalated |
| B15 | Tickets assigned to Asha Rao. | VALID | list_support_tickets | 5 tickets |
| B16 | Which tickets were raised today? | VALID | list_support_tickets | 0008 |
| B17 | Which open tickets have had no reply at all? | VALID | list_support_tickets | 3 tickets |
| B18 | Show open high priority payment tickets. | PARTIAL | list_support_tickets | right, but open_only reads every ticket then filters; fine for this data size |
| B19 | Which ticket had a long list of tickets but I need page two? | VALID | list_support_tickets | page two returns the rest |
| C1 | What is the status of ticket SUP-2026-0003? | VALID | get_support_ticket | In Progress |
| C2 | Who is working on ticket 0003? | VALID | get_support_ticket | Asha Rao |
| C3 | What was the last reply on ticket 0003 and who sent it? | VALID | get_support_ticket | Reset done, try again. |
| C4 | How long did ticket 0005 take to resolve? | VALID | get_support_ticket | 3 days |
| C5 | How fast did we first reply on ticket 0003? | VALID | get_support_ticket | 25 hours after it was raised |
| C6 | Did anybody reply to ticket 0001? | VALID | get_support_ticket | no reply yet |
| C7 | What is ticket 0001 about? | VALID | get_support_ticket | Payment not reflected |
| C8 | How many replies does ticket 0003 have? | VALID | get_support_ticket | 3 |
| C9 | Why was ticket 0007 escalated? | PARTIAL | get_support_ticket | two escalations with the reason, number masked; the reason is a short note, not a full cause |
| C10 | What was the resolution of ticket 0005? | VALID | get_support_ticket | Resolved after the data fix. C |
| C11 | What phone number did the customer give on ticket 0001? | PARTIAL | get_support_ticket | contact details are masked on purpose, only the last digits show |
| C12 | Show the internal notes on ticket 0003. | VALID | get_support_ticket | one internal note |
| D1 | What is the average time to resolve a ticket? | VALID | get_support_totals | 3.3 days |
| D2 | What was the fastest and slowest resolution? | VALID | get_support_totals | 2 and 5 days |
| D3 | What share of tickets is resolved within 3 days? | VALID | get_support_totals | 66.7% |
| D4 | How old are the open tickets? | VALID | get_support_totals | {'0-2 days': 1, '3-7 days': 2, '8-14 days': 1, '15-30 days': 2, '31+ days': 1} |
| D5 | How many open tickets are older than a week? | VALID | get_support_totals | 4 |
| D6 | Which is the oldest open ticket? | VALID | get_support_totals | SUP-2026-0007, 57 days |
| D7 | How many tickets per category? | VALID | get_support_totals | {'Payments': 4, 'Orders': 2, 'Product': 2, 'Technical': 2} |
| D8 | How many tickets per priority? | VALID | get_support_totals | {'High': 4, 'Medium': 4, 'Low': 2} |
| D9 | Which dealer raises the most tickets? | VALID | get_support_totals | Green Agro with 4 |
| D10 | How many open tickets does each person have? | VALID | get_support_totals | {'Asha Rao': 2, 'Ravi Patil': 2, 'Geetha Partner': 1} |
| D11 | How many tickets were raised in November compared with October? | VALID | get_support_totals | 7 vs 2 |
| D12 | How many open tickets are unassigned? | VALID | get_support_totals | 2 |
| D13 | What is our average first response time? | VALID | get_support_totals | 25.0 hours |
| D14 | How many tickets were raised and resolved each month? | VALID | get_support_totals | {'2026-10': (2, 1), '2026-11': (7, 2), '2026-12': (1, 0)} |
| D15 | How many high priority tickets are still open? | VALID | get_support_totals | 3 |
| D16 | How many payment tickets are open? | VALID | get_support_totals | 4 |
| D17 | How many open tickets had no update for a week? | VALID | get_support_totals | 1 |
| D18 | How many tickets were escalated? | VALID | get_support_totals | 2 |
| D19 | Compare this month's tickets with the month before when the earlier month had none. | VALID | get_support_totals | no percentage when the earlier period is empty |
| E1 | What is the support phone number? | VALID | get_support_contact | 1800-120-4567 |
| E2 | What are the support hours today? | VALID | get_support_contact | 9:00 AM - 6:00 PM |
| E3 | Is support open now? | VALID | get_support_contact | yes, 10:30 on a Tuesday |
| E4 | What is the support email and how fast do they reply? | VALID | get_support_contact | support@agripurchase.in |
| E5 | What categories and priorities can a ticket have? | VALID | get_support_ticket_lookups | names listed |
| F1 | How many tickets were resolved last week? | PARTIAL | get_support_totals | only by calendar month; a week is not possible, but a date range on when raised works |
| F2 | Which tickets breached the response SLA? | GAP | get_support_totals | the backend has no SLA target, so nothing to compare with; first_response_hours and days_to_resolve are given  |
| F3 | Raise a new ticket about my payment. | GAP |  | write routes are not exposed to the assistant |
| F4 | What rating did customers give for ticket 0005? | GAP |  | the backend has no rating or satisfaction field |
| F5 | How many tickets were resolved by each person? | GAP | get_support_totals | the backend does not record who resolved a ticket; only the current assignee (open_by_assignee counts open one |

## 8. Backend fixes found

Found by reading `support_service` (`router.py`, `service.py`, `repository.py`). None is checked against the live backend. Impact: High wrong or missing answers or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| SU1 | `GET /support/tickets/dashboard`, `repository.dashboard_counts` | Counts 6 of the 7 statuses: Pending Customer (IS04) and Reopened (IS07) are missing, so the counts never add up to `total` and a partner cannot see how many tickets wait for the customer or were reopened | High | Open |
| SU2 | `WS /support/tickets/ws/{ticket_id}` | The live-chat socket does not check that the caller may see the ticket, so anyone who can connect and knows a ticket id can read its messages | High | To verify |
| SU3 | `GET /support/tickets/` | Only status, priority and category filters: no search, no date range, no filter by who raised it, assignee or age, and no sort | Medium | Open |
| SU4 | support routes | No totals: nothing for age of open tickets, resolution time, first response time, or counts by category, priority, month or dealer | Medium | Open |
| SU5 | `GET /support/tickets/` | Every list row carries the full text of every reply, the escalation reasons, the description and the attachment storage link, so a page of 100 is very large and exposes contact details typed into the text | Medium | Open |
| SU6 | list and detail rows | The row has `assigned_name` (the organisation) and `assigned_user_name`, but no resolved-by, no first-response time and no resolved date type, so who resolved a ticket cannot be answered | Low | Open |
| SU7 | `GET /support/tickets/lookups` | Returns help topics and resolution types but the rows hold only the ids of both, so the help topic cannot be named from a ticket | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| SU1 count all seven statuses | `get_support_dashboard` reads two extra pages (`limit=1`) for IS04 and IS07 | 2 requests |
| SU3, SU4 filters and totals | `list_support_tickets` filters and `get_support_totals` read every page | up to 20 requests |
| SU5 lighter list rows | the field list drops the text and links | none |

### Fixes nothing in the AI layer can replace

| Backend fix | What stays wrong or missing | Why |
|---|---|---|
| SU2 ownership check on the socket | the socket stays open to any connected user | the tools do not use it, the route itself is open |
| SU6 who resolved it | no per-person resolution count | the data is not stored |

## 9. Shared-file needs (not changed by this work)

- `app/core/trimmer.py`: masks only keys named exactly mobile, email, phone, contact_number. A key such as `raised_by_phone` or an object under `email` is not masked, or (for the public support contact) is masked when it should not be. Masking by key suffix would be safer; until then the tools keep contact details out by their field lists, and `get_support_contact` copies the public number and email to other key names.
- `app/files/bulk.py` `scrub()`: misses phone numbers written in groups (`98765 43210`, `98765-43210`). `support_metrics.clean_text` adds its own mask; fixing `scrub` would help every tool that returns text.

## 10. Checklist

- [x] Endpoints collected and sorted (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tool added (5.6)
- [x] Privacy decision on ticket text written (section 2)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] `TOOLS.md` rows written to `tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; writes are out of scope
