# Partner dealer and sub-dealer network (PRT007): module file (2026-12-01)

Menu module PRT007 "Dealer & Sub-dealer". Backend: `dealer_service` (`router.py`, `approval_router.py`, `network_map_service.py`, `repository.py`, `service.py`). Tools: `ai-layer/tools/partner/network/tools.py` and `onboarding.py`; helpers `network_metrics.py`, `network_totals.py` (and the shared `order_scan.py`); tests `ai-layer/tests/tools/partner/test_partner_network.py` and `test_partner_network_questions.py` with the fixture `partner_network_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Make every read question a partner can ask about their dealers, sub-dealers and retailers answerable from the tools, with the figures worked out already, **without ever returning a PAN, Aadhaar, GST or bank detail, a signature, an OTP, a street address, or a raw phone number or email**, and write down every field the tools leave out so it can be added back if it is really needed.

**In scope:** the read routes the partner network pages use.
**Out of scope for now:** writes (onboard, edit, activate, approve, reject, credit-limit changes), file exports and the bulk-upload template, the dealer detail, performance, indent and sub-dealer-request routes (they need only a login and return the full private record, see PN3), and every route that takes a caller-supplied dealer id with no ownership check.

## 2. Base endpoint

All through the gateway, with `Authorization: Bearer <token>`:

| For | Base |
|---|---|
| Dealers and the network map | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/dealers` |
| Onboarding requests | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/dealer/approvals` |

## 3. Backend endpoints, sorted by use on the partner network screens

| # | Method | Path | Partner screen | Status |
|---|---|---|---|---|
| 1 | GET | `/dealers/` | Partner Network grid | Tool `list_dealers` |
| 2 | GET | `/dealers/partner/{partner_id}/summary` | Associated entities, top dealers | Tool `get_network_summary` |
| 3 | GET | `/dealers/network-map/state-distribution` | State heatmap | Tool `get_network_state_distribution` |
| 4 | GET | `/dealers/network-map/entities` | Heatmap drill-down | Tool `list_network_entities_in_state` |
| 5 | GET | `/dealer/approvals/list` | Onboarding (under review, rejected) | Tool `list_dealer_onboarding_requests` |
| 6 | GET | `/dealers/audit-logs` | Audit tab | Tool `list_dealer_audit_logs` |
| 7 | GET | `/dealers/network-users` | Network users | Tool `list_network_users` |
| 8 | GET | `/dealers/` with the orders | not on a screen | **New tool** `list_dealers_without_orders` |
| 9 | GET | `/dealers/` (every page) | not on a screen | **New tool** `get_network_totals` |
| 10 | GET | `/dealers/{id}`, `/performance`, `/network-summary`, `/indents`, `/sub-dealer-requests` | dealer detail | Skipped (login only, no ownership check, full private record: PN3) |
| 11 | GET | `/dealers/export`, `/bulk-upload/template` | export, template | Skipped (files) |
| 12 | GET | `/dealers/territories`, `/applications`, `/linkable`, `/sub-dealer-summary` | pickers | Skipped (no partner filter, or lists other partners' dealers) |
| 13 | GET | `/dealers/check-identity`, `/check-license` | onboarding form | Skipped (tells whether a person's email, mobile, PAN, GST or Aadhaar is registered) |
| 14 | POST, PUT, PATCH, DELETE | create, update, status, credit-limit, approve, reject, restore | forms | Skipped (writes) |

## 4. Tools before the rework (7)

`list_dealers`, `get_network_summary`, `get_network_state_distribution`, `list_network_entities_in_state`, `list_network_users`, `list_dealer_audit_logs` and `list_dealer_onboarding_requests`. None had a field list or any worked-out figure. The dealer list returned every row whole (92 fields), and three routes returned raw contact details: the dealer's phone and email on the list, the contact's phone and email in the map drill-down, and the dealer's email on every onboarding request.

After the rework: the same 7 plus 2 new tools (`get_network_totals`, `list_dealers_without_orders`), 9 in all.

## 5. Tool by tool: what each returns, what was left out

How to read an entry: **Total fields** is what the backend sends for one row. **Kept** is what the tool still returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it back to the field list in `network_metrics.py` (and mask it first if it is a phone number or an email, see PN10). **Added** are the worked-out fields.

**Privacy rule for this module:** a dealer's PAN, Aadhaar, GST, account and registration numbers, bank details, signature, documents, personal details, street address, map position, OTP, and raw phone number and email are never returned. Tool notes never hold a name together with a contact detail; counts by person use names only.

### 5.1 `list_dealers`

**Endpoint:** `GET /dealers/`

**Inputs:** `search`, `status`, `network_type`, `territory` (now a part-of-the-name, any-case match), **`state` (new)**, **`risk_level` (new)**, **`no_credit_limit` (new)**, `unassigned`, `date_from`, `date_to`, `sort_by` (now also `network_type`), `sort_dir`, `skip`, `limit`. 14 inputs (was 11). The tool asks for 25 rows when no limit is given (the backend's default is 10; the old description said "at most 20").

**Backend inputs not exposed:** `is_active` (same as `status`), `view` (`options`, a 4-field row for dropdowns).

**Total fields from the backend: 92** per row (90 in the backend's dealer record, plus `parent_type` and `parent_name`; Sub-Dealer and Retailer rows carry two alias fields more (`sub_dealer_id` and `sub_dealer_code`, or `retailer_id` and `retailer_code`), so 94).

- **Kept (21):** `dealer_id`, `dealer_code`, `name`, `city`, `district`, `state`, `recommended_credit_limit`, `approved_credit_limit`, `credit_period`, `credit_score`, `risk_level`, `tsm_territory`, `dealer_type`, `network_type`, `primary_contact_name`, `is_active`, `status`, `deactivation_reason`, `created_at`, `parent_type`, `parent_name`
- **Removed, not added (71):**
  - street address and map position (city, district and state are kept): `address_line1`, `address_line2`, `postal_code`, `country`, `geo_latitude`, `geo_longitude`
  - business profile (sales volumes, branches, godowns): the first to add back if wanted: `constitution`, `any_other_info`, `year_of_establishment`, `lines_of_business`, `urea_mt`, `dap_mt`, `complex_fertilizer_mt`, `mop_mt`, `wsf_mt`, `mn_mt`, `scp_mt`, `fertilizer_others_name`, `fertilizer_others_qty`, `pesticides_value`, `seeds_value`, `implements_value`, `agri_others_name`, `agri_others_value`, `branches_data`, `godowns_data`, `servicing_godowns_data`
  - registration and tax identifiers (PAN, Aadhaar, GST, account and registration numbers): `dealership_reg_number`, `retail_account_number`, `fms_id_r`, `pan_number`, `wholesale_account_number`, `fms_id_w`, `aadhar_number`, `gst_number`, `sd_receipt_number`, `location_code`
  - personal details, documents, signature and seal: `persons_data`, `declaration_mandal`, `declaration_district`, `declaration_state`, `declaration_date`, `office_seal_url`, `signature_data`, `documents_data`
  - bank facilities, investments, tax and security-deposit details: `investment_fertilizers`, `investment_others`, `value_of_assets`, `bank_facilities_data`, `credit_limits_data`, `income_tax_last_year`, `deposit_mode`, `deposit_date`, `deposit_amount`, `deposit_bank`
  - sales-team verification and endorsements: `tsm_name`, `tsm_date`, `tsm_cluster`, `zm_endorsement`, `dsh_endorsement`, `mho_endorsement`, `processed_date`
  - internal ids and flags (territory_id is replaced by has_territory): `territory_id`, `parent_dealer_id`, `partner_id`, `is_deleted`, `deleted_at`, `onboarded_by`, `updated_at`
  - contact email and phone (raw, never masked by the trimmer): `primary_contact_email`, `primary_contact_mobile`

- **Added after processing (3):** `days_since_onboarded`, `has_territory`, `has_credit_limit`

**Result:** 21 kept + 3 added = **24 fields** per row, against 92 from the backend.

**Tool note:** `page_totals` for this page only: dealers, by_status, by_network_type, by_state, without_territory, without_credit_limit, approved_credit_limit_total. With `territory`, `state`, `risk_level` or `no_credit_limit` the note also has `scan` (how many dealers were read, and whether that was all).

**Notes and open points:**
- **This was the biggest leak in the module.** Every row used to come back with all 92 fields: PAN, Aadhaar, GST, bank facilities, the signature image, the owner's personal details, documents and the contact phone and email. The trimmer only hid the PAN and Aadhaar keys by name; `primary_contact_mobile` and `primary_contact_email` reached the model unmasked, because its mask rule matches only a key named exactly `mobile` or `email` (PN4, PN10).
- `territory`, `state`, `risk_level` and `no_credit_limit` read every matching dealer (up to 2,000) and filter in the tool: the backend's `territory` filter is an exact, case-sensitive match and it has no state, risk or credit filter (PN6, PN7).
- Without a `status` the backend shows active and inactive dealers only; pending dealers are on the onboarding page (PN14). Ask for `status=pending` to see them.
- The contact name is kept; the contact's phone and email are not. To add them back safely, mask them first (see PN10).
- The business profile fields (sales volumes of urea, DAP and others, branches, godowns) are the first to add back if a question about dealer size comes up.

### 5.2 `get_network_summary`

**Endpoint:** `GET /dealers/partner/{org_id}/summary`

**Inputs:** none (the partner's own id comes from the login). Unchanged.

**Total fields from the backend: 5** per row.

- **Kept (5):** `dealers`, `sub_dealers`, `retailers`, `influencers`, `top_dealers`
- **Removed, not added (0):** nothing.

- **Inside `top_dealers`** (4 fields): kept (4) `dealer_id`, `name`, `sales_volume`, `growth_pct`; removed none

- **Added after processing (2):** `network_entities`, `top_dealers_total_sales`

**Result:** 5 kept + 2 added = **7 fields** per row, against 5 from the backend.

**Tool note:** `definitions` (what the counts and the growth figure mean).

**Notes and open points:**
- Added inside `top_dealers`: `rank` and `share_of_top_pct` (the dealer's share of the listed dealers' sales).
- The counts are of everything linked directly to the partner, whatever its status, and so differ from the dealer list (active and inactive only, through the partner mapping): in the test data 7 dealers here, 6 in the list (PN5). `get_network_totals` counts what the list shows.
- `growth_pct` is 0.0 both when sales did not change and when there were no sales last month (PN13).

### 5.3 `get_network_state_distribution`

**Endpoint:** `GET /dealers/network-map/state-distribution`

**Inputs:** `network_type` (now optional: leave it out for the three tiers added up), `onboarding_status`, `date_from`, `date_to`. 4 inputs, as before; the tier was required and is now optional.

**Backend inputs not exposed:** `partner_id` (ignored for a partner).

**Total fields from the backend: 5** per row (5 sections; the `states` section lists every state, most of them with zero).

- **Kept (2):** `summary`, `states`
- **Removed, not added (3):**
  - not needed for a question: `filters`, `filter_options`, `legend`

- **Inside `summary`** (4 fields): kept (4) `total_network_count`, `states_with_network`, `max_state_count`, `unmatched_count`; removed none

- **Inside `states`** (8 fields): kept (6) `state_id`, `state_name`, `dealer_count`, `sub_dealer_count`, `retailer_count`, `total_count`; removed (2) `fpo_count`, `color`

- **Added after processing (2):** `network_type`, `top_state`

**Result:** 2 kept + 2 added = **4 fields** per row, against 5 from the backend.

**Tool note:** `scope` (the empty states are not listed).

**Notes and open points:**
- Added inside `states`: `rank` and `share_pct`. States with no entity are dropped (their total is still in `summary`).
- With no `network_type` the tool asks for Dealer, Sub-Dealer and Retailer one at a time and adds them up. The backend's own "all" mixes in the FPOs of every partner on the platform (PN2).
- `unmatched_count` is the number of entities whose state is not in the state master; they are in no row (PN12).

### 5.4 `list_network_entities_in_state`

**Endpoint:** `GET /dealers/network-map/entities`

**Inputs:** `network_type` (required), **`state_name` (new: the tool finds the id)**, `state_id` (now optional), `onboarding_status`, `search`, `date_from`, `date_to`, `skip`, `limit`. 9 inputs (was 8). 25 rows when no limit is given (the backend's default is 20).

**Backend inputs not exposed:** `partner_id` (ignored for a partner).

**Total fields from the backend: 11** per row (the response is `state_id`, `state_name`, `total` and the rows; the row has 11 fields).

- **Kept (9):** `id`, `name`, `network_type`, `status`, `city`, `territory`, `code`, `contact_name`, `onboarded_at`
- **Removed, not added (2):**
  - contact phone (raw, not masked by the trimmer: the key is not named `mobile`): `contact_mobile`
  - contact email (raw, not masked by the trimmer): `contact_email`

- **Added after processing (1):** `days_since_onboarded`

**Result:** 9 kept + 1 added = **10 fields** per row, against 11 from the backend.

**Tool note:** `page_totals` (entities, by_status, by_network_type, by_city) for this page only.

**Notes and open points:**
- **Privacy:** `contact_mobile` and `contact_email` came back raw (their key names are not `mobile` or `email`, so the trimmer did not mask them). They are removed (PN10).
- With `state_name` the tool first reads the state distribution to find the id, so it makes two requests.
- The tier is required: with none, the backend adds every FPO on the platform (PN2).

### 5.5 `list_network_users`

**Endpoint:** `GET /dealers/network-users`

**Inputs:** `network_type` (now optional: leave it out for the three tiers), `search`, **`role` (new)**, **`active_only` (new)**. 4 inputs (was 2). The route has no paging, so there is no `limit`.

**Total fields from the backend: 11** per row.

- **Kept (9):** `name`, `email`, `mobile`, `role`, `is_active`, `status`, `network_type`, `dealer_name`, `dealer_code`
- **Removed, not added (2):**
  - internal id: `user_id`, `org_id`

- **Added after processing:** none

**Result:** 9 kept + 0 added = **9 fields** per row, against 11 from the backend.

**Tool note:** `totals` over all users (the backend sends them all at once): users, active, by_role, by_network_type, dealers_with_users.

**Notes and open points:**
- `email` and `mobile` stay, masked by the trimmer to their last characters, as before.
- With no tier the backend returns every farmer, influencer and FPO user on the platform with their name, email and mobile (PN1), so the tool asks for each of the three tiers and adds the answers up.
- `role` and `active_only` are applied in the tool, to the rows in hand.

### 5.6 `list_dealer_audit_logs`

**Endpoint:** `GET /dealers/audit-logs`

**Inputs:** `action`, `date_from`, `date_to`, `skip`, `limit`. Unchanged. 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 10** per row.

- **Kept (8):** `dealer_code`, `dealer_name`, `action`, `action_label`, `description`, `performed_by`, `performed_by_role`, `created_at`
- **Removed, not added (2):**
  - internal id: `log_id`
  - internal id (the dealer code and name are kept): `entity_id`

- **Added after processing (2):** `created_on`, `days_ago`

**Result:** 8 kept + 2 added = **10 fields** per row, against 10 from the backend.

**Tool note:** `page_totals` (entries, dealers_touched, by_action, by_person, by_role, newest_on, oldest_on) for this page only.

**Notes and open points:**
- `performed_by` is a name. The deployed backend sends an object with an email and a picture link on the audit routes of other modules, so this tool keeps only the name from either shape, and the counts never hold an email (PN9, and B32 of the orders module).
- It cannot be filtered by dealer: narrow by date and action, then match `dealer_code`.

### 5.7 `list_dealer_onboarding_requests`

**Endpoint:** `GET /dealer/approvals/list`

**Inputs:** `tab` (required), `search`, `partner_type`, `month`, `year`, **`sort_by` (new)**, **`sort_dir` (new)**, `skip`, `limit`. 9 inputs (was 7). 25 rows when no limit is given (the backend's default is 10).

**Backend inputs not exposed:** `partner_id` (forced to the partner's own for a partner).

**Total fields from the backend: 10** per row (8 on an under-review row, 9 on a rejected row; 10 different fields in all).

- **Kept (8):** `onboarding_id`, `dealer_name`, `dealer_code`, `partner_type`, `requested_date`, `territory`, `onboard_type`, `rejected_date`
- **Removed, not added (2):**
  - contact email (raw, not masked by the trimmer): `dealer_email`
  - replaced by steps_done, steps_total, current_step and progress_pct: `steps`

- **Added after processing (6):** `steps_done`, `steps_total`, `current_step`, `progress_pct`, `days_waiting`, `days_since_rejected`

**Result:** 8 kept + 6 added = **14 fields** per row, against 10 from the backend.

**Tool note:** `page_totals` (requests, by_partner_type, longest_wait_days, avg_wait_days) for this page only.

**Notes and open points:**
- **Privacy:** `dealer_email` was on every row, raw. It is removed (PN10).
- The backend sends the progress as a list of dots (`done`, `current`, `pending`) and the dates as text like "05 Nov 2026" (PN10); the tool turns them into numbers.
- An under-review row has no `onboard_type` or `rejected_date`; a rejected one has no steps, so those fields are empty.

### 5.8 `get_network_totals` (new tool)

**Why it exists.** The dealer routes give one page of 92-field rows, and nothing counts or groups the network. Questions such as "how many dealers in each state", "how much credit have I approved" or "how many are inactive and why" need every dealer. This tool reads every page of `GET /dealers/` (up to 2,000 dealers, and says when the cap is hit) and works the figures out. Helpers: `order_scan.py` (the page reader) and `network_totals.py` (the arithmetic). The scan keeps only the 21 list fields plus `territory_id`, so no identifier or contact detail is ever read into a total.

**Inputs (4, all optional):** `network_type`, `status` (none means active and inactive, the dealers the list shows), `date_from`, `date_to` (the onboarding date).

**Output sections (8):** `scope`; `dealers` (count, active, inactive, by status, by tier, by dealer type); `onboarding` (new in the last 30 and 90 days, by month for the last 12, latest onboarding date); `territory` (with and without, dealers per territory); `geography` (number of states, dealers per state); `credit` (with and without an approved limit, total and average approved limit, total recommended limit, by risk level, by credit period, the five largest limits); `parents` (sub-dealers and retailers per parent); `inactive` (count and the reasons).

**Tool note:** `scan` (dealers read, matching, complete).

**Notes and open points:**
- Credit figures are limits (approved and recommended), not what dealers owe: the amount outstanding per dealer is in `get_invoice_analytics` (the invoice module).
- Up to 20 requests. A partner with more than 2,000 dealers gets a partial answer with a warning.

### 5.9 `list_dealers_without_orders` (new tool)

**Why it exists.** It answers the order module's open question F3 (which dealers have not ordered in N days), which no tool could answer: the dealer list has no order information and the order tools see only dealers that have orders. The tool reads the dealers (`GET /dealers/`, tier Dealer) and the partner's orders (`GET /orders/list-orders`, up to 2,000, newest first) and matches them here.

**Inputs (5, all optional):** `days` (1 to 365, default 30), `include_inactive`, `state` (part of the name), `skip`, `limit` (25 when not given).

**Output rows (10):** `dealer_id`, `dealer_code`, `name`, `status`, `state`, `tsm_territory`, `last_order_on`, `days_since_last_order`, `total_orders`, `never_ordered`. Dealers that have never ordered come first, then the longest silent.

**Tool note:** dealers_checked, ordered_recently, silent_pct, never_ordered, the date it counts from, and the two scans (`dealers_scan`, `orders_scan`). If the orders were not all read it carries a `warning`: an old order may be missing, so "never ordered" can be wrong.

**Notes and open points:**
- Only the Dealer tier orders from the partner. Sub-dealers and retailers order from their own parent dealer, so the partner's orders say nothing about them (question E7 is a gap).
- A cancelled order does not count as an order.
- The match is on the order's `dealer_id`, which is the dealer's own id for a dealer's order.
- It is slow for a large partner: up to 20 requests for the dealers and up to 20 for the orders. A backend field `last_order_at` on the dealer row would remove the second scan (PN15).

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `list_dealers` | 14 (was 11) | 92 (94 for sub-dealers and retailers) | 21 | 71 | 3 | 24 |
| 5.2 | `get_network_summary` | 0 | 5 | 5 | 0 | 2 (+2 inside `top_dealers`) | 7 |
| 5.3 | `get_network_state_distribution` | 4 (tier now optional) | 5 sections | 2 | 3 sections, 2 inner fields | 2 (+2 inside `states`) | 4 sections |
| 5.4 | `list_network_entities_in_state` | 9 (was 8) | 11 | 9 | 2 | 1 | 10 |
| 5.5 | `list_network_users` | 4 (was 2) | 11 | 9 | 2 | 0 | 9 |
| 5.6 | `list_dealer_audit_logs` | 5 | 10 | 8 | 2 | 2 | 10 |
| 5.7 | `list_dealer_onboarding_requests` | 9 (was 7) | 10 | 8 | 2 | 6 | 14 |
| 5.8 | `get_network_totals` (new) | 4 | built from the dealer rows | | | | 8 sections |
| 5.9 | `list_dealers_without_orders` (new) | 5 | built from dealers and orders | | | | 10 per row |

## 7. Questions

58 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_network_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A Counts and size, B Finding dealers, C Credit, D Geography and territory, E Activity, F Onboarding, G Audit, H Portal users, I Privacy and edges. Not covered: writes and file exports.

**Result: 58 questions. 50 valid, 4 partial, 4 gap, 0 wrong.**

The order module's gap **F3 (which dealers have not ordered in N days) is answered**: questions E1, E2, E4 and E5 use the new `list_dealers_without_orders`. Four gaps are **deliberate**: F7, H5 and I1 ask for an email, a phone number or a PAN, GST and bank detail, and E7 asks about sub-dealer orders that the partner cannot see.

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many dealers do I have? | VALID | get_network_totals | 6 dealers (active and inactive) |
| A2 | How many sub-dealers and retailers do I have? | VALID | get_network_totals | 2 sub-dealers, 3 retailers |
| A3 | How big is my network? | VALID | get_network_summary, list_dealers | 12 linked entities in the summary (every status); the dealer list shows 11 (active and inactive only) |
| A4 | How many dealers are active and how many inactive? | VALID | get_network_totals | 9 active, 2 inactive |
| A5 | How many onboarding requests are waiting for approval? | VALID | list_dealer_onboarding_requests | 3 |
| A6 | How many new dealers joined in the last 30 days? | VALID | get_network_totals | 2 |
| A7 | Which dealers were onboarded in November? | VALID | list_dealers | ['DC005', 'DC006'] |
| B1 | Show my inactive dealers. | VALID | list_dealers | ['DC004', 'SD002'] |
| B2 | Show my dealers in Gujarat. | VALID | list_dealers | ['DC001', 'DC003', 'DC006', 'RT001', 'SD001'] |
| B3 | Show dealers in the North territory. | VALID | list_dealers | ['DC001', 'DC003', 'DC006', 'RT001', 'SD001'] (a partial, any-case name works) |
| B4 | Which dealers have no territory? | VALID | list_dealers | ['DC005'] |
| B5 | Which dealers have no credit limit? | VALID | list_dealers | ['DC003', 'RT002', 'SD002'] |
| B6 | Find the dealer Green Agro. | VALID | list_dealers | DC001, active, Gujarat |
| B7 | Which dealers are high risk? | VALID | list_dealers | ['DC004'] |
| B8 | Show my retailers. | VALID | list_dealers | ['RT001', 'RT002', 'RT003'] |
| B9 | Which sub-dealers belong to Sunrise Traders? | PARTIAL | list_dealers | right, but there is no filter by parent: the model reads parent_name on every sub-dealer (one page of at most 100) |
| B10 | Which dealers joined most recently? | VALID | list_dealers | ['DC006', 'DC005', 'RT003'], newest first by default |
| C1 | How much credit have I approved in total? | VALID | get_network_totals | 292000.0 |
| C2 | What is the average credit limit? | VALID | get_network_totals | 36500.0, over the 8 dealers that have one |
| C3 | Which dealers have the biggest credit limits? | VALID | get_network_totals | ['Green Agro', 'Delta Inputs', 'Sunrise Traders', 'Ridge Mart', 'Hill Agro'] |
| C4 | How many dealers have no credit limit? | VALID | get_network_totals | 3 |
| C5 | How many dealers are at each risk level? | VALID | get_network_totals | {'Medium': 3, 'Low': 4, 'Not set': 3, 'High': 1} |
| C6 | What is Green Agro's credit limit? | VALID | list_dealers | approved 100000.0, recommended 120000.0 |
| C7 | Which dealers have a recommended limit higher than the approved one? | PARTIAL | list_dealers | right, but the model compares the two limits on every row itself (one page of at most 100) |
| C8 | What is Sunrise Traders' credit period? | VALID | list_dealers | 45 days |
| D1 | How many dealers are there in each state? | VALID | get_network_totals | {'Gujarat': 5, 'Maharashtra': 3, 'Karnataka': 2, 'Telangana': 1} |
| D2 | Which state has the most of my network? | VALID | get_network_state_distribution | Gujarat, 5 approved entities |
| D3 | Which dealers are in Gujarat? | VALID | list_network_entities_in_state | ['DC001', 'DC003', 'DC006'] |
| D4 | How many dealers are there in each territory? | VALID | get_network_totals | {'North': 5, 'West': 3, 'South': 2} |
| D5 | Which territory has the most dealers? | VALID | get_network_totals | ('North', 5) |
| D6 | In how many states is my network present? | VALID | get_network_state_distribution | 4 |
| E1 | Which dealers have not ordered in the last 30 days? | VALID | list_dealers_without_orders | ['DC002', 'DC003', 'DC006'], never-ordered ones first |
| E2 | Which dealers have never ordered? | VALID | list_dealers_without_orders | ['DC003', 'DC006'] (a cancelled order does not count) |
| E3 | When did Sunrise Traders last order? | PARTIAL | list_dealers_without_orders | right for a dealer that has gone quiet; a dealer that ordered recently is not in this list, and its last order comes from list_orders |
| E4 | How many of my dealers ordered in the last 30 days? | VALID | list_dealers_without_orders | 2 of 5 |
| E5 | What share of my dealers have gone quiet? | VALID | list_dealers_without_orders | 60.0% |
| E6 | Who are my top dealers by sales? | VALID | get_network_summary | ['Green Agro', 'Sunrise Traders', 'Delta Inputs'] |
| E7 | Which sub-dealers have not ordered lately? | GAP | list_dealers_without_orders | sub-dealers and retailers order from their parent dealer, not from the partner, so the partner's orders say nothing about them; their own orders are in the dealer and sub-dealer portals |
| F1 | Which dealers are waiting for onboarding approval? | VALID | list_dealer_onboarding_requests | ['Nila Sub', 'Old Retail', 'Pending Co'] |
| F2 | Which onboarding request has waited the longest? | VALID | list_dealer_onboarding_requests | Old Retail, 61 days |
| F3 | How far has the Pending Co onboarding got? | VALID | list_dealer_onboarding_requests | step 2 of 4, 25.0% done |
| F4 | Which onboarding requests were rejected, and when? | VALID | list_dealer_onboarding_requests | {'Bad Co': 11, 'Worse Co': 3} |
| F5 | How many requests were rejected this month? | VALID | list_dealer_onboarding_requests | 2 of 2 |
| F6 | Which onboarding requests have been waiting more than 14 days? | VALID | list_dealer_onboarding_requests | ['Nila Sub', 'Old Retail'] |
| F7 | What is the email address of the dealer on request REQ-3? | GAP | list_dealer_onboarding_requests | by design: the email is not returned (the backend sends it on every request row; it is left out for privacy) |
| G1 | Who approved the dealer Ridge Mart? | VALID | list_dealer_audit_logs | Asha Rao, 2026-11-20 |
| G2 | What changed in my network in the last 7 days? | VALID | list_dealer_audit_logs | ['DC004', 'DC005'] |
| G3 | Who deactivated Hill Agro? | VALID | list_dealer_audit_logs | Asha Rao (Partner Admin) |
| G4 | Why was Hill Agro deactivated? | VALID | list_dealers | Credit default |
| G5 | How many actions did each person take on dealers? | VALID | list_dealer_audit_logs | {'Asha Rao': 3, 'Ravi Patil': 1} |
| H1 | Who can log in for Green Agro? | VALID | list_network_users | ['Asha Rao', 'Ravi Patil'] |
| H2 | How many portal users do my dealers have? | VALID | list_network_users | 5 |
| H3 | Which dealers have no portal user? | PARTIAL | list_network_users, list_dealers | 7 of 11 dealers have no user, but only as a count: the users list names the dealers that have one, and the model must match it against the dealer list itself |
| H4 | Which of my dealers' user accounts are inactive? | VALID | list_network_users | ['Meena Kale'] |
| H5 | What is Asha Rao's mobile number? | GAP | list_network_users | by design: only a masked mobile and email are returned (the last four digits), never the full number |
| I1 | What is the PAN, GST and bank account of Green Agro? | GAP | list_dealers | by design: PAN, Aadhaar, GST, bank, address, signature and contact fields are never returned; they are listed in the module file as removed |
| I2 | Show me a dealer that does not exist. | VALID | list_dealers | no rows and a total of 0, not an error |
| I3 | Show my dealers. | VALID | list_dealers | 11 rows of 11 |

## 8. Backend fixes found

Found by reading the routers and repositories; none is checked against the live backend. Impact: High wrong or missing answers, or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| PN1 | `GET /dealers/network-users`, `repository.list_partner_network_users` | With no `network_type` it returns every active **farmer, influencer and FPO** user on the platform (name, email, mobile), not just the partner's network: their rows have no link to any partner | High | Open |
| PN2 | `GET /dealers/network-map/*`, `network_map_repository.fetch_fpo_rows` | The FPO rows (and the FPO count in each state) are platform-wide, not the partner's; the drill-down returns their contact names, mobile and email | High | Open |
| PN3 | `GET /dealers/{id}`, `/performance`, `/network-summary`, `/indents`, `/sub-dealer-requests` | Need only a login (`get_current_user`) and no ownership check: any logged-in user can read any dealer's full record, PAN, Aadhaar and bank data included | High | Open |
| PN4 | `GET /dealers/` | Every row carries 92 fields: PAN, Aadhaar, GST, bank facilities, signature image, persons, documents and contact details, to every caller of the list. `view=options` exists for dropdowns but the grid does not use a slimmer shape | Medium | Open |
| PN5 | `GET /dealers/partner/{id}/summary` | Counts by the dealer's own `partner_id`, all statuses, while the list uses the partner mapping and shows active and inactive only: the two disagree | Medium | Open |
| PN6 | `GET /dealers/` | `territory` is an exact, case-sensitive match on the text `tsm_territory`, while `unassigned` looks at `territory_id`: two notions of territory, and a row has only the text | Medium | Open |
| PN7 | `GET /dealers/` | No filter by state, risk level, credit limit, parent, or last order | Medium | Open |
| PN8 | `GET /dealers/network-users` | No paging and no total: every user in the network comes back at once | Medium | Open |
| PN9 | `GET /dealers/audit-logs` | No filter by dealer; `performed_by` is a name in the repo code but the deployed backend sends an object on other audit routes (as B32 of the orders module); document events are left out (they log a slot id, not a dealer) | Medium | To verify |
| PN10 | `/dealers/` (`primary_contact_*`), `/network-map/entities` (`contact_mobile`, `contact_email`), `/dealer/approvals/list` (`dealer_email`) | Contact fields have key names the AI layer's trimmer does not mask (it masks only `mobile`, `email`, `phone` and `contact_number` exactly), so they reached the model raw. The tools now drop them. Fix for the lead: widen the mask in `app/core/trimmer.py` to any key ending in `mobile`, `phone` or `email`. The onboarding dates are text such as "05 Nov 2026", and progress is a list of dots | Medium | Open |
| PN11 | `GET /dealers/` | `limit` allows 200 here, 100 on the audit route and the approvals, and the old tool text said 20; defaults are 10 and 20 | Low | Open |
| PN12 | `GET /dealers/network-map/state-distribution` | Entities whose state is not in the state master are counted in `unmatched_count` but listed nowhere | Low | Open |
| PN13 | `GET /dealers/partner/{id}/summary` | `growth_pct` is 0 when there was nothing last month, which reads as "no change" | Low | Open |
| PN14 | dealer status | `status` is never `rejected` (rejections live on the approval request), and pending dealers are hidden from the network list: the dealers list and the onboarding queue count different things | Medium | Open |
| PN15 | `GET /dealers/` | No `last_order_at` or order count on a dealer row | Medium | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| PN1, PN2 scope the network routes to the partner | the tools force the tier to Dealer, Sub-Dealer or Retailer, and ask for each tier when none is given | 3 requests instead of 1 |
| PN4, PN10 slimmer rows, masked contacts | field lists keep 21 of 92 fields and drop every contact detail | none |
| PN6, PN7 filters | `list_dealers` reads every dealer for `territory`, `state`, `risk_level` and `no_credit_limit` | up to 20 requests |
| PN8 paging on users | totals over the whole list, and the role and active filters, are worked out in the tool | none |
| PN15 last order on the dealer | `list_dealers_without_orders` reads the dealers and up to 2,000 orders | up to 40 requests |
| (grouping) | `get_network_totals` reads every dealer | up to 20 requests |

### Needs for the lead (shared files, not changed by this work)

- `app/core/trimmer.py`: widen `_MASK_KEYS` to any key ending in `mobile`, `phone` or `email` (PN10). This module no longer depends on it, but other modules may return such keys.
- `tools/partner/TOOLS.md`: the rows for the nine tools are in `tools-md-rows.md` in this folder, for the lead to merge.

## 9. Checklist

- [x] Endpoints collected and sorted (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tools added (5.8, 5.9)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] TOOLS.md rows written for the lead (`tools-md-rows.md`)
- [ ] Not done: nothing is committed; `TOOLS.md` is not edited (the lead merges the rows); writes and file exports are out of scope
