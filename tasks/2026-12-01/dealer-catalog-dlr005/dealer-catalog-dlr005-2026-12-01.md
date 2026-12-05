# Dealer catalog (DLR005), 2026-12-01

Method: `tasks/MODULE_WORKFLOW.md`. Handoff: `tasks/DEALER_PORTAL_HANDOFF.md` (wave 2). Partner counterpart (concept only, different routes): `tasks/2026-12-01/partner-catalog-prt003/`.

## 1. Goal and scope

The dealer's own read-only catalog: the products its parent (the partner, or another parent) mapped to it, what it pays for them, the MRP, and the farmer (end-user) price when one is set. Every question about categories, a product, a margin or a missing price is answered with worked-out figures, and a totals tool reads every page.

In: the three existing reads and one new totals tool. Out (Skipped): all writes (set farmer price, bulk update, mapping), the non-partner catalog and brand-request routes (scoping not checked), the per-partner product route (takes a partner id from the caller), the products-in-one-category route (the flat list does the same with a filter).

## 2. Base endpoint

`{backend}/api/v1/dealers/...` (dealer_service mounted at `/dealers`), header `Authorization: Bearer <user token>`. `{org_id}` is filled from the login, never from the model.

## 3. Backend endpoints of the module

| Method and path | Screen | Status |
|---|---|---|
| GET `/dealers/{dealer_id}/my-catalog` | Catalog Management: category cards | Tool `list_my_catalog_categories` |
| GET `/dealers/{dealer_id}/my-catalog-products` | Catalog Management: flat product list | Tool `list_my_catalog_products`, `get_my_catalog_totals` |
| GET `/dealers/{dealer_id}/end-user-price` | Farmer prices (retailer screen) | Tool `list_my_end_user_prices` (retailer-only in the backend, DC1) |
| GET `/dealers/{dealer_id}/my-catalog/{category_id}/products` | Category drill-down | Skipped: the flat list filters by category |
| GET `/dealers/{dealer_id}/partners/{partner_id}/products` | Per-partner products | Skipped: caller-supplied partner id |
| GET `/dealers/{dealer_id}/my-catalog-non-partner-products` | Non-partner catalog | Skipped: scoping not checked |
| PUT `/dealers/{dealer_id}/end-user-price/{mapping_id}` and the bulk update | Set a price | Skipped: write |

## 4. Tools before the rework

| Tool | Endpoint | Problem |
|---|---|---|
| `list_my_catalog_categories` | `my-catalog` | Returned the raw `{catalogs: [...]}` with no total or share. |
| `list_my_catalog_products` | `my-catalog-products` | The answer is `{categories, sub_categories, products, total}`, a shape the trimmer does not see as a list, so nothing was cut and every product row (with `sku_id`, `mapping_id`, `product_code`, `image_url`) went to the model; the backend page is 20 with no upper limit. |
| `list_my_end_user_prices` | `end-user-price` | Rows had ids and an image link, no margin; always 403 for a dealer (DC1). |

## 5. Tool by tool

### `list_my_catalog_categories` (reworked)
- **Endpoint and inputs:** `GET /dealers/{org_id}/my-catalog`. No inputs.
- **Total fields from the backend:** 4 per category card.
- **Kept:** category_id, category_name, sub_category_count, product_count.
- **Removed:** none.
- **Added:** `share_pct` per category (its products over all products in the cards); at the top level `category_count`, `product_count`, `sub_category_count`. Sorted biggest first.
- **Result in numbers:** 4 kept + 1 added per card, 4 + 3 = 7 against 4.
- **Tool note:** `definitions`.
- **Notes:** a product with no category is in no card, so `product_count` can be lower than the product list total (DC4). `sub_category_count` adds the per-category counts: a sub-category shared by two categories would count twice (it cannot today).

### `list_my_catalog_products` (reworked)
- **Endpoint and inputs:** `GET /dealers/{org_id}/my-catalog-products`. Inputs: category_id, subcategory_id, search, skip, limit (25 when none; the backend's 20 and no maximum), and new `only` (not_priced, priced, pending, attention). Not exposed: nothing (the route has no other input).
- **Total fields from the backend:** 19 per product; the page also has `categories` and `sub_categories` (2 fields each) and `total`.
- **Kept:** sku_code, product_name, brand_name, category_id, category_name, sub_category_id, sub_category_name, mrp, gst_percentage, discount_pct, is_mapped, is_pending, end_user_selling_price, end_user_discount_percentage (14); the category and sub-category lists (category_id, name); total.
- **Removed (not added):**
  - internal ids: sku_id, mapping_id;
  - duplicates: product_code (the SKU code is kept), dsp (renamed `buying_price`);
  - image link: image_url (replaced by `has_image`).
- **Added:** `buying_price` (what the parent charges: the backend's `dsp`), `margin_on_mrp_pct`, `farmer_price_set`, `farmer_margin_pct`, `farmer_price_above_mrp`, `farmer_price_below_buying`, `buying_above_mrp`, `has_image`, `attention` (list of what needs fixing).
- **Result in numbers:** 14 kept + 9 added = 23 per row, against 19 from the backend.
- **Tool note:** `page_totals` (products, pending mapping, with and without a farmer price, needing attention, by category, average margin) for the page only; `definitions`. With `only`, `scan` says how many products were read.
- **Notes:** `dsp` is the dealer's buying price: the mapping's dealer price, else the product's catalogue selling price (service.py). `discount_pct` is the mapping's discount percentage, not the farmer discount. A pending product (no mapping yet) always has no buying price, so it has no margin either (DC3).

### `list_my_end_user_prices` (reworked)
- **Endpoint and inputs:** `GET /dealers/{org_id}/end-user-price`. Inputs: price_filter (all, priced, not_priced), skip, limit (25 when none).
- **Total fields from the backend:** 13 per row.
- **Kept:** product_name, buying_price, mrp, gst, discount, discount_percentage, selling_price, updated_at, is_price_set (9).
- **Removed (not added):** mapping_id, sku_id (internal ids); image_url; catalog_source (internal label).
- **Added:** `margin_amount`, `margin_pct`, `selling_above_mrp`, `selling_below_buying`, `days_since_priced`.
- **Result in numbers:** 9 kept + 5 added = 14, against 13.
- **Tool note:** `page_totals` (priced, not priced, above MRP, below buying, average margin).
- **Notes:** the route is retailer-only (DC1), so for a dealer it can answer "no access"; the description says so and points to `list_my_catalog_products` (`end_user_selling_price`) and `get_my_catalog_totals`.

## 6. New tools

### `get_my_catalog_totals` (new)
Reason: "how many of my products have no farmer price", "what is my average margin" need every product, not a page of 25.
- **Endpoint and inputs:** `GET /dealers/{org_id}/my-catalog-products`, every page (100 a page, at most 20 pages). Inputs: category_id, subcategory_id, search.
- **Fields read:** the product list fields plus `dsp` and `image_url` (only to work out flags).
- **Added (the whole answer):** products, mapped, pending_mapping; farmer_price {set, not_set, set_pct, above_mrp, below_buying_price, average_margin_pct}; margin_on_mrp {average, highest, lowest, five lowest-margin products}; by_category; by_brand; attention {products needing attention, by issue}.
- **Tool note:** `scan` (products read of matching, complete, a warning when the cap cuts it short).
- **Notes:** averages are over the products that have the prices needed (a pending product with no buying price is left out of the margin average).

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| What categories do I sell? Which has most products? | Tool | list_my_catalog_categories |
| How many products do I have? | Tool | list_my_catalog_products (total) / get_my_catalog_totals |
| Show my pesticide products | Tool | list_my_catalog_products (category_id) |
| Find product X | Tool | list_my_catalog_products (search) |
| Which products have no farmer price? | Compute | list_my_catalog_products (only not_priced) |
| How many products have no farmer price? | Compute | get_my_catalog_totals |
| What is my margin on product X? | Compute | list_my_catalog_products (margin_on_mrp_pct, farmer_margin_pct) |
| What is my average / lowest margin? | Compute | get_my_catalog_totals |
| Which products am I selling below what I pay? | Compute | list_my_catalog_products (attention) / totals |
| Which products has my partner not mapped to me yet? | Compute | list_my_catalog_products (only pending) |
| What price do I pay for product X? | Tool | list_my_catalog_products (buying_price) |
| What GST does product X carry? | Tool | list_my_catalog_products (gst_percentage) |
| Which brand has most of my products? | Compute | get_my_catalog_totals (by_brand) |
| Which products have no image? | Compute | list_my_catalog_products (only attention) |
| Stock of a product in my warehouse | Gap here | belongs to inventory (get_my_stock_totals) |
| Change a farmer price | Skipped | write |

Offline question check: `tests/tools/dealer/test_dealer_catalog.py` (7 tests) runs the real tools against a fake backend with six made-up products; the expected margins, counts and averages are worked out in plain code in the test. All pass, no WRONG.

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem | What the AI layer does today |
|---|---|---|---|---|
| DC1 | Medium | Open | `GET /dealers/{id}/end-user-price` is guarded by `CAN_SET_END_USER_PRICE` (router.py, near line 1538), which allows only `org_type == RETAILER`, so a dealer's `list_my_end_user_prices` always gets 403, although menu DLR005 offers it. | The description says so and points to the product list, which carries `end_user_selling_price` for any tier. Fix: allow reads for Dealer and Sub-Dealer, keep the write retailer-only. |
| DC2 | Medium | Open | `my-catalog-products` and `my-catalog` take a caller-supplied `dealer_id` with only a login check (`dependencies=[Depends(get_current_user)]`), no check that it is the caller's own org. The tools always send the login's org id, but any logged-in user can read another dealer's catalog and buying prices by id. | None needed in the tool; Fix: compare `dealer_id` to the caller's org for non-admin roles (as the dashboard route does). |
| DC3 | Low | Open | In `get_my_all_products`, `dsp` is the mapping's dealer price, else the catalogue selling price, but only when a mapping exists; a product with no mapping (`is_pending`) gets `dsp` and `mrp` from the catalogue MRP only. So a pending row has no buying price and the dealer cannot see what it would pay. | `attention` lists "no buying price" and "not mapped to me yet"; margins are left empty without a buying price. |
| DC4 | Low | Open | `my-catalog` skips products with no category (`if not p.category_id: continue`), so the cards can total less than `my-catalog-products`'s `total`. | `list_my_catalog_categories` says so in its description. |
| DC5 | Low | Open | `my-catalog-products` has `limit: ge=1` and no maximum, and no sort option (always by name); `my-catalog` has no filter. | The tool sends 25 by default and the tool caps at 100; `get_my_catalog_totals` reads 100 a page. |
| DC6 | Low | Open | `GET /{dealer_id}/my-catalog-products` runs the mapping lookup and two product fetches per call, and a partner whose isolated DB is down returns an empty catalog without an error on the flat list (the category route logs and skips, the flat list does not catch). | None. |

## 9. Checklist

- [x] Endpoints collected and sorted.
- [x] Every tool reworked with its entry above; one new tool.
- [x] Tests: `tests/tools/dealer/test_dealer_catalog.py` (7 passing), plus `tests/tools/test_core.py` and `tests/tools/test_new_reads.py` pass.
- [x] `tools-md-rows.md` written for the lead to merge into `tools/dealer/TOOLS.md`.
- [x] Backend fixes written (DC1 to DC6).
- [ ] Live check: not part of the flow. Nothing committed.
