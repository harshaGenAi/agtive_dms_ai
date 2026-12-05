"""A made-up sub-dealer stock book and a fake backend that serves it (inventory_service/routers and order_service /my-products were read).

Two warehouses. The stock report has one line per product per warehouse, the alerts one row per BATCH, the aging one row per batch with no
paging, /orders/my-products one row per product in stock with the quantity of each active warehouse. "Today" is 2026-12-01.
"""
from __future__ import annotations

import httpx

WH = {"W1": "Main Warehouse", "W2": "Annex"}

# product, category, brand, warehouse, on hand, reserved, damaged, expired, status
LINES = [
    ("Urea", "Fertiliser", "Zuari", "W1", 100, 10, 0, 0, "Healthy"),
    ("Urea", "Fertiliser", "Zuari", "W2", 30, 0, 0, 5, "Moderate Stock"),
    ("DAP", "Fertiliser", "IFFCO", "W1", 20, 0, 0, 0, "Low Stock"),
    ("DAP", "Fertiliser", "IFFCO", "W2", 0, 0, 0, 0, "Out of Stock"),
    ("Zinc", "Micro", "Coromandel", "W1", 0, 0, 0, 0, "Out of Stock"),
    ("Neem Oil", "Pesticide", "Bayer", "W2", 8, 0, 1, 0, "Low Stock"),
]


def _lines() -> list[dict]:
    out = []
    for n, (p, cat, brand, w, qty, res, dam, exp, status) in enumerate(LINES, 1):
        out.append({"sku_id": f"sku-{p}", "product_name": p, "category_name": cat, "brand_name": brand, "warehouse_id": w, "warehouse_name": WH[w],
                    "quantity": float(qty), "reserved_qty": float(res), "damaged_qty": float(dam), "expired_qty": float(exp),
                    "available_qty": float(qty - res - dam - exp), "inventory_status": status, "uom": "Kg", "sales_uom": "Bag",
                    "available_sales_uom_quantity": float(qty - res - dam - exp), "batch_count": 1 + n % 2, "worst_batch_status": "GOOD",
                    "image_url": "https://img/x.png", "item_code": f"C{n}"})
    return out


STOCK = _lines()
# the alerts are one row per BATCH, and each row repeats the warehouse balance: DAP in W1 has two batches
ALERTS = [
    {"sku_id": "sku-DAP", "product_name": "DAP", "category_name": "Fertiliser", "warehouse_id": "W1", "warehouse_name": "Main Warehouse", "quantity": 20.0,
     "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 20.0, "reorder_level": 25.0, "batch_number": "B1",
     "alert_type": "Low Stock", "status": "Warning"},
    {"sku_id": "sku-DAP", "product_name": "DAP", "category_name": "Fertiliser", "warehouse_id": "W1", "warehouse_name": "Main Warehouse", "quantity": 20.0,
     "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 20.0, "reorder_level": 25.0, "batch_number": "B2",
     "alert_type": "Low Stock", "status": "Warning"},
    {"sku_id": "sku-DAP", "product_name": "DAP", "category_name": "Fertiliser", "warehouse_id": "W2", "warehouse_name": "Annex", "quantity": 0.0,
     "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 0.0, "reorder_level": 25.0, "batch_number": "B3",
     "alert_type": "Out of Stock", "status": "Critical"},
    {"sku_id": "sku-Zinc", "product_name": "Zinc", "category_name": "Micro", "warehouse_id": "W1", "warehouse_name": "Main Warehouse", "quantity": 0.0,
     "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 0.0, "reorder_level": 10.0, "batch_number": "B4",
     "alert_type": "Out of Stock", "status": "Critical"},
    {"sku_id": "sku-Neem", "product_name": "Neem Oil", "category_name": "Pesticide", "warehouse_id": "W2", "warehouse_name": "Annex", "quantity": 8.0,
     "reserved_qty": 0.0, "damaged_qty": 1.0, "expired_qty": 0.0, "available_qty": 7.0, "reorder_level": 25.0, "batch_number": "B5",
     "alert_type": "Low Stock", "status": "Warning"},
]
AGING = [
    {"product_name": "Urea", "batch_number": "U1", "category": "Fertiliser", "warehouse_name": "Main Warehouse", "available_qty": 90.0, "expired_qty": 0.0,
     "stock_value": 27000.0, "expiry_date": "2027-08-01", "days_to_expiry": 243, "stock_status": "GOOD"},
    {"product_name": "Urea", "batch_number": "U2", "category": "Fertiliser", "warehouse_name": "Annex", "available_qty": 25.0, "expired_qty": 5.0,
     "stock_value": 7500.0, "expiry_date": "2026-11-20", "days_to_expiry": -11, "stock_status": "EXPIRED"},
    {"product_name": "Neem Oil", "batch_number": "N1", "category": "Pesticide", "warehouse_name": "Annex", "available_qty": 7.0, "expired_qty": 0.0,
     "stock_value": 2100.0, "expiry_date": "2026-12-20", "days_to_expiry": 19, "stock_status": "EXPIRING SOON"},
    {"product_name": "DAP", "batch_number": "D1", "category": "Fertiliser", "warehouse_name": "Main Warehouse", "available_qty": 20.0, "expired_qty": 0.0,
     "stock_value": 22000.0, "expiry_date": "2027-02-15", "days_to_expiry": 76, "stock_status": "GOOD"},
]
WAREHOUSES = [{"warehouse_id": "W1", "warehouse_name": "Main Warehouse", "has_stock": True, "address": "12 High Street", "manager_mobile": "9000000002"},
              {"warehouse_id": "W2", "warehouse_name": "Annex", "has_stock": False}]
ADJUSTMENTS = [
    {"sku_id": "sku-Neem", "product_name": "Neem Oil", "warehouse_name": "Annex", "batch_number": "N1", "adjustment": -1.0, "reason": "MT-OUT-DAMAGE",
     "performed_by": "Asha Rao", "remarks": "Leaked, ring 9876543210", "created_at": "2026-11-28 10:00:00"},
    {"sku_id": "sku-Urea", "product_name": "Urea", "warehouse_name": "Annex", "batch_number": "U2", "adjustment": -5.0, "reason": "MT-OUT-EXPIRED",
     "performed_by": {"name": "Asha Rao", "email": "a@example.com"}, "remarks": None, "created_at": "2026-11-20 10:00:00"},
    {"sku_id": "sku-Urea", "product_name": "Urea", "warehouse_name": "Main Warehouse", "batch_number": "U1", "adjustment": 10.0, "reason": "MT-IN-ADJUSTMENT",
     "performed_by": "Ravi", "remarks": "Recount", "created_at": "2026-10-05 10:00:00"},
]
TRANSFERS = [
    {"sku_id": "sku-Urea", "product_name": "Urea", "from_warehouse": "Main Warehouse", "to_warehouse": "Annex", "quantity": 30.0, "performed_by": "Ravi",
     "batch_number": "U1", "available_before": 130.0, "available_after": 100.0, "created_at": "2026-11-25 10:00:00"},
    {"sku_id": "sku-DAP", "product_name": "DAP", "from_warehouse": "Annex", "to_warehouse": "Main Warehouse", "quantity": 15.0, "performed_by": "Ravi",
     "batch_number": "D1", "available_before": 15.0, "available_after": 0.0, "created_at": "2026-10-10 10:00:00"},
]
AUDIT = [
    {"audit_id": "a1", "sku_id": "sku-Urea", "action_type": "TRANSFER", "from_warehouse_name": "Main Warehouse", "to_warehouse_name": "Annex", "product_name": "Urea",
     "quantity": 30.0, "batch_number": "U1", "performed_by_name": "Ravi", "remark": "Move to annex", "created_at": "2026-11-25 10:00:00"},
    {"audit_id": "a2", "sku_id": "sku-Neem", "action_type": "ADJUSTMENT", "from_warehouse_name": None, "to_warehouse_name": "Annex", "product_name": "Neem Oil",
     "quantity": 1.0, "batch_number": "N1", "performed_by_name": "Asha Rao", "remark": "mail a@example.com", "created_at": "2026-11-28 10:00:00"},
]
PRODUCTS = [
    {"sku_id": "sku-Urea", "sku_code": "U-50", "product_name": "Urea", "image_url": "https://img/u.png", "brand_name": "Zuari", "category": "Fertiliser",
     "selling_price": 300.0, "standard_price": 320.0, "gst_percentage": 5.0, "total_available_qty": 115.0,
     "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Main Warehouse", "available_qty": 90.0}, {"warehouse_id": "W2", "warehouse_name": "Annex", "available_qty": 25.0}]},
    {"sku_id": "sku-DAP", "sku_code": "D-50", "product_name": "DAP", "image_url": None, "brand_name": "IFFCO", "category": "Fertiliser", "selling_price": 1100.0,
     "standard_price": 1200.0, "gst_percentage": 5.0, "total_available_qty": 20.0, "warehouses": [{"warehouse_id": "W1", "warehouse_name": "Main Warehouse", "available_qty": 20.0}]},
    {"sku_id": "sku-Neem", "sku_code": "N-1", "product_name": "Neem Oil", "image_url": None, "brand_name": "Bayer", "category": "Pesticide", "selling_price": 300.0,
     "standard_price": 330.0, "gst_percentage": 12.0, "total_available_qty": 7.0, "warehouses": [{"warehouse_id": "W2", "warehouse_name": "Annex", "available_qty": 7.0}]},
]


def _paged(rows: list, q: dict):
    lo = int(q.get("skip", 0))
    return {"data": rows[lo:lo + int(q.get("limit", 10))], "total": len(rows)}


def make_backend(stock=None, products=None):
    """The fake backend. `stock` replaces the stock report lines, `products` the /orders/my-products rows."""
    lines = STOCK if stock is None else stock
    mine = PRODUCTS if products is None else products

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        ok = lambda body: httpx.Response(200, json=body)
        if path.endswith("/inventories/dashboard"):
            return ok({"data": {"total_skus": 4, "in_stock": 2, "low_out_of_stock": 2, "active_warehouses": 2}})
        if path.endswith("/critical-alerts"):
            rows = [a for a in ALERTS if not q.get("warehouse_id") or a["warehouse_id"] == q["warehouse_id"]]
            return ok(_paged(rows, q))
        if path.endswith("/stock-aging"):
            s = (q.get("search") or "").lower()
            return ok({"data": [b for b in AGING if not s or s in b["product_name"].lower() or s in b["batch_number"].lower()]})
        if path.endswith("/inventories/warehouses"):
            return ok({"data": WAREHOUSES})
        if path.endswith("/stock-report"):
            s = (q.get("search") or "").lower()
            rows = [r for r in lines if not s or s in r["product_name"].lower()]
            return ok(_paged(rows, q))
        if path.endswith("/stock-adjustments"):
            return ok(_paged(ADJUSTMENTS, q))
        if path.endswith("/stock-transfers"):
            return ok(_paged(TRANSFERS, q))
        if path.endswith("/inventories/audit-logs"):
            rows = [a for a in AUDIT if not q.get("action_type") or a["action_type"] == q["action_type"]]
            return ok(_paged(rows, q))
        if path.endswith("/orders/my-products"):
            s = (q.get("search") or "").lower()
            return ok({"data": [p for p in mine if not s or s in p["product_name"].lower()]})
        return httpx.Response(404, json={"detail": f"fixture has no route {path}"})

    return backend


backend = make_backend()
