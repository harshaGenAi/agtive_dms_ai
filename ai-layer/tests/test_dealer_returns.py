"""Dealer returns (DLR007): raised (to the partner) against received (from sub-dealers), and the totals split."""
import json

import httpx

from tests.test_core import CTX, invoke


def ret(i, requester, status="SUBMITTED", amount=100.0, reason="DAMAGED", day="2026-11-10"):
    return {"return_id": f"r{i}", "return_number": f"RET-{i}", "return_reason": reason, "return_mode": "CREDIT_NOTE",
            "status": status, "requester_type": requester, "dealer_name": f"Who {i}", "order_id": f"o{i % 2}",
            "total_quantity": 2, "total_amount": amount, "created_on": f"{day}T08:00:00+00:00",
            "items": [{"product_name": "Urea", "category_name": "Fertilizer", "quantity": 2, "total_amount": amount}],
            "status_history": [{"status": "SUBMITTED", "changed_on": f"{day}T08:00:00+00:00"}], "attachments": []}


RETURNS = [ret(1, "DEALER", amount=100), ret(2, "DEALER", "APPROVED", 300), ret(3, "SUB_DEALER", amount=50),
           ret(4, "RETAILER", "REJECTED", 70), ret(5, "SUB_DEALER", "SUBMITTED", 30)]


def backend(request):
    q = dict(request.url.params)
    if "/orders/get-order" in request.url.path:
        return httpx.Response(200, json={"data": {"order_number": "SO-1", "order_status": "Delivered"}})
    rows = RETURNS
    if q.get("status"):
        rows = [r for r in rows if r["status"] == q["status"]]
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})


def run(tool, args):
    return json.loads(invoke(tool, args, backend, CTX).content)


def test_each_return_says_raised_or_received_and_whether_it_waits_for_me():
    out = run("list_my_returns", {})
    by = {r["return_number"]: r for r in out["data"]}
    assert by["RET-1"]["direction"] == "raised" and by["RET-3"]["direction"] == "received"
    assert by["RET-1"]["awaiting_my_decision"] is False          # waiting for the partner, not for me
    assert by["RET-3"]["awaiting_my_decision"] is True
    assert by["RET-4"]["awaiting_my_decision"] is False          # already rejected
    assert out["note"]["page_totals"]["by_direction"] == {"raised": 2, "received": 3}
    assert out["note"]["page_totals"]["awaiting_my_decision"] == 2


def test_awaiting_my_decision_lists_only_the_received_ones_still_open():
    out = run("list_my_returns", {"awaiting_my_decision": True})
    assert [r["return_number"] for r in out["data"]] == ["RET-3", "RET-5"]
    assert out["note"]["rows_total"] == 2


def test_direction_filter_gives_an_exact_total():
    out = run("list_my_returns", {"direction": "raised"})
    assert [r["return_number"] for r in out["data"]] == ["RET-1", "RET-2"] and out["note"]["rows_total"] == 2


def test_totals_keep_raised_and_received_apart():
    data = run("get_my_return_totals", {})["data"]
    assert data["raised"]["returns"]["count"] == 2 and data["raised"]["returns"]["value"] == 400.0
    assert data["received"]["returns"]["count"] == 2 and data["received"]["returns"]["value"] == 80.0   # RET-3, RET-5
    assert data["received"]["waiting_for_decision"]["count"] == 2


def test_totals_with_one_compare_date_is_refused():
    assert run("get_my_return_totals", {"compare_to": "2026-10-31"})["ok"] is False
