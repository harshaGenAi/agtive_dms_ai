# Partner geography and territory (PRT013): module file (2026-12-01)

Menu module PRT013 "Geography and Territory". Backend: `admin_service` (`/admin/territory`, `/admin/custom-zone`, `/admin/division`, `/admin/state`, `/admin/district`). Tools: `ai-layer/tools/partner/territory/tools.py`, `geography.py`, helpers `geography_metrics.py`. Tests: `tests/tools/partner/test_partner_geography.py` (22), `tests/tools/partner/test_partner_geography_questions.py` (56 questions, 58 tests), fixture `tests/fixtures/partner/geography.py`. Offline only, no live check.

## 1. Goal and scope

Make every read question a partner can ask about its territories, custom zones, divisions, states and districts answerable from the tools with the figures already worked out, and write down every field left out so it can be added back.

**In scope:** the read routes. **Out of scope:** writes (create, edit, split, delete territory, zone, division), the by-pincode lookup (unscoped, see GE4).

## 2. All backend endpoints, sorted by use

| # | Method | Path (under `/api/v1/admin`) | Status |
|---|---|---|---|
| 1 | GET | `/territory/` | Tool `list_territories`; scanned by new `get_territory_totals` |
| 2 | GET | `/territory/{id}` | Tool `get_territory` |
| 3 | GET | `/territory/overview` | Tool `get_territory_overview` |
| 4 | GET | `/territory/top-performing` | Tool `get_top_territories` (own territories only, see GE1) |
| 5 | GET | `/custom-zone/`, `/custom-zone/{id}` | Tools `list_custom_zones`, `get_custom_zone`; scanned by new `get_geography_totals` |
| 6 | GET | `/division/`, `/division/{id}` | Tools `list_divisions`, `get_division`; scanned by `get_geography_totals` |
| 7 | GET | `/state/` | Tool `list_states` |
| 8 | GET | `/district/` | Tool `list_districts` |
| 9 | GET | `/territory/by-pincode/...` | Skipped (unscoped) |
| 10 | POST, PUT, DELETE | territory, zone, division | Skipped (writes) |

## 3. Tools: before and after

Before: 10 tools (territory: overview, list, top, get; geography: zone list and get, division list and get, states, districts). After: the same 10 reworked plus 2 new (`get_territory_totals`, `get_geography_totals`), **12 in all** (territory.py 5, geography.py 7).

## 4. Tool by tool

How to read: **Total fields** is what the backend sends per row. **Kept** is what the tool returns. **Removed** is the list to check when a field is needed: add it back to the field list in `geography_metrics.py`. **Added** are worked-out fields.

### 4.1 `list_territories` (`GET /admin/territory/`)

**Inputs:** `search`, `level`, `state_id`, `zone_id`, `district_id`, `status`, and now `division_id`, `parent_territory_id`, `skip`, `limit` (default page 25; the backend default is 50 with no maximum).

**Total fields from the backend: 41** per row.

- **Kept (20):** `territory_id`, `territory_code`, `name`, `level`, `parent_territory_id`, `state_id`, `state_name`, `custom_zone_name`, `division_names`, `district_names`, `district_count`, `mandal_count`, `village_count`, `dealers` (name and code only), `status`, `sub_dealer_count`, `retailer_count`, `is_active`, `created_by_name`, `created_at`.
- **Removed (21):** `zone_id`, `custom_zone_id`, `district_id`, `pincode_id`, `division_id`, `created_by`, `is_deleted`, `updated_at`, `zone_name`, `district_name` (legacy single values), `pincode_code`, `division_name`, `division_ids`, `district_ids`, `mandal_ids`, `mandal_names`, `district_mandals`, `selected_village_ids`, `selected_village_names`, `selected_village_count`, `dealer` (first dealer, repeated in `dealers`). Reason: internal ids, legacy columns and large id and name lists that swell every row.
- **Added (4):** `dealer_count`, `network_size` (dealers + sub-dealers + retailers), `is_split_child`, `days_since_created`.

**Result:** 20 kept + 4 added = **24 fields** per row against 41. **Note:** `rows_total`, page of 25.

### 4.2 `get_territory` (`GET /admin/territory/{id}`)

**Total fields: 41.** **Kept (24):** the 20 above plus `zone_name`, `district_name`, `mandal_names`, `selected_village_count`. **Removed (17):** the ids, `is_deleted`, `updated_at`, `division_id(s)`, `division_name`, `district_ids`, `mandal_ids`, `district_mandals`, `selected_village_ids`, `selected_village_names`, `pincode_*`, `dealer`. **Added (4):** the same four. **Result:** 28 fields. `record=True` so the trimmer does not mistake it for a list.

### 4.3 `get_territory_overview` (`GET /admin/territory/overview`)

**Total fields: 4** (`active_territories`, `total_dealers`, `total_partners`, `state_coverage`). **Kept (3 + coverage rows):** `active_territories`, `total_dealers`, `state_coverage` (`state_id`, `state_name`, `dealer_count`, `percentage`). **Removed (1):** `total_partners` (always 1 for a partner, see GE3). **Added (4):** `states_covered`, `states_without_dealers`, `top_state`, `dealers_per_territory`. **Result:** 7 fields.

### 4.4 `get_top_territories` (`GET /admin/territory/top-performing`)

**Total fields per row: 7** (`territory_id`, `territory_name`, `territory_code`, `partners`, `orders`, `sales`, `growth_pct`) plus `last_updated_on`, `period_label`. **Kept:** all 7, `period_label`. **Removed:** `last_updated_on`. **Added (3):** `rank`, `share_of_my_sales_pct`, `avg_order_value`, plus `total_sales`. The tool reads the top 50, keeps only the partner's own territory ids (read from `/admin/territory/`), then applies the limit. If the own ids cannot be read it shows nothing and says why. **Result:** 10 fields per row.

### 4.5 `get_territory_totals` (new; scans `GET /admin/territory/`)

Reads every page (100 per page, cap 2,000 rows; the note says when hit). Inputs `state_id`, `level`, `division_id`. **Gives:** `territories` (count, active, assigned, unassigned, unassigned_pct, split_children), `unassigned_names`, `by_level`, `by_state` and `by_zone` (territories, assigned, dealers, mandals), `network` (dealers, sub_dealers, retailers, dealers_per_territory, most_dealers), `coverage` (districts, mandals, villages, territories_with_no_mandals).

### 4.6 `list_custom_zones` / `get_custom_zone`

**Total fields: 14.** **Kept (10):** `custom_zone_id`, `zone_code`, `name`, `is_active`, `state_names`, `created_by_name`, `district_count`, `mandal_count`, `village_count`, `created_at`. **Removed (4):** `state_ids`, `is_deleted`, `created_by`, `updated_at`. **Added (2):** `state_count`, `days_since_created`. **Result:** 12 fields. Default page 25.

### 4.7 `list_divisions` / `get_division`

**Total fields: 16.** **Kept (11):** `division_id`, `division_code`, `name`, `state_id`, `state_name`, `is_active`, `created_by_name`, `district_count`, `mandal_count`, `village_count`, `created_at`. **Removed (5):** `mandal_ids`, `district_mandals` (a map of districts to mandal ids; only its keys are kept, as `district_names`), `is_deleted`, `created_by`, `updated_at`. **Added (2):** `district_names`, `days_since_created`. **Result:** 13 fields. Input `state_id` added.

### 4.8 `list_states`

**Total fields: 8.** **Kept (3):** `state_id`, `name`, `is_active`. **Removed (5):** `country_id`, `status_id`, `is_deleted`, `created_at`, `updated_at`. **Added: 0.** Default page 100 (master data).

### 4.9 `list_districts`

**Total fields: 9.** **Kept (5):** `district_id`, `name`, `state_id`, `is_active`, `in_use`. **Removed (4):** `status_id`, `is_deleted`, `created_at`, `updated_at`. **Added: 0.** Default page 100.

### 4.10 `get_geography_totals` (new; scans zones and divisions)

**Gives:** `zones` (count, active, states_covered, zones_with_no_states, mandals, villages) and `divisions` (count, active, per_state, divisions_with_no_mandals, mandals). The note has the scan result of each read.

## 5. Totals table

| Tool | Backend fields | Kept | Removed | Added | Result |
|---|---|---|---|---|---|
| `list_territories` | 41 | 20 | 21 | 4 | 24 |
| `get_territory` | 41 | 24 | 17 | 4 | 28 |
| `get_territory_overview` | 4 | 3 | 1 | 4 | 7 |
| `get_top_territories` | 7 (+2) | 7 | 1 | 3 | 10 |
| `list_custom_zones` | 14 | 10 | 4 | 2 | 12 |
| `list_divisions` | 16 | 11 | 5 | 2 | 13 |
| `list_states` | 8 | 3 | 5 | 0 | 3 |
| `list_districts` | 9 | 5 | 4 | 0 | 5 |
| `get_territory_totals` (new) | scan | - | - | - | totals |
| `get_geography_totals` (new) | scan | - | - | - | totals |

## 6. Questions and results

56 questions in `tests/tools/partner/test_partner_geography_questions.py`, checked offline against the fake backend with the true answer worked out in plain Python (a WRONG is a bug and fails the test). Groups: A counts and coverage (16), B finding territories (14), C performance (7), D zones, divisions, states, districts (16), E other (3).

**Result: 53 VALID, 0 PARTIAL, 3 GAP, 0 WRONG.** Gaps: C7 sales for a past quarter (the backend ranks the current period only), E2 pincodes inside a territory (route unscoped), E3 creating a territory (write). Run with `python -m pytest -q tests/tools/partner/test_partner_geography_questions.py`. One check found a real gap on its way (zone totals had no village count); it was added.

## 7. Backend problems and fixes for later

| Id | Problem | Why it matters | Suggested fix |
|---|---|---|---|
| GE1 | **High.** `/territory/top-performing` has no owner filter: it ranks territories of every partner, with their sales | Another partner's sales figures are exposed | Filter by the caller's partner id in the route. The tool works around it by keeping only the partner's own ids |
| GE2 | `/territory/overview` is described in the old tool docstring as platform-wide; the repo code scopes it to the partner | The deployed backend may differ from the repo; verify live | Confirm the deployed version scopes it |
| GE3 | `total_partners` is always 1 for a partner | A useless field | Drop it from the partner response |
| GE4 | `/territory/by-pincode/...` is not scoped to the partner | Not exposed in a tool | Scope it, then add a tool |
| GE5 | `/admin/state`, `/admin/district` and `/admin/zone` need no login | Master data, low risk | Decide if that is intended |
| GE6 | `list_territories` default page is 50 and there is no maximum; one row has 41 fields with long name and id lists | Big answers | Cap the page; offer a slim response |
| GE7 | `district_mandals` and `mandal_names` are large and repeated | Answer size | Return counts in lists, the detail only in the detail route |

## 8. Shared-file needs

None for this module. (`app/core/trimmer.py` and `tools/partner/TOOLS.md` are noted in the settings file and the rows file.)
