# Sub-dealer support (SDL012): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Same routes as retailer support (`tasks/2026-12-04/retailer-support-ret009/`), dealer support (DLR014) and partner support (PRT015). Helpers reused (imported): partner `support_metrics.py`, `support.py` (`_lookups`, `_resolve`, `_matches`, DEFAULT_PAGE), `order_scan.py` via `sub_dealer_scan.scan_dicts`. New: `tools/sub_dealer/support/metrics.py` (direction, with_me, totals by direction).

## 1. Goal and scope
Every question a sub-dealer asks about the tickets it raised to its dealer AND the tickets its retailers raised (or that are assigned to it). Writes are out.

## 2. Base endpoint
`{BASE}/api/v1/support/...` (support_service), Bearer user token.

## 3. What differs for a sub-dealer (checked in `support_service/repository.py`, `router.py`, `service.py`)
- `get_descendant_org_ids("SUB_DEALER")` (repository.py:55-57) = own id plus its retailers (`parent_dealer_id = me`). Visibility (:86): `raised_by_org_id in scope OR assigned_org_id in scope`. So a sub-dealer sees: tickets it raised; tickets its retailers raised; tickets assigned to it or to one of its retailers (this includes farmers' B2C tickets assigned to its retailers, which have `raised_by_org_type` FARMER).
- Computed `direction`: raised_by_me (`raised_by_org_type` SUB_DEALER), from_retailer (RETAILER), other (anything else, for example a farmer's ticket sitting with one of its retailers). `with_me`: `assigned_role` is SUB_DEALER (false once escalated up to the dealer, or while still with the retailer). New input `direction` on the list and totals tools; totals add `by_direction` and `open_with_me`.
- Escalation ladder RETAILER, SUB_DEALER, DEALER, PARTNER (repository.py:20): a sub-dealer's own ticket starts with its parent dealer; a retailer's starts with the sub-dealer.
- Dashboard (repository.py:388) and list use the same scope. The dashboard has no bucket for Pending Customer (IS04) or Reopened (IS07).

## 4. Endpoints
| Route | Status |
|---|---|
| GET /support/tickets/dashboard | Tool `get_sub_dealer_ticket_dashboard` |
| GET /support/tickets/lookups | Tool `get_sub_dealer_ticket_lookups` |
| GET /support/tickets/ | Tools `list_sub_dealer_tickets`, `get_sub_dealer_ticket_totals` |
| GET /support/tickets/{id} | Tool `get_sub_dealer_ticket` |
| GET /support/contact | Tool `get_sub_dealer_support_contact` (NEW) |
| WebSocket /ws/{id}, GET /tickets/targets, POST upload-photo | Skipped: no ticket-access check on the socket, picker, binary |
| POST/PUT/PATCH/DELETE (raise, comment, edit/delete comment, escalate, status, assign) | Skipped: writes |

## 5. Tools before the rework
Four pass-through tools: dashboard (6 counts), lookups (ids), list (ids only, 10 rows, all 30 fields, free text), detail (raw text, comments with internal notes, attachment link).

## 6. Tool by tool
- **`get_sub_dealer_ticket_dashboard`**: backend 6 counts. Added pending_customer and reopened (two extra reads), unresolved, resolved_or_closed_pct, status_share_pct, split_check.
- **`get_sub_dealer_ticket_lookups`**: ids and names of categories, priorities, statuses, resolution types, help topics, plus `counts`. The list tool now takes names, so this is only for seeing the options.
- **`list_sub_dealer_tickets`**: inputs now status, priority, category by name (ids still accepted), `direction`, `open_only`, `search`, `raised_by`, `older_than_days` (these read every page and filter here). Default page 25. Backend row 30 fields. Kept: ticket_id, ticket_number, subject, raised_by_org_type/name/code/user_name, category_id, priority_id, status_id/label, resolution_type_name, assigned_role/name/user_name, created/updated/resolved/closed dates (32 with the figures). Added: direction, with_me, category and priority names, is_open, age_days, days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count, has_attachment; note page_totals (tickets, open, by status, oldest open, unassigned, by_direction, open_with_me). Removed: description and comments (free text), raised_by_org_id, assigned_org_id, assigned_code, resolution_type_id, help_topic_id, freescout_conversation_id (internal ids), attachment_url (storage link), resolution_notes (free text), can_edit.
- **`get_sub_dealer_ticket`**: kept the list fields plus description (masked, 600 characters), resolution_notes, comments (message masked and cut to 400, is_internal_note, who, org type, date; internal notes are hidden), escalations (from_role, to_role, reason masked, date). Added direction, with_me, the detail figures (first_response_hours, last_comment_by, comment_count, escalation_count, text_shortened). A person arriving as an object keeps only the name (email, avatar dropped).
- **`get_sub_dealer_support_contact`** (NEW): the platform's public care line: customer care number and hours, support email and response time, business hours, open_now and today_hours (India time). Exposed under non-masked key names because it is the company line, not a person.

## 7. New tools
- **`get_sub_dealer_ticket_totals`**: every ticket (every page, capped at 20 pages of 100, cap said in note.scan): tickets, open, resolved or closed (share), reopened, escalated; open by age (0-2, 3-7, 8-14, 15-30, 31+); unassigned, older than 7 days, no update for 7 days, oldest; resolution (average, fastest, slowest, share within 3 days, first response hours); by status, priority, category, month, raiser (top_raisers, top 10), open per assignee; `by_direction` (tickets, open) and `open_with_me`; direction, status, priority, category filters; compare periods.
- **`get_sub_dealer_support_contact`**: above.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| How many tickets are open | Tool | dashboard |
| How many are pending customer or reopened | Tool | dashboard |
| My open tickets | Tool | list open_only direction=raised_by_me |
| Tickets my retailers raised that wait on me | Tool | list direction=from_retailer (with_me) |
| Tickets open for more than a week | Tool | list older_than_days |
| Tickets from retailer X | Tool | list raised_by |
| High priority payment tickets | Tool | list priority, category |
| What is the update on ticket X | Tool | get ticket |
| Average resolution time / first response time | Compute | totals resolution |
| Tickets by category / by retailer | Compute | totals |
| This month's tickets against last | Compute | totals compare |
| How many of my tickets were escalated | Compute | totals |
| Oldest open ticket and how long | Compute | totals |
| How do I contact support, is it open | Tool | contact |
| Who is the tickets' assigned person's phone | Skipped | no phone is ever shown |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| SD-S1 | Medium | Open | A sub-dealer sees farmers' B2C tickets that are assigned to one of its retailers (visibility is raised-by OR assigned-to over the retailer ids, repository.py:86-93), though the farmer is not in its network. Shown as direction "other". |
| SD-S2 | Medium | Open | The dashboard has no count for Pending Customer (IS04) or Reopened (IS07) (repository.py:400-407): the buckets never add up to `total`. Worked around with two extra reads. |
| SD-S3 | Medium | Open | Ticket description, comments and escalation reasons are free text that can hold phone numbers and emails; the AI layer masks and cuts them. A person may arrive as an object with an email. |
| SD-S4 | Low | Open | The list has no search, no age or direction filter and no totals; each needs a full read here. |
| SD-S5 | Low | Open | The ticket WebSocket does not check ticket access (not exposed). |
| SD-S6 | Low | Open | Shared `scan_orders` raises on a reply with no rows; wrapped by `sub_dealer_scan.scan_dicts`. |

## 10. Checklist and result
- 4 tools before, 6 after (2 new). Tests `tests/tools/sub_dealer/test_sub_dealer_support.py` (11 pass), fixture `tests/fixtures/sub_dealer/support.py`: direction and with_me, 25-row default and name filters, every-page filters, dashboard split, totals by direction (4 retailer, 3 own, 3 open with me), 130-ticket read, compare, privacy (phone, email, PAN, storage links, org ids, the care line is exposed only by its own tool), odd replies.
- Offline question check: every Tool and Compute question matched the plain-code answers (one test expectation was corrected: a 6 day old ticket is not older than 7 days). No WRONG found.
- Privacy: no phone, email, PAN or ids in rows; free text masked and cut.
