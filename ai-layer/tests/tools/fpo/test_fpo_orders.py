"""The FPO order, invoice and indent tools (FPO-O): what each keeps, drops and adds. The FPO is always the buyer; the supplier is looked up.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json
from datetime import date
from unittest import mock

import httpx
import pytest

from tests.fixtures.fpo import orders as F
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

FPO = UserContext(token="t", user_id="fpo-user-1", org_id="", org_type="FPO", role="Fpo", allowed_modules=set())
TODAY = F.TODAY
SENTINELS = (F.FPO_PHONE, F.FPO_EMAIL, F.FPO_GST, "9000000001", "9000000002", "9222222222", "4321", "9876543210", "dealer_otp",
             "Plot 9 Farm Road", "Sita Devi", "29BBBBB1111B1Z5", "driver_mobile")
ALL_TOOLS = ("get_my_fpo_order_summary", "list_my_fpo_orders", "list_my_fpo_order_history", "get_my_fpo_order", "get_my_fpo_order_tracking",
             "get_my_fpo_order_totals", "get_my_fpo_invoice_summary", "list_my_fpo_invoices", "get_my_fpo_invoice", "get_my_fpo_invoice_totals",
             "get_my_fpo_indent_summary", "list_my_fpo_indents", "get_my_fpo_indent", "get_my_fpo_indent_totals", "get_my_fpo_indent_fulfilment",
             "list_my_fpo_indent_audit_logs")
OPEN_ORDER = ("Sales Order Created", "APPROVED", "Invoice", "Dispatched", "In Transit")
SAMPLE_ARGS = {"get_my_fpo_order": {"order_id": "order-SO-F-2"}, "get_my_fpo_order_tracking": {"order_id": "order-SO-F-2"},
               "get_my_fpo_invoice": {"invoice_id": "inv-INV-F-2"}, "get_my_fpo_indent": {"indent_id": "IND-2026-105"}}


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args or {}, handler, FPO).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def numbers(out):
    return sorted(r["order_number"] for r in out["data"])


def ids(out):
    return sorted(r["indent_id"] for r in out["data"])


def day(text):
    return date.fromisoformat(text[:10])


# ---- orders ---------------------------------------------------------------------------------------

def test_order_summary_counts_and_the_statuses_the_backend_leaves_out():
    d = run("get_my_fpo_order_summary")["data"]
    rows = F.ORDERS
    n = lambda s: sum(r["order_status"] == s for r in rows)
    assert d["total"] == 6 and d["sales_order"] == n("Sales Order Created") == 1 and d["in_transit"] == 1
    assert d["pending_approval"] == 1 and d["in_fulfilment"] == 1 and d["completed"] == n("Delivered") + n("Order Closed") == 3
    assert d["cancelled"] == n("CANCELLED") == 1 and d["approved"] == 0
    assert d["open_orders"] == sum(r["order_status"] in OPEN_ORDER for r in rows) == 2
    assert d["cancelled_value"] == next(r["net_amount"] for r in rows if r["order_status"] == "CANCELLED")
    assert d["sales_value"] == round(sum(r["net_amount"] for r in rows if r["order_status"] != "CANCELLED"), 2)
    assert d["split_check"] is True


def test_order_list_asks_for_25_names_the_supplier_and_drops_the_fpo_itself():
    out, seen = recorded("list_my_fpo_orders")
    first = next(r for r in seen if r.url.path.endswith("/orders/list-orders"))
    assert dict(first.url.params)["limit"] == "25"
    assert out["note"]["rows_total"] == 6
    row = {r["order_number"]: r for r in out["data"]}
    r = row["SO-F-3"]
    for gone in ("dealer_name", "dealer_code", "farmer_name", "farmer_mobile", "fpo_name", "fpo_contact_person", "contact_person_mobile",
                 "dealer_id", "partner_id", "ordered_by", "territory", "payment_terms", "order_type", "delivery_details", "dispatch_details",
                 "invoice_details", "requester_type", "parent_type", "progress"):
        assert gone not in r
    assert (r["supplier_name"], r["supplier_code"], r["supplier_type"]) == ("Mahesh Agro", "DLR001", "Dealer")
    assert row["SO-F-1"]["supplier_name"] == "Geetha Agro Partner" and row["SO-F-1"]["supplier_type"] == "Partner"
    assert r["direction"] == "bought" and r["is_received"] is True and r["goods_on_the_way"] is False
    assert row["SO-F-2"]["goods_on_the_way"] is True and row["SO-F-2"]["status_label"] == "On the way to me"
    assert row["SO-F-4"]["is_waiting_for_supplier"] is True
    # an open order past its expected date: SO-F-2 was due 2026-12-01
    assert row["SO-F-2"]["is_overdue"] is True and row["SO-F-2"]["days_late"] == (TODAY - date(2026, 12, 1)).days == 3
    assert row["SO-F-4"]["is_overdue"] is False
    tot = out["note"]["page_totals"]
    assert tot["orders"] == 6 and tot["on_the_way"] == 1 and tot["waiting_for_supplier"] == 1 and tot["received"] == 3
    assert tot["by_supplier"] == {"Geetha Agro Partner": 4, "Mahesh Agro": 2}


def test_order_list_filters_that_need_the_whole_list():
    assert numbers(run("list_my_fpo_orders", {"supplier": "mahesh"})) == ["SO-F-3", "SO-F-6"]
    assert numbers(run("list_my_fpo_orders", {"on_the_way_only": True})) == ["SO-F-2"]
    assert numbers(run("list_my_fpo_orders", {"overdue_only": True})) == ["SO-F-2"]
    assert numbers(run("list_my_fpo_orders", {"product": "zinc"})) == ["SO-F-5"]
    out = run("list_my_fpo_orders", {"supplier": "geetha", "limit": 2})
    assert out["note"]["rows_total"] == 4 and out["note"]["rows_shown"] == 2 and out["note"]["scan"]["complete"] is True


def test_order_list_status_and_dates_go_to_the_backend():
    out, seen = recorded("list_my_fpo_orders", {"status": "processing", "date_from": "2026-11-01", "date_to": "2026-11-30"})
    q = dict(seen[0].url.params)
    assert q["status"] == "processing" and q["date_from"] == "2026-11-01" and q["date_to"] == "2026-11-30"
    want = sorted(r["order_number"] for r in F.ORDERS if r["order_status"] not in ("Delivered", "Order Closed", "CANCELLED")
                  and "2026-11-01" <= r["created_at"][:10] <= "2026-11-30")
    assert numbers(out) == want == ["SO-F-2"]


def test_order_history_is_the_completed_orders_with_delivery_figures():
    out = run("list_my_fpo_order_history")
    assert numbers(out) == ["SO-F-1", "SO-F-3", "SO-F-6"]
    row = {r["order_number"]: r for r in out["data"]}
    r = row["SO-F-3"]
    assert r["supplier_name"] == "Mahesh Agro" and r["has_shortage"] is True
    assert (r["qty_ordered"], r["qty_delivered"], r["qty_shortage"], r["delivered_pct"]) == (40.0, 30.0, 10.0, 75.0)
    assert r["delivered_on"] == "2026-11-19" and r["delivered_on_time"] is True and r["days_to_deliver"] == 12
    assert row["SO-F-1"]["delivered_on_time"] is True and row["SO-F-1"]["has_shortage"] is False
    tot = out["note"]["page_totals"]
    assert tot["orders"] == 3 and tot["orders_with_shortage"] == 1
    assert numbers(run("list_my_fpo_order_history", {"received_short_only": True})) == ["SO-F-3"]
    assert numbers(run("list_my_fpo_order_history", {"supplier": "geetha"})) == ["SO-F-1"]


def test_order_detail_names_the_supplier_and_keeps_nothing_personal():
    out = run("get_my_fpo_order", {"order_id": "order-SO-F-3"})
    d = out["data"]
    for gone in ("dealer_info", "dealer_name", "farmer_name", "fpo_name", "fpo_contact_person", "dispatch_warehouse_info", "closed_by",
                 "ordered_by", "partner_id"):
        assert gone not in d
    assert (d["supplier_name"], d["supplier_type"], d["direction"]) == ("Mahesh Agro", "Dealer", "bought")
    assert d["dispatched_from_warehouse"] == "Hyderabad Main WH"
    assert d["delivery_details"]["received_by"] == "Ganesh" and "mobile_number" not in d["delivery_details"]
    assert "ship_to_address" not in d["delivery_details"] and "driver_mobile" not in d["dispatch_details"]
    assert d["dispatch_details"]["transport_partner"] == "Fast Logistics"
    assert (d["qty_ordered"], d["qty_delivered"], d["qty_shortage"], d["has_shortage"]) == (40.0, 30.0, 10.0, True)
    assert d["invoice_number"] == "INV-F-3" and "billing_address" not in d["invoice_details"]


def test_order_tracking_uses_the_fpo_labels_and_the_shipping_steps():
    d = run("get_my_fpo_order_tracking", {"order_id": "order-SO-F-2"})["data"]
    assert d["supplier_name"] == "Geetha Agro Partner" and d["direction"] == "bought" and d["goods_on_the_way"] is True
    assert "steps" not in d and "current_step" not in d and "dealer_info" not in d
    text = json.dumps(d)
    assert "Retailer" not in text
    assert d["current_label"] == "On the way to me" and "Invoiced by the supplier" in d["steps_completed"]
    assert (d["dispatched_on"], d["in_transit_on"], d["delivered_on"]) == ("2026-11-26", "2026-11-28", None)
    assert d["days_to_dispatch"] == (date(2026, 11, 26) - date(2026, 11, 22)).days == 4
    assert d["days_in_transit"] == (TODAY - date(2026, 11, 26)).days == 8
    cancelled = run("get_my_fpo_order_tracking", {"order_id": "order-SO-F-5"})["data"]
    assert cancelled["is_cancelled"] is True and cancelled["cancel_reason"] == "out of stock" and cancelled["supplier_name"]


def test_order_totals_match_the_rows_and_say_where_the_goods_are():
    d = run("get_my_fpo_order_totals")["data"]
    live = [r for r in F.ORDERS if r["order_status"] != "CANCELLED"]
    p = d["purchases"]
    assert p["orders"] == 5 and p["net_amount"] == round(sum(r["net_amount"] for r in live), 2)
    assert p["cancelled_orders"] == 1 and p["cancel_rate_pct"] == round(100 / 6, 1)
    assert d["open_orders"] == 2 and d["overdue_orders"] == 1
    by = {g["supplier"]: g for g in d["by_supplier"]["top_by_value"]}
    mahesh = [r for r in live if r["parent_type"] == "DEALER"]
    assert by["Mahesh Agro"]["orders"] == len(mahesh) == 2 and by["Mahesh Agro"]["net_amount"] == round(sum(r["net_amount"] for r in mahesh), 2)
    assert "dealer" not in json.dumps(d["by_supplier"]) and "dealer_id" not in json.dumps(d["by_supplier"])
    rc = d["receipt"]
    way = [r for r in live if r["order_status"] == "In Transit"]
    assert rc["on_the_way"]["orders"] == 1 and rc["on_the_way"]["net_amount"] == way[0]["net_amount"]
    assert rc["on_the_way"]["longest_on_the_way_days"] == (TODAY - date(2026, 11, 25)).days
    assert rc["waiting_for_supplier"]["orders"] == 1
    assert (rc["received"]["orders"], rc["received"]["with_shortage"], rc["received"]["units_short"]) == (3, 1, 10.0)
    # SO-F-1 and SO-F-3 arrived a day before they were due, SO-F-6 ten days after; 12 + 12 + 28 days from placing to delivery
    assert (rc["received"]["delivered_on_time"], rc["received"]["delivered_late"]) == (2, 1)
    assert rc["received"]["avg_days_to_deliver"] == round((12 + 12 + 28) / 3, 1)
    urea = {x["product"]: x for x in d["by_product"]["top_by_quantity"]}["Urea"]
    assert urea["quantity"] == sum(i["ordered_qty"] for r in live for i in r["items"] if i["product_name"] == "Urea")


def test_order_totals_for_a_period_a_supplier_and_a_comparison():
    d = run("get_my_fpo_order_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})["data"]
    nov = [r for r in F.ORDERS if "2026-11-01" <= r["created_at"][:10] <= "2026-11-30" and r["order_status"] != "CANCELLED"]
    assert d["purchases"]["orders"] == len(nov) == 2 and d["purchases"]["net_amount"] == round(sum(r["net_amount"] for r in nov), 2)
    assert d["compare"]["earlier_purchases"]["orders"] == 1 and d["compare"]["orders"]["now"] == 2 and d["compare"]["orders"]["change_pct"] == 100.0
    one = run("get_my_fpo_order_totals", {"supplier": "mahesh"})["data"]
    assert one["purchases"]["orders"] == 2
    assert run("get_my_fpo_order_totals", {"compare_from": "2026-10-01"})["ok"] is False


# ---- invoices -------------------------------------------------------------------------------------

def test_invoice_summary_counts():
    d = run("get_my_fpo_invoice_summary")["data"]
    rows = F.INVOICES
    assert d["total"] == 4 and d["paid"] == 1 and d["issue"] == 1 and d["partial_paid"] == 1 and d["over_due"] == 1
    assert d["unpaid"] == 3 and d["total_paid"] == round(sum(r["paid_amount"] for r in rows), 2)


def test_invoice_list_names_the_supplier_from_the_order_and_drops_the_fpo_details():
    out, seen = recorded("list_my_fpo_invoices")
    assert dict(next(r for r in seen if r.url.path.endswith("/invoices/list")).url.params)["limit"] == "25"
    row = {r["invoice_number"]: r for r in out["data"]}
    r = row["INV-F-3"]
    for gone in ("dealer_name", "dealer_code", "dealer_mobile", "gst_number", "billing_address", "requester_type", "parent_type", "seller_name",
                 "credit_summary", "payment_terms", "seller_type"):
        assert gone not in r
    assert (r["supplier_name"], r["supplier_type"], r["direction"]) == ("Mahesh Agro", "Dealer", "received")
    assert row["INV-F-1"]["supplier_name"] == "Geetha Agro Partner"
    inv = next(i for i in F.INVOICES if i["invoice_number"] == "INV-F-3")
    assert r["is_unpaid"] is True and r["is_past_due"] is True and r["days_overdue"] == (TODAY - day(inv["due_date"])).days == 9
    assert row["INV-F-1"]["is_unpaid"] is False and row["INV-F-1"]["days_to_pay"] is not None
    assert out["note"]["page_totals"]["outstanding"] == round(sum(i["balance_amount"] for i in F.INVOICES if i["balance_amount"] > 0.005), 2)


def test_invoice_list_filters_use_the_due_date_not_the_backend_flag():
    unpaid = [i for i in F.INVOICES if i["balance_amount"] > 0.005]
    assert sorted(r["invoice_number"] for r in run("list_my_fpo_invoices", {"unpaid_only": True})["data"]) == sorted(i["invoice_number"] for i in unpaid)
    late = [i for i in unpaid if day(i["due_date"]) < TODAY]
    got = run("list_my_fpo_invoices", {"past_due_only": True})
    assert sorted(r["invoice_number"] for r in got["data"]) == sorted(i["invoice_number"] for i in late) == ["INV-F-3", "INV-F-6"]
    soon = run("list_my_fpo_invoices", {"due_within_days": 20})
    assert [r["invoice_number"] for r in soon["data"]] == ["INV-F-2"]
    assert [r["invoice_number"] for r in run("list_my_fpo_invoices", {"supplier": "geetha"})["data"]] == ["INV-F-2", "INV-F-1"] \
        or sorted(r["invoice_number"] for r in run("list_my_fpo_invoices", {"supplier": "geetha"})["data"]) == ["INV-F-1", "INV-F-2"]


def test_invoice_detail_names_the_supplier_and_hides_the_remarks_and_the_fpo_card():
    d = run("get_my_fpo_invoice", {"invoice_id": "inv-INV-F-3"})["data"]
    assert (d["supplier_name"], d["supplier_code"], d["direction"], d["i_owe_this"]) == ("Mahesh Agro", "DLR001", "received", True)
    for gone in ("dealer_name", "dealer_mobile", "gst_number", "billing_address", "credit_summary", "requester_type", "parent_type"):
        assert gone not in d
    assert d["payments"] == [{"payment_date": "2026-11-19", "amount_paid": 10000.0, "payment_mode": "NEFT", "reference_number": "UTR123"}]
    assert d["paid_pct"] == round(100 * 10000.0 / 46200.0, 1) and d["qty_billed"] == 40.0 and d["has_short_billing"] is False


def test_invoice_totals_are_what_the_fpo_owes():
    d = run("get_my_fpo_invoice_totals")["data"]
    rows = F.INVOICES
    unpaid = [r for r in rows if r["balance_amount"] > 0.005]
    assert d["invoices"]["count"] == 4 and d["invoices"]["invoiced"] == round(sum(r["total_amount"] for r in rows), 2)
    assert d["unpaid"] == {"count": 3, "outstanding": round(sum(r["balance_amount"] for r in unpaid), 2)}
    late = [r for r in unpaid if day(r["due_date"]) < TODAY]
    assert d["past_due"]["count"] == 2 and d["past_due"]["amount"] == round(sum(r["balance_amount"] for r in late), 2)
    assert d["past_due"]["oldest_days_overdue"] == (TODAY - day("2026-10-15")).days == 50
    assert d["i_owe"]["outstanding"] == d["unpaid"]["outstanding"]
    by = {g["supplier"]: g for g in d["by_supplier"]["top_by_outstanding"]}
    assert by["Mahesh Agro"]["outstanding"] == round(36200.0 + 15750.0, 2) and by["Geetha Agro Partner"]["outstanding"] == 47250.0
    assert "by_dealer" not in d and "dealer" not in json.dumps(d["by_supplier"])
    month = run("get_my_fpo_invoice_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "supplier": "mahesh"})["data"]
    assert month["invoices"]["count"] == 1 and month["unpaid"]["outstanding"] == 36200.0


# ---- indents --------------------------------------------------------------------------------------

def test_indent_summary_groups_who_has_to_act_and_what_can_be_cancelled():
    d = run("get_my_fpo_indent_summary")["data"]
    n = lambda s: sum(r["status"] == s for r in F.INDENTS)
    assert d["total"] == 10 and d["awaiting_supplier"] == n("Pending") + n("Modified") == 1 and d["awaiting_me"] == n("Pending Dealer Response") == 1
    assert d["cancellable"] == 2 and d["open_indents"] == 2
    approved = n("Approved") + n("Partially Approved") + n("Completed")
    assert d["approved_total"] == approved == 6 and d["rejection_rate_pct"] == round(100 * 1 / (approved + 1), 1)
    assert "awaiting_partner" not in d and "awaiting_dealer" not in d
    ranged = run("get_my_fpo_indent_summary", {"date_from": "2026-11-01", "date_to": "2026-11-30"})["data"]
    assert ranged["total"] == sum("2026-11-01" <= r["created_at"][:10] <= "2026-11-30" for r in F.INDENTS) == 5


def test_indent_list_asks_for_25_names_the_supplier_and_drops_the_fpo():
    out, seen = recorded("list_my_fpo_indents")
    assert dict(seen[0].url.params)["limit"] == "25" and out["note"]["rows_total"] == 10
    row = {r["indent_id"]: r for r in out["data"]}
    r = row["IND-2026-105"]
    for gone in ("dealer_id", "dealer_name", "dealer_code", "requester_type", "request_id", "delivery_address", "partner_id", "parent_id",
                 "parent_name", "territory", "warehouse_id", "available_qty"):
        assert gone not in r
    assert (r["supplier_name"], r["supplier_code"], r["supplier_type"], r["direction"]) == ("Geetha Agro Partner", "PRT00001", "Partner", "bought")
    assert (r["is_open"], r["waiting_on"], r["waiting_on_me"], r["can_cancel"]) == (True, "Me", True, True)
    assert r["days_open"] == (TODAY - date(2026, 11, 10)).days == 24 and r["is_past_expected_date"] is True
    assert row["IND-2026-104"]["waiting_on"] == "Supplier" and row["IND-2026-104"]["can_cancel"] is True
    assert row["IND-2026-102"]["can_cancel"] is False and row["IND-2026-102"]["order_raised"] is True and row["IND-2026-103"]["supplier_type"] == "Dealer"
    assert row["IND-2026-106"]["remarks"] == "Out of stock"
    assert out["note"]["page_totals"]["by_supplier"] == {"Geetha Agro Partner": 7, "Mahesh Agro": 3}


def test_indent_list_filters():
    assert ids(run("list_my_fpo_indents", {"open_only": True})) == ["IND-2026-104", "IND-2026-105"]
    assert ids(run("list_my_fpo_indents", {"waiting_on_me": True})) == ["IND-2026-105"]
    assert ids(run("list_my_fpo_indents", {"supplier": "mahesh"})) == ["IND-2026-103", "IND-2026-106", "IND-2026-110"]
    assert ids(run("list_my_fpo_indents", {"product": "zinc"})) == ["IND-2026-104", "IND-2026-105", "IND-2026-109"]
    assert ids(run("list_my_fpo_indents", {"status": "Approved"})) == ["IND-2026-102", "IND-2026-103", "IND-2026-108", "IND-2026-109"]
    assert ids(run("list_my_fpo_indents", {"awaiting_order": True})) == []        # every approved indent in the fixture has an order number
    two = run("list_my_fpo_indents", {"supplier": "geetha", "limit": 3})
    assert two["note"]["rows_total"] == 7 and two["note"]["rows_shown"] == 3


def test_indent_detail_hides_the_supplier_stock_and_the_cards():
    out = run("get_my_fpo_indent", {"indent_id": "IND-2026-102"})
    d = out["data"]
    for gone in ("dealer_info", "parent_info", "ship_to_info", "warehouse_info", "delivery_address", "dealer_name", "parent_name"):
        assert gone not in d
    assert all("available_qty" not in i for i in d["items"])
    assert (d["supplier_name"], d["supplier_type"], d["qty_requested"], d["qty_approved"], d["approved_qty_pct"]) == (
        "Geetha Agro Partner", "Partner", 200.0, 150.0, 75.0)
    assert d["order_raised"] is True and d["can_cancel"] is False and "stock_note" in out["note"]


def test_indent_totals():
    d = run("get_my_fpo_indent_totals")["data"]
    rows = F.INDENTS
    assert d["cancellable"] == {"indents": 2, "value": round(sum(r["grand_total"] for r in rows if r["status"] in ("Pending", "Pending Dealer Response", "Modified")), 2)}
    assert "by_supplier" in d and "by_dealer" not in d
    names = {g["supplier"] for g in d["by_supplier"]["top_by_indents"]}
    assert names == {"Geetha Agro Partner", "Mahesh Agro"}
    top = {g["supplier"]: g for g in d["by_supplier"]["top_by_indents"]}
    assert top["Mahesh Agro"]["indents"] == 3 and top["Geetha Agro Partner"]["indents"] == 7
    cmp_ = run("get_my_fpo_indent_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})["data"]
    assert "compare" in cmp_


def test_indent_fulfilment_says_what_has_arrived():
    out = run("get_my_fpo_indent_fulfilment")
    d = out["data"]
    assert d["indents_approved"] == 6 and d["fully_received"] == 2 and d["still_to_receive"] == 4 and d["with_shortage"] == 1
    assert d["units_short"] == 10.0 and d["approved_without_live_order"] == 1
    row = {r["indent_id"]: r for r in d["indents"]}
    assert (row["IND-2026-103"]["ordered_qty"], row["IND-2026-103"]["delivered_qty"], row["IND-2026-103"]["shortage_qty"], row["IND-2026-103"]["to_arrive_qty"]) == (40.0, 30.0, 10.0, 0.0)
    assert row["IND-2026-103"]["all_received"] is False and row["IND-2026-103"]["arrived_pct"] == 75.0
    assert row["IND-2026-102"]["to_arrive_qty"] == 150.0 and row["IND-2026-102"]["order_statuses"] == ["In Transit"]
    assert row["IND-2026-101"]["all_received"] is True and row["IND-2026-109"]["no_live_order"] is True
    assert d["units_to_arrive"] == 30.0 + 150.0
    assert out["note"]["scan"]["complete"] is True
    one = run("get_my_fpo_indent_fulfilment", {"indent_id": "IND-2026-102"})["data"]
    assert [r["indent_id"] for r in one["indents"]] == ["IND-2026-102"]
    pending = run("get_my_fpo_indent_fulfilment", {"pending_only": True, "limit": 2})["data"]
    assert pending["indents_matching"] == 4 and len(pending["indents"]) == 2


def test_indent_audit_log_reads_the_reject_reason():
    out = run("list_my_fpo_indent_audit_logs")
    assert out["data"][0]["reject_reason"] == "Out of stock" and out["data"][0]["indent_number"] == "IND-2026-106"


# ---- cross-cutting --------------------------------------------------------------------------------

@pytest.mark.parametrize("tool", ALL_TOOLS)
def test_no_personal_detail_reaches_the_model(tool):
    text = json.dumps(run(tool, SAMPLE_ARGS.get(tool)))
    for secret in SENTINELS:
        assert secret not in text, (tool, secret)
    assert F.FPO_NAME not in text, tool


@pytest.mark.parametrize("reply", [[], None, "text", {"data": "oops"}, {"data": {"nope": 1}}, {"data": [1, "a", None]}, {"total": 3}])
@pytest.mark.parametrize("tool", ALL_TOOLS)
def test_an_odd_reply_never_raises(tool, reply):
    handler = lambda request: httpx.Response(200, json=reply)
    out = run(tool, SAMPLE_ARGS.get(tool), handler)
    assert isinstance(out, dict) and "ok" in out


@pytest.mark.parametrize("tool", ALL_TOOLS)
def test_a_backend_error_is_a_plain_failure(tool):
    out = run(tool, SAMPLE_ARGS.get(tool), lambda request: httpx.Response(500, json={"detail": "boom"}))
    assert out["ok"] is False and "error" in out


def test_when_the_indents_cannot_be_read_the_supplier_is_empty_and_the_note_says_so():
    def handler(request):
        return httpx.Response(500, json={}) if "/indents/" in request.url.path else F.backend(request)

    out = run("list_my_fpo_orders", handler=handler)
    assert out["ok"] is True and out["note"]["rows_total"] == 6
    assert all(r["supplier_name"] is None for r in out["data"]) and "supplier_names" in out["note"]
    assert {r["supplier_type"] for r in out["data"]} == {"Partner", "Dealer"}     # the tier still comes from the order's own parent_type


def test_reading_stops_at_the_cap_and_says_so():
    total = 2150

    def handler(request):
        if request.url.path.endswith("/orders/list-orders"):
            q = dict(request.url.params)
            first, size = int(q.get("skip", 0)), int(q.get("limit", 10))
            rows = [{"order_id": f"o{i}", "order_number": f"SO-{i}", "order_status": "Delivered", "net_amount": 10.0, "created_at": "2026-11-01T08:00:00+00:00",
                     "source_indent_id": None, "items": []} for i in range(first, min(first + size, total))]
            return httpx.Response(200, json={"data": rows, "total": total})
        return F.backend(request)

    out = run("get_my_fpo_order_totals", handler=handler)
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["orders_read"] == 2000 and scan["orders_matching"] == total and "partial" in scan["warning"]
    assert out["data"]["purchases"]["orders"] == 2000


def test_the_tools_are_fpo_only_and_named_as_before():
    from tools import REGISTRY
    mine = {t.name for t in REGISTRY if (t.metadata or {}).get("portals") == ["FPO"]}
    for name in ALL_TOOLS:
        assert name in mine
        tool = next(t for t in REGISTRY if t.name == name)
        assert tool.metadata["portals"] == ["FPO"] and "fpo" in tool.metadata["roles"]
