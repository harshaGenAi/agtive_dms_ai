"""The tools that read every page of the order list: paging, the cap, failures, and the totals they build."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)


def make_orders(n, **kw):
    rows = []
    for i in range(n):
        rows.append({"order_id": f"id{i:05d}", "order_number": f"SO-{i:05d}", "order_status": "Delivered", "net_amount": 100.0,
                     "total_amount": 90.0, "total_discount": 5.0, "coupon_discount": 1.0, "points_discount": 0.0, "tax_amount": 10.0,
                     "created_at": "2026-11-10T08:00:00+00:00", "updated_at": "2026-11-12T08:00:00+00:00",
                     "expected_delivery_date": "2026-11-20", "payment_terms": "Credit", "dealer_name": "Green Agro",
                     "dealer_id": "d1", "items": [{"product_name": "Urea", "ordered_qty": 2, "amount": 90.0}],
                     "delivery_details": {"delivered_at": "2026-11-15T10:00:00+00:00"}, **kw})
    return rows


class Backend:
    """Serves `orders` page by page, like list-orders, and records every request."""

    def __init__(self, orders, fail_at_skip=None, tracking=None):
        self.orders, self.fail_at_skip, self.tracking, self.requests = orders, fail_at_skip, tracking or {}, []

    def __call__(self, request):
        self.requests.append(request)
        path, q = request.url.path, dict(request.url.params)
        if "/orders/tracking/" in path:
            record = self.tracking.get(path.rsplit("/", 1)[1])
            return httpx.Response(200, json={"data": record}) if record else httpx.Response(404, json={"detail": "none"})
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        if self.fail_at_skip is not None and skip == self.fail_at_skip:
            return httpx.Response(500, json={"detail": "boom"})
        return httpx.Response(200, json={"data": self.orders[skip:skip + limit], "total": len(self.orders)})


def run(tool, args, backend):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args, backend, CTX).content)


def test_a_filter_reads_every_page_and_the_total_is_exact():
    backend = Backend(make_orders(250))
    out = run("list_orders", {"product": "urea", "limit": 5}, backend)
    assert out["note"]["rows_total"] == 250 and len(out["data"]) == 5
    assert out["note"]["scan"] == {"orders_read": 250, "orders_matching": 250, "complete": True}
    assert [int(r.url.params["skip"]) for r in backend.requests] == [0, 100, 200]
    assert all(r.url.params["limit"] == "100" for r in backend.requests)


def test_the_filter_keeps_only_matching_orders_and_pages_them():
    orders = make_orders(30)
    for i, o in enumerate(orders):
        o["payment_terms"] = "Cash" if i % 3 == 0 else "Credit"
        o["items"][0]["product_name"] = "DAP" if i % 5 == 0 else "Urea"
    out = run("list_orders", {"payment_terms": "cash", "product": "dap", "skip": 1, "limit": 3}, Backend(orders))
    want = [o["order_number"] for i, o in enumerate(orders) if i % 3 == 0 and i % 5 == 0]      # 0, 15
    assert out["note"]["rows_total"] == len(want) == 2
    assert [r["order_number"] for r in out["data"]] == want[1:4]


def test_reading_stops_at_the_cap_and_says_the_figures_are_partial():
    out = run("list_orders", {"product": "Urea"}, Backend(make_orders(2500)))
    scan = out["note"]["scan"]
    assert scan["orders_read"] == 2000 and scan["orders_matching"] == 2500 and scan["complete"] is False
    assert "partial" in scan["warning"] and out["note"]["rows_total"] == 2000


def test_a_failed_page_is_handed_back_as_an_error_not_as_a_short_total():
    out = run("list_orders", {"product": "Urea"}, Backend(make_orders(250), fail_at_skip=100))
    assert out["ok"] is False and "500" in out["error"]


def test_delivery_date_filter_uses_the_day_it_was_delivered():
    orders = make_orders(6)
    for i, day in enumerate(["2026-10-30", "2026-11-02", "2026-11-15", "2026-11-30", "2026-12-01", None]):
        orders[i]["delivery_details"] = {"delivered_at": f"{day}T10:00:00+00:00"} if day else {}
        orders[i]["created_at"] = "2026-10-01T08:00:00+00:00"             # all placed in October
    out = run("list_order_history", {"delivered_from": "2026-11-01", "delivered_to": "2026-11-30"}, Backend(orders))
    assert [r["order_number"] for r in out["data"]] == ["SO-00001", "SO-00002", "SO-00003"]
    assert out["note"]["rows_total"] == 3 and out["note"]["scan"]["complete"] is True
    assert [r["delivered_on"] for r in out["data"]] == ["2026-11-02", "2026-11-15", "2026-11-30"]


def test_totals_leave_out_cancelled_orders_and_report_them_apart():
    orders = make_orders(4)
    orders[0].update(order_status="CANCELLED", net_amount=900.0)
    t = run("get_order_totals", {}, Backend(orders))["data"]
    assert t["sales"]["orders"] == 3 and t["sales"]["net_amount"] == 300.0 and t["sales"]["avg_order_value"] == 100.0
    assert (t["sales"]["cancelled_orders"], t["sales"]["cancelled_net_amount"], t["sales"]["cancel_rate_pct"]) == (1, 900.0, 25.0)
    assert t["sales"]["discount"] == 15.0 and t["sales"]["tax"] == 30.0 and t["sales"]["coupon_discount"] == 3.0
    assert t["by_status"] == {"Delivered": 3, "CANCELLED": 1}
    assert t["by_product"]["top_by_quantity"] == [{"product": "Urea", "quantity": 6.0, "amount": 270.0, "orders": 3}]


def test_totals_compare_with_an_earlier_period_and_do_not_report_zero_change_for_no_earlier_orders():
    now, before = make_orders(4), make_orders(2)
    before = [{**o, "created_at": "2026-10-10T08:00:00+00:00"} for o in before]

    def handler(request):
        q = dict(request.url.params)
        rows = before if q.get("date_from") == "2026-10-01" else now
        return httpx.Response(200, json={"data": rows[int(q["skip"]):int(q["skip"]) + 100], "total": len(rows)})

    t = run("get_order_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30",
                                 "compare_from": "2026-10-01", "compare_to": "2026-10-31"}, handler)["data"]["compare"]
    assert t["orders"] == {"now": 4, "before": 2, "change_pct": 100.0}
    assert t["net_amount"]["change_pct"] == 100.0

    empty = lambda request: httpx.Response(200, json={"data": [] if "2026-10-01" in str(request.url) else now, "total": 0 if "2026-10-01" in str(request.url) else 4})
    t = run("get_order_totals", {"compare_from": "2026-10-01", "compare_to": "2026-10-31", "date_from": "2026-11-01"}, empty)["data"]["compare"]
    assert t["orders"]["before"] == 0 and t["orders"]["change_pct"] is None


def test_totals_need_both_comparison_dates():
    out = run("get_order_totals", {"compare_from": "2026-10-01"}, Backend(make_orders(1)))
    assert out["ok"] is False and "compare_from and compare_to" in out["error"]


def test_totals_name_the_dealer_with_the_most_and_the_product_asked_for_wherever_it_ranks():
    orders = make_orders(5)
    for o in orders[:3]:
        o["dealer_name"] = "Sunrise Traders"
    for i, o in enumerate(orders):
        o["items"] = [{"product_name": "Urea", "ordered_qty": 10, "amount": 1.0}] + \
                     ([{"product_name": "Rare Seed", "ordered_qty": 1, "amount": 50.0}] if i == 0 else [])
    t = run("get_order_totals", {"product": "rare"}, Backend(orders))["data"]
    assert t["by_dealer"]["most_orders"] == {"dealer": "Sunrise Traders", "orders": 3} and t["by_dealer"]["dealers"] == 2
    assert t["by_product"]["matching"] == [{"product": "Rare Seed", "quantity": 1.0, "amount": 50.0, "orders": 1}]


def tracking_record(order_id, since, status="In Transit"):
    return {"order_id": order_id, "order_number": order_id, "order_status": status, "is_terminal": False,
            "created_at": "2026-11-01T08:00:00+00:00", "updated_at": since, "closed_at": None,
            "status_history": [{"status": status, "label": "x", "timestamp": since, "note": None}], "dealer_info": {}}


def test_stuck_orders_use_the_exact_days_from_the_history_and_sort_longest_first():
    orders = make_orders(3, order_status="In Transit")
    since = {"id00000": "2026-11-28T12:00:00+00:00", "id00001": "2026-11-10T12:00:00+00:00", "id00002": "2026-11-20T12:00:00+00:00"}
    backend = Backend(orders, tracking={k: tracking_record(k, v) for k, v in since.items()})
    with mock.patch.object(order_metrics, "_now", return_value=order_metrics.datetime(2026, 11, 30, 12, 0, tzinfo=order_metrics.timezone.utc)):
        out = run("list_stuck_orders", {"min_days": 5}, backend)
    assert [(r["order_number"], r["days_in_current_status"]) for r in out["data"]] == [("SO-00001", 20.0), ("SO-00002", 10.0)]
    assert out["note"]["rows_total"] == 2 and out["note"]["histories_checked"] == 3 and out["note"]["complete"] is True


def test_stuck_orders_check_only_the_longest_unchanged_when_there_are_many():
    orders = make_orders(60, order_status="In Transit")
    for i, o in enumerate(orders):
        o["updated_at"] = f"2026-11-{1 + i // 3:02d}T08:00:00+00:00"
    backend = Backend(orders, tracking={o["order_id"]: tracking_record(o["order_id"], o["updated_at"]) for o in orders})
    out = run("list_stuck_orders", {"limit": 100}, backend)
    assert out["note"]["histories_checked"] == 40 and out["note"]["open_orders"] == 60 and out["note"]["complete"] is False
    assert len([r for r in backend.requests if "/tracking/" in r.url.path]) == 40


def test_stuck_orders_survive_an_unreadable_history():
    orders = make_orders(2, order_status="In Transit")
    backend = Backend(orders, tracking={"id00000": tracking_record("id00000", "2026-11-01T12:00:00+00:00")})   # id00001 gives 404
    out = run("list_stuck_orders", {}, backend)
    assert out["ok"] is True and out["note"]["histories_unreadable"] == 1 and [r["order_number"] for r in out["data"]] == ["SO-00000"]
