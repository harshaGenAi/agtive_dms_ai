# Partner campaigns and commissions (PRT019): module file (2026-12-01)

Menu module PRT019 "Campaigns". Backend: `campaign_service` (campaign router, wallet router, tier router). Tools: `ai-layer/tools/partner/campaigns/tools.py`; helpers `campaign_metrics.py`, `campaign_totals.py`; tests `ai-layer/tests/tools/partner/test_partner_campaigns.py`, `test_partner_campaign_questions.py`; fake backend `partner_campaigns_fixture.py`.

## 1. Goal and scope

Make every read question a partner can ask about campaigns, influencer sales, commission, payouts and the wallet ledger answerable from the tools, with the figures already worked out, and write down every field the tools leave out so it can be added back if it is really needed.

**In scope:** the read routes of the campaign service that a partner can use.
**Out of scope for now:** writes (create, update, publish, approve, settle, tier create/update/assign), file exports (analytics export), the QR code (binary), the influencer-side routes (`/campaigns/my/*`, `/wallet/my-*`), the Super Admin routes (`/campaigns/admin/*`, `/wallet/admin/*`) and the public referral lookup.

## 2. Base endpoint

All through the gateway, with `Authorization: Bearer <token>`:

| For | Base |
|---|---|
| Campaigns, their analytics, orders and influencers | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/campaigns` |
| Commission entries, payout requests, the wallet ledger | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/wallet` |
| Commission tiers | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/partner` |

## 3. All backend endpoints, sorted by use

No partner campaigns screen was read for this module, so the order is the order a partner works through it: the headline, the campaign list, one campaign and its results, orders and commission, influencers and tiers, payouts, the ledger.

| # | Method | Path | What it is | Status |
|---|---|---|---|---|
| 1 | GET | `/campaigns/summary` | Four headline numbers | Tool `get_campaign_summary` |
| 2 | GET | `/campaigns/` | Campaign list | Tool `list_campaigns` |
| 3 | GET | `/campaigns/{id}` | One campaign with products | Tool `get_campaign` |
| 4 | GET | `/campaigns/{id}/analytics/performance` | Per-influencer results | Tool `get_campaign_performance` |
| 5 | GET | `/campaigns/{id}/analytics/performance-trends` | Day by day | Tool `get_campaign_trends` |
| 6 | GET | `/campaigns/analytics` | Analytics across campaigns | Tool `get_campaign_analytics` |
| 7 | GET | `/campaigns/{id}/products` | Products of a campaign | Tool `list_campaign_products` |
| 8 | GET | `/campaigns/types`, `/campaigns/statuses` | Pick lists | Tools `list_campaign_types`, `list_campaign_statuses` |
| 9 | GET | `/campaigns/orders`, `/campaigns/orders/summary` | Orders placed through campaigns, commission totals | Tools `list_campaign_orders`, `get_campaign_commission_summary` |
| 10 | GET | `/campaigns/influencers` | Influencers on the partner's campaigns | Tool `list_campaign_influencers` |
| 11 | GET | `/partner/commission-tiers`, `/partner/influencers/{id}/tier` | Tiers, an influencer's tier | Tools `list_commission_tiers`, `get_influencer_commission_tier` |
| 12 | GET | `/wallet/commission-attributions`, `/wallet/commission-attributions/{id}` | Commission entries | Tools `list_commission_attributions`, `get_commission_attribution` |
| 13 | GET | `/wallet/payout-requests/summary`, `/wallet/payout-requests` | Payout requests | Tools `get_payout_request_summary`, `list_payout_requests` |
| 14 | GET | `/wallet/transactions` | Wallet ledger | Tool `list_wallet_transactions` |
| 15 | GET | `/wallet/payout-requests/{id}` | One payout request | Skipped: sends the influencer's bank account number, IFSC and email (CP1); everything else it holds is in the list |
| 16 | GET | `/campaigns/my/*`, `/wallet/my-*` | Influencer's own screens | Skipped (influencer flow) |
| 17 | GET | `/campaigns/admin/*`, `/wallet/admin/*` | Super Admin | Skipped (not partner) |
| 18 | GET | public referral lookup, QR code, analytics export | | Skipped (public, binary, file) |
| 19 | POST, PUT | create, update, publish campaign; approve, reject, settle payout; tier create, update, assign | Writes | Skipped (writes) |

## 4. Tools before the rework (19)

`get_campaign_summary`, `list_campaigns`, `get_campaign`, `get_campaign_performance`, `get_campaign_trends`, `get_campaign_analytics`, `list_campaign_orders`, `get_campaign_commission_summary`, `list_campaign_influencers`, `list_commission_tiers`, `list_commission_attributions`, `get_payout_request_summary`, `list_payout_requests`, `list_campaign_types`, `list_campaign_statuses`, `list_campaign_products`, `get_commission_attribution`, `list_wallet_transactions`, `get_influencer_commission_tier`. None had a field list or any worked-out figure; the influencer rows carried an email and a mobile number, the payout rows a bank account link, and four routes (orders, commission entries, payout requests, ledger) return every row at once, so the old tools showed 100 rows of a longer list with no total.

After the rework: the same 19 plus 3 new tools (`get_campaign_scorecard`, `get_commission_totals`, `get_payout_totals`), 22 in all.

## 5. Tool by tool: what each returns, what was left out

How to read an entry: **Total fields** is what the backend sends for one row. **Kept** is what the tool still returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it back to the field list in `campaign_metrics.py`. **Added** are the worked-out fields.

Shared definitions: a commission is *pending* (CS001), *approved* (CS002, credited to the influencer's wallet, not necessarily paid out) or *rejected* (CS003). A payout request is *open* while PENDING or APPROVED; *settled* means the money was sent. A campaign is *live* when its status is Active and today is inside its dates (the backend's `is_live`). *Today* is the India date.

### 5.1 `get_campaign_summary`

**Endpoint:** `GET /campaigns/summary (+ GET /campaigns/ and GET /campaigns/orders/summary for the split)`

**Inputs:** none. Unchanged.

**Total fields from the backend: 4** (one record).

- **Kept (4):** `total_campaigns`, `total_active_campaigns`, `total_commission`, `pending_commission`
- **Removed (not added): 0.** Nothing.

- **Added after processing (9):** `by_status`, `open_campaigns`, `ending_within_7_days`, `without_products`, `live_targeted_revenue`, `approved_commission`, `rejected_commission`, `pending_pct`, `approved_pct`

**Result:** 4 kept + 9 added = **13 fields**, against 4 from the backend.

**Tool note:** `scan` (campaigns read, complete) and `definitions` are in the note. If the extra reads fail the four backend numbers are still returned, with a line saying the split is not here.

**Notes and open points:**
- `total_commission` includes REJECTED entries and `paid_commission` is APPROVED commission credited to wallets, not money sent (CP2). `rejected_commission` is worked out as total less pending less approved; the note carries the definitions.
- `total_active_campaigns` is the backend's own count of campaigns running today; `by_status` is counted from the campaigns as they read today (Upcoming and Expired are worked out from the dates).

### 5.2 `list_campaigns`

**Endpoint:** `GET /campaigns/`

**Inputs:** `search`, `status_id`, `type_id`, `is_open`, **`status` (new)**, **`live_only` (new)**, **`ending_within_days` (new)**, `sort_by`, `sort_dir`, `skip`, `limit`. 11 inputs (was 8). The tool asks for 25 rows when no limit is given (the backend's default is 10).

**Backend inputs not exposed:** none: every backend input is exposed.

**Total fields from the backend: 23** per row.

- **Kept (16):** `campaign_id`, `name`, `campaign_type_name`, `status_id`, `status_name`, `effective_status_name`, `is_live`, `is_open`, `targeted_revenue`, `start_date`, `end_date`, `promocode`, `qr_applicable`, `published_at`, `product_count`, `created_at`
- **Removed, not added (7):**
  - internal id (the type name is kept): `campaign_type_id`
  - internal code (the name is kept): `effective_status`
  - the partner itself: `partner_id`
  - not needed for a question: `description`, `objective`
  - storage link, can carry a signed key (replaced by has_document): `campaign_document`
  - audit time, not asked: `updated_at`

- **Added after processing (4):** `days_left`, `days_to_start`, `duration_days`, `is_ending_soon`

**Result:** 16 kept + 4 added = **20 fields**, against 23 from the backend.

**Tool note:** `page_totals` for this page only (campaigns, live, ending_soon, open, by_status, targeted_revenue). With `status`, `live_only` or `ending_within_days` the note also has `scan`.

**Notes and open points:**
- `status`, `live_only` and `ending_within_days` read every campaign (100 a page, up to 2,000) and filter in the tool, because the backend's `status_id` is the stored status: an expired campaign is still ACT to it (CP3).
- `days_left` is for live campaigns only (0 on the last day); `days_to_start` for upcoming ones; `duration_days` counts both end days; `is_ending_soon` is live and ending within 7 days.

### 5.3 `get_campaign`

**Endpoint:** `GET /campaigns/{campaign_id}`

**Inputs:** `campaign_id` (required, from `list_campaigns`). Unchanged.

**Total fields from the backend: 24** (the 23 of the list row plus `products`).

- **Kept (18):** `campaign_id`, `name`, `campaign_type_name`, `status_name`, `effective_status_name`, `is_live`, `description`, `objective`, `is_open`, `targeted_revenue`, `start_date`, `end_date`, `promocode`, `qr_applicable`, `published_at`, `product_count`, `created_at`, `products`
- **Removed, not added (6):**
  - internal id (the type name is kept): `campaign_type_id`
  - not needed for a question: `status_id`
  - internal code (the name is kept): `effective_status`
  - the partner itself: `partner_id`
  - storage link, can carry a signed key (replaced by has_document): `campaign_document`
  - audit time, not asked: `updated_at`

- **Inside `products`** (9 fields): kept (4) `product_name`, `item_code`, `selling_price`, `standard_price`; removed (5) `mapping_id`, `sku_id`, `product_code`, `image_url`, `created_at` (audit time, not asked; internal id; storage link; the item code is kept)

- **Added after processing (5):** `days_left`, `days_to_start`, `duration_days`, `is_ending_soon`, `has_document`

**Result:** 18 kept + 5 added = **23 fields**, against 24 from the backend.

**Notes and open points:**
- `discount_amount` and `discount_pct` on each product are worked out (standard price against selling price) and are added fields inside `products`, so they are not in the count above.
- The campaign document link is replaced by `has_document` (CP9).

### 5.4 `get_campaign_performance`

**Endpoint:** `GET /campaigns/{campaign_id}/analytics/performance`

**Inputs:** `campaign_id` (required). Unchanged.

**Total fields from the backend: 2** (2 on the record; 6 on each influencer row).

- **Kept (2):** `campaign_id`, `influencers`
- **Removed (not added): 0.** Nothing.

- **Inside `influencers`** (6 fields): kept (6) `influencer_id`, `influencer_name`, `total_orders`, `total_revenue`, `total_commission`, `reach`; removed none

- **Added after processing (2):** `totals`, `top_influencer`

**Result:** 2 kept + 2 added = **4 fields**, against 2 from the backend.

**Tool note:** `definitions` (reach is clicks on the influencer's link).

**Notes and open points:**
- Added on each influencer row (5): `rank`, `share_of_revenue_pct`, `avg_order_value`, `commission_pct`, `orders_per_100_clicks`. An influencer with no orders is in the list with an empty average, and `totals.influencers_with_no_orders` counts them.
- `reach` is link clicks, not people (CP7).

### 5.5 `get_campaign_trends`

**Endpoint:** `GET /campaigns/{campaign_id}/analytics/performance-trends`

**Inputs:** `campaign_id` (required), `days` (1 to 90; 7 when not given). Unchanged.

**Total fields from the backend: 3** (3 on the record; 6 on each day).

- **Kept (3):** `campaign_id`, `period_days`, `trend`
- **Removed (not added): 0.** Nothing.

- **Inside `trend`** (6 fields): kept (5) `date`, `orders`, `revenue`, `commission`, `average_order_value`; removed (1) `average_click_count` (the same figure on every day (clicks over the window divided by its days), not a daily count)

- **Added after processing (1):** `trend_summary`

**Result:** 3 kept + 1 added = **4 fields**, against 3 from the backend.

**Notes and open points:**
- `trend_summary` has orders, revenue, commission, orders a day, days with orders, the best day, and how the second half of the window compares with the first (empty, not 0, when the first half is zero).
- `average_click_count` is the same figure on every day (CP8), so it is dropped.

### 5.6 `get_campaign_analytics`

**Endpoint:** `GET /campaigns/analytics`

**Inputs:** `date_from`, `date_to`, `territory_name`, `state_id`, **`zone_name` (new)**, `top_campaigns_limit`. 6 inputs (was 5).

**Backend inputs not exposed:** none.

**Total fields from the backend: 5** (5 sections).

- **Kept (5):** `summary`, `performance`, `participation_trend`, `conversion_funnel`, `revenue_contribution`
- **Removed (not added): 0.** Nothing.

- **Inside `summary`** (10 fields): kept (9) `active_campaigns`, `active_campaigns_change_pct`, `total_participants`, `campaign_orders`, `campaign_orders_change_pct`, `campaign_revenue`, `campaign_revenue_change_pct`, `campaign_conversion_rate`, `campaign_conversion_rate_change_pct`; removed (1) `total_participants_change_pct` (always empty: the backend has no earlier clicks to compare)

- **Inside `performance`** (3 fields): kept (3) `campaign_id`, `name`, `revenue`; removed none

- **Inside `participation_trend`** (4 fields): kept (2) `week_start`, `orders`; removed (2) `week`, `participants` (a label (W1, W2); the date of the week is kept; clicks again: it repeats the figure and counts no people)

- **Inside `conversion_funnel`** (3 fields): kept (3) `stage`, `count`, `pct`; removed none

- **Inside `revenue_contribution`** (4 fields): kept (3) `name`, `revenue`, `pct`; removed (1) `campaign_id` (internal id)

- **Added after processing (3):** `period`, `participation_trend_summary`, `top_campaign`

**Result:** 5 kept + 3 added = **8 fields**, against 5 from the backend.

**Tool note:** `definitions`: `total_participants` is clicks, not people; `campaign_conversion_rate` is the period's orders over the campaigns' lifetime clicks.

**Notes and open points:**
- `period` gives the dates used (last 30 days when none were given) and `avg_order_value` is added to `summary` (revenue over orders).
- `total_participants` is link clicks over the campaigns' whole life, so the conversion rate mixes a period with a lifetime (CP7).

### 5.7 `get_campaign_scorecard` (new tool)

**Why it exists.** No route gives sales against the revenue target, or how far through its dates a campaign is. Answering "which campaigns are behind target" took the campaign list and every order and some arithmetic.

**Inputs (3, optional):** `status`, `live_only`, `limit` (1 to 100; 25 when not given).

**Output:** `campaigns` (one line each, best revenue first: status, dates, days left, target, orders, revenue, commission, pending commission, average order value, influencers selling, `target_achieved_pct`, `elapsed_pct`, `pace_pct`) and `totals` (campaigns, live, orders, revenue, commission, campaigns with no orders, live campaigns with no orders, `live_behind_target`, `top_by_revenue`).

**Rules.** `elapsed_pct` is how much of the start-to-end period has passed (100 when it has ended, empty before it starts). `pace_pct` is achieved less elapsed: below zero is behind. A campaign with no target has no achieved or pace figure.

**Reads:** every campaign (100 a page) and every attributed order (one request). **Tool note:** `scan`, `campaigns_listed`, `campaigns_matching`.

### 5.8 `list_campaign_products`

**Endpoint:** `GET /campaigns/{campaign_id}/products`

**Inputs:** `campaign_id` (required). Unchanged.

**Total fields from the backend: 9** per row.

- **Kept (4):** `product_name`, `item_code`, `selling_price`, `standard_price`
- **Removed, not added (5):**
  - internal id: `mapping_id`, `sku_id`
  - the item code is kept: `product_code`
  - storage link: `image_url`
  - audit time, not asked: `created_at`

- **Added after processing (2):** `discount_amount`, `discount_pct`

**Result:** 4 kept + 2 added = **6 fields**, against 9 from the backend.

**Tool note:** `page_totals` (products, avg_discount_pct, unresolved).

### 5.9 `list_campaign_types`

**Endpoint:** `GET /campaigns/types`

**Inputs:** none. Unchanged.

**Total fields from the backend: 2** per row.

- **Kept (2):** `type_id`, `name`
- **Removed (not added): 0.** Nothing.

- **Added after processing:** none

**Result:** 2 kept + 0 added = **2 fields**, against 2 from the backend.

### 5.10 `list_campaign_statuses`

**Endpoint:** `GET /campaigns/statuses`

**Inputs:** none. Unchanged.

**Total fields from the backend: 2** per row.

- **Kept (2):** `status_id`, `name`
- **Removed (not added): 0.** Nothing.

- **Added after processing:** none

**Result:** 2 kept + 0 added = **2 fields**, against 2 from the backend.

**Tool note:** `not_stored`: Upcoming and Expired are worked out from the dates and are not in this list.

**Notes and open points:**
- The tool description now says so, so the model uses `list_campaigns status` for Upcoming and Expired instead of looking for them here.

### 5.11 `list_campaign_orders`

**Endpoint:** `GET /campaigns/orders`

**Inputs:** `campaign_id`, `status_id`, `order_date`, **`influencer` (new)**, **`search` (new)**, **`date_from` (new)**, **`date_to` (new)**, **`skip` (new)**, **`limit` (new)**. 9 inputs (was 3).

**Backend inputs not exposed:** none.

**Total fields from the backend: 16** per row.

- **Kept (15):** `attribution_id`, `order_id`, `order_number`, `order_status`, `farmer_name`, `campaign_id`, `campaign_name`, `influencer_id`, `influencer_name`, `product_name`, `order_value`, `commission_amount`, `commission_status_id`, `commission_status`, `created_at`
- **Removed, not added (1):**
  - internal link to the referral, not needed: `referral_id`

- **Added after processing (3):** `commission_pct`, `is_pending`, `days_pending`

**Result:** 15 kept + 3 added = **18 fields**, against 16 from the backend.

**Tool note:** `page_totals` for this page only (orders, order_value, commission, pending_commission, by_status).

**Notes and open points:**
- The route returns every row at once with no paging and no total (CP4). The tool reads them all (not cut to 100) and filters and pages them itself, so `rows_total` is exact.
- `date_to` includes the whole last day; dates are India dates.

### 5.12 `get_campaign_commission_summary`

**Endpoint:** `GET /campaigns/orders/summary (+ GET /wallet/payout-requests/summary)`

**Inputs:** none. Unchanged.

**Total fields from the backend: 4** (one record).

- **Kept (4):** `total_commission`, `paid_commission`, `pending_commission`, `total_payout_requests`
- **Removed (not added): 0.** Nothing.

- **Added after processing (8):** `approved_commission`, `rejected_commission`, `pending_pct`, `approved_pct`, `rejected_pct`, `settled_amount`, `credited_not_paid_out`, `open_payout_requests`

**Result:** 4 kept + 8 added = **12 fields**, against 4 from the backend.

**Tool note:** `definitions` (what total and paid mean).

**Notes and open points:**
- `paid_commission` is approved commission credited to wallets, not money sent; `settled_amount` is what was actually paid out and `credited_not_paid_out` is approved less settled (an estimate) (CP2).
- If the payout summary cannot be read, the settled fields are left out and the four backend numbers still answer.

### 5.13 `get_commission_totals` (new tool)

**Why it exists.** The routes give one list of commission rows and one four-number summary: no sum by status, month, campaign or influencer, no waiting time and no comparison of periods.

**Inputs (7, all optional):** `date_from`, `date_to` (order dates; `date_to` is included), `campaign_id`, `status_id`, `influencer` (part of the name), `compare_from`, `compare_to` (an earlier period; give both or neither).

**Output sections:** `scope`, `orders` (count, order value, average order value, commission, average commission per order, commission as a share of value, influencers, campaigns), `by_status` (pending, approved, rejected), `pending` (orders, commission, oldest days, average days waiting), `by_month`, `by_campaign` (top 10 by revenue, most pending commission), `by_influencer` (top 10 by revenue, most orders, most pending commission) and `compare` (now, before, change; change is empty, not 0, when the earlier value is zero).

**Reads:** `GET /campaigns/orders` once (the route returns every row). **Tool note:** `orders_read`.

### 5.14 `list_campaign_influencers`

**Endpoint:** `GET /campaigns/influencers (+ GET /campaigns/orders for sales)`

**Inputs:** `campaign_id`, `search`, `no_orders_only`, `sort_dir`, `skip`, `limit` (1 to 100, was 1 to 200). 6 inputs (was 4; `search` and `no_orders_only` are new).

**Backend inputs not exposed:** none.

**Total fields from the backend: 6** per row.

- **Kept (4):** `influencer_id`, `name`, `campaigns_joined`, `last_joined_at`
- **Removed, not added (2):**
  - contact detail (masked by the trimmer only when the key is exactly `email`): `email`
  - contact detail (masked by the trimmer only when the key is exactly `mobile`): `mobile`

- **Added after processing (7):** `days_since_last_joined`, `orders`, `revenue`, `commission`, `pending_commission`, `last_order_on`, `has_orders`

**Result:** 4 kept + 7 added = **11 fields**, against 6 from the backend.

**Tool note:** `page_totals` (influencers, with_orders, without_orders) and `scan`. If the orders cannot be read the sales figures are empty and the note says so.

**Notes and open points:**
- **Privacy:** the row carries `email` and `mobile`; both are removed in the field list and never reach the model (CP6).
- The route has no sales figures. They are worked out by joining `GET /campaigns/orders` (for one campaign when `campaign_id` is given).

### 5.15 `list_commission_tiers`

**Endpoint:** `GET /partner/commission-tiers`

**Inputs:** none. Unchanged.

**Total fields from the backend: 11** per row.

- **Kept (6):** `level`, `name`, `revenue_min`, `revenue_max`, `commission_rate`, `is_active`
- **Removed, not added (5):**
  - internal id: `tier_id`
  - the partner itself: `partner_id`
  - display colour for the screen: `color`
  - audit time, not asked: `created_at`, `updated_at`

- **Added after processing (2):** `range_text`, `is_top_tier`

**Result:** 6 kept + 2 added = **8 fields**, against 11 from the backend.

**Tool note:** `page_totals` (tiers, active). Lowest level first.

### 5.16 `list_commission_attributions`

**Endpoint:** `GET /wallet/commission-attributions`

**Inputs:** `status_id`, **`search` (new)**, **`influencer` (new)**, **`date_from` (new)**, **`date_to` (new)**, **`skip` (new)**, **`limit` (new)**. 7 inputs (was 1).

**Backend inputs not exposed:** none.

**Total fields from the backend: 18** per row.

- **Kept (16):** `attribution_id`, `order_id`, `order_number`, `order_status`, `farmer_name`, `campaign_id`, `campaign_name`, `influencer_id`, `influencer_name`, `product_name`, `order_value`, `commission_amount`, `commission_status_id`, `commission_status`, `created_at`, `payment_mode`
- **Removed, not added (2):**
  - internal link to the referral, not needed: `referral_link_id`
  - the influencer's own code, not needed to answer a question: `referral_code`

- **Added after processing (3):** `commission_pct`, `is_pending`, `days_pending`

**Result:** 16 kept + 3 added = **19 fields**, against 18 from the backend.

**Tool note:** `page_totals` for this page only.

**Notes and open points:**
- Same row as `list_campaign_orders` plus `payment_mode`; no paging in the route (CP4).

### 5.17 `get_commission_attribution`

**Endpoint:** `GET /wallet/commission-attributions/{attribution_id}`

**Inputs:** `attribution_id` (required). Unchanged.

**Total fields from the backend: 18** per row.

- **Kept (16):** `attribution_id`, `order_id`, `order_number`, `order_status`, `farmer_name`, `campaign_id`, `campaign_name`, `influencer_id`, `influencer_name`, `product_name`, `order_value`, `commission_amount`, `commission_status_id`, `commission_status`, `created_at`, `payment_mode`
- **Removed, not added (2):**
  - internal link to the referral, not needed: `referral_link_id`
  - the influencer's own code, not needed to answer a question: `referral_code`

- **Added after processing (3):** `commission_pct`, `is_pending`, `days_pending`

**Result:** 16 kept + 3 added = **19 fields**, against 18 from the backend.

### 5.18 `get_payout_request_summary`

**Endpoint:** `GET /wallet/payout-requests/summary (+ GET /wallet/payout-requests)`

**Inputs:** none. Unchanged.

**Total fields from the backend: 5** (one record).

- **Kept (5):** `total_payout_requests`, `pending_requests`, `approved_requests`, `settled_requests`, `total_amount_settled`
- **Removed (not added): 0.** Nothing.

- **Added after processing (8):** `rejected_requests`, `open_requests`, `open_amount`, `pending_amount`, `approved_amount`, `oldest_open_days`, `avg_settled_amount`, `avg_days_to_settle`

**Result:** 5 kept + 8 added = **13 fields**, against 5 from the backend.

**Notes and open points:**
- The backend summary has counts and the settled amount only: no amount waiting, no rejected count (CP5). If the requests cannot be read, the backend numbers still answer.

### 5.19 `list_payout_requests`

**Endpoint:** `GET /wallet/payout-requests`

**Inputs:** `status_id`, `search`, `campaign_id`, `requested_date`, **`open_only` (new)**, **`date_from` (new)**, **`date_to` (new)**, **`skip` (new)**, **`limit` (new)**. 9 inputs (was 4).

**Backend inputs not exposed:** none.

**Total fields from the backend: 18** per row.

- **Kept (13):** `payout_request_id`, `influencer_id`, `influencer_name`, `campaign_name`, `requested_amount`, `available_balance_at_request`, `receivable_amount`, `status_id`, `requested_at`, `reviewed_at`, `review_remarks`, `settlement_reference`, `settled_at`
- **Removed, not added (5):**
  - internal id: `wallet_id`
  - the partner itself: `partner_id`, `partner_name`
  - the influencer's bank account link, private: `bank_account_id`
  - internal user id: `reviewed_by`

- **Added after processing (5):** `status_label`, `is_open`, `days_waiting`, `days_to_review`, `days_to_settle`

**Result:** 13 kept + 5 added = **18 fields**, against 18 from the backend.

**Tool note:** `page_totals` for this page only (requests, requested_amount, open_requests, open_amount, by_status).

**Notes and open points:**
- **Privacy:** `bank_account_id` and the internal user id are removed. The detail route `GET /wallet/payout-requests/{id}` sends the bank account number, IFSC and email, so it is not exposed (CP1); everything else it holds is in this list.
- `is_open` is pending or approved (not yet paid); `days_waiting` counts open requests only.

### 5.20 `get_payout_totals` (new tool)

**Why it exists.** The payout routes give a count summary and a list: no amount waiting, no oldest open request, no speed of review and settlement, no month or person grouping.

**Inputs (4, all optional):** `date_from`, `date_to` (request dates; `date_to` is included), `campaign_id`, `status_id`.

**Output sections:** `scope`, `requests` (count, requested, settled), `by_status`, `open` (count, amount, pending review, approved not settled, oldest days and who), `speed` (average days to review and to settle), `by_month`, `by_influencer` (top 10 by amount requested, with settled and open, and who has the most open).

**Reads:** `GET /wallet/payout-requests` once (the route returns every row).

### 5.21 `list_wallet_transactions`

**Endpoint:** `GET /wallet/transactions (+ GET /campaigns/influencers for the names)`

**Inputs:** **`influencer` (new)**, **`type` (new)**, **`date_from` (new)**, **`date_to` (new)**, **`skip` (new)**, **`limit` (new)**. 6 inputs (was 0).

**Backend inputs not exposed:** none.

**Total fields from the backend: 15** per row.

- **Kept (8):** `influencer_id`, `reference_type`, `amount`, `closing_balance`, `remarks`, `transaction_date`, `payment_type`, `order_id`
- **Removed, not added (7):**
  - internal id: `ledger_id`, `wallet_id`
  - the partner itself: `partner_id`, `partner_name`
  - internal code (replaced by type_label and direction): `transaction_type_id`
  - internal link to the order or payout: `reference_id`
  - audit time, not asked: `created_at`

- **Added after processing (3):** `influencer_name`, `type_label`, `direction`

**Result:** 8 kept + 3 added = **11 fields**, against 15 from the backend.

**Tool note:** `page_totals` for this page only (entries, earned, paid_out, net). If the influencers cannot be read the entries are not named and the note says so.

**Notes and open points:**
- The route names no influencer (only an id) and has no filter (CP5); the tool joins the influencer list for the names and filters and pages itself.
- `type_label` is Commission earned or Payout and `direction` is credit or debit.

### 5.22 `get_influencer_commission_tier`

**Endpoint:** `GET /partner/influencers/{influencer_id}/tier (+ GET /partner/commission-tiers, GET /campaigns/orders)`

**Inputs:** `influencer_id` (required, from `list_campaign_influencers`). Unchanged.

**Total fields from the backend: 13** per row.

- **Kept (7):** `level`, `name`, `revenue_min`, `revenue_max`, `commission_rate`, `influencer_id`, `effective_from`
- **Removed, not added (6):**
  - internal id: `tier_id`
  - the partner itself: `partner_id`
  - display colour for the screen: `color`
  - not needed for a question: `is_active`
  - audit time, not asked: `created_at`, `updated_at`

- **Added after processing (6):** `days_on_tier`, `range_text`, `is_top_tier`, `attributed_revenue`, `next_tier`, `revenue_to_next_tier`

**Result:** 7 kept + 6 added = **13 fields**, against 13 from the backend.

**Notes and open points:**
- `attributed_revenue` is the order value of the influencer's attributed orders; `revenue_to_next_tier` is empty on the top tier and 0 when the influencer is already past the next tier's minimum (the backend moves tiers on its own schedule).
- One influencer at a time: there is no route that lists every influencer's tier (CP10).

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `get_campaign_summary` | 0 | 4 | 4 | 0 | 9 | 13 |
| 5.2 | `list_campaigns` | 11 (was 8) | 23 | 16 | 7 | 4 | 20 |
| 5.3 | `get_campaign` | 1 | 24 | 18 | 6 | 5 | 23 |
| 5.4 | `get_campaign_performance` | 1 | 2 | 2 | 0 | 2 | 4 |
| 5.5 | `get_campaign_trends` | 2 | 3 | 3 | 0 | 1 | 4 |
| 5.6 | `get_campaign_analytics` | 6 (was 5) | 5 | 5 | 0 | 3 | 8 |
| 5.7 | `get_campaign_scorecard (new)` | 3 | built from campaigns and orders |  |  |  | 17 fields a line |
| 5.8 | `list_campaign_products` | 1 | 9 | 4 | 5 | 2 | 6 |
| 5.9 | `list_campaign_types` | 0 | 2 | 2 | 0 | 0 | 2 |
| 5.10 | `list_campaign_statuses` | 0 | 2 | 2 | 0 | 0 | 2 |
| 5.11 | `list_campaign_orders` | 9 (was 3) | 16 | 15 | 1 | 3 | 18 |
| 5.12 | `get_campaign_commission_summary` | 0 | 4 | 4 | 0 | 8 | 12 |
| 5.13 | `get_commission_totals (new)` | 7 | built from the orders |  |  |  | 8 sections |
| 5.14 | `list_campaign_influencers` | 6 (was 4) | 6 | 4 | 2 | 7 | 11 |
| 5.15 | `list_commission_tiers` | 0 | 11 | 6 | 5 | 2 | 8 |
| 5.16 | `list_commission_attributions` | 7 (was 1) | 18 | 16 | 2 | 3 | 19 |
| 5.17 | `get_commission_attribution` | 1 | 18 | 16 | 2 | 3 | 19 |
| 5.18 | `get_payout_request_summary` | 0 | 5 | 5 | 0 | 8 | 13 |
| 5.19 | `list_payout_requests` | 9 (was 4) | 18 | 13 | 5 | 5 | 18 |
| 5.20 | `get_payout_totals (new)` | 4 | built from the payout requests |  |  |  | 7 sections |
| 5.21 | `list_wallet_transactions` | 6 (was 0) | 15 | 8 | 7 | 3 | 11 |
| 5.22 | `get_influencer_commission_tier` | 1 | 13 | 7 | 6 | 6 | 13 |

## 7. Questions

66 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_campaign_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A campaigns 16, B performance and trends 9, C commission 18, D payouts 9, E wallet ledger 5, F influencers and tiers 6, G not answerable 3. Five of the checks are also run against a changed backend to prove they fail when the answer is wrong. Not covered: writes, file exports, guard rails.

**Result: 66 questions. 59 valid, 5 partial, 2 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many campaigns do I have? | VALID | get_campaign_summary | 6 |
| A2 | How many campaigns are running right now? | VALID | get_campaign_summary | (2, 2) |
| A3 | Which campaigns are live? | VALID | list_campaigns | ['Kharif Boost', 'Pesticide Push'] |
| A4 | Which campaigns end in the next 7 days? | VALID | list_campaigns | ['Pesticide Push'] |
| A5 | Which campaigns have expired? | VALID | list_campaigns | ['Diwali Dhamaka'] |
| A6 | Which campaigns are coming up and when do they start? | VALID | list_campaigns | {'Rabi Launch': 9} |
| A7 | How many campaigns have no products attached? | VALID | get_campaign_summary | 2 |
| A8 | What is the promo code of Kharif Boost? | VALID | list_campaigns | ['KHARIF10'] |
| A9 | Which products are in Kharif Boost and what discount does each get? | VALID | list_campaign_products | [9.1, 8.3, 0.0] |
| A10 | How much of its revenue target has each live campaign reached? | VALID | get_campaign_scorecard | {'Kharif Boost': 138.0, 'Pesticide Push': 33.3} |
| A11 | Which live campaigns are behind where they should be? | VALID | get_campaign_scorecard | ['Pesticide Push'] |
| A12 | How many days are left in Kharif Boost? | VALID | list_campaigns | 30 |
| A13 | Which campaigns have not had a single order? | VALID | get_campaign_scorecard | ['Rabi Launch', 'Winter Draft'] |
| A14 | Which campaign brought in the most revenue? | VALID | get_campaign_scorecard | Kharif Boost |
| A15 | What types of campaign can I run? | VALID | list_campaign_types | ['Product Promotion', 'Seasonal Offer'] |
| A16 | How long does the Kharif Boost campaign run? | VALID | get_campaign | 92 |
| B1 | Who is the top influencer in Kharif Boost? | VALID | get_campaign_performance | Asha Rao |
| B2 | What share of Kharif Boost revenue did each influencer bring? | VALID | get_campaign_performance | {'Asha Rao': 43.5, 'Meena Kale': 29.7, 'Ravi Patil': 26.8} |
| B3 | How many influencers in Kharif Boost have not sold anything? | VALID | get_campaign_performance | (4, 1) |
| B4 | How many orders did Kharif Boost get in the last week? | VALID | get_campaign_trends | 1 |
| B5 | Which was the best day for Kharif Boost this week? | VALID | get_campaign_trends | ('2026-11-27', 10000.0) |
| B6 | What does reach mean for an influencer? | VALID | get_campaign_performance | clicks on the influencer's referral link for this campaign, not people: the same person clicking twice counts twice, and views without a click are not counted |
| B7 | Which campaign had the most revenue in the last 30 days, and what share is that? | VALID | get_campaign_analytics | ('Kharif Boost', 68.2) |
| B8 | What is the average order value across campaigns in the last 30 days? | VALID | get_campaign_analytics | 14666.67 |
| B9 | How many people took part in the campaigns? | PARTIAL | get_campaign_analytics | the backend counts link clicks, not people, and the answer says so |
| C1 | How much commission have all the campaigns earned in total? | VALID | get_campaign_commission_summary | 6480.0 |
| C2 | How much commission is still pending? | VALID | get_campaign_commission_summary | 1350.0 |
| C3 | How much commission has been approved? | VALID | get_campaign_commission_summary | 3720.0 |
| C4 | How much of the total commission was rejected? | VALID | get_campaign_commission_summary | 1410.0 |
| C5 | How much commission have I actually paid out to influencers? | VALID | get_campaign_commission_summary | paid out is the settled payouts, not the approved commission |
| C6 | Which campaign has the most pending commission? | VALID | get_commission_totals | Kharif Boost |
| C7 | How much commission does each influencer have? | VALID | get_commission_totals | {'Asha Rao': 2340.0, 'Ravi Patil': 2160.0, 'Meena Kale': 1980.0} |
| C8 | How much commission came in each month? | VALID | get_commission_totals | {'2026-09': 600.0, '2026-10': 2520.0, '2026-11': 3360.0} |
| C9 | How does November commission compare with October? | VALID | get_commission_totals | (3360.0, 2520.0, 33.3) |
| C10 | How long has my oldest pending commission been waiting? | VALID | get_commission_totals | 11 |
| C11 | Show the orders whose commission is pending. | VALID | list_campaign_orders | ['SO-2026-00003', 'SO-2026-00004', 'SO-2026-00011', 'SO-2026-00012'] |
| C12 | How much commission did Ravi Patil earn? | VALID | get_commission_totals | 2160.0 |
| C13 | What percentage of order value goes out as commission? | VALID | get_commission_totals | 3.0 |
| C14 | Which farmers bought through Asha Rao? | VALID | list_campaign_orders | ['Farmer A', 'Farmer B', 'Farmer D', 'Farmer H'] |
| C15 | Which product sold the most through campaigns? | PARTIAL | list_campaign_orders | every order carries its product, but no tool groups by product, so the model must count the rows |
| C16 | Which orders came in on 27 November? | VALID | list_campaign_orders | ['SO-2026-00004'] |
| C17 | What is the average commission per order? | VALID | get_commission_totals | 462.86 |
| C18 | How was the commission for order SO-2026-00003 paid for? | VALID | list_commission_attributions | ['UPI'] |
| D1 | How many payout requests are waiting? | VALID | get_payout_request_summary | (3, 2, 1) |
| D2 | How much money is waiting to be paid out? | VALID | get_payout_request_summary | 2200.0 |
| D3 | How many payouts are settled and for how much? | VALID | get_payout_request_summary | (2, 2000.0) |
| D4 | How many days does a payout take to settle on average? | VALID | get_payout_totals | 5.0 |
| D5 | Who has been waiting the longest for a payout? | VALID | get_payout_totals | ('Ravi Patil', 700.0, 11) |
| D6 | Which influencer has the most money waiting? | VALID | get_payout_totals | ('Meena Kale', 900.0) |
| D7 | Show the payout requests that were rejected. | VALID | list_payout_requests | 1 |
| D8 | How many payout requests were raised in November? | VALID | get_payout_totals | 5 |
| D9 | How long does it take to review a payout request? | VALID | get_payout_totals | 1.8 |
| E1 | How much commission has been credited to wallets in total? | VALID | list_wallet_transactions | 2940.0 |
| E2 | How much has been paid out of wallets? | VALID | list_wallet_transactions | 2000.0 |
| E3 | Show Asha Rao's wallet activity. | VALID | list_wallet_transactions | 3 |
| E4 | What was the latest commission credited, and to whom? | VALID | list_wallet_transactions | ('Meena Kale', 480.0) |
| E5 | What is each influencer's wallet balance now? | PARTIAL | list_wallet_transactions | each entry carries the balance after it, so the newest entry per influencer is the balance; no tool gives it directly |
| F1 | How many influencers do I have? | VALID | list_campaign_influencers | 4 |
| F2 | Which influencers have not brought a single order? | VALID | list_campaign_influencers | ['Sunil Verma'] |
| F3 | Who has joined the most campaigns? | VALID | list_campaign_influencers | ('Meena Kale', 4) |
| F4 | What are the commission tiers and what revenue does each need? | VALID | list_commission_tiers | [('Bronze', 2.0), ('Silver', 3.0), ('Gold', 5.0)] |
| F5 | What tier is Meena Kale on and how much more revenue does she need for the next one? | VALID | get_influencer_commission_tier | ('Silver', 66000.0, 'Gold', 134000.0) |
| F6 | What is the commission rate of each influencer's tier? | PARTIAL | get_influencer_commission_tier | one influencer at a time; no tool lists every influencer's tier in one go |
| G1 | How many farmers visited each influencer's referral link? | PARTIAL | get_campaign_performance | clicks per influencer are there as reach; visitors by farmer are not exposed |
| G2 | Approve this payout request. | GAP |  | writes are out of scope: no tool approves, rejects or settles a payout |
| G3 | Which campaign gave the best return for the discount it offered? | GAP |  | discount percent and revenue are both available, but discount given away per order is not recorded, so a return cannot be worked out |

Not asked in the check, because they are writes or files: create, publish or end a campaign, approve, reject or settle a payout, change a tier, export analytics. These are out of scope for now.

## 8. Backend fixes found

Found by reading `campaign_service` (routers, services, repositories, schemas). None is checked against the live backend (status "Open" means a problem in the code, "To verify" means the live system may differ). Impact: High wrong or missing answers, or exposes something; Medium forces a workaround; Low a nuisance.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| CP1 | `GET /wallet/payout-requests/{id}` | Returns the influencer's bank account number, IFSC and email to the partner's caller | High | Open |
| CP2 | `GET /campaigns/summary`, `GET /campaigns/orders/summary` | `total_commission` includes rejected entries and `paid_commission` is approved commission credited to wallets, not money paid out; so "total", "paid" and "pending" do not add up and "paid" is misleading | High | Open |
| CP3 | `GET /campaigns/` | `status_id` filters the stored status, so an expired campaign is still ACT and an upcoming one too; there is no filter for live, upcoming or expired, or for ending soon | Medium | Open |
| CP4 | `GET /campaigns/orders`, `/wallet/commission-attributions`, `/wallet/payout-requests`, `/wallet/transactions` | Return every row at once with no paging, no total and (except a few exact-date filters) no filters; a long history makes a heavy response | Medium | Open |
| CP5 | `GET /wallet/transactions`, `GET /wallet/payout-requests/summary` | The ledger names no influencer (id only) and cannot be filtered by influencer, type or date; the payout summary has no amount waiting and no rejected count | Medium | Open |
| CP6 | `GET /campaigns/influencers` | Sends each influencer's email and mobile number, and no sales figures (orders, revenue); nothing to find influencers who have sold nothing | Medium | Open |
| CP7 | `GET /campaigns/analytics`, `.../analytics/performance` | `total_participants` and `reach` are link clicks (campaign lifetime), not people; the conversion rate is a period's orders over lifetime clicks; `total_participants_change_pct` is always empty | Medium | Open |
| CP8 | `GET /campaigns/{id}/analytics/performance-trends` | `average_click_count` is the same figure on every day, not a daily click count | Low | Open |
| CP9 | `GET /campaigns/`, `GET /campaigns/{id}` | The campaign document is a full storage link, sent to every viewer | Low | To verify |
| CP10 | tier routes | No route lists every influencer's tier; it is one request per influencer | Medium | Open |
| CP11 | list routes | Default and maximum page sizes differ: campaigns 10, influencers 20 (maximum 200) | Low | Open |
| CP12 | `GET /campaigns/orders`, payout requests | Date filters take one exact day (`order_date`, `requested_date`), not a range | Medium | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| CP2 honest names for total and paid | `get_campaign_commission_summary` adds approved, rejected and settled amounts and the note defines them | one extra request |
| CP3 live, upcoming, expired filters | `list_campaigns` `status`, `live_only`, `ending_within_days` read every campaign | up to 20 requests |
| CP4 paging and totals | the tools read the whole route and filter and page themselves | one request, large response |
| CP5, CP6 names, filters and sales | the tools join the influencer list and the orders | one or two extra requests |
| CP12 date ranges | the tools filter by range after reading | none |

### Fixes nothing in the AI layer can replace

| Backend fix | What stays wrong or missing | Why |
|---|---|---|
| CP1 hide bank details on the payout detail route | the route can still be called directly through the API and shows the bank details | the route itself sends them (the tool does not call it) |
| CP7 count people, not clicks | there is no number of people reached | the backend only counts clicks |
| CP10 a tier per influencer in one call | one request per influencer | the data is per influencer |
| CP4 paging | very long histories stay heavy | the response is one block |

## 9. Checklist

- [x] Endpoints collected and sorted (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tools added (5.7, 5.13, 5.20)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] `TOOLS.md` rows written to `tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; writes and file exports are out of scope; no partner campaigns screen in `dms_ui` was read
