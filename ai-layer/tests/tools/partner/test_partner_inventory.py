"""The partner inventory and warehouse tools (PRT005): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import stock as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def names(out, key="product_name"):
    return [r[key] for r in out["data"]]


# =================================== get_inventory_dashboard ===================================
def test_dashboard_keeps_the_four_counts_and_adds_shares_and_the_alert_split():
    out = run("get_inventory_dashboard")
    d = out["data"]
    assert (d["total_skus"], d["in_stock"], d["low_out_of_stock"], d["active_warehouses"]) == (5, 2, 3, 2)
    assert (d["in_stock_pct"], d["low_out_of_stock_pct"], d["skus_per_warehouse"]) == (40.0, 60.0, 2.5)
    a = d["alerts"]
    assert (a["lines"], a["out_of_stock_lines"], a["low_stock_lines"], a["products"], a["warehouses_affected"]) == (5, 3, 2, 4, 2)
    assert "line is one product in one warehouse" in a["counted"] and out["note"]["scan"]["complete"] is True


def test_dashboard_still_answers_when_the_alerts_cannot_be_read():
    def handler(request):
        if request.url.path.endswith("/dashboard"):
            return httpx.Response(200, json={"data": dict(F.DASHBOARD)})
        return httpx.Response(500, json={"detail": "boom"})

    out = run("get_inventory_dashboard", handler=handler)
    assert out["ok"] is True and out["data"]["total_skus"] == 5 and "alerts" not in out["data"] and "not here" in out["note"]["alerts"]


# =================================== get_critical_stock_alerts ===================================
def test_alerts_are_one_per_product_per_warehouse_and_the_total_is_the_real_number():
    out = run("get_critical_stock_alerts")
    assert out["note"]["rows_total"] == 5                                  # the backend's own total is 6 (one row per batch)
    assert [(r["product_name"], r["warehouse_name"], r["alert_type"]) for r in out["data"]] == [
        ("DAP", "North Depot", "Out of Stock"), ("Neem Oil", "North Depot", "Out of Stock"), ("Zinc", "North Depot", "Out of Stock"),
        ("Urea", "North Depot", "Low Stock"), ("Zinc", "Main Warehouse", "Low Stock")]
    urea = next(r for r in out["data"] if r["product_name"] == "Urea")
    assert (urea["batch_count"], sorted(urea["batch_numbers"]), urea["shortfall"]) == (2, ["B-U3", "B-U4"], 5.0)


def test_alert_fields_kept_and_dropped():
    row = run("get_critical_stock_alerts")["data"][0]
    assert set(row) == {"product_name", "category_name", "warehouse_id", "warehouse_name", "quantity", "reserved_qty", "damaged_qty", "expired_qty",
                        "available_qty", "reorder_level", "alert_type", "status", "shortfall", "batch_count", "batch_numbers"}
    zinc = next(r for r in run("get_critical_stock_alerts")["data"] if r["warehouse_name"] == "Main Warehouse")
    assert (zinc["reorder_level"], zinc["shortfall"]) == (50.0, 40.0)                 # its own reorder level, not the default 25


def test_alert_page_totals_and_filters():
    t = run("get_critical_stock_alerts")["note"]["page_totals"]
    assert (t["alerts"], t["out_of_stock"], t["low_stock"], t["products"], t["warehouses"], t["total_shortfall"]) == (5, 3, 2, 4, 2, 120.0)
    assert len(run("get_critical_stock_alerts", {"alert_type": "Low Stock"})["data"]) == 2
    assert names(run("get_critical_stock_alerts", {"search": "zinc"})) == ["Zinc", "Zinc"]
    out, seen = recorded("get_critical_stock_alerts", {"warehouse_id": "W1"})
    assert names(out) == ["Zinc"] and seen[0].url.params["warehouse_id"] == "W1"


def test_alerts_page_through_the_collapsed_list():
    first = run("get_critical_stock_alerts", {"limit": 2})
    second = run("get_critical_stock_alerts", {"limit": 2, "skip": 2})
    assert names(first) == ["DAP", "Neem Oil"] and names(second) == ["Zinc", "Urea"] and first["note"]["rows_total"] == 5


# =================================== get_stock_aging ===================================
def test_aging_keeps_the_batch_fields_and_adds_the_risk():
    out = run("get_stock_aging")
    first = out["data"][0]
    assert set(first) == {"product_name", "batch_number", "category", "warehouse_name", "available_qty", "expired_qty", "stock_value", "expiry_date",
                          "days_to_expiry", "stock_status", "needs_action", "value_at_risk"} and "sku_id" not in first
    rows = {r["batch_number"]: r for r in out["data"]}
    assert (rows["B-U2"]["needs_action"], rows["B-U2"]["value_at_risk"]) == (True, 45000.0)
    assert (rows["B-S1"]["needs_action"], rows["B-S1"]["value_at_risk"], rows["B-S1"]["days_to_expiry"]) == (True, 4000.0, -5)
    assert (rows["B-D1"]["needs_action"], rows["B-D1"]["value_at_risk"]) == (False, 0.0)


def test_aging_totals_cover_every_batch():
    t = run("get_stock_aging")["note"]["totals"]
    assert t["batches"] == 6 and t["stock_value"] == 305500.0 and t["value_at_risk"] == 50500.0
    assert t["by_status"]["EXPIRED"] == {"batches": 2, "value": 5500.0} and t["by_status"]["GOOD"] == {"batches": 2, "value": 255000.0}
    assert t["expiring"] == {"within_30_days": {"batches": 1, "value": 45000.0}, "within_60_days": {"batches": 2, "value": 210000.0},
                             "within_90_days": {"batches": 3, "value": 210000.0}}
    assert t["value_at_risk_by_warehouse"][0] == {"warehouse": "Main Warehouse", "batches": 2, "value_at_risk": 49000.0}


def test_aging_filters():
    assert [r["batch_number"] for r in run("get_stock_aging", {"status": "EXPIRED"})["data"]] == ["B-Z1", "B-S1"]
    assert [r["batch_number"] for r in run("get_stock_aging", {"expiring_within_days": 30})["data"]] == ["B-U2"]       # expired batches are not "expiring"
    assert [r["batch_number"] for r in run("get_stock_aging", {"expiring_within_days": 60})["data"]] == ["B-U2", "B-D1"]
    north = run("get_stock_aging", {"warehouse": "north"})
    assert [r["batch_number"] for r in north["data"]] == ["B-Z1", "B-N1"] and north["note"]["totals"]["batches"] == 2
    _, seen = recorded("get_stock_aging", {"search": "urea"})
    assert seen[0].url.params["search"] == "urea"


def test_aging_is_not_cut_at_100_batches_because_the_route_has_no_paging():
    many = [F.batch(f"P{i:03d}", f"B{i:03d}", "Cat", "Main Warehouse", 10, 0, 100, "2027-01-01", 100, "GOOD") for i in range(150)]
    handler = lambda request: httpx.Response(200, json={"data": many})
    out = run("get_stock_aging", {"skip": 100, "limit": 25}, handler)
    assert out["note"]["rows_total"] == 150 and out["data"][0]["batch_number"] == "B100" and out["note"]["totals"]["batches"] == 150


# =================================== list_warehouses (inventory view) ===================================
def test_inventory_warehouses_and_the_totals():
    out = run("list_warehouses")
    assert [(w["warehouse_name"], w["has_stock"]) for w in out["data"]] == [("Main Warehouse", True), ("North Depot", True)]
    assert out["note"]["totals"] == {"warehouses": 2, "holding_stock": 2, "empty": 0}
    empty = run("list_warehouses", handler=lambda r: httpx.Response(200, json={"data": [{"warehouse_id": "W9", "warehouse_name": "Spare", "has_stock": False}]}))
    assert empty["note"]["totals"] == {"warehouses": 1, "holding_stock": 0, "empty": 1}


# =================================== get_stock_report ===================================
def test_report_keeps_18_fields_adds_2_and_drops_the_rest():
    row = run("get_stock_report", {"limit": 100})["data"][0]
    assert set(row) == {"product_name", "category_name", "brand_name", "warehouse_id", "warehouse_name", "quantity", "reserved_qty", "damaged_qty",
                        "expired_qty", "available_qty", "inventory_status", "uom", "sales_uom", "available_sales_uom_quantity", "batch_count",
                        "worst_batch_status", "reserved_pct", "unavailable_qty"}
    for gone in ("sku_id", "category_id", "pack_size_value", "uom_name", "uom_code", "available_capacity", "conversion_factor", "sales_uom_quantity"):
        assert gone not in row, gone


def test_report_flags_page_totals_and_the_default_page():
    out, seen = recorded("get_stock_report")
    assert seen[0].url.params["limit"] == "25"
    rows = {(r["product_name"], r["warehouse_id"]): r for r in out["data"]}
    assert rows[("Urea", "W1")]["reserved_pct"] == 10.0 and rows[("Seed", "W1")]["unavailable_qty"] == 40.0
    t = out["note"]["page_totals"]
    assert (t["lines"], t["products"], t["warehouses"]) == (8, 5, 2)
    assert t["by_status"] == {"Healthy": 2, "Low Stock": 2, "Moderate Stock": 1, "Out of Stock": 3} and "different products are not added" in t["scope"] or "units" in t["scope"]


def test_report_status_and_warehouse_filters_read_every_line():
    out = run("get_stock_report", {"status": "Out of Stock"})
    assert sorted((r["product_name"], r["warehouse_name"]) for r in out["data"]) == [("DAP", "North Depot"), ("Neem Oil", "North Depot"), ("Zinc", "North Depot")]
    assert out["note"]["rows_total"] == 3 and out["note"]["scan"]["complete"] is True
    north = run("get_stock_report", {"warehouse": "north", "limit": 100})
    assert north["note"]["rows_total"] == 4 and {r["warehouse_name"] for r in north["data"]} == {"North Depot"}
    assert run("get_stock_report", {"warehouse": "north", "status": "Low Stock"})["note"]["rows_total"] == 1


def test_report_sends_search_and_sort():
    _, seen = recorded("get_stock_report", {"search": "urea", "sort_by": "available_qty", "sort_dir": "desc"})
    q = seen[0].url.params
    assert (q["search"], q["sort_by"], q["sort_dir"]) == ("urea", "available_qty", "desc")


# =================================== get_stock_totals ===================================
def test_totals_count_lines_products_and_warehouses():
    d = run("get_stock_totals")["data"]
    assert (d["lines"], d["products"], d["warehouses"]) == (8, 5, 2)
    assert d["by_status"] == {"Healthy": 2, "Low Stock": 2, "Moderate Stock": 1, "Out of Stock": 3}
    assert d["out_of_stock_everywhere"] == {"count": 1, "products": ["Neem Oil"]}
    assert d["out_of_stock_in_some_warehouses"] == {"count": 2, "products": ["DAP", "Zinc"]}


def test_totals_by_product_warehouse_and_category():
    d = run("get_stock_totals")["data"]
    top = {p["product"]: p for p in d["by_product"]["top_by_available"]}
    assert (top["Urea"]["available_qty"], top["Urea"]["quantity"], top["Urea"]["reserved_qty"], top["Urea"]["warehouses"]) == (470.0, 520.0, 50.0, 2)
    assert [p["product"] for p in d["by_product"]["top_by_available"]][:3] == ["Urea", "Seed", "DAP"]
    assert d["by_product"]["lowest_available"][0]["product"] == "DAP" or d["by_product"]["lowest_available"][0]["available_qty"] == 0.0
    wh = {w["warehouse"]: w for w in d["by_warehouse"]}
    assert wh["Main Warehouse"] == {"warehouse": "Main Warehouse", "product_lines": 4, "out_of_stock_lines": 0, "low_stock_lines": 1}
    assert wh["North Depot"] == {"warehouse": "North Depot", "product_lines": 4, "out_of_stock_lines": 3, "low_stock_lines": 1}
    assert {c["category"]: c["products"] for c in d["by_category"]} == {"Fertiliser": 2, "Micronutrient": 1, "Seeds": 1, "Pesticide": 1}
    assert "different units" in d["units"] or "own unit" in d["units"]


def test_totals_for_one_product_give_its_lines():
    out, seen = recorded("get_stock_totals", {"search": "urea"})
    d = out["data"]
    assert seen[0].url.params["search"] == "urea" and d["products"] == 1
    assert [p["product"] for p in d["by_product"]["matching"]] == ["Urea"]
    assert sorted((r["warehouse_name"], r["available_qty"]) for r in d["lines_of_matching"]) == [("Main Warehouse", 450.0), ("North Depot", 20.0)]
    only_north = run("get_stock_totals", {"warehouse": "north"})["data"]
    assert only_north["lines"] == 4 and only_north["warehouses"] == 1


def test_totals_with_no_stock_do_not_fail():
    d = run("get_stock_totals", handler=lambda r: httpx.Response(200, json={"data": [], "total": 0}))["data"]
    assert d["lines"] == 0 and d["out_of_stock_everywhere"]["count"] == 0


# =================================== get_stock_adjustments ===================================
def test_adjustments_keep_the_change_and_add_the_reason_and_direction():
    out = run("get_stock_adjustments")
    rows = {r["product_name"]: r for r in out["data"]}
    assert "sku_id" not in rows["DAP"]
    assert (rows["DAP"]["direction"], rows["DAP"]["units"], rows["DAP"]["reason_label"]) == ("increase", 10.0, "Manual increase")
    assert (rows["Seed"]["direction"], rows["Seed"]["units"], rows["Seed"]["reason_label"], rows["Seed"]["days_ago"]) == ("decrease", 40.0, "Expired", 6)
    assert rows["Urea"]["reason"] == "MT-OUT-DAMAGE" and rows["Urea"]["reason_label"] == "Damaged" and rows["Urea"]["created_on"] == "2026-11-20"


def test_adjustments_keep_only_the_name_of_who_did_it():
    out = run("get_stock_adjustments")
    text = json.dumps(out)
    assert "example.com" not in text and "avatar" not in text
    assert {r["product_name"]: r["performed_by"] for r in out["data"]}["Seed"] == "Ravi Patil"
    t = out["note"]["page_totals"]
    assert (t["adjustments"], t["units_added"], t["units_removed"]) == (4, 10.0, 47.0)
    assert t["by_reason"] == {"Manual increase": 1, "Expired": 1, "Damaged": 2} and t["by_person"] == {"Asha Rao": 2, "Ravi Patil": 2}


def test_adjustments_filters_read_every_adjustment():
    damaged = run("get_stock_adjustments", {"reason": "Damaged"})
    assert sorted(names(damaged)) == ["Urea", "Zinc"] and damaged["note"]["rows_total"] == 2 and damaged["note"]["scan"]["complete"] is True
    assert names(run("get_stock_adjustments", {"product": "zinc"})) == ["Zinc"]
    november = run("get_stock_adjustments", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert sorted(names(november)) == ["DAP", "Seed", "Urea"] and november["note"]["rows_total"] == 3
    assert run("get_stock_adjustments", {"reason": "Damaged", "date_from": "2026-11-01"})["note"]["rows_total"] == 1
    _, seen = recorded("get_stock_adjustments")
    assert seen[0].url.params["limit"] == "25"


# =================================== get_stock_transfers ===================================
def test_transfers_keep_the_move_and_drop_the_source_balance_columns():
    out = run("get_stock_transfers")
    row = out["data"][0]
    assert set(row) == {"product_name", "from_warehouse", "to_warehouse", "quantity", "performed_by", "batch_number", "available_before", "available_after",
                        "created_at", "route", "created_on", "days_ago"}
    assert (row["route"], row["quantity"], row["available_before"], row["available_after"], row["days_ago"]) == ("Main Warehouse to North Depot", 100.0, 550.0, 450.0, 13)
    t = out["note"]["page_totals"]
    assert (t["transfers"], t["by_route"], t["units_by_product"], t["by_person"]) == (3, {"Main Warehouse to North Depot": 3}, {"Urea": 120.0, "DAP": 50.0}, {"Asha Rao": 2, "Ravi Patil": 1})


def test_transfer_filters_read_every_transfer():
    assert names(run("get_stock_transfers", {"product": "dap"})) == ["DAP"]
    assert run("get_stock_transfers", {"warehouse": "north"})["note"]["rows_total"] == 3                      # it reached North Depot
    assert run("get_stock_transfers", {"warehouse": "yard"})["note"]["rows_total"] == 0
    november = run("get_stock_transfers", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert sorted(names(november)) == ["DAP", "Urea"] and november["note"]["rows_total"] == 2


# =================================== get_inventory_analytics ===================================
def test_analytics_period_turnover_in_days_and_ranks():
    out = run("get_inventory_analytics")
    d = out["data"]
    assert d["period"] == {"movement_from": "2026-11-02", "movement_to": "2026-12-01", "days": 30, "stock_as_of": "2026-12-01",
                           "basis": "live stock today; movement over the last 30 days"}
    assert d["summary"]["stock_turnover_days"] == 73.0 and d["summary"]["total_inventory_value"] == 305500.0
    assert [(r["rank"], r["product_name"]) for r in d["fast_moving_products"]] == [(1, "Urea"), (2, "DAP")]
    assert "sku_id" not in d["fast_moving_products"][0] and "category_id" not in d["inventory_value_by_category"][0]


def test_analytics_value_by_category_and_aging_shares():
    d = run("get_inventory_analytics")["data"]
    assert [(c["category_name"], c["share_pct"]) for c in d["inventory_value_by_category"]] == [("Fertiliser", 88.4), ("Seeds", 11.6)]
    assert d["inventory_value_summary"] == {"categories": 2, "total_value": 305500.0, "largest_category": {"category_name": "Fertiliser", "value": 270000.0}}
    assert [(a["stock_status"], a["share_pct"]) for a in d["stock_aging"]] == [("GOOD", 83.5), ("EXPIRING SOON", 14.7), ("EXPIRED", 1.8), ("OUT OF STOCK", 0.0)]
    assert d["stock_availability"]["available"] == {"count": 2, "pct": 40.0}


def test_analytics_warns_that_it_covers_the_whole_network_and_sends_its_inputs():
    out, seen = recorded("get_inventory_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30", "category_id": "c1", "fast_moving_limit": 10,
                                                      "zone_name": "North"})
    assert "AND every warehouse of its dealers" in out["note"]["definitions"]["scope"]
    assert out["data"]["period"]["basis"] == "as asked" and out["data"]["period"]["stock_as_of"] == "2026-11-30"
    q = seen[0].url.params
    assert (q["category_id"], q["fast_moving_limit"], q["zone_name"]) == ("c1", "10", "North")


def test_analytics_with_no_turnover_has_no_days():
    data = json.loads(json.dumps(F.ANALYTICS))
    data["summary"]["stock_turnover_rate"] = 0.0
    d = run("get_inventory_analytics", handler=lambda r: httpx.Response(200, json={"data": data}))["data"]
    assert d["summary"]["stock_turnover_days"] is None


# =================================== get_inventory_audit_logs ===================================
def test_audit_keeps_the_action_and_drops_the_ids():
    out = run("get_inventory_audit_logs")
    text = json.dumps(out)
    assert "example.com" not in text and "avatar" not in text and "audit_id" not in text and "ref_id" not in text and "sku_id" not in text
    rows = {r["action_type"] + r["product_name"]: r for r in out["data"]}
    assert rows["ADJUSTMENTDAP"]["performed_by"] == "Ravi Patil" and rows["ADJUSTMENTDAP"]["remark"] == "Recount"
    assert out["data"][0]["created_on"] == "2026-11-28" and out["data"][0]["days_ago"] == 3
    t = out["note"]["page_totals"]
    assert (t["entries"], t["by_action"], t["by_person"]) == (3, {"ADJUSTMENT": 1, "TRANSFER": 2}, {"Asha Rao": 2, "Ravi Patil": 1})


def test_audit_filters():
    out, seen = recorded("get_inventory_audit_logs", {"action_type": "TRANSFER"})
    assert seen[0].url.params["action_type"] == "TRANSFER" and seen[0].url.params["limit"] == "25" and out["note"]["rows_total"] == 2
    assert run("get_inventory_audit_logs", {"product": "dap"})["note"]["rows_total"] == 1
    november = run("get_inventory_audit_logs", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert november["note"]["rows_total"] == 2 and november["note"]["scan"]["complete"] is True


# =================================== warehouses (management view) ===================================
def test_warehouse_details_keep_the_address_and_manager_and_add_stock_and_status():
    out = run("list_warehouse_details")
    rows = {w["name"]: w for w in out["data"]}
    assert set(rows["Main Warehouse"]) == {"warehouse_id", "name", "location_id", "address", "city", "state", "postal_code", "manager_name", "capacity",
                                           "is_active", "has_stock", "has_manager", "status_label"}
    assert (rows["Main Warehouse"]["has_manager"], rows["Main Warehouse"]["has_stock"], rows["Main Warehouse"]["status_label"]) == (True, True, "Active")
    assert (rows["North Depot"]["has_manager"], rows["North Depot"]["manager_name"]) == (False, None)
    assert (rows["Old Yard"]["status_label"], rows["Old Yard"]["has_stock"]) == ("Inactive", None)           # the stock view lists active warehouses only
    assert out["note"]["page_totals"] == {"warehouses": 3, "active": 2, "inactive": 1, "without_manager": 2, "holding_stock": 2, "total_capacity": 8800.0}


def test_warehouse_details_search_and_a_failed_stock_read():
    _, seen = recorded("list_warehouse_details", {"search": "north"})
    assert seen[0].url.params["search"] == "north"

    def handler(request):
        if request.url.path.endswith("/warehouses-management"):
            return httpx.Response(200, json={"data": F.WAREHOUSES_MANAGEMENT})
        return httpx.Response(500, json={"detail": "boom"})

    out = run("list_warehouse_details", handler=handler)
    assert out["ok"] is True and len(out["data"]) == 3 and "has_stock" in out["note"]


def test_managers_are_masked_and_marked_free_or_busy():
    out = run("list_warehouse_managers")
    text = json.dumps(out["data"])
    assert "9111111111" not in text and "ravi@example.com" not in text and "user_id" not in text and "role_id" not in text and "org_id" not in text
    rows = {m["name"]: m for m in out["data"]}
    assert rows["Ravi Patil"]["mobile"].endswith("1111") and rows["Ravi Patil"]["availability"] == "Running a warehouse"
    assert rows["Meena Kale"]["availability"] == "Free"
    assert rows["Anil Jain"]["availability"] == "Inactive"
    assert out["note"]["page_totals"] == {"managers": 3, "assigned": 1, "free": 1, "active": 2}
    assert "example.com" not in json.dumps(out["note"])
    free, seen = recorded("list_warehouse_managers", {"exclude_assigned": True})
    assert [m["name"] for m in free["data"]] == ["Meena Kale", "Anil Jain"] and seen[0].url.params["exclude_assigned"] == "true"
