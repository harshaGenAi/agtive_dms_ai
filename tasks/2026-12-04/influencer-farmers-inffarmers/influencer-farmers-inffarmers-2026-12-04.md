# Influencer Farmers (IN-F), 2026-12-04

## Goal and scope

The influencer's farmer roster: tools return only name, farmer code, village, state, land, status, source and join date, with worked-out days and totals, and never a phone number. In scope: the two roster reads. Out of scope: onboard and update (writes) and the single-farmer profile route (see below).

## Base endpoint

`{BASE}/influencer/...` (influencer_service/routers/farmer_router.py), header `Authorization: Bearer <user token>`. All routes use `INFLUENCER_ONLY` and the caller's own user_id; the roster is `InfluencerFarmerMap` with member_status `active`.

## Backend endpoints

| Method and path | Use | Status |
|---|---|---|
| GET `/influencer/farmer-management/summary` | hub: total, onboarded this month, last 24 hours | Tool |
| GET `/influencer/farmers` (filter, search, page, pageSize) | the roster | Tool |
| GET `/influencer/farmers/{farmer_id}` | full end-user profile of one roster farmer (KYC documents, bank, identity) | Skipped: another person's sensitive data (IN-F3) |
| POST `/influencer/farmers`, PUT `/influencer/farmers/{id}` | onboard, update | Skipped (writes) |

## Tools before the rework

- `get_influencer_farmer_hub_summary` -> summary route (whole answer, with a `userId` per recent farmer)
- `list_influencer_farmers` -> roster route (whole row, with `mobile` and `phone`; default page 20)

## Tool by tool

### get_influencer_farmer_hub_summary (reworked)
- **Endpoint and inputs**: GET `/influencer/farmer-management/summary`; no inputs.
- **Total fields from the backend**: 3 (+ 4 per recent farmer).
- **Kept (4 + 4 per recent farmer)**: total_farmers, farmers_onboarded_this_month, recent_onboards (farmer_id, name, display_id, onboarded_on).
- **Removed**: nothing but the original key names (renamed to snake case); `recentOnboards` rows had no phone here.
- **Added**: new_in_last_24_hours (count of recent_onboards, at most 10), means (what the window is).
- **Notes**: `recentOnboards` is only the last 24 hours and at most 10 (IN-F2), so "who joined this month" is answered by `get_influencer_farmer_totals`.

### list_influencer_farmers (reworked)
- **Endpoint and inputs**: GET `/influencer/farmers`. Inputs: filter (all, recently_onboarded), search, page, pageSize (25 when left out; backend default 20), and new `village` (reads every page, filters here, total exact).
- **Total fields from the backend**: 12.
- **Kept (10)**: farmerId (as farmer_id; the order tools filter on it), name, displayId (display_id), village, state (split from `location`), landAreaAcres (land_area_acres), status, source, onboardedOn (onboarded_on).
- **Removed (not added)**: phone numbers: mobile, phone (formatted copy); duplicate: onboardedAt; location (state split out of it).
- **Added (3)**: days_since_onboarded, is_new (joined in the last 30 days), state.
- **Result in numbers**: 10 kept (9 from the backend, state derived) + 2 added = 11 fields against 12 (two phone fields removed).
- **Tool note**: `page_totals` (farmers, new_in_last_30_days, acres) for the page only; `rows_total`; with `village`, `scan`.
- **Notes**: `search` also matches phone numbers on the backend (IN-F1); the tool says phone numbers cannot be searched.

### get_influencer_farmer_totals (new)
- **Why**: "how many farmers per village", "who has the most land", "how many joined in the last 30 days", "how many have no land" need every farmer.
- **Endpoint and inputs**: the roster route, every page (up to 20 pages of 100, cap reported). No inputs.
- **Added**: farmers (count, by_status, active, inactive, by_source); onboarding (new_this_month, new_last_7_days, new_last_30_days, by_month for the last 12, latest_onboarded_on); land (total_acres, farmers_with_land, farmers_without_land, average, farmers_by_land_size in four bands, five largest holders by name); villages (count, by_village top 15 with farmers and acres, farmers_without_village); states (by_state top 10).
- **Tool note**: `scan` (farmers_read, farmers_matching, complete, warning).

## New tools

`get_influencer_farmer_totals` (above). Crop totals are not offered: crops live only in the single-farmer profile route, which is not exposed (IN-F3).

## Questions

| Question | Status | Tool |
|---|---|---|
| How many farmers have I onboarded | Tool | get_influencer_farmer_hub_summary |
| Who joined today | Tool | get_influencer_farmer_hub_summary |
| How many joined this month / last 30 days / by month | Compute | get_influencer_farmer_totals |
| Show my farmers / find farmer Ramesh / farmer code FRM0003 | Tool | list_influencer_farmers |
| Farmers in village Khed | Tool | list_influencer_farmers (village) |
| Farmers per village / per state | Compute | get_influencer_farmer_totals |
| How much land do my farmers have in total | Compute | get_influencer_farmer_totals |
| Who has the most land / who has none | Compute | get_influencer_farmer_totals |
| Active against inactive farmers | Compute | get_influencer_farmer_totals |
| How many came by referral against direct onboarding | Compute | get_influencer_farmer_totals (by_source) |
| What does a farmer grow / a farmer's KYC | Gap | profile route not exposed (IN-F3) |
| Orders of a farmer | Combine | farmer_id into list_influencer_placed_orders |
| A farmer's phone number | Skipped | never exposed |

## Backend fixes

| Id | Impact | Status | Problem (file, line) | AI layer today |
|---|---|---|---|---|
| IN-F1 | High | Open | `influencer_farmer_service.py` `_map_farmer_row` (~257-262): every roster row carries the farmer's `mobile` and a formatted `phone`; `search` also matches `User.mobile` (~345) so a phone number can be probed | rows are rebuilt from a whitelist, no phone leaves the tool |
| IN-F2 | Low | Open | `get_influencer_farmer_summary` (~280-320): `recentOnboards` is a 24-hour window capped at 10, easy to read as "latest 10" | the tool names it new_in_last_24_hours |
| IN-F3 | High | Open | `GET /influencer/farmers/{id}` returns the whole end-user detail (`get_end_user_detail`: documents, bank, PAN, Aadhaar, GPS) to the influencer | not exposed |
| IN-F4 | Low | Open | the summary and roster use different windows ("recently onboarded" is 24 hours, the summary's month count is calendar month); `onboardedAt` duplicates `onboardedOn` | none needed |
| IN-F5 | Low | Open | the dashboard's referral counts and this roster are not expected to match (documented in the service) | none |

## Checklist

- [x] 2 tools reworked, 1 new, role gates kept
- [x] every page read in totals and the village filter (cap 20 pages of 100, reported)
- [x] removed fields listed
- [x] tests: `ai-layer/tests/tools/influencer/test_influencer_farmers.py` (10), fixture `influencer_farmers_fixture.py`
- [x] privacy asserted (mobile, formatted phone, email, Aadhaar, PAN under odd key names)
- [ ] `tools/influencer/TOOLS.md` rows: see `tools-md-rows.md`

## Offline question check

Fake roster of 5 farmers (plus 230, 250 and 2,100 farmer sets for paging and the cap): counts, acres by village, bands, new in 7 and 30 days, by month and by source equal the plain-code answers. The cap warning appears at 2,000. No WRONG found.
