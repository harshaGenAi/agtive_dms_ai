# Partner · Activity Management (PRT006) — rework, 2026-12-01

Offline only: no live backend, no LLM. Backend untouched; problems are listed in "Backend fixes" (AC ids).
Code: `ai-layer/tools/partner/activities/tools.py`, helpers `activity_metrics.py`, `activity_totals.py`. Tests: `tests/tools/partner/test_partner_activities.py` (47), `tests/tools/partner/test_partner_activity_questions.py` (60 questions + count check). Fixture: `tests/fixtures/partner/activities.py` (made-up data).
The analytics tool (PRT017) is described in `../partner-activity-dashboard-prt017/partner-activity-dashboard-prt017-2026-12-01.md`.

## Backend routes (base `/api/v1/activities`, service `activity_service`)
| Route | Used by | Note |
|---|---|---|
| `GET /summary` | get_activity_summary | counts by status only; no completion-requested bucket, no money |
| `GET /` | list_activities, get_activity_totals, get_activity_participation | `limit` default 10, max 100; filters search, status_id, type_id, territory, completion_requested; no date filters |
| `GET /{id}` | get_activity | row + history + sections + details |
| `GET /{id}/history` | get_activity_history | |
| `GET /{id}/enrollments` | get_activity_enrollments, get_activity_participation | |
| `GET /types`, `/statuses`, `/territories`, `/assignees` | list_activity_types / statuses / territories / assignees | |
| `GET /my`, `/my/summary` | list_assigned_activities, get_assigned_activity_summary | activities assigned to the signed-in employee |
| `GET /reports/analytics` | get_activity_analytics (PRT017) | |
| not used on purpose | media routes (any logged-in user can read any activity's media by id), `/qr-code`, `/export` (files), `/partner/{partner_id}/performance` (caller-supplied id), target-audience preview and dealer/farmer/product dropdowns (carry mobiles), `/next-id`, `/dealer/*` (other portal), every write | |

## Fields
A backend activity row has about 48 fields. Kept 30, plus 11 worked-out figures.

### Removed from activity rows (all list/detail tools) and why
- partner_id, category_id, section_key, display_status_id, updated_at, assigned_to_user_id: internal ids, no question needs them.
- employee_email, employee_mobile: contact details.
- geo_address, geo_lat, geo_lng, pincode: precise place.
- participants (names and mobiles): replaced by `participant_count`.
- target_dealer_ids / target_dealers: replaced by `target_dealer_count`.
- collateral_requirements, crop_focus: not asked.
- media_attachments: storage URLs.
- Enrollment rows also drop dealer_id, enrollment_id, participant_name/mobile/email. Section rows become counts (`section_row_counts`).
If one is really needed, add it back in `activity_metrics.py`.

### Kept (30)
activity_id, name, type_id, type_name, category_name, zone, state, division, territory, cluster, crop, start_datetime, end_datetime, objective, budget, employee_name, employee_designation, qr_checkin_enabled, target_network_types, enrollment_deadline, status_id, status_name, completion_requested, display_status_name, rejection_reason, submitted_at, approved_at, rejected_at, completed_at, created_at.

### Worked out (11, India calendar day)
phase, days_to_start, is_past_end, days_past_end, days_waiting_approval, days_to_decide, days_to_complete, completed_on_time, duration_hours, participant_count, target_dealer_count. The list note has `page_totals` (this page only).

## Tools
| # | Tool | Status | What changed |
|---|---|---|---|
| 1 | get_activity_summary | reworked | adds `active`, `awaiting_approval`, `completed_pct`, `rejected_pct`, `status_share_pct`, and `completion_requested` (second read: the backend summary has none); latest activities with days_to_start |
| 2 | list_activities | reworked | default page 25; status_id is a choice of the 6 codes; new scan-mode filters start_from, start_to, upcoming_days, past_end_only, waiting_approval_days (exact total); flags above |
| 3 | get_activity | reworked | privacy cut above; history + history_count, section_row_counts, showcase_products, details_summary |
| 4 | get_activity_enrollments | reworked | participation per dealer (Attended / Enrolled, not attended / Invited, not enrolled); figures attendance_rate_pct, feedback_rate_pct, average_rating, invited_not_enrolled |
| 5 | get_activity_history | reworked | `timeline` note: steps, approval_days, rejections, completion_requests |
| 6 | list_activity_types | reworked | kept type_id, name, category_name; dropped category_id, section_key |
| 7 | list_activity_statuses | reworked | kept status_id, name |
| 8 | get_activity_analytics | reworked (PRT017) | see PRT017 file |
| 9 | get_assigned_activity_summary | NEW | `/my/summary` |
| 10 | list_assigned_activities | NEW | `/my`, same row cut and flags |
| 11 | list_activity_territories | NEW | territory names for the territory filter |
| 12 | list_activity_assignees | NEW | name + role only (email/mobile dropped) |
| 13 | get_activity_totals | NEW | reads every page (cap 2,000, says when hit): status counts, approvals (rejection rate, avg days to decide, oldest waiting), completion (on-time %, avg days), upcoming 7/30 days, budget, participants, by type/category/state/territory/owner/month |
| 14 | get_activity_participation | NEW | attendance across the newest 40 completed activities: invited/enrolled/attended/feedback, rate, rating, best/worst, by type |

### Write tools (`activity_actions.py`): documented only, unchanged
`approve_activity`, `reject_activity`, `complete_activity`, `reject_activity_completion`. Built with `@partner_action_tool`; the module is not imported in `tools/partner/__init__.py`, so none is bound. Nothing about them changed.

## Totals check (fixture: 10 made-up activities, today 2026-12-01)
| Figure | Value |
|---|---|
| activities | 10 (1 draft, 1 planned, 1 pending, 3 approved, 1 rejected, 3 completed) |
| active (planned + pending + approved) | 5 |
| completion requested | 1 |
| decided / rejection rate / avg days to decide | 7 / 14.3% / 1.3 |
| completed on time / avg days to complete | 66.7% / 13.0 |
| budget total / average / completed | 55,000 / 5,500 / 22,000 |
| participants | 20 |
| attendance (6 enrolled, 4 attended) / avg rating | 66.7% / 4.25 |

## Questions (60): 53 VALID, 2 PARTIAL, 5 GAP, 0 WRONG
Each is a test in `test_partner_activity_questions.py`; the true answer is worked out from the data with plain code.
- A counts (6): total, awaiting approval, completed + share, in pipeline, completion requests, rejected/draft: all VALID.
- B finding (10): planned, completion requested, territory, type, owner, next 7 days, ended not completed, waiting 5+ days, December, assigned to me: all VALID.
- C one activity (10): what is ACT00001, who rejected and why, approval days, days to complete, on time, days to start, products shown, dealers invited, trainer, participants (count): all VALID.
- D approvals/completion (6): average approval time, rejection rate, longest waiting, completion by type, on-time share, creation to completion: all VALID.
- E schedule/budget/owners (7): next 7/30 days, budget total/average, budget by type, owner with most open, per month, state, filtered total: all VALID.
- F attendance (6): F1–F5 VALID; **F6 PARTIAL** (activities nobody attended: only the newest 40 completed activities are read, and one nobody enrolled in is not counted).
- G analytics (6): completion rate + trend, lowest type, best employee, least covered region, not completed, busiest period: all VALID.
- H lookups (3): types, territories, assignees: all VALID.
- I not answered (6): GAP for the employee's contact details (I1), participants' names/numbers (I2), exact address/coordinates (I3), photos/files (I4), approve (I5, a write); **I6 PARTIAL** (ratings of 4+ as a count). Leak checks confirm no private value comes out.

## Backend fixes (not done; nothing checked live)
| Id | Priority | Problem |
|---|---|---|
| AC1 | High | `GET /{id}/media` and downloads can be read by any logged-in user by activity id (no ownership check; doc 13) |
| AC2 | High | `GET /partner/{partner_id}/performance` takes a caller-supplied partner id with only a login check |
| AC3 | High | List/detail rows carry employee email/mobile, participants' names/mobiles, venue coordinates/address, storage URLs; no field selection |
| AC4 | Medium | Auto-complete job (every 30 min, actor SYSTEM, completed_at = now) completes approved activities after their end, so `on_time_completion_rate` counts them as late |
| AC5 | Medium | List `limit` defaults to 10; no date range, upcoming or overdue filters; the AI layer reads every page itself |
| AC6 | Medium | `/summary` has no completion-requested bucket and no money (budget) |
| AC7 | Medium | Enrollment rows carry participant name, mobile and email; `total_invited` counts the invite list only, enrolled also counts walk-ins, so enrolled can exceed invited |
| AC8 | Medium | `/assignees` and the target-dealer/farmer/product dropdowns return email and mobile |
| AC9 | Low | Status ids are the codes (DRAFT…COMPLETED) while the old tool text said to take them from the status list; `territory` filter is a partial match; `search` also matches the employee name |
| AC10 | Low | `/types` and `/categories` are global master tables (not per partner) |
| AC11 | Low | History `actor_name` can be "SYSTEM" |

Analytics items AC12–AC14 are in the PRT017 file.

## Shared-file needs
- `app/core/trimmer.py`: should mask any key ending in mobile/phone/email (today only exact names). The activity tools work around it with their own field lists.
- Nothing needed in `tools/partner/__init__.py` or `_base.py`. Two new tool names clashed with dealer tools (`get_my_activity_summary`, `list_my_activities`) and were renamed to `get_assigned_activity_summary` and `list_assigned_activities`.
- TOOLS.md rows are in `tools-md-rows.md` for the lead to merge.

## Checklist
- [x] every read route read
- [x] fields counted, kept/removed listed
- [x] tools reworked one by one
- [x] new tools for gaps
- [x] 60 questions checked offline
- [x] backend problems listed
- [x] privacy leak test
- [ ] live check (not in scope)
