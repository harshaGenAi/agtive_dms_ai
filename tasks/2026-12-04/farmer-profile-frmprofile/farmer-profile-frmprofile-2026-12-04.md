# Farmer profile (no menu code: `frmprofile`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Farmers have no menu modules (`@farmer_tool(roles=("Farmer",))`), so the folder uses `frm` + module name. Helper: `ai-layer/tools/farmer/profile/metrics.py`. Tests: `ai-layer/tests/tools/farmer/test_farmer_profile.py` (+ `farmer_profile_fixture.py`).

## 1. Goal and scope

Answer what a farmer asks about their own account: name, address, status, how much land they have (in acres, by ownership and irrigation), which crops they grow and on how many acres, and when a lease ends. **Out:** any edit (`PUT /users/me/details`), the KYC documents (`/users/me/documents`), bank details, PAN and Aadhaar, phone, email, ids, GPS points and document links.

## 2. Base endpoint

`{BASE}/api/v1/users/me/details` (user_service router, mounted at `/users`). Header `Authorization: Bearer <token>`. Guarded by `get_current_user` only; it reads the caller's own `user_id`, no id is taken from the request.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Profile, Land, Crops | `GET /users/me/details?fields=a,b,c` | Tool (both tools; the `fields` filter is fixed inside each tool) |
| Profile edit | `PUT /users/me/details` | Skipped (write) |
| Documents | `GET /users/me/documents` | Skipped (KYC files) |
| Raw user row | `GET /users/me` | Skipped (the same user keys, with phone and email) |
| Land delete, other writes | `DELETE .../land/{id}` etc. | Skipped (writes) |

## 4. Tools before the rework (2)

`get_my_farmer_profile` and `get_my_farm_land_and_crops`, both `GET /users/me/details` with a fixed `fields`. Neither had a field list, so the whole payload went to the model, including mobile and email (masked only if the key is exactly `mobile`/`email`), nested `role`/`team`/`reportingManager`/`user` and every land and crop column with its id. No totals: the model had to add up areas and convert units itself.

## 5. Tool by tool

The backend payload for a farmer: user keys 22 + role, team, reportingManager (25), user-details keys 59 (plus `user`, a nested copy of the user row with phone and email), and for a farmer `land_holdings` (24 columns per parcel), `crop_details` (9 columns per crop) and `bank_detail`. About 88 top-level keys. `fields` keeps the keys asked for plus `userId`, `entityId`, `displayUserId` (always added by the backend).

### `get_my_farmer_profile`
- **Endpoint and inputs:** `GET /users/me/details`. No inputs. The `fields` sent: name, firstName, lastName, gender, dateOfBirth, status, orgType, address, city, state, pincode, country, createdAt, kycStatus, onboardingCompleted, languagePreferred, isFpoMember, fpoName, servicesInterested, selectedDealer, land_holdings, crop_details.
- **Total fields from the backend:** about 88 top-level keys (see above).
- **Kept (12):** name, gender, status, kyc_status, language, services_interested, onboarding_completed, plus renamed: member_since (createdAt day), fpo_member_of (fpoName, only when isFpoMember), preferred_dealer (selectedDealer name only), address (object, village/city/state/pincode).
- **Removed (not added):** phone numbers (mobile, alternateMobile), email, every id (userId, entityId, displayUserId, roleId, teamId, reportingManagerId, mappedDealerId, dealer id inside selectedDealer), PAN, Aadhaar, name_as_per_id, bank_detail, documents and every `*Documents`/`*Url` key (KYC, photo, video KYC, agreement), GPS (latitude, longitude, geoLocation), referral keys, subscription keys, onboardingStep, signupSource, terms/consent flags, the nested role/team/reportingManager/user, the legacy `landData`/`cropFarmingData` maps, password/2FA/preferences keys, the full date of birth (age is returned instead), country (always India), and all the FPO keys of other roles.
- **Added after processing:** `age_years` (from date of birth, today in IST), `farm_summary` {parcels, total_acres, crops_count, crop_names}.
- **Result in numbers:** 13 kept or added, against about 88.
- **Tool note:** none.
- **Notes and open points:** the `address` column is a free-text line (usually the village); it is returned as `address.village`. Land holdings are read only to build the farm summary.

### `get_my_farm_land_and_crops`
- **Endpoint and inputs:** `GET /users/me/details?fields=name,land_holdings,crop_details`. No inputs.
- **Total fields from the backend:** 24 per land parcel, 9 per crop.
- **Kept, per parcel (15):** ownership_type, area, area_unit, irrigation_type, water_sources, borewell_count, borewell_size, river_name, survey_number, lease_expiry_date, and the address as village_city (from city_district), state, pincode; plus the two added below.
- **Kept, per crop (6):** crop, area, area_unit, season, soil_type, irrigation_type; plus acres.
- **Removed (not added):** land_holding_id, crop_detail_id, user_id (ids); land_address, geo_fence_lat, geo_fence_lng, geo_fence_address (street address and GPS, only village/city/state/pincode stay); document_type, document_number, documents (land records and file links); created_at, updated_at.
- **Added after processing:** per parcel `acres` (the area converted from Acre, Hectare, Guntha, Cent, sq m, sq ft; empty when the unit is unknown, such as Bigha, which varies by state) and `lease_days_left`; `land_summary` {parcels, total_acres, total_hectares, parcels_without_area, acres_by_ownership, acres_by_irrigation, acres_by_state, leases_expired, leases_ending_soon (within 90 days, soonest first)}; `crop_summary` {crops_count, crop_names, total_crop_acres, acres_by_crop, acres_by_season, acres_by_irrigation}; `farmer_name`.
- **Result in numbers:** 17 per parcel and 7 per crop, against 24 and 9, plus 2 summaries.
- **Tool note:** none.
- **Notes and open points:** a parcel with no area or an unknown unit is counted in `parcels_without_area` and left out of the acres totals, so the total is a lower bound then (FP2). Crop acres may add up to more than the land because one parcel can carry a crop in each season; the summary says so.

## 6. New tools

None. Land totals and crop groupings are in the existing land tool, so no extra call is needed.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| What details do you have for me? | Tool | get_my_farmer_profile |
| What is my registered address / pincode? | Tool | get_my_farmer_profile |
| Is my KYC verified? Is my account active? | Tool | get_my_farmer_profile |
| Which dealer did I choose? Am I an FPO member? | Tool | get_my_farmer_profile |
| How much land do I have in total? | Compute | get_my_farm_land_and_crops (land_summary.total_acres) |
| How much is owned and how much leased? | Compute | land_summary.acres_by_ownership |
| How many acres are under drip or canal? | Compute | land_summary.acres_by_irrigation |
| Which crops did I register and how many acres of paddy? | Compute | crop_summary.acres_by_crop |
| How much do I grow in Rabi? | Compute | crop_summary.acres_by_season |
| When does my lease end? Has any lease expired? | Compute | parcels' lease_days_left, land_summary.leases_ending_soon |
| What is my phone number, email, PAN or bank detail? | Skipped | not exposed on purpose |
| Change my address or add a parcel | Skipped | write |
| What is my farmer id? | Skipped | ids are not exposed (FP3) |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| FP1 | `GET /users/me/details` returns the whole user row twice (top level and under `user`) with phone and email, bank detail, PAN and Aadhaar, and land and crop columns with ids; `fields` is the only filter and always adds `userId`, `entityId`, `displayUserId`. A farmer-facing response needs a slim shape. | Medium | Open | `fields` is fixed per tool and the answer is rebuilt from a whitelist. |
| FP2 | `area_unit` is free text (Acre, Hectare, Guntha, Bigha...); no conversion is possible for Bigha (differs by state). | Low | Open | Acres are worked out for known units; others are counted as `parcels_without_area`. |
| FP3 | `address` is one free-text column named like a street address, while the screens call it village. | Low | To verify | Returned as `address.village`. |
| FP4 | Land is stored in two places: `land_holdings` (rows) and the legacy `landData` JSON map; farmers onboarded before the rows existed may have only the map. | Medium | To verify | Only `land_holdings` is read. |

## 9. Checklist and result

- [x] Both tools reworked, no phone, email, ids, bank, PAN, Aadhaar, GPS or document links in the answer (asserted in the tests).
- [x] Land totals worked out in acres; leases checked against today (IST).
- [x] Offline check on a fake backend with plain-code expected values: `tests/tools/farmer/test_farmer_profile.py`, 6 tests passed.
- [x] Odd shapes (empty list, text, empty body, wrong types) do not raise.
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
