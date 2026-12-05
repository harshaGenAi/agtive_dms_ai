# Sub-Dealer catalog (SDL010): module file, 2026-12-04

## 1. Goal
Rework the 2 catalog tools to show the buying side only (what the parent mapped to the sub-dealer), add worked-out margins and flags, read every product for totals, and list removed fields. Offline only: no live check was run.

## 2. Base endpoint
`{BASE}/dealers/{org_id}/...` (dealer_service). The own id comes from the login.

## 3. Backend endpoints used
| Endpoint | Tool |
|---|---|
| `GET /dealers/{org_id}/my-catalog` | `list_sub_dealer_catalog_categories` |
| `GET /dealers/{org_id}/my-catalog-products` | `list_sub_dealer_catalog_products`, `get_sub_dealer_catalog_totals` (every page), `get_sub_dealer_catalog_stock_summary` |
| `GET /orders/my-products` | `get_sub_dealer_catalog_stock_summary` (stock side) |

Not exposed: `/end-user-price` (Retailer only, router.py:1308) and any farmer-price figure.

## 4. Tools before (2)
`list_sub_dealer_catalog_categories`, `list_sub_dealer_catalog_products`.

## 5. Backend behaviour that shaped the tools
- The catalog is what the PARENT mapped to the sub-dealer: `dsp` is the buying price, `is_pending` means not mapped yet.
- `end_user_selling_price` is always null for a non-retailer, so it is dropped, with the farmer-price fields.
- `my-catalog-products` has no upper limit on `limit`; the tools page in steps.
- Both routes accept a dealer id the caller supplies; the tools send the login id.

## 6. Tool by tool

### list_sub_dealer_catalog_categories (changed)
Categories biggest first. **Kept:** category_id, category_name, sub_category_count, product_count, category_count, product_count total, sub_category_count total. **Added:** share_pct. **Removed:** category images and internal codes.

### list_sub_dealer_catalog_products (changed)
One page, 25 default (max 100). **Inputs:** category_id, subcategory_id, search, only (pending, mapped, attention, no_image), skip, limit. **Kept:** sku_code, product_name, brand_name, category_id, category_name, sub_category_id, sub_category_name, mrp, gst_percentage, discount_pct, is_mapped, is_pending. **Added:** buying_price, margin_on_mrp_pct, buying_above_mrp, has_image, attention; note page_totals (products, pending mapping, needing attention, average margin). **Removed:** sku_id, product_code, mapping_id, image_url (replaced by has_image), `dsp` (renamed buying_price), end_user_selling_price, end_user_discount_percentage (always null). The `only` filter reads every product so the total is exact.

### get_sub_dealer_catalog_totals (new)
Over every product: products, mapped, pending mapping, with buying price, buying above MRP, margin on MRP (average, highest, lowest, lowest products), by category, attention counts by issue. **Inputs:** category_id, subcategory_id, search.

### get_sub_dealer_catalog_stock_summary (new)
Catalog and stock side by side, joined by SKU code: catalog products in and out of stock, stock value at buying price and at MRP, potential margin, low stock, stock not in catalog. **Inputs:** low_below (default 10).

## 7. New tools
`get_sub_dealer_catalog_totals`, `get_sub_dealer_catalog_stock_summary`. Tools after: 4.

## 8. Questions
| Question | Class | Tool |
|---|---|---|
| What categories do I have? | Tool | list_sub_dealer_catalog_categories |
| Price of product X from my dealer | Tool | list_sub_dealer_catalog_products (search) |
| Which products are not mapped to me yet? | Tool | list_sub_dealer_catalog_products (only pending) |
| What is my average margin on MRP? | Compute | get_sub_dealer_catalog_totals |
| Which products cost more than MRP? | Tool | list_sub_dealer_catalog_products (only attention) |
| Which catalog products are out of stock? | Combine | get_sub_dealer_catalog_stock_summary |
| Value of my stock at buying price | Combine | get_sub_dealer_catalog_stock_summary |
| What price do I charge farmers? | Gap | end-user price is Retailer only (SD-C4) |

## 9. Backend fixes
| Id | Severity | File and line | Problem |
|---|---|---|---|
| SD-C1 | Medium | dealer_service `my-catalog`, `my-catalog-products` | Take an unvalidated dealer id (like DC2). Tools send the login id. |
| SD-C2 | Low | dealer_service `my-catalog` | Products with no category are missing from the cards (DC4). |
| SD-C3 | Low | dealer_service `my-catalog-products` | `limit` has no maximum (DC5). |
| SD-C4 | Low | router.py:1308 | `end_user_selling_price` is always null for a sub-dealer and `/end-user-price` is Retailer only. |
| SD-C5 | Low | dealer_service | A pending row has no buying price (DC3). |

None is High.

## 10. Checklist
- [x] Fields kept and removed listed.
- [x] Totals and `only` filters read every page; cap reported.
- [x] Odd shapes tested.
- [x] Own id from login; no contacts.
- [x] 25 rows default.
- [x] Tests: `ai-layer/tests/tools/sub_dealer/test_sub_dealer_catalog.py` (9 pass).
- [x] Offline question check against the fixture backend: all non-Gap questions answered.
