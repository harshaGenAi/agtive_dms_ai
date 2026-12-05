# Influencer profile (no menu code: `infprofile`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Influencers have no menu modules (`@influencer_tool(roles=("Influencer",))`), so the folder uses `inf` + module name. Backend-fix id prefix: **IN-P**. Helper: `ai-layer/tools/influencer/profile/metrics.py`. Tests: `ai-layer/tests/tools/influencer/test_influencer_profile.py` (+ `influencer_profile_fixture.py`). Tools: `ai-layer/tools/influencer/profile/tools.py`.

## 1. Goal and scope

Answer what an influencer asks about their own account, onboarding and referral rewards: is the account approved, what is left to complete, is KYC done, is a bank account on file, what is my referral code, how many people did I refer and were they rewarded. **Out:** every edit (profile, bank account, document routes), the admin influencer list/summary/export, and every sensitive value. The profile is the most sensitive module of the portal: phone, email, Aadhaar, PAN, bank account, IFSC, UPI id, full address, GPS, father or spouse name, signature and document links **never** reach the model. The tools answer with yes/no facts (`national_id_on_file`, `bank_account_on_file`, `kyc_complete`), not values.

## 2. Base endpoint

`{BASE}/api/v1/admin/influencers/{user_id}` (influencer_router, mounted at `/admin/influencers`), `{BASE}/api/v1/influencer/onboarding` (onboarding_router) and `{BASE}/api/v1/referral/...` (referral_service/router.py, prefix `/referral`). Header `Authorization: Bearer <token>`. The `{user_id}` placeholder is filled from the login, never from the model.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Profile | `GET /admin/influencers/{user_id}` (gate `_admin_or_self_by_user_id`: an influencer passes only when the path id is their own `user_id`) | Tool |
| Onboarding wizard | `GET /influencer/onboarding` (`INFLUENCER_ONLY`, keyed on the caller) | Tool |
| Referral code | `GET /referral/me` | Tool |
| Referral totals | `GET /referral/summary/me` | Tool |
| Referred people | `GET /referral/members/me` | Tool |
| Referral history | `GET /referral/history/me` | Tool (joined with `/referral/members/me` for names) |
| Reward point history, combined wallet | `GET /referral/usage-history/me`, `GET /referral/wallet-summary` | Skipped here (the wallet module covers points) |
| Edits | `PATCH/PUT/POST/DELETE /admin/influencers/...`, `PUT /influencer/onboarding`, `/referral/apply`, `/redeem`, `/use-points` | Skipped (writes) |
| Admin | `GET /admin/influencers`, `/summary`, `/export`, `/admin/influencer-activity/*` | Skipped (Super Admin only) |
| Picker | `GET /influencer/onboarding/sub-dealers` | Skipped (list of other businesses) |

## 4. Tools before the rework (6)

`get_influencer_my_profile`, `get_influencer_my_onboarding`, `get_influencer_my_referral_code`, `get_influencer_referral_summary`, `get_influencer_referral_member_stats`, `list_influencer_referral_history`. None had a field list: the whole payload went to the model. The profile tool's own description promised "email, mobile, ... address, KYC document status and bank accounts". The trimmer masks only keys named exactly `mobile`/`email`, so `alternate_contact_number`, `whatsapp_number`, `aadhar_number` (key dropped by the secret pattern, but `documents.aadhaar.number` is nested under another name), `bank_facilities_data[].upi_id`, document blob URLs, latitude and longitude, `primaryContactNumber`, `bankAccountNumber` and `signatureImage` all reached the model. The member list sent every referred person's email, mobile and avatar.

## 5. Tool by tool

### `get_influencer_my_profile`
- **Endpoint and inputs:** `GET /admin/influencers/{user_id}`. No inputs (the id is the login's).
- **Total fields from the backend:** about 57 top-level keys: 36 influencer-only columns (father or spouse name, alternate and WhatsApp numbers, address lines, village, mandal, district, state, postal code, country, photo, additional ID documents, linked sub-dealer and dealer, assigned employee, working area, farmers supported, crops, languages, area allocated, experience answers, content focus and platforms, declaration and signature), plus 23 built keys (ids, name, email, mobile, status, onboarding status and source, created_at, gender, date of birth, address, city, state, pincode, district, latitude, longitude, kyc_status, aadhar_number, pan_number, documents, bank_facilities_data); some overlap.
- **Kept (28):** name, status, onboarding_status, onboarding_source, gender, state, district, kyc_status, working_area, area_allocated, farmers_supported_count, crops_dealt, languages_spoken, primary_content_focus, platforms_used, linked_sub_dealer, linked_dealer, plus the facts and figures below.
- **Removed (not added):** phone numbers (mobile, alternate_contact_number, whatsapp_number), email, address (address, address_line1/2, village_town_city, mandal_taluka, city, postal_code, pincode), GPS (latitude, longitude), Aadhaar and PAN numbers (aadhar_number, pan_number and the `number` inside `documents`), document links (documents, photo_url, additional_id_documents), bank accounts (bank_facilities_data: holder, account number, IFSC, bank name, UPI id, payment mode), father_spouse_name, assigned_employee (a person), signature_text and signature_image, ids (influencer_id, user_id, influencer_detail_id), experience answers (learned_about_opportunity, worked_with_dealer_before, prior_dealer_name, prior_duration, prior_products_booked), preferred_content_format and the "other" free-text fields, declaration flags, country (always India), initiated_by.
- **Added after processing:** `member_since`, `member_days` (from created_at, today in IST); `age_years` (from the date of birth; the date itself is not returned); `kyc_complete` (KYC status VERIFIED, APPROVED, COMPLETE or COMPLETED); `national_id_on_file` (an Aadhaar number is saved) and `tax_id_on_file` (PAN saved), named so the trimmer's secret pattern does not drop them; `documents_uploaded` (count of identity documents with a file or number); `bank_account_on_file` and `bank_accounts` (count of accounts with an account number or UPI id); `payout_method_set`; `profile_check` (false when the account is active but KYC is not complete).
- **Result in numbers:** 28 kept or added, against about 57 top-level keys, with no sensitive value.
- **Tool note:** none.
- **Notes and open points:** the answer is rebuilt in place from a whitelist, so a key the deployed backend adds later is dropped too. If the backend sends a list instead of an object, the tool does not raise (the reply passes through the trimmer only). IN-P1, IN-P2, IN-P4.

### `get_influencer_my_onboarding`
- **Endpoint and inputs:** `GET /influencer/onboarding`. No inputs.
- **Total fields from the backend:** about 66 top-level keys: the 58 form fields (`READ_FIELDS`), plus userId, displayUserId, accountStatus, influencerCode, verificationStatus, `registration` (13 keys) and `onboarding` (7 keys, with the step list).
- **Kept (26):** influencer_code, account_status, verification_status, approval_status, submitted_at, reviewed_at, remarks, kyc_status, onboarding_completed, current_step, next_incomplete_step, completed_steps, total_steps, completion_percent, missing_mandatory_fields, steps (step, label, completed, missing_fields), declaration_accepted, plus the figures below.
- **Removed (not added):** every form value: full name, father or spouse name, date of birth, gender, phones (primaryContactNumber, alternateContactNumber, whatsappNumber), email, address lines, village, mandal, district, state, postal code, country, aadharNumber, panNumber and their document lists, photoUrl, additionalIdDocuments, linkedSubDealer, linkedDealer, assignedEmployee, working area and the other operational answers, paymentMode, upiId, bankAccountNumber, ifscCode, bankName, accountHolderName, experience answers, signatureText, signatureImage, declarationDate, content focus and platforms; also userId, displayUserId, reviewedBy (an admin's user id), statusId, onboardingSource and onboardingStep (duplicates).
- **Added after processing:** `has_code`, `steps_left`, `kyc_complete`, and yes/no facts `national_id_on_file`, `tax_id_on_file`, `identity_documents_uploaded` (count), `photo_on_file`, `bank_details_on_file`; `remarks` is the reviewer's text with phone numbers, emails and ID numbers masked and cut to 400 characters (`remarks_shortened` says if cut).
- **Result in numbers:** 26 kept or added, against about 66.
- **Tool note:** none.
- **Notes and open points:** missing field names (for example `declarationDate`) are field labels, not values. IN-P3.

### `get_influencer_my_referral_code`
- **Endpoint and inputs:** `GET /referral/me`. No inputs. Reuses the farmer's field list and figures (`REFERRAL_CODE_FIELDS`, `add_referral_code_figures`): same route and shape.
- **Total fields from the backend:** 7.
- **Kept (7):** referral_code, share_message, total_earned_points, total_used_points, available_points, plus `has_code` and `points_check`.
- **Removed (not added):** user_id.
- **Added after processing:** `has_code`; `points_check` (earned minus used equals available).
- **Result in numbers:** 7 kept or added, against 7 (user_id out, two added).
- **Tool note:** none.
- **Notes and open points:** the route creates the code and wallet when missing (IN-P6). The share text says "other farmers" (IN-P5).

### `get_influencer_referral_summary`
- **Endpoint and inputs:** `GET /referral/summary/me`. No inputs. Reuses the farmer's list and figures (`REFERRAL_SUMMARY_FIELDS`, `add_referral_summary_figures`).
- **Total fields from the backend:** 8.
- **Kept (10):** referral_code, total_earned_points, total_used_points, available_points, member_count, pending_referrals, awarded_referrals, plus `not_yet_awarded`, `awarded_pct`, `points_check`.
- **Removed (not added):** user_id.
- **Added after processing:** `not_yet_awarded` (members minus awarded), `awarded_pct`, `points_check`.
- **Result in numbers:** 10 kept or added, against 8.
- **Tool note:** none.
- **Notes and open points:** none.

### `get_influencer_referral_member_stats`
- **Endpoint and inputs:** `GET /referral/members/me`. New input `limit` (members to list, default 25, at most 100; not sent to the backend: the route returns every member).
- **Total fields from the backend:** 5 counts, plus 12 per member (user_id, name, first_name, last_name, email, mobile, display_user_id, org_type, referral_time, referral_status, reward_status, reward_points, avatar: 13).
- **Kept, per member (6):** name, org_type, referral_time, referral_status, reward_status, reward_points. Counts kept: total_members, pending_members, signed_up_members, awarded_members.
- **Removed (not added):** user_id, first_name, last_name (duplicates of name), email, mobile, display_user_id, avatar (a blob link); the response's own user_id.
- **Added after processing:** over EVERY member (not just those listed): `not_yet_awarded`, `awarded_pct`, `points_awarded`, `by_org_type`, `latest_referral_on`; and `members_shown` / `members_listed_of`. Members are sorted newest first and cut to the limit.
- **Result in numbers:** 6 per member and 11 overall, against 13 per member and 5 counts.
- **Tool note:** none (the counts say how many were listed).
- **Notes and open points:** IN-P5 (unpaged, sends contacts).

### `list_influencer_referral_history`
- **Endpoint and inputs:** `GET /referral/history/me`, and `GET /referral/members/me` (only to turn ids into names). No inputs.
- **Total fields from the backend:** 9 per record.
- **Kept (10):** referral_tracking_id (the id `get_influencer_action_detail` needs), entered_referral_code, referral_status, reward_status, reward_points, validated_at, rewarded_at, plus the figures below.
- **Removed (not added):** referrer_user_id and new_user_id (ids; new_user_id is used only to look the name up).
- **Added after processing:** `farmer_name` (from the member list; empty if that call fails), `is_rewarded`, `days_to_reward`, `days_since_referred`; the note's `all_records_totals` (records, rewarded, not_yet_rewarded, points_awarded, by_referral_status) covers every record because the route sends them all.
- **Result in numbers:** 10 kept or added, against 9.
- **Tool note:** `all_records_totals`.
- **Notes and open points:** the route is unpaged; the tool shows at most 100 rows, the totals cover all.

## 6. New tools

None. Counts and totals are computed inside the existing tools.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| Show my profile. Is my account active? | Tool | get_influencer_my_profile |
| Is my KYC done? | Tool | get_influencer_my_profile (`kyc_complete`) or get_influencer_my_onboarding |
| Have I uploaded my Aadhaar and PAN? Is my bank account on file? | Compute | national_id_on_file, tax_id_on_file, bank_account_on_file |
| How old is my account? How many farmers do I support? Which crops and languages? | Compute | get_influencer_my_profile |
| Is my account approved? Why was it rejected? | Tool | get_influencer_my_onboarding (approval_status, remarks) |
| What is left to complete my application? | Tool | get_influencer_my_onboarding (steps, missing_mandatory_fields) |
| What is my influencer code? | Tool | get_influencer_my_onboarding (influencer_code) |
| What is my referral code? Share it. | Tool | get_influencer_my_referral_code |
| How many reward points do I have? | Tool | get_influencer_my_referral_code / get_influencer_referral_summary |
| How many people did I refer? Who joined? | Compute | get_influencer_referral_member_stats |
| How many referral rewards have I received? | Compute | get_influencer_referral_summary (awarded_pct) |
| Was my referral of X rewarded? Which are still waiting? | Combine | list_influencer_referral_history (names joined from the member list) |
| What is my phone, email, PAN, Aadhaar number, bank account or UPI id? | Skipped | never exposed; the tools say only whether they are on file |
| What is my address? | Skipped | not exposed (only state and district) |
| Change my bank details or address | Skipped | write |
| Use my points | Skipped | write |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| IN-P1 | `GET /admin/influencers/{user_id}` (`influencer_router.py:239`, `get_influencer` at `:241`-`:249`) sends an influencer their own full record with the Aadhaar and PAN numbers in clear, bank account, IFSC and UPI id, GPS, address, signature, and document links turned into raw blob URLs by `add_azure_blob_urls` (`:249`). There is no slim self route. | High | Open | Field list and rebuilt answer; only yes/no facts and non-identifying details are returned. |
| IN-P2 | Self-service uses an admin-prefixed route whose path carries the user id (the gate compares it with the caller's, `influencer_router.py:66`-`:80`). A `/influencer/me` route would remove the placeholder. | Low | Open | The id is filled from the login, never from the model. |
| IN-P3 | `GET /influencer/onboarding` (`onboarding_router.py:32`-`:53`) returns the whole form again (Aadhaar, PAN, bank, UPI, signature image, photo link) and `registration.reviewedBy` (an admin user id, `influencer_onboarding_service.py:588`). | High | Open | Field list; form values never reach the model; `remarks` masked. |
| IN-P4 | `kyc_status` is free text defaulting to `pending` (`user_service/model.py:325`); the only documented success value is `VERIFIED` (`influencer_farmer_service.py:30`). | Low | To verify | `kyc_complete` is true for VERIFIED, APPROVED, COMPLETE, COMPLETED. |
| IN-P5 | `GET /referral/members/me` (`referral_service/service.py:431`-`:469`) returns every referred person unpaged, with email, mobile and avatar. The share text (`:200`) says "with other farmers" for an influencer. | Medium | Open | Members cut to a limit, contacts dropped; counts over all members. |
| IN-P6 | `GET /referral/me` (`service.py:189`-`:204`) writes: it creates the referral code and the wallet when missing. A GET with side effects. | Low | Open | None needed; the tool only reads the answer. |
| IN-P7 | `GET /referral/history/me` carries user ids only, no names or status labels, so a question about a person needs a second route. | Low | Open | The tool joins the names from `/referral/members/me`. |

## 9. Checklist and result

- [x] All 6 tools reworked; no phone, email, address, GPS, Aadhaar, PAN, bank, UPI, signature or document link in any answer (asserted in the tests with a fixture holding every one).
- [x] Facts worked out in code (KYC complete, on file, age, member days, steps left, awarded share, points, days to reward).
- [x] Member list capped and its counts cover every member; history totals cover every record.
- [x] Offline check on a fake backend with plain-code expected values: `tests/tools/influencer/test_influencer_profile.py`, 7 tests passed.
- [x] Odd shapes (empty list, text, empty body, wrong types) and backend errors do not raise.
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
