# FPO catalog (no menu code: `fpocatalog`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. FPOs have no menu modules (`@fpo_tool(roles=("Fpo", "FPO"))`). Code: `ai-layer/tools/fpo/catalog/tools.py`, helper `ai-layer/tools/fpo/catalog/metrics.py` (reuses small readers and the crop figures of `tools/farmer/catalog/metrics.py` and `plain_text` of `farmer_learn_metrics.py`, imported, not changed). Tests: `ai-layer/tests/tools/fpo/test_fpo_catalog.py` (+ `fpo_catalog_fixture.py`). Twin: `tasks/2026-12-04/farmer-catalog-frmcatalog/`, but the pricing is different (below).

## 1. Goal and scope

Answer what an FPO asks while browsing: what can we buy, at what price and per what unit, who supplies it, is it in stock, any offers, which brands and suppliers exist. **Out:** the POST catalogue search (`/products/by-type`, a gap), the weather, suggestions and nearest-dealer routes (location based), admin catalogue routes, brand, UOM, pack and status masters (partner and admin roles only), cart and wishlist (shopping state), reviews beyond the three the product page carries.

## 2. Base endpoint

`{BASE}/api/v1/` + `products` (product_service) and `crops` (crop_service). Header `Authorization: Bearer <token>`.

What differs from the farmer (read in `product_service/router.py`, `pricing_service.py`, `b2c_pricing.py`, `dashboard_service.py`, `product_detail_service.py`, `retailer_locator_service.py`, verified, not assumed):
- **No retailers, ever.** An FPO "buys directly from Partners, not through the Retailer network": the detail page returns an empty `retailers` list and the dashboard's nearest-retailer shelf is empty.
- **Two buying tiers.** `resolve_catalog_org_type`: a **verified** FPO (`fpo_details.verification_status == APPROVED`) is served the Partner's catalogue and keeps the Partner's catalogue price; an FPO **not yet verified** is served `FPO_DEALER`: Dealer products, Dealer price (the dealer's mapping `dealer_price`), Dealer stock and a `dealers` list on the product page (seller picker, nearest or cheapest first, at most 3 rows with the real count in `dealerTotalCount`).
- **Bulk units.** Prices are restated per sales unit (for example per tonne) when a product has a sales UOM (`_apply_fpo_bulk_price`, `_bulk_pricing_block`: multiplier is the ratio of the two UOM conversion factors); the per-pack price stays as `unitPrice`. The product page carries a `bulkPricing` block (applicable or a reason, sales and pack unit, ratio, bulk price and MRP, GST percent).
- **Offers.** For a verified FPO the offer window is the Partner's (`percentage_offer`, `offer_from`, `offer_to`).
- **Which routes accept an FPO.** `/products/dashboard`, `/products/filter-options`, `/products/mobile/{sku_id}`, `/products/by-type` (POST). `GET /products/` and `/products/{sku_id}` list only partner and admin roles (an FPO is refused); `/products/public/{sku_id}` has no login and prices as a guest (end-user retailer price), so it is wrong for an FPO.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Catalogue home | `GET /products/dashboard` (latitude, longitude, parent_id, six rail limits up to 50) | Tool `get_fpo_catalog_home` (partner_id, rows_per_rail new; coordinates not exposed: the backend falls back to the profile location) |
| Filter sidebar | `GET /products/filter-options` | Tool `get_fpo_product_filter_options` |
| Product page | `GET /products/mobile/{sku_id}` (latitude, longitude) | Tool `get_fpo_product_details` |
| Crop picker | `GET /crops/` (search, crop_category_id, is_active, skip, limit up to 200) | Tool `list_fpo_crops` |
| Catalogue search | `POST /products/by-type` | Skipped: a POST (gap, see FPO-C5) |
| Search suggestions | `GET /products/suggestions` | Skipped (writes search history, location priced for retailers) |
| Nearest dealers | `GET /products/mobile/nearest-retailers-haversine` | Skipped (location based; empty for a verified FPO) |
| Dashboard count | `GET /products/dashboard-count` | Skipped (the home gives the same) |
| Product list | `GET /products/`, `/products/{sku_id}` | Skipped (the backend refuses an FPO) |
| Guest page | `GET /products/public/{sku_id}` | Skipped (guest price, wrong for an FPO) |
| Weather | `GET /products/weather` | Skipped (not a catalogue question) |
| Category tree, crop groups, reviews | `/categories/tree`, `/crops/categories`, `/reviews/products/{sku_id}` | Skipped for now (the farmer has tools; the filter options already carry the category counts) |
| Admin and write routes | brands, UOMs, packs, statuses, admin-catalog, for-partner, uploads, create | Skipped |

## 4. Tools before the rework (4)

`get_fpo_catalog_home`, `get_fpo_product_filter_options`, `get_fpo_product_details`, `list_fpo_crops`. None had a field list: the home returned six rails of 50 raw cards (about 45 fields each with ids, image links, wishlist and cart flags), the product page returned the nested payload plus a copy of the whole product (`meta`, about 90 fields) with, for an unverified FPO, the dealers' phone numbers, emails and GPS points, and crops were the raw rows with the backend default of 10.

## 5. Tool by tool

### `get_fpo_catalog_home`
- **Endpoint and inputs:** `GET /products/dashboard`. Inputs: **new:** partner_id (the backend `parent_id`, one supplier only), rows_per_rail (1 to 50, 10 when not given). The tool asks the backend for the maximum 50 in every rail so the figures are over every card the route can send. Not exposed: latitude, longitude, the per-rail limits, the campaign rail (always empty for an FPO).
- **Total fields from the backend:** 14 top-level keys (six card rails, the empty nearest-retailer shelf, categories, crops, partners, three poster links); about 45 per card, 4 per category, 4 per crop, 8 per partner.
- **Kept (22 per card):** sku_id, name, brand, category, crop, target_crops, partner_name, description (short, masked, 200 characters), pack_size, price_per, mrp, price, unit_price, discount_pct, you_save, offer_active, featured, in_stock, available_qty, rating, review_count, dealer_name. Rails kept: best_sellers, todays_offers, recommended, recently_viewed, growth_promoters. Lists: categories (category_id, name, type), crops (crop_id, name), suppliers (partner_id, name, partner_code, discount_pct).
- **Removed (not added):** ids (SKU is kept; item code, subcategory, brand, pack size, UOM, parent, dealer and mapping ids), image and document links, partner legal details (legal entity name, entity type, industry type), the wishlist and cart flags and quantities (the FPO's own shopping state), retailer fields (always null), dealer distance, offer window dates, selling price (equals price), the empty campaign and nearest-retailer shelves, poster links.
- **Added after processing:** you_save, discount_pct recomputed from price and MRP; `catalogue_summary` with, per rail, products, shown, may_be_more (a rail at 50 may hold more), cheapest, price_range, with_offer, best_discount_pct, in_stock, out_of_stock; list sizes; `buying_from` (Partner or Dealer, from whether the cards name a dealer); distinct_products_shown.
- **Result in numbers:** 22 against about 45 per card.
- **Tool note:** says that only the first `rows_per_rail` of each rail are listed while the summary counts every card (at most 50 per rail).
- **Notes and open points:** FPO-C3, FPO-C6, FPO-C7.

### `get_fpo_product_filter_options`
- **Endpoint and inputs:** `GET /products/filter-options`. No inputs.
- **Total fields from the backend:** 5 blocks (categories, crops, brands, partners, priceRange), 3 fields per option.
- **Kept:** categories, crops, brands, suppliers (id, name, products), price_range (lowest, highest).
- **Removed (not added):** none beyond renaming (`count` is products, `partners` is suppliers).
- **Added after processing:** options sorted biggest first; `totals` (products in the catalogue, categories, crops, brands, suppliers, biggest category, biggest brand, biggest crop). Products total is the sum of the category counts (a product has one category).
- **Result in numbers:** 6 blocks against 5.
- **Notes and open points:** FPO-C1 (the price range is per pack, not per bulk unit).

### `get_fpo_product_details`
- **Endpoint and inputs:** `GET /products/mobile/{sku_id}`. Input: sku_id. Not exposed: latitude, longitude.
- **Total fields from the backend:** about 38 blocks and keys, a `meta` copy of about 90 fields, per dealer 22, per review 14, per related card about 45.
- **Kept (about 55):** sku_id, name, brand, category, crop, target_crops, sold_by (the Partner's name), buying_from, pack_size, price_per (the unit the price is quoted in), mrp, price, unit_price, pack_price_label, discount_pct, you_save, offer_active, offer_ends, bulk (applicable, reason, sales_unit, pack_unit, pack_to_bulk_ratio, bulk_price, bulk_mrp, price_per, gst_pct), in_stock, stock_label, available_qty, rating, review_count, the description and the twelve use and safety texts (plain text, 600 characters each), dealer_count, cheapest_dealer, nearest_dealer, price_range, dealers (name, city, state, distance, minimum order, stock, price, MRP, discount, is_cheapest; five at most), recent_reviews (rating, text, first name, date; three), related_products (five).
- **Removed (not added):** media and every link; the `meta` duplicate and productHeader/pricing/taxonomy duplicates; ids (brand, partner, category, crop, UOM, pack size, dealer, mapping, review, buyer); the Partner's code, legal name, entity and industry type; tax and ERP codes (HSN, GST code, SAP code); weights and dimensions; the dealers' **phone, email, street address and GPS point**; retailer blocks (always empty for an FPO); wishlist and cart state.
- **Added after processing:** you_save, discount_pct, pack_price_label, buying_from, offer_ends (date), cheapest and nearest dealer, dealer price range (lowest, highest, spread). Descriptions are converted from HTML to plain text.
- **Result in numbers:** about 55 against about 130.
- **Notes and open points:** FPO-C2 (the route logs a product view), FPO-C4 (dealer contacts reach an FPO), FPO-C7.

### `list_fpo_crops`
- **Endpoint and inputs:** `GET /crops/`. Inputs: search, crop_category_id, skip, limit (1 to 200, **25 when not given**; was 10), `is_active=true` is always sent. 
- **Total fields from the backend:** 9 per row.
- **Kept (7):** crop_id, name, crop_category, crop_category_id, scientific_name, growing_season, description (200 characters).
- **Removed (not added):** image link, is_active and audit fields.
- **Added after processing:** note `crops.on_this_page_by_season`.
- **Result in numbers:** 7 against 9.

## 6. New tools

None. Retailer tools do not apply to an FPO. A catalogue search tool is a gap until a read-only POST helper exists in `_base.py` (FPO-C5).

## 7. Questions

| # | Question | Tool | Status | Check |
|---|---|---|---|---|
| 1 | What products can we buy? | `get_fpo_catalog_home` | Tool | rails slim, no ids or links |
| 2 | Any offers today? Which has the best discount? | `get_fpo_catalog_home` todays_offers, best_discount_pct | Compute | equals plain max over the cards |
| 3 | What is the cheapest product on the home page and the price range? | `get_fpo_catalog_home` catalogue_summary | Compute | cheapest and range equal plain min and max |
| 4 | Is it a partner or a dealer we are buying from? | `get_fpo_catalog_home` buying_from | Compute | inferred from dealer names |
| 5 | Products of one supplier only | `get_fpo_catalog_home` partner_id | Tool | reaches the backend as parent_id |
| 6 | How many products are in the catalogue, and by brand, category, crop? | `get_fpo_product_filter_options` | Compute | total equals the sum of the category counts |
| 7 | Which supplier has the most products? | `get_fpo_product_filter_options` | Tool | biggest first |
| 8 | What is the price of this product per tonne, and per bag? | `get_fpo_product_details` price, unit_price, bulk | Tool | bulk block equals the fixture |
| 9 | How do I use it and what dose? | `get_fpo_product_details` | Tool | plain text |
| 10 | Is it in stock, and which dealer is cheapest or nearest? (unverified FPO) | `get_fpo_product_details` | Compute | cheapest, nearest, range equal plain min, min, spread; no contacts |
| 11 | Which crops are listed? Crop id for paddy | `list_fpo_crops` | Tool | active only, 25 rows |
| 12 | Search products by name or crop | none | Gap | the search is a POST |
| 13 | Where is the nearest shop or dealer and its phone? | none | Gap (skipped) | location based; dealer phones are not exposed |
| 14 | Put it in my cart | none | Skipped (write) | out of scope |

Result of the offline check (`tests/tools/fpo/test_fpo_catalog.py`, 9 tests, a verified and an unverified backend): no WRONG after one fix (HTML in the product description was not converted; now plain text).

## 8. Backend fixes

| ID | Problem | Where | Impact | Status | What the AI layer does today |
|---|---|---|---|---|---|
| FPO-C1 | The filter-options price range is the Partner's per-pack `standard_price` for a verified FPO, while the home and the product page quote bulk-unit prices; the two disagree on scale | `catalog_search_service.get_filter_options` | Medium | Open | the tool labels it per pack |
| FPO-C2 | `GET /products/mobile/{sku_id}` writes a product-view row (`log_product_view`); a GET with a side effect. The public route cannot replace it because it prices as a guest | `router.get_product_details` | Medium | Open | the tool still calls it (only route with the FPO price); each call adds a view to the FPO's recently-viewed rail |
| FPO-C3 | The dashboard has no totals and no paging; every rail stops at 50 | `get_dashboard_data` | Medium | Open | the tool asks for 50, counts the cards and sets `may_be_more` |
| FPO-C4 | The product page sends each dealer's mobile, email and GPS point to an FPO | `_load_dealers_info` | Medium | Open | dropped by the field list; the lead should decide whether the FPO portal is meant to show them |
| FPO-C5 | The catalogue search is `POST /products/by-type`; no read-only POST helper exists | AI layer | Medium | Open | gap |
| FPO-C6 | Verified-FPO dashboards still run the campaign and nearest-retailer queries and send empty rails | `get_dashboard_data` | Low | Open | dropped |
| FPO-C7 | No route tells the caller whether the FPO is verified; the tool infers it from dealer names on the cards | `resolve_catalog_org_type` | Low | To verify | inferred as `buying_from` |

## 9. Checklist

- [x] Endpoints collected; FPO scoping and pricing read in the backend (no retailers, two tiers, bulk units)
- [x] Field counts, kept and removed lists written for every tool
- [x] No new tool; search gap recorded
- [x] Privacy: dealer phone, email, address and GPS dropped; partner legal details dropped
- [x] Tests: `tests/tools/fpo/test_fpo_catalog.py` 9 passed; `test_core.py`, `test_new_reads.py` pass
- [x] `tools-md-rows.md` written; `tools/fpo/TOOLS.md` not edited
- [ ] Not committed (by instruction)
