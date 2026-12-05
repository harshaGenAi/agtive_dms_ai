# Partner catalog management (PRT003): module file (2026-12-01)

Menu module PRT003 "Catalog Management". Backend: the partner's own products in `partner_service` (`product_router.py`, `product_service.py`), the categories and brands in `product_service` (`router.py`, `catalog_master_service.py`). Tools: `ai-layer/tools/partner/catalog/tools.py`; helpers `catalog_metrics.py`, `catalog_totals.py`; tests `ai-layer/tests/tools/partner/test_partner_catalog.py` and `test_partner_catalog_questions.py`, fixture `partner_catalog_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`; the worked example is `tasks/2026-12-01/partner-invoices-prt004/`.

## 1. Goal and scope

Make every read question a partner can ask about their catalog (products, prices, stock, categories, brands, seasonal offers) answerable from the tools, with the figures already worked out, and write down every field the tools leave out so it can be added back if it is really needed.

**In scope:** the read routes: the partner's products (list, detail, stats, seasonal offers), the categories (list, tree) and the brands (list).
**Out of scope for now:** writes (create, update, delete, publish, unpublish, archive, unarchive, activate, deactivate), the bulk upload and its template, the export (file), the QR routes, and the category and brand writes. `/catalog/audit-logs` is not partner-scoped (doc 7), so there is no catalog audit tool (CT12). `/categories/next-id`, `/categories/types` and `/categories/{id}` feed the Add forms or repeat what `list_categories` returns.

## 2. Base endpoint

All through the gateway, with `Authorization: Bearer <token>`:

| For | Base |
|---|---|
| Partner products | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/partner/products` |
| Categories | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/categories` |
| Brands | `https://azappwbuat01-hsg3fkdehuczejbu.centralindia-01.azurewebsites.net/api/v1/brands` |

## 3. All backend endpoints

### Partner products (`/partner/products`, partner users only)

| # | Method | Path | Status |
|---|---|---|---|
| 1 | GET | `/` | Tool `list_catalog_products` |
| 2 | GET | `/{sku_id}` | Tool `get_catalog_product` |
| 3 | GET | `/stats` | Tool `get_catalog_stats` |
| 4 | GET | `/seasonal-offers` | Tool `list_seasonal_offers` |
| 5 | GET | `/export`, `/bulk-upload/template` | Skipped (file) |
| 6 | POST | `/`, `/bulk-upload` | Skipped (write) |
| 7 | PUT, DELETE | `/{sku_id}`, `/publish`, `/unpublish`, `/archive`, `/unarchive`, `/activate`, `/deactivate` | Skipped (write) |

### Categories (`/categories`, open to every role)

| # | Method | Path | Status |
|---|---|---|---|
| 1 | GET | `/` | Tool `list_categories` |
| 2 | GET | `/tree` | **New tool** `get_category_tree` |
| 3 | GET | `/roots` | Covered by `list_categories` (`only_roots`) |
| 4 | GET | `/{category_id}` | Covered by `list_categories` (same fields) |
| 5 | GET | `/types`, `/next-id` | Skipped (feed the Add form) |
| 6 | POST, PUT, DELETE | `/`, `/{category_id}` | Skipped (write, admin roles) |

### Brands (`/brands`, partner and admin roles)

| # | Method | Path | Status |
|---|---|---|---|
| 1 | GET | `/` | Tool `list_brands` |
| 2 | GET | `/{brand_id}` | Covered by `list_brands` (same fields, `search`) |
| 3 | POST, PUT, DELETE | `/`, `/{brand_id}` | Skipped (write, admin roles) |

The partner screens call these through the portal (`dms_ui/src/portals/partner/pages/`); there is no usage count here, so the order follows the module's own route list.

## 4. Tools before the rework (6)

`get_catalog_stats`, `list_catalog_products`, `get_catalog_product`, `list_seasonal_offers`, `list_categories`, `list_brands`. None had a field list or any worked-out figure: a product row came back with all 87 fields (ten of them repeated under another spelling, a dozen storage links, a dozen paragraphs), with category **ids** and no names, so "show products in Fertilisers" or "how many products per category" could not be answered, and no tool gave a count by category, brand or stock level.

After the rework: the same 6 plus 2 new tools (`get_catalog_totals`, `get_category_tree`), 8 in all.

## 5. Tool by tool: what each returns, what was left out

How to read an entry: **Total fields** is what the backend sends for one row. **Kept** is what the tool still returns. **Removed, not added** is the list to look at when a field turns out to be needed: add it back to the field lists in `catalog_metrics.py`. **Added** are the worked-out fields.

Shared definitions: *has a price* is a selling price above zero. *Discount* is (MRP - selling price) / MRP, with MRP being `standard_price`. *Low stock* is under 10 units on the product (the backend's own rule for `stock_status`). *On offer* is an offer percentage above zero with today inside the offer dates. *Today* is the India date.

Worked-out fields on every product: `category`, `subcategory`, `child_category` (the names), `mrp_discount_pct`, `has_image`, `has_price`, `is_on_offer`, `selling_above_mrp`, `attention` (the list of problems: no price, selling price above MRP, above ceiling price, no image, no HSN code, no GST, out of stock, low stock, inactive or not published) and `days_since_added`.

### 5.1 `get_catalog_stats`

**Endpoint:** `GET /partner/products/stats (plus GET /partner/products/ three times for the counts)`

**Inputs:** none. Unchanged.

**Total fields from the backend: 4** per row.

- **Kept (4):** `total`, `active`, `inactive`, `seasonal_count`
- **Removed (not added): 0.** Nothing.

- **Added after processing (6):** `published`, `unpublished`, `archived`, `active_pct`, `inactive_pct`, `seasonal_pct`

**Result:** 4 kept + 6 added = **10 fields** per row, against 4 from the backend.

**Tool note:** `split` if the three extra counts could not be read (the four backend counts are still returned).

**Notes and open points:**
- The backend's `total` leaves out archived products, and `seasonal_count` counts every product that has any seasonal window, expired ones too (CT9).
- `published`, `unpublished` and `archived` come from three one-row calls to the product list (`limit=1`, the total of each).

### 5.2 `list_catalog_products`

**Endpoint:** `GET /partner/products/`

**Inputs:** `search`, `category_id`, `subcategory_id`, `child_category_id`, `is_published`, `is_active`, `archived`, **`item_code` (new)**, **`brand` (new)**, **`stock` (new)**, **`issue` (new)**, **`sort_by` (new)**, **`sort_dir` (new)**, `skip`, `limit`. 15 inputs (was 9). 25 rows when no limit is given (the backend's default is 20).

**Backend inputs not exposed:** `category_ids` (a comma list at any level) and `sku_ids` (look up up to 100 products by id).

**Total fields from the backend: 87** per row.

- **Kept (28):** `sku_id`, `item_code`, `product_code`, `name`, `approval_status`, `category_id`, `subcategory_id`, `child_category_id`, `brand_name`, `product_type`, `item_form`, `manufacturer_name`, `hsn_code`, `standard_price`, `selling_price`, `ceiling_price`, `gst_percentage`, `feature_products`, `percentage_offer`, `offer_from`, `offer_to`, `stock_quantity`, `stock_status`, `is_published`, `is_active`, `is_archived`, `created_at`, `updated_at`
- **Removed, not added (59):**
  - internal id (always the partner's own id): `parent_id`
  - always the same value (partner_product): `catalog_source`
  - storage link: `brand_auth_document_url`, `agency_credentials_document_url`, `document_url`, `document_urls`, `image_urls`, `lifestyle_image_urls`, `infographic_urls`, `video_urls`
  - internal id (the brand name is kept): `brand_id`
  - descriptive (get_catalog_product has it): `series_name`, `marketing_company`, `target_crops`
  - internal id: `crop_id`, `pack_size_id`, `uom_id`, `sales_uom_id`, `status_id`
  - ERP code, not asked about: `sap_material_code`
  - code (the GST percentage is kept): `gst_code`
  - internal pricing data: `pricing_metadata`
  - logistics dimension: `actual_weight`, `volumetric_weight`, `length`, `breadth`, `height`
  - storage link (replaced by has_image on products): `image_url`
  - long text (get_catalog_product has it): `short_description`, `long_description`, `problem_statement`, `key_features`, `composition`, `storage_guidelines`, `region_suitability`, `limitations`, `safety_measures`, `compatibility`, `application_method`, `application_stage`, `dosage`, `usage_instructions`, `pests_diseases`, `regulatory_approvals`, `disclaimer`
  - empty for partner products: `farmer_address`
  - internal commission share: `share_percentage`
  - display order of the featured products: `feature_products_order`
  - flag (get_catalog_product has it): `smart_forming`
  - repeat of feature_products: `featured_product`
  - repeat of feature_products_order: `feature_order`
  - repeat of percentage_offer: `offer_percentage`
  - repeat of smart_forming: `smart_farming`
  - repeat of feature_products (camelCase): `featuredProduct`
  - repeat of feature_products_order (camelCase): `featureOrder`
  - repeat of percentage_offer (camelCase): `offerPercentage`
  - repeat of offer_from (camelCase): `offerFrom`
  - repeat of offer_to (camelCase): `offerTo`
  - repeat of smart_forming (camelCase): `smartFarming`

- **Added after processing (10):** `category`, `subcategory`, `child_category`, `mrp_discount_pct`, `has_image`, `has_price`, `is_on_offer`, `selling_above_mrp`, `attention`, `days_since_added`

**Result:** 28 kept + 10 added = **38 fields** per row, against 87 from the backend.

**Tool note:** `page_totals` for this page only (products, published, active, out of stock, low stock, no price, no image, on offer, needing attention). With `brand`, `item_code`, `stock`, `issue` or a highest-price-first sort the note also has `scan` (products read and whether it was all).

**Notes and open points:**
- The backend sends category ids and no category names; the tool reads the category list once per call and adds `category`, `subcategory` and `child_category` (CT3).
- `search` matches the product name and the product code, **not the item (SKU) code**; `item_code` finds it by reading every product (CT2).
- `issue` is one of any_problem, no_price, no_image, no_hsn, no_gst, out_of_stock, low_stock, not_published, selling_above_mrp, above_ceiling, on_offer. `attention` lists the problems of each row.
- Sorting highest price first is done in the tool: the database puts products with no price first when it sorts downwards (CT8).
- The default order differs by where the partner's products live: newest first in the shared database, oldest first in an isolated one (CT7).

### 5.3 `get_catalog_product`

**Endpoint:** `GET /partner/products/{sku_id}`

**Inputs:** `sku_id` (required, from `list_catalog_products`). Unchanged.

**Total fields from the backend: 88** per row (the 87 of the list plus `seasonal_availability`).

- **Kept (50):** `sku_id`, `item_code`, `product_code`, `name`, `approval_status`, `category_id`, `subcategory_id`, `child_category_id`, `brand_name`, `series_name`, `product_type`, `item_form`, `manufacturer_name`, `marketing_company`, `target_crops`, `hsn_code`, `standard_price`, `selling_price`, `ceiling_price`, `gst_percentage`, `short_description`, `long_description`, `problem_statement`, `key_features`, `composition`, `storage_guidelines`, `region_suitability`, `limitations`, `safety_measures`, `compatibility`, `application_method`, `application_stage`, `dosage`, `usage_instructions`, `pests_diseases`, `regulatory_approvals`, `disclaimer`, `feature_products`, `percentage_offer`, `offer_from`, `offer_to`, `smart_forming`, `stock_quantity`, `stock_status`, `is_published`, `is_active`, `is_archived`, `created_at`, `updated_at`, `seasonal_availability`
- **Removed, not added (38):**
  - internal id (always the partner's own id): `parent_id`
  - always the same value (partner_product): `catalog_source`
  - storage link: `brand_auth_document_url`, `agency_credentials_document_url`, `document_url`, `document_urls`, `image_urls`, `lifestyle_image_urls`, `infographic_urls`, `video_urls`
  - internal id (the brand name is kept): `brand_id`
  - internal id: `crop_id`, `pack_size_id`, `uom_id`, `sales_uom_id`, `status_id`
  - ERP code, not asked about: `sap_material_code`
  - code (the GST percentage is kept): `gst_code`
  - internal pricing data: `pricing_metadata`
  - logistics dimension: `actual_weight`, `volumetric_weight`, `length`, `breadth`, `height`
  - storage link (replaced by has_image on products): `image_url`
  - empty for partner products: `farmer_address`
  - internal commission share: `share_percentage`
  - display order of the featured products: `feature_products_order`
  - repeat of feature_products: `featured_product`
  - repeat of feature_products_order: `feature_order`
  - repeat of percentage_offer: `offer_percentage`
  - repeat of smart_forming: `smart_farming`
  - repeat of feature_products (camelCase): `featuredProduct`
  - repeat of feature_products_order (camelCase): `featureOrder`
  - repeat of percentage_offer (camelCase): `offerPercentage`
  - repeat of offer_from (camelCase): `offerFrom`
  - repeat of offer_to (camelCase): `offerTo`
  - repeat of smart_forming (camelCase): `smartFarming`

- **Inside `seasonal_availability`** (6 fields): kept (5) `seasonal_price`, `start_date`, `end_date`, `festival`, `states`; removed (1) `season_id`

- **Added after processing (13):** `category`, `subcategory`, `child_category`, `mrp_discount_pct`, `has_image`, `has_price`, `is_on_offer`, `selling_above_mrp`, `attention`, `days_since_added`, `seasonal_windows`, `active_seasonal_price`, `next_offer_start`

**Result:** 50 kept + 13 added = **63 fields** per row, against 88 from the backend.

**Notes and open points:**
- The single product keeps the descriptions a farmer asks about (what it is for, composition, dosage, use, storage, safety) that the list leaves out.
- `active_seasonal_price` is the price of the window that is on today; `next_offer_start` the start of the next one.

### 5.4 `list_seasonal_offers`

**Endpoint:** `GET /partner/products/seasonal-offers`

**Inputs:** `search`, `category_id`, **`status` (new: active, upcoming or expired)**, `skip`, `limit`. 5 inputs (was 4). 25 rows when no limit is given (the backend's default is 20).

**Total fields from the backend: 18** per row.

- **Kept (16):** `sku_id`, `name`, `item_code`, `product_code`, `category_id`, `subcategory_id`, `child_category_id`, `standard_price`, `selling_price`, `ceiling_price`, `seasonal_price`, `start_date`, `end_date`, `festival`, `states`, `status`
- **Removed, not added (2):**
  - storage link (replaced by has_image on products): `image_url`
  - internal id: `season_id`

- **Added after processing (8):** `category`, `subcategory`, `child_category`, `status_today`, `seasonal_discount_pct`, `seasonal_vs_mrp_pct`, `days_left`, `days_to_start`

**Result:** 16 kept + 8 added = **24 fields** per row, against 18 from the backend.

**Tool note:** `page_totals` (offers, by_status, average seasonal discount) for this page only; `scan` with `status`.

**Notes and open points:**
- The backend has no status filter; `status` reads every offer and filters by the India date (CT11).
- `status` is the backend's (server date); `status_today` is worked out here. They differ for an hour or two around midnight.

### 5.5 `list_categories`

**Endpoint:** `GET /categories/`

**Inputs:** `search`, `only_roots`, `status`, **`created_from` (new)**, **`created_to` (new)**, **`sort_by` (new)**, **`sort_order` (new)**, `skip`, `limit`. 9 inputs (was 5). 25 rows when no limit is given (the backend's default is 50).

**Total fields from the backend: 11** per row.

- **Kept (9):** `category_id`, `name`, `parent_category_id`, `category_type`, `gst_percentage`, `status`, `created_date`, `sub_category_count`, `product_count`
- **Removed, not added (2):**
  - free text, repeats the name: `description`
  - storage link: `category_image`

- **Added after processing (4):** `level`, `path`, `parent_name`, `days_since_created`

**Result:** 9 kept + 4 added = **13 fields** per row, against 11 from the backend.

**Tool note:** `page_totals` (categories, by level, active) and `product_count`, a sentence saying the count is platform-wide.

**Notes and open points:**
- **`product_count` counts every product on the platform in that category, not only the partner's own** (CT4). The partner's own count per category is in `get_catalog_totals`.
- Categories are the platform's master list, open to every role. Without `status` the list includes inactive categories.
- `level` and `path` come from the parent ids, read from a second call to the same list.

### 5.6 `list_brands`

**Endpoint:** `GET /brands/`

**Inputs:** `search`, `skip`, `limit`. 3 inputs (was 4: **`include_inactive` removed**, the backend ignores it for a partner). 25 rows when no limit is given (the backend's default is 50).

**Backend inputs not exposed:** `partner_id` (forced to the caller's own) and `include_inactive` (forced off for a partner).

**Total fields from the backend: 10** per row.

- **Kept (6):** `brand_id`, `name`, `brand_type`, `country`, `is_active`, `created_at`
- **Removed, not added (4):**
  - internal id (always the partner's own): `partner_id`
  - storage link (replaced by has_image on products): `image_url`
  - always false in the list: `is_deleted`
  - internal timestamp (brand): `updated_at`

- **Added after processing (3):** `product_count`, `published_count`, `has_products`

**Result:** 6 kept + 3 added = **9 fields** per row, against 10 from the backend.

**Tool note:** `page_totals` (brands, active, brands without products).

**Notes and open points:**
- The backend lists only the partner's own **active** brands, so inactive brands cannot be listed (CT6).
- `product_count` and `published_count` are the partner's own products with that brand name, counted from the catalog; they are empty (not 0) when the catalog could not be read.

### 5.7 `get_catalog_totals` (new tool)

**Endpoint:** `GET /partner/products/ (every page) and GET /categories/`

**Inputs:** `category_id`, `is_published`, `is_active`, `archived`, `added_from`, `added_to`. 6 inputs, all optional.

**Total fields from the backend: 1** per row.

- **Kept (1):** `built from the product rows`
- **Removed (not added): 0.** Nothing.

- **Added after processing:** none

**Result:** 1 kept + 0 added = **1 fields** per row, against 1 from the backend.

**Notes and open points:**
- Why it exists: the product routes give one page of rows and a four-number summary, with no counts by category, brand or stock level, no price figures and no data-quality counts. The tool reads every page (up to 2,000 products, and says when the cap is hit) and works the figures out. Helpers: `order_scan.py` (the page reader) and `catalog_totals.py` (the arithmetic).
- Output sections (10): `scope`, `products` (count, active, inactive, published, unpublished, featured, on offer, needing attention), `pricing` (with and without a price, average MRP and selling price, average discount, selling above the MRP or the ceiling price, cheapest, dearest), `stock` (units, out of stock, low stock, healthy, no stock figure), `data_quality` (no image, no HSN code, no GST), `by_category` (with names, top 15), `by_brand` (top 15), `by_product_type` (top 10), `recent` (added and changed in the last 30 days, newest five) and `attention` (each problem with its count and up to five names).
- The note has `scan` (products read, matching, complete) and says when the category names could not be read.
- `stock` is the product's own stock figure, not the inventory module's (CT10).

### 5.8 `get_category_tree` (new tool)

**Endpoint:** `GET /categories/tree`

**Inputs:** `category_id` (only this category and what is under it), `search` (part of a name; matches the path), `skip`, `limit` (up to 100, default 100). 4 inputs, all optional.

**Total fields from the backend: 12** per row (the 11 of a category plus `children`).

- **Kept (6):** `category_id`, `name`, `parent_category_id`, `category_type`, `gst_percentage`, `status`
- **Removed, not added (6):**
  - free text, repeats the name: `description`
  - storage link: `category_image`
  - date added (kept on list_categories, not needed in the tree): `created_date`
  - always 0 in the tree (the backend builds tree nodes with no counts): `sub_category_count`, `product_count`
  - nested list, turned into the flat rows: `children`

- **Added after processing (5):** `level`, `path`, `children_count`, `descendants_count`, `is_leaf`

**Result:** 6 kept + 5 added = **11 fields** per row, against 12 from the backend.

**Tool note:** `roots` and `categories_in_tree`.

**Notes and open points:**
- The backend tree holds only active categories, and drops a whole sub-tree when its parent is inactive.
- It was a gap: no tool showed the hierarchy. `list_categories` has `level` and `path` for one page of categories; the tree gives the whole structure in one call.

## 6. Totals at a glance

| # | Tool | Inputs | Backend fields per row | Kept | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 5.1 | `get_catalog_stats` | 0 | 4 | 4 | 0 | 6 | 10 |
| 5.2 | `list_catalog_products` | 15 (was 9) | 87 | 28 | 59 | 10 | 38 |
| 5.3 | `get_catalog_product` | 1 | 88 | 50 | 38 | 13 | 63 |
| 5.4 | `list_seasonal_offers` | 5 (was 4) | 18 | 16 | 2 | 8 | 24 |
| 5.5 | `list_categories` | 9 (was 5) | 11 | 9 | 2 | 4 | 13 |
| 5.6 | `list_brands` | 3 (was 4) | 10 | 6 | 4 | 3 | 9 |
| 5.7 | `get_catalog_totals` (new) | 6 | built from the 87-field rows | | | | 10 sections |
| 5.8 | `get_category_tree` (new) | 4 | 12 | 6 | 6 | 5 | 11 |

## 7. Questions

60 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_catalog_questions.py`, a fake backend, the true answer worked out by plain code). Groups: A Counts, B Finding products, C One product, D Pricing, E Stock, F Data quality, G Categories and brands, H Seasonal offers, I Structure and recent change. Not asked, because they are writes or files: create, edit, publish or archive a product, bulk upload, export the catalog.

**Result: 60 questions. 56 valid, 3 partial, 1 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many products do I have? | VALID | get_catalog_stats | 14 (archived products are not counted) |
| A2 | How many products are active and how many inactive? | VALID | get_catalog_stats | 13 active, 1 inactive |
| A3 | How many products are published, and how many are not? | VALID | get_catalog_stats | 12 published, 2 not |
| A4 | How many products are archived? | VALID | get_catalog_stats | 2 |
| A5 | How many products have a seasonal price? | VALID | get_catalog_stats | 4 |
| A6 | How many products are featured? | VALID | get_catalog_totals | 1 |
| A7 | How many products did I add in the last 30 days, and which? | VALID | get_catalog_totals | 7 added, newest ['Bio Fertiliser', 'Neem Oil 1L', 'Sprayer Pump'] |
| A8 | How many products did I add in November? | VALID | get_catalog_totals | 7 |
| B1 | Show my products in the Fertilisers category. | VALID | list_catalog_products | 5 products |
| B2 | Find the products called Urea. | VALID | list_catalog_products | ['Urea 50kg', 'Urea 5kg'] |
| B3 | Find the product with product code PRD0003. | VALID | list_catalog_products | DAP 50kg |
| B4 | Find the product with SKU SKU0003. | VALID | list_catalog_products | found by item code; the backend's own search does not match it |
| B5 | Show the products that are not published. | VALID | list_catalog_products | ['Imidacloprid 100ml', 'Zinc Sulphate'] |
| B6 | Show my archived products. | VALID | list_catalog_products | ['Old Pesticide', 'Old Seed Pack'] |
| B7 | Which products do I sell under the brand AgriGold? | VALID | list_catalog_products | 5 products |
| B8 | Which are my three cheapest products? | VALID | list_catalog_products | ['Urea 5kg', 'Seed Tray', 'Zinc Sulphate'] |
| B9 | Which are my three most expensive products? | VALID | list_catalog_products | ['DAP 50kg', 'Sprayer Pump', 'Cotton Hybrid Seeds'], products with no price left to the end |
| B10 | Which products are out of stock? | VALID | list_catalog_products | ['Herbicide Y', 'DAP 50kg'] |
| B11 | Which products are low on stock? | VALID | list_catalog_products | ['Urea 5kg', 'Maize Seeds'] |
| B12 | Which products have no price set? | VALID | list_catalog_products | ['Imidacloprid 100ml'] |
| B13 | Which products have no image? | VALID | list_catalog_products | ['Neem Oil 1L'] |
| B14 | Which products are on offer right now? | VALID | list_catalog_products | ['Urea 50kg']; Fungicide X's offer ended in October |
| B15 | Which products are priced above their MRP? | VALID | list_catalog_products | ['Cotton Hybrid Seeds'] |
| B16 | Which products are published but out of stock, so customers cannot buy them? | VALID | list_catalog_products | ['DAP 50kg', 'Herbicide Y'] |
| C1 | What is the price of Urea 50kg (MRP, selling, ceiling)? | VALID | get_catalog_product | MRP 300, selling 270, ceiling 300, 10% below MRP |
| C2 | Is DAP 50kg in stock? | VALID | get_catalog_product | 0 units, out of stock |
| C3 | What is the dosage of Urea 50kg? | VALID | get_catalog_product | 50 kg per acre |
| C4 | What HSN code and GST rate does Urea 50kg have? | VALID | get_catalog_product | HSN 3102, 5% GST |
| C5 | Which category is Urea 50kg in? | VALID | get_catalog_product | Fertilisers > Urea > Neem Coated Urea |
| C6 | Does Urea 50kg have a seasonal price right now? | VALID | get_catalog_product | 250 until 10 December (Rabi sowing), and a 10% offer |
| C7 | When was Bio Fertiliser added? | VALID | get_catalog_product | 2026-11-30, 1 day ago |
| D1 | What is the average discount against the MRP? | VALID | get_catalog_totals | 8.1% |
| D2 | Which products have a selling price above their ceiling price? | VALID | get_catalog_totals | ['Bio Fertiliser'] |
| D3 | What are my cheapest and dearest products? | VALID | get_catalog_totals | Urea 5kg 38.0, DAP 50kg 1200.0 |
| D4 | What is the average MRP and the average selling price? | VALID | get_catalog_totals | MRP 515.38, selling 473.31 |
| E1 | How many products are out of stock and how many are low? | VALID | get_catalog_totals | 2 out, 2 low |
| E2 | How many units are on hand across the catalog? | VALID | get_catalog_totals | 864.0 units (the product's own stock figure, not the inventory module) |
| E3 | How many products are healthy on stock (10 units or more)? | VALID | get_catalog_totals | 9 |
| E4 | Which products have no stock figure at all? | PARTIAL | get_catalog_totals | the count (1) is right; the names (['Paddy Seeds']) need the model to read stock_quantity on every row, there is no filter for a missing stock figure |
| F1 | Which products have no HSN code? | VALID | list_catalog_products | ['Sprayer Pump'] |
| F2 | Which products have no GST rate? | VALID | list_catalog_products | ['Sprayer Pump'] |
| F3 | Which products need attention, and for what? | VALID | list_catalog_products | 10 products, each with the list of its problems |
| G1 | What categories do we have? | VALID | list_categories | 8 categories, with level and path |
| G2 | What is under the Fertilisers category? | VALID | get_category_tree | ['Fertilisers', 'Fertilisers > Urea', 'Fertilisers > Urea > Neem Coated Urea'] |
| G3 | How many of my own products are in each category? | VALID | get_catalog_totals | {'Fertilisers': 5, 'Pesticides': 4, 'Seeds': 4, 'Not set': 1} |
| G4 | Which category has the most of my products? | VALID | get_catalog_totals | Fertilisers with 5 |
| G5 | How many products are in the Seeds category on the whole platform? | VALID | list_categories | 300, and the note says it is platform-wide, not the partner's own 4 |
| G6 | Which brands do we sell? | VALID | list_brands | ['AgriGold', 'GreenLeaf', 'Kisan Pro', 'Unused Brand'] |
| G7 | Which brand has the most products? | VALID | list_brands | AgriGold with 5 |
| G8 | Which brands have no products in my catalog? | VALID | list_brands | ['Unused Brand'] |
| G9 | Which of our brands are inactive? | GAP | list_brands | the backend lists only active brands for a partner (it forces include_inactive off), so inactive brands cannot be listed |
| H1 | Which seasonal offers are running now? | VALID | list_seasonal_offers | ['Urea 50kg', 'Maize Seeds'] |
| H2 | Which offers are coming up, and when do they start? | VALID | list_seasonal_offers | [('Neem Oil 1L', 14)] |
| H3 | Which offers have expired? | VALID | list_seasonal_offers | ['Cotton Hybrid Seeds'] |
| H4 | Which running offers end in the next 10 days? | PARTIAL | list_seasonal_offers | right, but there is no filter for offers ending soon: the model reads days_left on each running offer |
| H5 | How big is the seasonal discount on Urea 50kg? | VALID | list_seasonal_offers | 7.4% below the selling price, 16.7% below the MRP |
| H6 | Which states is the Maize Seeds offer for? | VALID | list_seasonal_offers | ['Telangana', 'Maharashtra'] |
| H7 | Which products have no seasonal offer at all? | PARTIAL | list_seasonal_offers | the products with an offer are listed; the ones without need the model to subtract them from the catalog list itself |
| I1 | What are my top-level categories? | VALID | get_category_tree | ['Fertilisers', 'Pesticides', 'Seeds'] (inactive categories are not in the tree) |
| I2 | How many products were changed in the last 30 days? | VALID | get_catalog_totals | 7 |

## 8. Backend fixes found

Found by reading the routers, services and repositories (including the isolated-database listing in `admin_service/partner_isolation/provisioner.py`). None is checked against the live backend yet ("Open" means a problem in the code, "To verify" means the live system may differ). Impact: High wrong or missing answers, or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| CT1 | `GET /partner/products/`, `/{sku_id}` | Every product row has 87 fields: ten repeated under another spelling (`featuredProduct`, `offerFrom`, `smartFarming` and so on), a dozen storage links, a dozen paragraphs of text | Low | Open |
| CT2 | `GET /partner/products/` | `search` matches the product name and product code only, not the item (SKU) code, in both the shared and the isolated listing. The old tool description said "name or SKU" | Medium | Open |
| CT3 | product rows | Only category, sub-category and child-category **ids**, no names (the export has names) | Medium | Open |
| CT4 | `GET /categories/` | `product_count` counts every product on the platform in that category (the raw `product_master` table), not the caller's own products | High | Open |
| CT5 | `GET /categories/tree` | `sub_category_count` and `product_count` are always 0 on tree nodes | Medium | Open |
| CT6 | `GET /brands/` | For a partner `include_inactive` is forced off, so inactive brands can never be listed; `limit` has no maximum and `skip` no minimum | Medium | Open |
| CT7 | `GET /partner/products/` | Without a sort, the shared-database path orders newest first but the isolated-database path orders oldest first (the route's default `sort_dir=asc` is passed to the `created_at` order) | Medium | To verify |
| CT8 | `GET /partner/products/` | Sorting by price descending puts products with no price first (the database's NULLs-first rule); the isolated listing has no tiebreaker, so paging can repeat or skip rows | Medium | Open |
| CT9 | `GET /partner/products/stats` | `total` leaves out archived products; `seasonal_count` counts products with any window, expired ones included | Low | Open |
| CT10 | product rows | `stock_quantity` and `stock_status` are stored on the product with a fixed low-stock threshold of 10, independent of the inventory module's stock and reorder levels (PS6) | Medium | To verify |
| CT11 | `GET /partner/products/seasonal-offers` | No status filter; `status` uses the server date; the service loads up to 100,000 products into memory to build the page | Low | Open |
| CT12 | `/catalog/audit-logs` | Not partner-scoped (doc 7), so a partner cannot ask who changed a product | Medium | Open |
| CT13 | product rows | Two offer systems: a percentage offer with from and to dates on the product, and seasonal windows with their own prices; the dates are text with a time | Low | Open |
| CT14 | list, stats, seasonal offers | A partner with an isolated database is read from it, any other from the shared one, in separate calls; the counts and the rows could disagree | Low | To verify |
| CT15 | list routes | Limit maximums differ: 100 for products and offers, 200 for categories, none for brands | Low | Open |
| CT16 | product rows | `approval_status` is "Approved" for every partner product (they are created approved), so it carries no information here | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| CT3 names on product rows | `category`, `subcategory` and `child_category` come from a second read of the category list | 1 extra request per call |
| CT2 search by item code | `item_code` reads every product and filters | up to 20 requests |
| CT4 own-product counts per category | `get_catalog_totals` counts them from the product rows | up to 20 requests |
| CT8 price sort | highest-price-first reads every product and sorts in the tool | up to 20 requests |
| no totals or filters on the product list | `get_catalog_totals`, and the `brand`, `stock` and `issue` filters, read every page | up to 20 requests |
| CT9 published and archived counts | `get_catalog_stats` makes three one-row calls | 3 extra requests |

### Backend fixes still needed, nothing in the AI layer can replace them

| Backend fix | Question left unanswered | Why |
|---|---|---|
| CT6 inactive brands for a partner | G9: which brands are inactive | the route hides them |
| CT12 partner-scoped catalog audit | who changed or archived a product, and when | no partner-scoped route exists |

## 9. Checklist

- [x] Endpoints collected (section 3)
- [x] Tools reworked one by one, each with its field breakdown (section 5)
- [x] Extra tools added (5.7 and 5.8)
- [x] Questions generated and checked on made-up data (section 7)
- [x] Backend fixes written (section 8)
- [x] `TOOLS.md` rows written to `tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; writes and file exports are out of scope
