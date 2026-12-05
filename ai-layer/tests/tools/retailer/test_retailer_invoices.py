"""The retailer invoice, credit-note and debit-note tools (RET004): direction, counterparty, totals, position.

Each expected figure is worked out here from the fixture's rows with plain Python, not by the tool code.
"""
import json
from datetime import date
from unittest import mock

import httpx

from app.session.context import UserContext
from tests.fixtures.retailer import invoices as F
from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u1", org_id="11111111-2222-3333-4444-555555555555", org_type="RETAILER",
                  role="Retailer Admin", allowed_modules={"RET004", "RET005"})


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def seen(tool, args=None):
    reqs = []

    def handler(request):
        reqs.append(request)
        return F.backend(request)

    return run(tool, args, handler), reqs


nums = lambda out: sorted(r["invoice_number"][-5:] for r in out["data"])
unpaid = lambda r: r["balance_amount"] > 0.005
past_due = lambda r: unpaid(r) and date.fromisoformat(r["due_date"]) < F.TODAY
INV = {r["invoice_number"][-5:]: r for r in F.INVOICES}


# ---- summary --------------------------------------------------------------------------------------
def test_summary_counts_only_received_and_adds_unpaid():
    out = run("get_retailer_invoice_summary")
    d = out["data"]
    assert d["total"] == 6 and d["unpaid"] == 5 and d["paid"] == 1
    assert d["paid_pct"] == round(100 / 6, 1)
    assert "farmers" in out["note"]["scope"]


# ---- list -----------------------------------------------------------------------------------------
def test_list_asks_for_25_rows_and_never_sends_view():
    _, reqs = seen("list_retailer_invoices")
    q = reqs[0].url.params
    assert q["limit"] == "25" and "view" not in q


def test_rows_name_the_supplier_and_tier_and_say_received():
    out = run("list_retailer_invoices")
    assert nums(out) == ["00001", "00002", "00003", "00004", "00005", "00006"]       # the farmer invoice (00007) is not listed
    by = {r["invoice_number"][-5:]: r for r in out["data"]}
    for n, row in by.items():
        src = INV[n]
        assert row["direction"] == "received"
        assert row["counterparty_name"] == src["seller_name"] and row["counterparty_code"] == src["seller_code"]
    assert by["00003"]["counterparty_type"] == "Sub-Dealer" and by["00002"]["counterparty_type"] == "Dealer"


def test_page_totals_match_the_rows():
    t = run("list_retailer_invoices")["note"]["page_totals"]
    book = F.RECEIVED
    assert t["invoices"] == 6
    assert t["total_amount"] == round(sum(r["total_amount"] for r in book), 2)
    assert t["outstanding"] == round(sum(r["balance_amount"] for r in book if unpaid(r)), 2)
    assert t["past_due"] == sum(past_due(r) for r in book)
    assert t["outstanding_by_direction"]["received"]["value"] == t["outstanding"]
    assert t["outstanding_by_direction"]["issued"]["count"] == 0


def test_flags_follow_the_due_date():
    by = {r["invoice_number"][-5:]: r for r in run("list_retailer_invoices")["data"]}
    assert by["00004"]["is_past_due"] and by["00004"]["days_overdue"] == 11 and by["00004"]["status"] == "partial_paid"
    assert by["00005"]["aging_bucket"] == "61-90 days" and by["00005"]["balance_amount"] == 2500.0
    assert by["00003"]["days_to_due"] == 4 and not by["00003"]["is_past_due"]
    assert not by["00001"]["is_unpaid"] and by["00001"]["days_to_pay"] == 9


def test_no_personal_fields_leak():
    text = json.dumps(run("list_retailer_invoices"))
    for banned in ("9111111111", "36AAAAA0000A1Z5", "dealer_mobile", "gst_number", "billing_address"):
        assert banned not in text


def test_unpaid_past_due_and_due_soon_filters_read_every_page():
    out = run("list_retailer_invoices", {"unpaid_only": True})
    assert nums(out) == sorted(r["invoice_number"][-5:] for r in F.RECEIVED if unpaid(r))
    out = run("list_retailer_invoices", {"past_due_only": True})
    assert nums(out) == sorted(r["invoice_number"][-5:] for r in F.RECEIVED if past_due(r)) and out["note"]["rows_total"] == 3
    out = run("list_retailer_invoices", {"due_within_days": 5})
    assert nums(out) == ["00003"]
    out = run("list_retailer_invoices", {"due_within_days": 30})
    assert nums(out) == ["00003", "00006"]


def test_status_and_search_go_to_the_backend():
    _, reqs = seen("list_retailer_invoices", {"status": "over_due", "search": "0002", "limit": 5})
    q = reqs[0].url.params
    assert q["status"] == "over_due" and q["search"] == "0002" and q["limit"] == "5"


# ---- detail and by-order ----------------------------------------------------------------------------
def test_detail_of_a_received_invoice_says_i_owe_this():
    r = run("get_retailer_invoice", {"invoice_id": INV["00002"]["invoice_id"]})["data"]
    assert r["direction"] == "received" and r["i_owe_this"] and not r["owed_to_me"]
    assert r["counterparty_name"] == "Sunrise Dealer" and r["counterparty_type"] == "Dealer"
    assert r["is_past_due"] and r["days_overdue"] == 46
    assert r["qty_ordered"] == 10 and r["qty_billed"] == 8 and r["has_short_billing"]


def test_detail_of_my_own_sale_to_a_farmer_is_issued():
    r = run("get_retailer_invoice", {"invoice_id": INV["00007"]["invoice_id"]})["data"]
    assert r["direction"] == "issued" and r["owed_to_me"] and not r["i_owe_this"]
    assert r["counterparty_name"] == "Ramesh Farmer" and r["counterparty_code"] == "FRM001"
    assert "gst_number" not in r and "dealer_mobile" not in r


def test_by_order_has_no_seller_name_but_still_a_direction():
    r = run("get_retailer_invoice_by_order", {"order_id": INV["00003"]["order_id"]})["data"]
    assert r["direction"] == "received" and r["counterparty_name"] is None and r["counterparty_type"] == "Sub-Dealer"
    r = run("get_retailer_invoice_by_order", {"order_id": INV["00007"]["order_id"]})["data"]
    assert r["direction"] == "issued" and r["counterparty_name"] == "Ramesh Farmer"


# ---- totals -----------------------------------------------------------------------------------------
def test_totals_per_supplier_and_overall_match_plain_sums():
    d = run("get_retailer_invoice_totals")["data"]
    book = F.RECEIVED
    assert d["invoices"]["count"] == 6
    assert d["invoices"]["invoiced"] == sum(r["total_amount"] for r in book)
    assert d["unpaid"] == {"count": 5, "outstanding": sum(r["balance_amount"] for r in book if unpaid(r))}
    assert d["past_due"]["amount"] == sum(r["balance_amount"] for r in book if past_due(r))
    assert d["past_due"]["oldest_days_overdue"] == 67 and d["past_due"]["not_yet_flagged_overdue"] == 1
    by = {g["dealer"]: g for g in d["by_counterparty"]["top_by_outstanding"]}
    for name in ("Sunrise Dealer", "Hill Sub-Dealer"):
        mine = [r for r in book if r["seller_name"] == name]
        assert by[name]["outstanding"] == sum(r["balance_amount"] for r in mine if unpaid(r))
        assert by[name]["past_due_amount"] == sum(r["balance_amount"] for r in mine if past_due(r))
    assert d["by_counterparty"]["most_outstanding"]["dealer"] == "Sunrise Dealer"
    assert d["avg_days_to_pay"] == 9.0


def test_totals_with_dates_and_compare():
    out = run("get_retailer_invoice_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30",
                                              "compare_from": "2026-09-01", "compare_to": "2026-10-31"})
    d = out["data"]
    inside = lambda r, a, b: a <= r["invoice_date"] <= b
    now = [r for r in F.RECEIVED if inside(r, "2026-11-01", "2026-11-30")]
    before = [r for r in F.RECEIVED if inside(r, "2026-09-01", "2026-10-31")]
    assert d["invoices"]["count"] == len(now)
    assert d["compare"]["invoiced"] == {"now": sum(r["total_amount"] for r in now),
                                        "before": sum(r["total_amount"] for r in before),
                                        "change_pct": round((sum(r["total_amount"] for r in now) - sum(r["total_amount"] for r in before))
                                                            * 100 / sum(r["total_amount"] for r in before), 1)}
    assert out["note"]["earlier_scan"]["complete"]


def test_totals_needs_both_compare_dates():
    out = run("get_retailer_invoice_totals", {"compare_from": "2026-09-01"})
    assert out["ok"] is False


def test_scan_reads_every_page_and_says_when_capped():
    book = [dict(F.RECEIVED[2], invoice_id=f"x{i}", invoice_number=f"INV-9-{i:05d}") for i in range(230)]

    def handler(request):
        q = dict(request.url.params)
        if request.url.path.endswith("/orders/invoices/list"):
            rows = F.list_invoices(q, book)
            skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
            return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})
        return F.backend(request)

    out = run("get_retailer_invoice_totals", handler=handler)
    assert out["data"]["invoices"]["count"] == 230 and out["note"]["scan"]["complete"]
    with mock.patch("tools.retailer.invoices.scan.MAX_PAGES", 2):
        out = run("get_retailer_invoice_totals", handler=handler)
    assert out["note"]["scan"]["complete"] is False and "partial" in out["note"]["scan"]["warning"]


def test_scan_tolerates_a_reply_with_no_rows_or_odd_shape():
    for body in ({"data": []}, {"data": None, "total": 0}, {"data": {"oops": 1}}, {}):
        out = run("get_retailer_invoice_totals", handler=lambda r, b=body: httpx.Response(200, json=b))
        assert out["ok"] and out["data"]["invoices"]["count"] == 0 and out["data"]["unpaid"]["outstanding"] == 0


# ---- the money position -------------------------------------------------------------------------------
def test_account_position_adds_invoices_debit_notes_credit_and_farmer_receivables():
    d = run("get_retailer_account_position")["data"]
    inv_out = sum(r["balance_amount"] for r in F.RECEIVED if unpaid(r))
    dn_out = sum(n["balance_amount"] for n in F.DEBIT_NOTES if n["status"] != "Paid")
    credit = sum(n["total_amount"] for n in F.CREDIT_NOTES if n["status"] == "Issued")
    assert d["i_owe"]["invoices_outstanding"] == inv_out == 16300.0
    assert d["i_owe"]["invoices_past_due"] == sum(r["balance_amount"] for r in F.RECEIVED if past_due(r)) == 10500.0
    assert d["i_owe"]["debit_notes_outstanding"] == dn_out == 2100.0
    assert d["i_owe"]["total_payable"] == inv_out + dn_out
    assert d["unspent_credit_notes"] == {"count": 2, "value": credit, "note": d["unspent_credit_notes"]["note"]}
    assert d["payable_after_unspent_credit"] == inv_out + dn_out - credit
    assert d["owed_to_me_by_farmers"] == F.RECEIVABLES


def test_account_position_survives_failing_analytics():
    def handler(request):
        if request.url.path.endswith("/analytics"):
            return httpx.Response(500, json={"detail": "boom"})
        return F.backend(request)

    out = run("get_retailer_account_position", handler=handler)
    assert out["ok"] and out["data"]["owed_to_me_by_farmers"] is None and "analytics" in out["note"]["warning"]


# ---- credit notes -----------------------------------------------------------------------------------
def test_credit_note_summary_adds_status_split():
    d = run("get_retailer_credit_note_summary")["data"]
    assert d["total_count"] == 4 and d["total_value"] == 3000.0
    assert d["by_status"]["Issued"] == {"count": 2, "value": 800.0}
    assert d["active_count"] == 3 and d["active_value"] == 2300.0
    assert d["available_value"] == 800.0 and d["available_count"] == 2


def test_credit_note_list_names_the_issuer_and_flags_available():
    _, reqs = seen("list_retailer_credit_notes")
    assert reqs[0].url.params["limit"] == "25" and "view" not in reqs[0].url.params
    out = run("list_retailer_credit_notes")
    by = {r["credit_note_number"][-5:]: r for r in out["data"]}
    assert by["00001"]["counterparty_name"] == "Sunrise Dealer" and by["00001"]["is_available"]
    assert by["00004"]["counterparty_type"] == "Sub-Dealer" and by["00004"]["direction"] == "received"
    assert by["00002"]["status_label"] == "Approved" and not by["00002"]["is_available"] and by["00002"]["days_to_apply"] == 2
    t = out["note"]["page_totals"]
    assert t["available_value"] == 800.0 and t["by_status"]["Cancelled"]["count"] == 1


def test_credit_note_search_reads_all_and_filters():
    out = run("list_retailer_credit_notes", {"search": "wrong product"})
    assert [r["credit_note_number"][-5:] for r in out["data"]] == ["00002"] and out["note"]["rows_total"] == 1
    out = run("list_retailer_credit_notes", {"search": "hill"})
    assert sorted(r["credit_note_number"][-5:] for r in out["data"]) == ["00003", "00004"]


def test_credit_note_detail_and_by_return():
    n = F.CREDIT_NOTES[0]
    d = run("get_retailer_credit_note", {"credit_note_id": n["credit_note_id"]})["data"]
    assert d["direction"] == "received" and d["counterparty_name"] == "Sunrise Dealer" and d["item_count"] == 1
    d = run("get_retailer_credit_note_by_return", {"return_id": n["return_id"]})["data"]
    assert d["credit_note_number"] == n["credit_note_number"]
    assert run("get_retailer_credit_note_by_return", {"return_id": "none"})["data"] in (None, {}, [])


# ---- debit notes ------------------------------------------------------------------------------------
def test_debit_note_summary_is_worked_out_because_the_backend_answers_zero():
    d = run("get_retailer_debit_note_summary")["data"]
    assert d["total_count"] == 4 and d["total_value"] == 2800.0
    assert d["unpaid_count"] == 3 and d["outstanding_value"] == 2100.0 and d["paid_value"] == 700.0
    assert d["by_status"]["Paid"] == {"count": 1, "value": 300.0}


def test_debit_note_list_flags_and_unpaid_filter():
    out = run("list_retailer_debit_notes")
    by = {r["debit_note_number"][-5:]: r for r in out["data"]}
    assert by["00002"]["is_unpaid"] and by["00002"]["paid_pct"] == 40.0 and by["00002"]["payment_modes"] == ["UPI"]
    assert by["00002"]["counterparty_name"] == "Sunrise Dealer" and by["00003"]["counterparty_type"] == "Sub-Dealer"
    assert out["note"]["page_totals"]["outstanding"] == 2100.0
    out = run("list_retailer_debit_notes", {"unpaid_only": True})
    assert sorted(r["debit_note_number"][-5:] for r in out["data"]) == ["00001", "00002", "00004"]
    out = run("list_retailer_debit_notes", {"search": "freight"})
    assert [r["debit_note_number"][-5:] for r in out["data"]] == ["00003"]


def test_debit_notes_for_one_invoice_have_no_parent_type_but_still_a_direction():
    out = run("list_retailer_debit_notes", {"invoice_id": "INV-2026-00002"})
    assert len(out["data"]) == 2 and all(r["direction"] == "received" for r in out["data"])
    assert all(r["counterparty_name"] == "Sunrise Dealer" for r in out["data"])


def test_debit_note_detail():
    n = F.DEBIT_NOTES[1]
    d = run("get_retailer_debit_note", {"debit_note_id": n["debit_note_id"]})["data"]
    assert d["is_unpaid"] and d["balance_amount"] == 600.0 and d["payment_count"] == 1
    assert d["last_payment_on"] == "2026-11-18" and d["direction"] == "received"


def test_tools_tolerate_odd_replies():
    from tests.helpers import BY_NAME
    names = [n for n in BY_NAME if n.endswith(("_summary",)) or "_invoice" in n or "credit_note" in n or "debit_note" in n]
    for name in [n for n in names if "retailer" in n]:
        spec = BY_NAME[name].args_schema.model_json_schema().get("properties", {})
        args = {k: "x" for k, v in spec.items() if k.endswith("_id")}
        for body in ([], None, {"data": "x"}):
            invoke(name, args, lambda r, b=body: httpx.Response(200, json=b), CTX)
