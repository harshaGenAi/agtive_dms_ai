"""Made-up FPO catalogue data (dashboard rails, filter options, product page, crops) and a fake backend for tests/test_fpo_catalog.py.

Shapes follow product_service/dashboard_service.py (dashboard), catalog_search_service.get_filter_options, product_detail_service
(_build_mobile_detail_response, _load_dealers_info) and b2c_pricing._bulk_pricing_block. A verified FPO has Partner prices per bulk unit
and no dealer; an unverified one has dealer prices and a dealer list. Seller contacts and ids are in the data so the tests can check
they never come out. "Today" is 2026-12-04.
"""
from __future__ import annotations

from typing import Any

import httpx

SECRET_PHONE = "9876500011"
SECRET_EMAIL = "dealer.sales@example.com"


def product(i, name, price, mrp, *, offer=False, stock=True, dealer=None, category="Fertilizers", crop="Paddy"):
    card = {
        "skuId": f"SKU{i:03d}", "name": name, "brandName": "Agri Co", "brandId": "B1", "categoryId": "CAT1", "categoryName": category,
        "categoryType": "INPUT", "cropId": "C1", "cropName": crop, "targetCrops": crop, "partnerName": "Kisan Partner Ltd",
        "partnerCode": "P001", "parentId": "partner-1", "legalEntityName": "Kisan Partner Pvt Ltd", "shortDescription": f"{name}. Call {SECRET_PHONE}",
        "packSizeId": "PS1", "packSizeLabel": "50 KG Bag", "pricePer": "MT", "priceUomName": "Metric Tonne", "priceUomId": "MT",
        "standardPrice": mrp, "finalPrice": price, "discountPercentage": None, "offerActive": offer, "featureProducts": i % 2 == 0,
        "unitPrice": round(price / 20, 2), "unitUomId": "BAG", "availableQty": 40 if stock else 0, "inStock": stock, "rating": 4.2,
        "reviewCount": 7, "wishlisted": True, "cartQuantity": 2, "isCart": True, "imageUrl": "https://store/p.png", "retailerId": None,
        "dealerId": "d1" if dealer else None, "dealerName": dealer, "dealerPriceMappingId": None, "dealerDistanceKm": None,
    }
    return card


VERIFIED_RAIL = [product(1, "Urea", 6000.0, 6500.0, offer=True), product(2, "DAP", 27000.0, 27000.0),
                 product(3, "Zinc", 9000.0, 10000.0, offer=True, stock=False), product(4, "Neem", 12000.0, 12500.0)]
DEALER_RAIL = [product(1, "Urea", 6200.0, 6500.0, offer=True, dealer="Sri Dealer"), product(2, "DAP", 27500.0, 27500.0, dealer="Sri Dealer")]


def dashboard(rail, big=0):
    rows = list(rail)
    extra = [product(100 + i, f"Filler {i}", 1000.0 + i, 1100.0 + i) for i in range(big)]
    return {"bestSellers": rows + extra, "recommendedProducts": rows[:2], "recentlyViewed": [], "todayOffers": [r for r in rows if r["offerActive"]],
            "growthPromoters": rows[1:3], "activeCampaignProducts": [], "nearestRetailerProducts": [],
            "categories": [{"categoryId": "CAT1", "categoryImageUrl": "https://store/c.png", "categoryName": "Fertilizers", "categoryType": "INPUT"},
                           {"categoryId": "CAT2", "categoryImageUrl": None, "categoryName": "Seeds", "categoryType": "INPUT"}],
            "crops": [{"cropId": "C1", "cropImageUrl": "https://store/crop.png", "cropName": "Paddy", "cropCategoryId": "CC1"}],
            "partners": [{"parentId": "partner-1", "partnerCode": "P001", "name": "Kisan Partner Ltd", "legalEntityName": "Kisan Partner Pvt Ltd",
                          "entityType": "PVT", "industryType": "AGRI", "partnerImageUrl": None, "discountPercentage": 5.0}],
            "promotionalPosterUrl": [{"id": "1", "url": ""}], "exploreeKnowledgePosterUrl": "", "knowMorePosterUrl": ""}


FILTERS = {"categories": [{"categoryId": "CAT1", "categoryName": "Fertilizers", "count": 12}, {"categoryId": "CAT2", "categoryName": "Seeds", "count": 5},
                          {"categoryId": "CAT3", "categoryName": "Pesticides", "count": 9}],
           "crops": [{"cropId": "C1", "cropName": "Paddy", "count": 8}, {"cropId": "C2", "cropName": "Wheat", "count": 3}],
           "brands": [{"brandId": "B1", "brandName": "Agri Co", "count": 15}, {"brandId": "B2", "brandName": "Green Seeds", "count": 11}],
           "partners": [{"partnerId": "partner-1", "partnerName": "Kisan Partner Ltd", "count": 26}],
           "priceRange": {"min": 120.0, "max": 5400.0}}

BULK = {"applicable": True, "reason": None, "salesUom": {"uomId": "MT", "uomName": "Metric Tonne", "conversionFactor": 1000},
        "contentUom": {"uomId": "BAG", "uomName": "50 KG Bag", "conversionFactor": 50}, "conversionFactor": 20.0, "unitPrice": 300.0,
        "bulkPrice": 6000.0, "bulkMrp": 6500.0, "bulkUomId": "MT", "pricePer": "MT", "discountPercentage": 7.69, "gstPercentage": 5.0,
        "offerActive": True, "priceSource": "PRODUCT_CATALOGUE"}


def dealer_row(name, city, price, mrp, dist, stock, lowest=False, first=False):
    return {"dealerId": "d-" + name, "dealerName": name, "addressLine1": "Plot 4", "city": city, "state": "Telangana", "postalCode": "500001",
            "fullAddress": "Plot 4, " + city, "contactMobile": SECRET_PHONE, "contactEmail": SECRET_EMAIL, "latitude": 17.4, "longitude": 78.4,
            "distanceKm": dist, "dealerPriceMappingId": "m-" + name, "minOrderQty": 10, "availableQty": stock, "inStock": stock > 0,
            "pricing": {"mrp": mrp, "standardPrice": mrp, "sellingPrice": price, "finalPrice": price, "discountAmount": mrp - price,
                        "discountPercentage": 4.0, "offerActive": True, "pricePer": "MT"}, "unitMrp": mrp / 20, "unitPrice": price / 20,
            "lowestPrice": lowest, "defaultSelected": first}


def detail(verified=True):
    dealers = [] if verified else [dealer_row("Sri Dealer", "Hyderabad", 6200.0, 6500.0, 12.5, 40, first=True),
                                   dealer_row("Nova Agro", "Warangal", 6100.0, 6500.0, 80.0, 0, lowest=True),
                                   dealer_row("Far Agro", "Vizag", 6900.0, 7000.0, None, 5)]
    price = 6000.0 if verified else 6200.0
    c = product(1, "Urea", price, 6500.0, offer=True, dealer=None if verified else "Sri Dealer")
    return {
        "productHeader": {"skuId": "SKU001", "name": "Urea", "finalPrice": price, "standardPrice": 6500.0, "sellingPrice": price, "offerActive": True,
                          "inStock": True, "availableQty": 40, "rating": 4.2, "reviewCount": 7, "pricePer": "MT", "priceUomName": "Metric Tonne",
                          "unitPrice": price / 20, "dealerId": None if verified else "d-Sri Dealer", "retailerId": None},
        "brand": {"brandId": "B1", "brandName": "Agri Co"},
        "merchant": {"parentId": "partner-1", "partnerName": "Kisan Partner Ltd", "partnerCode": "P001", "legalEntityName": "Kisan Partner Pvt Ltd"},
        "taxonomy": {"categoryName": "Fertilizers", "cropName": "Paddy", "packSizeLabel": "50 KG Bag", "uomName": "50 KG Bag", "uomId": "BAG"},
        "retailer": {}, "retailers": [], "retailerCount": 0, "retailerTotalCount": 0,
        "pricing": {"standardPrice": 6500.0, "sellingPrice": price, "finalPrice": price, "discountPercentage": 7.69, "offerFrom": None,
                    "offerTo": "2026-12-20T00:00:00", "offerActive": True, "pricePer": "MT", "priceUomName": "Metric Tonne", "unitPrice": price / 20},
        "bulkPricing": BULK, "availability": {"inStock": True, "label": "In stock", "availableQty": 40},
        "recommendedProducts": [product(2, "DAP", 27000.0, 27000.0), product(3, "Zinc", 9000.0, 10000.0)], "smartFarmingProducts": [],
        "media": [{"type": "imageUrl", "url": "https://store/p.png"}],
        "description": {"longDescription": "<p>Nitrogen fertiliser.</p>", "shortDescription": "Urea"},
        "accordionSections": [{"key": "howToUse", "title": "How to Use", "value": "Broadcast 50 kg per acre."},
                              {"key": "storageGuidelines", "title": "Storage", "value": "Keep dry."}],
        "reviews": {"averageRating": 4.2, "reviewCount": 7, "items": [{"rating": 5, "reviewText": f"Good, call {SECRET_PHONE}", "buyerName": "Ravi", "createdAt": "2026-11-01T00:00:00"}]},
        "meta": c, "dealer": dealers[0] if dealers else {}, "dealers": dealers, "dealerCount": len(dealers), "dealerTotalCount": len(dealers) + 2 if dealers else 0,
    }


CROPS = [{"cropId": "C1", "cropName": "Paddy", "cropCategoryId": "CC1", "cropCategoryName": "Cereals", "scientificName": "Oryza sativa",
          "growingSeason": "Kharif", "description": "Rice crop", "imageUrl": "x"},
         {"cropId": "C2", "cropName": "Wheat", "cropCategoryId": "CC1", "cropCategoryName": "Cereals", "scientificName": "Triticum", "growingSeason": "Rabi",
          "description": "Wheat", "imageUrl": "x"},
         {"cropId": "C3", "cropName": "Maize", "cropCategoryId": "CC1", "cropCategoryName": "Cereals", "scientificName": "Zea mays", "growingSeason": "Kharif",
          "description": "Corn", "imageUrl": "x"}]


class Backend:
    def __init__(self, verified=True, big=0):
        self.calls = []
        self.verified, self.big = verified, big

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/products/dashboard"):
            return httpx.Response(200, json={"data": dashboard(VERIFIED_RAIL if self.verified else DEALER_RAIL, self.big)})
        if path.endswith("/products/filter-options"):
            return httpx.Response(200, json={"data": FILTERS})
        if path.endswith("/products/mobile/SKU001"):
            return httpx.Response(200, json={"data": detail(self.verified)})
        if path.endswith("/crops/"):
            rows = [c for c in CROPS if not q.get("search") or q["search"].lower() in c["cropName"].lower()]
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        return httpx.Response(404, json={})
