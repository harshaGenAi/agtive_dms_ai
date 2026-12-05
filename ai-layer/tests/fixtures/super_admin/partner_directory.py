"""Made-up partner directory data for tests/test_super_admin_partner_directory.py, behind a fake backend.

130 directory entries (two pages of 100) and 130 products for partner p-1. Entries carry a database login name, port and the ids of staff who changed
them; products carry a farmer address and a document link. None of those may reach the model. "Today" is 2026-12-04.
"""
from __future__ import annotations

from datetime import date, timedelta

import httpx

TODAY = date(2026, 12, 4)
DB_USER = "partner_rw_17"
STAFF_ID = "staff-uuid-9"
FARMER_ADDRESS = "Plot 4 Village Road Nalgonda"


def day(offset):
    return f"{(TODAY - timedelta(days=offset)).isoformat()}T10:00:00"


def make_entries(n=130):
    rows = []
    for i in range(n):
        status = "failed" if i % 13 == 0 else "inactive" if i % 11 == 0 else "active"
        synced = ("NEW", "APPROVAL_PENDING", "ACTIVE")[i % 3]
        rows.append({"partner_directory_id": i + 1, "partner_id": None if synced == "NEW" and i % 2 else f"p-{i}", "name": f"Partner DB {i:03d}",
                     "db_host": f"db{i % 4}.example.internal", "db_port": 5432, "db_name": f"partner_{i:03d}", "db_user": DB_USER,
                     "secret_provider": "local", "status": status, "partner_synced": synced, "total_schemas": i % 5,
                     "created_by": STAFF_ID, "updated_by": STAFF_ID, "created_at": day(i), "updated_at": day(max(i - 1, 0))})
    return rows


ENTRIES = make_entries()
REACH = [
    {"partner_directory_id": 1, "partner_id": "p-1", "name": "Agro One", "db_host": "h1", "db_port": 5432, "db_name": "d1", "status": "active",
     "partner_synced": "ACTIVE", "is_reachable": True, "reason": "connected", "response_time_ms": 120, "checked_at": "2026-12-04T10:00:00+00:00"},
    {"partner_directory_id": 2, "partner_id": "p-2", "name": "Bharat Seeds", "db_host": "h2", "db_port": 5432, "db_name": "d2", "status": "active",
     "partner_synced": "ACTIVE", "is_reachable": False, "reason": "timeout", "response_time_ms": 5000, "checked_at": "2026-12-04T10:00:00+00:00"},
    {"partner_directory_id": 3, "partner_id": "p-3", "name": "Quiet Co", "db_host": "h3", "db_port": 5432, "db_name": "d3", "status": "active",
     "partner_synced": "APPROVAL_PENDING", "is_reachable": True, "reason": "connected", "response_time_ms": 380, "checked_at": "2026-12-04T10:00:00+00:00"},
    {"partner_directory_id": 4, "partner_id": "p-4", "name": "Odd Co", "db_host": "h4", "db_port": 5432, "db_name": "d4", "status": "active",
     "partner_synced": "ACTIVE", "is_reachable": False, "reason": "something_new", "response_time_ms": 10, "checked_at": None},
]


def make_products(n=130):
    rows = []
    for i in range(n):
        rows.append({"sku_id": f"sku-{i}", "item_code": f"PRD-{i:05d}", "name": f"Product {i:03d}", "brand_id": f"b{i % 3}", "brand_name": f"Brand {i % 3}",
                     "product_type": "Fertiliser" if i % 2 else "Seed", "status_id": "PS001", "category_id": f"c{i % 4}", "hsn_code": None if i % 10 == 0 else "3105",
                     "standard_price": 100.0, "selling_price": 0 if i % 20 == 0 else 90.0, "ceiling_price": 120.0, "gst_percentage": 5.0,
                     "image_url": None if i % 5 == 0 else "https://img/x.png", "is_published": i % 4 != 0, "is_active": i % 9 != 0, "is_archived": False,
                     "feature_products": i % 30 == 0, "percentage_offer": 0, "created_at": day(i), "updated_at": day(i),
                     "farmer_address": FARMER_ADDRESS, "document_url": "https://docs/secret.pdf", "sap_material_code": "SAP-1"})
    return rows


PRODUCTS = make_products()


def paged(rows, q):
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return {"data": rows[skip: skip + limit], "total": len(rows)}


class Backend:
    def __init__(self, entries=None, product_status=200):
        self.calls = []
        self.entries = ENTRIES if entries is None else entries
        self.product_status = product_status

    def __call__(self, request):
        path, q = request.url.path, dict(request.url.params)
        self.calls.append((path, q))
        if path.endswith("/partner-directory/"):
            rows = [e for e in self.entries if all(not q.get(k) or e[k] == q[k] for k in ("status", "partner_synced"))]
            return httpx.Response(200, json=paged(rows, q))
        if path.endswith("/partner-directory/available"):
            return httpx.Response(200, json={"data": [e for e in self.entries[:6] if e["partner_synced"] == "NEW"]})
        if path.endswith("/partner-directory/partners"):
            return httpx.Response(200, json={"data": REACH})
        if path.endswith("/products"):
            if self.product_status != 200:
                return httpx.Response(self.product_status, json={})
            return httpx.Response(200, json=paged(PRODUCTS, q))
        if "/partner-directory/" in path:
            return httpx.Response(200, json={"data": self.entries[int(path.rsplit("/", 1)[1]) - 1]})
        return httpx.Response(404, json={})
