"""The partner invoice, credit-note and debit-note tools (PRT004): what each keeps, drops and adds."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import invoices as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

INV = {r["invoice_number"][-5:]: r for r in F.INVOICES}          # "00001" -> row
DETAIL_ID = lambda n: INV[n]["invoice_id"]


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def by_number(out):
    return {r["invoice_number"][-5:]: r for r in out["data"]}


# =================================== get_invoice_summary ===================================
def test_summary_keeps_the_backend_counts_and_adds_the_shares():
    d = run("get_invoice_summary")["data"]
    assert (d["total"], d["issue"], d["paid"], d["partial_paid"], d["over_due"], d["total_paid"]) == (8, 2, 2, 1, 3, 5000.0)
    assert d["unpaid"] == 6 and d["paid_pct"] == 25.0 and d["overdue_pct"] == 37.5
    assert d["status_share_pct"] == {"issue": 25.0, "paid": 25.0, "partial_paid": 12.5, "over_due": 37.5}


def test_summary_says_where_the_money_is_and_that_overdue_is_flagged_once_a_day():
    note = run("get_invoice_summary")["note"]
    assert "get_invoice_totals" in note["money"] and "00:15" in note["status_names"]["over_due"]


def test_summary_sends_its_dates():
    _, seen = recorded("get_invoice_summary", {"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert seen[0].url.params["date_from"] == "2026-11-01"


def test_summary_with_no_invoices_has_no_division_error():
    handler = lambda r: httpx.Response(200, json={"data": {"total": 0, "issue": 0, "paid": 0, "partial_paid": 0, "over_due": 0, "total_paid": 0}})
    d = run("get_invoice_summary", handler=handler)["data"]
    assert d["unpaid"] == 0 and d["paid_pct"] is None and d["status_share_pct"]["paid"] is None


# =================================== list_invoices ===================================
def test_list_keeps_23_fields_adds_10_and_drops_the_rest():
    row = run("list_invoices", {"limit": 100})["data"][0]
    assert len([k for k in row if k not in ("is_unpaid", "is_past_due", "days_overdue", "days_to_due", "aging_bucket", "paid_pct",
                                           "payment_count", "last_payment_on", "payment_modes", "days_to_pay")]) == 23
    for gone in ("dealer_mobile", "gst_number", "billing_address", "seller_name", "seller_code", "seller_type", "credit_summary",
                 "parent_type", "updated_at", "items", "payments"):
        assert gone not in row, gone


def test_list_works_out_due_dates_and_ages_from_the_due_date_not_the_status():
    rows = by_number(run("list_invoices", {"limit": 100}))
    assert (rows["00003"]["is_past_due"], rows["00003"]["days_overdue"], rows["00003"]["aging_bucket"]) == (True, 46, "31-60 days")
    assert (rows["00006"]["days_overdue"], rows["00006"]["aging_bucket"]) == (67, "61-90 days")
    # INV-2 is past its due date but the backend still says partial_paid (it flags overdue once a day)
    assert rows["00002"]["status"] == "partial_paid" and rows["00002"]["is_past_due"] is True and rows["00002"]["days_overdue"] == 11
    assert (rows["00004"]["is_past_due"], rows["00004"]["days_to_due"], rows["00004"]["aging_bucket"]) == (False, 9, "Not yet due")
    assert (rows["00001"]["is_unpaid"], rows["00001"]["aging_bucket"], rows["00001"]["days_overdue"]) == (False, None, None)


def test_list_payment_figures():
    rows = by_number(run("list_invoices", {"limit": 100}))
    assert (rows["00001"]["payment_count"], rows["00001"]["last_payment_on"], rows["00001"]["days_to_pay"]) == (1, "2026-11-10", 9)
    assert (rows["00007"]["payment_modes"], rows["00007"]["days_to_pay"], rows["00007"]["paid_pct"]) == (["Cash", "Cheque"], 28, 100.0)
    assert rows["00006"]["paid_pct"] == 62.5 and rows["00006"]["credited_amount"] == 1500.0     # credit notes count as settled
    assert rows["00003"]["payment_modes"] == [] and rows["00003"]["days_to_pay"] is None


def test_list_page_totals_and_the_page_size_default():
    out, seen = recorded("list_invoices", {})
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25"
    assert t["invoices"] == 8 and t["total_amount"] == 19500.0 and t["outstanding"] == 13000.0
    assert t["past_due"] == 4 and t["past_due_amount"] == 9200.0 and t["past_due_but_not_flagged_overdue"] == 1
    assert t["by_status"] == {"Paid": 2, "Partially Paid": 1, "Overdue": 3, "Issued": 2} and "this page" in t["scope"]


def test_list_unpaid_and_past_due_filters_read_every_page_and_give_an_exact_total():
    unpaid = run("list_invoices", {"unpaid_only": True, "limit": 100})
    assert sorted(by_number(unpaid)) == ["00002", "00003", "00004", "00005", "00006", "00008"] and unpaid["note"]["rows_total"] == 6
    late = run("list_invoices", {"past_due_only": True, "limit": 100})
    assert sorted(by_number(late)) == ["00002", "00003", "00006", "00008"] and late["note"]["scan"]["complete"] is True
    both = run("list_invoices", {"past_due_only": True, "status": "over_due", "limit": 100})
    assert sorted(by_number(both)) == ["00003", "00006", "00008"]                # the backend status filter still applies


def test_list_sends_its_filters():
    _, seen = recorded("list_invoices", {"status": "paid", "payment_mode": "Cheque", "search": "INV", "sort_by": "due_date"})
    q = seen[0].url.params
    assert (q["status"], q["payment_mode"], q["search"], q["sort_by"]) == ("paid", "Cheque", "INV", "due_date")


# =================================== get_invoice ===================================
def test_detail_keeps_the_money_the_lines_the_payments_and_drops_contact_and_address():
    d = run("get_invoice", {"invoice_id": DETAIL_ID("00006")})["data"]
    for gone in ("dealer_mobile", "gst_number", "billing_address", "parent_type", "seller_info"):
        assert gone not in d, gone
    assert d["total_amount"] == 4000.0 and d["balance_amount"] == 1500.0 and d["credit_summary"]["available_credit"] == 41000.0
    assert d["items"][0] == {"product_name": "Urea", "hsn_code": "3102", "uom": "BAG", "ordered_qty": 10.0, "billedQty": 10.0,
                             "unit_price": 100.0, "amount": 1050.0, "line_total": 1000.0, "gst_rate": 5.0, "gst_amount": 50.0}
    assert set(d["payments"][0]) == {"payment_date", "amount_paid", "payment_mode", "reference_number", "remarks"}
    assert d["credit_notes"] == [{"credit_note_number": "CN-2026-00002", "amount": 1500.0, "applied_at": "2026-11-03T10:00:00+00:00"}]


def test_detail_figures():
    d = run("get_invoice", {"invoice_id": DETAIL_ID("00006")})["data"]
    assert (d["is_past_due"], d["days_overdue"], d["aging_bucket"], d["paid_pct"], d["payment_count"]) == (True, 67, "61-90 days", 62.5, 1)
    assert (d["qty_ordered"], d["qty_billed"], d["has_short_billing"], d["line_count"]) == (10.0, 10.0, False, 1)
    short = run("get_invoice", {"invoice_id": DETAIL_ID("00002")})["data"]
    assert (short["qty_ordered"], short["qty_billed"], short["has_short_billing"]) == (10.0, 8.0, True)


def test_detail_of_an_unknown_invoice_is_a_clear_error():
    out = run("get_invoice", {"invoice_id": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== get_invoice_by_order ===================================
def test_by_order_has_the_order_id_the_lines_and_the_same_figures():
    d = run("get_invoice_by_order", {"order_id": INV["00004"]["order_id"]})["data"]
    assert d["invoice_number"] == "INV-2026-00004" and d["order_id"] == INV["00004"]["order_id"] and d["is_overdue"] is False
    assert d["items"][0]["category"] == "Fertiliser" and "item_id" not in d["items"][0] and "sku_id" not in d["items"][0]
    assert (d["days_to_due"], d["line_count"]) == (9, 1)
    for gone in ("dealer_mobile", "gst_number", "billing_address", "seller_name", "updated_at", "payments_raw"):
        assert gone not in d


# =================================== get_invoice_analytics ===================================
def test_analytics_period_outstanding_and_shares():
    d = run("get_invoice_analytics")["data"]
    assert d["period"] == {"date_from": "2026-11-02", "date_to": "2026-12-01", "days": 30, "basis": "last 30 days, no dates were given"}
    assert d["summary"]["outstanding_amount"] == 14000.0 and d["summary"]["collection_rate"] == 28.2
    assert [b["share_pct"] for b in d["outstanding_aging"]] == [42.5, 44.2, 13.3, 0.0]
    assert d["outstanding_aging_summary"] == {"total_outstanding": 11300.0, "over_60_days": 1500.0}


def test_analytics_trend_summary_and_dropped_fields():
    d = run("get_invoice_analytics")["data"]
    assert d["invoice_trend"][0] == {"month": "2026-07-01", "invoiced_value": 0.0}                 # the month label is dropped
    t = d["invoice_trend_summary"]
    assert t["months"] == 6 and t["total_invoiced"] == 19500.0 and t["best_month"] == {"month": "2026-11-01", "invoiced_value": 6800.0}
    assert t["last_month_change_pct"] == -100.0
    assert "gst_number" not in d["dealer_outstanding"][0] and "billing_city" not in d["dealer_outstanding"][0]


def test_analytics_dealer_outstanding_gets_rank_and_share():
    d = run("get_invoice_analytics")["data"]
    first, second = d["dealer_outstanding"]
    assert (first["rank"], first["share_of_listed_pct"], second["rank"]) == (1, 77.0, 2)
    assert d["dealer_outstanding_totals"] == {"dealers": 2, "outstanding_amount": 10000.0, "invoices": 5}


def test_analytics_definitions_and_dates():
    out, seen = recorded("get_invoice_analytics", {"date_from": "2026-11-01", "date_to": "2026-11-30", "top_dealers_limit": 10,
                                                   "risk_bucket": "30", "zone_name": "South"})
    assert out["data"]["period"] == {"date_from": "2026-11-01", "date_to": "2026-11-30", "days": 30, "basis": "as asked"}
    assert "once a day" in out["note"]["definitions"]["overdue_amount"]
    assert "pending_amount + overdue_amount" == out["note"]["definitions"]["outstanding_amount"]
    q = seen[0].url.params
    assert (q["top_dealers_limit"], q["risk_bucket"], q["zone_name"]) == ("10", "30", "South")


# =================================== get_invoice_totals ===================================
def test_totals_money_and_collection():
    d = run("get_invoice_totals")["data"]
    assert d["invoices"]["count"] == 8 and d["invoices"]["invoiced"] == 19500.0 and d["invoices"]["avg_invoice_value"] == 2437.5
    assert d["invoices"]["paid_in_cash"] == 5000.0 and d["invoices"]["settled_by_credit_notes"] == 1500.0
    assert d["invoices"]["collection_rate_pct"] == 33.3
    assert d["unpaid"] == {"count": 6, "outstanding": 13000.0}


def test_totals_past_due_comes_from_the_due_date_and_shows_the_backend_lag():
    d = run("get_invoice_totals")["data"]
    assert d["past_due"] == {"count": 4, "amount": 9200.0, "not_yet_flagged_overdue": 1, "oldest_days_overdue": 67}
    assert {a["bucket"]: a["outstanding"] for a in d["aging"]} == {"Not yet due": 3800.0, "1-30 days": 2700.0, "31-60 days": 5000.0,
                                                                   "61-90 days": 1500.0, "90+ days": 0.0}


def test_totals_groupings():
    d = run("get_invoice_totals")["data"]
    assert d["avg_days_to_pay"] == 18.5
    assert d["by_status"]["Overdue"] == {"invoices": 3, "amount": 10200.0}
    assert [m["month"] for m in d["by_month"]] == ["2026-09", "2026-10", "2026-11"]
    assert d["by_payment_mode"] == {"UPI": {"payments": 1, "amount": 1000.0}, "NEFT": {"payments": 1, "amount": 500.0},
                                    "Cheque": {"payments": 2, "amount": 2500.0}, "Cash": {"payments": 1, "amount": 1000.0}}
    dealers = d["by_dealer"]
    assert dealers["most_outstanding"] == {"dealer": "Kisan Mart", "outstanding": 7700.0}
    assert dealers["most_past_due"]["dealer"] == "Kisan Mart" and dealers["longest_overdue"] == {"dealer": "Kisan Mart", "oldest_days_overdue": 67}
    assert dealers["top_by_outstanding"][0]["invoices"] == 3 and dealers["dealers"] == 3


def test_totals_for_a_period_and_a_comparison():
    out, seen = recorded("get_invoice_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01",
                                                "compare_to": "2026-10-31"})
    d = out["data"]
    assert d["invoices"]["count"] == 4 and d["compare"]["invoices"] == {"now": 4, "before": 2, "change_pct": 100.0}
    assert d["compare"]["earlier_period"] == {"date_from": "2026-10-01", "date_to": "2026-10-31"}
    assert out["note"]["scan"]["complete"] is True and "earlier_scan" in out["note"]
    assert sorted(r.url.params["date_from"] for r in seen) == ["2026-10-01", "2026-11-01"]


def test_totals_change_is_empty_not_zero_when_the_earlier_period_had_nothing():
    d = run("get_invoice_totals", {"date_from": "2026-11-01", "compare_from": "2025-01-01", "compare_to": "2025-01-31"})["data"]["compare"]
    assert d["invoices"] == {"now": 4, "before": 0, "change_pct": None}


def test_totals_need_both_comparison_dates():
    out = run("get_invoice_totals", {"compare_from": "2026-10-01"})
    assert out["ok"] is False and "compare_from and compare_to" in out["error"]


def test_totals_with_no_invoices_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = run("get_invoice_totals", handler=empty)["data"]
    assert d["invoices"]["avg_invoice_value"] is None and d["invoices"]["collection_rate_pct"] is None and d["past_due"]["count"] == 0


# =================================== audit and available credit notes ===================================
def test_audit_keeps_only_the_name_and_reads_the_document_number():
    out = run("list_invoice_audit_logs")
    text = json.dumps(out)
    assert "example.com" not in text and "avatar" not in text and "log_id" in text and "entity_type\"" not in text
    rows = {r["action"]: r for r in out["data"] if r["action"] != "CANCEL"}
    assert rows["PAYMENT_RECORDED"]["performed_by"] == "Asha Rao" and rows["PAYMENT_RECORDED"]["document_number"] in ("INV-2026-00001", "INV-2026-00002")
    assert rows["APPLIED"]["document_number"] == "INV-2026-00006"
    cancel = next(r for r in out["data"] if r["action"] == "CANCEL")
    assert cancel["document_number"] == "CN-2026-00003" and cancel["days_ago"] == 51


def test_audit_page_totals():
    t = run("list_invoice_audit_logs")["note"]["page_totals"]
    assert t["entries"] == 4 and t["payments_recorded"] == 2 and t["payments_recorded_amount"] == 1500.0
    assert t["by_person"] == {"Asha Rao": 3, "Ravi Patil": 1} and t["by_document_type"] == {"Invoice": 2, "Credit Note": 2}


def test_available_credit_notes_say_which_can_be_used():
    out = run("list_available_credit_notes", {"invoice_id": DETAIL_ID("00006")})
    assert [(n["credit_note_number"], n["can_apply"]) for n in out["data"]] == [("CN-2026-00001", True), ("CN-2026-00004", False)]
    assert out["note"]["totals"]["usable_notes"] == 1 and out["note"]["totals"]["usable_value"] == 500.0
    assert out["data"][0]["days_since_issued"] == 11


# =================================== credit notes ===================================
def test_credit_note_summary_adds_the_split_by_status():
    out = run("get_credit_note_summary")
    d = out["data"]
    assert (d["total_count"], d["total_value"]) == (4, 3000.0)                              # the backend's two numbers, cancelled included
    assert d["by_status"] == {"Issued": {"count": 2, "value": 800.0}, "Applied": {"count": 1, "value": 1500.0}, "Cancelled": {"count": 1, "value": 700.0}}
    assert (d["active_count"], d["active_value"], d["available_count"], d["available_value"]) == (3, 2300.0, 2, 800.0)
    assert out["note"]["scan"]["complete"] is True


def test_credit_note_summary_still_answers_when_the_notes_cannot_be_read():
    def handler(request):
        if request.url.path.endswith("/summary"):
            return httpx.Response(200, json={"data": {"total_count": 4, "total_value": 3000.0}})
        return httpx.Response(500, json={"detail": "boom"})

    out = run("get_credit_note_summary", handler=handler)
    assert out["ok"] is True and out["data"]["total_count"] == 4 and "by_status" not in out["data"] and "not here" in out["note"]["split"]


def test_credit_note_list_keeps_and_drops_fields_and_adds_figures():
    out = run("list_credit_notes", {"limit": 100})
    rows = {r["credit_note_number"][-5:]: r for r in out["data"]}
    one = rows["00001"]
    for gone in ("dealer_id", "partner_id", "issuer_code", "requester_type", "parent_type", "issued_by", "redeemed_invoice_id", "redeemed_by"):
        assert gone not in one, gone
    assert one["items"] == [{"product_name": "Urea", "quantity": 5.0, "unit_price": 100.0, "gst_percentage": 5.0, "gst_amount": 25.0, "total_amount": 500.0}]
    assert (one["is_available"], one["days_since_issued"], one["days_to_apply"], one["item_count"]) == (True, 11, None, 1)
    assert (rows["00002"]["status_label"], rows["00002"]["days_to_apply"], rows["00002"]["is_available"]) == ("Approved", 2, False)
    t = out["note"]["page_totals"]
    assert t["credit_notes"] == 4 and t["total_value"] == 3000.0 and t["available_value"] == 800.0 and t["by_status"]["Cancelled"]["count"] == 1


def test_credit_note_search_reads_every_note():
    out = run("list_credit_notes", {"search": "kisan"})
    assert sorted(r["credit_note_number"][-5:] for r in out["data"]) == ["00002", "00004"] and out["note"]["rows_total"] == 2
    assert run("list_credit_notes", {"search": "wrong product"})["note"]["rows_total"] == 1                 # matches the reason
    assert run("list_credit_notes", {"search": "RET-2026-004"})["note"]["rows_total"] == 1                   # matches the return number


def test_credit_note_list_sends_status_and_the_default_page():
    _, seen = recorded("list_credit_notes", {"status": "Issued", "view": "issued"})
    q = seen[0].url.params
    assert (q["status"], q["view"], q["limit"]) == ("Issued", "issued", "25")


def test_credit_note_detail_and_by_return():
    note = F.CREDIT_NOTES[1]
    d = run("get_credit_note", {"credit_note_id": note["credit_note_id"]})["data"]
    assert d["credit_note_number"] == "CN-2026-00002" and d["redeemed_invoice_number"] == "INV-2026-00006" and d["days_to_apply"] == 2
    by_return = run("get_credit_note_by_return", {"return_id": note["return_id"]})["data"]
    assert by_return["credit_note_number"] == "CN-2026-00002" and by_return["is_available"] is False
    none = run("get_credit_note_by_return", {"return_id": "no-such-return"})
    assert none["ok"] is True and none["data"] is None


# =================================== debit notes ===================================
def test_debit_note_summary_adds_the_split_and_what_is_owed():
    d = run("get_debit_note_summary")["data"]
    assert (d["total_count"], d["total_value"]) == (3, 1900.0)
    assert d["by_status"] == {"Issued": {"count": 1, "value": 600.0}, "Partially Paid": {"count": 1, "value": 1000.0}, "Paid": {"count": 1, "value": 300.0}}
    assert (d["unpaid_count"], d["outstanding_value"], d["paid_value"]) == (2, 1200.0, 700.0)


def test_debit_note_list_figures_and_dropped_fields():
    out = run("list_debit_notes", {"limit": 100})
    rows = {r["debit_note_number"][-5:]: r for r in out["data"]}
    for gone in ("dealer_id", "partner_id", "requester_type", "parent_type", "issued_by", "created_at", "can_record_payment", "payments", "issuer_code"):
        assert gone not in rows["00001"], gone
    assert (rows["00001"]["is_unpaid"], rows["00001"]["days_outstanding"], rows["00001"]["paid_pct"]) == (True, 9, 0.0)
    assert (rows["00002"]["paid_pct"], rows["00002"]["payment_count"], rows["00002"]["payment_modes"], rows["00002"]["last_payment_on"]) == (40.0, 1, ["UPI"], "2026-11-18")
    assert (rows["00003"]["is_unpaid"], rows["00003"]["days_outstanding"]) == (False, None)
    t = out["note"]["page_totals"]
    assert (t["debit_notes"], t["total_value"], t["paid"], t["outstanding"]) == (3, 1900.0, 700.0, 1200.0)


def test_debit_notes_for_one_invoice_use_the_narrower_backend_shape_and_still_get_figures():
    out, seen = recorded("list_debit_notes", {"invoice_id": "INV-2026-00002"})
    row = out["data"][0]
    assert seen[0].url.params["invoice_id"] == "INV-2026-00002" and row["debit_note_number"] == "DN-2026-00001"
    assert row["is_unpaid"] is True and row["days_outstanding"] == 9 and row["payment_count"] == 0


def test_debit_note_filters_read_every_note():
    unpaid = run("list_debit_notes", {"unpaid_only": True})
    assert sorted(r["debit_note_number"][-5:] for r in unpaid["data"]) == ["00001", "00002"] and unpaid["note"]["rows_total"] == 2
    assert run("list_debit_notes", {"search": "freight"})["note"]["rows_total"] == 1
    assert run("list_debit_notes", {"search": "kisan", "unpaid_only": True})["note"]["rows_total"] == 1


def test_debit_note_detail_keeps_the_payments_without_their_ids():
    note = F.DEBIT_NOTES[1]
    d = run("get_debit_note", {"debit_note_id": note["debit_note_id"]})["data"]
    assert d["debit_note_number"] == "DN-2026-00002" and d["balance_amount"] == 600.0 and d["status"] == "Partially Paid"
    assert d["payments"] == [{"payment_date": "2026-11-18", "amount_paid": 400.0, "payment_mode": "UPI", "reference_number": None, "remarks": None}]
    assert (d["paid_pct"], d["payment_count"], d["days_outstanding"]) == (40.0, 1, 21)
    assert "can_record_payment" not in d and "payment_id" not in json.dumps(d["payments"])
