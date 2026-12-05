"""A small, made-up retailer catalog, price list and stock, and a fake backend that serves them
(dealer_service/service.py get_my_all_products, get_my_catalog_products, end_user_price_service._to_dict and
order_service/repository._entity_products were read). "Today" is 2026-12-04.
"""
from __future__ import annotations

import httpx

CATS = {"C1": "Pesticide", "C2": "Seed"}


def prod(i, cat="C1", mrp=100.0, buy=80.0, farmer=None, pending=False, image=True, brand="Acme", ceiling=None):
    return {"sku_id": f"sku-{i}", "product_name": f"Product {i}", "sku_code": f"SKU{i}", "product_code": f"PC{i}",
            "image_url": f"https://img/{i}.png" if image else None, "brand_name": brand, "category_id": cat, "category_name": CATS[cat],
            "sub_category_id": "S1", "sub_category_name": "Sub", "mapping_id": f"map-{i}", "mrp": mrp, "dsp": buy, "ceiling_price": ceiling,
            "is_pending": pending, "discount_pct": 0, "gst_percentage": 18.0, "is_mapped": not pending, "end_user_selling_price": farmer,
            "end_user_discount_percentage": None}


PRODUCTS = [
    prod(1, mrp=100, buy=80, farmer=95, ceiling=110),         # margin 20%, farmer margin 18.75%
    prod(2, mrp=200, buy=150),                                # margin 25%, no farmer price
    prod(3, cat="C2", mrp=50, buy=40, farmer=60, ceiling=55),  # farmer price above MRP and above ceiling
    prod(4, cat="C2", mrp=100, buy=90, farmer=85, brand="Beta"),   # farmer price below buying price
    prod(5, mrp=100, buy=None, pending=True, image=False),    # pending, no buying price, no image
    prod(6, cat="C2", mrp=80, buy=60, farmer=70, brand="Beta"),    # margin 25%, farmer margin 16.7%
]

# stock: SKU1 50 units in two warehouses, SKU2 4 units (low), SKU4 30, SKU6 8 (low), SKU9 15 (not in the catalog). SKU3 and SKU5 absent.
STOCK = [
    {"sku_id": "sku-1", "sku_code": "SKU1", "product_name": "Product 1", "image_url": "x", "brand_name": "Acme", "category": "Pesticide",
     "selling_price": 90.0, "standard_price": 100.0, "gst_percentage": 18.0, "total_available_qty": 50.0,
     "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Shop", "available_qty": 30.0},
                    {"warehouse_id": "W2", "warehouse_name": "Godown", "available_qty": 20.0}]},
    {"sku_id": "sku-2", "sku_code": "SKU2", "product_name": "Product 2", "brand_name": "Acme", "category": "Pesticide",
     "selling_price": 160.0, "standard_price": 200.0, "gst_percentage": 18.0, "total_available_qty": 4.0,
     "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Shop", "available_qty": 4.0}]},
    {"sku_id": "sku-4", "sku_code": "SKU4", "product_name": "Product 4", "brand_name": "Beta", "category": "Seed",
     "selling_price": 90.0, "standard_price": 100.0, "gst_percentage": 18.0, "total_available_qty": 30.0,
     "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Shop", "available_qty": 30.0}]},
    {"sku_id": "sku-6", "sku_code": "SKU6", "product_name": "Product 6", "brand_name": "Beta", "category": "Seed",
     "selling_price": 65.0, "standard_price": 80.0, "gst_percentage": 18.0, "total_available_qty": 8.0,
     "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Shop", "available_qty": 8.0}]},
    {"sku_id": "sku-9", "sku_code": "SKU9", "product_name": "Loose Item", "brand_name": None, "category": None,
     "selling_price": None, "standard_price": None, "gst_percentage": None, "total_available_qty": 15.0,
     "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Shop", "available_qty": 15.0}]},
]

PRICES = [
    {"mapping_id": "m1", "sku_id": "s1", "product_name": "Product 1", "image_url": "x", "catalog_source": "partner", "buying_price": 80.0,
     "mrp": 100.0, "gst": 18.0, "discount": 5.0, "discount_percentage": 5.0, "selling_price": 95.0, "updated_at": "2026-11-04 10:00:00",
     "is_price_set": True},
    {"mapping_id": "m2", "sku_id": "s2", "product_name": "Product 2", "buying_price": 150.0, "mrp": 200.0, "gst": None, "discount": None,
     "discount_percentage": None, "selling_price": None, "updated_at": None, "is_price_set": False},
]


def backend(request: httpx.Request) -> httpx.Response:
    q, path = dict(request.url.params), request.url.path
    page = lambda rows: rows[int(q.get("skip", 0)): int(q.get("skip", 0)) + int(q.get("limit", 20))]
    if path.endswith("/my-catalog"):
        return httpx.Response(200, json={"data": {"catalogs": [
            {"category_id": "C1", "category_name": "Pesticide", "sub_category_count": 1, "product_count": 3},
            {"category_id": "C2", "category_name": "Seed", "sub_category_count": 2, "product_count": 9}]}})
    if "/my-catalog/" in path and path.endswith("/products"):
        cat = path.split("/my-catalog/")[1].split("/")[0]
        rows = [{k: v for k, v in r.items() if k not in ("category_id", "category_name")} for r in PRODUCTS if r["category_id"] == cat]
        return httpx.Response(200, json={"data": {"category_id": cat, "sub_category_count": 1, "product_count": len(rows),
                                                  "sub_categories": [{"category_id": "S1", "name": "Sub"}], "child_categories": [],
                                                  "products": page(rows), "total": len(rows)}})
    if path.endswith("/my-catalog-products"):
        rows = PRODUCTS
        if q.get("category_id"):
            rows = [r for r in rows if r["category_id"] == q["category_id"]]
        if q.get("search"):
            rows = [r for r in rows if q["search"].lower() in r["product_name"].lower()]
        return httpx.Response(200, json={"data": {"categories": [{"category_id": "C1", "name": "Pesticide"}], "sub_categories": [],
                                                  "products": page(rows), "total": len(rows)}})
    if path.endswith("/end-user-price"):
        rows = [r for r in PRICES if q.get("price_filter") != "priced" or r["is_price_set"]]
        return httpx.Response(200, json={"data": {"data": page(rows), "total": len(rows)}})
    if path.endswith("/orders/my-products"):
        rows = [r for r in STOCK if not q.get("search") or q["search"].lower() in r["product_name"].lower()]
        return httpx.Response(200, json={"data": rows})
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})
