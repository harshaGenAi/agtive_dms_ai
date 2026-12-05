"""The partner indent tools (PRT005): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import indents as F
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


def by_id(out):
    return {r["indent_id"][-3:]: r for r in out["data"]}


def ids(out):
    return sorted(r["indent_id"][-3:] for r in out["data"])


# =================================== get_indent_summary ===================================
def test_summary_keeps_the_nine_counts_and_adds_the_groupings():
    d = run("get_indent_summary")["data"]
    assert (d["total"], d["pending"], d["modified"], d["pending_dealer_response"], d["approved"], d["partially_approved"],
            d["rejected"], d["cancelled"], d["completed"]) == (13, 3, 1, 1, 3, 1, 1, 1, 1)
    assert (d["awaiting_partner"], d["awaiting_dealer"], d["open_indents"]) == (4, 1, 5)
    assert (d["approved_total"], d["decided"], d["approval_rate_pct"], d["rejection_rate_pct"]) == (5, 6, 83.3, 16.7)
    assert d["not_in_a_bucket"] == 1                                      # the Draft indent is in the total but in no bucket
    assert d["status_share_pct"]["pending"] == 23.1


def test_summary_explains_who_each_status_waits_for():
    note = run("get_indent_summary")["note"]
    assert "Modified" in note["waiting"] and note["status_names"]["modified"] == "Modified"


def test_summary_with_no_indents_does_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": {k: 0 for k in ("total", "pending", "partially_approved", "pending_dealer_response",
                                                                         "approved", "rejected", "modified", "cancelled", "completed")}})
    d = run("get_indent_summary", handler=empty)["data"]
    assert d["approval_rate_pct"] is None and d["open_indents"] == 0 and d["status_share_pct"]["pending"] is None


# =================================== list_indents ===================================
def test_list_keeps_24_fields_and_the_lines_adds_11_and_drops_the_rest():
    row = run("list_indents", {"limit": 100})["data"][0]
    kept = [k for k in row if k not in ("is_open", "waiting_on", "days_open", "days_since_update", "days_to_decide", "order_raised", "awaiting_order",
                                        "is_past_expected_date", "qty_requested", "qty_approved", "approved_qty_pct")]
    assert len(kept) == 25                                             # 24 plain fields and the lines
    for gone in ("request_id", "partner_id", "partner_name", "partner_code", "parent_type", "parent_id", "parent_name", "parent_code", "coupon_code",
                 "points_to_redeem", "redemption_id", "delivery_address", "warehouse_id", "ship_to_id", "ship_to_type", "org_type"):
        assert gone not in row, gone
    assert set(row["items"][0]) == {"product_name", "category", "requested_qty", "approved_qty", "sales_qty", "sales_uom_name", "unit_price", "total_amount"}


def test_list_flags():
    rows = by_id(run("list_indents", {"limit": 100}))
    one = rows["001"]
    assert (one["is_open"], one["waiting_on"], one["days_open"], one["is_past_expected_date"], one["qty_requested"], one["qty_approved"]) == (True, "Partner", 3, False, 105.0, 0.0)
    assert one["approved_qty_pct"] is None and one["order_raised"] is False
    late = rows["002"]
    assert (late["days_open"], late["is_past_expected_date"]) == (21, True)
    waiting = rows["005"]
    assert (waiting["waiting_on"], waiting["days_open"], waiting["is_past_expected_date"]) == ("Dealer", 19, False)   # due today is not past
    done = rows["006"]
    assert (done["is_open"], done["days_open"], done["days_to_decide"], done["order_raised"], done["awaiting_order"], done["approved_qty_pct"]) == (False, None, 2, True, False, 100.0)
    assert (rows["008"]["awaiting_order"], rows["009"]["awaiting_order"]) == (True, True)
    assert (rows["009"]["qty_requested"], rows["009"]["qty_approved"], rows["009"]["approved_qty_pct"], rows["009"]["days_to_decide"]) == (30.0, 12.0, 40.0, 3)
    assert (rows["010"]["days_to_decide"], rows["010"]["is_open"]) == (2, False)
    assert rows["012"]["days_to_decide"] is None                       # Completed has moved on since the decision


def test_list_page_totals_and_the_default_page():
    out, seen = recorded("list_indents")
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25"
    assert t["indents"] == 13 and t["grand_total"] == 366397.5 and t["open"] == 6 and t["approved_without_order"] == 2
    assert t["by_status"]["Pending"] == 3 and t["by_priority"] == {"High": 4, "Medium": 4, "Low": 5} and "this page" in t["scope"]


def test_sorting_by_value_works_because_the_tool_sends_the_real_column():
    out, seen = recorded("list_indents", {"sort_by": "total_value", "limit": 3})
    assert seen[0].url.params["sort_by"] == "grand_total"
    assert [r["indent_id"][-3:] for r in out["data"]] == ["010", "004", "001"]
    # the fixture, like the backend, ignores total_value and sorts by date: the largest would not come first
    wrong = F.backend(httpx.Request("GET", "http://x/api/v1/indents/list-indents", params={"sort_by": "total_value", "limit": 3}))
    assert [r["indent_id"][-3:] for r in wrong.json()["data"]] != ["010", "004", "001"]


def test_every_status_can_be_asked_for():
    for status, want in (("Cancelled", ["011"]), ("Completed", ["012"]), ("Modified", ["004"]), ("Pending Dealer Response", ["005"])):
        assert ids(run("list_indents", {"status": status})) == want, status


def test_list_open_only_awaiting_order_and_product_read_every_page():
    assert ids(run("list_indents", {"open_only": True, "limit": 100})) == ["001", "002", "003", "004", "005", "013"]
    awaiting = run("list_indents", {"awaiting_order": True, "limit": 100})
    assert ids(awaiting) == ["008", "009"] and awaiting["note"]["rows_total"] == 2 and awaiting["note"]["scan"]["complete"] is True
    zinc = run("list_indents", {"product": "zinc", "limit": 100})
    assert ids(zinc) == ["003", "005", "006", "009", "011"]
    assert ids(run("list_indents", {"product": "zinc", "open_only": True, "limit": 100})) == ["003", "005"]


def test_list_sends_its_filters():
    _, seen = recorded("list_indents", {"status": "Pending", "priority": "High", "territory": "North", "dealer_id": "dealer-DC001", "search": "Green"})
    q = seen[0].url.params
    assert (q["status"], q["priority"], q["territory"], q["dealer_id"], q["search"]) == ("Pending", "High", "North", "dealer-DC001", "Green")


# =================================== get_indent ===================================
def test_detail_keeps_the_dealer_credit_and_the_stock_and_drops_identity():
    d = run("get_indent", {"indent_id": "IND-2026-001"})["data"]
    assert set(d["dealer_info"]) == {"dealer_code", "name", "dealer_type", "contact_person", "mobile", "email", "approved_credit_limit",
                                     "outstanding_amount", "available_credit"}
    assert d["dealer_info"]["available_credit"] == 41000.0 and d["dealer_info"]["mobile"].endswith("1111") and "9111" not in d["dealer_info"]["mobile"]
    assert "dc001" not in d["dealer_info"]["email"] and d["dealer_info"]["email"].startswith("d***@")
    for gone in ("parent_info", "delivery_address", "request_id", "partner_id"):
        assert gone not in d
    assert d["warehouse_info"] == {"name": "Main Warehouse", "location_id": "LOC-1"} and d["ship_to_info"] == {}
    assert set(d["items"][0]) == {"product_name", "category", "requested_qty", "approved_qty", "sales_qty", "sales_uom_name", "unit_price", "total_amount",
                                  "gst_rate", "gst_amount", "dealer_price", "available_qty"}


def test_detail_says_whether_the_stock_covers_the_lines():
    ok = run("get_indent", {"indent_id": "IND-2026-001"})["data"]
    assert (ok["lines_short_of_stock"], ok["short_units"], ok["can_fulfil_from_stock"]) == (0, 0, True)
    short = run("get_indent", {"indent_id": "IND-2026-004"})["data"]                # asks 200 Urea, 120 in stock
    assert (short["lines_short_of_stock"], short["short_units"], short["can_fulfil_from_stock"]) == (1, 80.0, False)
    assert (short["days_open"], short["waiting_on"]) == (16, "Partner")


def test_detail_without_stock_figures_leaves_the_check_empty():
    def handler(request):
        r = F.detail_of(F.BY_ID["IND-2026-001"])
        for i in r["items"]:
            i["available_qty"] = None
        return httpx.Response(200, json={"data": r})

    d = run("get_indent", {"indent_id": "IND-2026-001"}, handler)["data"]
    assert d["can_fulfil_from_stock"] is None and d["lines_short_of_stock"] is None


def test_detail_of_an_unknown_indent_is_a_clear_error():
    out = run("get_indent", {"indent_id": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== get_indent_analytics ===================================
def test_analytics_is_built_here_because_the_backend_route_refuses_a_partner():
    refused = F.backend(httpx.Request("GET", "http://x/api/v1/indents/analytics"))
    assert refused.status_code == 403
    out, seen = recorded("get_indent_analytics")
    assert out["ok"] is True and all(r.url.path.endswith("/indents/list-indents") for r in seen)      # never the analytics route
    assert out["note"]["scan"] == {"orders_read": 13, "orders_matching": 13, "complete": True}


def test_analytics_totals():
    d = run("get_indent_analytics")["data"]
    i = d["indents"]
    assert (i["count"], i["value"], i["avg_value"], i["requested_qty"]) == (13, 366397.5, 28184.42, 1210.0)
    assert (i["approval_rate_pct"], i["rejection_rate_pct"], i["avg_days_to_decide"]) == (83.3, 16.7, 2.2)
    o = d["open"]
    assert (o["count"], o["waiting_on_partner"], o["waiting_on_dealer"], o["past_expected_date"]) == (6, 4, 1, 1)
    assert o["oldest"] == {"indent_id": "IND-2026-002", "dealer": "Sunrise Traders", "days_open": 21}
    assert d["approved_without_order"] == {"count": 2, "value": 29610.0}
    assert {b["bucket"]: b["count"] for b in d["pending_aging"]} == {"0-7 Days": 2, "7-15 Days": 1, "15-30 Days": 3, "30+ Days": 0}


def test_analytics_groupings():
    d = run("get_indent_analytics", {"product": "dap"})["data"]
    assert d["by_status"]["Pending"] == {"count": 3, "value": 55125.0}
    assert [(m["month"], m["indents"]) for m in d["by_month"]] == [("2026-10", 3), ("2026-11", 10)]
    dealers = d["by_dealer"]
    assert dealers["dealers"] == 4 and dealers["most_indents"] == {"dealer": "Green Agro", "indents": 5}
    assert dealers["most_value"]["dealer"] == "Green Agro" and dealers["most_rejected"] == {"dealer": "Green Agro", "rejected": 1}
    assert dealers["longest_open"] == {"dealer": "Sunrise Traders", "oldest_open_days": 21}
    top = d["by_product"]["top_by_requested_qty"]
    assert [(p["product"], p["requested_qty"]) for p in top] == [("Urea", 1030.0), ("Zinc", 135.0), ("DAP", 45.0)]
    assert [p["product"] for p in d["by_product"]["matching"]] == ["DAP"]


def test_analytics_compares_two_periods_and_gives_no_change_when_the_earlier_one_is_empty():
    d = run("get_indent_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})["data"]
    assert d["indents"]["count"] == 10 and d["compare"]["indents"] == {"now": 10, "before": 3, "change_pct": 233.3}
    none = run("get_indent_analytics", {"date_from": "2026-11-01", "compare_from": "2025-01-01", "compare_to": "2025-01-31"})["data"]["compare"]
    assert none["indents"]["before"] == 0 and none["indents"]["change_pct"] is None


def test_analytics_needs_both_comparison_dates_and_sends_its_filters():
    assert run("get_indent_analytics", {"compare_from": "2026-10-01"})["ok"] is False
    _, seen = recorded("get_indent_analytics", {"dealer_id": "dealer-DC001", "territory": "North", "status": "Pending"})
    q = seen[0].url.params
    assert (q["dealer_id"], q["territory"], q["status"]) == ("dealer-DC001", "North", "Pending")


def test_analytics_with_no_indents_does_not_divide_by_zero():
    d = run("get_indent_analytics", handler=lambda r: httpx.Response(200, json={"data": [], "total": 0}))["data"]
    assert d["indents"]["avg_value"] is None and d["indents"]["approval_rate_pct"] is None and d["open"]["oldest"] is None


# =================================== list_indent_audit_logs ===================================
def test_audit_keeps_the_name_and_reads_the_indent_and_the_reason():
    out = run("list_indent_audit_logs")
    text = json.dumps(out)
    assert "example.com" not in text and "avatar" not in text
    rows = {r["log_id"]: r for r in out["data"]}
    assert rows["a1"]["performed_by"] == "Meena Rao" and rows["a1"]["indent_number"] == "IND-2026-006" and rows["a1"]["reject_reason"] is None
    assert rows["a3"]["reject_reason"] == "Quantity too high for the season" and rows["a3"]["days_ago"] == 40
    t = out["note"]["page_totals"]
    assert (t["entries"], t["indents_touched"]) == (4, 3) and t["by_person"] == {"Asha Rao": 2, "Meena Rao": 1, "Ravi Patil": 1}


def test_audit_sends_its_filters_and_the_default_page():
    _, seen = recorded("list_indent_audit_logs", {"action": "REJECT", "date_from": "2026-10-01"})
    q = seen[0].url.params
    assert (q["action"], q["limit"]) == ("REJECT", "25")
