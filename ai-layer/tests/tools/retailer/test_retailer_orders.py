"""Retailer orders (RET002): purchases (bought) against customer orders (sold, a pickup flow), totals, privacy.
The fake backend serves both routes like order_service does; ground truth is worked out from the rows in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)


def line(name, qty, price):
    return {"product_name": name, "category": "Fert", "ordered_qty": qty, "dispatched_qty": qty, "delivered_qty": qty,
            "unit_price": price, "amount": qty * price, "discount_percent": 0}


def order(i, requester, status, day, net, items, **extra):
    return {"order_id": f"o{i}", "order_number": f"SO-{i}", "order_status": status, "requester_type": requester,
            "parent_type": "SUB_DEALER" if requester == "RETAILER" else "RETAILER", "created_at": f"{day}T08:00:00+00:00",
            "updated_at": f"{day}T09:00:00+00:00", "net_amount": net, "total_amount": net, "total_discount": 0.0,
            "tax_amount": 0.0, "payment_terms": "Credit", "items": items, "partner_id": "secret-partner",
            "farmer_mobile": "9876543210", "dealer_code": "9876500000", **extra}


BOUGHT = [order(1, "RETAILER", "Delivered", "2026-11-02", 1000.0, [line("Urea", 10, 100)], seller_name="Sub A", seller_code="S1", seller_type="SUB_DEALER"),
          order(2, "RETAILER", "In Transit", "2026-11-20", 500.0, [line("DAP", 2, 250)], seller_name="Sub B", seller_code="S2", seller_type="SUB_DEALER"),
          order(3, "RETAILER", "CANCELLED", "2026-11-22", 300.0, [line("Urea", 3, 100)], seller_name="Sub A", seller_code="S1", seller_type="SUB_DEALER"),
          order(4, "RETAILER", "APPROVED", "2026-12-01", 200.0, [line("Urea", 2, 100)], seller_name="Sub A", seller_code="S1", seller_type="SUB_DEALER")]
SOLD = [order(11, "FARMER", "Sales Order Created", "2026-12-02", 400.0, [line("Urea", 4, 100)], farmer_name="Ramu", dealer_name="Ramu"),
        order(12, "FARMER", "Ready for Pickup", "2026-11-25", 600.0, [line("DAP", 2, 300)], farmer_name="Sita", dealer_name="Sita",
              updated_at="2026-11-30T09:00:00+00:00"),
        order(13, "FARMER", "Collected", "2026-11-10", 250.0, [line("Urea", 5, 50)], farmer_name="Ramu", dealer_name="Ramu"),
        order(14, "CUSTOMER", "Collected", "2026-11-12", 100.0, [line("Zinc", 1, 100)], dealer_name="Walk In Man", dealer_code="9998887776"),
        order(15, "FARMER", "CANCELLED", "2026-11-15", 90.0, [line("Urea", 1, 90)], farmer_name="Sita", dealer_name="Sita")]


def paged(rows, q):
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return rows[skip:skip + limit]


def backend(request):
    path, q = request.url.path, dict(request.url.params)
    if path.endswith("/orders/order-summary"):
        c = lambda s: sum(1 for o in BOUGHT if o["order_status"] == s)
        return httpx.Response(200, json={"data": {"total": 4, "sales_order": c("Sales Order Created"), "invoice": 0, "dispatch": 0,
                                                  "in_transit": c("In Transit"), "delivered": c("Delivered"), "order_closed": 0,
                                                  "collected": 0, "total_value": 2000.0}})
    if path.endswith("/orders/retailer-parent-orders"):
        rows = SOLD
        if q.get("status"):
            rows = [o for o in rows if o["order_status"] == q["status"]]
        summary = {"total": 5, "sales_order_created": 1, "approved": 0, "ready_for_pickup": 1, "collected": 2, "cancelled": 1}
        return httpx.Response(200, json={"success": True, "data": {"data": paged(rows, q), "total": len(rows), "summary": summary}})
    if "/orders/get-order/" in path:
        o = next(x for x in BOUGHT + SOLD if x["order_id"] == path.rsplit("/", 1)[-1])
        return httpx.Response(200, json={"data": {**o, "dealer_info": {"mobile": "9876543210", "gst_number": "GSTX", "dealer_otp": "4321",
                                                                      "name": "Me Retail", "email": "a@b.com"},
                                                  "delivery_details": {"delivered_address": "12 Some Street", "delivery_status": "ok"},
                                                  "dispatch_warehouse_info": {"warehouse_id": "w", "name": "Main WH"}}})
    if "/orders/tracking/" in path:
        oid = path.rsplit("/", 1)[-1]
        o = next(x for x in BOUGHT + SOLD if x["order_id"] == oid)
        hist = [{"timestamp": o["created_at"], "status": "Sales Order Created"}]
        if o["order_status"] == "Ready for Pickup":
            hist += [{"timestamp": "2026-11-26T08:00:00+00:00", "status": "APPROVED"},
                     {"timestamp": "2026-11-30T09:00:00+00:00", "status": "Ready for Pickup"}]
        info = {"dealer_type": "RETAILER", "name": "Me", "mobile": "9876543210"} if o["requester_type"] == "RETAILER" else {}
        return httpx.Response(200, json={"data": {"order_id": oid, "order_number": o["order_number"], "order_status": o["order_status"],
                                                  "status_history": hist, "dealer_info": info, "created_at": o["created_at"],
                                                  "updated_at": o["updated_at"], "is_terminal": False}})
    rows = BOUGHT                       # /orders/list-orders: the retailer's purchases only
    if q.get("status"):
        rows = [o for o in rows if o["order_status"] == q["status"]]
    if q.get("date_from"):
        rows = [o for o in rows if o["created_at"][:10] >= q["date_from"]]
    if q.get("date_to"):
        rows = [o for o in rows if o["created_at"][:10] <= q["date_to"]]
    return httpx.Response(200, json={"data": paged(rows, q), "total": len(rows)})


def run(tool, args, fn=backend):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args, fn, CTX).content)


def test_purchases_are_bought_with_the_supplier_named():
    out = run("list_retailer_orders", {})
    assert {o["order_number"]: o["direction"] for o in out["data"]} == {f"SO-{i}": "bought" for i in (1, 2, 3, 4)}
    assert out["data"][0]["seller_name"] == "Sub A" and out["data"][0]["status_label"] == "Delivered"
    assert out["note"]["page_totals"]["by_supplier"] == {"Sub A": 3, "Sub B": 1}


def test_supplier_and_product_filters_are_exact():
    out = run("list_retailer_orders", {"supplier": "sub a", "product": "urea"})
    assert [o["order_number"] for o in out["data"]] == ["SO-1", "SO-3", "SO-4"] and out["note"]["rows_total"] == 3


def test_purchase_totals_by_supplier_and_period():
    data = run("get_retailer_order_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]["purchases"]
    live = [o for o in BOUGHT if o["order_status"] != "CANCELLED" and "2026-11-01" <= o["created_at"][:10] <= "2026-11-30"]
    assert data["sales"]["orders"] == len(live) and data["sales"]["net_amount"] == sum(o["net_amount"] for o in live)
    assert data["sales"]["cancelled_orders"] == 1
    top = {g["supplier"]: g["net_amount"] for g in data["by_supplier"]["top_by_value"]}
    assert top == {"Sub A": 1000.0, "Sub B": 500.0}
    urea = next(p for p in data["by_product"]["top_by_quantity"] if p["product"] == "Urea")
    assert urea["quantity"] == 10          # the cancelled 3 are left out


def test_customer_orders_have_buyer_and_pickup_flags_and_no_phone():
    out = run("list_retailer_customer_orders", {})
    by = {o["order_number"]: o for o in out["data"]}
    assert by["SO-11"]["is_awaiting_my_approval"] is True and by["SO-11"]["buyer_name"] == "Ramu"
    assert by["SO-12"]["is_ready_for_pickup"] is True and by["SO-12"]["days_waiting_for_pickup"] == 4
    assert by["SO-14"]["buyer_type"] == "Walk-in customer" and by["SO-14"]["buyer_name"] == "Walk In Man"
    assert all(o["direction"] == "sold" for o in out["data"])
    text = json.dumps(out)
    assert "9876543210" not in text and "9998887776" not in text and "secret-partner" not in text
    assert out["note"]["backend_summary"]["ready_for_pickup"] == 1
    assert out["note"]["page_totals"]["awaiting_my_approval"] == 1 and out["note"]["page_totals"]["collected"] == 2


def test_customer_filters():
    out = run("list_retailer_customer_orders", {"ready_for_pickup": True, "min_days_waiting": 3})
    assert [o["order_number"] for o in out["data"]] == ["SO-12"]
    out = run("list_retailer_customer_orders", {"buyer": "ramu"})
    assert [o["order_number"] for o in out["data"]] == ["SO-11", "SO-13"] and out["note"]["rows_total"] == 2
    out = run("list_retailer_customer_orders", {"awaiting_my_approval": True})
    assert [o["order_number"] for o in out["data"]] == ["SO-11"]
    out = run("list_retailer_customer_orders", {"buyer_type": "CUSTOMER"})
    assert [o["order_number"] for o in out["data"]] == ["SO-14"]
    out = run("list_retailer_customer_orders", {"date_from": "2026-11-20"})
    assert [o["order_number"] for o in out["data"]] == ["SO-11", "SO-12"]


def test_customer_totals_match_plain_code():
    out = run("get_retailer_customer_order_totals", {"date_from": "2026-11-01"})["data"]["sold"]
    live = [o for o in SOLD if o["order_status"] != "CANCELLED"]
    assert out["sales"]["orders"] == len(live) and out["sales"]["net_amount"] == sum(o["net_amount"] for o in live)
    assert out["sales"]["cancelled_orders"] == 1
    assert out["pickup"]["ready_for_pickup"] == {"count": 1, "net_amount": 600.0, "oldest_days_waiting": 4}
    assert out["pickup"]["awaiting_my_approval"] == {"count": 1, "net_amount": 400.0}
    assert out["pickup"]["collected"] == 2
    buyers = {b["buyer"]: b["net_amount"] for b in out["by_buyer"]["top_by_value"]}
    assert buyers == {"Sita": 600.0, "Ramu": 650.0, "Walk In Man": 100.0}
    assert out["by_buyer_type"]["Farmer"]["orders"] == 3 and out["by_buyer_type"]["Walk-in customer"]["orders"] == 1
    urea = next(p for p in out["by_product"]["top_by_quantity"] if p["product"] == "Urea")
    assert urea["quantity"] == 9


def test_customer_totals_compare_and_bad_compare():
    out = run("get_retailer_customer_order_totals", {"date_from": "2026-11-20", "compare_from": "2026-11-01", "compare_to": "2026-11-19"})["data"]
    assert out["compare"]["orders"] == {"now": 2, "before": 2, "change_pct": 0.0}
    assert run("get_retailer_customer_order_totals", {"compare_to": "2026-11-01"})["ok"] is False


def test_summary_has_both_flows():
    data = run("get_retailer_order_summary", {})["data"]
    assert data["total"] == 4 and data["approved"] == 1 and data["cancelled"] == 1
    assert data["customer_orders"]["waiting_for_my_approval"] == 1 and data["customer_orders"]["ready_for_pickup"] == 1


def test_detail_never_shows_phone_pin_gst_or_address_and_says_direction():
    sold = run("get_retailer_order", {"order_id": "o12"})["data"]
    assert sold["direction"] == "sold" and sold["buyer_name"] == "Sita" and sold["is_ready_for_pickup"] is True
    assert sold["pickup_warehouse"] == "Main WH"
    bought = run("get_retailer_order", {"order_id": "o1"})["data"]
    assert bought["direction"] == "bought" and bought["seller_name"] == "Sub A"
    text = json.dumps([sold, bought])
    for secret in ("9876543210", "GSTX", "4321", "a@b.com", "12 Some Street", "secret-partner"):
        assert secret not in text


def test_tracking_direction_and_pickup_steps():
    sold = run("get_retailer_order_tracking", {"order_id": "o12"})["data"]
    assert sold["direction"] == "sold" and sold["approved_on"] == "2026-11-26" and sold["ready_for_pickup_on"] == "2026-11-30"
    assert sold["days_waiting_for_pickup"] == 4 and "dealer_info" not in sold
    bought = run("get_retailer_order_tracking", {"order_id": "o2"})["data"]
    assert bought["direction"] == "bought" and "9876543210" not in json.dumps(bought)


def test_empty_and_odd_replies_do_not_raise():
    for body in ({"data": []}, {"data": None}, [], {"x": 1}, {"data": {"data": None, "summary": 5}}):
        fn = lambda r, b=body: httpx.Response(200, json=b)
        for tool, args in (("get_retailer_order_summary", {}), ("list_retailer_orders", {"supplier": "x"}),
                           ("get_retailer_order_totals", {}), ("list_retailer_customer_orders", {}),
                           ("list_retailer_customer_orders", {"buyer": "x"}), ("get_retailer_customer_order_totals", {}),
                           ("get_retailer_order", {"order_id": "a"}), ("get_retailer_order_tracking", {"order_id": "a"})):
            assert "ok" in run(tool, args, fn)
