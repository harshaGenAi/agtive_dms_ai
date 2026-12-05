"""The sub-dealer inventory tools (SDL002): what each keeps, drops and adds.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json
import re
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.sub_dealer import inventory as F
from tests.helpers import BASE_PATH, invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 1)
SD = UserContext(token="t", user_id="u1", org_id="SDL00007", org_type="SUB_DEALER", role="Sub-Dealer", allowed_modules={"SDL002"})
PHONE = re.compile(r"\d{10}")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args or {}, handler, SD).content)


def recorded(tool, args=None, handler=F.backend):
    seen = []

    def wrapper(request):
        seen.append(request)
        return handler(request)

    return run(tool, args, wrapper), seen


def avail(row):
    return row["available_qty"]


def bulk_lines(n=130):
    """n extra products, one line each in W1, 40 units each, so the report is longer than two pages of 100... for the totals scan."""
    return [{**F.STOCK[0], "sku_id": f"sku-b{i}", "product_name": f"Bulk {i}", "category_name": "Bulk" if i % 2 else "Other", "warehouse_id": "W1",
             "warehouse_name": "Main Warehouse", "quantity": 40.0, "reserved_qty": 0.0, "damaged_qty": 0.0, "expired_qty": 0.0,
             "available_qty": 40.0, "inventory_status": "Healthy"} for i in range(n)]


# =================================== dashboard ===================================
def test_dashboard_shares_and_the_alert_split_by_line():
    out = run("get_sub_dealer_inventory_dashboard")
    d = out["data"]
    assert d["total_skus"] == 4 and d["in_stock_pct"] == 50.0 and d["low_out_of_stock_pct"] == 50.0 and d["skus_per_warehouse"] == 2.0
    lines = {(a["sku_id"], a["warehouse_id"]) for a in F.ALERTS}
    assert d["alerts"]["lines"] == len(lines) == 4 and F.ALERTS and len(F.ALERTS) == 5       # 5 batch rows are 4 alerts
    assert d["alerts"]["out_of_stock_lines"] == 2 and d["alerts"]["low_stock_lines"] == 2
    assert d["alerts"]["products"] == 3 and d["alerts"]["warehouses_affected"] == 2


def test_dashboard_without_alerts_still_answers():
    def handler(request):
        return httpx.Response(500) if request.url.path.endswith("/critical-alerts") else F.backend(request)

    out = run("get_sub_dealer_inventory_dashboard", handler=handler)
    assert out["data"]["total_skus"] == 4 and "could not be read" in out["note"]["alerts"]


# =================================== critical alerts ===================================
def test_alerts_collapse_batches_and_work_out_the_shortfall():
    out = run("get_sub_dealer_critical_stock_alerts")
    assert out["note"]["rows_total"] == 4 and len(out["data"]) == 4
    first = out["data"][0]
    assert first["alert_type"] == "Out of Stock"                                             # most urgent first
    dap = next(a for a in out["data"] if a["product_name"] == "DAP" and a["warehouse_name"] == "Main Warehouse")
    assert dap["batch_count"] == 2 and dap["batch_numbers"] == ["B1", "B2"] and dap["shortfall"] == 5.0
    zinc = next(a for a in out["data"] if a["product_name"] == "Zinc")
    assert zinc["shortfall"] == 10.0
    pt = out["note"]["page_totals"]
    assert pt["alerts"] == 4 and pt["out_of_stock"] == 2 and pt["low_stock"] == 2 and pt["total_shortfall"] == 5.0 + 25.0 + 10.0 + 18.0


def test_alert_filters_and_the_login_id_in_the_path():
    out, seen = recorded("get_sub_dealer_critical_stock_alerts", {"alert_type": "Low Stock", "search": "neem", "warehouse_id": "W2"})
    assert [a["product_name"] for a in out["data"]] == ["Neem Oil"] and out["note"]["rows_total"] == 1
    assert seen[0].url.path == BASE_PATH + "/inventories/entity/SDL00007/critical-alerts"
    assert dict(seen[0].url.params)["warehouse_id"] == "W2"


# =================================== stock aging ===================================
def test_aging_totals_cover_every_batch_and_the_filters_apply():
    out = run("get_sub_dealer_stock_aging")
    t = out["note"]["totals"]
    assert out["note"]["rows_total"] == 4 and t["batches"] == 4
    assert t["stock_value"] == sum(b["stock_value"] for b in F.AGING)
    at_risk = [b for b in F.AGING if b["stock_status"] in ("EXPIRED", "EXPIRING SOON")]
    assert t["value_at_risk"] == sum(b["stock_value"] for b in at_risk) == 9600.0
    assert t["expiring"]["within_30_days"] == {"batches": 1, "value": 2100.0}                # the expired batch is not "expiring"
    assert t["expiring"]["within_90_days"]["batches"] == 2
    assert out["data"][0]["batch_number"] == "U2" or out["data"][0]["days_to_expiry"] is not None
    soon = run("get_sub_dealer_stock_aging", {"expiring_within_days": 30})
    assert [b["batch_number"] for b in soon["data"]] == ["N1"]
    assert [b["batch_number"] for b in run("get_sub_dealer_stock_aging", {"status": "EXPIRED"})["data"]] == ["U2"]
    assert [b["batch_number"] for b in run("get_sub_dealer_stock_aging", {"warehouse": "annex"})["data"]] == ["U2", "N1"]


# =================================== warehouses ===================================
def test_warehouses_drop_address_and_contact_and_count_empty():
    out = run("list_sub_dealer_warehouses")
    text = json.dumps(out)
    assert "9000000002" not in text and "High Street" not in text
    assert out["note"]["totals"] == {"warehouses": 2, "holding_stock": 1, "empty": 1}


# =================================== stock report and totals ===================================
def test_stock_report_asks_for_25_and_works_out_the_shares():
    out, seen = recorded("get_sub_dealer_stock_report")
    assert dict(seen[0].url.params)["limit"] == "25"
    assert seen[0].url.path == BASE_PATH + "/inventories/entity/SDL00007/stock-report"
    assert out["note"]["rows_total"] == 6
    urea = next(r for r in out["data"] if r["product_name"] == "Urea" and r["warehouse_name"] == "Main Warehouse")
    assert urea["reserved_pct"] == 10.0 and urea["unavailable_qty"] == 0.0
    annex = next(r for r in out["data"] if r["product_name"] == "Urea" and r["warehouse_name"] == "Annex")
    assert annex["unavailable_qty"] == 5.0
    assert "image_url" not in urea and "sku_id" not in urea and "item_code" not in urea


def test_stock_report_status_and_warehouse_filters_read_every_line():
    out = run("get_sub_dealer_stock_report", {"status": "Out of Stock"})
    assert sorted((r["product_name"], r["warehouse_name"]) for r in out["data"]) == [("DAP", "Annex"), ("Zinc", "Main Warehouse")]
    assert out["note"]["rows_total"] == 2 and out["note"]["scan"]["complete"] is True
    out = run("get_sub_dealer_stock_report", {"warehouse": "annex", "status": "Low Stock"})
    assert [r["product_name"] for r in out["data"]] == ["Neem Oil"]
    big = F.make_backend(stock=[*F.STOCK, *bulk_lines()])
    out = run("get_sub_dealer_stock_report", {"status": "Healthy"}, big)
    assert out["note"]["rows_total"] == 1 + 130 and out["note"]["scan"]["complete"] is True and len(out["data"]) == 25


def test_stock_totals_sum_each_product_across_warehouses():
    out = run("get_sub_dealer_stock_totals")
    d = out["data"]
    assert d["lines"] == 6 and d["products"] == 4 and d["warehouses"] == 2
    urea = next(p for p in d["by_product"]["top_by_available"] if p["product"] == "Urea")
    assert urea["available_qty"] == (100 - 10) + (30 - 5) == 115 and urea["warehouses"] == 2 and urea["quantity"] == 130
    assert d["out_of_stock_everywhere"]["products"] == ["Zinc"]
    assert sorted(d["out_of_stock_in_some_warehouses"]["products"]) == ["DAP"]
    assert d["by_status"] == {"Healthy": 1, "Moderate Stock": 1, "Low Stock": 2, "Out of Stock": 2}
    main = next(w for w in d["by_warehouse"] if w["warehouse"] == "Main Warehouse")
    assert main == {"warehouse": "Main Warehouse", "product_lines": 3, "out_of_stock_lines": 1, "low_stock_lines": 1}
    assert {c["category"]: c["products"] for c in d["by_category"]} == {"Fertiliser": 2, "Micro": 1, "Pesticide": 1}


def test_stock_totals_read_every_page_and_narrow_by_product_and_warehouse():
    big = F.make_backend(stock=[*F.STOCK, *bulk_lines()])
    out = run("get_sub_dealer_stock_totals", handler=big)
    assert out["data"]["lines"] == 136 and out["note"]["scan"] == {"lines_read": 136, "lines_matching": 136, "complete": True}
    one = run("get_sub_dealer_stock_totals", {"search": "urea", "warehouse": "annex"})
    assert one["data"]["lines"] == 1 and one["data"]["lines_of_matching"][0]["warehouse_name"] == "Annex"


# =================================== products in stock ===================================
def test_products_in_stock_have_totals_prices_named_and_no_ids():
    out = run("list_sub_dealer_products_in_stock")
    text = json.dumps(out)
    assert "img/u.png" not in text and "sku-Urea" not in text
    urea = next(p for p in out["data"] if p["product_name"] == "Urea")
    assert urea["catalogue_price"] == 300.0 and urea["mrp"] == 320.0 and urea["warehouse_count"] == 2
    assert [w["available_qty"] for w in urea["warehouses"]] == [90.0, 25.0]
    t = out["note"]["stock_totals"]
    assert t["products"] == 3 and t["total_units"] == 115 + 20 + 7 and t["units_by_category"] == {"Fertiliser": 135.0, "Pesticide": 7.0}
    assert [p["product_name"] for p in out["data"]] == ["Neem Oil", "DAP", "Urea"]           # fewest units first
    assert [p["product_name"] for p in run("list_sub_dealer_products_in_stock", {"low_below": 21})["data"]] == ["Neem Oil", "DAP"]
    assert [p["product_name"] for p in run("list_sub_dealer_products_in_stock", {"category": "pest"})["data"]] == ["Neem Oil"]


def test_products_in_stock_reads_past_100_products():
    many = [{**F.PRODUCTS[1], "sku_id": f"s{i}", "sku_code": f"X{i}", "product_name": f"Item {i}", "category": "Bulk" if i % 2 else "Other",
             "total_available_qty": float(i + 1)} for i in range(240)]
    big = F.make_backend(products=many)
    out = run("list_sub_dealer_products_in_stock", {"category": "bulk", "limit": 100}, big)
    assert out["note"]["rows_total"] == 120 and len(out["data"]) == 100
    assert out["note"]["stock_totals"]["products"] == 240
    low = run("list_sub_dealer_products_in_stock", {"low_below": 10}, big)
    assert low["note"]["rows_total"] == 9 and len(low["data"]) == 9                           # units 1..9, found beyond the first 100 rows


# =================================== adjustments, transfers, audit ===================================
def test_adjustments_directions_reasons_masked_remarks_and_names_only():
    out = run("get_sub_dealer_stock_adjustments")
    text = json.dumps(out)
    assert "a@example.com" not in text and "9876543210" not in text
    pt = out["note"]["page_totals"]
    assert pt["adjustments"] == 3 and pt["units_removed"] == 6.0 and pt["units_added"] == 10.0
    assert pt["by_reason"] == {"Damaged": 1, "Expired": 1, "Manual increase": 1} and pt["by_person"] == {"Asha Rao": 2, "Ravi": 1}
    rows = {r["batch_number"]: r for r in out["data"]}
    assert rows["N1"]["direction"] == "decrease" and rows["N1"]["units"] == 1.0 and rows["N1"]["days_ago"] == 3 and "Leaked" in rows["N1"]["remarks"]


def test_adjustment_filters_read_every_row_so_the_total_is_exact():
    out = run("get_sub_dealer_stock_adjustments", {"reason": "Expired"})
    assert [r["batch_number"] for r in out["data"]] == ["U2"] and out["note"]["rows_total"] == 1
    out = run("get_sub_dealer_stock_adjustments", {"date_from": "2026-11-01", "product": "urea"})
    assert [r["batch_number"] for r in out["data"]] == ["U2"]
    _, seen = recorded("get_sub_dealer_stock_adjustments")
    assert dict(seen[0].url.params)["limit"] == "25"


def test_transfers_routes_and_filters():
    out = run("get_sub_dealer_stock_transfers")
    assert out["note"]["page_totals"]["by_route"] == {"Main Warehouse to Annex": 1, "Annex to Main Warehouse": 1}
    assert out["note"]["page_totals"]["units_by_product"] == {"Urea": 30.0, "DAP": 15.0}
    assert [r["product_name"] for r in run("get_sub_dealer_stock_transfers", {"warehouse": "main", "date_from": "2026-11-01"})["data"]] == ["Urea"]
    assert run("get_sub_dealer_stock_transfers", {"product": "zinc"})["note"]["rows_total"] == 0


def test_inventory_audit_logs_names_and_masked_remarks():
    out = run("get_sub_dealer_inventory_audit_logs")
    assert "a@example.com" not in json.dumps(out)
    assert {r["performed_by"] for r in out["data"]} == {"Ravi", "Asha Rao"}
    assert out["note"]["page_totals"]["by_action"] == {"TRANSFER": 1, "ADJUSTMENT": 1}
    assert [r["action_type"] for r in run("get_sub_dealer_inventory_audit_logs", {"action_type": "TRANSFER"})["data"]] == ["TRANSFER"]
    assert [r["product_name"] for r in run("get_sub_dealer_inventory_audit_logs", {"product": "neem", "date_from": "2026-11-01"})["data"]] == ["Neem Oil"]


def test_no_tool_lets_the_model_choose_the_entity():
    import tools
    for t in tools.REGISTRY:
        if t.metadata.get("module") == "SDL002":
            props = t.tool_call_schema.model_json_schema().get("properties", {})
            assert not {"org_id", "entity_id", "warehouse_id_of"} & set(props) and all("{" not in p for p in props)
    out, seen = recorded("get_sub_dealer_stock_aging", {"search": "urea"})
    assert seen[0].url.path == BASE_PATH + "/inventories/entity/SDL00007/stock-aging"


# =================================== odd shapes ===================================
def test_odd_shapes_never_raise():
    names = ("get_sub_dealer_inventory_dashboard", "get_sub_dealer_critical_stock_alerts", "get_sub_dealer_stock_aging", "list_sub_dealer_warehouses",
             "get_sub_dealer_stock_report", "get_sub_dealer_stock_totals", "list_sub_dealer_products_in_stock", "get_sub_dealer_stock_adjustments",
             "get_sub_dealer_stock_transfers", "get_sub_dealer_inventory_audit_logs")
    for reply in ([], None, "text", {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"rows": 3}},
                  {"data": [{"warehouses": 3, "available_qty": "x", "days_to_expiry": None}], "total": 1}):
        for name in names:
            args = {"product": "x", "low_below": 5, "search": "x"}
            msg = invoke(name, {k: v for k, v in args.items() if k in _props(name)}, lambda r, reply=reply: httpx.Response(200, json=reply), SD)
            assert msg.status != "error", (name, reply)
            json.loads(msg.content)


def _props(name):
    import tools
    tool = next(t for t in tools.REGISTRY if t.name == name)
    return set(tool.tool_call_schema.model_json_schema().get("properties", {}))
