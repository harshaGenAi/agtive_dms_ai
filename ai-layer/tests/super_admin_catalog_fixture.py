"""A made-up Super Admin catalogue and a fake backend that serves it (product_service admin-catalog routes, /categories/ and
/catalog/audit-logs were read). Rows carry the fields the real routes send that must NOT reach the model (links, SAP codes, farmer address,
raw audit changes) so the tests can prove they are dropped. Dates are relative to today so statuses stay true."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import httpx

TODAY = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


# name, item code, category, brand, mrp, selling, ceiling, gst, hsn, image, active, published, archived, added days ago
PRODUCT_SPEC = [
    ("Urea", "ITM-1", "c1", "Zuari", 300.0, 270.0, 310.0, 5.0, "3102", "https://img/u.png", True, True, False, 3),
    ("DAP", "ITM-2", "c1", "IFFCO", 1200.0, 1250.0, 1300.0, 5.0, "3105", "https://img/d.png", True, True, False, 10),
    ("Zinc", "ITM-3", "c2", "Coromandel", 90.0, 0.0, None, None, None, None, False, False, False, 50),
    ("Neem Oil", "ITM-4", "c3", "Bayer", 330.0, 300.0, 400.0, 18.0, "3808", "https://img/n.png", True, False, False, 200),
    ("Old Seed", "ITM-5", "c3", "Nuziveedu", 100.0, 90.0, 120.0, 5.0, "1209", "https://img/s.png", True, True, True, 400),
]


def products():
    rows = []
    for i, (name, code, cat, brand, mrp, sell, ceil, gst, hsn, img, active, pub, arch, ago) in enumerate(PRODUCT_SPEC, 1):
        rows.append({"sku_id": f"sku-{i}", "item_code": code, "name": name, "category_id": cat, "subcategory_id": None, "child_category_id": None,
                     "brand_id": f"b{i}", "brand_name": brand, "product_type": "Fertiliser", "item_form": "Granule", "manufacturer_name": brand + " Ltd",
                     "sap_material_code": f"SAP{i}", "hsn_code": hsn, "standard_price": mrp, "selling_price": sell, "ceiling_price": ceil,
                     "gst_percentage": gst, "image_url": img, "document_url": "https://docs/x.pdf", "farmer_address": "Plot 4, Guntur",
                     "brand_auth_document_url": "https://docs/auth.pdf", "parent_id": "PRT00009", "catalog_source": "partner_product",
                     "approval_status": "Approved", "percentage_offer": 10.0 if i == 1 else None, "offer_from": day(-5) if i == 1 else None,
                     "offer_to": day(5) if i == 1 else None, "feature_products": i == 1, "featured_product": i == 1, "featuredProduct": i == 1,
                     "is_published": pub, "is_active": active, "is_archived": arch, "created_at": day(-ago) + " 10:00:00",
                     "updated_at": day(-1) + " 09:00:00", "long_description": "x" * 200})
    return rows


PRODUCTS = products()

# name, code, category, owner, std, sell, seasonal, start offset, end offset, festival
OFFER_SPEC = [
    ("Urea", "ITM-1", "c1", "PRT00009", 300.0, 270.0, 243.0, -10, 3, "Kharif"),
    ("DAP", "ITM-2", "c1", "PRT00009", 1200.0, 1250.0, 1000.0, -2, 20, "Kharif"),
    ("Neem Oil", "ITM-4", "c3", "DLR00001", 330.0, 300.0, 270.0, 5, 15, "Diwali"),
    ("Zinc", "ITM-3", "c2", "DLR00001", 90.0, 80.0, 72.0, -30, -10, "Rabi"),
]


def offers():
    return [{"sku_id": f"sku-{i}", "name": n, "product_code": c, "image_url": "https://img/x.png", "category_id": cat, "parent_id": owner,
             "catalog_source": "partner_product", "standard_price": std, "ceiling_price": None, "selling_price": sell, "season_id": 100 + i,
             "seasonal_price": seas, "start_date": day(s), "end_date": day(e), "festival": fest, "states": ["Telangana", "Andhra Pradesh"] if i % 2 else ["Telangana"],
             "status": "Active"} for i, (n, c, cat, owner, std, sell, seas, s, e, fest) in enumerate(OFFER_SPEC, 1)]


OFFERS = offers()
CATEGORIES = [{"category_id": "c1", "name": "Fertiliser", "parent_category_id": None, "category_type": "Input", "status": "active"},
              {"category_id": "c2", "name": "Micronutrient", "parent_category_id": None, "category_type": "Input", "status": "active"},
              {"category_id": "c3", "name": "Crop Protection", "parent_category_id": None, "category_type": "Input", "status": "active"}]

# type, entity id, action, person, days ago, product name, changes
AUDIT_SPEC = [
    ("PRODUCT", "sku-1", "UPDATE", "Asha Rao", 1, "Urea", {"before": {"selling_price": 260, "image_url": "https://old/u.png", "is_active": True},
                                                          "after": {"selling_price": 270, "image_url": "https://new/u.png", "is_active": True,
                                                                    "owner_phone": "9876543210"}}),
    ("PRODUCT", "sku-2", "UPDATE", "Asha Rao", 5, "DAP", {"before": {"is_active": True}, "after": {"is_active": False}}),
    ("BRAND", "b9", "CREATE", "Ravi Kumar", 12, None, {"after": {"name": "Tata Rallis"}}),
    ("CATEGORY", "c4", "DELETE", "Ravi Kumar", 45, None, {"before": {"name": "Old"}}),
    ("PRODUCT", "sku-1", "UPDATE", "Ravi Kumar", 60, "Urea", {"before": {"name": "Urea 45"}, "after": {"name": "Urea"}}),
]


def audit():
    return [{"audit_id": f"a{i}", "entity_type": t, "entity_id": e, "action_type": a, "changes": ch,
             "created_at": day(-ago) + "T10:00:00+05:30", "performed_by_name": who, "product_code": "ITM-1" if t == "PRODUCT" else None,
             "product_name": pn} for i, (t, e, a, who, ago, pn, ch) in enumerate(AUDIT_SPEC, 1)]


AUDIT = audit()


def page(rows, q):
    lo = int(q.get("skip", 0))
    return rows[lo:lo + int(q.get("limit", 10))]


def make_backend(products=None, offers=None, audit_rows=None, summary=None):
    prods, offs, aud = (PRODUCTS if products is None else products), (OFFERS if offers is None else offers), (AUDIT if audit_rows is None else audit_rows)

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        if path.endswith("/admin-catalog/stats"):
            return httpx.Response(200, json={"data": {"total": 8, "active": 6, "inactive": 2, "seasonal_count": 2}})
        if path.endswith("/summary"):
            return httpx.Response(200, json={"data": summary or {"total": 4, "active": 3, "inactive": 1, "archived": 1, "seasonal_count": 2,
                                                                 "source": "isolated"}})
        if path.endswith("/products") and "/partners/" in path:
            rows = [p for p in prods if p["is_archived"] == (q.get("archived") == "true")]
            if q.get("category_id"):
                rows = [p for p in rows if p["category_id"] == q["category_id"]]
            return httpx.Response(200, json={"data": page(rows, q), "total": len(rows)})
        if path.endswith("/seasonal-offers"):
            rows = list(offs)
            if q.get("parent_id"):
                rows = [o for o in rows if o["parent_id"] == q["parent_id"]]
            return httpx.Response(200, json={"data": page(rows, q), "total": len(rows)})
        if path.endswith("/catalog/audit-logs"):
            rows = [a for a in aud if (not q.get("entity_type") or a["entity_type"] == q["entity_type"])]
            return httpx.Response(200, json={"data": page(rows, q), "total": len(rows)})
        if path.endswith("/categories/"):
            return httpx.Response(200, json={"data": CATEGORIES, "total": len(CATEGORIES)})
        return httpx.Response(404, json={})

    return backend


backend = make_backend()
