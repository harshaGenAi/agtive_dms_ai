"""Products, retailers, crops and reviews a farmer can browse.

Routes: product_service/router.py (/products/suggestions needs login, /products/public/{sku_id} is open,
/categories/tree is open to the Farmer role via ALL_USERS), cart_service/router.py (/cart/retailers/{sku_id},
price per retailer), crop_service/router.py (/crops, any logged-in user), review_service/router.py
(/reviews/products/{sku_id}, no auth). All are global master data, not tenant data.

Not exposed: POST /products/by-type (the main catalogue search is a POST), GET /products/ (role list
excludes Farmer), /products/mobile/{sku_id} (logs a product view, so a write side effect; the public
route gives the same details), /products/dashboard (huge home payload), weather, partner/admin catalogue
routes, brands/UOM/pack-size lookups (partner and admin only), crop create/update/delete.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Limit, Num, Required, Skip, Text, call, farmer_tool

ROLES = ("Farmer",)

# Sent as query text; the backend parses the number. Kept as Text so the shared tool tests can fill every argument.
Lat = Text("Farmer's latitude in decimal degrees, optional; sorts retailers by distance")
Lon = Text("Farmer's longitude in decimal degrees, optional; sorts retailers by distance")


@farmer_tool(roles=ROLES)
async def search_farmer_products(
    config: RunnableConfig,
    query: Text("Product, brand or crop name to search") = None,
    category_id: Text("Category id") = None,
    brand_id: Text("Brand id") = None,
    crop_id: Text("Crop id, from list_farmer_crops") = None,
    source: Text("Optional list type: search, wishlist, cart, recent, similar, popular") = None,
    limit: Num("Rows to return, 1 to 20", ge=1, le=20) = None,
):
    """Finds products in the catalogue by name, brand, category or crop, with price and SKU id. Use for "which fertilizer for paddy" or "show me urea products". Returns at most 20. For one product's details use get_farmer_product_details; for who sells it use list_retailers_selling_product."""
    return await call(config, "/products/suggestions", dict(
            query=query, category_id=category_id, brand_id=brand_id, crop_id=crop_id, source=source, limit=limit))


@farmer_tool(roles=ROLES)
async def get_farmer_product_details(
    config: RunnableConfig,
    sku_id: Required("Product SKU id from search_farmer_products"),
    latitude: Lat = None,
    longitude: Lon = None,
):
    """Details of one product: description, usage, price, pack sizes and the retailers that sell it. Needs the SKU id from search_farmer_products. Use for "tell me about this product" or "how do I use it". For reviews use list_farmer_product_reviews."""
    return await call(config, "/products/public/{sku_id}", dict(sku_id=sku_id, latitude=latitude, longitude=longitude))


@farmer_tool(roles=ROLES)
async def list_retailers_selling_product(
    config: RunnableConfig,
    sku_id: Required("Product SKU id from search_farmer_products"),
    latitude: Lat = None,
    longitude: Lon = None,
):
    """Every retailer that sells one product, with that retailer's price and distance. Needs the SKU id from search_farmer_products. Use for "where can I buy X and at what price". Optional latitude and longitude sort by distance. For the product description use get_farmer_product_details."""
    return await call(config, "/cart/retailers/{sku_id}", dict(sku_id=sku_id, latitude=latitude, longitude=longitude))


@farmer_tool(roles=ROLES)
async def list_farmer_product_categories(config: RunnableConfig):
    """The product category tree (fertilizers, seeds, pesticides and so on) with category ids. Use for "what kinds of products are there" or to get a category id for search_farmer_products. It lists no products itself."""
    return await call(config, "/categories/tree")


@farmer_tool(roles=ROLES)
async def list_farmer_crops(
    config: RunnableConfig,
    search: Text("Crop name") = None,
    crop_category_id: Text("Crop category id") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 200", ge=1, le=200) = None,
):
    """The crops in the catalogue: crop name, crop category, scientific name, growing season and crop id. Use to turn a name such as "paddy" into the crop id that product, content and FAQ searches accept. For the crops the farmer grows use get_my_farm_land_and_crops."""
    return await call(config, "/crops/", dict(search=search, crop_category_id=crop_category_id, skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def list_farmer_product_reviews(
    config: RunnableConfig,
    sku_id: Required("Product SKU id"),
    skip: Skip = None,
    limit: Limit = None,
):
    """The average rating, review count and farmer reviews for one product. Needs the SKU id from search_farmer_products. Use for "is this product any good" or "what do farmers say about it". For description and price use get_farmer_product_details."""
    return await call(config, "/reviews/products/{sku_id}", dict(sku_id=sku_id, skip=skip, limit=limit))
