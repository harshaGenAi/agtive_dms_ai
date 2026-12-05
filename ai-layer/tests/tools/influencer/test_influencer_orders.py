"""Influencer order tools: list, totals, tracking and privacy. Expected values come from the fixture in plain code."""
import json
from datetime import date
from unittest import mock

from tests.fixtures.influencer.orders import FARMERS, INFLUENCER_NAME, ORDERS, SECRETS, make_backend, order
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="", org_type="INFLUENCER", allowed_modules=set())


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def sales(rows):
    return [r for r in rows if r["order_status"] != "CANCELLED"]


def test_list_shows_every_status_by_default_and_asks_for_25_rows():
    out, text, backend = run("list_influencer_placed_orders")
    assert backend.seen[0]["status"] == "all" and backend.seen[0]["limit"] == "25"
    assert out["note"]["rows_total"] == len(ORDERS) == len(out["data"])
    assert [r["order_number"] for r in out["data"]][0] == "ORD-007"          # newest first


def test_list_rows_are_slim_with_worked_out_fields():
    out, _, _ = run("list_influencer_placed_orders")
    row = next(r for r in out["data"] if r["order_number"] == "ORD-002")
    assert row["farmer_name"] == "Ramesh Patil" and row["farmer_code"] == "FRM0001" and row["placed_for"] == "farmer"
    assert row["is_ready_for_pickup"] is True and row["days_waiting_for_pickup"] == 3      # ready since 12-01
    assert row["is_open"] is True and row["retailer_id"] == "RET-1"
    assert row["items"][0]["product_name"] == "DAP" and "image" not in row["items"][0]
    for gone in ("farmer_mobile", "delivery_details", "dispatch_details", "dealer_id", "ordered_by", "partner_id"):
        assert gone not in row


def test_own_purchase_has_no_farmer_and_is_marked_self():
    out, _, _ = run("list_influencer_placed_orders", {"status": "Collected"})
    own = next(r for r in out["data"] if r["order_number"] == "ORD-006")
    assert own["placed_for"] == "self" and own["farmer_name"] is None and own["farmer_id"] is None
    assert INFLUENCER_NAME not in json.dumps(own)


def test_page_totals_count_pickup_and_kinds():
    out, _, _ = run("list_influencer_placed_orders")
    t = out["note"]["page_totals"]
    assert t["orders"] == 7 and t["ready_for_pickup"] == 1 and t["own_purchases"] == 1 and t["placed_for_farmers"] == 6
    assert t["net_amount"] == round(sum(o["net_amount"] for o in ORDERS), 2)


def test_filters_reach_the_backend():
    _, _, backend = run("list_influencer_placed_orders", {"farmer_id": "f-2", "status": "processing", "date_from": "2026-11-01",
                                                          "date_to": "2026-12-04", "skip": 5, "limit": 10})
    assert backend.seen[0] == {"farmer_id": "f-2", "status": "processing", "date_from": "2026-11-01", "date_to": "2026-12-04",
                               "skip": "5", "limit": "10"}


def test_product_filter_reads_every_order_and_total_is_exact():
    many = [order(100 + i, "f-1", "Collected", "2026-11-01", 10.0, items=[("Urea" if i % 3 == 0 else "Seed", 1, 10.0)]) for i in range(130)]
    backend = make_backend(many)
    out, _, _ = run("list_influencer_placed_orders", {"product": "urea"}, backend)
    expect = sum(1 for i in range(130) if i % 3 == 0)
    assert out["note"]["rows_total"] == expect and out["note"]["scan"]["complete"] is True
    assert len(backend.seen) == 2                       # two pages of 100


def test_totals_read_every_page_and_match_plain_sums():
    many = [order(200 + i, "f-1" if i % 2 else "f-2", "Collected", "2026-11-%02d" % (1 + i % 28), 10.0 + i) for i in range(230)]
    out, _, backend = run("get_influencer_placed_order_totals", backend=make_backend(many))
    d = out["data"]
    assert d["sales"]["orders"] == 230 and d["sales"]["net_amount"] == round(sum(10.0 + i for i in range(230)), 2)
    assert out["note"]["scan"]["complete"] is True and len(backend.seen) == 3
    assert backend.seen[0]["status"] == "all"
    assert d["by_farmer"]["farmers"] == 2 and d["placed_for"]["own_purchases"]["orders"] == 0


def test_totals_by_farmer_cancelled_and_own():
    out, text, _ = run("get_influencer_placed_order_totals")
    d = out["data"]
    live = sales(ORDERS)
    assert d["sales"]["orders"] == len(live) and d["sales"]["net_amount"] == round(sum(o["net_amount"] for o in live), 2)
    assert d["sales"]["cancelled_orders"] == 1 and d["sales"]["cancelled_net_amount"] == 999.0
    top = d["by_farmer"]["top_by_spend"]
    ramesh = next(g for g in top if g["farmer"] == "Ramesh Patil")
    mine = [o for o in live if o["farmer_id"] == "f-1"]
    assert ramesh["orders"] == len(mine) and ramesh["net_amount"] == round(sum(o["net_amount"] for o in mine), 2)
    assert ramesh["ready_for_pickup"] == 1 and ramesh["farmer_code"] == "FRM0001"
    assert INFLUENCER_NAME not in text                               # own purchases are not a farmer
    assert d["placed_for"]["own_purchases"]["orders"] == 1 and d["placed_for"]["farmers"]["orders"] == len(live) - 1
    assert d["awaiting_pickup"]["count"] == 1 and d["awaiting_pickup"]["oldest_days_waiting"] == 3


def test_totals_period_product_and_compare():
    out, _, backend = run("get_influencer_placed_order_totals", {
        "date_from": "2026-11-01", "date_to": "2026-11-30", "product": "Urea", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    d = out["data"]
    nov = [o for o in sales(ORDERS) if "2026-11-01" <= o["created_at"][:10] <= "2026-11-30"]
    assert d["sales"]["orders"] == len(nov)
    urea = sum(i["ordered_qty"] for o in nov for i in o["items"] if i["product_name"] == "Urea")
    assert d["by_product"]["matching"][0]["quantity"] == urea
    assert d["compare"]["earlier_spend"] == 80.0 and len(backend.seen) == 2


def test_totals_need_both_compare_dates():
    out, _, _ = run("get_influencer_placed_order_totals", {"compare_from": "2026-10-01"})
    assert out["ok"] is False


def test_tracking_has_progress_and_no_contacts():
    out, text, _ = run("get_influencer_placed_order_tracking", {"order_id": "o-2"})
    d = out["data"]
    assert d["retailer_name"] == "Green Agro" and d["is_ready_for_pickup"] is True
    assert d["approved_on"] == "2026-11-29" and d["days_to_approve"] == 1 and d["ready_for_pickup_on"] == "2026-12-01"
    assert d["days_waiting_for_pickup"] == 3
    assert "11111111-2222" not in text


def test_tracking_of_someone_elses_order_is_a_clean_failure():
    out, _, _ = run("get_influencer_placed_order_tracking", {"order_id": "o-404"})
    assert out["ok"] is False


def test_nothing_sensitive_reaches_any_output():
    for tool, args in (("list_influencer_placed_orders", {}), ("get_influencer_placed_order_totals", {}),
                       ("get_influencer_placed_order_tracking", {"order_id": "o-2"})):
        text = run(tool, args)[1]
        for s in (*SECRETS, "29ABCDE1234F1Z5", "primary_contact", "dealer_otp", "farmer_mobile"):
            assert s not in text, (tool, s)
    assert set(FARMERS) == {"f-1", "f-2", "f-3"}


def test_odd_replies_never_raise():
    import httpx
    for body in ([], None, {"data": None}, {"data": {"x": 1}}, {"data": ["a", 3], "total": 2}, "text"):
        handler = lambda request, b=body: httpx.Response(200, json=b)  # noqa: E731
        for tool, args in (("list_influencer_placed_orders", {}), ("list_influencer_placed_orders", {"product": "x"}),
                           ("get_influencer_placed_order_totals", {}), ("get_influencer_placed_order_tracking", {"order_id": "o"})):
            text = invoke(tool, args, handler, CTX).content
            assert isinstance(json.loads(text), dict)
