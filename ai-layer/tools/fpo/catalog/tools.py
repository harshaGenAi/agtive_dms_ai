"""FPO product catalogue and crops (menu code: none, see tasks/2026-12-04/fpo-catalog-fpocatalog/).

Routes: product_service/router.py GET /products/dashboard, /products/filter-options and /products/mobile/{sku_id} accept org_type FPO
and serve the catalogue for the FPO's buying tier: a verified FPO buys from the Partner (the Partner's catalogue price, restated per
bulk unit, no retailer, no dealer); an FPO not yet verified buys from a Dealer (the dealer's price and stock, a dealer list). An FPO
never sees retailers or retailer prices. crop_service/router.py GET /crops/ is global master data for any logged-in user. Role: "Fpo".

Every tool keeps the fields an FPO question needs and adds worked-out ones (fpo_catalog_metrics.py): the cheapest product and the
price range of each rail, the saving against MRP, the cheapest and nearest dealer, the facet totals. The fields left out, and why,
are in tasks/2026-12-04/fpo-catalog-fpocatalog/.

Not exposed: GET /products/ and /products/{sku_id} (their role list does not include FPO, so the backend refuses it); POST
/products/by-type (the main catalogue search is a POST, a gap); /products/public/{sku_id} (priced as a guest, so wrong for an FPO);
the weather, suggestions and nearest-dealer routes (location based, not an FPO question); /products/admin-catalog and for-partner
routes (Super Admin); product reviews beyond the three the page shows (other buyers' names); the cart and wishlist (shopping state);
brand, UOM, pack and status masters (partner/admin roles only).
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Num, Required, Skip, Text, call, fpo_tool
from tools.farmer.catalog.metrics import CROP_FIELDS, add_crop_figures
from tools.fpo.catalog import metrics as cm

ROLES = ("Fpo", "FPO")
DEFAULT_CROPS = 25


@fpo_tool(roles=ROLES)
async def get_fpo_catalog_home(
    config: RunnableConfig,
    partner_id: Text("Only products of this supplier (partner id from the suppliers list of this tool or get_fpo_product_filter_options)") = None,
    rows_per_rail: Num("Products listed in each rail, 1 to 50 (10 when not given)", ge=1, le=50) = None,
):
    """The catalogue home for the signed-in FPO, as slim rails of products: best sellers, today's offers, recommended, recently viewed and growth promoters (up to 10 each, rows_per_rail changes that), plus the categories, crops and suppliers that have products. Each product has name, brand, category, crop, supplier, pack size, price, MRP, discount, what you save, the price per bulk unit (for example per tonne), the per-pack price, stock and rating; for an FPO not yet verified it also names the dealer whose price it is. catalogue_summary has, for every rail, the count of products, the cheapest, the price range, how many have an offer, the best discount and how many are in stock, and says whether the FPO buys from a Partner or a Dealer. Use for "what products can we buy", "any offers today" or "cheapest product on the home page". For filter choices and totals use get_fpo_product_filter_options; for one product use get_fpo_product_details."""
    n = rows_per_rail or cm.RAIL_ROWS
    return await call(config, "/products/dashboard", dict(
            parent_id=partner_id, category_limit=cm.BACKEND_RAIL_MAX, brand_limit=cm.BACKEND_RAIL_MAX, crop_limit=cm.BACKEND_RAIL_MAX,
            best_seller_limit=cm.BACKEND_RAIL_MAX, partner_limit=cm.BACKEND_RAIL_MAX, rec_product_limit=cm.BACKEND_RAIL_MAX,
            today_off_limit=cm.BACKEND_RAIL_MAX, growth_profile_limit=cm.BACKEND_RAIL_MAX, campaign_product_limit=1),
            fields=cm.HOME_FIELDS, enrich=cm.home_enricher(n), record=True)


@fpo_tool(roles=ROLES)
async def get_fpo_product_filter_options(config: RunnableConfig):
    """Every category, crop, brand and supplier that has products in the FPO's catalogue, each with its product count (biggest first), the price range and totals: how many products the catalogue holds, how many categories, crops, brands and suppliers, and the biggest category, brand and crop. Use for "which brands are available", "how many products are there", "which supplier has the most products" or "what is the price range". The price range is the catalogue price per pack, not per bulk unit. For the products themselves use get_fpo_catalog_home."""
    return await call(config, "/products/filter-options", None, fields=cm.FILTER_FIELDS, enrich=cm.add_filter_figures, record=True)


@fpo_tool(roles=ROLES)
async def get_fpo_product_details(config: RunnableConfig, sku_id: Required("Product SKU id, from get_fpo_catalog_home")):
    """Everything an FPO asks about one product: description, how to use, dosage, when to use, composition, the problem it solves, pests and diseases, storage, safety, limitations, approvals, pack size, MRP, price, discount and saving, the price per bulk unit (for example per tonne) with the per-pack price and the pack-to-bulk ratio, GST percent, stock, rating and review count, the supplier, and whether the FPO buys from the Partner or from a Dealer. For an FPO not yet verified it also lists the dealers that stock it (name, city, distance, minimum order, stock, price) with the cheapest, the nearest and the price range. The latest three reviews and related products are included. Retailers are never shown to an FPO. Contact details and image links are not returned. Needs the SKU id from get_fpo_catalog_home. Use for "price of this product", "how do I use it" or "is it in stock"."""
    return await call(config, "/products/mobile/{sku_id}", dict(sku_id=sku_id), fields=cm.DETAIL_FIELDS,
                      enrich=cm.add_product_detail_figures, record=True)


@fpo_tool(roles=ROLES)
async def list_fpo_crops(
    config: RunnableConfig,
    search: Text("Crop name") = None,
    crop_category_id: Text("Crop category id") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 200 (25 when not given)", ge=1, le=200) = None,
):
    """The active crops in the catalogue: crop id, name, crop category, scientific name, growing season and a short description, with the total in rows_total. Use to turn a name such as "paddy" into the crop id that content searches accept, or for "which crops are listed". The note has this page's crops by growing season. Search by crop name or crop category id."""
    return await call(config, "/crops/", dict(search=search, crop_category_id=crop_category_id, is_active="true", skip=skip,
                                              limit=limit or DEFAULT_CROPS), fields=CROP_FIELDS, enrich=add_crop_figures)
