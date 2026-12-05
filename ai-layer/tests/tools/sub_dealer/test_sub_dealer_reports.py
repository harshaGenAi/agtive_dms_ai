"""The sub-dealer report tools (SDL005): four analytics tools and the overview.

Each expected figure is worked out here from the fixture's payloads with plain Python, not by the tool code.
"""
import json
from unittest import mock

import httpx

from app.session.context import UserContext
from tests.fixtures.sub_dealer import reports as F
from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u1", org_id="11111111-2222-3333-4444-555555555555", org_type="SUB_DEALER",
                  role="Sub-Dealer Admin", allowed_modules={"SDL005", "SDL008"})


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
def test_order_analytics_passes_filters_and_says_bought_and_sold_are_mixed():
    out, reqs = seen("get_sub_dealer_order_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30", "top_products_limit": 10,
                                                        "territory": "Nashik"})
    q = reqs[0].url.params
    assert (q["date_from"], q["date_to"], q["top_products_limit"], q["territory"]) == ("2026-11-01", "2026-11-30", "10", "Nashik")
    assert "bought and sold" in out["note"]["scope"]


def test_order_analytics_figures_match_plain_sums():
    d = run("get_sub_dealer_order_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    assert d["period"]["days"] == 30
    assert d["summary"]["avg_orders_per_day"] == round(8 / 30, 1)
    counts = [w["order_count"] for w in F.ORDERS["order_trend"]]
    assert d["order_trend_summary"]["total_orders"] == sum(counts)
    assert d["order_trend_summary"]["busiest_week"] == {"week_start": "2026-11-16", "order_count": 5}
    top = {p["product_name"]: p for p in d["top_ordered_products"]}
    assert top["Urea"]["rank"] == 1 and top["Urea"]["avg_price"] == 100.0 and top["Urea"]["qty_share_pct"] == 60.0
    assert "sku_id" not in top["Urea"]


# ---- invoices (sales to retailers) --------------------------------------------------------------------
def test_invoice_analytics_is_my_sales_to_retailers_and_points_to_the_right_tool():
    out = run("get_sub_dealer_invoice_analytics", {"top_dealers_limit": 3})
    d, note = out["data"], out["note"]
    assert "dealer_outstanding" not in d and d["customer_outstanding"][0]["rank"] == 1
    assert "dealer_id" not in d["customer_outstanding"][0] and "gst_number" not in d["customer_outstanding"][0]
    assert d["summary"]["outstanding_amount"] == 1500.0
    assert d["receivables_vs_payables"]["i_am_owed_by_buyers"] == F.INV.RECEIVABLES
    assert d["receivables_vs_payables"]["i_owe_on_debit_notes"] == F.INV.PAYABLES
    assert "retailers" in note["definitions"]["scope"] and "get_sub_dealer_invoice_totals" in note["owed_to_supplier"]
    assert "farmer" not in json.dumps(note).lower() and "get_retailer" not in json.dumps(note)


def test_invoice_analytics_passes_the_limit_and_no_drill_down():
    _, reqs = seen("get_sub_dealer_invoice_analytics", {"top_dealers_limit": 7})
    q = reqs[0].url.params
    assert q["top_dealers_limit"] == "7" and "dealer_id" not in q


# ---- indents ----------------------------------------------------------------------------------------
def test_indent_analytics_figures_match_plain_sums():
    out = run("get_sub_dealer_indent_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    d = out["data"]
    s = d["summary"]
    assert s["avg_indents_per_day"] == round(10 / 30, 1) and s["pending_pct"] == 40.0 and s["rejected_pct"] == 10.0
    values = [w["indent_value"] for w in F.INDENTS["indent_trend"]]
    assert d["indent_trend_summary"]["total_indent_value"] == sum(values)
    assert d["indent_vs_order_totals"]["order_to_indent_pct"] == round(21000 * 100 / 35000, 1)
    assert d["top_indented_products"][0]["qty_share_pct"] == 75.0 and "sku_id" not in d["top_indented_products"][0]
    assert d["pending_indent_aging_summary"] == {"pending_indents": 4, "older_than_30_days": 2, "oldest_bucket_with_indents": "30+ Days"}
    assert "parent" in out["note"]["definitions"]["scope"]


def test_indent_analytics_sends_territory_and_limit_but_no_parent():
    _, reqs = seen("get_sub_dealer_indent_analytics", {"top_products_limit": 9, "territory": "Pune"})
    q = reqs[0].url.params
    assert q["top_products_limit"] == "9" and q["territory"] == "Pune" and "parent_id" not in q


# ---- inventory --------------------------------------------------------------------------------------
def test_inventory_analytics_ranks_shares_and_warns_about_the_scope():
    out = run("get_sub_dealer_inventory_analytics", {"slow_moving_limit": 3})
    d = out["data"]
    assert d["summary"]["stock_turnover_days"] == round(365 / 4.0, 1)
    assert [p["rank"] for p in d["fast_moving_products"]] == [1, 2] and "sku_id" not in d["fast_moving_products"][0]
    shares = {c["category_name"]: c["share_pct"] for c in d["inventory_value_by_category"]}
    assert shares == {"Fertiliser": 75.0, "Pesticide": 25.0}
    assert d["inventory_value_summary"]["largest_category"] == {"category_name": "Fertiliser", "value": 150000.0}
    assert {a["stock_status"]: a["share_pct"] for a in d["stock_aging"]} == {"Fresh": 60.0, "Aging": 40.0}
    assert "retailers beneath" in out["note"]["definitions"]["scope"] and "partner" not in out["note"]["definitions"]["scope"]


def test_inventory_analytics_passes_its_filters():
    _, reqs = seen("get_sub_dealer_inventory_analytics", {"category_id": "c1", "fast_moving_limit": 4, "slow_moving_limit": 6})
    q = reqs[0].url.params
    assert (q["category_id"], q["fast_moving_limit"], q["slow_moving_limit"]) == ("c1", "4", "6")


# ---- the overview -----------------------------------------------------------------------------------
def test_overview_combines_the_four_sections():
    out = run("get_sub_dealer_business_overview")
    d = out["data"]
    assert d["orders"]["total_orders"] == 8 and d["orders"]["top_product"] == "Urea"
    assert d["sales_to_retailers"]["outstanding_amount"] == 1500.0
    assert d["receivables_vs_payables"]["receivables"] == F.INV.RECEIVABLES
    assert d["indents"]["pending_indents"] == 4 and d["indents"]["pending_older_than_30_days"] == 2
    assert d["stock"]["total_inventory_value"] == 200000.0 and d["stock"]["slowest_product"] == "Neem Oil"
    assert d["stock"]["fastest_product"] == "Urea" and d["stock"]["stock_turnover_days"] == 91.2
    assert d["period"]["days"] == 30 and "unavailable" not in out["note"]


def test_overview_names_a_section_the_backend_could_not_answer():
    def handler(request):
        if request.url.path.endswith("/indents/analytics"):
            return httpx.Response(403, json={"detail": "no"})
        return F.backend(request)

    out = run("get_sub_dealer_business_overview", handler=handler)
    assert out["ok"] and out["data"]["indents"] is None and "indents" in out["note"]["unavailable"]
    assert out["data"]["orders"]["total_orders"] == 8 and out["data"]["stock"]["total_skus"] == 40


def test_tools_tolerate_odd_replies_and_failures():
    names = ("get_sub_dealer_order_analytics", "get_sub_dealer_invoice_analytics", "get_sub_dealer_indent_analytics",
             "get_sub_dealer_inventory_analytics", "get_sub_dealer_business_overview")
    for name in names:
        for body in ([], None, {"data": "x"}, {"data": {}}, {"data": []}):
            out = json.loads(invoke(name, {}, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
            assert isinstance(out, dict)
        out = json.loads(invoke(name, {}, lambda r: httpx.Response(500, json={"detail": "x"}), CTX).content)
        if name == "get_sub_dealer_business_overview":      # no section readable: still an answer, every section named unavailable
            assert out["ok"] and set(out["note"]["unavailable"]) == {"orders", "invoices", "indents", "inventory"}
        else:
            assert out["ok"] is False


def test_roles_and_module():
    from tools import REGISTRY
    mine = [t for t in REGISTRY if t.metadata.get("module") == "SDL005"]
    assert len(mine) == 5 and all(set(t.metadata["roles"]) == {"sub-dealer admin", "sub-dealer"} for t in mine)
