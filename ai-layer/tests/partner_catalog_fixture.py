"""A small, made-up partner catalog (products, seasonal windows, categories, brands) and a fake backend that serves it.

Product rows have all 87 fields the real list sends (partner_service/product_service.py `_to_dict`), including the camelCase and
snake_case repeats, the storage links and the long texts, so what a tool keeps and drops is tested against the full shape.
"Today" is Tuesday 2026-12-01.
"""
from __future__ import annotations

import json
from datetime import date

import httpx

TODAY = date(2026, 12, 1)

# every key of _to_dict, in the backend's order
PRODUCT_KEYS = [
    "sku_id", "item_code", "product_code", "name", "parent_id", "catalog_source", "approval_status", "brand_auth_document_url",
    "agency_credentials_document_url", "category_id", "subcategory_id", "child_category_id", "brand_id", "brand_name", "series_name",
    "product_type", "item_form", "manufacturer_name", "marketing_company", "crop_id", "target_crops", "pack_size_id", "uom_id",
    "sales_uom_id", "status_id", "sap_material_code", "hsn_code", "standard_price", "selling_price", "ceiling_price", "gst_code",
    "gst_percentage", "pricing_metadata", "actual_weight", "volumetric_weight", "length", "breadth", "height", "image_url",
    "document_url", "document_urls", "image_urls", "lifestyle_image_urls", "infographic_urls", "video_urls", "short_description",
    "long_description", "problem_statement", "key_features", "composition", "storage_guidelines", "region_suitability", "limitations",
    "safety_measures", "compatibility", "application_method", "application_stage", "dosage", "usage_instructions", "pests_diseases",
    "regulatory_approvals", "disclaimer", "farmer_address", "share_percentage", "feature_products", "feature_products_order",
    "percentage_offer", "offer_from", "offer_to", "smart_forming", "featured_product", "feature_order", "offer_percentage",
    "smart_farming", "featuredProduct", "featureOrder", "offerPercentage", "offerFrom", "offerTo", "smartFarming", "stock_quantity",
    "stock_status", "is_published", "is_active", "is_archived", "created_at", "updated_at",
]
assert len(PRODUCT_KEYS) == 87


def stock_status(q):
    return None if q is None else "out_of_stock" if q <= 0 else "low" if q < 10 else "healthy"


def product(n, name, brand, cats, mrp, sell, ceil, stock, published=True, active=True, archived=False, image=True,
            offer=(None, None, None), created="2026-11-01", hsn="3102", gst=5.0, ptype="Fertiliser", featured=False) -> dict:
    cat, sub, child = (list(cats) + [None, None, None])[:3]
    pct, ofrom, oto = offer
    row = {k: None for k in PRODUCT_KEYS}
    row.update({
        "sku_id": f"aaaaaaaa-0000-0000-0000-{n:012d}", "item_code": f"SKU{n:04d}", "product_code": f"PRD{n:04d}", "name": name,
        "parent_id": "PRT00001", "catalog_source": "partner_product", "approval_status": "Approved",
        "brand_auth_document_url": "https://store.example/auth.pdf", "agency_credentials_document_url": "https://store.example/agency.pdf",
        "category_id": cat, "subcategory_id": sub, "child_category_id": child, "brand_id": f"BR{abs(hash(brand)) % 900 + 100}" if brand else None,
        "brand_name": brand, "series_name": "Gold series", "product_type": ptype, "item_form": "Granules", "manufacturer_name": "Agri Mfg Ltd",
        "marketing_company": "Agri Mkt Ltd", "crop_id": "CR1", "target_crops": "Paddy, Cotton", "pack_size_id": "PK1", "uom_id": "UOM-BAG",
        "sales_uom_id": "UOM-BAG", "status_id": "ST1", "sap_material_code": f"SAP{n:05d}", "hsn_code": hsn, "standard_price": mrp,
        "selling_price": sell, "ceiling_price": ceil, "gst_code": "GST5" if gst else None, "gst_percentage": gst, "pricing_metadata": {"x": 1},
        "actual_weight": 50.0, "volumetric_weight": 52.0, "length": 60.0, "breadth": 40.0, "height": 15.0,
        "image_url": f"https://store.example/p{n}.jpg" if image else None, "document_url": "https://store.example/d.pdf",
        "document_urls": '["https://store.example/d.pdf"]', "image_urls": '["https://store.example/p.jpg"]', "lifestyle_image_urls": "[]",
        "infographic_urls": "[]", "video_urls": "[]", "short_description": f"{name} for healthy crops", "long_description": "L" * 400,
        "problem_statement": "Low nitrogen", "key_features": "Fast acting", "composition": "46% N", "storage_guidelines": "Keep dry",
        "region_suitability": "All", "limitations": "None", "safety_measures": "Wear gloves", "compatibility": "Most", "application_method": "Broadcast",
        "application_stage": "Sowing", "dosage": "50 kg per acre", "usage_instructions": "Spread evenly", "pests_diseases": "None",
        "regulatory_approvals": "FCO", "disclaimer": "D" * 120, "farmer_address": None, "share_percentage": 2.0,
        "feature_products": featured, "feature_products_order": 1 if featured else None, "percentage_offer": pct, "offer_from": ofrom, "offer_to": oto,
        "smart_forming": False, "featured_product": featured, "feature_order": 1 if featured else None, "offer_percentage": pct,
        "smart_farming": False, "featuredProduct": featured, "featureOrder": 1 if featured else None, "offerPercentage": pct,
        "offerFrom": ofrom, "offerTo": oto, "smartFarming": False, "stock_quantity": stock, "stock_status": stock_status(stock),
        "is_published": published, "is_active": active, "is_archived": archived, "created_at": f"{created}T08:00:00",
        "updated_at": f"{created}T09:00:00",
    })
    return row


PRODUCTS = [
    product(1, "Urea 50kg", "AgriGold", ("CAT0001", "CAT0002", "CAT0003"), 300.0, 270.0, 300.0, 120, offer=(10.0, "2026-11-25T00:00:00", "2026-12-10T00:00:00"), created="2026-11-20", featured=True),
    product(2, "Urea 5kg", "AgriGold", ("CAT0001", "CAT0002"), 40.0, 38.0, 40.0, 5, created="2026-10-01"),
    product(3, "DAP 50kg", "GreenLeaf", ("CAT0001",), 1350.0, 1200.0, 1350.0, 0, created="2026-09-10", hsn="3105"),
    product(4, "Neem Oil 1L", "GreenLeaf", ("CAT0004", "CAT0005"), 500.0, 450.0, 500.0, 40, image=False, created="2026-11-28", ptype="Pesticide"),
    product(5, "Imidacloprid 100ml", "Kisan Pro", ("CAT0004", "CAT0005"), 250.0, None, 250.0, 25, published=False, created="2026-08-15", ptype="Pesticide"),
    product(6, "Cotton Hybrid Seeds", "AgriGold", ("CAT0006", "CAT0008"), 800.0, 850.0, 900.0, 15, created="2026-11-05", ptype="Seed"),
    product(7, "Paddy Seeds", "Kisan Pro", ("CAT0006",), 600.0, 540.0, 600.0, None, created="2026-07-20", ptype="Seed"),
    product(8, "Zinc Sulphate", "GreenLeaf", ("CAT0001",), 150.0, 140.0, 150.0, 200, published=False, active=False, created="2026-06-01"),
    product(9, "Bio Fertiliser", "Kisan Pro", ("CAT0001",), 220.0, 200.0, 190.0, 60, created="2026-11-30"),
    product(10, "Maize Seeds", "AgriGold", ("CAT0006", "CAT0008"), 450.0, 400.0, 450.0, 9, created="2025-12-01", ptype="Seed"),
    product(11, "Fungicide X", "GreenLeaf", ("CAT0004",), 300.0, 285.0, 300.0, 80, offer=(5.0, "2026-10-01T00:00:00", "2026-10-31T00:00:00"), created="2026-11-15", ptype="Pesticide"),
    product(12, "Herbicide Y", "Kisan Pro", ("CAT0004",), 700.0, 600.0, 700.0, 0, created="2026-10-20", ptype="Pesticide"),
    product(13, "Sprayer Pump", None, (), 1200.0, 1100.0, 1200.0, 10, hsn=None, gst=None, created="2026-11-22", ptype="Equipment"),
    product(14, "Seed Tray", "AgriGold", ("CAT0006",), 90.0, 80.0, 90.0, 300, created="2026-11-01", ptype="Equipment"),
]
ARCHIVED = [
    product(15, "Old Pesticide", "GreenLeaf", ("CAT0004",), 100.0, 90.0, 100.0, 5, published=False, active=False, archived=True, created="2025-01-10"),
    product(16, "Old Seed Pack", "AgriGold", ("CAT0006",), 60.0, 55.0, 60.0, 0, published=False, active=False, archived=True, created="2025-02-10"),
]
ALL_PRODUCTS = PRODUCTS + ARCHIVED
BY_SKU = {p["sku_id"]: p for p in ALL_PRODUCTS}
BY_NAME = {p["name"]: p for p in ALL_PRODUCTS}

# product -> seasonal windows (season_id, price, start, end, festival, states)
WINDOWS = {
    1: [(1, 250.0, "2026-11-25", "2026-12-10", "Rabi sowing", ["Telangana"])],
    4: [(2, 400.0, "2026-12-15", "2027-01-15", None, [])],
    6: [(3, 700.0, "2026-09-01", "2026-10-15", "Kharif", ["Maharashtra"])],
    10: [(4, 380.0, "2026-11-01", "2026-12-31", "Winter offer", ["Telangana", "Maharashtra"])],
}


def _window_status(start: str, end: str) -> str:
    return "upcoming" if date.fromisoformat(start) > TODAY else "expired" if date.fromisoformat(end) < TODAY else "active"


def offers() -> list[dict]:
    rows = []
    for n, wins in WINDOWS.items():
        p = PRODUCTS[n - 1]
        for sid, price, start, end, fest, states in wins:
            rows.append({"sku_id": p["sku_id"], "name": p["name"], "item_code": p["item_code"], "product_code": p["product_code"],
                         "image_url": p["image_url"], "category_id": p["category_id"], "subcategory_id": p["subcategory_id"],
                         "child_category_id": p["child_category_id"], "standard_price": p["standard_price"], "selling_price": p["selling_price"],
                         "ceiling_price": p["ceiling_price"], "season_id": sid, "seasonal_price": price, "start_date": start, "end_date": end,
                         "festival": fest, "states": states, "status": _window_status(start, end)})
    return sorted(rows, key=lambda r: r["start_date"], reverse=True)


def detail(p: dict) -> dict:
    d = dict(p)
    n = int(p["sku_id"][-12:])
    d["seasonal_availability"] = [{"season_id": sid, "seasonal_price": price, "start_date": s, "end_date": e, "festival": f, "states": st}
                                  for sid, price, s, e, f, st in WINDOWS.get(n, [])]
    return d


# ---- categories (platform-wide: product_count counts every product on the platform) -----------------
def cat(cid, name, parent, ctype, status="active", subs=0, prods=0, created="2025-06-01", gst=5.0):
    return {"category_id": cid, "name": name, "description": f"{name} products", "parent_category_id": parent, "category_type": ctype,
            "category_image": f"https://store.example/{cid}.png", "gst_percentage": gst, "status": status, "created_date": created,
            "sub_category_count": subs, "product_count": prods}


CATEGORIES = [
    cat("CAT0001", "Fertilisers", None, "CATEGORY", subs=1, prods=120), cat("CAT0002", "Urea", "CAT0001", "SUBCATEGORY", subs=1, prods=40),
    cat("CAT0003", "Neem Coated Urea", "CAT0002", "CHILD_CATEGORY", prods=15), cat("CAT0004", "Pesticides", None, "CATEGORY", subs=1, prods=210, gst=18.0),
    cat("CAT0005", "Insecticides", "CAT0004", "SUBCATEGORY", prods=70, gst=18.0), cat("CAT0006", "Seeds", None, "CATEGORY", subs=1, prods=300, created="2026-03-01"),
    cat("CAT0007", "Old Seeds", None, "CATEGORY", status="inactive", prods=0), cat("CAT0008", "Hybrid Seeds", "CAT0006", "SUBCATEGORY", prods=90, created="2026-11-20"),
]

BRANDS = [
    {"brand_id": "BR001", "name": "AgriGold", "brand_type": "Manufacturer", "country": "India", "partner_id": "PRT00001", "image_url": "https://store.example/b1.png",
     "is_active": True, "is_deleted": False, "created_at": "2025-05-01T09:00:00", "updated_at": "2025-05-02T09:00:00"},
    {"brand_id": "BR002", "name": "GreenLeaf", "brand_type": "Trader", "country": "India", "partner_id": "PRT00001", "image_url": None,
     "is_active": True, "is_deleted": False, "created_at": "2025-06-01T09:00:00", "updated_at": "2025-06-02T09:00:00"},
    {"brand_id": "BR003", "name": "Kisan Pro", "brand_type": "Manufacturer", "country": "Nepal", "partner_id": "PRT00001", "image_url": None,
     "is_active": True, "is_deleted": False, "created_at": "2026-02-01T09:00:00", "updated_at": "2026-02-02T09:00:00"},
    {"brand_id": "BR004", "name": "Unused Brand", "brand_type": "Trader", "country": "India", "partner_id": "PRT00001", "image_url": None,
     "is_active": True, "is_deleted": False, "created_at": "2026-10-01T09:00:00", "updated_at": "2026-10-02T09:00:00"},
]


def tree() -> list[dict]:
    active = [c for c in CATEGORIES if c["status"] != "inactive"]
    nodes = {c["category_id"]: {**c, "sub_category_count": 0, "product_count": 0, "children": []} for c in active}   # the tree zeroes both counts
    roots = []
    for c in active:
        parent = c["parent_category_id"]
        (nodes[parent]["children"] if parent and parent in nodes else roots).append(nodes[c["category_id"]])
    return roots


def _page(rows, q, default, cap):
    skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", default)), cap)
    return rows[skip:skip + limit]


def _stats() -> dict:
    live = [p for p in PRODUCTS]
    active = sum(bool(p["is_active"]) for p in live)
    return {"total": len(live), "active": active, "inactive": len(live) - active, "seasonal_count": len(WINDOWS)}


def _bool(v):
    return None if v is None else str(v).lower() == "true"


def _list_products(q: dict) -> list:
    rows = ALL_PRODUCTS if q.get("archived") is None else [p for p in ALL_PRODUCTS if p["is_archived"] == (_bool(q["archived"]) or False)]
    if q.get("archived") is None:
        rows = [p for p in ALL_PRODUCTS if not p["is_archived"]]
    if q.get("search"):
        s = q["search"].lower()
        rows = [p for p in rows if s in p["name"].lower() or s in p["product_code"].lower()]       # the item code is not searched
    for key in ("category_id", "subcategory_id", "child_category_id"):
        if q.get(key):
            rows = [p for p in rows if p[key] == q[key]]
    for key in ("is_published", "is_active"):
        if q.get(key) is not None:
            rows = [p for p in rows if p[key] == _bool(q[key])]
    col = q.get("sort_by")
    if col in ("name", "standard_price", "selling_price"):
        return sorted(rows, key=lambda p: (p[col] is None, p[col]), reverse=q.get("sort_dir", "asc") == "desc")
    return sorted(rows, key=lambda p: p["created_at"], reverse=True)


def _list_categories(q: dict) -> list:
    rows = list(CATEGORIES)
    if q.get("search"):
        rows = [c for c in rows if q["search"].lower() in c["name"].lower()]
    if _bool(q.get("only_roots")):
        rows = [c for c in rows if not c["parent_category_id"]]
    if q.get("status"):
        rows = [c for c in rows if c["status"] == q["status"]]
    if q.get("created_from"):
        rows = [c for c in rows if c["created_date"] >= q["created_from"]]
    if q.get("created_to"):
        rows = [c for c in rows if c["created_date"] <= q["created_to"]]
    key = q.get("sort_by") if q.get("sort_by") in ("name", "category_id", "category_type", "status", "created_date") else "name"
    return sorted(rows, key=lambda c: str(c[key]).lower(), reverse=q.get("sort_order") == "desc")


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    if "/partner/products" in path:
        route = path.split("/partner/products", 1)[1].strip("/")
        if route == "stats":
            return ok(_stats())
        if route == "seasonal-offers":
            rows = offers()
            if q.get("search"):
                rows = [r for r in rows if q["search"].lower() in r["name"].lower()]
            if q.get("category_id"):
                rows = [r for r in rows if r["category_id"] == q["category_id"]]
            return ok(_page(rows, q, 20, 100), len(rows))
        if route:
            p = BY_SKU.get(route)
            return ok(detail(p)) if p else httpx.Response(404, json={"detail": "Product not found"})
        rows = _list_products(q)
        return ok(_page(rows, q, 20, 100), len(rows))
    if "/categories" in path:
        route = path.split("/categories", 1)[1].strip("/")
        if route == "tree":
            return ok(tree())
        rows = _list_categories(q)
        return ok(_page(rows, q, 50, 200), len(rows))
    if "/brands" in path:
        rows = [b for b in BRANDS if not q.get("search") or q["search"].lower() in b["name"].lower()]
        return ok(_page(rows, q, 50, 10_000), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})
