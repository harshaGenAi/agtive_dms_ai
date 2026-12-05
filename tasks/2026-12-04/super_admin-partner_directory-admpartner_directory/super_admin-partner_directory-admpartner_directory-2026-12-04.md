# Super Admin partner directory (no menu code: `admpartner_directory`)

Written 2026-12-04. Method: `tasks/MODULE_WORKFLOW.md`. Role-gated with `super_admin_tool()` (org type PLATFORM, role "Super Admin"). Backend-fix id prefix: **AD-P**. Helpers: `ai-layer/tools/super_admin/partner_directory/metrics.py` (field lists and figures; reuses the partner catalog flags and `summarise_catalog` by import). Tests: `ai-layer/tests/tools/super_admin/test_super_admin_partner_directory.py` (+ `super_admin_partner_directory_fixture.py`). Tools: `ai-layer/tools/super_admin/partner_directory/tools.py`.

## 1. Goal and scope

Answer where each partner's own database lives, which are free, failed, inactive or down, and what a partner's own product table holds. Rows are infrastructure and organisations, not people. **Out:** create, update, delete, provision-schema, sync-schema, check-connection, retry (writes or provisioning).

## 2. Base endpoint

`{BASE}/api/v1/partner-directory/...` (`partner_directory_router`, `admin_service/routers/partner_directory_router.py`). Header `Authorization: Bearer <token>`. Every route is `RoleChecker(["Super Admin"])`. `GET /{partner_id}/products` takes a caller-supplied partner id with no ownership check; it is exposed only because the gate is Super Admin only (the same gate on every tool here).

## 3. Backend endpoints

| Route | Status |
|---|---|
| `GET /` (status, partner_synced, search, skip, limit at most 100, default 10) | Tool (one page) and new totals tool (every page) |
| `GET /available` | Tool |
| `GET /partners` (probes every active database) | Tool |
| `GET /{entry_id}` | Tool |
| `GET /{partner_id}/products` (search, category_id, brand_id, status_id, archived, skip, limit, sort_by, sort_dir) | Tool (one page) and new totals tool (every page) |
| `POST /`, `POST /provision-schema/{id}`, `POST /sync-schema/{id}`, `PATCH /{id}`, `DELETE /{id}`, `POST /{id}/check-connection`, `POST /{id}/retry` | Skipped (writes) |

## 4. Tools before the rework (5)

`admin_list_partner_directory`, `admin_list_available_partner_databases`, `admin_list_active_partners_with_db_status`, `admin_get_partner_directory_entry`, `admin_list_partner_isolated_products`. None had a field list. Problems: every entry carried the database login name (`db_user`), port, secret provider and the ids of the staff who created and changed it; the list tool called `/partner-directory` without the trailing slash the route needs (the backend answers 307, which the client does not follow); `search` was described as "name or code" but matches the entry label or database name; the product rows carried 87 fields including a farmer address, document links and a SAP code; nothing counted across pages.

## 5. Tool by tool

### `admin_list_partner_directory`
- **Endpoint and inputs:** `GET /partner-directory/`. Inputs: status, partner_synced, search (entry label or database name), skip, limit (new default 25; backend 10).
- **Total fields from the backend:** 14 per entry (partner_directory_id, partner_id, name, db_host, db_port, db_name, db_user, secret_provider, status, partner_synced, total_schemas, created_by, updated_by, created_at, updated_at; 15 with the id) plus total.
- **Kept (10):** partner_directory_id, partner_id, name (the entry label), db_host, db_name, status, partner_synced, total_schemas, created_at, updated_at.
- **Removed (not added):** `db_port`, `db_user` (connection details), `secret_provider`, `created_by`, `updated_by` (staff ids).
- **Added after processing:** `stage` (plain words), `is_assigned`, `is_usable`, `is_free`, `days_since_created`, `days_since_updated`; the note's `page_totals` (entries, by_status, by_partner_synced, usable, free; this page only).
- **Result in numbers:** 10 kept and 6 added, against 15.
- **Notes and open points:** AD-P1, AD-P3.

### `admin_list_available_partner_databases`
- **Endpoint and inputs:** `GET /partner-directory/available`. No inputs; not paged.
- **Kept (9):** partner_directory_id, partner_id, name, db_host, db_name, status, partner_synced, total_schemas, created_at. **Removed:** as above.
- **Added after processing:** the same 6 flags; the note's `totals` (available_databases, already_linked_to_a_partner).
- **Notes and open points:** the route no longer filters out entries already linked to a partner (AD-P3), so the count of linked ones is shown.

### `admin_list_active_partners_with_db_status`
- **Endpoint and inputs:** `GET /partner-directory/partners`. No inputs; not paged; probes every active, provisioned database with a 5 second limit.
- **Total fields from the backend:** 12 per entry (the entry fields without schemas and staff, plus is_reachable, reason, response_time_ms, checked_at).
- **Kept (11):** partner_directory_id, partner_id, name, db_host, db_name, status, partner_synced, is_reachable, reason, response_time_ms, checked_at. **Removed:** `db_port`.
- **Added after processing:** `reason_label` (plain words for each reason code); note `totals` (partners_checked, reachable, unreachable, unreachable_pct, names of unreachable partners, by_reason, average and maximum response, the three slowest).
- **Notes and open points:** each call opens a connection to every partner database, so it can be slow (AD-P2).

### `admin_get_partner_directory_entry`
- **Endpoint and inputs:** `GET /partner-directory/{entry_id}`; entry_id is the number partner_directory_id. Super Admin only.
- **Kept / removed / added:** as the directory list, for one record.

### `admin_list_partner_isolated_products`
- **Endpoint and inputs:** `GET /partner-directory/{partner_id}/products`. Inputs: partner_id, search (name or product code), category_id, brand_id, status_id, archived (default: not archived), skip, limit (new default 25), sort_by (name, standard_price, selling_price, created_at), sort_dir.
- **Total fields from the backend:** about 87 per product.
- **Kept (32):** sku_id, item_code, product_code, name, approval_status, brand_id, brand_name, category_id, subcategory_id, child_category_id, product_type, item_form, manufacturer_name, hsn_code, status_id, standard_price, selling_price, ceiling_price, gst_percentage, percentage_offer, offer_from, offer_to, feature_products, is_published, is_active, is_archived, created_at, updated_at, plus the flags below.
- **Removed (not added):** a duplicate camelCase and alias spelling of ten fields (`featured_product`, `offerPercentage`, `smartFarming` and so on); document, image, video and infographic links; descriptions, usage and safety texts; dimensions and weights; `farmer_address`, `share_percentage`, `parent_id`, `catalog_source`, `pricing_metadata`, `sap_material_code`, `gst_code`, crop, pack and unit ids, brand authorisation document links; `stock_quantity` and `stock_status` (this route never sends them).
- **Added after processing:** `mrp_discount_pct`, `has_image`, `has_price`, `is_on_offer`, `selling_above_mrp`, `attention` (no price, price above MRP or ceiling, no image, no HSN, no GST, inactive, not published), `days_since_added`; the note's `page_totals`.
- **Result in numbers:** 28 backend fields kept and 7 added, against about 87.
- **Notes and open points:** category names are not available on this route (ids only). AD-P4, AD-P5.

## 6. New tools

### `admin_get_partner_directory_totals` (new)
- **Reason:** "how many partner databases are free", "how many partners are live", "which databases failed" need every entry.
- **Endpoint and inputs:** `GET /partner-directory/`, every page (100 a page, up to 20 pages, 2,000 entries; the note says when cut). Inputs: status, partner_synced, search.
- **Kept:** none of the rows; only counts.
- **Added after processing:** entries, by_status, by_partner_synced, status_by_partner_synced, usable, live, waiting_for_approval, free_databases, linked_to_a_partner, failed and inactive (count and up to 10 names), active_but_not_provisioned, total_schemas, created_last_30_days, newest five, stage_meaning.
- **Tool note:** `scan` (entries_read, entries_matching, complete, warning).

### `admin_get_partner_isolated_product_totals` (new)
- **Reason:** "how many products does this partner have", "which products have no price or image" need every product.
- **Endpoint and inputs:** `GET /partner-directory/{partner_id}/products`, every page (same cap). Inputs: partner_id, search, category_id, brand_id, status_id, archived.
- **Kept:** none of the rows; only totals (the product names appear only as examples of a problem, at most 5 each).
- **Added after processing:** the partner catalog summary: products (count, active, inactive, published, unpublished, featured, on_offer, needing_attention), pricing (average MRP, selling price and discount, cheapest, dearest, above MRP or ceiling), data_quality (no image, HSN, GST), by_brand, by_product_type, recent, attention. Category and stock parts are removed because this route cannot fill them.
- **Tool note:** `scan` (products_read, products_matching, complete, warning).
- **Notes and open points:** a partner database that is not active gives a clear failure (400), not a partial total.

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| Which partner databases are inactive or failed? | Tool | admin_list_partner_directory (status), admin_get_partner_directory_totals |
| How many are free for a new partner? | Compute | admin_get_partner_directory_totals (`free_databases`), admin_list_available_partner_databases |
| How many partners are live or waiting for approval? | Compute | directory totals |
| Where does a partner's database live? | Tool | list or entry (db_host, db_name) |
| Which partner databases are down now, and why? | Compute | admin_list_active_partners_with_db_status (`reason_label`, totals) |
| How many products does a partner have? Which have no price or image? | Compute | admin_get_partner_isolated_product_totals |
| List a partner's products | Tool | admin_list_partner_isolated_products |
| What is the database user or password? | Skipped | never exposed |
| Create, retry or check a connection | Skipped | writes |
| Product stock in a partner database | Gap | the route has no stock figure |

## 8. Backend fixes

| Id | Problem | Impact | Status | What the AI layer does |
|---|---|---|---|---|
| AD-P1 | The list route is registered as `/` (`partner_directory_router.py:34`); a request without the trailing slash gets a 307 the AI client does not follow. | Medium | Open | The tool calls `/partner-directory/`. |
| AD-P2 | Entries send `db_user`, `db_port`, `secret_provider` and the ids of staff (`partner_directory_schema.py` `PartnerDirectoryResponse`); `/partners` probes every active database on each call, unpaged (`partner_directory_service.py:378`-`:404`). | Medium | Open | Dropped by the field lists; asserted in tests. |
| AD-P3 | `search` matches the entry label and database name only (`partner_directory_repository.py:62`-`:66`), not a partner code; `/available` no longer filters out linked entries (`:93`-`:103`). | Low | Open | Tool text corrected; linked count shown. |
| AD-P4 | The product route returns the whole product row, including `farmer_address`, document links and a SAP code (`product_serializers.py:118`); `archived` always defaults to false, so archived products need an explicit flag; no ownership check on `partner_id` (Super Admin only). | Medium | Open | Field list; the description says not archived by default. |
| AD-P5 | A non-active or unprovisioned partner database answers 400 with a message the AI layer does not pass on (`partner_directory_service.py:428`-`:439`). | Low | Open | The tool reports the failure with its status. |

## 9. Checklist and result

- [x] 5 tools reworked, 2 new (directory totals, product totals).
- [x] No database login, port, secret provider, staff id, farmer address or document link in any answer (asserted).
- [x] Totals read every page (130 entries, 130 products) and match plain counts; the cap is reported in the note.
- [x] List tools ask for 25 rows when no limit is given.
- [x] Offline check: `tests/tools/super_admin/test_super_admin_partner_directory.py`, 64 tests passed (including every tool against 8 odd reply shapes).
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md` for the lead to merge.
