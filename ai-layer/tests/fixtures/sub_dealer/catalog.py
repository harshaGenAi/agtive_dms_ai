"""A made-up sub-dealer catalog and a fake backend that serves it (dealer_service/service.py `get_my_catalog_summary` and `get_my_all_products` were read).

The catalog is what the PARENT dealer mapped to the sub-dealer: `dsp` is the buying price, `is_pending` says the parent has not mapped the product
yet. The end-user price is a retailer-only concept, so the fixture sends it as null, like the real route does for a sub-dealer. The stock side
(/orders/my-products) comes from the inventory fixture.
"""
from __future__ import annotations

import httpx

from tests.fixtures.sub_dealer import inventory as INV

# code, name, brand, category id, category, sub id, sub name, mrp, dsp, pending, image
PRODUCTS_SPEC = [
    ("U-50", "Urea", "Zuari", "c1", "Fertiliser", "s1", "Nitrogen", 320.0, 288.0, False, "https://img/u.png"),
    ("D-50", "DAP", "IFFCO", "c1", "Fertiliser", "s1", "Phosphate", 1200.0, 1100.0, False, "https://img/d.png"),
    ("Z-1", "Zinc", "Coromandel", "c2", "Micro", None, None, 90.0, None, True, "https://img/z.png"),
    ("N-1", "Neem Oil", "Bayer", "c3", "Pesticide", None, None, 330.0, 340.0, False, None),
    ("S-1", "Sulphur", "Tata", "c1", "Fertiliser", "s2", "Sulphur group", 60.0, 50.0, False, None),
]


def build() -> list[dict]:
    rows = []
    for i, (code, name, brand, cid, cat, sid, sname, mrp, dsp, pending, image) in enumerate(PRODUCTS_SPEC, 1):
        rows.append({"sku_id": f"sku-{i}", "product_name": name, "sku_code": code, "product_code": f"PC{i}", "image_url": image, "brand_name": brand,
                     "category_id": cid, "category_name": cat, "sub_category_id": sid, "sub_category_name": sname, "mapping_id": None if pending else f"m{i}",
                     "mrp": mrp, "dsp": dsp, "is_pending": pending, "discount_pct": 0 if pending else 5.0, "gst_percentage": 5.0, "is_mapped": not pending,
                     "end_user_selling_price": None, "end_user_discount_percentage": None})
    return rows


CATALOG = build()
CARDS = {"catalogs": [{"category_id": "c1", "category_name": "Fertiliser", "sub_category_count": 2, "product_count": 3},
                      {"category_id": "c2", "category_name": "Micro", "sub_category_count": 0, "product_count": 1},
                      {"category_id": "c3", "category_name": "Pesticide", "sub_category_count": 0, "product_count": 1}]}


def make_backend(catalog=None, stock_products=None):
    rows_all = CATALOG if catalog is None else catalog
    inv = INV.make_backend(products=stock_products)

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        if path.endswith("/my-catalog"):
            return httpx.Response(200, json={"data": CARDS})
        if path.endswith("/my-catalog-products"):
            rows = list(rows_all)
            if q.get("category_id"):
                rows = [r for r in rows if r["category_id"] == q["category_id"]]
            if q.get("subcategory_id"):
                rows = [r for r in rows if r["sub_category_id"] == q["subcategory_id"]]
            if q.get("search"):
                s = q["search"].lower()
                rows = [r for r in rows if s in r["product_name"].lower() or s in r["sku_code"].lower()]
            lo = int(q.get("skip", 0))
            page = rows[lo:lo + int(q.get("limit", 20))]
            cats = sorted({r["category_id"] for r in rows})
            return httpx.Response(200, json={"data": {"categories": [{"category_id": c, "name": c} for c in cats],
                                                      "sub_categories": [], "products": page, "total": len(rows)}})
        return inv(request)

    return backend


backend = make_backend()
