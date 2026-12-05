"""Farmer orders, invoices and returns: each tool run against a fake backend, the answer compared with plain code over the same data."""
import json
from datetime import date, timedelta
from unittest import mock

from app.session.context import UserContext
from tests.fixtures.farmer.orders import (FARMER_NAME, FARMER_PHONE, RETAILER_EMAIL, RETAILER_PHONE, RETAILERS, TODAY,
                                          Backend, make_invoices, make_orders, make_returns)
from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="farmer-user-1", org_id="", org_type="FARMER", allowed_modules=set())
CLOSED = ("Collected", "Order Closed", "Delivered", "CANCELLED")


def run(tool, args=None, backend=None):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = invoke(tool, args or {}, backend or Backend(), CTX)
    return json.loads(out.content)


def _no_private(out):
    text = json.dumps(out)
    for secret in (FARMER_PHONE, RETAILER_PHONE, RETAILER_EMAIL, FARMER_NAME, "27ABCDE1234F1Z5", "27AAAAA0000A1Z5",
                   "Plot 4", "secret road", "farmer-user-1"):
        assert secret not in text, secret


# ---- orders ----------------------------------------------------------------------------------------
def test_list_names_the_retailer_and_keeps_the_farmers_details_out():
    backend = Backend()
    out = run("list_my_farmer_orders", {"limit": 6}, backend)
    assert out["note"]["rows_total"] == 130 and len(out["data"]) == 6
    for row in out["data"]:
        assert row["retailer_name"] == RETAILERS[row["retailer_id"]]
        assert "dealer_name" not in row and "farmer_mobile" not in row and "partner_id" not in row
    _no_private(out)
    assert len([r for r in backend.requests if "get-order" in r.url.path]) == 3        # one lookup per retailer


def test_pickup_flags_and_page_totals():
    orders = make_orders()
    out = run("list_my_farmer_orders", {"status": "Ready for Pickup", "limit": 100})
    ready = [o for o in orders if o["order_status"] == "Ready for Pickup"]
    assert out["note"]["rows_total"] == len(ready) == len(out["data"])
    first = out["data"][0]
    assert first["is_ready_for_pickup"] and first["days_waiting_for_pickup"] == (TODAY - date.fromisoformat(ready[0]["updated_at"][:10])).days
    assert out["note"]["page_totals"]["ready_for_pickup"] == len(ready)
    assert out["note"]["page_totals"]["coupon_discount"] == round(sum(o["coupon_discount"] for o in ready), 2)
    assert first["status_label"] == "Ready for pickup"


def test_product_filter_reads_every_page_and_total_is_exact():
    orders = make_orders()
    out = run("list_my_farmer_orders", {"product": "urea", "limit": 100})
    want = [o for o in orders if "urea" in o["items"][0]["product_name"].lower()]
    assert out["note"]["rows_total"] == len(want) and out["note"]["scan"]["complete"]
    assert [r["order_number"] for r in out["data"]] == [o["order_number"] for o in want][:100]


def test_retailer_filter_is_sent_as_the_sellers_dealer_id():
    backend = Backend()
    out = run("list_my_farmer_orders", {"retailer_id": "R2"}, backend)
    assert backend.requests[0].url.params["dealer_id"] == "R2"
    assert out["note"]["rows_total"] == len([o for o in make_orders() if o["partner_id"] == "R2"])


def test_list_asks_for_25_rows_unless_given_a_limit():
    backend = Backend()
    run("list_my_farmer_orders", {}, backend)
    assert backend.requests[0].url.params["limit"] == "25"


def test_summary_counts_the_statuses_the_backend_leaves_out():
    orders = make_orders()
    out = run("get_my_farmer_order_summary")["data"]
    count = lambda s: sum(1 for o in orders if o["order_status"] == s)
    assert out["approved"] == count("APPROVED") and out["ready_for_pickup"] == count("Ready for Pickup")
    assert out["cancelled"] == count("CANCELLED") and out["split_check"] is True
    assert out["open_orders"] == sum(1 for o in orders if o["order_status"] not in CLOSED)
    assert out["cancelled_value"] == round(sum(o["net_amount"] for o in orders if o["order_status"] == "CANCELLED"), 2)
    assert out["sales_value"] == round(sum(o["net_amount"] for o in orders if o["order_status"] != "CANCELLED"), 2)


def test_totals_spend_savings_and_retailers_match_plain_code():
    orders = make_orders()
    start, end = "2026-10-01", "2026-11-30"
    mine = [o for o in orders if start <= o["created_at"][:10] <= end]
    sales = [o for o in mine if o["order_status"] != "CANCELLED"]
    out = run("get_my_farmer_order_totals", {"date_from": start, "date_to": end})
    d = out["data"]
    assert d["sales"]["orders"] == len(sales)
    assert d["sales"]["net_amount"] == round(sum(o["net_amount"] for o in sales), 2)
    assert d["sales"]["coupon_discount"] == round(sum(o["coupon_discount"] for o in sales), 2)
    assert d["sales"]["points_discount"] == round(sum(o["points_discount"] for o in sales), 2)
    assert d["sales"]["cancelled_orders"] == len(mine) - len(sales)
    assert d["awaiting_pickup"]["count"] == sum(1 for o in mine if o["order_status"] == "Ready for Pickup")
    top = d["by_retailer"]["top_by_spend"]
    for g in top:
        theirs = [o for o in sales if o["partner_id"] == g["retailer_id"]]
        assert g["net_amount"] == round(sum(o["net_amount"] for o in theirs), 2) and g["orders"] == len(theirs)
        assert g["retailer_name"] == RETAILERS[g["retailer_id"]] and "_order_id" not in g
    assert top[0]["net_amount"] >= top[-1]["net_amount"]
    assert "by_dealer" not in d
    _no_private(out)


def test_totals_read_every_page_and_say_so():
    orders = make_orders()
    out = run("get_my_farmer_order_totals")
    assert out["note"]["scan"] == {"orders_read": 130, "orders_matching": 130, "complete": True}
    assert out["data"]["sales"]["orders"] == sum(1 for o in orders if o["order_status"] != "CANCELLED")


def test_totals_by_product_and_compare():
    orders = make_orders()
    out = run("get_my_farmer_order_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "product": "dap",
                                             "compare_from": "2026-10-01", "compare_to": "2026-10-31"})["data"]
    nov = [o for o in orders if "2026-11-01" <= o["created_at"][:10] <= "2026-11-30" and o["order_status"] != "CANCELLED"]
    octo = [o for o in orders if "2026-10-01" <= o["created_at"][:10] <= "2026-10-31" and o["order_status"] != "CANCELLED"]
    dap = out["by_product"]["matching"][0]
    assert dap["quantity"] == sum(o["items"][0]["ordered_qty"] for o in nov if "DAP" in o["items"][0]["product_name"])
    assert out["compare"]["orders"] == {"now": len(nov), "before": len(octo), "change_pct": round((len(nov) - len(octo)) * 100 / len(octo), 1)}
    assert out["compare"]["earlier_spend"] == round(sum(o["net_amount"] for o in octo), 2)


def test_one_date_of_a_comparison_is_refused():
    for tool in ("get_my_farmer_order_totals", "get_my_farmer_invoice_totals", "get_my_farmer_return_totals"):
        assert run(tool, {"compare_from": "2026-10-01"})["ok"] is False


def test_order_detail_names_the_retailer_without_contacts_or_addresses():
    out = run("get_my_farmer_order", {"order_id": "o3"})
    d = out["data"]
    assert d["retailer_name"] == RETAILERS["R1"] and d["pickup_warehouse"] == "Green Agro Godown"
    assert d["is_ready_for_pickup"] and d["coupon_discount"] == 0.0 and "dealer_info" not in d
    assert d["items"][0]["points_applied"] == 0.0
    _no_private(out)


def test_order_detail_shows_coupon_and_points():
    d = run("get_my_farmer_order", {"order_id": "o0"})["data"]      # i=0: coupon 20, points 7, product discount 5
    assert (d["coupon_discount"], d["coupon_code"], d["points_discount"], d["total_discount"]) == (20.0, "KHARIF", 7.0, 32.0)


def test_tracking_gives_pickup_dates_and_hides_the_backend_steps():
    out = run("track_my_farmer_order", {"order_id": "o4"})            # Collected, placed 4 days before TODAY... day offsets are from the fixture
    d = out["data"]
    placed = date.fromisoformat(make_orders()[4]["created_at"][:10])
    assert d["approved_on"] == (placed + timedelta(days=1)).isoformat() and d["days_to_approve"] == 1
    assert d["ready_for_pickup_on"] == (placed + timedelta(days=3)).isoformat()
    assert d["collected_on"] == (placed + timedelta(days=5)).isoformat() and d["days_to_collect"] == 2
    assert d["retailer_name"] == RETAILERS["R2"] and d["current_label"] == "Collected"
    assert "steps" not in d and "current_step" not in d and "dealer_info" not in d
    _no_private(out)


def test_tracking_of_a_cancelled_order_gives_the_reason():
    d = run("track_my_farmer_order", {"order_id": "o6"})["data"]       # i=6 -> CANCELLED
    assert d["is_cancelled"] and d["cancel_reason"] == "Taking too long to be ready for pickup"


def test_tracking_of_a_ready_order_counts_the_wait():
    d = run("track_my_farmer_order", {"order_id": "o3"})["data"]
    ready_on = date.fromisoformat(d["ready_for_pickup_on"])
    assert d["is_ready_for_pickup"] and d["days_waiting_for_pickup"] == (TODAY - ready_on).days and d["collected_on"] is None


# ---- invoices --------------------------------------------------------------------------------------
def test_invoice_list_flags_and_privacy():
    out = run("list_my_farmer_invoices", {"limit": 100})
    assert out["note"]["rows_total"] == len(make_invoices(make_orders()))
    row = out["data"][0]
    assert "dealer_name" not in row and "dealer_mobile" not in row and "gst_number" not in row and "billing_address" not in row
    assert {"is_unpaid", "is_past_due", "days_overdue", "paid_pct"} <= set(row)
    _no_private(out)


def test_unpaid_and_past_due_filters_are_exact():
    invoices = make_invoices(make_orders())
    unpaid = [i for i in invoices if i["balance_amount"] > 0.005]
    out = run("list_my_farmer_invoices", {"unpaid_only": True, "limit": 100})
    assert out["note"]["rows_total"] == len(unpaid)
    assert out["note"]["page_totals"]["outstanding"] == round(sum(i["balance_amount"] for i in unpaid[:100]), 2)
    past = [i for i in unpaid if date.fromisoformat(i["due_date"]) < TODAY]
    assert run("list_my_farmer_invoices", {"past_due_only": True, "limit": 100})["note"]["rows_total"] == len(past)


def test_invoice_totals_match_plain_code():
    invoices = make_invoices(make_orders())
    d = run("get_my_farmer_invoice_totals")["data"]
    unpaid = [i for i in invoices if i["balance_amount"] > 0.005]
    past = [i for i in unpaid if date.fromisoformat(i["due_date"]) < TODAY]
    assert d["invoices"]["count"] == len(invoices)
    assert d["invoices"]["invoiced"] == round(sum(i["total_amount"] for i in invoices), 2)
    assert d["invoices"]["paid_in_cash"] == round(sum(i["paid_amount"] for i in invoices), 2)
    assert d["unpaid"] == {"count": len(unpaid), "outstanding": round(sum(i["balance_amount"] for i in unpaid), 2)}
    assert d["past_due"]["count"] == len(past) and d["past_due"]["amount"] == round(sum(i["balance_amount"] for i in past), 2)
    assert "by_dealer" not in d and "by_counterparty" not in d


def test_invoice_totals_for_a_period_and_compare():
    invoices = make_invoices(make_orders())
    inside = lambda a, b: [i for i in invoices if a <= i["invoice_date"] <= b]
    d = run("get_my_farmer_invoice_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30",
                                             "compare_from": "2026-10-01", "compare_to": "2026-10-31"})["data"]
    nov, octo = inside("2026-11-01", "2026-11-30"), inside("2026-10-01", "2026-10-31")
    assert d["invoices"]["invoiced"] == round(sum(i["total_amount"] for i in nov), 2)
    assert d["compare"]["invoiced"]["before"] == round(sum(i["total_amount"] for i in octo), 2)


def test_invoice_summary_adds_the_unpaid_count():
    invoices = make_invoices(make_orders())
    d = run("get_my_farmer_invoice_summary")["data"]
    assert d["unpaid"] == sum(1 for i in invoices if i["status"] != "paid") and d["total"] == len(invoices)


def test_invoice_detail_and_by_order():
    detail = run("get_my_farmer_invoice", {"invoice_id": "inv2"})
    by_order = run("get_my_farmer_invoice_by_order", {"order_id": "o2"})
    assert detail["data"]["invoice_number"] == by_order["data"]["invoice_number"] == "INV-2026-00002"
    assert detail["data"]["line_count"] == 1 and by_order["data"]["is_unpaid"] is True
    for out in (detail, by_order):
        assert "gst_number" not in out["data"] and "billing_address" not in out["data"] and "credit_summary" not in out["data"]
        _no_private(out)


# ---- returns ---------------------------------------------------------------------------------------
def test_return_list_names_the_retailer_and_filters_on_mode_and_product():
    returns = make_returns()
    out = run("list_my_farmer_returns")
    assert out["note"]["rows_total"] == 5 and out["data"][0]["retailer_name"] == RETAILERS["R1"]
    assert "dealer_name" not in out["data"][0] and "created_by_name" not in out["data"][0]
    _no_private(out)
    by_mode = run("list_my_farmer_returns", {"return_mode": "CREDIT_NOTE"})
    assert by_mode["note"]["rows_total"] == sum(1 for r in returns if r["return_mode"] == "CREDIT_NOTE")
    by_product = run("list_my_farmer_returns", {"product": "urea"})
    assert [r["return_number"] for r in by_product["data"]] == ["RET-0000", "RET-0003"]
    waiting = next(r for r in out["data"] if r["status"] == "SUBMITTED")
    assert waiting["is_waiting_for_decision"] and waiting["days_waiting"] == 1


def test_return_date_to_includes_the_last_day():
    last = (TODAY - timedelta(days=1)).isoformat()                    # RET-0000 was raised that day
    out = run("list_my_farmer_returns", {"date_from": last, "date_to": last})
    assert [r["return_number"] for r in out["data"]] == ["RET-0000"]


def test_return_totals_count_only_what_went_through():
    d = run("get_my_farmer_return_totals")["data"]
    went = [r for r in make_returns() if r["status"] in ("SUBMITTED", "APPROVED", "COMPLETED")]
    assert d["returns"]["count"] == len(went) and d["returns"]["value"] == sum(r["total_amount"] for r in went)
    assert d["returns"]["units"] == sum(r["total_quantity"] for r in went)
    assert d["not_counted"] == {"DRAFT": 1, "REJECTED": 1, "CANCELLED": 0}
    assert d["waiting_for_decision"]["count"] == 1 and d["decisions"]["approval_rate_pct"] == 66.7
    assert d["decisions"]["approved"] == 2 and d["decisions"]["rejected"] == 1
    top = d["by_retailer"]["top_by_value"]
    assert {t["retailer"] for t in top} <= set(RETAILERS.values()) and "by_dealer" not in d
    assert d["by_product"]["top_by_units"][0]["product"] == "Urea 45kg" and d["by_product"]["top_by_units"][0]["units"] == 5


def test_return_detail():
    out = run("get_my_farmer_return", {"return_id": "r1"})
    d = out["data"]
    assert d["has_credit_note"] and d["retailer_name"] == RETAILERS["R2"] and d["decision"] == "APPROVED"
    assert "dealer_name" not in d and "created_by_name" not in d
    _no_private(out)


def test_every_farmer_order_tool_survives_an_empty_or_odd_reply():
    import httpx
    from tests.helpers import BY_NAME
    names = [n for n in BY_NAME if "farmer_order" in n or "farmer_invoice" in n or "farmer_return" in n]
    assert len(names) == 13
    for name in names:
        args = {k: "x" for k in ("order_id", "invoice_id", "return_id") if k in BY_NAME[name].args}
        for reply in ({"data": []}, {"data": None}, {"data": {}}, {"data": "oops"}):
            invoke(name, args, lambda request, r=reply: httpx.Response(200, json={**r, "total": 0}), CTX)
