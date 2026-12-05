# Retailer catalog, selling prices and stock (RET003)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Twin: `tasks/2026-12-01/dealer-catalog-dlr005/` (the same routes; the retailer is the user the flat catalog screen and the end-user-price route were built for).

## 1. Goal and scope

What a retailer carries (the products its supplier mapped to it, at a buying price), the selling price it set for farmers, and the stock it holds. **Out:** the PUT that sets a selling price, the non-partner catalog and brand-request routes, a parent's mapping tools.

## 2. Base endpoint

`{BASE}/api/v1/dealers/{org_id}/...` and `{BASE}/api/v1/orders/my-products`. `org_id` comes from the login, never from the model (the my-catalog routes only check that the caller is logged in and take the id from the URL, DC2 in the dealer file). Header `Authorization: Bearer <the signed-in user's token>`.

## 3. Backend endpoints

| Screen | Method and path | Status |
|---|---|---|
| Catalog cards | `GET /dealers/{id}/my-catalog` | Tool (`list_retailer_catalog_categories`) |
| One category | `GET /dealers/{id}/my-catalog/{category_id}/products` | Tool (`list_retailer_catalog_category_products`) |
| Flat product list (the retailer's catalog and pricing screen) | `GET /dealers/{id}/my-catalog-products` | Tool (`list_retailer_catalog_products`, `get_retailer_catalog_totals`) |
| Selling prices | `GET /dealers/{id}/end-user-price` (retailer-only, checked against the caller's own id) | Tool (`list_retailer_selling_prices`) |
| Set a selling price | `PUT /dealers/{id}/end-user-price/{mapping_id}` | Skipped: write |
| Stock to sell | `GET /orders/my-products` (entity_id defaults to the caller) | Tool (`list_retailer_stock_products`, `get_retailer_stock_summary`) |
| Non-partner catalog | `GET /dealers/{id}/my-catalog-non-partner-products`, brand requests | Skipped: scoping not checked, not a partner-mapped catalog |
| Per-partner products | `GET /dealers/{id}/partners/{partner_id}/products` | Skipped: takes a partner id from the caller |
| Mapping tools of a parent | `/entity-product-mapping...` | Skipped: for a parent's children |
| Supplier's product list for indents | `GET /indents/parent-products` | RET007 (indents module) |

## 4. Tools before the rework (5)

`list_retailer_catalog_categories`, `list_retailer_catalog_category_products`, `list_retailer_catalog_products`, `list_retailer_selling_prices`, `list_retailer_stock_products`: raw payloads, backend default page.

## 5. What a retailer sees (checked in `dealer_service/service.py`, `end_user_price_service.py`, `order_service/repository.py`)

- **The farmer price is the retailer's own selling price.** `end_user_selling_price` on a product is what the retailer set; the dealer module calls it "farmer price". `dsp` is the retailer's buying price (the mapping's dealer price, else the catalogue price); a product the supplier has not mapped (`is_pending`) has none.
- **`end-user-price` is deduplicated by SKU** and limited to mappings with `org_type = RETAILER`; its `selling_price`, `gst` and `discount` are the retailer's own.
- **`/orders/my-products` lists only products with stock above zero** in the retailer's active warehouses, so an out-of-stock product is simply absent. Its `selling_price` is the product's own catalogue price, not the retailer's buying or selling price; `standard_price` is the MRP.
- The category route adds `ceiling_price` (the highest allowed price) and child categories; the flat route does not carry the ceiling.

## 6. Tool by tool

Helpers: `tools/retailer/retailer_catalog_metrics.py` (builds on `dealer/dealer_catalog_metrics.py` and `dealer_catalog_totals.py`) and `retailer_catalog_totals.py` (a safe wrapper of the dealer `read_pages`).

### `list_retailer_catalog_categories`
- **Endpoint:** `GET /dealers/{org_id}/my-catalog`. No inputs.
- **Total fields from the backend:** 4 per card (category_id, category_name, sub_category_count, product_count).
- **Kept:** all 4. **Added:** share_pct on each card, category_count, product_count, sub_category_count; cards ranked biggest first. **Note:** a product with no category is in no card.

### `list_retailer_catalog_category_products`
- **Endpoint and inputs:** `GET /dealers/{org_id}/my-catalog/{category_id}/products`. Inputs: category_id, subcategory_id, search, skip, limit (25 default). Not exposed: child_cat_id.
- **Total fields from the backend:** 7 top-level (category_id, sub_category_count, product_count, sub_categories, child_categories, products, total) and 22 per product.
- **Kept per product (15):** sku_code, product_name, brand_name, sub_category_id, sub_category_name, mrp, ceiling_price, gst_percentage, discount_pct, is_mapped, is_pending, end_user_selling_price, end_user_discount_percentage, buying price (as `buying_price`), plus the flags below.
- **Removed:** sku_id, mapping_id, product_code, image_url (ids and a link; the image only feeds `has_image`); child_category_id and child_category_name; the backend's `discount_amount` (mrp less dsp, worked out as margin instead).
- **Added:** buying_price, margin_on_mrp_pct, farmer_price_set, farmer_margin_pct, farmer_price_above_mrp, farmer_price_below_buying, farmer_price_above_ceiling, buying_above_mrp, has_image, attention; note `page_totals` (products, pending, with and without selling price, needing attention, by category, average margin) and `definitions`.

### `list_retailer_catalog_products`
- **Endpoint and inputs:** `GET /dealers/{org_id}/my-catalog-products`. Inputs: category_id, subcategory_id, search, skip, limit (25 default); **new:** `only` (not_priced, priced, pending, attention: reads every product and filters here, so the total is exact). Total fields: 4 top-level and 21 per product (the category route's, without ceiling_price and child categories, with category_id and category_name).
- **Kept / removed / added:** as the category tool, with category_id and category_name kept and no ceiling flag.

### `get_retailer_catalog_totals` (new)
- **Reason:** "how many of my products have no selling price", "what is my average margin" need every product.
- **Endpoint and inputs:** `GET /dealers/{org_id}/my-catalog-products` read page by page (cap 20 pages of 100, the note says when hit). Inputs: category_id, subcategory_id, search.
- **Returns:** products, mapped, pending_mapping, farmer_price (set, not_set, set_pct, above_mrp, below_buying_price, average_margin_pct), margin_on_mrp (average, highest, lowest, five lowest-margin products), by_category, by_brand, attention (count and by issue).

### `list_retailer_selling_prices`
- **Endpoint and inputs:** `GET /dealers/{org_id}/end-user-price`. Inputs: price_filter (all, priced, not_priced), skip, limit (25 default).
- **Total fields from the backend:** 12 per row (mapping_id, sku_id, product_name, image_url, catalog_source, buying_price, mrp, gst, discount, discount_percentage, selling_price, updated_at, is_price_set).
- **Kept (9):** product_name, buying_price, mrp, gst, discount, discount_percentage, selling_price, updated_at, is_price_set. **Removed:** mapping_id, sku_id (ids; the PUT that needs them is a write), image_url, catalog_source.
- **Added:** margin_amount, margin_pct (on the buying price), selling_above_mrp, selling_below_buying, days_since_priced; note `page_totals` (priced, not priced, above MRP, below buying, average margin).

### `list_retailer_stock_products`
- **Endpoint and inputs:** `GET /orders/my-products`. Inputs: search (name, passed to the backend); **new:** category (part of the name), low_below (fewer than N units), skip, limit (25 default; the backend sends everything, so the total is exact).
- **Total fields from the backend:** 11 per product (sku_id, sku_code, product_name, image_url, brand_name, category, selling_price, standard_price, gst_percentage, total_available_qty, warehouses) and 3 per warehouse.
- **Kept (10):** sku_code, product_name, brand_name, category, catalogue_price (the backend's selling_price, renamed), mrp (standard_price, renamed), gst_percentage, total_available_qty, warehouses (warehouse_name, available_qty). **Removed:** sku_id, image_url, warehouse_id.
- **Added:** warehouse_count; rows sorted lowest stock first; note `stock_totals` (products, total units, products in more than one warehouse, units by category) over every product before the filters.

### `get_retailer_stock_summary` (new, Combine)
- **Reason:** "which of my products are out of stock", "what is my stock worth", "what is in stock but not priced" need the catalog and the stock together; no route does that.
- **Endpoint and inputs:** every page of `/dealers/{org_id}/my-catalog-products` and `/orders/my-products`, joined by SKU code. Input: low_below (default 10).
- **Returns:** catalog (products, in stock, not in stock, in-stock share), stock (products, units), stock_value (at the buying price, at the selling price where set, potential margin), in_stock_without_farmer_price and in_stock_priced_below_buying (count and up to 25 names), not_in_stock (count, names, how many are still pending mapping), low_stock (below the threshold, lowest first), stock_not_in_catalog, units_by_category.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| What categories do I sell, which is biggest? | Compute | list_retailer_catalog_categories |
| Show the products in category X | Tool | list_retailer_catalog_category_products |
| Is product X in my catalog, at what buying price and MRP? | Tool | list_retailer_catalog_products (search) |
| Which products have no selling price yet? | Compute | list_retailer_catalog_products (only not_priced) or list_retailer_selling_prices (not_priced) |
| What is my selling price for X and my margin? | Compute | list_retailer_selling_prices (`margin_pct`) |
| What is my average margin? | Compute | get_retailer_catalog_totals |
| Which are my lowest-margin products? | Compute | get_retailer_catalog_totals (`lowest_products`) |
| Which products am I selling below cost or above MRP? | Compute | list_retailer_catalog_products (only attention) |
| How many of my products still wait for the supplier to map them? | Compute | get_retailer_catalog_totals (`pending_mapping`) |
| How healthy is my catalog? | Compute | get_retailer_catalog_totals (`attention`) |
| What do I have in stock, how much of X? | Tool | list_retailer_stock_products |
| What is running low? | Compute | list_retailer_stock_products (low_below) or get_retailer_stock_summary |
| Which catalog products are out of stock? | Combine | get_retailer_stock_summary (`not_in_stock`) |
| What is my stock worth, and what margin would I make? | Combine | get_retailer_stock_summary (`stock_value`) |
| What is in stock but not priced for farmers? | Combine | get_retailer_stock_summary |
| Stock per warehouse | Tool | list_retailer_stock_products (`warehouses`) |
| Stock that sat a long time (ageing) | Gap | no route gives stock age for a retailer; the inventory routes are not retailer routes |
| Change a selling price | Skipped | write |

## 8. Backend fixes (not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| RC1 | High | Open | The three `my-catalog` routes only require a login and take the entity id from the URL, so any user can read any entity's catalog, buying prices and selling prices by id. The AI layer always fills the id from the login (same as DC2 in the dealer file). |
| RC2 | Medium | Open | `/orders/my-products` returns `selling_price` (the product's catalogue price) and `standard_price` (the MRP) under names that read as the retailer's selling price. The AI layer renames them catalogue_price and mrp. |
| RC3 | Medium | Open | `/orders/my-products` lists only stock above zero and has no total, so "what is out of stock" cannot be answered from it alone; the AI layer joins it to the catalog. |
| RC4 | Low | Open | The flat `my-catalog-products` route has no upper bound on `limit` (the category route caps it at 100); the tool still asks for 100. |
| RC5 | Low | Open | The flat route has no `ceiling_price` and the category route has no category name per product; two shapes for one screen. |

## 9. Checklist and question check

- [x] Every retailer read route of the module is a tool or skipped with a reason; the write (set price) is skipped.
- [x] Computed fields are in the output; removed fields are listed above. Product ids, mapping ids and image links never reach the model.
- [x] `TOOLS.md` rows are in `tools-md-rows.md` (the lead merges them).
- [x] Tests: `tests/test_retailer_catalog.py`, 17 pass. Expected values are worked out in plain code from a six-product catalog and five stocked products (margins, flags, ceiling, totals over every page with a page size of 2, the cap reported, stock value 7,780 at buying and 7,860 at selling price, potential margin 680, low stock, products not in the catalog). Odd replies do not raise.
- [ ] No live check; not run against a real retailer login. The stock join assumes `sku_code` is the same on both routes (both are the product's item code in the backend).
