# Farmer catalog (no menu code: `frmcatalog`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Farmers have no menu modules (`@farmer_tool(roles=("Farmer",))`). Helper: `ai-layer/tools/farmer/catalog/metrics.py`. Tests: `ai-layer/tests/tools/farmer/test_farmer_catalog.py` (+ `farmer_catalog_fixture.py`). Dealer twin for the field-list idea: `tasks/2026-12-01/dealer-catalog-dlr005/`.

## 1. Goal and scope

Answer what a farmer asks while browsing: which product for which crop, what does it cost and who sells it cheapest or nearest, how do I use it, what do other farmers say. Prices belong to retailers (each retailer has its own MRP, price and discount), so the tools work out the cheapest, nearest and price range over every retailer. **Out:** the POST catalogue search (`/products/by-type`), the home dashboard payload, product views logged by `/products/mobile/{sku}`, wishlist and cart, all writes (review submit/edit, photo upload), partner and admin catalogue routes.

## 2. Base endpoint

`{BASE}/api/v1/` + `products` (product_service), `cart/retailers`, `categories`, `crops`, `reviews`. Header `Authorization: Bearer <token>`. All are global master data, no tenant scope.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Search, suggestions | `GET /products/suggestions` (query, category_id, brand_id, crop_id, source, latitude, longitude, limit up to 20) | Tool (`search_farmer_products`; latitude and longitude are new inputs) |
| Product page | `GET /products/public/{sku_id}` (latitude, longitude) | Tool (`get_farmer_product_details`) |
| Retailer picker | `GET /cart/retailers/{sku_id}` (latitude, longitude) | Tool (`list_retailers_selling_product`) |
| Category picker | `GET /categories/tree` | Tool (`list_farmer_product_categories`) |
| Crop picker | `GET /crops/` (search, crop_category_id, is_active, skip, limit up to 200) | Tool (`list_farmer_crops`) |
| Crop groups | `GET /crops/categories` | Tool, new (`list_farmer_crop_categories`) |
| Reviews | `GET /reviews/products/{sku_id}` (skip, limit up to 100) | Tool (`list_farmer_product_reviews`) |
| Single crop | `GET /crops/{crop_id}` | Skipped (the list gives the same row) |
| Category list and lookups | `GET /categories/`, `/roots`, `/types`, `/next-id` | Skipped (admin pickers; the tree has everything) |
| Catalogue search | `POST /products/by-type`, `/products/dashboard`, `GET /products/mobile/{sku_id}` | Skipped (POST, huge payload, logs a view) |
| Review write | `POST/PUT /reviews/order-items/{id}`, `POST /reviews/upload-photo` | Skipped (writes) |
| My review | `GET /reviews/order-items/{id}` | Skipped (needs an order item id; belongs to orders) |

## 4. Tools before the rework (6)

`search_farmer_products`, `get_farmer_product_details`, `list_retailers_selling_product`, `list_farmer_product_categories`, `list_farmer_crops`, `list_farmer_product_reviews`. None had a field list: a search card (35 fields with ids, image and document links, retailer and mapping ids) and the whole nested product page (about 36 blocks plus a `meta` copy of about 90 fields, with retailer phone and email, partner legal name and tax codes) went to the model. Reviews went whole with buyer ids and order ids. Nothing was worked out: no cheapest retailer, no price range, no rating breakdown, no cap warning.

## 5. Tool by tool

### `search_farmer_products`
- **Endpoint and inputs:** `GET /products/suggestions`. Inputs: query, category_id, brand_id, crop_id, source, limit (1 to 20; **20 when not given**, the backend default was 10), **new:** latitude, longitude (so the price is the nearest retailer's, the backend uses the profile location otherwise). Not exposed: `sku_id` (excludes one product from "similar").
- **Total fields from the backend:** 35 per product card (plus `score`); the list also holds phrase rows (`type: query`) with 3 fields.
- **Kept (19, renamed):** sku_id, name, brand, product_type, form, target_crops, description (short, phone numbers masked), pack_size, price_per, mrp (standardPrice), price (finalPrice), offer_active, featured, retailer_name, retailer_distance_km, category_id, brand_id, crop_id, discount_pct.
- **Removed (not added):** ids of no use to a farmer (itemCode, subcategoryId, packSizeId, uomId, salesUomId, parentId = partner id, retailerId, retailerPriceMappingId), links (imageUrl, documentUrl), always empty here (packSizeValue, packSizeUomId, packSizeUomName and offerFrom/offerTo for retailer-priced cards), internal flags and ordering (isPublished, featureProductsOrder, score), the farmer's own recent search phrases (`type: query` rows).
- **Added after processing:** `you_save` (MRP minus price), `discount_pct` recomputed from the two prices; note `search`: products_returned, cheapest_in_results, price_range, with_offer, search_phrases_dropped, may_be_more, paging.
- **Result in numbers:** 19 kept or added, against 35.
- **Tool note:** the route has no total and no next page, so a full page sets `may_be_more` and says to narrow the search.
- **Notes and open points:** FC1 (the route writes search history and a behaviour profile), FC2 (no total).

### `get_farmer_product_details`
- **Endpoint and inputs:** `GET /products/public/{sku_id}`. Inputs: sku_id (required), latitude, longitude.
- **Total fields from the backend:** 36 top-level blocks and keys; the `meta` block repeats the product card and the detail columns (about 90 fields); each retailer has 19; each review 14.
- **Kept (about 45):** sku_id, name, brand, category, crop, target_crops, pack_size, price_per, mrp, price, discount_pct, offer_active, offer_ends, in_stock, stock_label, available_qty, rating, review_count, short_description, description (long, cut at 1,500 characters), how_to_use, dosage, when_to_use, application_method, composition, problem_solved, pests_diseases, key_features, storage, region_suitability, limitations, safety, compatibility, approvals, disclaimer, sold_by (partner name), retailer_count, the five closest or cheapest retailers (name, city, state, distance, price, MRP, discount, is_cheapest), the latest three reviews (rating, text, reviewer, date) and five related products (id, name, price, pack size).
- **Removed (not added):** media and every image, video and document link; the `meta` duplicate; productHeader/pricing/taxonomy duplicates; ids (brand, partner, category, crop, UOM, pack size, retailer, mapping, review, order, buyer); the partner's code, legal name, entity and industry type; tax and ERP codes (hsnCode, gstCode, sapMaterialCode, gstRate); weights and dimensions; share percentage, farmerAddress, pricingMetadata, approval status, catalog source; wishlist and cart blocks (the farmer's own state, no tool for it); FPO-only blocks (bulkPricing, dealers); the full retailer contact details, coordinates and addresses; smartFarmingProducts (second related list).
- **Added after processing:** you_save, discount_pct, offer_ends (date), cheapest_retailer, nearest_retailer, price_range (lowest, highest, spread, average) over the retailers the page lists.
- **Result in numbers:** about 45 against about 125 (36 blocks and the 90-field meta).
- **Tool note:** the page lists only the nearest or cheapest few retailers (`retailerTotalCount` has the real count); the note points to `list_retailers_selling_product` for all.
- **Notes and open points:** FC3 (the public route has no login, so wishlist and cart flags are always empty and the price is the guest price, the same retailer-priced figure a farmer sees), FC4 (price range here is over the listed retailers only).

### `list_retailers_selling_product`
- **Endpoint and inputs:** `GET /cart/retailers/{sku_id}`. Inputs: sku_id, latitude, longitude, **new:** place (text match on city, state, pincode, address), max_price, limit (default 25, at most 100).
- **Total fields from the backend:** 18 per retailer (plus a `pricing` object of 6 and `lowestPrice`).
- **Kept (14):** retailer_name, address (the shop's business address), city, state, postal_code, distance_km, min_order_qty, mrp, price, discount_pct, gst, offer_active, is_cheapest; plus you_save.
- **Removed (not added):** retailerId, retailerPriceMappingId (ids); addressLine1, addressLine2 (inside the full address); contactMobile, contactEmail (the shop's phone and email are not exposed: a gap if farmers ask for a number, see FC5); latitude, longitude; discountAmount (= MRP minus price).
- **Added after processing:** you_save; note `retailers`: retailers_total (every retailer, the route has no paging), cheapest, nearest, price_range (lowest, highest, spread, average), retailers_with_offer, place_filter and max_price_filter with retailers_matching and cheapest_matching, retailers_shown.
- **Result in numbers:** 14 against 18 plus 7 nested.
- **Tool note:** all totals are over every retailer, then the rows are filtered and cut.
- **Notes and open points:** none beyond FC5.

### `list_farmer_product_categories`
- **Endpoint and inputs:** `GET /categories/tree`. No inputs.
- **Total fields from the backend:** 12 per node (11 plus `children`).
- **Kept (6):** category_id, name, type, description (cut at 160), gst_pct, children (nested, slimmed the same way).
- **Removed (not added):** parent_category_id (the nesting shows it), category_image, status (the tree has only active ones), created_date, sub_category_count and product_count (always 0 in the tree).
- **Added after processing:** note `categories`: top_level names, top_level_count, all_levels_count.
- **Result in numbers:** 6 against 12.
- **Notes and open points:** FC6 (the tree has no product counts, so "which category has most products" is a gap).

### `list_farmer_crops`
- **Endpoint and inputs:** `GET /crops/`. Inputs: search, crop_category_id, skip, limit (25 when not given, at most 200). **Always sent:** `is_active=true` (the backend returns inactive crops when it is left out). Not exposed: is_active.
- **Total fields from the backend:** 10 per crop.
- **Kept (7):** crop_id, name, crop_category, crop_category_id, scientific_name, growing_season, description (cut at 200).
- **Removed (not added):** isActive (always true now), createdAt, updatedAt.
- **Added after processing:** note `crops.on_this_page_by_season`; the backend's `total` stays in `rows_total`.
- **Result in numbers:** 7 against 10.
- **Notes and open points:** FC7 (inactive crops are returned unless asked otherwise).

### `list_farmer_product_reviews`
- **Endpoint and inputs:** `GET /reviews/products/{sku_id}`. Inputs: sku_id, **new:** stars (1 to 5), with_text, skip, limit (10 shown when not given, at most 100). The tool reads every page itself (100 a page, at most 10 pages, so 1,000 reviews).
- **Total fields from the backend:** 14 per review; 4 on the wrapper (reviews, total, averageRating, reviewCount).
- **Kept (5 per review):** rating, review_text (phone numbers masked, cut at 500), reviewer (name), date, has_photos.
- **Removed (not added):** reviewId, orderId, orderItemId, skuId, buyerUserId, sellerType, sellerDealerId, sellerPartnerId, sellerId (ids and which seller), photoUrls (links; only the flag stays), updatedAt.
- **Added after processing:** average_rating, review_count, reviews_read, rating_breakdown (5 to 1 stars), rating_breakdown_pct, positive_pct (4 to 5), negative_pct (1 to 2), reviews_with_text, reviews_with_photos, latest_review_date, reviews_matching and reviews_shown for the filter.
- **Result in numbers:** 5 per review plus 13 totals, against 14 per review.
- **Tool note:** `scan` says how many reviews were read of how many, and warns when the 1,000 cap is hit.
- **Notes and open points:** FC8 (reviews are per product SKU and show every seller's reviews together).

## 6. New tools

### `list_farmer_crop_categories`
- **Reason:** the crop tool filters by `crop_category_id`, and "what kinds of crops are there" had no answer. The backend route already exists and returns the count per group.
- **Endpoint and inputs:** `GET /crops/categories`. No inputs.
- **Total fields from the backend:** 3 per group. **Kept:** all 3 (category_id, name, crop_count). **Removed:** none.
- **Added:** note `crop_categories`: categories, crops_in_all.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| Which fertilizer for paddy? Show urea products | Tool | search_farmer_products (crop_id from list_farmer_crops, or query) |
| Which of these is cheapest? What is the price range? | Compute | search note: cheapest_in_results, price_range |
| Which products have an offer? How much do I save? | Compute | offer_active, you_save, discount_pct |
| Are there more than 20 products? | Gap | the route has no total; the note says may_be_more |
| Tell me about this product / how do I use it / dosage / storage | Tool | get_farmer_product_details |
| Is it in stock? | Tool | in_stock, available_qty |
| Where can I buy it and at what price? | Tool | list_retailers_selling_product |
| Who sells it cheapest? Who is nearest? | Compute | note: cheapest, nearest |
| Who sells it near Nashik, under 320 rupees? | Compute | place, max_price |
| How many shops sell it? | Compute | retailers_total |
| Is it any good? How many gave 1 star? Any bad reviews? | Compute | list_farmer_product_reviews |
| Show reviews with text, only 5-star | Tool | stars, with_text |
| What kinds of products / crops are there? | Tool | list_farmer_product_categories, list_farmer_crop_categories |
| What is the crop id for paddy? Which crops grow in Rabi? | Tool | list_farmer_crops (search; by season in the note) |
| Give me the shop's phone number | Skipped | contact details are not exposed (FC5) |
| Add it to my cart / write a review | Skipped | writes |
| Which category has the most products? | Gap | the tree has no counts (FC6) |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| FC1 | `GET /products/suggestions` writes on a read: it stores the search phrase and updates the farmer's behaviour profile every call, and mixes the farmer's recent search phrases into the product list. | Medium | Open | Phrase rows are dropped; the write cannot be avoided. |
| FC2 | The same route returns at most 20 cards, with no total and no paging. | Medium | Open | Default 20, `may_be_more` in the note. |
| FC3 | `/products/public/{sku_id}` is open (no login) and runs with `org_type` empty, so cart and wishlist flags are always empty and a farmer's saved location is not used for distance. | Low | To verify | Latitude and longitude inputs are offered. |
| FC4 | The product page lists only the nearest few retailers (`NEARBY_RETAILER_LIMIT`), so its price range is partial. | Low | Open | The note points to the retailer tool. |
| FC5 | Retailer phone, email and GPS are in the retailer payloads; farmers may want a phone number. | Low | Open | Not exposed; a decision for the lead. |
| FC6 | `/categories/tree` returns `product_count` and `sub_category_count` as 0 for every node. | Low | Open | Dropped. |
| FC7 | `/crops/` returns inactive crops when `is_active` is left out. | Low | Open | The tool always sends `is_active=true`. |
| FC8 | The retailer route and the product page each re-implement the retailer query (two copies, `cart_service/service.py` and `retailer_locator_service.py`) with different limits. | Low | Open | Both are read through their own tool. |

## 9. Checklist and result

- [x] All 6 tools reworked and 1 added; no ids, links, phone numbers or emails in the answers (asserted in the tests).
- [x] Totals over every retailer and every review (paged inside the tool, the cap is reported).
- [x] Offline check with a fake backend, expected values from plain code: `tests/tools/farmer/test_farmer_catalog.py`, 14 tests passed.
- [x] Odd shapes (empty list, text, wrong types, 500) do not raise.
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
