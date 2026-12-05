"""Retailer returns (RET008): raised (to the supplier) against received (from farmers), counterparty, handover, totals,
returnable orders. Ground truth is worked out from RETURNS in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)


def ret(i, requester, status="SUBMITTED", amount=100.0, reason="DAMAGED", day="2026-11-10", who="Farmer"):
    return {"return_id": f"r{i}", "return_number": f"RET-{i}", "return_reason": reason, "return_mode": "CREDIT_NOTE",
            "status": status, "requester_type": requester, "parent_type": "RETAILER" if requester == "FARMER" else "SUB_DEALER",
            "dealer_name": None if requester == "FARMER" else "Me Retail", "partner_name": "Sub Dealer S",
            "partner_code": "SD1", "created_by_name": {"name": who, "email": "x@y.com"} if requester == "FARMER" else "Me User",
            "approved_by_name": None, "order_id": f"o{i % 2}", "total_quantity": 2, "total_amount": amount,
            "created_on": f"{day}T08:00:00+00:00", "from_entity_id": "secret-id",
            "items": [{"product_name": "Urea", "category_name": "Fertilizer", "quantity": 2, "total_amount": amount}],
            "status_history": [{"status": "SUBMITTED", "changed_on": f"{day}T08:00:00+00:00"}], "attachments": []}


RETURNS = [ret(1, "RETAILER", amount=100), ret(2, "RETAILER", "APPROVED", 300),
           ret(3, "FARMER", "SUBMITTED", 50, who="Ramu"), ret(4, "FARMER", "APPROVED", 70, who="Sita"),
           ret(5, "FARMER", "REJECTED", 40, who="Ramu"), ret(6, "FARMER", "COMPLETED", 60, who="Sita", day="2026-10-05")]

ORDERS = [{"order_id": "o1", "order_number": "SO-1", "order_status": "Delivered", "created_at": "2026-11-01", "warehouse_id": "w",
           "source_indent_id": "i1",
           "items": [{"item_id": "x", "sku_id": "s", "product_name": "Urea", "quantity": 5, "dealer_price": 10.0, "is_expired": True,
                      "batches": [{"batch_number": "B1", "expiry_date": "2026-10-01", "available_qty": 3, "is_expired": True,
                                   "warehouse_id": "w"}]},
                     {"item_id": "y", "sku_id": "t", "product_name": "DAP", "quantity": 2, "is_expired": False,
                      "batches": [{"batch_number": "B2", "expiry_date": "2027-10-01", "available_qty": 3, "is_expired": False}]}]}]


def backend(request):
    path, q = request.url.path, dict(request.url.params)
    if "/orders/get-order" in path:
        return httpx.Response(200, json={"data": {"order_number": "SO-1", "order_status": "Delivered"}})
    if path.endswith("/returns/orders"):
        return httpx.Response(200, json={"data": ORDERS})
    if "/returns/orders/" in path:
        return httpx.Response(200, json={"data": {**ORDERS[0], "total_amount": 10.0, "attachments": []}})
    if "/get-return/" in path:
        r = next(x for x in RETURNS if x["return_id"] == path.rsplit("/", 1)[-1])
        return httpx.Response(200, json={"data": {**r, "credit_note": None}})
    rows = RETURNS
    if q.get("status"):
        rows = [r for r in rows if r["status"] == q["status"]]
    if q.get("date_from"):
        rows = [r for r in rows if r["created_on"][:10] >= q["date_from"]]
    if q.get("date_to"):
        rows = [r for r in rows if r["created_on"][:10] <= q["date_to"]]
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})


def run(tool, args, fn=backend):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args, fn, CTX).content)


def test_each_return_says_which_way_it_goes_and_who_the_other_party_is():
    out = run("list_retailer_returns", {})
    by = {r["return_number"]: r for r in out["data"]}
    assert by["RET-1"]["direction"] == "raised" and by["RET-1"]["counterparty_name"] == "Sub Dealer S"
    assert by["RET-3"]["direction"] == "received" and by["RET-3"]["counterparty_name"] == "Ramu"
    assert by["RET-1"]["awaiting_my_decision"] is False and by["RET-3"]["awaiting_my_decision"] is True
    assert by["RET-4"]["awaiting_my_handover"] is True and by["RET-6"]["awaiting_my_handover"] is False
    assert by["RET-2"]["awaiting_my_handover"] is False          # my own return, approved by my supplier
    pt = out["note"]["page_totals"]
    assert pt["by_direction"] == {"raised": 2, "received": 4}
    assert pt["awaiting_my_decision"] == 1 and pt["awaiting_my_handover"] == 1


def test_nothing_private_in_a_row():
    text = json.dumps(run("list_retailer_returns", {}))
    assert "x@y.com" not in text and "secret-id" not in text


def test_filters_read_every_page_and_count_exactly():
    out = run("list_retailer_returns", {"awaiting_my_handover": True})
    assert [r["return_number"] for r in out["data"]] == ["RET-4"] and out["note"]["rows_total"] == 1
    out = run("list_retailer_returns", {"direction": "received", "counterparty": "sita"})
    assert [r["return_number"] for r in out["data"]] == ["RET-4", "RET-6"]
    out = run("list_retailer_returns", {"awaiting_my_decision": True})
    assert [r["return_number"] for r in out["data"]] == ["RET-3"]


def test_totals_keep_raised_and_received_apart():
    data = run("get_retailer_return_totals", {})["data"]
    counted = ("SUBMITTED", "APPROVED", "COMPLETED")
    for side, kinds in (("raised", ("RETAILER",)), ("received", ("FARMER",))):
        mine = [r for r in RETURNS if r["requester_type"] in kinds and r["status"] in counted]
        assert data[side]["returns"]["count"] == len(mine)
        assert data[side]["returns"]["value"] == sum(r["total_amount"] for r in mine)
    assert data["received"]["waiting_for_decision"]["count"] == 1
    assert data["received"]["decisions"]["approved_not_completed"] == 1
    names = {g["dealer"] for g in data["received"]["by_counterparty"]["top"]} if isinstance(data["received"]["by_counterparty"], dict) \
        and "top" in data["received"]["by_counterparty"] else None
    assert names is None or names == {"Ramu", "Sita"}


def test_totals_period_and_compare():
    out = run("get_retailer_return_totals", {"date_from": "2026-11-01", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    assert out["data"]["received"]["returns"]["count"] == 2
    assert out["data"]["compare"]["received"]["returns"]["now"] == 2
    assert out["data"]["compare"]["received"]["returns"]["before"] == 1
    assert run("get_retailer_return_totals", {"compare_to": "2026-10-31"})["ok"] is False


def test_empty_and_odd_replies_do_not_raise():
    for body in ({"data": []}, {"data": None}, [], {"x": 1}):
        fn = lambda r, b=body: httpx.Response(200, json=b)
        for tool, args in (("list_retailer_returns", {"direction": "raised"}), ("get_retailer_return_totals", {}),
                           ("list_retailer_returnable_orders", {}), ("list_retailer_returns", {})):
            assert "ok" in run(tool, args, fn)


def test_detail_has_direction():
    out = run("get_retailer_return", {"return_id": "r4"})["data"]
    assert out["direction"] == "received" and out["awaiting_my_handover"] is True and out["counterparty_name"] == "Sita"


def test_returnable_orders_have_expiry_figures_and_no_internal_ids():
    out = run("list_retailer_returnable_orders", {})
    o = out["data"][0]
    assert o["has_expired_batch"] is True and o["expired_item_count"] == 1 and o["expired_batch_count"] == 1
    assert o["item_count"] == 2 and o["total_quantity"] == 7
    assert out["note"]["page_totals"]["with_expired_batch"] == 1
    assert "warehouse_id" not in json.dumps(out["data"]) and "source_indent_id" not in json.dumps(out["data"])
    one = run("get_retailer_returnable_order", {"order_id": "o1"})["data"]
    assert one["has_return"] is False and one["item_count"] == 2
