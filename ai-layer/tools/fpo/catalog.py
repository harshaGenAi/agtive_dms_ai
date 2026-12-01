"""FPO product catalogue and crops: product_service/router.py, crop_service/router.py.

/products/dashboard, /products/filter-options and /products/mobile/{sku_id} accept org_type FPO and
serve the catalogue for the FPO's buying tier (a verified FPO buys from the Partner, an unverified
one from a Dealer); they hold product data, not tenant records. /crops is global master data for
any logged-in user. Role: "Fpo".

Not exposed: GET /products/ and /products/{sku_id} (their role list does not include FPO, so the
backend refuses it); POST /products/by-type (a POST); the weather, suggestions and nearest-retailer
routes (location based, not an FPO question); /products/admin-catalog and for-partner routes (Super
Admin); product reviews (other buyers' names); the cart and wishlist (consumer shopping state, not
FPO business questions); brand, UOM, pack and status masters (partner/admin roles only).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Required, Skip, Text, call, fpo_tool

ROLES = ("Fpo", "FPO")


@fpo_tool(roles=ROLES)
async def get_fpo_catalog_home(config: RunnableConfig):
    """The product catalogue home for the FPO: categories, brands, crops, best sellers, recommended products, offers and today's deals. Use for "what products can I buy" or "any offers today". For filter choices use get_fpo_product_filter_options; for one product use get_fpo_product_details."""
    return await call(config, "/products/dashboard")


@fpo_tool(roles=ROLES)
async def get_fpo_product_filter_options(config: RunnableConfig):
    """Every category, crop, brand and supplier that has products for the FPO, plus the price range. Use for "which brands are available" or "what is the price range". For the products themselves use get_fpo_catalog_home."""
    return await call(config, "/products/filter-options")


@fpo_tool(roles=ROLES)
async def get_fpo_product_details(config: RunnableConfig, sku_id: Required("Product SKU id, from get_fpo_catalog_home")):
    """Details of one product: header, brand, merchant, pricing, bulk pricing and the retailers selling it. Use for "price of this product". Needs the SKU id from get_fpo_catalog_home. For browsing products use get_fpo_catalog_home."""
    return await call(config, "/products/mobile/{sku_id}", dict(sku_id=sku_id))


@fpo_tool(roles=ROLES)
async def list_fpo_crops(
    config: RunnableConfig,
    search: Text("Crop name") = None,
    crop_category_id: Text("Crop category id") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The crop master list: crop name, crop category, scientific name and growing season. Use for "which crops are listed" or to find a crop id. Search by crop name or category. Returns one page with the total."""
    return await call(config, "/crops/", dict(search=search, crop_category_id=crop_category_id, skip=skip, limit=limit))
