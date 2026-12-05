# Retailer support (RET009): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Same routes as dealer support (`tasks/2026-12-01/dealer-support-dlr014/`) and partner support (PRT015). Helpers: partner `support_metrics.py`, `support.py` (`_lookups`, `_resolve`, `_matches`), `order_scan.py`; new `tools/retailer/support/metrics.py` (direction, safe_scan).

## 1. Goal and scope
Every question a retailer asks about the tickets it raised to its supplier AND the tickets farmers/influencers raised to it. Writes are out.

## 2. Base endpoint
`{BASE}/api/v1/support/...` (support_service), Bearer user token.

## 3. What differs for a retailer (checked in `support_service/repository.py`, `router.py`, `service.py`)
- `get_descendant_org_ids("RETAILER")` returns only its own id, and visibility is `raised_by_org_id in scope OR assigned_org_id in scope`. So a retailer sees (a) tickets it raised (`raised_by_org_type RETAILER`) and (b) tickets assigned to it. Farmers/influencers raise B2C tickets with `assigned_role RETAILER` to their retailer (`B2C_TARGET_ROLE`), so those appear too, with `raised_by_org_type` FARMER/INFLUENCER, name filled from user_master.
- Added computed fields: `direction` (raised_by_me / from_customer / other) and `with_me` (assigned_role RETAILER; false once escalated up). New input `direction` on the list and totals tools. Totals add `by_direction` and `open_with_me`.
- Ticket escalation ladder starts at RETAILER, so a retailer's own ticket starts at the parent (dealer/sub-dealer/partner).

## 4. Endpoints
| Route | Status |
|---|---|
| GET /support/tickets/dashboard | Tool `get_retailer_ticket_dashboard` |
| GET /support/tickets/lookups | Tool `get_retailer_ticket_lookups` |
| GET /support/tickets/ | Tools `list_retailer_tickets`, `get_retailer_ticket_totals` |
| GET /support/tickets/{id} | Tool `get_retailer_ticket` |
| GET /support/contact | Tool `get_retailer_support_contact` |
| WebSocket /ws/{id}, GET /tickets/targets (farmer/FPO picker), POST upload-photo | Skipped |
| POST/PUT/PATCH/DELETE (raise, comment, edit/delete comment, escalate, status, assign) | Skipped: writes |

## 5. Tools before the rework
Five pass-through tools: dashboard, lookups, list (three raw ids), detail, contact (raw, unmasked free text, 30 fields per row).

## 6. Tool by tool
- **dashboard**: backend total, open, assigned, in_progress, resolved, closed. Added pending_customer, reopened (two extra reads), unresolved, resolved_or_closed_pct, status_share_pct, split_check.
- **lookups**: ids and names + `counts`.
- **list**: inputs now status/priority/category by name (ids still accepted), `direction`, open_only, search, raised_by, older_than_days. Default page 25. Backend row 30 fields. Kept: ticket id/number, subject, raised_by_org_type/name/code/user name, category_id, priority_id, status_id/label, resolution_type_name, assigned_role/name/user name, created/updated/resolved/closed dates. Added: direction, with_me, category, priority, is_open, age_days, days_to_resolve, days_since_update, comment_count, last_comment_on, escalation_count, description_length, has_attachment. Removed: description and comments (free text; privacy), raised_by_org_id, assigned_org_id (internal ids), attachment_url (link), freescout_conversation_id, help_topic_id, resolution_type_id, resolution_notes (free text), can_edit. Note: page_totals incl. by_direction and open_with_me.
- **detail**: as dealer: text masked (grouped digits too) and cut to 400 (600 for description); added direction, with_me and the dealer's figures; names reduced to name only.
- **contact**: customer care number/hours, support email, response time, business hours, open_now, today_hours (public platform line; exposed under non-"phone" key names).

## 7. New tools
- **`get_retailer_ticket_totals`**: all tickets (every page, capped, cap said in note.scan): open, resolved/closed, reopened, escalated; open by age; unassigned, older than 7d, no update 7d; resolution times; by status/priority/category/month/raiser top 10/assignee; `by_direction`, `open_with_me`; `direction` filter; compare periods.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| How many tickets are open? | Tool | dashboard |
| My open tickets | Tool | list open_only direction=raised_by_me |
| Farmer tickets waiting for me | Tool | list direction=from_customer open_only |
| Tickets from farmer X | Tool | list raised_by |
| Tickets older than a week | Compute | list older_than_days / totals |
| Average resolution time, by category | Compute | totals |
| Mine vs farmers' tickets | Compute | totals by_direction |
| This month against last | Compute | totals compare |
| Latest on ticket X | Tool | detail |
| How to contact support | Tool | contact |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| RS1 | Medium | Open | Dashboard leaves out Pending Customer and Reopened (two extra reads). |
| RS2 | Medium | Open | List filters by id only: no date, age, raiser, direction or text filter, so each needs a full read. |
| RS3 | Low | Open | No flag on a row for "raised by me" / "assigned to me"; derived from raised_by_org_type. |
| RS4 | Low | Open | Farmer raiser's name comes from user_master and may be empty on incomplete rows. |
| RS5 | Low | Open | Shared `partner/order_scan.scan_orders` raises on a reply with no rows; wrapped by `retailer_support_metrics.safe_scan`. |

## 10. Checklist and result
- 5 reworked + 1 new tool. Tests `tests/tools/retailer/test_retailer_support.py` (8 pass): direction, name to id, wrong name, direction filter with full read, age, raiser, totals by direction, empty reply, dashboard, masked text.
- Privacy: no phone/email/PAN in rows; free text only in detail, masked.
