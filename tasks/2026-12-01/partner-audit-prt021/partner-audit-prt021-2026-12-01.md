# Partner audit (PRT021): module file (2026-12-01)

Menu module PRT021 "Audit". Backend: `common/audit_log` (`GET /audit-logs/`). Tools: `ai-layer/tools/partner/audit/tools.py`, helpers `audit_metrics.py`. Tests: `tests/tools/partner/test_partner_audit.py` (17), `tests/tools/partner/test_partner_audit_questions.py` (16 questions, 18 tests), fixture `tests/fixtures/partner/audit.py`. Offline only, no live check.

## 1. Goal and scope

Answer "what did I change", "what failed" and "what did I do most" from the audit trail, with the totals worked out, and never expose personal data: actor email and picture, phone numbers, emails, PAN, raw old and new values.

**In scope:** the generic audit list. **Out of scope:** other modules' audit tools (`list_order_audit_logs`, `list_invoice_audit_logs`, `get_employee_audit_logs`), which belong to their modules.

## 2. All backend endpoints

| # | Method | Path | Status |
|---|---|---|---|
| 1 | GET | `/audit-logs/` | Tool `list_audit_logs`; scanned by new `get_audit_totals` |

## 3. Tools: before and after

Before: 1 tool. After: `list_audit_logs` reworked plus 1 new (`get_audit_totals`), **2 in all**. The tool says plainly that for a non-super role the backend shows only the signed-in user's own actions (AU1).

## 4. Tool by tool

### 4.1 `list_audit_logs` (`GET /audit-logs/`)

**Inputs:** `entity_type`, `entity_id`, `action`, `status`, `search`, `date_from`, `date_to`, `skip`, `limit`, and new `role`. Default page 25 (the backend default is 20).

**Total fields from the backend: 22** per row.

- **Kept (10):** `created_at`, `user_name` (only the name, even if the backend sends `{name, email, avatar_url}`), `user_role`, `action`, `status`, `entity_type`, `entity_id`, `entity_name`, `target_user_name`, `description` (scrubbed).
- **Removed (12):** `log_id`, `user_id`, `user_email`, `user_avatar_url` (personal), `user_org_type`, `user_org_id`, `http_method`, `endpoint` (internal route), `target_user_id`, `old_value`, `new_value` (raw values may hold personal data, replaced by `changes`), `event_metadata` (internals and IP).
- **Added (5):** `created_on` (date), `days_ago`, `is_failed`, `changed_fields` (the fields an update changed; for a create, the fields set), `changes` (from and to for up to six fields of an update; private-looking fields such as PAN, phone, email, password and token are named with their values hidden).

**Result:** 10 kept + 5 added = **15 fields** per row, against 22.

**Scrubbing:** descriptions and changed values lose emails, 10-digit-plus numbers (before the shared scrubber runs, so no last digits stay) and PAN numbers in any case.

**Note:** `rows_total` and `page_totals` for this page only: entries, failed, by_action, by_record_type, by_status, by_person (names only, never emails), newest_on, oldest_on.

### 4.2 `get_audit_totals` (new; scans `GET /audit-logs/`)

Reads every page (100 per page, cap 2,000 rows, the note says when hit). Inputs: `entity_type`, `action`, `status`, `role`, `date_from`, `date_to`. **Gives:** `entries`, `failed` (count, pct, latest failures with action, record type, record, date, person), `by_action`, `by_record_type`, `by_status`, `by_person`, `by_role`, `days` (active days, first, last, busiest, last 14 days), and `covers: "the signed-in user's own actions"`.

## 5. Totals table

| Tool | Backend fields | Kept | Removed | Added | Result |
|---|---|---|---|---|---|
| `list_audit_logs` | 22 | 10 | 12 | 5 | 15 |
| `get_audit_totals` (new) | scan | - | - | - | totals |

## 6. Questions and results

16 questions in `tests/tools/partner/test_partner_audit_questions.py` (counts, failures, per record, per period, login history, privacy, caveat).

**Result: 13 VALID, 2 PARTIAL, 1 GAP, 0 WRONG.** Partial: A14 contact details of a person (scrubbed on purpose), A15 other staff's actions (backend shows only the user's own). Gap: A16 deleting an entry (read-only). A real bug was found by the tests: the shared scrubber left the last four digits of a phone number, so numbers are now masked first.

## 7. Backend problems and fixes for later

| Id | Problem | Why it matters | Suggested fix |
|---|---|---|---|
| AU1 | **High.** `/audit-logs/` shows non-super roles only their own actions (the network line is commented out in the route) | "What did my staff do" cannot be answered | Let partner admins see their organisation's entries |
| AU2 | Rows carry `user_email`, `user_avatar_url`, raw `old_value` and `new_value` | Personal data in every row | Send masked values or a separate admin route |
| AU3 | `endpoint` and `event_metadata` hold internals and IP addresses | Not for end users | Leave them out of the partner response |
| AU4 | `description` is free text and can hold phone numbers, emails and PAN | Leaks personal data | Scrub when the entry is written |
| AU5 | An unfiltered scan is capped at 2,000 rows | Totals for a long history are partial | Add a server-side summary route |
| AU6 | `user_name` can be a string or an object `{name, email, avatar_url}` depending on the deployment | The tool must handle both | Pick one shape |

## 8. Shared-file needs

None.
