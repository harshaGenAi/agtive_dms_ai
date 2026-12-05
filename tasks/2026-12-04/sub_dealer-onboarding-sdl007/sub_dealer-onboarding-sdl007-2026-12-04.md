# Sub-dealer onboarding (SDL007): 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Related: partner dealer onboarding queue (`tasks/2026-12-01/partner-dealer-network-prt007/`). Helpers reused (imported): partner `network_metrics._display_date`, `order_metrics` (`_day`, `_today`, `_person`), `support_metrics.clean_text` (mask), `order_scan` via `sub_dealer_scan.scan_dicts`. New: `tools/sub_dealer/onboarding/metrics.py` (request figures, own-onboarding reduction, mapping figures).

## 1. Goal and scope
Three screens: retailer applications waiting for the sub-dealer's own approval, the sub-dealer's own onboarding approval chain, and its requests to be mapped to another parent dealer. Approve, reject, return, resubmit and the mapping decisions are writes and out.

## 2. Base endpoints
`{BASE}/api/v1/dealer/approvals/...` (dealer_service/approval_router.py) and `{BASE}/api/v1/dealer/parent-mapping-requests/...` (parent_mapping_router.py), Bearer user token.

## 3. What differs for a sub-dealer (checked in `approval_router.py`, `approval_service.py`, `parent_mapping_router.py`, `parent_mapping_service.py`)
- `GET /dealer/approvals/parent-pending` (approval_router.py:74-99): role must be "Dealer" or "Sub-Dealer Admin"; for "Sub-Dealer Admin" `network_types = [Retailer]`; scoped by hierarchy to `d.parent_dealer_id = own org id` (approval_service.py:1284), status UNDER_REVIEW or RESUBMITTED, ordered by SLA due date. So it is Sub-Dealer Admin only for this tool (ADMIN role gate kept).
- `GET /dealer/approvals/by-dealer/{dealer_id}/workflow-detail` (approval_router.py:133) has NO ownership check: any logged-in user can read any dealer's reply by id (SD-B1, High). The tool sends only the caller's own org id (from the login), never an id the model gives. It returns 404 ("No approval request found") for a dealer that never went through the approval workflow.
- `GET /dealer/parent-mapping-requests/me` (parent_mapping_router.py:75): SUB_DEALER or RETAILER only, `child_id = own org id`; rows carry the parent's `parent_email` (dropped).
- The workflow detail does not carry the request status: a rejected request shows no step in progress and steps pending. The tool says so in its note.

## 4. Endpoints
| Route | Status |
|---|---|
| GET /dealer/approvals/parent-pending | Tools `list_sub_dealer_retailer_onboarding_requests`, `get_sub_dealer_retailer_onboarding_totals` (NEW) |
| GET /dealer/approvals/by-dealer/{id}/workflow-detail | Tool `get_sub_dealer_onboarding_progress` (own org id only) |
| GET /dealer/parent-mapping-requests/me | Tool `list_sub_dealer_parent_mapping_requests` |
| GET /dealer/approvals/pending, /list, /sla-dashboard, /config | Skipped: partner workflow screens, caller-supplied partner id |
| GET /dealer/approvals/{request_id}, /history, /workflow-detail, /rejection-detail | Skipped: caller-supplied request id, no ownership check |
| GET /dealer/parent-mapping-requests/parent-pending | Skipped: Partner Admin only |
| POST submit, approve, reject, return, resubmit, override; PUT config; POST mapping, approve, reject | Skipped: writes |
| registration document upload/view, public registration | Skipped: binary, public |

## 5. Tools before the rework
Three pass-through tools: `list_sub_dealer_retailer_onboarding_requests` (all 14 fields, 10 rows), `get_sub_dealer_onboarding_progress` (the whole workflow detail: PAN, Aadhaar, GST, bank facilities, mobile, email, addresses, document links), `list_sub_dealer_parent_mapping_requests` (with the parent's email).

## 6. Tool by tool
- **`list_sub_dealer_retailer_onboarding_requests`** (Sub-Dealer Admin): backend 14 fields. New inputs: `search`, `status`, `overdue_only`, `min_days_waiting` (read every page, filter here). Default page 25. Kept 11: dealer_name, dealer_code, application_id, current_step, current_role, status, sla_due_at, sla_breached, submitted_at, last_action, last_action_at. Added 5: is_resubmitted, days_waiting, days_to_sla_due (negative once past), is_sla_overdue (backend flag or due date passed), days_since_last_action; note page_totals (requests, resubmitted, sla_overdue, longest and average wait). Removed: request_id, dealer_id, partner_id (internal ids).
- **`get_sub_dealer_onboarding_progress`** (both roles): backend about 12 top fields with a `dealer` block of about 27 fields, `dealer_information`, `organization_details`, documents (id, url, type, doc_type, filename, uploaded_at), multi_level_approval, application_summary. Kept: onboarding_id, requested_org_type, network_type; dealer (name, network_type, constitution, year_of_establishment, city, district, state, credit_period, recommended_credit_limit, approved_credit_limit, lines_of_business); multi_level_approval (label, status, date_iso, remark masked, approvedBy name and role); documents (doc_type with any licence number removed, uploaded_at); application_summary (registered_on, dealer_code, business_type, risk_level, credit_limit_requested, credit_score). Added: steps_total, steps_approved, steps_pending, progress_pct, current_step_label, current_step_number, is_fully_approved, last_approved_on, last_approved_by, days_since_registered, days_in_current_step, documents_count, document_types. Removed: primary_contact_name, primary_contact_email, primary_contact_mobile (contacts); gst_number, aadhar_number, pan_number, dealership_reg_number (tax and identity numbers, in `dealer`, `dealer_information` and `organization_details`); bank_facilities_data, branches_data, servicing_godowns_data (bank and business detail); address_line1/2, postal_code, registration_address, pincode (addresses); document url, id and filename (storage links and file names that can hold ID numbers); dealer_id (internal id; the code is kept as dealer_code); has_documents (duplicate of documents_count); the step `description`, `key`, `roles`, and the pre-formatted `date` text (duplicates).
- **`list_sub_dealer_parent_mapping_requests`** (both roles): backend 12 fields. New input `status` (reads every page). Default page 25. Kept: parent_name, status, reviewed_by_name, remarks (masked), created_at, updated_at. Added: is_pending, days_pending, decided_on, days_to_decide; note page_totals (requests, pending, by status, longest pending). Removed: mapping_request_id, child_id, child_org_type, parent_id, requested_by, reviewed_by (internal ids and user ids), parent_email (contact), requested_parent_name (empty here).

## 7. New tools
- **`get_sub_dealer_retailer_onboarding_totals`** (Sub-Dealer Admin): every waiting retailer application (every page, capped, cap said in note.scan): waiting, resubmitted, sla_overdue and share, waiting over 7 and 14 days, average and longest wait, the oldest (retailer name, code, days, who has to act), counts by who has to act, by step, by month submitted.

## 8. Questions
| Question | Status | Tool |
|---|---|---|
| Which retailers are waiting for approval | Tool | list requests |
| How many retailer applications are waiting | Compute | totals waiting |
| Which applications are past their SLA | Tool | list overdue_only |
| How long has the oldest application waited | Compute | totals oldest |
| Which applications were resubmitted | Tool | list status=RESUBMITTED |
| Who has to act on retailer X's application | Tool | list (current_role) |
| Where is my own onboarding / who approves next | Tool | progress |
| How far along is my approval (steps done) | Compute | progress progress_pct |
| Who approved my onboarding and when | Tool | progress approvedBy, last_approved_on |
| What is my approved credit limit | Tool | progress dealer |
| Which documents did I upload | Tool | progress document_types |
| Did my request to add another dealer get approved | Tool | mapping requests |
| How long did the decision take | Compute | mapping days_to_decide |
| Approve or reject a retailer | Skipped | writes |
| My PAN, GST, bank, address | Skipped | never shown |
| Was my own onboarding rejected | Gap | the workflow detail has no request status (SD-B2) |

## 9. Backend fixes
| Id | Impact | Status | Problem |
|---|---|---|---|
| SD-B1 | High | Open | `GET /dealer/approvals/by-dealer/{dealer_id}/workflow-detail` and `/{request_id}/workflow-detail`, `/history`, `/rejection-detail` (approval_router.py:133-140, 340-370) check only that the caller is logged in. Any user can read any dealer's PAN, Aadhaar, GST, bank facilities, mobile, email and address by id (approval_service.py:1711-1760). The tool reads only the caller's own org id and keeps none of those fields. |
| SD-B2 | Medium | Open | The workflow detail has no request status (UNDER_REVIEW, REJECTED, RESUBMITTED), so a rejected onboarding cannot be told from one waiting; the tool says so in the note. |
| SD-B3 | Medium | Open | `parent-mapping-requests/me` returns the parent dealer's email on every row (parent_mapping_service.py:32). Dropped by the tool. |
| SD-B4 | Medium | Open | `parent-pending` rows carry no retailer contact, which is right, but also no remarks or return reason (`last_remarks` is selected but not returned, approval_service.py:1311), so "why was it returned" cannot be answered. |
| SD-B5 | Low | Open | `get_requests_for_child` counts rows by loading all of them (parent_mapping_repository.py:49). |
| SD-B6 | Low | Open | Shared `scan_orders` raises on a reply with no rows; wrapped by `sub_dealer_scan.scan_dicts`. |

## 10. Checklist and result
- 3 tools before, 4 after (1 new). Tests `tests/tools/sub_dealer/test_sub_dealer_onboarding.py` (8 pass), fixture `tests/fixtures/sub_dealer/onboarding.py`: waits and SLA flags with plain-code days (20, 14, 4, 1), filters over every request, totals over 130 requests, own chain figures (4 steps, 2 approved, 50%, 14 days in the current step), fully approved chain, own org id from the login (never a model value), mapping figures, privacy (PAN, Aadhaar, GST, bank, phone, email, address, links, ids, parent email), odd replies including a malformed workflow.
- Offline question check: all Tool and Compute questions matched the plain-code answers. No WRONG found.
- Privacy: nothing but names, codes, dates, limits and document type names leaves this module.
