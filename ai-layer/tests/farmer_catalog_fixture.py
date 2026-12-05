"""Made-up catalog data for tests/test_farmer_catalog.py. Today is 2026-12-04 (India)."""
from __future__ import annotations

from typing import Any


def card(sku, name, price, mrp, *, brand="Agtive", retailer="Green Agro", dist=None, offer=False, featured=False, pack="50 KG"):
    return {"skuId": sku, "itemCode": "IC-" + sku, "name": name, "categoryId": "CAT-1", "subcategoryId": "SUB-1", "brandId": "BR-1",
            "brandName": brand, "productType": "Fertilizer", "itemForm": "Granule", "cropId": "CROP-1", "targetCrops": "Paddy, Wheat",
            "packSizeId": "PK-1", "packSizeLabel": pack, "pricePer": "50KG", "uomId": "UOM-1", "salesUomId": "UOM-2",
            "standardPrice": mrp, "sellingPrice": price, "finalPrice": price, "documentUrl": "https://store/doc.pdf",
            "imageUrl": "https://store/img.png", "shortDescription": "Boosts yield. Call 98765 43210 for advice", "parentId": "PRT00001",
            "isPublished": True, "featureProducts": featured, "featureProductsOrder": 1, "discountPercentage": 5.0,
            "offerFrom": None, "offerTo": None, "offerActive": offer, "retailerId": "ret-secret", "retailerName": retailer,
            "retailerPriceMappingId": "map-secret", "retailerDistanceKm": dist, "score": 3}


SUGGESTIONS = [
    {"type": "query", "value": "my private recent search", "source": "recent_search"},
    card("S1", "Urea 46", 300, 360, offer=True, dist=4.2, featured=True),
    card("S2", "DAP", 1350, 1350, retailer="Kisan Store", dist=9.0),
    card("S3", "Potash", 900, 1000, retailer="Farm Mart"),
]


def retailer(name, price, mrp, city, dist=None, lowest=False):
    return {"retailerId": "ret-" + name, "retailerName": name, "addressLine1": "Shop 1", "addressLine2": None, "city": city,
            "state": "Maharashtra", "postalCode": "4220" + str(len(name)), "fullAddress": f"Shop 1, {city}, Maharashtra",
            "contactMobile": "9876543210", "contactEmail": "shop@example.com", "latitude": 19.9, "longitude": 73.7,
            "retailerPriceMappingId": "map-" + name, "minOrderQty": 1, "distanceKm": dist,
            "pricing": {"mrp": mrp, "sellingPrice": price, "discountAmount": mrp - price, "discountPercentage": 0, "gst": 5.0,
                        "offerActive": price < mrp}, "lowestPrice": lowest}


RETAILERS = [
    retailer("Kisan Store", 310, 360, "Nashik", 12.5),
    retailer("Green Agro", 300, 360, "Sinnar", 30.0, lowest=True),
    retailer("Farm Mart", 360, 360, "Nashik", 3.0),
    retailer("Agri Hub", 340, 360, "Pune", None),
]

DETAIL: dict[str, Any] = {
    "productHeader": {"skuId": "S1", "name": "Urea 46", "shortDescription": "Nitrogen fertiliser", "imageUrl": "https://store/i.png",
                      "finalPrice": 300, "standardPrice": 360, "sellingPrice": 300, "discountPercentage": 16.7, "offerActive": True,
                      "inStock": True, "availability": "In Stock", "availableQty": 120, "rating": 4.0, "reviewCount": 5,
                      "retailerId": "ret-secret", "retailerName": "Green Agro", "retailerPriceMappingId": "m"},
    "brand": {"brandId": "BR-1", "brandName": "Agtive"},
    "merchant": {"parentId": "PRT00001", "partnerName": "Agtive Partner", "partnerCode": "P1", "legalEntityName": "Agtive Pvt Ltd GST22AAAAA0000A1Z5"},
    "taxonomy": {"categoryName": "Fertilizers", "cropName": "Paddy", "packSizeLabel": "50 KG", "uomId": "UOM-1"},
    "retailers": RETAILERS, "retailerCount": 4, "retailerTotalCount": 7,
    "pricing": {"standardPrice": 360, "sellingPrice": 300, "finalPrice": 300, "discountPercentage": 16.7, "offerActive": True,
                "offerTo": "2026-12-10T00:00:00", "pricePer": "50KG"},
    "availability": {"inStock": True, "label": "In Stock", "availableQty": 120, "stockQuantity": None},
    "recommendedProducts": [card("S2", "DAP", 1350, 1350)], "smartFarmingProducts": [card("S3", "Potash", 900, 1000)],
    "media": [{"type": "imageUrl", "url": "https://store/i.png"}],
    "description": {"longDescription": "A long description. Phone 98765-43210.", "shortDescription": "Nitrogen fertiliser"},
    "accordionSections": [{"key": "howToUse", "title": "How to Use", "value": "Broadcast 50 kg per acre"},
                          {"key": "storageGuidelines", "title": "Storage", "value": "Keep dry"}],
    "reviews": {"averageRating": 4.0, "reviewCount": 5, "items": [
        {"reviewId": "rv1", "buyerUserId": "u-secret", "buyerName": "Sita", "rating": 4, "reviewText": "Good", "createdAt": "2026-11-20T10:00:00",
         "orderId": "o1", "photoUrls": []}]},
    "meta": {"dosage": "2 bags per acre", "applicationStage": "At sowing", "targetCrops": "Paddy, Wheat", "pestsDiseases": "None",
             "sapMaterialCode": "SAP-1", "hsnCode": "3102", "usageInstructions": "Broadcast 50 kg per acre"},
}


def review(i, rating, text="", day="2026-11-01", photos=False):
    return {"reviewId": f"rv{i}", "orderId": f"o{i}", "orderItemId": f"oi{i}", "skuId": "S1", "buyerUserId": f"u{i}", "buyerName": f"Farmer {i}",
            "sellerType": "RETAILER", "sellerDealerId": "d1", "sellerPartnerId": None, "sellerId": "d1", "rating": rating, "reviewText": text,
            "photoUrls": ["https://x/p.png"] if photos else [], "createdAt": f"{day}T10:00:00", "updatedAt": f"{day}T10:00:00"}


def make_reviews(n: int = 230) -> list[dict[str, Any]]:
    """Newest first. Ratings cycle 5,5,4,3,2,1; every third has text; every seventh has a photo."""
    cycle = [5, 5, 4, 3, 2, 1]
    return [review(i, cycle[i % 6], f"Text {i}. Call 98765 43210" if i % 3 == 0 else "", day=f"2026-11-{1 + (n - i) % 28:02d}", photos=i % 7 == 0)
            for i in range(n)]


CATEGORIES = [
    {"category_id": "CAT-1", "name": "Fertilizers", "description": "Plant food", "parent_category_id": None, "category_type": "CATEGORY",
     "category_image": "https://x/c.png", "gst_percentage": 5, "status": "active", "created_date": "2026-01-01", "sub_category_count": 0,
     "product_count": 0, "children": [{"category_id": "SUB-1", "name": "Urea", "category_type": "SUBCATEGORY", "gst_percentage": 5, "children": []}]},
    {"category_id": "CAT-2", "name": "Seeds", "description": None, "category_type": "CATEGORY", "children": []},
]

CROPS = [
    {"cropId": f"C{i}", "cropName": name, "cropCategoryId": "CC1", "cropCategoryName": "Cereals", "scientificName": "Oryza", "growingSeason": season,
     "description": "d", "isActive": True, "createdAt": "2026-01-01T00:00:00", "updatedAt": "2026-01-01T00:00:00"}
    for i, (name, season) in enumerate([("Paddy", "Kharif"), ("Wheat", "Rabi"), ("Maize", "Kharif")])
]
