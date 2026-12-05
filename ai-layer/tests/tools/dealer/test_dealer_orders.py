"""Dealer orders (DLR006): direction (bought / sold), totals split by direction, and the filters that read every page."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)


def order(i, requester, net=100.0, status="Delivered", product="Urea", day="2026-11-10"):
    return {"order_id": f"id{i}", "order_number": f"SO-{i}", "order_status": status, "requester_type": requester,
            "net_amount": net, "total_amount": net * 0.9, "total_discount": 5.0, "tax_amount": 10.0,
            "created_at": f"{day}T08:00:00+00:00", "updated_at": f"{day}T09:00:00+00:00",
            "expected_delivery_date": "2026-11-20", "payment_terms": "Credit", "dealer_name": f"Buyer {i}", "dealer_id": f"d{i}",
            "items": [{"product_name": product, "ordered_qty": 2, "amount": net * 0.9}],
            "delivery_details": {"delivered_at": "2026-11-15T10:00:00+00:00"}}


ORDERS = [order(1, "DEALER", 100), order(2, "DEALER", 300, product="DAP"), order(3, "SUB_DEALER", 50),
          order(4, "RETAILER", 70, status="CANCELLED"), order(5, "FARMER", 30, status="In Transit")]


class Backend:
    def __init__(self, orders=ORDERS):
        self.orders, self.requests = orders, []

    def __call__(self, request):
        self.requests.append(request)
        q = dict(request.url.params)
        rows = self.orders
        if q.get("requester_type"):
            rows = [r for r in rows if r["requester_type"] in q["requester_type"].split(",")]
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})


def run(tool, args, backend=None):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args, backend or Backend(), CTX).content)


def test_every_order_says_which_way_it_went():
    out = run("list_my_orders", {})
    assert {r["order_number"]: r["direction"] for r in out["data"]} == {
        "SO-1": "bought", "SO-2": "bought", "SO-3": "sold", "SO-4": "sold", "SO-5": "sold"}
    assert out["note"]["page_totals"]["by_direction"] == {"bought": 2, "sold": 3}
    assert out["note"]["rows_total"] == 5


def test_direction_bought_is_asked_of_the_backend_and_sold_is_filtered_here():
    backend = Backend()
    bought = run("list_my_orders", {"direction": "bought"}, backend)
    assert backend.requests[0].url.params["requester_type"] == "DEALER"
    assert [r["order_number"] for r in bought["data"]] == ["SO-1", "SO-2"]
    sold = run("list_my_orders", {"direction": "sold"})
    assert [r["order_number"] for r in sold["data"]] == ["SO-3", "SO-4", "SO-5"]
    assert sold["note"]["rows_total"] == 3 and sold["note"]["scan"]["complete"]


def test_totals_keep_what_was_bought_apart_from_what_was_sold():
    out = run("get_my_order_totals", {})["data"]
    assert out["bought"]["sales"]["orders"] == 2 and out["bought"]["sales"]["net_amount"] == 400.0
    assert out["sold"]["sales"]["orders"] == 2 and out["sold"]["sales"]["net_amount"] == 80.0   # SO-3 and SO-5
    assert out["sold"]["sales"]["cancelled_orders"] == 1
    assert out["bought"]["by_product"]["top_by_quantity"][0]["product"] in ("Urea", "DAP")


def test_totals_compare_both_directions():
    earlier = [order(9, "DEALER", 200, day="2026-10-10")]
    out = run("get_my_order_totals", {"date_from": "2026-11-01", "compare_from": "2026-10-01", "compare_to": "2026-10-31"},
              Backend(ORDERS + earlier))
    assert set(out["data"]["compare"]) >= {"bought", "sold", "earlier_period"}


def test_one_date_of_a_comparison_is_refused():
    out = run("get_my_order_totals", {"compare_from": "2026-10-01"})
    assert out["ok"] is False


def test_history_filters_by_direction():
    out = run("list_my_order_history", {"direction": "sold"}, Backend([o for o in ORDERS if o["order_status"] == "Delivered"]))
    assert [r["order_number"] for r in out["data"]] == ["SO-3"]
    assert out["data"][0]["direction"] == "sold"
