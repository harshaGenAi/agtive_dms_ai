# Super Admin catalog (AD-C): module file, 2026-12-04

## 1. Goal and scope

Product Catalog Setup for the platform: every tool keeps only the fields a question needs, adds worked-out fields (shares, flags, status today) and totals tools read every page. In: stat cards, seasonal offers (all partners and one partner), one partner's summary and products, the catalogue audit trail, plus new totals tools. Out: all writes (create, update, delete, approve), edit-form fetches, the shared `/products` and `/products/{sku_id}` reads (any sku id works for any caller). Backend-fix prefix **AD-C**. Files: `ai-layer/tools/super_admin/catalog/tools.py`, `super_admin_catalog_metrics.py`, `super_admin_catalog_totals.py`; tests `tests/tools/super_admin/test_super_admin_catalog.py`, `tests/fixtures/super_admin/catalog.py`.

Scoping: every route is Super Admin / Platform Admin / Admin (`SUPER_ADMIN_ROLES`, product_service/router.py:43); the tools are gated to Super Admin. The partner-scoped routes take a partner id from the model. That is acceptable only because the whole portal is Super Admin only and every partner is in scope. The category list (`/categories/`, any logged-in user) is global master data with no ownership, read for names.

## 2. Base endpoints

`{base}/api/v1/products/admin-catalog/*`, `{base}/api/v1/catalog/audit-logs`, `{base}/api/v1/categories/`. Header: `Authorization: Bearer <the user's token>`.

## 3. Backend endpoints of the module

| Route | Used by | Status |
|---|---|---|
| GET /products/admin-catalog/stats | admin_get_catalog_stats | Tool |
| GET /products/admin-catalog/seasonal-offers | admin_list_seasonal_offers, admin_get_seasonal_offer_totals | Tool |
| GET /products/admin-catalog/partners/{partner_id}/summary | admin_get_partner_catalog_summary | Tool |
| GET /products/admin-catalog/partners/{partner_id}/products | admin_list_partner_catalog_products, admin_get_partner_catalog_totals | Tool |
| GET /products/admin-catalog/partners/{partner_id}/seasonal-offers | admin_list_partner_seasonal_offers, admin_get_seasonal_offer_totals | Tool |
| GET /catalog/audit-logs | admin_list_catalog_audit_logs, admin_get_catalog_audit_totals | Tool |
| GET /categories/ | names only (internal lookup in the tools) | Tool |
| POST/PUT/DELETE product, category, brand routes, approve | none | Skipped (writes) |
| GET /products/for-partner/{id}/{sku}, /products/non-partner/{sku}, GET /products, GET /products/{sku_id} | none | Skipped (edit forms; no ownership check on the sku) |

## 4. Tools before the rework (6)

`admin_get_catalog_stats`, `admin_list_seasonal_offers`, `admin_get_partner_catalog_summary`, `admin_list_partner_catalog_products`, `admin_list_partner_seasonal_offers`, `admin_list_catalog_audit_logs`: each a bare pass-through of the route (the product row was sent whole, 87 fields; the audit row with the raw `changes` blob). After: 6 reworked + 3 new = **9**.

## 5. Tool by tool

### admin_get_catalog_stats
- **Endpoint and inputs**: `GET /products/admin-catalog/stats`; `parent_id` (optional). Not exposed: none.
- **Fields from the backend**: 4 (total, active, inactive, seasonal_count).
- **Kept**: all four.
- **Removed**: none.
- **Added**: `active_pct`, `inactive_pct`, `seasonal_pct` (shares of total), `scope` (says archived products and partners with their own database are not counted).
- **Result**: 4 kept + 4 added.
- **Notes**: AD-C1.

### admin_list_seasonal_offers (new input `status`)
- **Endpoint and inputs**: `GET /products/admin-catalog/seasonal-offers`; `parent_id`, `search`, `skip`, `limit` (25 default), new `status` (active/upcoming/expired: reads every page and filters here, exact total).
- **Fields from the backend**: 17 per offer (nested `states` list).
- **Kept (13)**: name, product_code, category_id, parent_id (owner id), standard_price, selling_price, ceiling_price, seasonal_price, start_date, end_date, festival, states, status.
- **Removed**: sku_id, season_id (internal ids); image_url (link); catalog_source (internal tag).
- **Added**: `category` (name), `status_today` (India date; the backend `status` uses the server date), `seasonal_discount_pct`, `seasonal_vs_mrp_pct`, `days_left`, `days_to_start`; note `page_totals` (offers, by_status, average discount).
- **Result**: 13 kept + 6 added vs 17.

### admin_get_partner_catalog_summary
- **Endpoint**: `GET .../partners/{partner_id}/summary`; `partner_id` required.
- **Fields from the backend**: 6 (total, active, inactive, archived, seasonal_count, source).
- **Kept**: total, active, inactive, archived, seasonal_count. **Removed**: `source` (turned into `catalog_location`).
- **Added**: `active_pct`, `inactive_pct`, `seasonal_pct`, `archived_pct_of_all`, `catalog_location` (own database or shared), `scope`.

### admin_list_partner_catalog_products
- **Endpoint and inputs**: `GET .../partners/{partner_id}/products`; `partner_id`, `search`, `category_id`, `brand_id`, `status_id`, `archived`, `skip`, `limit` (25 default), `sort_by`, `sort_dir`.
- **Fields from the backend**: about 87 per product (duplicates of the offer and feature fields under three spellings).
- **Kept (24)**: item_code, name, approval_status, brand_name, category_id, subcategory_id, child_category_id, product_type, item_form, manufacturer_name, hsn_code, standard_price, selling_price, ceiling_price, gst_percentage, percentage_offer, offer_from, offer_to, feature_products, is_published, is_active, is_archived, created_at, updated_at.
- **Removed**: sku_id, brand_id, crop_id, pack_size_id, uom_id, sales_uom_id, status_id, parent_id (internal ids); sap_material_code, gst_code, pricing_metadata, series_name, marketing_company (internal codes); image_url, document_url(s), image_urls, lifestyle_image_urls, infographic_urls, video_urls, brand_auth_document_url, agency_credentials_document_url (storage links); short and long description, problem_statement, key_features, composition, storage_guidelines, region_suitability, limitations, safety_measures, compatibility, application_method, application_stage, dosage, usage_instructions, pests_diseases, regulatory_approvals, disclaimer, target_crops (text blocks); weights and dimensions (6); farmer_address (an address, privacy); share_percentage, catalog_source, smart_forming, feature_products_order; the repeated spellings featured_product, feature_order, offer_percentage, smart_farming, featuredProduct, featureOrder, offerPercentage, offerFrom, offerTo, smartFarming.
- **Added**: `category`, `subcategory`, `child_category` (names), `mrp_discount_pct`, `has_price`, `has_image`, `is_on_offer`, `selling_above_mrp`, `days_since_added`, `attention` (no price, selling price above MRP, above ceiling, no image, no HSN, no GST, inactive, not published); note `page_totals`.
- **Result**: 24 kept + 10 added vs about 87. No stock in this route (AD-C2).

### admin_list_partner_seasonal_offers (new input `status`)
Same fields, removals and additions as `admin_list_seasonal_offers`; route `GET .../partners/{partner_id}/seasonal-offers`; `partner_id` required.

### admin_list_catalog_audit_logs
- **Endpoint and inputs**: `GET /catalog/audit-logs`; `entity_type`, `entity_id`, `skip`, `limit` (25 default).
- **Fields from the backend**: 9 (audit_id, entity_type, entity_id, action_type, changes, created_at, performed_by_name, product_code, product_name).
- **Kept**: entity_type, entity_id, action_type, created_at, performed_by_name (name only, masked), product_code, product_name (masked).
- **Removed**: audit_id (internal id); `changes` (the raw before/after snapshot: it can hold links, addresses, contacts; replaced by the two fields below).
- **Added**: `created_on`, `days_ago`, `changed_fields` (names, up to 12), `change_details` (from and to of up to six fields; links, files, contacts and secret-looking fields are named with the value hidden); note `page_totals`.
- **Result**: 7 kept + 4 added vs 9.

## 6. New tools

| Tool | Reason | Endpoint |
|---|---|---|
| `admin_get_partner_catalog_totals` | "which products of this partner have no price", by category/brand, average discount: needs every product. Reuses the partner `summarise_catalog` without stock. | partner products route, all pages, plus `/categories/` |
| `admin_get_seasonal_offer_totals` | counts of offers by status today, owner, festival, category, state, ending soon; platform-wide or one partner | offers routes, all pages |
| `admin_get_catalog_audit_totals` | changes in the last 7 and 30 days, by record type, action, person, most changed products | audit route, all pages |

Entry for each: inputs `partner_id` (required for the first), optional filters; output is one worked-out record (see tools-md-rows.md for the field list). Scan cap is the shared 20 pages of 100; the note says `scan.complete` and warns when hit.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many products are active? | Tool | admin_get_catalog_stats (shared database only, scope stated) |
| How many products does partner X have, how many archived? | Tool | admin_get_partner_catalog_summary |
| What share of partner X products is inactive? | Compute | summary `inactive_pct` |
| Which products of partner X have no price / no image / sell above MRP? | Compute | admin_get_partner_catalog_totals `attention`, or list with `attention` |
| Products by category or brand for partner X | Compute | admin_get_partner_catalog_totals |
| Average discount against MRP for partner X | Compute | totals `pricing.avg_discount_pct` |
| What did partner X add this month? | Compute | totals `recent` |
| Which offers are running now / start soon / end this week? | Compute | admin_list_seasonal_offers `status`, admin_get_seasonal_offer_totals |
| Which festival has the most offers? | Compute | admin_get_seasonal_offer_totals `by_festival` |
| Who changed brand X, what changed on product Y? | Tool | admin_list_catalog_audit_logs |
| How many catalogue changes this month, who changes most? | Compute | admin_get_catalog_audit_totals |
| Stock of a partner product | Gap | not in these routes (use analytics inventory tools) |
| Platform-wide product totals including isolated partners | Gap | needs a per-partner loop (AD-C1) |
| Catalogue master lists (categories, brands, UOM, pack sizes) | Gap | not part of this module's tools |

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| AD-C1 | Medium | Open | `admin-catalog/stats` and `admin-catalog/seasonal-offers` read only the shared database (product_service/router.py:866-925, comment at 952); partners with their own database are under-counted. Tools say so and send partner questions to the per-partner tools. |
| AD-C2 | Low | Open | The admin product row has no stock, no product code and no category names (ids only). Names come from `/categories/`. |
| AD-C3 | Medium | Open | `catalog_audit_log.changes` is a raw before/after snapshot that can hold farmer address, document links and any field of the product (audit_log_repository.py:48-60). Tool hides links, contacts and secret-looking fields. |
| AD-C4 | **High** | Open | `/catalog/audit-logs` allows Sub-Dealer, Sub-Dealer Admin and Sub Dealer roles (audit_log_router.py:13-15) but scopes only org type PARTNER (line 35): a sub-dealer sees the whole platform's catalogue trail with staff names. Not exposed through any other portal's tool today. |
| AD-C5 | Low | Open | Offer `status` uses the server date, not the India date (partner_service/product_service.py:929); the tools add `status_today`. |

## 9. Checklist

- [x] Every tool keeps only needed fields; removed fields listed above.
- [x] Worked-out fields added; totals read every page (cap and `scan.complete` said).
- [x] 3 new tools, names prefixed `admin_`, role gate unchanged.
- [x] No link, address, contact or secret reaches the output (asserted in tests).
- [x] Tolerates list, None, string and odd shapes (63 parametrised cases).
- [x] `tools-md-rows.md` written with real field lists; TOOLS.md not edited.

## 10. Offline question check

`tests/tools/super_admin/test_super_admin_catalog.py`: 77 tests pass (expected values worked out from the fixture in plain code: shares, flags, status today by date, totals over 230 rows across 3 pages, audit counts for 7 and 30 days). One bug found and fixed by the check: audit `change_details` showed storage links; links are now hidden. No WRONG left. Gaps listed in section 7.
