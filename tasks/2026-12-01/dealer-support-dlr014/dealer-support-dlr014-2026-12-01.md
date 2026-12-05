# Dealer support (DLR014): 2026-12-01

Method: `tasks/MODULE_WORKFLOW.md`. Same routes as partner support (PRT015, `tasks/2026-12-01/partner-support-prt015/`); the dealer tools call the partner helpers (`support_metrics.py`, `order_scan.py`, the `_lookups` and `_resolve` helpers in `tools/partner/support/tools.py`). No dealer-specific helper was needed.

## 1. Goal and scope

Every question a dealer asks about support tickets it raised, that its network raised to it, or that are assigned to it. Writes (raise, reply, assign, escalate, status, comments, photos) are out.

## 2. Base endpoint

`{BASE}/api/v1/support/...` (support_service, port 8009), Bearer user token.

## 3. What differs for a dealer

- Visibility is by org scope in `support_service/repository.py` (a dealer sees its own tickets and its network's). The same list route serves every portal; there is no dealer-only field, so no computed direction was added. Checked: `raised_by_name` carries the raiser, so "tickets from sub-dealer X" works with `raised_by`.
- The escalation ladder is RETAILER, SUB_DEALER, DEALER, PARTNER: a dealer's tickets can be escalated up to the partner; `escalation_count` shows it.
- Free text is never in a list; the single ticket shows it masked and cut to 400 characters (phone, email, ID masked).

## 4. Endpoints

| Route | Status |
|---|---|
| GET /support/tickets/dashboard | Tool `get_my_ticket_dashboard` |
| GET /support/tickets/lookups | Tool `get_my_ticket_lookups` |
| GET /support/tickets/ | Tools `list_my_tickets`, `get_my_ticket_totals` |
| GET /support/tickets/{id} | Tool `get_my_ticket` |
| GET /support/contact | Tool `get_my_support_contact` (new) |
| Ticket WebSocket | Skipped: no ticket access check |
| GET /support/tickets/targets | Skipped: feeds the raise form |
| All POST/PUT/DELETE | Skipped: writes |

## 5. Tools before the rework

Four pass-through tools taking raw status, priority and category ids: `get_my_ticket_dashboard`, `get_my_ticket_lookups`, `list_my_tickets`, `get_my_ticket`.

## 6. Tool by tool

- **`get_my_ticket_dashboard`**: backend gives total, open, assigned, in progress, resolved, closed. Added: exact `pending_customer` and `reopened` (the backend leaves them out), `unresolved`, `resolved_or_closed_pct`, status shares, `split_check`.
- **`get_my_ticket_lookups`**: ids and names + `counts`. No longer needed to filter.
- **`list_my_tickets`**: inputs before: three ids + paging; now `status`, `priority`, `category` by name (ids still accepted), `open_only`, `search`, `raised_by`, `older_than_days`. A wrong name returns the list of valid names. Default page 25 (was 20). Kept: ticket number, subject, raiser, category, priority, status, assignee, dates. Removed: description and reply text (free text, may hold phone numbers), internal ids, attachments' paths. Added: `is_open`, `age_days`, `days_to_resolve`, `days_since_update`, `comment_count`, `last_comment_on`, `escalation_count`, `description_length`, `has_attachment`; note `page_totals`.
- **`get_my_ticket`**: kept the detail; text masked (`support_metrics.clean_text`, which also masks grouped digits) and cut; added category and priority names, `age_days`, `days_to_resolve`, `days_since_update`, `first_response_hours`, `last_comment_by`, `comment_count`, `escalation_count`, `text_shortened`.

## 7. New tools

- **`get_my_ticket_totals`**: all tickets in a period (every page): open, resolved or closed, reopened, escalated; open by age bucket; unassigned, older than 7 days, no update for 7 days; average, fastest and slowest days to resolve, share resolved in 3 days, first response hours; by status, priority, category, month, raiser (top 10), open per assignee; `compare_from`/`compare_to`.
- **`get_my_support_contact`**: customer care phone and hours, support email, `open_now`, `today_hours`. Reason: "how do I contact support", "is support open".

## 8. Questions

| Question | Status | Tool |
|---|---|---|
| How many tickets are open / resolved? | Tool | get_my_ticket_dashboard |
| List my open tickets | Tool | list_my_tickets open_only |
| High priority tickets | Tool | list_my_tickets priority |
| Tickets older than a week | Compute | list_my_tickets older_than_days, get_my_ticket_totals |
| Tickets from sub-dealer X | Tool | list_my_tickets raised_by |
| Average resolution time | Compute | get_my_ticket_totals |
| Tickets by category | Compute | get_my_ticket_totals |
| This month against last month | Compute | get_my_ticket_totals compare |
| What is the update on ticket X | Tool | get_my_ticket |
| How do I contact support | Tool | get_my_support_contact |
| Tickets I raised against tickets from my network | Gap | the row has the raiser's name only, no "me" flag; use `raised_by` |

## 9. Backend fixes

| Id | Impact | Status | Problem |
|---|---|---|---|
| DST1 | Medium | Open | Dashboard leaves out Pending Customer and Reopened (partner SU1): two extra reads. |
| DST2 | Medium | Open | Ticket list filters by id only, with no date, age, raiser or text filter: every question beyond status needs a full read. |
| DST3 | Low | Open | No flag on a ticket saying it was raised by the caller or by its network. |

## 10. Checklist and result

- Tools: 4 existing reworked + 2 new. Tests: `tests/tools/dealer/test_dealer_support.py` (5 pass). `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` pass.
- Shared test breakages: none from support.
- Question check on made-up data: name to id, wrong name, open_only with age, raised_by and totals checked. No live check.
