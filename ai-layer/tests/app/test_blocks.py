"""Blocks (tables and charts) from tool output: shaped like what the real totals and list tools return."""
import json

from app.chat.blocks import MAX_ROWS, build_blocks


def ok(tool, data, note=None):
    return {"tool": tool, "ok": True, "data": data, "note": note or {}}


def charts(blocks):
    return [b for b in blocks if b["type"] == "chart"]


def by_title(blocks, text):
    return next(b for b in blocks if text in b["title"])


# --- samples shaped like the totals tools ------------------------------------------------------
ORDER_TOTALS = {
    "scope": {"date_from": "2026-08-01", "date_to": "2026-10-31"},
    "sales": {"orders": 40, "net_amount": 910000.0},
    "by_status": {"Delivered": 20, "Approved": 8, "Cancelled": 4, "Ready for Pickup": 8},
    "by_month": [{"month": "2026-08", "orders": 10, "net_amount": 250000.0, "cancelled": 1},
                 {"month": "2026-09", "orders": 14, "net_amount": 310000.5, "cancelled": 2},
                 {"month": "2026-10", "orders": 16, "net_amount": 350000.0, "cancelled": 1}],
    "by_payment_terms": {"Credit": {"orders": 30, "net_amount": 700000.0}, "Advance": {"orders": 10, "net_amount": 210000.0}},
    "by_dealer": {"dealers": 2, "top_by_value": [
        {"dealer": "Ravi Agro", "dealer_id": "D1", "orders": 12, "net_amount": 500000.0, "open": 2, "overdue": 1},
        {"dealer": "Kisan Seeds", "dealer_id": "D2", "orders": 9, "net_amount": 410000.0, "open": 0, "overdue": 0}],
        "most_orders": {"dealer": "Ravi Agro", "orders": 12}},
    "by_product": {"products": 2, "top_by_quantity": [{"product": "Urea 45kg", "quantity": 300.0, "amount": 80000.0, "orders": 12},
                                                     {"product": "DAP 50kg", "quantity": 120.0, "amount": 150000.0, "orders": 6}]},
}


def test_partner_order_totals_give_month_line_status_pie_and_stop_at_three():
    blocks = build_blocks([ok("get_order_totals", ORDER_TOTALS)])
    assert len(blocks) == 3
    month = blocks[0]
    assert month["kind"] == "line" and month["labels"] == ["2026-08", "2026-09", "2026-10"]
    assert month["series"] == [{"name": "Net amount", "values": [250000.0, 310000.5, 350000.0]}]  # the order count is not mixed in
    assert month["unit"] == "INR" and month["title"] == "Net amount by month"
    pies = [b for b in blocks if b["kind"] == "pie"]
    assert pies and pies[0]["labels"][0] in ("Delivered", "Credit")


def test_order_totals_top_dealers_bar_has_names_and_no_ids():
    blocks = build_blocks([ok("get_order_totals", {"by_dealer": ORDER_TOTALS["by_dealer"]})])
    top = by_title(blocks, "Top dealers")
    assert top["kind"] == "bar" and top["labels"] == ["Ravi Agro", "Kisan Seeds"]
    assert top["series"][0]["values"] == [500000.0, 410000.0]
    assert "D1" not in json.dumps(blocks)


def test_top_products_use_quantity_in_qty_unit():
    blocks = build_blocks([ok("get_order_totals", {"by_product": ORDER_TOTALS["by_product"]})])
    top = by_title(blocks, "Top products")
    assert top["unit"] == "INR" or top["unit"] == "qty"
    assert top["labels"] == ["Urea 45kg", "DAP 50kg"]


INVOICE_TOTALS = {
    "invoices": {"count": 30, "invoiced": 500000.0},
    "aging": [{"bucket": "Not due", "outstanding": 40000.0}, {"bucket": "1-30", "outstanding": 25000.0},
              {"bucket": "31-60", "outstanding": 0.0}, {"bucket": "60+", "outstanding": 10000.0}],
    "by_status": {"Paid": {"invoices": 18, "amount": 300000.0}, "Over due": {"invoices": 7, "amount": 120000.0},
                  "Partially paid": {"invoices": 5, "amount": 80000.0}},
    "by_month": [{"month": "2026-09", "invoices": 12, "invoiced": 200000.0, "paid": 150000.0, "outstanding": 50000.0},
                 {"month": "2026-10", "invoices": 18, "invoiced": 300000.0, "paid": 180000.0, "outstanding": 120000.0}],
    "by_payment_mode": {"UPI": {"payments": 10, "amount": 200000.0}, "Cheque": {"payments": 4, "amount": 90000.0}},
}


def test_invoice_totals_month_chart_has_three_money_series_and_aging_is_a_category_bar():
    blocks = build_blocks([ok("get_invoice_totals", INVOICE_TOTALS)])
    month = by_title(blocks, "by month")
    assert month["kind"] == "bar"  # two months only: a line would say little
    assert [s["name"] for s in month["series"]] == ["Invoiced", "Paid", "Outstanding"]
    status = by_title(blocks, "by status")
    assert status["kind"] == "pie" and status["labels"] == ["Paid", "Over due", "Partially paid"]
    assert status["series"][0]["values"] == [300000.0, 120000.0, 80000.0] and status["unit"] == "INR"
    only_aging = build_blocks([ok("get_invoice_totals", {"aging": INVOICE_TOTALS["aging"]})])
    assert only_aging[0]["kind"] == "bar" and only_aging[0]["labels"][0] == "Not due"


DASHBOARD = {
    "network": {"dealers": 20, "total": 50},
    "trend": [{"bucket": "2026-11-01", "sales_value": 10000.0, "order_volume": 3, "growth_rate": None},
              {"bucket": "2026-11-02", "sales_value": 0, "order_volume": 0, "growth_rate": -100},
              {"bucket": "2026-11-03", "sales_value": 25000.0, "order_volume": 5, "growth_rate": 100}],
    "stock": {"total_skus": 100, "healthy": 70, "low_stock": 20, "out_of_stock": 10, "healthy_pct": 70.0},
    "pending_indents_list": [{"request_id": "R1", "dealer": "Ravi Agro", "estimated_value": 5000.0, "days_waiting": 3}],
}


def test_dashboard_gives_trend_line_and_stock_pie():
    blocks = build_blocks([ok("get_dashboard_overview", DASHBOARD)])
    trend = by_title(blocks, "trend")
    assert trend["kind"] == "line" and trend["labels"][0] == "2026-11-01" and trend["series"][0]["name"] == "Sales value"
    stock = by_title(blocks, "Stock health")
    assert stock["kind"] == "pie" and stock["labels"] == ["Healthy", "Low stock", "Out of stock"]
    assert stock["series"][0]["values"] == [70, 20, 10]


def test_dealer_invoices_nested_by_direction_get_prefixed_titles():
    data = {"received": INVOICE_TOTALS, "issued": {"by_month": INVOICE_TOTALS["by_month"]}}
    titles = [b["title"] for b in build_blocks([ok("get_dealer_invoice_totals", data)])]
    assert any(t.startswith("Received:") for t in titles)


def test_farmer_orders_by_retailer_uses_names_not_ids():
    data = {"by_retailer": {"retailers": 2, "top_by_spend": [
        {"retailer_id": "R9", "retailer_name": "Green Mart", "orders": 4, "net_amount": 12000.0, "_order_id": "O1"},
        {"retailer_id": "R8", "retailer_name": "Agri Hub", "orders": 2, "net_amount": 3000.0, "_order_id": "O2"}]}}
    top = build_blocks([ok("get_farmer_order_totals", data)])[0]
    assert top["labels"] == ["Green Mart", "Agri Hub"] and top["series"][0]["values"] == [12000.0, 3000.0]
    assert "R9" not in json.dumps(top) and "O1" not in json.dumps(top)


def test_returns_by_reason_and_month_counts():
    data = {"returns": {"count": 9}, "by_reason": {"Damaged": 5, "Expired": 3, "Wrong item": 1},
            "by_month": [{"month": "2026-09", "returns": 4, "units": 20.0, "value": 9000.0},
                         {"month": "2026-10", "returns": 5, "units": 31.0, "value": 14000.0}]}
    blocks = build_blocks([ok("get_return_totals", data)])
    reason = by_title(blocks, "by reason")
    assert reason["kind"] == "pie" and reason["unit"] == "count" and reason["series"][0]["values"] == [5, 3, 1]
    assert by_title(blocks, "by month")["series"][0]["name"] == "Value"


def test_network_onboarding_dict_of_months_is_a_line_and_many_territories_a_bar():
    data = {"onboarding": {"by_month": {"2026-08": 2, "2026-09": 4, "2026-10": 3}},
            "territory": {"by_territory": {f"T{i}": 20 - i for i in range(12)}}}
    blocks = build_blocks([ok("get_dealer_totals", data)])
    onboarding = by_title(blocks, "Onboarding")
    assert onboarding["kind"] == "line" and onboarding["series"][0]["values"] == [2, 4, 3]
    terr = by_title(blocks, "Territory")
    assert terr["kind"] == "bar" and len(terr["labels"]) == 10 and terr["labels"][0] == "T0"


# --- skipped charts ----------------------------------------------------------------------------
def test_pointless_charts_are_skipped():
    data = {"by_status": {"Delivered": 3}, "by_month": [{"month": "2026-10", "orders": 3, "net_amount": 100.0}],
            "by_reason": {"A": 0, "B": 0}, "aging": [{"bucket": "x", "outstanding": 0}, {"bucket": "y", "outstanding": 0}]}
    assert build_blocks([ok("get_x_totals", data)]) == []


def test_failed_or_empty_results_give_nothing():
    assert build_blocks([{"tool": "t", "ok": False, "data": None, "note": None}, ok("t", None), ok("t", [])]) == []


# --- tables ------------------------------------------------------------------------------------
ORDERS = [{"order_id": f"id{i}", "order_number": f"ORD-{i}", "order_status": "Delivered", "created_at": f"2026-10-0{i}T10:00:00Z",
           "dealer_name": "Ravi Agro", "dealer_id": "D1", "net_amount": 1000.5 * i, "mobile": "9999999999",
           "delivery_pin": "123456", "email": "a@b.c", "items": [{"x": 1}], "is_open": False, "payment_terms": "Credit"}
          for i in range(1, 6)]


def test_list_result_becomes_a_table_without_ids_contacts_or_nested_data():
    block = build_blocks([ok("list_orders", {"items": ORDERS}, {"rows_shown": 5, "rows_total": 42})])[0]
    assert block["type"] == "table" and block["title"] == "Orders"
    keys = [c["key"] for c in block["columns"]]
    assert keys[0] in ("order_number", "dealer_name") and "order_id" not in keys and "dealer_id" not in keys
    assert not {"mobile", "email", "delivery_pin", "items", "is_open"} & set(keys)
    kinds = {c["key"]: c["kind"] for c in block["columns"]}
    assert kinds["net_amount"] == "money" and kinds["created_at"] == "date" and kinds["order_status"] == "text"
    assert block["total_rows"] == 42 and block["truncated"] is True and len(block["rows"]) == 5
    assert block["rows"][0]["created_at"] == "2026-10-01"
    text = json.dumps(block)
    assert "9999999999" not in text and "a@b.c" not in text and "123456" not in text


def test_table_rows_are_capped_and_columns_limited():
    rows = [{f"col{c}": i for c in range(10)} | {"name": f"n{i}"} for i in range(40)]
    block = build_blocks([ok("list_things", rows)])[0]
    assert len(block["rows"]) == MAX_ROWS and block["total_rows"] == 40 and block["truncated"] is True
    assert len(block["columns"]) == 6 and block["columns"][0]["key"] == "name"


def test_single_row_or_single_column_gives_no_table():
    assert build_blocks([ok("list_orders", [ORDERS[0]])]) == []
    assert build_blocks([ok("list_names", [{"name": "a"}, {"name": "b"}])]) == []


def test_secret_keys_never_reach_a_block_and_values_are_json_safe():
    rows = [{"name": "A", "api_token": "tok", "aadhaar_no": "1", "ifsc_code": "X", "qty": 2, "when": object()},
            {"name": "B", "api_token": "tok", "aadhaar_no": "2", "ifsc_code": "Y", "qty": 3, "when": object()}]
    block = build_blocks([ok("list_things", rows)])[0]
    keys = [c["key"] for c in block["columns"]]
    assert not {"api_token", "aadhaar_no", "ifsc_code"} & set(keys)
    json.dumps(block)
    assert "tok" not in json.dumps(block) and "aadhaar" not in json.dumps(block)


def test_caps_three_blocks_most_informative_first():
    blocks = build_blocks([ok("get_order_totals", ORDER_TOTALS), ok("list_orders", ORDERS), ok("get_invoice_totals", INVOICE_TOTALS)])
    assert len(blocks) == 3
    assert blocks[0]["kind"] == "line"
    assert json.loads(json.dumps(blocks)) == blocks
