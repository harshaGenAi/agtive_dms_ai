"""Products, retailers, crops and reviews a farmer can browse.

Routes: product_service/router.py (/products/suggestions needs login, /products/public/{sku_id} is open,
/categories/tree is open to the Farmer role via ALL_USERS), cart_service/router.py (/cart/retailers/{sku_id},
price per retailer), crop_service/router.py (/crops and /crops/categories, any logged-in user), review_service/router.py
(/reviews/products/{sku_id}, no auth). All are global master data, not tenant data.

Every tool keeps the fields a farmer question needs and adds worked-out ones (see farmer_catalog_metrics.py): the cheapest
and nearest retailer, the price range, savings against MRP, the star breakdown of reviews. The fields left out, and why, are
in tasks/2026-12-04/farmer-catalog-frmcatalog/.

Not exposed: POST /products/by-type (the main catalogue search is a POST), GET /products/ (role list
excludes Farmer), /products/mobile/{sku_id} (logs a product view, so a write side effect; the public
route gives the same details), /products/dashboard (huge home payload), weather, partner/admin catalogue
routes, brands/UOM/pack-size lookups (partner and admin only), crop create/update/delete, review writes and photo upload.
"""
import json

from langchain_core.runnables import RunnableConfig

from tools._base import Flag, Num, Required, Skip, Text, call, farmer_tool, package_result
from tools.farmer.catalog.metrics import (CATEGORY_FIELDS, CROP_CATEGORY_FIELDS, CROP_FIELDS, DEFAULT_RETAILERS, DEFAULT_SEARCH,
                                     DETAIL_FIELDS, RETAILER_FIELDS, SEARCH_FIELDS, add_category_figures,
                                     add_crop_category_figures, add_crop_figures, add_product_detail_figures,
                                     retailers_enricher, review_figures, search_enricher)

ROLES = ("Farmer",)
REVIEW_PAGE = 100
REVIEW_MAX_PAGES = 10          # 1,000 reviews; the note says when a product has more

# Sent as query text; the backend parses the number. Kept as Text so the shared tool tests can fill every argument.
Lat = Text("Farmer's latitude in decimal degrees, optional; sorts retailers by distance")
Lon = Text("Farmer's longitude in decimal degrees, optional; sorts retailers by distance")


@farmer_tool(roles=ROLES)
async def search_farmer_products(
    config: RunnableConfig,
    query: Text("Product, brand or crop name to search") = None,
    category_id: Text("Category id, from list_farmer_product_categories") = None,
    brand_id: Text("Brand id") = None,
    crop_id: Text("Crop id, from list_farmer_crops") = None,
    source: Text("Optional list type: search, wishlist, cart, recent, similar, popular") = None,
    latitude: Lat = None,
    longitude: Lon = None,
    limit: Num("Rows to return, 1 to 20 (20 when not given)", ge=1, le=20) = None,
):
    """Finds products in the catalogue by name, brand, category or crop. Each has the SKU id, name, brand, type, target crops, pack size, MRP, the price (the nearest or cheapest retailer's), the percent and rupees saved, whether an offer is on and that retailer's name and distance. The note gives the cheapest product and the price range of the results. The backend has no total or next page: 20 is the most it returns, and the note says when there may be more, so narrow the search. Use for "which fertilizer for paddy", "show me urea products" or "cheapest pesticide". For one product's details use get_farmer_product_details; for who sells it use list_retailers_selling_product."""
    n = limit or DEFAULT_SEARCH
    return await call(config, "/products/suggestions", dict(
            query=query, category_id=category_id, brand_id=brand_id, crop_id=crop_id, source=source, latitude=latitude,
            longitude=longitude, limit=n),
            fields=SEARCH_FIELDS, enrich=search_enricher(n))


@farmer_tool(roles=ROLES)
async def get_farmer_product_details(
    config: RunnableConfig,
    sku_id: Required("Product SKU id from search_farmer_products"),
    latitude: Lat = None,
    longitude: Lon = None,
):
    """Everything a farmer asks about one product: description, how to use, dosage, when to use, composition, the problem it solves, pests and diseases, storage, safety, limitations, approvals, pack size, MRP, price, savings, stock, rating and review count, the cheapest and nearest retailer with the price range, the five closest or cheapest retailers, the latest three reviews and related products. Contact details and image links are not returned. Needs the SKU id from search_farmer_products. Use for "tell me about this product", "how do I use it" or "is it in stock". For all retailers use list_retailers_selling_product; for every review use list_farmer_product_reviews."""
    return await call(config, "/products/public/{sku_id}", dict(sku_id=sku_id, latitude=latitude, longitude=longitude),
                      fields=DETAIL_FIELDS, enrich=add_product_detail_figures, record=True)


@farmer_tool(roles=ROLES)
async def list_retailers_selling_product(
    config: RunnableConfig,
    sku_id: Required("Product SKU id from search_farmer_products"),
    latitude: Lat = None,
    longitude: Lon = None,
    place: Text("Only retailers whose city, state, pincode or address contains this text") = None,
    max_price: Num("Only retailers priced at or below this amount", ge=0) = None,
    limit: Num("Retailers to show, 1 to 100 (25 when not given)", ge=1, le=100) = None,
):
    """Every retailer that sells one product, with its own price. Each has the shop name, address, city, state, pincode, distance (when latitude and longitude are given), minimum order quantity, MRP, price, percent and rupees saved, GST and whether an offer is on. The backend lists all retailers, so the note is exact: retailers_total, the cheapest retailer, the nearest, the price range (lowest, highest, spread, average) and how many have an offer. Phone numbers are not returned. Rows come nearest first with coordinates, else cheapest first. Use for "where can I buy X and at what price", "cheapest shop for X" or "who sells it near Nashik" (place). For the product description use get_farmer_product_details."""
    return await call(config, "/cart/retailers/{sku_id}", dict(sku_id=sku_id, latitude=latitude, longitude=longitude),
                      fields=RETAILER_FIELDS, enrich=retailers_enricher(place, limit or DEFAULT_RETAILERS, max_price), record=True)


@farmer_tool(roles=ROLES)
async def list_farmer_product_categories(config: RunnableConfig):
    """The product category tree (fertilizers, seeds, pesticides and so on) with category id, name, type, description and GST percent, children nested under their parent. The note counts the top-level and all categories. Use for "what kinds of products are there" or to get a category id for search_farmer_products. It lists no products itself."""
    return await call(config, "/categories/tree", fields=CATEGORY_FIELDS, enrich=add_category_figures)


@farmer_tool(roles=ROLES)
async def list_farmer_crops(
    config: RunnableConfig,
    search: Text("Crop name") = None,
    crop_category_id: Text("Crop category id, from list_farmer_crop_categories") = None,
    skip: Skip = None,
    limit: Num("Rows to return, 1 to 200 (25 when not given)", ge=1, le=200) = None,
):
    """The active crops in the catalogue: crop id, name, crop category, scientific name, growing season and a short description, with the total. Use to turn a name such as "paddy" into the crop id that product, content and FAQ searches accept. The note has the total and this page's crops by season. For the crops the farmer grows use get_my_farm_land_and_crops; for crop groups use list_farmer_crop_categories."""
    return await call(config, "/crops/", dict(search=search, crop_category_id=crop_category_id, is_active="true", skip=skip,
                                              limit=limit or 25), fields=CROP_FIELDS, enrich=add_crop_figures)


@farmer_tool(roles=ROLES)
async def list_farmer_crop_categories(config: RunnableConfig):
    """The crop groups (cereals, pulses, vegetables, fruits and so on) with category id, name and how many crops each holds. Use for "what kinds of crops are listed" or to get a crop_category_id for list_farmer_crops."""
    return await call(config, "/crops/categories", fields=CROP_CATEGORY_FIELDS, enrich=add_crop_category_figures)


@farmer_tool(roles=ROLES)
async def list_farmer_product_reviews(
    config: RunnableConfig,
    sku_id: Required("Product SKU id"),
    stars: Num("Only reviews with this star rating, 1 to 5", ge=1, le=5) = None,
    with_text: Flag("true = only reviews that have written text") = None,
    skip: Skip = None,
    limit: Num("Reviews to show, 1 to 100 (10 when not given)", ge=1, le=100) = None,
):
    """The rating picture for one product, worked out over every review (up to 1,000 are read): average rating, review count, how many reviews gave 5, 4, 3, 2 and 1 stars with their shares, the positive (4 to 5 stars) and negative (1 to 2) shares, how many have text or photos, and the newest first page of reviews with rating, text, reviewer name and date. Use for "is this product any good", "what do farmers say about it" or "any bad reviews". Filter with stars or with_text. For description and price use get_farmer_product_details."""
    path = "/reviews/products/{sku_id}"
    first = await call(config, path, {"sku_id": sku_id, "skip": 0, "limit": REVIEW_PAGE})
    body = json.loads(first[0])
    if not body.get("ok"):
        return first
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    reviews = [r for r in data.get("reviews") or [] if isinstance(r, dict)] if isinstance(data.get("reviews"), list) else []
    total = data.get("total") if isinstance(data.get("total"), int) else len(reviews)
    for i in range(1, min(-(-total // REVIEW_PAGE), REVIEW_MAX_PAGES)):
        page = json.loads((await call(config, path, {"sku_id": sku_id, "skip": i * REVIEW_PAGE, "limit": REVIEW_PAGE}))[0])
        got = page["data"].get("reviews") if page.get("ok") and isinstance(page.get("data"), dict) else None
        if not isinstance(got, list) or not got:
            break
        reviews.extend(r for r in got if isinstance(r, dict))
    figures = review_figures(reviews, data.get("averageRating"), data.get("reviewCount"), stars=stars, with_text=bool(with_text),
                             skip=skip or 0, limit=limit or 10)
    complete = len(reviews) >= total
    note = {"scan": {"reviews_read": len(reviews), "reviews_in_total": total, "complete": complete,
                     **({} if complete else {"warning": f"only the newest {len(reviews)} of {total} reviews were read, "
                                                        "so the star breakdown covers those"})}}
    return package_result({"data": figures}, body["source"], record=True, note=note)
