# Influencer campaigns (no menu code: `infcampaigns`, backend-fix prefix IN-C)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Influencers have no menu modules (`@influencer_tool(roles=("Influencer",))`). Code: `ai-layer/tools/influencer/campaigns/tools.py`; helpers `influencer_campaigns_metrics.py` (field lists, per-row figures, link and order totals) built on `tools/partner/campaigns/metrics.py` (flags, `read_all`, attribution page totals) and `tools/farmer/learn/scan.py` (`safe_scan`), imported and not changed. Tests: `ai-layer/tests/tools/influencer/test_influencer_campaigns.py`, fixture `ai-layer/tests/fixtures/influencer/campaigns.py` (19 tests). Twin: `tasks/2026-12-01/partner-campaigns-prt019/` (the partner side of the same attribution rows).

## 1. Goal and scope

Answer what an influencer asks about campaigns: which am I in, which are live or ending, what can I still join, who are my partners, what are my links and which gets clicks, what did each campaign earn, how much commission is pending or approved. **Out:** join (POST), exports, QR PNG routes (binary), the public referral lookup, every partner and Super Admin campaign route (`/campaigns/`, `/campaigns/admin/...`, analytics, tiers, wallet) because they belong to other portals.

## 2. Base endpoint

`{BASE}/api/v1/campaigns` (campaign_service/router.py). Header `Authorization: Bearer <token>`. Scoping read, not assumed: every route below uses `_influencer_svc`: `_require_influencer` (org_type INFLUENCER) then the influencer row found from the caller's own `user_id` (`get_influencer_by_user_id`). No id the caller sends decides whose data is read, so `campaign_id`, `partner_id`, `sku_id` only narrow the caller's own rows. `/my/orders` says so explicitly in its docstring (a foreign campaign or partner id returns empty).

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| My campaigns | `GET /campaigns/my/joined` (search, partner_name, status_id; no paging) | Tool `list_influencer_my_campaigns` (live_only, ending_within_days, sort_by, skip, limit new) |
| Campaign headline | `GET /campaigns/my/joined` plus `GET /campaigns/my/new` (one row, for its total) | Tool, new `get_influencer_campaign_summary` |
| Partners | `GET /campaigns/my/joined-partners` (no paging) | Tool `list_influencer_campaign_partners` |
| Discover | `GET /campaigns/my/new` (skip, limit up to 100) | Tool `list_influencer_new_campaigns` (search, live_only, open_only new) |
| Campaign page | `GET /campaigns/my/{campaign_id}` | Tool `get_influencer_campaign_detail` |
| Referral links | `GET /campaigns/my/referral-links` (no paging) | Tool `list_influencer_referral_links` (search, campaign_id, sort_by, skip, limit new) |
| Promote a product | `GET /campaigns/referral-links/by-product/{sku_id}` | Tool `get_influencer_product_referral_links` |
| My orders (commission entries) | `GET /campaigns/my/orders` (filters, skip, limit up to 200) | Tool `list_influencer_campaign_orders` |
| Commission totals | `GET /campaigns/my/orders` read page by page | Tool, new `get_influencer_commission_totals` |
| Join | `POST /campaigns/{id}/join` | Skipped (write) |
| Export | `GET /campaigns/my/joined/export` | Skipped (file) |
| QR code | `GET /campaigns/referral-links/{id}/qr-code`, `GET /campaigns/{id}/qr-code` | Skipped (binary) |
| Public referral lookup | `GET /campaigns/r/{code}` | Skipped (public, no login) |
| Partner and admin routes | `/campaigns/`, `/campaigns/admin/...`, analytics, tiers, wallet | Skipped (other portals; wallet belongs to the wallet module) |

## 4. Tools before the rework (7)

`list_influencer_my_campaigns`, `list_influencer_campaign_partners`, `list_influencer_new_campaigns`, `get_influencer_campaign_detail`, `list_influencer_referral_links`, `get_influencer_product_referral_links`, `list_influencer_campaign_orders`. None had a field list or default page size or totals. The partners tool passed each partner's email and mobile through (unmasked keys the trimmer would only mask when named exactly `email` and `mobile`, and it returned them); the joined and referral tools passed every product link and internal id; the new-campaigns tool sent about 23 fields per row including the partner's `targeted_revenue` and a document link.

After: 9 tools (2 new).

## 5. Tool by tool

### `list_influencer_my_campaigns`
- **Endpoint and inputs:** `GET /campaigns/my/joined`. Inputs: search, partner_name, status_id (sent to the backend); **new:** live_only, ending_within_days (live ones ending within N days), sort_by (commission, orders, end_date, joined_at), skip, limit (25 default, 100 at most). The route has no paging, so the tool reads the whole list, filters, sorts and pages here.
- **Total fields from the backend:** 16 per row (campaign_id, name, description, status_id, status_name, effective_status, effective_status_name, is_live, start_date, end_date, partner_name, products, tier, orders, commission, joined_at); products has 3 per entry (product_name, product_url, referral_url).
- **Kept (12):** campaign_id, name, status_id, effective_status_name, is_live, partner_name, tier, start_date, end_date, joined_at, orders, commission.
- **Removed (not added):** description (long text, can hold a contact), status_name (the stored status; effective_status_name is what shows), effective_status (code twin of its name), products (replaced by names and a count; each product_url equals referral_url and the links are in `list_influencer_referral_links`).
- **Added after processing (7):** avg_commission_per_order, product_count, product_names (first 8), days_left, days_to_start, duration_days, is_ending_soon (live and ending within 7 days).
- **Result in numbers:** 19 against 16.
- **Tool note:** `totals` over EVERY match (not the page): campaigns, live, ending_soon, by_status, orders, commission, avg_commission_per_order, campaigns_with_no_orders, top_by_commission (3), by_partner (top 10 with campaigns, live, orders, commission), by_tier.
- **Notes and open points:** IN-C2 (no paging, one query per campaign).

### `get_influencer_campaign_summary` (new)
- **Reason:** "how many campaigns am I in, how many live, how much did they earn" needs a total across campaigns, and what is open to join needs the second route.
- **Endpoint and inputs:** `GET /campaigns/my/joined` and `GET /campaigns/my/new` (skip 0, limit 1, only for `total`). No inputs.
- **Kept / added:** the same `totals` as above (campaigns, live, ending_soon, by_status, orders, commission, avg_commission_per_order, campaigns_with_no_orders, top_by_commission, by_partner, by_tier) plus new_campaigns_available (None if that call fails). 12 fields, all computed.
- **Notes and open points:** new_campaigns_available counts every published campaign not joined, including ended ones (IN-C3); use `list_influencer_new_campaigns` with live_only for the live ones.

### `list_influencer_campaign_partners`
- **Endpoint and inputs:** `GET /campaigns/my/joined-partners` (no paging) plus `GET /campaigns/my/joined` for the figures. No inputs.
- **Total fields from the backend:** 8 per row (partner_id, partner_code, name, email, mobile, website, city, state).
- **Kept (6):** partner_id, partner_code, name, website, city, state.
- **Removed (not added):** email, mobile (contacts; IN-C4).
- **Added after processing (4):** campaigns_joined, live_campaigns, orders, commission, matched on the partner name (the joined route has no partner id); all None if the joined list cannot be read. Sorted by commission, highest first.
- **Result in numbers:** 10 against 8.
- **Notes and open points:** name matching can merge two partners with the same name (IN-C2).

### `list_influencer_new_campaigns`
- **Endpoint and inputs:** `GET /campaigns/my/new` (skip, limit; 25 default). **New:** search (name), live_only, open_only: any of them reads every page and filters here, so the total is exact.
- **Total fields from the backend:** 23 per row (campaign_id, name, campaign_type_id, campaign_type_name, status_id, status_name, effective_status, effective_status_name, is_live, partner_id, description, objective, is_open, targeted_revenue, start_date, end_date, promocode, qr_applicable, campaign_document, published_at, product_count, created_at, updated_at).
- **Kept (14):** campaign_id, name, campaign_type_name, effective_status_name, is_live, is_open, partner_id, objective (masked, 300 characters), start_date, end_date, promocode, qr_applicable, product_count, published_at.
- **Removed (not added):** campaign_type_id, status_id, status_name, effective_status (codes and stored-status twins), description, targeted_revenue (the partner's internal revenue target), campaign_document (a file link), created_at, updated_at.
- **Added after processing (4):** days_left, days_to_start, duration_days, is_ending_soon. Name and objective are masked for contacts.
- **Result in numbers:** 18 against 23.
- **Tool note:** `page_totals` (campaigns, live, open, ending_soon, by_status); `scan` when a filter reads every page.
- **Notes and open points:** IN-C3 (partner name missing, ended campaigns listed, no filters).

### `get_influencer_campaign_detail`
- **Endpoint and inputs:** `GET /campaigns/my/{campaign_id}` plus `GET /campaigns/my/joined` (to say whether the influencer has joined). Input: campaign_id.
- **Total fields from the backend:** 27 (the 23 of the list row plus partner_name, tier, products, performance_overview), products 8 per entry (mapping_id, sku_id, product_name, created_at, product_url, referral_url, allocated), performance_overview 4.
- **Kept (about 22):** campaign_id, name, campaign_type_name, effective_status_name, is_live, is_open, partner_name, description (masked), objective (masked), start_date, end_date, promocode, qr_applicable, published_at, product_count, tier; performance_overview (total_orders, revenue_generated, commission_earned, commission_rate); products (product_name, sku_id, allocated, referral_url).
- **Removed (not added):** campaign_type_id, status_id, status_name, effective_status, partner_id, targeted_revenue, campaign_document (replaced by has_document), created_at, updated_at; per product mapping_id, created_at, product_url (twin of referral_url).
- **Added after processing (10):** joined (from the joined list; None if unknown), has_document, products_allocated, products_not_allocated, days_left, days_to_start, duration_days, is_ending_soon, performance_overview.avg_commission_per_order.
- **Notes and open points:** IN-C1 (any published campaign opens, joined or not, so the tool says `joined`); IN-C9.

### `list_influencer_referral_links`
- **Endpoint and inputs:** `GET /campaigns/my/referral-links` (no paging). **New inputs:** search (campaign or product), campaign_id, sort_by (clicks default, newest), skip, limit (25).
- **Total fields from the backend:** 9 per row (referral_link_id, campaign_id, campaign_name, sku_id, product_name, referral_code, referral_url, click_count, created_at).
- **Kept (8):** campaign_id, campaign_name, sku_id (needed by `get_influencer_product_referral_links`), product_name, referral_code, referral_url, click_count, created_at.
- **Removed (not added):** referral_link_id (internal id).
- **Added after processing (1):** click_share_pct (of all the influencer's clicks).
- **Tool note:** `totals` over every match: links, total_clicks, links_with_clicks, links_with_no_clicks, campaigns, avg_clicks_per_link, top_link, by_campaign (top 10).
- **Notes and open points:** IN-C2.

### `get_influencer_product_referral_links`
- **Endpoint and inputs:** `GET /campaigns/referral-links/by-product/{sku_id}`. Input: sku_id.
- **Total fields from the backend:** 7 on the record (skuId, productName, influencerId, campaigns, campaignCount, referralUrl, productUrl); 18 per campaign (campaignId, campaignName, campaignStatus, effectiveStatus, isLive, notLiveMessage, isOpen, startDate, endDate, promocode, referralLinkId, referralCode, referralUrl, productUrl, clickCount, joined, canPromote, productUnmapped).
- **Kept (6 + 14):** skuId, productName, campaignCount, referralUrl; per campaign campaignId, campaignName, effectiveStatus, isLive, isOpen, startDate, endDate, promocode, referralCode, referralUrl, clickCount, joined, canPromote, productUnmapped.
- **Removed (not added):** influencerId (the caller), productUrl (equals referralUrl), campaignStatus (stored status), notLiveMessage (static text), referralLinkId (internal id).
- **Added after processing (3):** joined_count, promotable_count, total_clicks.
- **Notes and open points:** IN-C8 (camelCase here, snake_case elsewhere).

### `list_influencer_campaign_orders`
- **Endpoint and inputs:** `GET /campaigns/my/orders`. Inputs: campaign_id, partner_id, commission_status_id, order_status, order_number, customer_name, from_date, to_date, sort_by, sort_dir, skip, limit (25 default). Not exposed: order_date (from_date and to_date cover it).
- **Total fields from the backend:** 16 per row (attribution_id, order_id, order_number, order_status, farmer_name, campaign_id, campaign_name, influencer_id, influencer_name, referral_id, product_name, order_value, commission_amount, commission_status_id, commission_status, created_at).
- **Kept (11):** order_number, order_status, farmer_name (a name only; an object is reduced to its name), campaign_id, campaign_name, product_name, order_value, commission_amount, commission_status_id, commission_status, created_at.
- **Removed (not added):** attribution_id, order_id, referral_id (internal ids), influencer_id, influencer_name (the caller).
- **Added after processing (3):** commission_pct, is_pending, days_pending (pending entries only).
- **Result in numbers:** 14 against 16.
- **Tool note:** `page_totals` (orders, order_value, commission, pending_commission, by_status) for the page only, with a pointer to the totals tool.
- **Notes and open points:** IN-C5, IN-C7.

### `get_influencer_commission_totals` (new)
- **Reason:** "how much commission did I earn this month, how much is pending, which campaign or farmer pays most" cannot be answered from one page of 25; the route gives no totals (IN-C7).
- **Endpoint and inputs:** `GET /campaigns/my/orders` read page by page (100 per page, up to 20 pages, the note says when the cap is hit). Inputs: campaign_id, partner_id, commission_status_id, order_status, from_date, to_date (all sent to the backend, so they filter exactly).
- **Added (all computed):** orders, order_value, avg_order_value, commission, avg_commission_per_order, commission_pct_of_value, pending_commission, approved_commission, rejected_commission, by_commission_status, by_order_status, pending (orders, oldest_days, avg_days_waiting), by_month, by_campaign (top 10), by_product (top 10), by_farmer (top 10, names only), scope.
- **Tool note:** `scan` (orders_read, orders_matching, complete, warning).

## 6. Questions mapped

| Question | Status | Tool |
|---|---|---|
| Which campaigns am I in? Which are live? | Tool | `list_influencer_my_campaigns` (live_only) |
| Which campaigns end this week? | Compute | `list_influencer_my_campaigns` (ending_within_days) |
| How many campaigns am I in, how many live? | Compute | `get_influencer_campaign_summary` |
| Which campaign earned me the most? | Compute | `list_influencer_my_campaigns` (sort_by commission), note totals |
| Which campaign has no orders yet? | Compute | note `campaigns_with_no_orders`, rows with orders 0 |
| What new campaigns can I join? Any live ones? | Tool | `list_influencer_new_campaigns` (live_only) |
| Who are my campaign partners and which pays most? | Compute | `list_influencer_campaign_partners` |
| Show the products and links of campaign X | Tool | `get_influencer_campaign_detail` |
| Did I join campaign X? | Combine | `get_influencer_campaign_detail` (joined) |
| Give me my referral links, which gets most clicks, how many clicks in all? | Compute | `list_influencer_referral_links` |
| What is my link for product P, can I promote it now? | Tool | `get_influencer_product_referral_links` |
| Which orders earned me commission? Show pending ones | Tool | `list_influencer_campaign_orders` |
| How much commission did I earn this month / is pending / approved? | Compute | `get_influencer_commission_totals` |
| Which farmer orders most through my links? | Compute | `get_influencer_commission_totals` (by_farmer) |
| Commission by month, campaign, product | Compute | `get_influencer_commission_totals` |
| How long has my oldest commission waited? | Compute | `get_influencer_commission_totals` (pending.oldest_days) |
| Partner name of a new campaign | Gap | the route sends only partner_id (IN-C3) |
| Join a campaign | Skipped | write |
| Download my campaigns or QR code | Skipped | file |

## 7. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| IN-C1 | `GET /campaigns/my/{campaign_id}` (`get_campaign_detail_for_influencer`, campaign_service.py about line 657) serves any published (non-draft) campaign to any influencer, joined or not, including its partner's targeted revenue and document link | Medium | Open | Tool drops those fields and adds `joined` from the joined list |
| IN-C2 | `/my/joined`, `/my/joined-partners`, `/my/referral-links` have no paging or total, and `list_my_joined_campaigns` runs about six queries per campaign (campaign, partner, links, products, tier, stats) | Medium | Open | Tools read the whole reply and page here; slow for a large account |
| IN-C3 | `/my/new` rows have `partner_id` but no partner name; the list includes campaigns past their end date (status ACT, effective status Expired); no search or live filter | Medium | Open | Tool filters by name, live and open itself and names the id only |
| IN-C4 | `/my/joined-partners` sends each partner's email and mobile | Medium | Open | Dropped by the field list; the trimmer would not mask them |
| IN-C5 | `/my/orders` rows carry the caller's own `influencer_id` and `influencer_name`, and sort_by accepts internal columns; the limit cap is 200 where others cap at 100 | Low | Open | Fields dropped |
| IN-C6 | `product_url` equals `referral_url` in the joined, detail and by-product routes | Low | Open | Duplicate dropped |
| IN-C7 | `/my/orders` has no totals (commission sum, status split), so every total needs all pages | Medium | Open | `get_influencer_commission_totals` reads every page (cap 20 pages of 100, says when hit) |
| IN-C8 | The by-product route is camelCase, every other campaign route is snake_case | Low | Open | Field list handles both spellings by tool |
| IN-C9 | The campaign detail response has no "joined" flag | Medium | Open | Tool derives it from the joined list (None if that read fails) |

## 8. Checklist

- [x] Every tool has a field list; every removed field is listed above.
- [x] List tools ask for 25 rows when no limit is given; totals tools read every page and say when the cap is hit.
- [x] No phone, email, PAN, GST, Aadhaar, bank, OTP or PIN in any output (asserted in the tests); free text masked.
- [x] No route taking a caller-supplied id without an ownership check (all through `_influencer_svc`).
- [x] Odd shapes (list, None, text, 500) do not raise (`test_odd_shapes_do_not_raise`).
- [x] Rows file `tools-md-rows.md` written with real field lists.

## 9. Offline question check

`tests/tools/influencer/test_influencer_campaigns.py`: 19 tests against a fake backend with made-up data (5 joined campaigns, 130 new ones, 60 links, 230 attributed orders, 3 pages). Each total is compared with a sum worked out in plain code: joined totals, partner figures, link clicks and shares, commission by status, month, order status, campaign and farmer, pending age, filters sent to the backend, the 20-page cap warning. No WRONG found. Partial: the partner name of a new campaign (gap IN-C3).
