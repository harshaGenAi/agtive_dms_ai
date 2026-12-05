"""The retailer report tools (RET005): the three analytics tools and the overview.

Each expected figure is worked out here from the fixture's payloads with plain Python, not by the tool code.
"""
import json
from unittest import mock

import httpx

from app.session.context import UserContext
from tests.fixtures.retailer import reports as F
from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u1", org_id="11111111-2222-3333-4444-555555555555", org_type="RETAILER",
                  role="Retailer Admin", allowed_modules={"RET004", "RET005"})


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def seen(tool, args=None):
    reqs = []

    def handler(request):
        reqs.append(request)
        return F.backend(request)

    return run(tool, args, handler), reqs


# ---- orders ---------------------------------------------------------------------------------------
def test_order_analytics_passes_period_and_limit_and_names_the_scope():
    out, reqs = seen("get_retailer_order_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30", "top_products_limit": 10})
    q = reqs[0].url.params
    assert (q["date_from"], q["date_to"], q["top_products_limit"]) == ("2026-11-01", "2026-11-30", "10")
    assert reqs[0].url.path.endswith("/orders/analytics") and "purchases" in out["note"]["scope"]


def test_order_analytics_figures_match_plain_sums():
    d = run("get_retailer_order_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    assert d["period"]["days"] == 30 and d["period"]["compared_with"]["date_to"] == "2026-10-31"
    assert d["summary"]["avg_orders_per_day"] == round(8 / 30, 1)
    counts = [w["order_count"] for w in F.ORDERS["order_trend"]]
    assert d["order_trend_summary"]["total_orders"] == sum(counts) and d["order_trend_summary"]["weeks_with_no_orders"] == 1
    assert d["order_trend_summary"]["busiest_week"] == {"week_start": "2026-11-16", "order_count": 5}
    ind = sum(w["indent_value"] for w in F.ORDERS["indent_vs_order_conversion"])
    od = sum(w["order_value"] for w in F.ORDERS["indent_vs_order_conversion"])
    assert d["indent_vs_order_totals"] == {"indent_value": ind, "order_value": od, "order_to_indent_pct": round(od * 100 / ind, 1)}
    top = {p["product_name"]: p for p in d["top_ordered_products"]}
    assert top["Urea"]["rank"] == 1 and top["Urea"]["avg_price"] == 100.0 and top["Urea"]["qty_share_pct"] == 60.0
    assert "sku_id" not in top["Urea"]


# ---- invoices (sales) -------------------------------------------------------------------------------
def test_invoice_analytics_renames_buyers_and_flags_that_it_is_my_sales():
    out = run("get_retailer_invoice_analytics", {"top_dealers_limit": 3})
    d = out["data"]
    assert "dealer_outstanding" not in d and d["customer_outstanding"][0]["dealer_name"] == "Ramesh Farmer"
    assert d["customer_outstanding"][0]["share_of_listed_pct"] == 100.0 and d["customer_outstanding"][0]["rank"] == 1
    assert "dealer_id" not in d["customer_outstanding"][0] and "gst_number" not in d["customer_outstanding"][0]
    assert d["summary"]["outstanding_amount"] == 1500.0
    assert d["receivables_vs_payables"]["i_am_owed_by_buyers"] == F.INV.RECEIVABLES
    assert d["receivables_vs_payables"]["i_owe_on_debit_notes"] == F.INV.PAYABLES
    assert "RAISED" in out["note"]["definitions"]["scope"] and "get_retailer_account_position" in out["note"]["owed_to_supplier"]
    assert d["outstanding_aging_summary"]["total_outstanding"] == 1500.0


def test_invoice_analytics_passes_the_limit():
    _, reqs = seen("get_retailer_invoice_analytics", {"top_dealers_limit": 7})
    assert reqs[0].url.params["top_dealers_limit"] == "7"


# ---- indents ----------------------------------------------------------------------------------------
def test_indent_analytics_figures_match_plain_sums():
    d = run("get_retailer_indent_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    assert d["period"]["days"] == 30
    s = d["summary"]
    assert s["avg_indents_per_day"] == round(10 / 30, 1) and s["pending_pct"] == 40.0 and s["rejected_pct"] == 10.0
    values = [w["indent_value"] for w in F.INDENTS["indent_trend"]]
    assert d["indent_trend_summary"]["total_indent_value"] == sum(values) and d["indent_trend_summary"]["weeks_with_no_indents"] == 1
    assert d["indent_trend_summary"]["busiest_week"] == {"week_start": "2026-11-16", "indent_value": 20000.0}
    assert d["indent_vs_order_totals"]["order_to_indent_pct"] == round(21000 * 100 / 35000, 1)
    top = d["top_indented_products"]
    assert [p["rank"] for p in top] == [1, 2] and top[0]["qty_share_pct"] == 75.0 and "sku_id" not in top[0]
    assert d["top_indented_products_totals"] == {"products": 2, "quantity": 100.0}
    aging = {b["bucket"]: b for b in d["pending_indent_aging"]}
    assert aging["30+ Days"]["share_pct"] == 50.0
    assert d["pending_indent_aging_summary"] == {"pending_indents": 4, "older_than_30_days": 2, "oldest_bucket_with_indents": "30+ Days"}


def test_indent_analytics_sends_no_parent_or_territory_filter():
    _, reqs = seen("get_retailer_indent_analytics", {"top_products_limit": 9})
    q = reqs[0].url.params
    assert q["top_products_limit"] == "9" and "parent_id" not in q and "territory" not in q


# ---- the overview -----------------------------------------------------------------------------------
def test_overview_combines_the_three_sections():
    out = run("get_retailer_business_overview")
    d = out["data"]
    assert d["purchases"]["total_orders"] == 8 and d["purchases"]["top_product"] == "Urea"
    assert d["sales_to_farmers"]["outstanding_amount"] == 1500.0 and d["sales_to_farmers"]["biggest_debtor"] == "Ramesh Farmer"
    assert d["receivables_vs_payables"]["receivables"] == F.INV.RECEIVABLES
    assert d["indents"]["pending_indents"] == 4 and d["indents"]["pending_older_than_30_days"] == 2
    assert d["period"]["days"] == 30 and "unavailable" not in out["note"]


def test_overview_names_a_section_the_backend_could_not_answer():
    def handler(request):
        if request.url.path.endswith("/indents/analytics"):
            return httpx.Response(403, json={"detail": "no"})
        return F.backend(request)

    out = run("get_retailer_business_overview", handler=handler)
    assert out["ok"] and out["data"]["indents"] is None and "indents" in out["note"]["unavailable"]
    assert out["data"]["purchases"]["total_orders"] == 8


def test_tools_tolerate_odd_replies():
    from tests.helpers import BY_NAME
    for name in ("get_retailer_order_analytics", "get_retailer_invoice_analytics", "get_retailer_indent_analytics",
                 "get_retailer_business_overview"):
        for body in ([], None, {"data": "x"}, {"data": {}}, {"data": []}):
            out = json.loads(invoke(name, {}, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
            assert isinstance(out, dict)
    assert "get_retailer_business_overview" in BY_NAME
