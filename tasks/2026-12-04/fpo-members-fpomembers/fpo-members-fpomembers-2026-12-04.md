# FPO members: farmers, join requests and farmer groups (no menu code: `fpomembers`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. FPOs have no menu modules (`@fpo_tool(roles=("Fpo", "FPO"))`). Files: `ai-layer/tools/fpo/members/tools.py`; helpers `fpo_members_metrics.py` (slim rows and figures), `fpo_members_totals.py` (page reading and totals) and, shared with the profile module, `fpo_profile_metrics.py` (`record_call`, small text helpers). Tests: `ai-layer/tests/tools/fpo/test_fpo_members.py` (+ `fpo_members_fixture.py`). Farmer land and crop figures reuse `tools/farmer/profile/metrics.py` (imported, not changed).

## 1. Goal and scope

Answer what an FPO asks about its member farmers and groups: how many members, how many are in a group, who joined this month, who has the most land, farmers and acres per village, which join requests are waiting and for how long, which groups exist and how big they are, who is in a group and how much land it holds, and the land and crops of one member. **Out:** every write (onboard farmer, edit farmer, create/edit group, remove from group, approve or reject a join request, request to join, new-FPO request) and the Super Admin `/end-users/...` routes.

**Privacy decisions:** a member is identified by name and farmer code (display id). Phone numbers (`mobile`, `phone`), emails (join requests carry one), PAN, Aadhaar, bank details, document links, GPS points and every id except the farmer id (needed to open one farmer) are never returned. For one farmer the tool keeps land, crops, KYC progress and only whether bank details are on file and verified. Group leaders are returned by name only (the backend adds the leader's phone). Descriptions say plainly that phones and emails are not given, and that phone numbers cannot be searched.

## 2. Base endpoint

`{BASE}/api/v1/fpo/...` (`fpo_router`, mounted at `/fpo`) and `{BASE}/api/v1/users/me/farmer-management/summary` (`me_router`, mounted at `/users`). Header `Authorization: Bearer <token>`. Every route is `FPO_ONLY` and scoped to the caller's roster (`FpoMemberMap`, `member_status = active`; join requests are `pending`); a farmer outside the roster is a 404.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Hub tiles | `GET /users/me/farmer-management/summary` | Tool (+ two count calls) |
| Farmers tab | `GET /fpo/farmers` (`filter`, `search`, `page`, `pageSize` 1 to 100, default 20) | Tool |
| One farmer | `GET /fpo/farmers/{farmer_id}` (roster check) | Tool |
| Join requests | `GET /fpo/farmers/join-requests` | Tool |
| Groups tab | `GET /fpo/farmer-groups` | Tool |
| One group | `GET /fpo/farmer-groups/{group_id}` (UUID or code like FG-001) | Tool |
| Group members | `GET /fpo/farmer-groups/{group_id}/members` | Tool |
| Onboard a farmer | `POST /users/me/farmers` | Skipped (write) |
| Edit a farmer | `PUT /fpo/farmers/{farmer_id}` | Skipped (write) |
| Approve or reject a request | `POST /fpo/farmers/join-requests/{farmer_id}/approve` and `/reject` | Skipped (write) |
| Create, edit a group, remove a member | `POST /fpo/farmer-groups`, `PUT /fpo/farmer-groups/{id}`, `DELETE /fpo/farmer-groups/{id}/members/{farmer_id}` | Skipped (writes) |
| Farmer asks to join / new FPO | `POST /users/me/fpo-join-request`, `POST /users/me/new-fpo-request` | Skipped (farmer-side writes) |
| Super Admin member and group views | `/end-users/{type}/{id}/members`, `/groups`, `/orders`, `/feedback` | Skipped (Super Admin only) |

## 4. Tools before the rework (7)

`get_my_fpo_farmer_summary`, `list_my_fpo_farmers`, `get_my_fpo_farmer`, `list_my_fpo_join_requests`, `list_my_fpo_farmer_groups`, `get_my_fpo_farmer_group`, `list_my_fpo_farmer_group_members`; each one `GET`, no field list, backend default page of 20. Problems: farmer rows carried `mobile` and `phone` (the trimmer masks `mobile` by exact key but `phone` too only because the key is named so, and the formatted number `+91 98765 43210` was masked to its last 4 digits, still a partial number); join requests carried the farmer's `email`; `get_my_fpo_farmer` returned the whole record (about 90 keys: PAN, Aadhaar, bank detail, document links, GPS); the answers are `{farmers|requests|groups|members: [...], pagination}` objects, which the trimmer does not recognise as lists, so no row cap and no field list applied; `list_my_fpo_farmers` said "with their group" but the backend returns only a group id; the `search` text said "name or phone" but the backend matches name and farmer code only; "recently onboarded" is a 24-hour window, not "recent". No totals.

## 5. Tool by tool

### `get_my_fpo_farmer_summary`
- **Endpoint and inputs:** `GET /users/me/farmer-management/summary`. No inputs. Also `GET /fpo/farmers/join-requests` and `GET /fpo/farmers?filter=not_in_group` asking for one row each, to read the totals.
- **Total fields from the backend:** 5, plus 4 per recent onboard (userId, name, displayUserId, onboardedOn).
- **Kept:** totalFarmers, totalFarmerGroups, totalFarmersInGroups, groupsCreatedThisMonth; per recent onboard the name, farmer code and date.
- **Removed (not added):** userId.
- **Added after processing:** `farmers_not_in_group` (exact, from the `not_in_group` filter's total; falls back to total minus in-groups), `pct_in_groups`, `new_in_last_24_hours`, `pending_join_requests`, `means` (what each count covers).
- **Result in numbers:** 9 + recent list against 5.
- **Notes and open points:** `total_groups` counts ACTIVE groups only while the groups tab lists all (FPO-M3). `recentOnboards` is a 24-hour window capped at 10 (FPO-M2); "this month" is in the totals tool.

### `list_my_fpo_farmers`
- **Endpoint and inputs:** `GET /fpo/farmers`. Inputs: `filter` (all, not_in_group, recently_onboarded), `search` (name or farmer code), `page`, `pageSize` (25 when left out, backend default is 20), and **new `village`** (reads every member and filters here, so the total is exact). One extra call reads the groups to name each farmer's group (skipped for `not_in_group`).
- **Total fields from the backend:** 13 per row.
- **Kept (13):** farmerId (as farmer_id), name, displayId (display_id), village, landAreaAcres (land_area_acres), status, onboardedOn (onboarded_on).
- **Removed (not added):** mobile, phone (phone numbers); fpoCode and onboardedAt (duplicates of displayId and onboardedOn); location (split: the state is kept as `state`); groupId (replaced by the group code and name).
- **Added after processing:** `state` (from location), `in_group`, `group_code`, `group_name`, `days_since_onboarded`, `is_new` (joined in the last 30 days); `total`, `page`, `total_pages`; the note carries `rows_shown` and `rows_total`.
- **Result in numbers:** 13 per row against 13 (2 phone numbers and 2 duplicates out, 6 worked-out ones in).
- **Notes and open points:** each page is at most 100 rows; the village path reads up to 2,000 members and says in the note (`scan`) when the cap is hit. Phone search is not possible (FPO-M1). A member with no village shows `village: null`.

### `get_my_fpo_farmer`
- **Endpoint and inputs:** `GET /fpo/farmers/{farmer_id}`. Input: `farmer_id` (required, from the list).
- **Total fields from the backend:** about 90 top-level keys (user 11, user-details about 75, `land_holdings` 24 columns per parcel, `crop_details` 9 per crop, `bank_detail` 13, `landholding`, `statusHistory` with documents).
- **Kept:** name, farmer code, gender, account status, KYC status, created date (as registered_on), village/city/state/pincode, language, onboarding completed, services interested, the mapped dealer's name; per parcel and crop the same 15 and 7 fields as the farmer's own profile tool; from `statusHistory` the current stage, stages with dates and the document counts.
- **Removed (not added):** email, mobile, alternate mobile, PAN, Aadhaar, name as per id, every document and photo link (KYC, land records, agreement, video KYC), GPS, bank detail (all 13 columns), ids, referral and subscription keys, signup and consent flags, the legacy land and crop maps, the full date of birth, the per-document list with reviewer names.
- **Added after processing:** `age_years`, `bank_detail_status` {on_file, account_verified}, `kyc_progress`, `farm_summary`, `land_summary`, `crop_summary` (acres in total, by ownership, irrigation and state, leases; crops per name and season; same arithmetic as the farmer profile tool).
- **Result in numbers:** about 20 top-level fields against about 90.
- **Notes and open points:** the backend allows the whole record (including bank and PAN) for the FPO that owns the member (FPO-M4); the tool does not pass it on.

### `list_my_fpo_join_requests`
- **Endpoint and inputs:** `GET /fpo/farmers/join-requests`. Inputs: `page`, `pageSize` (25 when left out).
- **Total fields from the backend:** 18 per row (the 13 of a farmer row plus requestedAt, memberStatus, source, email, state).
- **Kept:** farmerId, name, displayId, village, state, landAreaAcres, source, requestedAt (as requested_on).
- **Removed (not added):** mobile, phone, email; fpoCode, onboardedAt, onboardedOn (duplicates of the request date); location; groupId (always null); memberStatus (always pending); status.
- **Added after processing:** `days_waiting`, `waiting_over_7_days`; `total`, `page`, `total_pages`.
- **Result in numbers:** 10 per row against 18.
- **Notes and open points:** oldest waiting and counts by village are in the totals tool.

### `list_my_fpo_farmer_groups`
- **Endpoint and inputs:** `GET /fpo/farmer-groups`. Inputs: `page`, `pageSize` (25 when left out).
- **Total fields from the backend:** 8 per group (groupId, displayGroupId, name, status, leader {farmerId, name, phone}, memberCount, totalLandAreaAcres, createdAt) and 3 totals on the answer (totalGroups, totalFarmersInGroups, groupsCreatedThisMonth).
- **Kept:** displayGroupId (group_code), name, status, leader's name, memberCount, totalLandAreaAcres (land_acres), createdAt (created_on); the three totals.
- **Removed (not added):** groupId (UUID; the code works as the id), leader.farmerId, leader.phone.
- **Added after processing:** `avg_acres_per_member`, `days_since_created`, `is_empty`, `page_members`, `page_land_acres`; `total`, `page`, `total_pages`.
- **Result in numbers:** 10 per group against 8.
- **Notes and open points:** the largest groups and the average size over all groups are in the totals tool.

### `get_my_fpo_farmer_group`
- **Endpoint and inputs:** `GET /fpo/farmer-groups/{group_id}`. Input: `group_id` (UUID or code like FG-001).
- **Total fields from the backend:** 7 (groupId, displayGroupId, name, status, leader {farmerId, name}, totalMembers, createdAt).
- **Kept:** displayGroupId (group_code), name, status, leader's name, totalMembers (member_count), createdAt (created_on).
- **Removed (not added):** groupId, leader.farmerId.
- **Added after processing:** `days_since_created`, `is_empty`.
- **Result in numbers:** 8 against 7.

### `list_my_fpo_farmer_group_members`
- **Endpoint and inputs:** `GET /fpo/farmer-groups/{group_id}` and `GET /fpo/farmer-groups/{group_id}/members`. Inputs: `group_id`, `page`, `pageSize` (25 when left out). The tool reads every page of the group and slices the requested page itself.
- **Total fields from the backend:** 14 per row (the 13 of a farmer row plus addedToGroupAt).
- **Kept:** farmer_id, name, display_id, village, state, land_area_acres, status, onboarded_on, added_to_group_on.
- **Removed (not added):** mobile, phone; fpoCode, onboardedAt; location; groupId (every row has the same one).
- **Added after processing:** `days_since_onboarded`, `is_new`; the group header; `group_totals` over every member {members, total_land_acres, farmers_without_land, avg_acres_per_member, by_status, joined_last_30_days, by_village}.
- **Result in numbers:** 11 per row against 14, plus the totals.
- **Notes and open points:** the scan is capped at 2,000 members and the note says when it is hit.

## 6. New tools

### `get_my_fpo_member_totals`
- **Reason:** the routes have no totals by village, status, land, month or group, and the lists show at most 100 rows a page.
- **Endpoint and inputs:** reads `GET /fpo/farmers` (every page), `GET /fpo/farmer-groups`, `GET /fpo/farmers/join-requests`; input `with_crops` (flag): also reads the record of the 150 members with the most land (`GET /fpo/farmers/{id}`, 10 at a time).
- **Total fields from the backend:** the three list rows above.
- **Kept / removed:** the slim rows only (see the list tools); nothing personal is read into a total.
- **Added after processing:** `members` {count, by_status, active, inactive, in_a_group, not_in_a_group}; `onboarding` {new_this_month, new_last_7_days, new_last_30_days, by_month (last 12), latest_joined_on}; `land` {total_acres, farmers_with_land, farmers_without_land, avg_acres_per_farmer_with_land, farmers_by_land_size, largest_holders (names)}; `villages` {count, by_village (farmers and acres, top 15), farmers_without_village}; `states`; `groups` {count, by_status, empty_groups, avg_members_per_group, largest_groups, members_per_group_from_roster, groups_created_this_month}; `join_requests` {pending, waiting_over_7_days, oldest_waiting_days, by_source, by_village}; with `with_crops`: `crops` {farmers_read, farmers_total, complete, farmers_with_crops, by_crop (farmers and acres)}.
- **Tool note:** `scan` {farmers_read, farmers_matching, complete, warning}; the crops block has its own `complete` and `warning`.
- **Notes and open points:** the cap is 20 pages of 100 members; crops cover the 150 members with the most land, so crop figures are partial for a bigger roster and say so. `inactive` counts members whose account status is anything but active.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many farmers do I have? | Tool | get_my_fpo_farmer_summary |
| How many are not in a group? | Tool | summary (farmers_not_in_group) |
| How many join requests are pending? | Tool | summary (pending_join_requests) |
| Who joined in the last day? | Tool | summary (recent_onboards) |
| How many farmers joined this month / in the last 30 days / by month? | Compute | get_my_fpo_member_totals (onboarding) |
| How many are active or inactive? | Compute | totals (members) |
| How many farmers per village / per state? | Compute | totals (villages, states) |
| Show the farmers in Khed | Combine | list_my_fpo_farmers (village) |
| Find farmer Ramesh / FRM0001 | Tool | list_my_fpo_farmers (search) |
| Which farmers are not in a group? | Tool | list_my_fpo_farmers (filter) |
| How much land do my members have in total / on average? | Compute | totals (land) |
| Who has the most land? | Compute | totals (land.largest_holders) |
| How many farmers have under 2 acres? | Compute | totals (land.farmers_by_land_size) |
| How many farmers grow onion, and on how many acres? | Combine | totals with_crops (crops.by_crop) |
| What does farmer X grow / how much land does X have? | Tool | get_my_fpo_farmer |
| Is farmer X's KYC verified? | Tool | get_my_fpo_farmer |
| Which requests have waited longest? | Compute | list_my_fpo_join_requests (days_waiting), totals (join_requests) |
| Which groups do I have? Which is biggest? Any empty? | Compute | list_my_fpo_farmer_groups, totals (groups) |
| Who is in group FG-001 and how much land does it hold? | Compute | list_my_fpo_farmer_group_members (group_totals) |
| Who leads group FG-002? | Tool | get_my_fpo_farmer_group |
| A farmer's phone number or email | Skipped | not exposed on purpose |
| A farmer's PAN, Aadhaar or bank details | Skipped | not exposed on purpose |
| Approve or reject a request, add a farmer, make a group | Skipped | writes |
| Search farmers by phone number | Gap | backend searches name and code only (FPO-M1) |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| FPO-M1 | `GET /fpo/farmers` `search` matches name, first and last name and farmer code only, while the tool description used to say "name or phone". | Low | Open | Description corrected; phone search is a gap. |
| FPO-M2 | `filter=recently_onboarded` and the summary's `recentOnboards` are a 24-hour window (capped at 10); nothing gives "this month" or "last 7 days". | Medium | Open | The totals tool counts new members this month, 7 and 30 days and by month from every row. |
| FPO-M3 | The summary's `totalFarmerGroups` counts ACTIVE groups only; the groups list shows all statuses. `totalFarmersInGroups` counts group members whatever their roster status, so total minus in-groups can be wrong. | Medium | Open | `farmers_not_in_group` is read exactly from the `not_in_group` filter; the totals tool counts groups by status. |
| FPO-M4 | `GET /fpo/farmers/{id}` returns the whole farmer record (PAN, Aadhaar, bank, documents, GPS) to the FPO. | High | Open | The tool rebuilds a whitelisted answer; a slim route (or a `fields` filter as `/users/me/details` has) would be better. |
| FPO-M5 | The farmer rows give only `groupId`, no group name or code; the join-request and group-member rows repeat 13 farmer keys including two phone fields. | Medium | Open | The tool reads the groups once to name each group; phones are dropped. |
| FPO-M6 | The list answers are objects (`farmers`, `requests`, `groups`, `members` plus `pagination`) while other portals use `data` + `total`, so the shared trimmer cannot cap or project them. | Low | Open | Rows are rebuilt from a whitelist inside the tools and `total` and `rows_total` are filled in. |
| FPO-M7 | The land area in a row is the sum of all parcels converted only from Hectare (`like 'hectare%'`); Guntha, Cent, Bigha and the rest are taken as acres. | Medium | Open | Returned as the backend gives it; the single-farmer tool converts known units and flags unknown ones. |
| FPO-M8 | Join-request rows leave `group_id` and `member_status` fixed (null, pending) and add `email`, a contact detail the screen does not need. | Low | Open | Dropped. |
| FPO-M9 | `GET /fpo/farmers` outer-joins group membership; if the one-group-per-farmer constraint is ever relaxed a farmer would appear once per group and the totals would double count. | Low | To verify | None needed today. |
| FPO-M10 | Group detail and group list differ in the leader object (the list adds the leader's phone) and the count key (`memberCount` or `totalMembers`). | Low | Open | Both handled; phone dropped. |

## 9. Checklist and result

- [x] All 7 tools reworked from whitelists; one new tool (`get_my_fpo_member_totals`); no phone, email, PAN, Aadhaar, bank detail, document link or GPS point in any answer (asserted in the tests, also for list, text and wrong-typed replies).
- [x] List tools ask for 25 rows by default; totals read every page up to a cap of 2,000 members and say when it is hit (tested with 2,100).
- [x] Totals checked against plain-code sums over 230 made-up members, 4 groups and 12 join requests: members by status and group, land, bands, per village, new this month, requests waiting, group land.
- [x] Offline check: `tests/tools/fpo/test_fpo_members.py`, 13 tests passed. `test_core.py`, `test_new_reads.py`, `test_fpo_tools.py`, `test_order_list_fields.py` and the other fpo tests pass; `python -c "import tools"` works.
- [ ] `TOOLS.md` rows: in `tools-md-rows.md` for the lead to merge (also change the module count and tool count line at the top of `tools/fpo/TOOLS.md`: one new tool, 38 in all).
