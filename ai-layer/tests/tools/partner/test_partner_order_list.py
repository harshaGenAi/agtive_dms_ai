"""Partner list_orders: wider fields, worked-out figures, and the requester_type filter."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics
from tools.partner.orders.metrics import PARTNER_ORDER_LIST_FIELDS, add_order_figures

TODAY = date(2026, 11, 30)


def order(**kw):
    base = {"order_id": "o1", "order_number": "SO-1", "order_status": "In Transit", "net_amount": 100.0,
            "created_at": "2026-11-20 08:00:00+00:00", "updated_at": "2026-11-28 08:00:00+00:00",
            "expected_delivery_date": "2026-11-25"}
    return {**base, **kw}


def figures(*rows):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        rows = list(rows)
        return rows, add_order_figures(rows)


def test_open_order_past_its_date_is_overdue_with_days_late():
    (row,), _ = figures(order())
    assert row["is_open"] is True and row["is_overdue"] is True
    assert row["days_late"] == 5 and row["days_open"] == 10 and row["days_since_update"] == 2


def test_order_due_today_or_later_is_not_overdue():
    rows, _ = figures(order(expected_delivery_date="2026-11-30"), order(expected_delivery_date="2026-12-05"))
    assert [r["is_overdue"] for r in rows] == [False, False]
    assert [r["days_late"] for r in rows] == [None, None]


def test_finished_orders_are_never_open_or_overdue():
    rows, _ = figures(*(order(order_status=s) for s in ("Delivered", "Collected", "Order Closed", "CANCELLED")))
    assert all(r["is_open"] is False and r["is_overdue"] is False and r["days_open"] is None for r in rows)


def test_approved_and_sales_order_created_are_open():
    rows, _ = figures(order(order_status="APPROVED"), order(order_status="Sales Order Created"))
    assert all(r["is_open"] for r in rows)


def test_missing_or_bad_dates_give_none_not_an_error():
    (row,), _ = figures(order(expected_delivery_date=None, created_at="not a date", updated_at=None))
    assert row["is_overdue"] is False
    assert row["days_late"] is None and row["days_open"] is None and row["days_since_update"] is None


def test_page_totals_count_this_page_only():
    _, extra = figures(order(net_amount=100.5), order(order_status="Delivered", net_amount=50),
                       order(order_status="In Transit", expected_delivery_date="2026-12-09", net_amount="9.5"))
    totals = extra["page_totals"]
    assert totals["orders"] == 3 and totals["open"] == 2 and totals["overdue"] == 1
    assert totals["net_amount"] == 160.0
    assert totals["by_status"] == {"In Transit": 2, "Delivered": 1}
    assert "this page" in totals["scope"]


def test_derived_fields_are_in_the_kept_fields():
    for name in order_metrics.DERIVED_FIELDS:
        assert name in PARTNER_ORDER_LIST_FIELDS


def test_list_orders_returns_wide_fields_figures_and_sends_requester_type():
    seen = []
    backend_row = order(source_indent_id="IND-7", dealer_id="d1", invoice_id="i1", invoice_number="INV-1",
                        invoice_details={"billing_address": "x" * 300}, farmer_mobile="9999999999",
                        items=[{"product_name": "Urea", "ordered_qty": 10, "dispatched_qty": 8,
                                "delivered_qty": None, "shortage_qty": 2, "unit_price": 5, "amount": 50,
                                "image": "https://img/u.png", "item_id": "x"}])

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": [backend_row], "total": 41})

    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke("list_orders", {"requester_type": "DEALER,FPO", "status": "processing"},
                                handler, CTX).content)

    assert seen[0].url.params["requester_type"] == "DEALER,FPO" and seen[0].url.params["status"] == "processing"
    row = out["data"][0]
    assert row["source_indent_id"] == "IND-7" and row["invoice_number"] == "INV-1" and row["dealer_id"] == "d1"
    assert row["is_overdue"] is True and row["days_late"] == 5
    assert row["items"][0]["dispatched_qty"] == 8 and row["items"][0]["shortage_qty"] == 2
    assert "image" not in row["items"][0] and "invoice_details" not in row and "farmer_mobile" not in row
    assert out["note"]["rows_total"] == 41 and out["note"]["page_totals"]["overdue"] == 1


# --- get_order_summary -------------------------------------------------------------------------

SUMMARY = {"total": 100, "sales_order": 10, "invoice": 5, "dispatch": 8, "in_transit": 7, "delivered": 20,
           "order_closed": 25, "collected": 5, "total_value": 250000.0}


def summary_out(data, approved=7, ready=4, cancelled=None):
    """The summary plus the three extra reads: counts for APPROVED and Ready for Pickup, the CANCELLED orders."""
    cancelled = [{"order_id": "c1", "net_amount": 1000.0}, {"order_id": "c2", "net_amount": 500.0},
                 {"order_id": "c3", "net_amount": 250.0}] if cancelled is None else cancelled
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path.endswith("/order-summary"):
            return httpx.Response(200, json={"data": data})
        status = request.url.params.get("status")
        if status == "CANCELLED":
            return httpx.Response(200, json={"data": cancelled, "total": len(cancelled)})
        return httpx.Response(200, json={"data": [], "total": {"APPROVED": approved, "Ready for Pickup": ready}[status]})

    return json.loads(invoke("get_order_summary", {}, handler, CTX).content), seen


def test_summary_keeps_the_backend_counts_and_adds_worked_out_figures():
    out, _ = summary_out(dict(SUMMARY))
    d = out["data"]
    assert all(d[k] == v for k, v in SUMMARY.items())
    assert d["pending_approval"] == 10 and d["in_fulfilment"] == 20 and d["completed"] == 50
    assert d["approved_ready_or_cancelled"] == 20      # 100 - (10+5+8+7+20+25+5)
    assert d["completion_rate_pct"] == 50.0
    assert d["status_share_pct"]["in_transit"] == 7.0 and d["status_share_pct"]["order_closed"] == 25.0
    assert out["note"]["status_names"]["dispatch"] == "Dispatched"


def test_summary_reads_the_three_missing_statuses_and_works_out_the_rest():
    out, seen = summary_out(dict(SUMMARY), approved=7, ready=4)          # cancelled: 3 orders worth 1,750
    d = out["data"]
    assert (d["approved"], d["ready_for_pickup"], d["cancelled"]) == (7, 4, 3)
    assert d["split_check"] is False                                      # 7 + 4 + 3 = 14, the summary implies 20
    assert d["open_orders"] == 100 - 50 - 3 and d["cancel_rate_pct"] == 3.0
    assert d["cancelled_value"] == 1750.0 and d["sales_value"] == 248250.0
    assert d["avg_sales_order_value"] == round(248250.0 / 97, 2)
    assert out["note"]["scan"]["complete"] is True
    assert sorted(r.url.params.get("status") or "-" for r in seen) == ["-", "APPROVED", "CANCELLED", "Ready for Pickup"]


def test_summary_split_check_is_true_when_the_counts_add_up():
    d = summary_out(dict(SUMMARY), approved=10, ready=6, cancelled=[{"net_amount": 10.0}] * 4)[0]["data"]
    assert d["split_check"] is True and d["cancelled"] == 4


def test_summary_with_no_orders_has_no_division_error():
    d = summary_out({k: 0 for k in SUMMARY}, approved=0, ready=0, cancelled=[])[0]["data"]
    assert d["completion_rate_pct"] is None and d["avg_sales_order_value"] is None
    assert d["approved_ready_or_cancelled"] == 0 and d["open_orders"] == 0 and d["status_share_pct"]["delivered"] is None


def test_summary_buckets_that_exceed_the_total_do_not_go_negative():
    d = summary_out({**SUMMARY, "total": 10}, approved=0, ready=0, cancelled=[])[0]["data"]
    assert d["approved_ready_or_cancelled"] == 0 and d["open_orders"] == 0


def test_summary_tolerates_missing_or_null_counts():
    d = summary_out({"total": 4, "delivered": None, "total_value": None}, approved=1, ready=1, cancelled=[])[0]["data"]
    assert d["completed"] == 0 and d["approved_ready_or_cancelled"] == 4 and d["avg_sales_order_value"] == 0.0


def test_summary_still_answers_when_an_extra_read_fails():
    def handler(request):
        if request.url.path.endswith("/order-summary"):
            return httpx.Response(200, json={"data": dict(SUMMARY)})
        return httpx.Response(500, json={"detail": "boom"})

    out = json.loads(invoke("get_order_summary", {}, handler, CTX).content)
    assert out["ok"] is True and out["data"]["total"] == 100 and "approved" not in out["data"]
    assert "could not be read" in out["note"]["split"]


# --- get_order ---------------------------------------------------------------------------------

def full_order(**kw):
    base = order(
        order_status="Delivered", expected_delivery_date="2026-11-25", created_at="2026-11-20 08:00:00+00:00",
        total_amount=1000.0, total_discount=50.0, net_amount=1060.0, isShortDispatched=True,
        dealer_name="Green Agro", farmer_mobile="9999999999", ordered_by="u-1", progress=["Sales Order Created"],
        invoice_details={"invoice_date": "2026-11-21", "due_date": "2026-12-21", "billing_address": "x" * 200,
                         "consent": {"otp": "1"}},
        dispatch_details={"lr_number": "LR1", "driver_number": "9888888888", "vehicle_number": "KA01"},
        delivery_details={"delivered_at": "2026-11-27T10:00:00+00:00", "delivery_status": "Delivered",
                          "mobile_number": "9777777777", "received_by": "Ravi"},
        dealer_info={"name": "Green Agro", "mobile": "9666666666", "dealer_otp": "4321", "user_id": "u9",
                     "credit_limits_data": {"limit": 1}, "credit_period": 30},
        dispatch_warehouse_info={"warehouse_id": "W1", "name": "Main", "location_id": "L1"},
        items=[{"product_name": "Urea", "ordered_qty": 10, "dispatched_qty": 8, "delivered_qty": 7,
                "shortage_qty": 1, "unit_price": 50, "amount": 400, "image": "https://img/u.png", "item_id": "i1"},
               {"product_name": "DAP", "ordered_qty": 5, "dispatched_qty": 5, "delivered_qty": 5,
                "shortage_qty": None, "unit_price": 100, "amount": 500}],
    )
    return {**base, **kw}


def get_order_out(record):
    handler = lambda request: httpx.Response(200, json={"data": record})
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke("get_order", {"order_id": "o1"}, handler, CTX).content)


def test_get_order_keeps_the_useful_fields_and_cuts_the_rest():
    d = get_order_out(full_order())["data"]
    assert d["order_number"] == "SO-1" and d["invoice_details"] == {"invoice_date": "2026-11-21", "due_date": "2026-12-21"}
    assert d["dispatch_details"] == {"lr_number": "LR1", "vehicle_number": "KA01"}
    assert d["delivery_details"]["received_by"] == "Ravi" and "mobile_number" not in d["delivery_details"]
    assert d["dispatch_warehouse_info"] == {"warehouse_id": "W1", "name": "Main"}
    assert d["items"][0] == {"product_name": "Urea", "ordered_qty": 10, "dispatched_qty": 8, "delivered_qty": 7,
                             "shortage_qty": 1, "unit_price": 50, "amount": 400}
    for gone in ("farmer_mobile", "ordered_by", "progress"):
        assert gone not in d


def test_get_order_never_shows_the_delivery_pin_and_masks_the_dealer_contact():
    info = get_order_out(full_order())["data"]["dealer_info"]
    assert "dealer_otp" not in info and "user_id" not in info and "credit_limits_data" not in info
    assert info["mobile"].endswith("6666") and "9666" not in info["mobile"] and info["credit_period"] == 30


def test_get_order_quantity_totals_and_percentages():
    d = get_order_out(full_order())["data"]
    assert (d["qty_ordered"], d["qty_dispatched"], d["qty_delivered"], d["qty_shortage"]) == (15, 13, 12, 1)
    assert d["dispatched_pct"] == 86.7 and d["delivered_pct"] == 80.0 and d["has_shortage"] is True
    assert d["discount_pct"] == 5.0


def test_get_order_delivered_late_is_worked_out_from_the_delivery_date():
    d = get_order_out(full_order())["data"]       # expected 25 Nov, delivered 27 Nov, placed 20 Nov
    assert d["delivered_on_time"] is False and d["delivery_delay_days"] == 2 and d["days_to_deliver"] == 7
    assert d["is_open"] is False and d["is_overdue"] is False


def test_get_order_delivered_early_is_on_time_with_zero_delay():
    delivery = {"delivered_at": "2026-11-24T10:00:00+00:00"}
    d = get_order_out(full_order(delivery_details=delivery))["data"]
    assert d["delivered_on_time"] is True and d["delivery_delay_days"] == 0


def test_get_order_open_order_has_no_delivery_figures_but_has_overdue_flags():
    d = get_order_out(full_order(order_status="In Transit", isShortDispatched=False, delivery_details={},
                                 items=[{"product_name": "Urea", "ordered_qty": 4}]))["data"]
    assert d["delivered_on_time"] is None and d["delivery_delay_days"] is None and d["days_to_deliver"] is None
    assert d["is_open"] is True and d["is_overdue"] is True and d["days_late"] == 5
    assert d["qty_delivered"] == 0 and d["has_shortage"] is False


def test_get_order_with_no_lines_or_amounts_does_not_fail():
    d = get_order_out({"order_id": "o1", "order_status": "Sales Order Created"})["data"]
    assert d["qty_ordered"] == 0 and d["dispatched_pct"] is None and d["discount_pct"] is None
    assert d["has_shortage"] is False and d["is_open"] is True


# --- list_order_audit_logs ---------------------------------------------------------------------

def audit_row(**kw):
    base = {"log_id": "l1", "entity_id": "11111111-2222-3333-4444-555555555555", "action": "APPROVE",
            "action_label": "Approved", "description": "Approved order SO-2026-00012", "performed_by": "Asha",
            "performed_by_role": "Partner Admin", "created_at": "2026-11-29 09:30:00+00:00"}
    return {**base, **kw}


def audit_out(rows, total=None, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": rows, "total": len(rows) if total is None else total})

    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke("list_order_audit_logs", args or {}, handler, CTX).content)
    return out, seen


def test_audit_entry_gets_order_number_and_date():
    out, _ = audit_out([audit_row()])
    row = out["data"][0]
    assert row["order_number"] == "SO-2026-00012" and row["created_on"] == "2026-11-29" and row["days_ago"] == 1
    assert row["performed_by"] == "Asha" and row["action_label"] == "Approved"   # backend fields are kept


def test_audit_order_number_comes_from_each_kind_of_description():
    cases = {"Marked order SO-9 as In Transit": "SO-9", "Delivered order SO-9.": "SO-9",
             "Re-ordered items from order 11111111-2222-3333-4444-555555555555": None,
             "Something else": None, None: None}
    for text, expected in cases.items():
        row = audit_out([audit_row(description=text)])[0]["data"][0]
        assert row["order_number"] == expected, text


def test_audit_day_uses_the_india_date_not_utc():
    # 20:00 UTC on 29 Nov is 01:30 on 30 Nov in India
    row = audit_out([audit_row(created_at="2026-11-29 20:00:00+00:00")])[0]["data"][0]
    assert row["created_on"] == "2026-11-30" and row["days_ago"] == 0


def test_audit_page_totals_count_actions_people_and_orders():
    rows = [audit_row(), audit_row(entity_id="e2", description="Approved order SO-2"),
            audit_row(entity_id="e2", action_label="Dispatched", performed_by="Ravi", performed_by_role="Warehouse Manager",
                      created_at="2026-11-27 09:00:00+00:00")]
    out, _ = audit_out(rows, total=57)
    totals = out["note"]["page_totals"]
    assert out["note"]["rows_total"] == 57 and totals["entries"] == 3 and totals["orders_touched"] == 2
    assert totals["by_action"] == {"Approved": 2, "Dispatched": 1}
    assert totals["by_person"] == {"Asha": 2, "Ravi": 1} and totals["by_role"]["Warehouse Manager"] == 1
    assert totals["newest_on"] == "2026-11-29" and totals["oldest_on"] == "2026-11-27"
    assert "this page" in totals["scope"]


def test_audit_page_totals_keep_only_the_top_people():
    rows = [audit_row(performed_by=f"P{i:02d}") for i in range(15)]
    totals = audit_out(rows)[0]["note"]["page_totals"]
    assert len(totals["by_person"]) == 10


def test_audit_with_no_entries_and_filters_still_sent():
    out, seen = audit_out([], args={"action": "DISPATCH", "date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert out["data"] == [] and seen[0].url.params["action"] == "DISPATCH"
    assert seen[0].url.params["date_to"] == "2026-11-30"


# --- get_order_tracking ------------------------------------------------------------------------

from datetime import datetime, timezone  # noqa: E402

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
UID = "5a3c9d1e-1111-2222-3333-444455556666"


def entry(status, ts, note=None):
    return {"status": status, "label": order_metrics.STATUS_LABELS.get(status, status), "done": True,
            "current": False, "timestamp": ts, "note": note}


def tracking(**kw):
    base = {"order_id": "o1", "order_number": "SO-1", "order_status": "In Transit", "is_terminal": False,
            "created_at": "2026-11-20T08:00:00+00:00", "updated_at": "2026-11-27T12:00:00+00:00", "closed_at": None,
            "current_step": None, "poll_interval_seconds": 15,
            "steps": [{"status": "Dispatched", "label": "Packed", "done": True, "current": False}],
            "dealer_info": {"name": "Green Agro", "dealer_code": "DC1", "mobile": "9666666666", "dealer_otp": "4321",
                            "user_id": "u9", "credit_limits_data": {"limit": 1}, "territory": "North"},
            "status_history": [entry("Sales Order Created", "2026-11-20T08:00:00+00:00"),
                               entry("APPROVED", "2026-11-22T08:00:00+00:00", f"Approved by {UID}"),
                               entry("In Transit", "2026-11-27T12:00:00+00:00", "Marked in transit")]}
    return {**base, **kw}


def tracking_out(record):
    handler = lambda request: httpx.Response(200, json={"data": record})
    with mock.patch.object(order_metrics, "_now", return_value=NOW):
        return json.loads(invoke("get_order_tracking", {"order_id": "o1"}, handler, CTX).content)["data"]


def test_tracking_drops_the_unreliable_steps_and_keeps_the_history():
    d = tracking_out(tracking())
    for gone in ("steps", "current_step", "poll_interval_seconds"):
        assert gone not in d
    assert [h["status"] for h in d["status_history"]] == ["Sales Order Created", "APPROVED", "In Transit"]
    assert set(d["status_history"][0]) == {"timestamp", "status", "label", "note", "days_in_status"}
    assert "dealer_otp" not in d["dealer_info"] and "credit_limits_data" not in d["dealer_info"]
    assert d["dealer_info"]["mobile"].endswith("6666") and "9666" not in d["dealer_info"]["mobile"]


def test_tracking_time_in_each_status_and_in_the_current_one():
    d = tracking_out(tracking())
    assert [h["days_in_status"] for h in d["status_history"]] == [2.0, 5.2, 3.0]   # 22 Nov 08:00 -> 27 Nov 12:00 is 5 days 4 hours; the last runs to now
    assert d["days_in_current_status"] == 3.0 and d["current_status_since"].startswith("2026-11-27T12:00")
    assert d["current_label"] == "Out for Delivery" and d["days_since_placed"] == 10.2
    assert d["steps_completed"] == ["Request Submitted", "Approved", "Out for Delivery"] and d["status_changes"] == 3
    assert d["is_cancelled"] is False and d["cancel_reason"] is None and d["days_to_finish"] is None


def test_tracking_hides_user_ids_in_notes():
    notes = [h["note"] for h in tracking_out(tracking())["status_history"]]
    assert notes[1] == "Approved by a user" and UID not in json.dumps(notes)


def test_tracking_a_cancelled_order_gives_its_reason_and_no_open_timer():
    hist = [entry("Sales Order Created", "2026-11-20T08:00:00+00:00"),
            entry("CANCELLED", "2026-11-21T08:00:00+00:00", f"Cancelled by {UID} — Ordered by mistake")]
    d = tracking_out(tracking(order_status="CANCELLED", is_terminal=True, status_history=hist))
    assert d["is_cancelled"] is True and d["cancel_reason"] == "Ordered by mistake"
    assert d["days_in_current_status"] is None and d["status_history"][-1]["days_in_status"] is None
    assert d["days_to_finish"] == 1.0 and d["current_label"] == "Cancelled"


def test_tracking_an_automatic_cancel_reason():
    hist = [entry("CANCELLED", "2026-11-21T08:00:00+00:00", "Auto-cancelled because expected delivery date expired")]
    d = tracking_out(tracking(order_status="CANCELLED", is_terminal=True, status_history=hist))
    assert d["cancel_reason"] == "Auto-cancelled because expected delivery date expired"


def test_tracking_a_closed_order_uses_closed_at_for_days_to_finish():
    hist = [entry("Sales Order Created", "2026-11-20T08:00:00+00:00"), entry("Order Closed", "2026-11-28T08:00:00+00:00")]
    d = tracking_out(tracking(order_status="Order Closed", is_terminal=True, status_history=hist,
                              closed_at="2026-11-28T08:00:00+00:00"))
    assert d["days_to_finish"] == 8.0 and d["days_in_current_status"] is None


def test_tracking_an_order_with_no_history_still_answers():
    d = tracking_out(tracking(status_history=[]))
    assert d["status_changes"] == 0 and d["steps_completed"] == [] and d["days_in_current_status"] == 10.2
    assert d["current_status_since"].startswith("2026-11-20T08:00")


def test_tracking_tolerates_bad_timestamps():
    hist = [entry("APPROVED", "not a time"), entry("Invoice", None)]
    d = tracking_out(tracking(order_status="Invoice", status_history=hist))
    assert [h["days_in_status"] for h in d["status_history"]] == [None, None]


# --- list_order_history ------------------------------------------------------------------------

def done(**kw):
    base = order(order_status="Delivered", expected_delivery_date="2026-11-25", created_at="2026-11-20 08:00:00+00:00",
                 net_amount=500.0, isShortDispatched=False, farmer_mobile="9999999999", invoice_details={"x": "y" * 80},
                 delivery_details={"delivered_at": "2026-11-24T10:00:00+00:00", "delivery_status": "Delivered",
                                   "delivery_performance": "On Time", "mobile_number": "9777777777"},
                 items=[{"product_name": "Urea", "ordered_qty": 10, "delivered_qty": 10, "shortage_qty": None,
                         "unit_price": 5, "amount": 50, "image": "https://img/u.png"}])
    return {**base, **kw}


def history_out(rows, total=None, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": rows, "total": len(rows) if total is None else total})

    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke("list_order_history", args or {}, handler, CTX).content)
    return out, seen


def test_history_rows_are_slimmed_and_get_delivery_figures():
    out, _ = history_out([done()])
    row = out["data"][0]
    assert row["delivered_on"] == "2026-11-24" and row["delivered_on_time"] is True
    assert row["delivery_delay_days"] == 0 and row["days_to_deliver"] == 4
    assert (row["qty_ordered"], row["qty_delivered"], row["qty_shortage"], row["delivered_pct"]) == (10, 10, 0, 100.0)
    assert row["has_shortage"] is False
    assert row["delivery_details"] == {"delivery_status": "Delivered", "delivery_performance": "On Time"}
    for gone in ("farmer_mobile", "invoice_details", "is_open", "is_overdue", "days_late", "days_open"):
        assert gone not in row
    assert "image" not in row["items"][0]


def test_history_late_and_short_orders():
    late = done(delivery_details={"delivered_at": "2026-11-28T10:00:00+00:00"}, isShortDispatched=True,
                items=[{"product_name": "Urea", "ordered_qty": 10, "delivered_qty": 7, "shortage_qty": 3}])
    row = history_out([late])[0]["data"][0]
    assert row["delivered_on_time"] is False and row["delivery_delay_days"] == 3 and row["days_to_deliver"] == 8
    assert row["delivered_pct"] == 70.0 and row["qty_shortage"] == 3 and row["has_shortage"] is True


def test_history_page_totals():
    rows = [done(), done(order_id="o2", net_amount=300.0),
            done(order_id="o3", order_status="Order Closed", net_amount=200.0,
                 delivery_details={"delivered_at": "2026-11-29T10:00:00+00:00"}),
            done(order_id="o4", order_status="Collected", delivery_details={}, expected_delivery_date=None)]
    out, _ = history_out(rows, total=40)
    t = out["note"]["page_totals"]
    assert out["note"]["rows_total"] == 40 and t["orders"] == 4 and t["net_amount"] == 1500.0
    assert t["by_status"] == {"Delivered": 2, "Order Closed": 1, "Collected": 1}
    assert (t["delivered_on_time"], t["delivered_late"], t["on_time_pct"]) == (2, 1, 66.7)
    assert t["avg_days_to_deliver"] == 5.7 and t["orders_with_shortage"] == 0     # (4 + 4 + 9) / 3
    assert "placed" in t["date_basis"] and "this page" in t["scope"]


def test_history_without_a_delivery_date_gives_no_timing_but_still_answers():
    row = history_out([done(delivery_details={}, expected_delivery_date=None)])[0]["data"][0]
    assert row["delivered_on"] is None and row["delivered_on_time"] is None and row["days_to_deliver"] is None
    assert row["qty_ordered"] == 10


def test_history_sends_its_filters_and_handles_an_empty_page():
    out, seen = history_out([], args={"dealer_id": "d1", "date_from": "2026-11-01", "date_to": "2026-11-30", "limit": 5})
    assert out["data"] == [] and seen[0].url.path.endswith("/orders/order-history")
    assert seen[0].url.params["dealer_id"] == "d1" and seen[0].url.params["limit"] == "5"


# --- get_order_analytics -----------------------------------------------------------------------

def analytics_payload(**kw):
    base = {
        "summary": {"total_orders": 60, "total_orders_change_pct": 20.0, "pending_orders": 10,
                    "pending_orders_change_pct": 0.0, "completed_orders": 45, "completed_orders_change_pct": 5.0,
                    "cancelled_orders": 5, "cancelled_orders_change_pct": -10.0, "order_conversion_rate": 75.0,
                    "order_conversion_rate_change": 2.5, "purchase_returns_count": 3,
                    "purchase_returns_count_change_pct": 0.0, "purchase_returns_value": 900.0,
                    "purchase_returns_value_change_pct": 0.0},
        "order_trend": [{"week": "W1", "week_start": "2026-11-02", "order_count": 5},
                        {"week": "W2", "week_start": "2026-11-09", "order_count": 0},
                        {"week": "W3", "week_start": "2026-11-16", "order_count": 12},
                        {"week": "W4", "week_start": "2026-11-23", "order_count": 3}],
        "order_status": {"completed": {"count": 45, "pct": 75.0}, "pending": {"count": 10, "pct": 16.7},
                         "cancelled": {"count": 5, "pct": 8.3}},
        "indent_vs_order_conversion": [{"week": "W1", "week_start": "2026-11-02", "indent_value": 1000.0, "order_value": 800.0},
                                      {"week": "W2", "week_start": "2026-11-09", "indent_value": 0.0, "order_value": 200.0}],
        "top_ordered_products": [{"sku_id": "s1", "product_name": "Urea", "quantity": 300.0, "amount": 90000.0},
                                 {"sku_id": "s2", "product_name": "DAP", "quantity": 100.0, "amount": 110000.0}],
        "purchase_returns": [{"sku_id": "s3", "product_name": "Zinc", "quantity": 4.0, "amount": 400.0}],
    }
    return {**base, **kw}


def analytics_out(payload, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": payload})

    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        out = json.loads(invoke("get_order_analytics", args or {}, handler, CTX).content)
    return out, seen


def test_analytics_without_dates_reports_the_last_30_days():
    d = analytics_out(analytics_payload())[0]["data"]
    p = d["period"]
    assert (p["date_from"], p["date_to"], p["days"]) == ("2026-11-01", "2026-11-30", 30)
    assert "no dates" in p["basis"]
    assert p["compared_with"] == {"date_from": "2026-10-02", "date_to": "2026-10-31"}


def test_analytics_with_dates_reports_those_dates_and_the_period_before():
    d = analytics_out(analytics_payload(), {"date_from": "2026-10-01", "date_to": "2026-10-31"})[0]["data"]
    p = d["period"]
    assert (p["date_from"], p["date_to"], p["days"], p["basis"]) == ("2026-10-01", "2026-10-31", 31, "as asked")
    assert p["compared_with"] == {"date_from": "2026-08-31", "date_to": "2026-09-30"}


def test_analytics_keeps_the_backend_summary_and_adds_the_daily_average():
    s = analytics_out(analytics_payload())[0]["data"]["summary"]
    assert s["total_orders"] == 60 and s["order_conversion_rate"] == 75.0 and s["purchase_returns_value"] == 900.0
    assert s["avg_orders_per_day"] == 2.0                                   # 60 orders over 30 days


def test_analytics_trend_summary_and_week_labels_dropped():
    d = analytics_out(analytics_payload())[0]["data"]
    assert d["order_trend"][0] == {"week_start": "2026-11-02", "order_count": 5}
    t = d["order_trend_summary"]
    assert (t["weeks"], t["total_orders"], t["avg_per_week"], t["weeks_with_no_orders"]) == (4, 20, 5.0, 1)
    assert t["busiest_week"] == {"week_start": "2026-11-16", "order_count": 12}
    assert t["quietest_week"] == {"week_start": "2026-11-09", "order_count": 0}


def test_analytics_indent_against_order_value_per_week_and_in_total():
    d = analytics_out(analytics_payload())[0]["data"]
    weeks = d["indent_vs_order_conversion"]
    assert weeks[0]["order_to_indent_pct"] == 80.0 and weeks[1]["order_to_indent_pct"] is None   # no indent value
    assert d["indent_vs_order_totals"] == {"indent_value": 1000.0, "order_value": 1000.0, "order_to_indent_pct": 100.0}


def test_analytics_products_get_rank_price_and_share_and_lose_the_internal_id():
    d = analytics_out(analytics_payload())[0]["data"]
    urea, dap = d["top_ordered_products"]
    assert (urea["rank"], urea["avg_price"], urea["qty_share_pct"], urea["amount_share_pct"]) == (1, 300.0, 75.0, 45.0)
    assert (dap["rank"], dap["avg_price"], dap["qty_share_pct"]) == (2, 1100.0, 25.0)
    assert "sku_id" not in urea and d["top_ordered_products_totals"] == {"products": 2, "quantity": 400.0, "amount": 200000.0}
    assert d["purchase_returns"][0]["product_name"] == "Zinc" and d["purchase_returns_totals"]["quantity"] == 4.0


def test_analytics_says_what_its_figures_mean():
    out = analytics_out(analytics_payload())[0]
    defs = out["note"]["definitions"]
    assert "NOT indents" in defs["order_conversion_rate"] and "0.0" in defs["change_pct"]
    assert out["data"]["order_status"]["cancelled"] == {"count": 5, "pct": 8.3}


def test_analytics_with_empty_sections_still_answers():
    empty = {"summary": {"total_orders": 0}, "order_trend": [], "order_status": {}, "indent_vs_order_conversion": [],
             "top_ordered_products": [], "purchase_returns": []}
    d = analytics_out(empty)[0]["data"]
    assert d["summary"]["avg_orders_per_day"] == 0.0 and "order_trend_summary" not in d
    assert d["top_ordered_products_totals"] == {"products": 0, "quantity": 0, "amount": 0}


def test_analytics_sends_the_new_filters():
    _, seen = analytics_out(analytics_payload(), {"category_id": "c1", "territory": "North", "zone_name": "South",
                                                   "top_products_limit": 10, "dealer_id": "d1"})
    q = seen[0].url.params
    assert (q["category_id"], q["territory"], q["zone_name"], q["top_products_limit"], q["dealer_id"]) == \
           ("c1", "North", "South", "10", "d1")


# --- find_customers_for_order and find_customer_by_contact -------------------------------------

def picker_row(**kw):
    base = {"id": "d1", "name": "Green Agro", "customer_type": "DEALER", "code": "DC1", "mobile": "9666666666",
            "email": "g@x.com", "address": {"street_address": "12 Mill Rd", "city": "Pune", "state": "MH",
                                            "pincode": "411001"}, "order_via": "INDENT"}
    return {**base, **kw}


def customers_out(data, args=None, name="find_customers_for_order"):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": data})

    out = json.loads(invoke(name, args if args is not None else {"search": "gre"}, handler, CTX).content)
    return out, seen


def test_customer_search_keeps_the_picker_fields_and_adds_two_flags():
    out, seen = customers_out([picker_row()])
    row = out["data"][0]
    assert row["name"] == "Green Agro" and row["code"] == "DC1" and row["order_via"] == "INDENT"
    assert row["can_order"] is True and row["in_dealer_network"] is True
    assert row["address"] == {"city": "Pune", "state": "MH"}
    assert "email" not in row and row["mobile"].endswith("6666") and "9666" not in row["mobile"]
    assert seen[0].url.path.endswith("/orders/manual-order-customers") and seen[0].url.params["search"] == "gre"


def test_customer_search_farmers_are_not_in_the_dealer_network():
    farmer = picker_row(id="u7", name="Ravi", customer_type="FARMER", code="FRM1", order_via="DIRECT")
    row = customers_out([farmer])[0]["data"][0]
    assert row["in_dealer_network"] is False and row["can_order"] is True


def test_customer_search_counts_the_page():
    rows = [picker_row(), picker_row(id="d2", customer_type="RETAILER"),
            picker_row(id="u7", customer_type="FARMER", order_via="DIRECT"), picker_row(id="u8", order_via=None)]
    out, _ = customers_out(rows)
    t = out["note"]["page_totals"]
    assert t["customers"] == 4 and t["orderable"] == 3 and t["in_dealer_network"] == 3
    assert t["by_type"] == {"DEALER": 2, "RETAILER": 1, "FARMER": 1} and "this page" in t["scope"]


def test_customer_search_needs_a_search_text_of_two_characters():
    for args in ({}, {"search": ""}, {"search": "a"}):
        out, seen = customers_out([picker_row()], args)
        assert not seen, args                      # refused before any request is sent
        assert "search" in json.dumps(out) or "validation" in json.dumps(out).lower() or out.get("ok") is False


def test_customer_lookup_finds_an_account_and_sends_the_contact():
    out, seen = customers_out(picker_row(), {"mobile": "98765 43210", "email": "a@b.com"}, "find_customer_by_contact")
    row = out["data"]
    assert row["name"] == "Green Agro" and row["can_order"] is True and row["in_dealer_network"] is True
    assert seen[0].url.path.endswith("/orders/manual-order-customers/lookup")
    assert seen[0].url.params["mobile"] == "98765 43210" and seen[0].url.params["email"] == "a@b.com"


def test_customer_lookup_hides_the_name_of_an_account_the_partner_cannot_order_for():
    taken = {"id": None, "name": "Someone Else", "customer_type": "FARMER", "order_via": None}
    row = customers_out(taken, {"mobile": "9876543210"}, "find_customer_by_contact")[0]["data"]
    assert row["can_order"] is False and row["customer_type"] == "FARMER" and "name" not in row


def test_customer_lookup_with_no_account_returns_null():
    out, _ = customers_out(None, {"mobile": "9876543210"}, "find_customer_by_contact")
    assert out["ok"] is True and out["data"] is None


def test_audit_who_can_be_an_object_and_only_the_name_is_kept():
    """The deployed backend returns performed_by as {name, email, avatar_url}; the email and the link must not reach the
    model, not even through the per-person counts."""
    who = {"name": "Asha Rao", "email": "asha.rao@example.com", "avatar_url": "https://img.example.com/asha.png"}
    out, _ = audit_out([audit_row(performed_by=who), audit_row(performed_by=who), audit_row(performed_by={"name": None, "email": "x@y.com"})])
    assert [r["performed_by"] for r in out["data"]] == ["Asha Rao", "Asha Rao", "-"]
    assert out["note"]["page_totals"]["by_person"] == {"Asha Rao": 2}
    assert "example.com" not in json.dumps(out) and "x@y.com" not in json.dumps(out) and "avatar" not in json.dumps(out)
