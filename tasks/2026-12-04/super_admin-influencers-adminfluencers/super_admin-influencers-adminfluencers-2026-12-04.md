# Super Admin Influencers (AD-I), 2026-12-04

## Goal and scope

The Super Admin's view of influencers: onboarding queue, KYC and verification, wallet and payout positions, campaigns, attributed orders, rankings and the audit trail, as worked-out answers with totals over every row. In scope: the read routes of influencer_service (`/admin/influencers`, `/admin/influencer-activity/*`), campaign_service (`/campaigns/admin/*`) and the wallet admin route. Out of scope: the CSV/Excel/PDF export and every write (create, update, deactivate, documents, bank accounts, payout review).

Privacy: these rows are KYC, bank, UPI and payout data of individuals. Whitelist rebuild (`super_admin_influencers_metrics.py`): no phone, email, WhatsApp, Aadhaar/PAN number, bank account, IFSC, UPI id, document link, address, GPS, date of birth, signature, settlement reference or reviewer id. The profile reuses `influencer_profile_metrics.add_profile_figures`; ledger and payout arithmetic reuses `influencer_wallet_metrics` (a payout is never counted twice). Flag fields avoid the trimmer's blocked words (`national_id_*`, `tax_id_*`). The audit log's old/new values hold Aadhaar, PAN and bank numbers, so only the NAMES of changed fields and the new value of a few harmless keys (status, doc_type, onboarding_status, kyc_status, is_active, action) are returned.

Caller-supplied `influencer_id` is accepted: all routes are gated Super Admin / Admin (`SUPER_ADMIN_ONLY`), tools gated to role "Super Admin".

## Base endpoint

`{BASE}/admin/influencers`, `{BASE}/admin/influencer-activity`, `{BASE}/campaigns/admin`, `{BASE}/wallet/admin` (influencer_main.py 53-55; main.py 1266-1269), header `Authorization: Bearer <user token>`.

## Backend endpoints

| Method and path | Use | Status |
|---|---|---|
| GET `/admin/influencers` | list (paged, limit 200) | Tool |
| GET `/admin/influencers/summary` | dashboard numbers | Tool |
| GET `/admin/influencers/export` | file | Skipped |
| GET `/admin/influencer-activity/{id}/profile` | profile | Tool |
| GET `.../financials` | wallet, ledger, payouts (no paging) | Tool |
| GET `.../campaigns` | campaigns (no paging) | Tool |
| GET `.../orders` | attributed orders (paged) | Tool (list + totals) |
| GET `.../earning-trackers` | payout requests (no paging) | Tool |
| GET `.../activity-timeline`, `.../onboarding-timeline`, `/audit-logs` | audit trail | Tool |
| GET `.../analytics/top-earners` | ranking by payouts | Tool |
| GET `/campaigns/admin/analytics/top-influencers` | ranking by sales | Tool |
| GET `/campaigns/admin/influencer-orders` | all attributed orders (no paging, no filters) | Tool |
| GET `/wallet/admin/transactions` | all ledger entries (no paging) | Tool |
| write routes | create, patch, deactivate, documents, bank accounts | Skipped |

## Tools before the rework

14 pass-through tools; descriptions of the platform order list and ledger said "one page" although the routes return every row, and the profile, financials, timelines and audit tools returned Aadhaar/PAN numbers, bank accounts and old/new values.

## Tool by tool

### admin_list_influencers
- **Endpoint/inputs**: `/admin/influencers`; search, status, period, state, city, include_deleted, sort_by, sort_dir, skip, limit (default 25). Not exposed: date_from, date_to, created_by.
- **Backend fields**: 10. **Kept (7)**: influencer_id, name, status, onboarding_status, state, city, created_at (as member_since). **Removed**: user_id (internal), email, mobile (contacts). **Added**: awaiting_approval, member_days; note.page_totals (influencers, by_status, by_onboarding_status, awaiting_approval, joined_last_30_days). Result: 10 -> 9.

### admin_get_influencer_totals (new)
- Counts over every influencer (30 pages of 100 max, note.scan): by status, onboarding status, awaiting approval, active_pct, by state (15), top cities, joined this month/last 30 days/by month, five longest waits for approval with days. Inputs: status, state, city, period, include_deleted.

### admin_get_influencer_summary
- 4 fields kept. Added not_active_influencers, active_pct, payout_commitment (paid + pending), paid_share_pct, `means` (total counts deactivated too; pending = requested not yet paid). Notes: AD-I5.

### admin_get_influencer_profile
- **Endpoint**: `.../{id}/profile`; about 60 fields. **Kept**: the influencer profile list (name, status, onboarding, state, district, kyc_status, working area, crops, languages, content focus, platforms, linked dealer and others) plus influencer_id.
- **Removed**: user_id, email, mobile, whatsapp, alternate numbers, father/spouse name, address lines, village, pincode, latitude, longitude, date of birth, Aadhaar and PAN numbers and document links, bank accounts (number, IFSC, UPI, holder), signature text and image, photo link, additional ID documents, declaration fields, prior-dealer history.
- **Added**: age_years, member_since/days, kyc_complete, national_id_on_file, tax_id_on_file, documents_uploaded, bank_account_on_file, bank_accounts, payout_method_set, profile_check, and the admin's view: national_id_verified, tax_id_verified, documents_verified, documents_pending, bank_accounts_verified/unverified, status_last_changed_on, needs_attention (list of what to chase). Notes: AD-I1 (High).

### admin_get_influencer_financials
- **Endpoint**: `.../financials`; per_partner (7 fields), ledger (9), payouts (9), all rows.
- **Kept**: per partner: partner_id, partner_name, available_balance, pending_commission, payout_in_transit, total_settled; ledger and payouts rebuilt typed.
- **Removed**: wallet_id, ledger_id, reference_id, transaction_type_id and reference_type (replaced by entry_type), payout_request_id, reviewed_by, settlement_reference (a bank transfer reference), raw timestamps.
- **Added**: totals over partners (incl. balance_after_payouts_in_transit), ledger_totals (earned, reversed, net, paid, requests, by month and partner, biggest credits, last credit/payout), newest 10 ledger entries, payout_totals by status with longest wait, newest 10 payouts. Notes: AD-I2.

### admin_list_influencer_campaigns
- 12 fields, all rows. Kept all; **added** rejected_or_other, avg_order_value, commission_pct, value_share_pct; note.campaign_totals (campaigns, by status, orders, value, commission, pending-approval orders, self_joined, assigned, campaigns_without_orders, best_campaign). Removed: none.

### admin_list_influencer_orders
- Paged, default 25. Backend 16 fields; kept order_number, order_status, farmer_name, campaign_name, influencer_name, product_name, order_value, commission_amount, commission_status (Pending/Approved/Rejected), created_at; removed attribution_id, order_id, campaign_id, influencer_id, referral_id, commission_status_id (internal). Added ordered_on, commission_pct, is_pending, days_pending; note.page_totals by commission status.

### admin_get_influencer_order_totals (new)
- Every page of one influencer's orders: orders, value, commission, average, commission_pct, pending_commission, by commission status, order status, campaign (top 10), top products, by month, first/last, last 30 days.

### admin_list_influencer_earning_trackers
- All rows, 7 fields; kept 6, removed request_id (internal); status codes made labels. Added days_waiting, payout_pct_of_available; shows 25; note.payout_totals (counts and amounts by status, still_to_receive, oldest wait, by payment method). payment_method is a method name, no account detail.

### admin_get_influencer_activity_timeline / admin_search_influencer_audit_logs
- Paged (default 25). Backend 13 fields. Kept: actor_name, actor_type, action, entity_type, description (masked), event time, plus (search only) influencer_id. Removed: log_id, actor_id, entity_id, event_metadata, **old_value, new_value** (Aadhaar, PAN, bank numbers). Added: changed_fields (names only), change (harmless keys only), days_ago; note.page_totals by action and actor. Notes: AD-I3 (High).

### admin_get_influencer_onboarding_timeline
- All events, oldest first. Same kept/removed as the audit; added step, days_since_previous; note.onboarding_summary (events, started_on, state approved/rejected/in progress, approved_on, days first to last, document and bank events, days since last).

### admin_list_top_earning_influencers
- Kept rank, influencer_id, name, total_payouts, total_commission_earned; added avg_per_payout, share_of_page_pct, `means`; note page totals. `total_payouts` is a COUNT of settled payouts and `total_commission_earned` the amount paid out (AD-I6).

### admin_list_top_influencers_by_sales
- Kept all 6; added avg_order_value, commission_pct, share_of_page_pct; note page totals.

### admin_list_all_influencer_orders
- No paging and no filters in the route: read whole, filtered here (status, product, dates), totals over every match in note.all_orders_totals, 25 rows shown. Backend 10 fields; kept order_id (only handle), date, farmer name, product, quantity, purchase value, commission, fulfilled_by, status; removed pincode (consumer location). Added commission_pct, days_since_order. Cannot say which influencer (AD-I4).

### admin_list_all_influencer_wallet_transactions
- No paging: read whole, filtered (entry_type, dates), note.all_entries_totals over every match (earned, reversed, net, paid, requests, by month, partner, influencer top 10, biggest credits). Backend 15 fields; kept influencer_id, partner, entry_type, amount, balance_effect, closing_balance, masked remarks, date, order_id; removed ledger_id, wallet_id, reference_id, transaction_type_id, reference_type, created_at, payment_type. Added influencer_name (one extra scan of the influencer list, failure leaves names empty).

## Questions

| Question | Status | Tool |
|---|---|---|
| Influencers per status/state, how many pending, how long waiting | Compute | admin_get_influencer_totals |
| Which are pending approval | Tool | admin_list_influencers |
| Total paid and pending payouts | Tool | admin_get_influencer_summary |
| Is this influencer's KYC done, what is pending | Tool | admin_get_influencer_profile |
| Show Aadhaar, PAN, bank, UPI, phone | Skipped | privacy: flags only |
| Wallet balance, paid so far, payouts in transit | Compute | admin_get_influencer_financials |
| Has she been paid, which payouts wait | Compute | admin_list_influencer_earning_trackers |
| Campaigns and sales of one influencer | Compute | campaigns, order totals |
| Top earners / top sellers | Tool | the two rankings |
| Platform sales or cancelled influencer orders last month | Compute | admin_list_all_influencer_orders |
| Platform commission paid last month, per partner | Compute | admin_list_all_influencer_wallet_transactions |
| Who approved her documents, how long did onboarding take | Tool | audit, onboarding timeline |
| Platform-wide payout requests by status and partner | Gap | no route (only per influencer; AD-I7) |
| Sales per influencer across the platform from the order list | Gap | rows carry no influencer (AD-I4); use the sales ranking |

## Backend fixes

| Id | Impact | Problem | File and line | AI layer today |
|---|---|---|---|---|
| AD-I1 | High | Profile sends Aadhaar and PAN numbers, document links, full bank accounts, address, GPS, DOB, contacts. | influencer_service/services/influencer_service.py 1463-1522 | whitelist, flags only |
| AD-I2 | High | Financials send settlement_reference, reviewer id, wallet ids. | influencer_service/services/influencer_admin_service.py 223-255 | dropped |
| AD-I3 | High | Audit log old/new values contain Aadhaar, PAN and bank numbers (e.g. document update). | influencer_service/services/influencer_service.py 498, 533, 568; repositories/audit_log_repository.py 17-35 | names of changed fields only |
| AD-I4 | Medium | Platform order list has no influencer, campaign or order number, no paging, no filters. | campaign_service/services/campaign_service.py 1011-1118 | read whole, filtered here |
| AD-I5 | Medium | Summary `total_influencers` counts deleted ones, `active` does not (no inactive figure). | influencer_service/services/influencer_admin_service.py 168-180 | not_active computed, caveat in `means` |
| AD-I6 | Low | Top earners: `total_payouts` is a count and `total_commission_earned` is settled receivable amount, misleading names. | influencer_admin_service.py 310-355 | renamed in `means` |
| AD-I7 | Medium | No platform-wide payout request list; wallet admin route and order list are unpaged. | campaign_service/wallet_router.py 218-232 | Gap noted |
| AD-I8 | Low | Ledger rows in financials carry wallet_id but no partner; earning trackers return no paging or ids usable elsewhere. | influencer_admin_service.py 223-255 | partner joined from per_partner |

## Checklist

- [x] Tool files, helpers, 2 new tools (16 total)
- [x] Tests `tests/tools/super_admin/test_super_admin_influencers.py` (47 pass) with `tests/fixtures/super_admin/influencers.py`
- [x] Rows file with real field lists
- [x] Every removed field listed; backend fixes logged
- [x] `import tools` ok

## Offline question check

Fake backend (130 influencers over 2 pages, 120 attributed orders over 2 pages, ledger, payouts, audit): totals by status/state/awaiting, the 30-page cap warning, financials (balance, ledger, a payout counted once, longest wait), order totals (value, commission, pending, by campaign/product), payout totals by status, platform order and ledger totals with filters and slicing, onboarding summary and audit changed-field names all match plain arithmetic. Odd replies never raise; no secret value (Aadhaar, PAN, bank, UPI, phone, email, settlement reference) or sensitive key reaches any of the 16 answers. No WRONG found. One bug found and fixed during checks: a key containing "aadhaar" is dropped by the trimmer, so flags are named national_id_verified and tax_id_verified.
