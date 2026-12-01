"""A small, made-up partner stock book (stock lines, alerts, batches, movements, warehouses) and a fake backend that serves it.

Rows have every field the real routes send (the inventory and warehouse routers, services and repositories were read), so
what a tool keeps and drops is tested against the full shape. Like the backend: the alerts come one row per batch, the stock
aging route returns every batch with no paging, and the movement routes cannot be filtered. "Today" is 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)

# product, category, warehouse id, warehouse name, quantity, reserved, damaged, expired, available, uom
LINES = [
    ("Urea", "Fertiliser", "W1", "Main Warehouse", 500, 50, 0, 0, 450, "BAG"),
    ("Urea", "Fertiliser", "W2", "North Depot", 20, 0, 0, 0, 20, "BAG"),
    ("DAP", "Fertiliser", "W1", "Main Warehouse", 160, 10, 0, 0, 150, "BAG"),
    ("DAP", "Fertiliser", "W2", "North Depot", 0, 0, 0, 0, 0, "BAG"),
    ("Zinc", "Micronutrient", "W1", "Main Warehouse", 10, 0, 0, 0, 10, "KG"),
    ("Zinc", "Micronutrient", "W2", "North Depot", 0, 0, 0, 0, 0, "KG"),
    ("Seed", "Seeds", "W1", "Main Warehouse", 340, 0, 0, 40, 300, "KG"),
    ("Neem Oil", "Pesticide", "W2", "North Depot", 0, 0, 0, 0, 0, "LTR"),
]


def status_of(avail: float) -> str:
    return "Out of Stock" if avail == 0 else "Low Stock" if avail <= 25 else "Moderate Stock" if avail < 200 else "Healthy"


def build_report() -> list[dict]:
    rows = []
    for product, cat, wid, wname, qty, res, dmg, exp, avail, uom in LINES:
        rows.append({
            "sku_id": f"sku-{product}", "product_name": product, "category_id": f"cat-{cat}", "category_name": cat, "brand_name": "Agtive",
            "warehouse_id": wid, "warehouse_name": wname, "quantity": float(qty), "reserved_qty": float(res), "damaged_qty": float(dmg),
            "expired_qty": float(exp), "available_qty": float(avail), "inventory_status": status_of(avail), "pack_size_value": 50.0,
            "uom_name": "Bag" if uom == "BAG" else uom, "uom_code": uom, "available_capacity": avail * 50.0, "worst_batch_status": "GOOD",
            "batch_count": 1, "uom": uom, "sales_uom": "MT" if uom == "BAG" else None, "conversion_factor": 0.05 if uom == "BAG" else None,
            "sales_uom_quantity": qty * 0.05 if uom == "BAG" else None, "available_sales_uom_quantity": avail * 0.05 if uom == "BAG" else None,
        })
    return rows


REPORT = build_report()

# one row per batch, as the backend sends them (Urea at North has two batches)
ALERTS = [
    {"sku_id": "sku-Urea", "product_name": "Urea", "category_id": "c1", "category_name": "Fertiliser", "warehouse_id": "W2", "warehouse_name": "North Depot",
     "quantity": 20.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 20.0, "reorder_level": 25.0, "batch_number": "B-U3",
     "alert_type": "Low Stock", "status": "Warning"},
    {"sku_id": "sku-Urea", "product_name": "Urea", "category_id": "c1", "category_name": "Fertiliser", "warehouse_id": "W2", "warehouse_name": "North Depot",
     "quantity": 20.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 20.0, "reorder_level": 25.0, "batch_number": "B-U4",
     "alert_type": "Low Stock", "status": "Warning"},
    {"sku_id": "sku-DAP", "product_name": "DAP", "category_id": "c1", "category_name": "Fertiliser", "warehouse_id": "W2", "warehouse_name": "North Depot",
     "quantity": 0.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 0.0, "reorder_level": 25.0, "batch_number": "B-D3",
     "alert_type": "Out of Stock", "status": "Critical"},
    {"sku_id": "sku-Zinc", "product_name": "Zinc", "category_id": "c2", "category_name": "Micronutrient", "warehouse_id": "W1", "warehouse_name": "Main Warehouse",
     "quantity": 10.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 10.0, "reorder_level": 50.0, "batch_number": "B-Z2",
     "alert_type": "Low Stock", "status": "Warning"},
    {"sku_id": "sku-Zinc", "product_name": "Zinc", "category_id": "c2", "category_name": "Micronutrient", "warehouse_id": "W2", "warehouse_name": "North Depot",
     "quantity": 0.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 0.0, "reorder_level": 25.0, "batch_number": None,
     "alert_type": "Out of Stock", "status": "Critical"},
    {"sku_id": "sku-Neem", "product_name": "Neem Oil", "category_id": "c3", "category_name": "Pesticide", "warehouse_id": "W2", "warehouse_name": "North Depot",
     "quantity": 0.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0, "available_qty": 0.0, "reorder_level": 25.0, "batch_number": "B-N1",
     "alert_type": "Out of Stock", "status": "Critical"},
]


def batch(product, number, category, warehouse, avail, expired, value, expiry, days, status) -> dict:
    return {"sku_id": f"sku-{product}", "product_name": product, "batch_number": number, "category": category, "available_qty": float(avail),
            "expired_qty": float(expired), "warehouse_name": warehouse, "stock_value": float(value), "expiry_date": expiry, "days_to_expiry": days,
            "stock_status": status}


AGING = [   # earliest expiry first, as the backend orders them
    batch("Zinc", "B-Z1", "Micronutrient", "North Depot", 0, 10, 1500, "2026-10-22", -40, "EXPIRED"),
    batch("Seed", "B-S1", "Seeds", "Main Warehouse", 0, 40, 4000, "2026-11-26", -5, "EXPIRED"),
    batch("Urea", "B-U2", "Fertiliser", "Main Warehouse", 150, 0, 45000, "2026-12-13", 12, "EXPIRING SOON"),
    batch("DAP", "B-D1", "Fertiliser", "Main Warehouse", 150, 0, 165000, "2027-01-20", 50, "GOOD"),
    batch("Neem Oil", "B-N1", "Pesticide", "North Depot", 0, 0, 0, "2027-02-15", 76, "OUT OF STOCK"),
    batch("Urea", "B-U1", "Fertiliser", "Main Warehouse", 300, 0, 90000, "2027-06-30", 211, "GOOD"),
]


def person(name: str) -> dict:
    return {"name": name, "email": f"{name.split()[0].lower()}@example.com", "avatar_url": "https://img.example.com/a.png"}


ADJUSTMENTS = [   # newest first
    {"sku_id": "sku-DAP", "product_name": "DAP", "warehouse_name": "Main Warehouse", "batch_number": "B-D1", "adjustment": 10.0, "reason": "MT-IN-ADJUSTMENT",
     "performed_by": "Asha Rao", "remarks": "Recount", "created_at": "2026-11-28T10:00:00+00:00"},
    {"sku_id": "sku-Seed", "product_name": "Seed", "warehouse_name": "Main Warehouse", "batch_number": "B-S1", "adjustment": -40.0, "reason": "MT-OUT-EXPIRED",
     "performed_by": person("Ravi Patil"), "remarks": None, "created_at": "2026-11-25T10:00:00+00:00"},
    {"sku_id": "sku-Urea", "product_name": "Urea", "warehouse_name": "Main Warehouse", "batch_number": "B-U1", "adjustment": -5.0, "reason": "MT-OUT-DAMAGE",
     "performed_by": "Asha Rao", "remarks": "Torn bags", "created_at": "2026-11-20T10:00:00+00:00"},
    {"sku_id": "sku-Zinc", "product_name": "Zinc", "warehouse_name": "North Depot", "batch_number": "B-Z1", "adjustment": -2.0, "reason": "MT-OUT-DAMAGE",
     "performed_by": "Ravi Patil", "remarks": "Leak", "created_at": "2026-10-15T10:00:00+00:00"},
]


def transfer(product, qty, who, day, batch_no, before) -> dict:
    return {"sku_id": f"sku-{product}", "product_name": product, "from_warehouse": "Main Warehouse", "to_warehouse": "North Depot", "quantity": float(qty),
            "transfer_direction": "Transfer Out", "performed_by": who, "batch_number": batch_no, "balance_after": float(before - qty),
            "available_before": float(before), "available_after": float(before - qty), "reserved_qty": 50.0, "damaged_qty": 0.0, "expired_qty": 0.0,
            "available_qty": 450.0, "created_at": f"{day}T10:00:00+00:00"}


TRANSFERS = [transfer("Urea", 100, "Asha Rao", "2026-11-18", "B-U1", 550), transfer("DAP", 50, "Ravi Patil", "2026-11-10", "B-D1", 200),
             transfer("Urea", 20, "Asha Rao", "2026-10-30", "B-U1", 570)]

INVENTORY_AUDIT = [
    {"audit_id": "x1", "sku_id": "sku-Urea", "action_type": "TRANSFER", "from_warehouse_name": "Main Warehouse", "to_warehouse_name": "North Depot", "product_name": "Urea",
     "quantity": 100.0, "batch_number": "B-U1", "performed_by_name": "Asha Rao", "ref_id": "ref1", "remark": None, "created_at": "2026-11-18T10:00:00+00:00"},
    {"audit_id": "x2", "sku_id": "sku-DAP", "action_type": "ADJUSTMENT", "from_warehouse_name": "Main Warehouse", "to_warehouse_name": "Main Warehouse", "product_name": "DAP",
     "quantity": 10.0, "batch_number": "B-D1", "performed_by_name": person("Ravi Patil"), "ref_id": "ref2", "remark": "Recount", "created_at": "2026-11-28T10:00:00+00:00"},
    {"audit_id": "x3", "sku_id": "sku-Urea", "action_type": "TRANSFER", "from_warehouse_name": "Main Warehouse", "to_warehouse_name": "North Depot", "product_name": "Urea",
     "quantity": 20.0, "batch_number": "B-U1", "performed_by_name": "Asha Rao", "ref_id": "ref3", "remark": None, "created_at": "2026-10-30T10:00:00+00:00"},
]

DASHBOARD = {"total_skus": 5, "in_stock": 2, "low_out_of_stock": 3, "active_warehouses": 2}
ANALYTICS = {
    "summary": {"total_inventory_value": 305500.0, "total_inventory_value_change_pct": 4.0, "total_skus": 5, "total_skus_change_pct": 0.0, "low_stock_items": 2,
                "low_stock_change_pct": 0.0, "out_of_stock_items": 3, "out_of_stock_change_pct": 50.0, "stock_turnover_rate": 5.0, "stock_turnover_change": 0.5},
    "fast_moving_products": [{"sku_id": "s1", "product_name": "Urea", "category_name": "Fertiliser", "qty_moved": 120.0},
                             {"sku_id": "s2", "product_name": "DAP", "category_name": "Fertiliser", "qty_moved": 50.0}],
    "slow_moving_products": [{"sku_id": "s3", "product_name": "Seed", "category_name": "Seeds", "qty_moved": 0.0}],
    "stock_availability": {"total": 5, "available": {"count": 2, "pct": 40.0}, "low_stock": {"count": 2, "pct": 40.0}, "out_of_stock": {"count": 1, "pct": 20.0}},
    "inventory_value_by_category": [{"category_id": "c1", "category_name": "Fertiliser", "value": 270000.0}, {"category_id": "c3", "category_name": "Seeds", "value": 35500.0}],
    "stock_aging": [{"stock_status": "GOOD", "batch_count": 3, "value": 255000.0}, {"stock_status": "EXPIRING SOON", "batch_count": 1, "value": 45000.0},
                    {"stock_status": "EXPIRED", "batch_count": 2, "value": 5500.0}, {"stock_status": "OUT OF STOCK", "batch_count": 1, "value": 0.0}],
}

WAREHOUSES_MANAGEMENT = [
    {"warehouse_id": "W1", "name": "Main Warehouse", "location_id": "LOC-1", "address": "12 Mill Road", "city": "Pune", "state_id": 27, "state": "Maharashtra",
     "postal_code": "411001", "manager_id": "u1", "manager_name": "Ravi Patil", "capacity": 5000.0, "is_active": True},
    {"warehouse_id": "W2", "name": "North Depot", "location_id": "LOC-2", "address": "4 Ring Road", "city": "Delhi", "state_id": 7, "state": "Delhi",
     "postal_code": "110001", "manager_id": None, "manager_name": None, "capacity": 3000.0, "is_active": True},
    {"warehouse_id": "W3", "name": "Old Yard", "location_id": "LOC-3", "address": "9 Canal Street", "city": "Nagpur", "state_id": 27, "state": "Maharashtra",
     "postal_code": "440001", "manager_id": None, "manager_name": None, "capacity": 800.0, "is_active": False},
]
WAREHOUSES_STOCK = [{"warehouse_id": "W1", "warehouse_name": "Main Warehouse", "has_stock": True},
                    {"warehouse_id": "W2", "warehouse_name": "North Depot", "has_stock": True}]
MANAGERS = [
    {"user_id": "u1", "name": "Ravi Patil", "email": "ravi@example.com", "mobile": "9111111111", "role_id": "r1", "org_type": "PARTNER", "org_id": "PRT00001",
     "status": "Active", "is_active": True, "assigned": True},
    {"user_id": "u2", "name": "Meena Kale", "email": "meena@example.com", "mobile": "9222222222", "role_id": "r1", "org_type": "PARTNER", "org_id": "PRT00001",
     "status": "Active", "is_active": True, "assigned": False},
    {"user_id": "u3", "name": "Anil Jain", "email": "anil@example.com", "mobile": "9333333333", "role_id": "r1", "org_type": "PARTNER", "org_id": "PRT00001",
     "status": "Inactive", "is_active": False, "assigned": False},
]

_SORTS = {"product_name": "product_name", "category": "category_name", "warehouse_name": "warehouse_name", "total": "quantity", "reserved_qty": "reserved_qty",
          "damaged_qty": "damaged_qty", "expired_qty": "expired_qty", "available_qty": "available_qty"}


def _page(rows: list, q: dict, default: int) -> list:
    skip, limit = int(q.get("skip", 0)), min(int(q.get("limit", default)), 100)
    return rows[skip:skip + limit]


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    route = path.split("/inventories", 1)[1]
    if route == "/dashboard":
        return ok(DASHBOARD)
    if route == "/analytics":
        return ok(ANALYTICS)
    if route == "/audit-logs":
        rows = [r for r in INVENTORY_AUDIT if not q.get("action_type") or r["action_type"] == q["action_type"]]
        rows = sorted(rows, key=lambda r: r["created_at"], reverse=True)
        return ok(_page(rows, q, 20), len(rows))
    if route == "/warehouses-management/managers":
        rows = [m for m in MANAGERS if not (q.get("exclude_assigned") == "true" and m["assigned"])]
        return ok(rows)
    if route == "/warehouses-management":
        s = (q.get("search") or "").lower()
        return ok([w for w in WAREHOUSES_MANAGEMENT if not s or s in w["name"].lower() or s in w["location_id"].lower()])
    if route == "/warehouses":
        return ok(WAREHOUSES_STOCK)
    if "/critical-alerts" in route:
        rows = [a for a in ALERTS if not q.get("warehouse_id") or a["warehouse_id"] == q["warehouse_id"]]
        return ok(_page(rows, q, 10), len(rows))
    if "/stock-aging" in route:
        s = (q.get("search") or "").lower()
        return ok([b for b in AGING if not s or any(s in str(b[k]).lower() for k in ("product_name", "batch_number", "warehouse_name"))])    # no paging
    if "/stock-adjustments" in route:
        return ok(_page(ADJUSTMENTS, q, 10), len(ADJUSTMENTS))
    if "/stock-transfers" in route:
        return ok(_page(TRANSFERS, q, 10), len(TRANSFERS))
    if "/stock-report" in route:
        s = (q.get("search") or "").lower()
        rows = [r for r in REPORT if not s or s in r["product_name"].lower()]
        key = _SORTS.get(q.get("sort_by", ""), "product_name")
        rows = sorted(rows, key=lambda r: (r[key], r["warehouse_id"]), reverse=q.get("sort_dir") == "desc")
        return ok(_page(rows, q, 10), len(rows))
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})
