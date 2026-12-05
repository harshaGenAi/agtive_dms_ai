# Super Admin End users (AD-E), 2026-12-04

## Goal and scope

Platform-wide end-user management (farmers, FPOs, influencers who signed up on the mobile app) as ready-made answers: counts by status, KYC, state, dealer and month; one user's profile in safe form; their activities, reviews, members and orders with totals. In scope: the 10 read routes under `/users/end-users/{type_name}`. Out of scope (writes): create (POST), update (PUT), land/crop deletes, the suspend/reactivate PATCH. Skipped: `count-by-org` (open to any logged-in user).

Privacy (the portal's hardest rule): these rows are consumers. Every answer is rebuilt from a whitelist (`tools/super_admin/end_users/metrics.py`): no phone, email, PAN, Aadhaar, bank or UPI, address block, GPS, document link, password hash or internal id other than `user_id` (needed for follow-up tools). Only yes/no facts (`national_id_on_file`, `tax_id_on_file`, `bank_account_on_file`) and names. Free text is masked (contacts, PAN, GST, any 9+ digit run).

Caller-supplied ids (`user_id`, `activity_id`) are accepted because every route is gated Super Admin only (`SUPER_ADMIN_ONLY`; the detail route is Super Admin or the user themselves) and the tools are gated to role "Super Admin".

## Base endpoint

`{BASE}/users/end-users/...` (user_service/router.py lines 1196-1470), header `Authorization: Bearer <user token>`. Not organisation scoped: any type name, any user.

## Backend endpoints

| Method and path | Use | Status |
|---|---|---|
| GET `/end-users/{type_name}` (search, kyc_status, territory_id, is_active, org_id, account_status, sort, skip, limit) | list (paged, max rows unbounded) | Tool (`admin_list_end_users`, `admin_get_end_user_totals`) |
| GET `/end-users/{type_name}/metrics` | headline cards | Tool |
| GET `/end-users/{type_name}/{user_id}` | detail | Tool |
| GET `.../activities`, `.../activities/{activity_id}` | activities | Tool |
| GET `.../feedback`, `.../groups`, `.../members` | reviews, FPO group, members (no paging) | Tool |
| GET `.../orders` (skip, limit) | order history (paged) | Tool (`admin_list_end_user_orders`, `admin_get_end_user_order_totals`) |
| GET `/end-users/{type_name}/count-by-org` | count for a partner | Skipped (any logged-in user, no check) |
| POST, PUT, PATCH, DELETE routes | create, edit, suspend | Skipped (writes) |

## Tools before the rework

All 9 passed the backend answer through (default 10 rows): `admin_list_end_users`, `admin_get_end_user_metrics`, `admin_get_end_user`, `admin_list_end_user_activities`, `admin_get_end_user_activity`, `admin_list_end_user_feedback`, `admin_list_end_user_groups`, `admin_list_end_user_members`, `admin_list_end_user_orders`. The trimmer masked only keys named exactly mobile/email, so the detail leaked the address, GPS, date of birth, document links, bank accounts and the activity detail leaked every participant's mobile.

## Tool by tool

Field lists below are the live ones (`LIST_FIELDS` etc. in the metrics file).

### admin_list_end_users
- **Endpoint and inputs**: `/end-users/{type_name}`; type_name, search, kyc_status, territory_id, is_active, org_id, account_status (all/active/inactive/suspended/deactivated, now documented), sort_by (name, created_at), sort_order, skip, limit (default 25). Not exposed: none.
- **Total fields from the backend**: about 45 per row (the whole user table row plus 10 detail fields).
- **Kept (17)**: user_id, name, account_status, is_active, deactivation_reason (masked), kyc_status, state, village, is_fpo_member, fpo_name, mapped_dealer_name, territory_id, plus worked out below.
- **Removed**: password_hash, is_2fa_enabled, mfa_method, must_reset_on_login, password_expiry_minutes (credentials/security); email, mobile, first_name, last_name (contacts); pincode (address); org_id, org_type, role_id, role_name, team_id, reporting_manager_*, is_manager (internal); user_type_id, user_type (constant for the call); status, is_deleted (folded into account_status); mapped_dealer_id, fpo_id (internal ids); created_at timestamp (day only), is_email_verified, is_email_notifications_enabled, is_self_onboarding, updated_at (not asked).
- **Added (6)**: kyc_complete, needs_kyc (active but KYC not done), has_dealer, member_since, member_days; note.page_totals (users, by_account_status, by_kyc_status, active_needing_kyc, with_mapped_dealer, fpo_members, joined_last_30_days).
- **Result**: about 45 -> 17 kept + added.
- **Notes**: AD-E1 (High), AD-E9.

### admin_get_end_user_totals (new)
- **Why**: "how many farmers per state", "which dealer has most farmers", "joined last month". The list has no totals.
- **Inputs**: type_name, account_status (default all, so deactivated are counted), kyc_status, territory_id, org_id, date_from/date_to (on the join day, applied here).
- **Returns**: users, by_account_status, by_kyc_status, active_needing_kyc, with_mapped_dealer, fpo_members and their shares, kyc_complete_pct, by_state (top 15), top_dealers, top_fpos, joined_this_month, joined_last_30_days, joined_by_month (12), first/last join. Reads every page (30 pages of 100 max); note.scan says when the cap is hit.

### admin_get_end_user_metrics
- **Endpoint**: `/end-users/{type_name}/metrics`. 2 groups, 8 + 9 fields.
- **Kept**: user_level counts renamed (total_users, suspended_users, deactivated_users, inactive_users, pending_verification, new_this_month, growth_rate_pct), activity_participation_pct.
- **Removed**: total_orders (always null), and 8 engagement fields always null (daily_active_users, monthly_active_users, average_orders_per_user, average_rating, loyalty_points_redeemed, organic_ratio, repeat_purchase_rate, content_consumption), now listed in `not_tracked`.
- **Added**: active_users (total minus inactive), active_pct, inactive_pct, `means` (what each counts; total includes deactivated, the other counts only live accounts). Notes: AD-E6.

### admin_get_end_user
- **Endpoint**: `/end-users/{type_name}/{user_id}`; about 90 fields plus nested land_holdings, crop_details, bank_detail, fpo_details, influencer_detail.
- **Kept (~40)**: user_id, display_user_id, name, account_status, is_active, deactivation_reason, gender, state, village (city), kyc_status, is_fpo_member, fpo_name, mapped_dealer_name, onboarding_completed/step, signup_source, referral_code, subscription_plan/payment status, language_preferred; FPO: contact_person (name), licenses, certifications, authorized_persons (counts); influencer: farmers_supported_count, working_area, linked_dealer, linked_sub_dealer.
- **Removed**: email, mobile, alternate_mobile, new_fpo_mobile/email (contacts); pan_number, aadhar_number, name_as_per_id, documents, pan_documents, aadhaar_documents, public_identity_document_url, video_kyc_url, digital_agreement_url, legal/farming documents (identity); address, pincode, latitude, longitude, geo_location, land addresses, geo-fence (address/GPS); date_of_birth (age only); bank_facilities_data, bank_detail (account number, IFSC, UPI); FPO authorized persons' names, mobiles, emails; registration numbers; profile photo links; selected_dealer; subscription_amount; terms and consent flags.
- **Added**: member_since, member_days, age_years, kyc_complete, national_id_on_file, tax_id_on_file, bank_account_on_file, documents_uploaded, land_parcels, land_area (by unit), crops_grown, crop_count, payout_method_set.
- **Notes**: AD-E2 (High).

### admin_list_end_user_activities
- **Endpoint**: `.../activities`, no paging. 5 fields; kept 4 (activity_id, name, location, date); removed rating (always null). Added days_ago, is_upcoming; shows 25 unless limit; note.activity_totals over all (activities, upcoming, past, first/last, days since last, by_year, top_locations); rows_total. Notes: AD-E7.

### admin_get_end_user_activity
- **Endpoint**: `.../activities/{activity_id}`; about 50 fields plus history, sections, details.
- **Kept (~30)**: activity id, name, type, category, status, timing, start, end, geography to cluster, crop, objective (masked), budget, organiser name and designation, target network types, target dealer names, deadlines, rejection reason, approval history (action, actor name, role, masked remarks, day), section counts.
- **Removed**: participants (name, village, MOBILE of every attendee), employee_email, employee_mobile, assigned_to_user_id, geo_address, geo_lat/geo_lng, pincode, partner_id, ids of types/dealers, dealer codes, media links, collateral text, qr flag, updated_at, history ids and actor ids.
- **Added**: timing, duration_hours, days_to_start, days_since_end, participants_count, target_dealer_count, collateral_items, attachments_count, history_events. Notes: AD-E3.

### admin_list_end_user_feedback
- Kept: overall_rating, total_reviews, rating_distribution, reviews (product, rating, review masked, order number, day). Removed: review_id. Added: distribution_pct, positive_pct (4-5 stars), negative_pct (1-2), latest_review_on, reviews_shown; shows 25 reviews unless limit.

### admin_list_end_user_groups
- Kept: group_name, leader (a name, masked), members_count, created_on. Removed: group_id (equals the FPO's user id). Added: `means` (an FPO always has exactly one group). Notes: AD-E7.

### admin_list_end_user_members
- Kept: name, village, is_active, joined_on. Removed: user_id, mobile (contact). Added: days_since_joined; filters search, is_active (applied here); note.member_totals over all matches (members, active, inactive, joined_last_30_days, first/last joined, top_villages); rows_total.

### admin_list_end_user_orders
- **Endpoint**: `.../orders` (skip, limit default 25). 8 fields; kept order_number (sales_order_number), status, ordered_on, num_products, quantity, order_value; removed order_id, indent_id (internal). Added days_since_order; note.page_totals. Notes: AD-E4.

### admin_get_end_user_order_totals (new)
- **Why**: "how much did this farmer spend", "when did they last order", "cancelled share". Reads every order page (30 x 100). Returns orders, orders_excluding_cancelled, order_value (cancelled apart), avg, total_quantity, cancelled share, by_status, by_month, largest order, first/last order, days since last, orders in 30 days.

## Questions

| Question | Status | Tool |
|---|---|---|
| How many farmers are active / suspended / deactivated? | Tool | admin_get_end_user_metrics, admin_get_end_user_totals |
| How many are waiting for KYC? | Tool | metrics.pending_verification; totals.active_needing_kyc |
| Farmers per state / dealer / FPO / month? | Compute | admin_get_end_user_totals |
| Which farmers are suspended and why? | Tool | admin_list_end_users (account_status=suspended) |
| Show this farmer's profile, KYC, land, crops | Tool | admin_get_end_user |
| Their bank or Aadhaar number, phone, address | Skipped | privacy: only on-file flags |
| What activities did they attend; last one? | Tool | admin_list_end_user_activities |
| Activity detail, participants' phones | Tool / Skipped | admin_get_end_user_activity (count only) |
| Ratings, share of bad reviews | Compute | admin_list_end_user_feedback |
| FPO members, how many inactive, villages | Compute | admin_list_end_user_members |
| What did they order, total spent, cancelled share | Compute | admin_list_end_user_orders, admin_get_end_user_order_totals |
| Daily/monthly active users, loyalty, repeat purchase | Gap | not tracked by the backend (AD-E6) |
| Orders of all farmers on the platform | Combine | admin_get_order_analytics (analytics module) |

## Backend fixes

| Id | Impact | Problem | File and line | AI layer today |
|---|---|---|---|---|
| AD-E1 | High | List rows are the raw user row: password_hash, 2FA flags, email, mobile, role ids. | user_service/repository.py 498-502 (`user.__dict__`) | whitelist; never returned |
| AD-E2 | High | Detail returns Aadhaar and PAN numbers, documents, address, GPS, DOB, bank account, IFSC, UPI, and FPO signatories' mobile and email. | user_service/service.py 3073-3140 (`get_end_user_detail`) | whitelist, flags only |
| AD-E3 | High | Activity detail returns every participant's mobile and the organiser's mobile and email; it also never checks the user took part (any activity id works). | user_service/router.py 1425-1433; activity_service/service.py 174-263 | whitelist, counts only |
| AD-E4 | Medium | The orders READ writes: it logs a product order-history row on every call. | user_service/service.py 3306 | none (cannot avoid the call) |
| AD-E5 | Medium | `type_name` is ignored by every `{user_id}` route (a farmer id works under /Fpo/). | user_service/router.py 1302-1470 | none |
| AD-E6 | Medium | Metrics: `total_farmers` is used for every type; 9 engagement fields and total_orders always null; growth shows 100 when last month had none; total includes deactivated, other counts do not. | user_service/service.py 2905-3040 | nulls dropped, caveats in `means` |
| AD-E7 | Low | Activities matched by mobile number (best effort, rating never filled); FPO members matched by `fpo_name == name` as well as fpo_id (name clashes); an FPO always has one group. | user_service/service.py 3207-3248, 3350-3395 | described in notes |
| AD-E8 | Medium | Activities, feedback, groups, members return every row with no paging. | user_service/router.py 1417-1470 | read whole, filtered and sliced here |
| AD-E9 | Low | List `limit` has no upper bound (default 100). | user_service/router.py 1209-1230 | tool caps at 100 |

## Checklist

- [x] Tool files, helpers, 2 new tools (11 total)
- [x] Tests `tests/tools/super_admin/test_super_admin_end_users.py` (34 pass) with `tests/fixtures/super_admin/end_users.py`
- [x] Rows file with real field lists
- [x] Every removed field listed; backend fixes logged
- [x] `import tools` ok

## Offline question check

Run against the fake backend (230 users, 130 orders, multi-page scans): totals by status, KYC, state, dealer, FPO share, month and the date filter match plain counts in code; order totals (value, cancelled split, largest, last 30 days) match; the 30-page cap reports `complete: false` with a warning; odd replies (empty, None, list, wrong shape) never raise; no secret value or sensitive key reaches any of the 11 answers. No WRONG found. Gaps as in the questions table.
