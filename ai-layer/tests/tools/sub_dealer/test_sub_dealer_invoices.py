"""The sub-dealer invoice, credit-note and debit-note tools (SDL008): direction, counterparty, totals per side.

Each expected figure is worked out here from the fixture's rows with plain Python, not by the tool code.
"""
import json
from datetime import date
from unittest import mock

from app.session.context import UserContext
from tests.fixtures.sub_dealer import invoices as F
from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u1", org_id="11111111-2222-3333-4444-555555555555", org_type="SUB_DEALER",
                  allowed_modules={"SDL008"})
INV = {r["invoice_number"][-5:]: r for r in F.INVOICES}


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
mine = lambda direction: [r for r in F.INVOICES if (r["parent_type"] == "SUB_DEALER") == (direction == "issued")]


# ---- list_sub_dealer_invoices ---------------------------------------------------------------------------------
def test_list_sends_the_view_and_asks_for_25_rows():
    _, reqs = seen("list_sub_dealer_invoices", {"view": "received"})
    q = reqs[0].url.params
    assert q["view"] == "received" and q["limit"] == "25"


def test_received_rows_name_the_partner_and_say_i_owe():
    out = run("list_sub_dealer_invoices", {"view": "received"})
    assert nums(out) == ["00001", "00002", "00003"]
    for r in out["data"]:
        assert r["direction"] == "received" and r["counterparty_name"] == "Geetha Dealer" and r["counterparty_code"] == "DLR00001"


def test_issued_rows_name_the_retailer():
    out = run("list_sub_dealer_invoices", {"view": "issued"})
    got = {r["invoice_number"][-5:]: (r["direction"], r["counterparty_name"]) for r in out["data"]}
    assert got == {"00004": ("issued", "Sub One"), "00005": ("issued", "Sub Two"), "00006": ("issued", "Sub Two"),
                   "00007": ("issued", "Sub One")}


def test_with_no_view_both_sides_come_back_and_the_page_totals_split_them():
    out = run("list_sub_dealer_invoices")
    assert len(out["data"]) == 7
    t = out["note"]["page_totals"]
    assert t["by_direction"]["received"] == {"count": 3, "value": 23000.0}
    assert t["outstanding_by_direction"] == {"received": {"count": 2, "value": 11000.0}, "issued": {"count": 3, "value": 5300.0}}


def test_flags_follow_the_due_date_not_the_backend_flag():
    r = {k[-5:]: v for k, v in ((x["invoice_number"], x) for x in run("list_sub_dealer_invoices")["data"])}
    assert r["00004"]["is_past_due"] and r["00004"]["days_overdue"] == 11 and r["00004"]["status"] == "partial_paid"
    assert r["00003"]["is_unpaid"] and not r["00003"]["is_past_due"] and r["00003"]["days_to_due"] == 9
    assert not r["00001"]["is_unpaid"] and r["00001"]["days_to_pay"] == 9


def test_unpaid_only_and_past_due_only_read_every_page_and_filter():
    out = run("list_sub_dealer_invoices", {"view": "received", "past_due_only": True})
    assert nums(out) == ["00002"] and out["note"]["rows_total"] == 1
    out = run("list_sub_dealer_invoices", {"unpaid_only": True})
    assert nums(out) == sorted(r["invoice_number"][-5:] for r in F.INVOICES if unpaid(r))


def test_removed_fields_stay_out():
    row = run("list_sub_dealer_invoices")["data"][0]
    for gone in ("dealer_mobile", "gst_number", "billing_address", "dealer_name", "seller_name", "seller_type", "updated_at"):
        assert gone not in row


# ---- the single invoice --------------------------------------------------------------------------------
def test_detail_of_a_received_invoice_names_the_partner_and_says_i_owe_it():
    d = run("get_sub_dealer_invoice", {"invoice_id": INV["00002"]["invoice_id"]})["data"]
    assert d["direction"] == "received" and d["counterparty_name"] == "Geetha Dealer"
    assert d["i_owe_this"] is True and d["owed_to_me"] is False and d["balance_amount"] == 6000.0
    assert d["seller_info"] == {"name": "Geetha Dealer", "partner_code": None, "dealer_code": "DLR00001"}
    assert "gst_number" not in d["seller_info"]
    assert d["qty_ordered"] == 10 and d["line_count"] == 1 and "billing_address" not in d and "gst_number" not in d


def test_detail_of_an_issued_invoice_says_it_is_owed_to_me():
    d = run("get_sub_dealer_invoice", {"invoice_id": INV["00005"]["invoice_id"]})["data"]
    assert d["direction"] == "issued" and d["counterparty_name"] == "Sub Two"
    assert d["owed_to_me"] is True and d["i_owe_this"] is False and d["credited_amount"] == 1500.0


def test_by_order_flags_and_the_missing_seller_name_is_not_invented():
    d = run("get_sub_dealer_invoice_by_order", {"order_id": INV["00003"]["order_id"]})["data"]
    assert d["direction"] == "received" and d["counterparty_name"] is None and d["is_unpaid"]
    d = run("get_sub_dealer_invoice_by_order", {"order_id": INV["00006"]["order_id"]})["data"]
    assert d["direction"] == "issued" and d["counterparty_name"] == "Sub Two"


# ---- summary --------------------------------------------------------------------------------------------
def test_summary_counts_follow_the_view():
    d = run("get_sub_dealer_invoice_summary", {"view": "received"})["data"]
    assert (d["total"], d["issue"], d["paid"], d["over_due"], d["total_paid"]) == (3, 1, 1, 1, 12000.0)
    assert d["unpaid"] == 2 and d["paid_pct"] == 33.3
    d = run("get_sub_dealer_invoice_summary", {"view": "issued"})["data"]
    assert (d["total"], d["partial_paid"], d["unpaid"]) == (4, 1, 3)


# ---- totals ---------------------------------------------------------------------------------------------
def test_totals_work_out_each_side_and_the_position():
    d = run("get_sub_dealer_invoice_totals")["data"]
    rec, iss = d["received"], d["issued"]
    assert rec["invoices"]["count"] == 3 and rec["invoices"]["invoiced"] == 23000.0
    assert rec["unpaid"] == {"count": 2, "outstanding": 11000.0}
    assert rec["past_due"]["count"] == 1 and rec["past_due"]["amount"] == 6000.0 and rec["past_due"]["oldest_days_overdue"] == 46
    assert iss["unpaid"] == {"count": 3, "outstanding": 5300.0}
    assert iss["past_due"]["amount"] == 4500.0 and iss["past_due"]["oldest_days_overdue"] == 67
    assert iss["invoices"]["settled_by_credit_notes"] == 1500.0
    assert d["position"] == {"i_owe_my_supplier": 11000.0, "my_retailers_owe_me": 5300.0, "net_receivable": -5700.0,
                             "i_owe_past_due": 6000.0, "owed_to_me_past_due": 4500.0}


def test_totals_group_by_counterparty_not_by_me():
    d = run("get_sub_dealer_invoice_totals")["data"]
    assert [g["dealer"] for g in d["received"]["by_counterparty"]["top_by_outstanding"]] == ["Geetha Dealer"]
    top = d["issued"]["by_counterparty"]
    assert top["most_outstanding"] == {"dealer": "Sub Two", "outstanding": 3300.0}
    assert "by_dealer" not in d["issued"]


def test_totals_with_a_view_return_only_that_side_and_send_it():
    out, reqs = seen("get_sub_dealer_invoice_totals", {"view": "issued"})
    assert "received" not in out["data"] and "issued" in out["data"]
    assert all(r.url.params["view"] == "issued" for r in reqs)
    assert out["data"]["position"]["i_owe_my_supplier"] is None


def test_totals_compare_an_earlier_period_per_side():
    out = run("get_sub_dealer_invoice_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30",
                                        "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    c = out["data"]["compare"]
    assert c["received"]["invoiced"] == {"now": 15000.0, "before": 8000.0, "change_pct": 87.5}
    assert c["issued"]["invoices"] == {"now": 2, "before": 1, "change_pct": 100.0}
    assert run("get_sub_dealer_invoice_totals", {"compare_from": "2026-10-01"})["ok"] is False


# ---- available credit notes -------------------------------------------------------------------
def test_available_credit_notes_for_an_issued_invoice_and_refused_for_a_received_one():
    out = run("list_sub_dealer_available_credit_notes", {"invoice_id": INV["00004"]["invoice_id"]})
    assert out["ok"] and out["note"]["totals"]["usable_notes"] == 1
    assert run("list_sub_dealer_available_credit_notes", {"invoice_id": INV["00001"]["invoice_id"]})["ok"] is False


# ---- credit notes -----------------------------------------------------------------------------------------
def test_credit_note_list_defaults_to_received_and_names_the_issuer():
    out, reqs = seen("list_sub_dealer_credit_notes")
    assert reqs[0].url.params["view"] == "received" and reqs[0].url.params["limit"] == "25"
    assert sorted(n["credit_note_number"][-1] for n in out["data"]) == ["1", "2"]
    assert {n["counterparty_name"] for n in out["data"]} == {"Geetha Dealer"}
    assert out["note"]["page_totals"]["available_value"] == 500.0


def test_credit_notes_issued_name_the_retailer_and_search_reads_them_all():
    out = run("list_sub_dealer_credit_notes", {"view": "issued"})
    assert {n["counterparty_name"] for n in out["data"]} == {"Sub One", "Sub Two"}
    hit = run("list_sub_dealer_credit_notes", {"view": "issued", "search": "sub two"})
    assert sorted(n["credit_note_number"][-1] for n in hit["data"]) == ["4", "5"] and hit["note"]["rows_total"] == 2


def test_credit_note_summary_gives_both_sides_when_no_view_is_asked():
    d = run("get_sub_dealer_credit_note_summary")["data"]
    assert d["received"]["total_count"] == 2 and d["received"]["available_value"] == 500.0
    assert d["issued"]["total_count"] == 3 and d["issued"]["active_count"] == 2 and d["issued"]["by_status"]["Cancelled"]["value"] == 700.0
    one = run("get_sub_dealer_credit_note_summary", {"view": "issued"})["data"]
    assert one["total_count"] == 3 and "received" not in one


def test_credit_note_detail_and_by_return():
    n = run("get_sub_dealer_credit_note", {"credit_note_id": F.CREDIT_NOTES[3]["credit_note_id"]})["data"]
    assert n["direction"] == "issued" and n["counterparty_name"] == "Sub Two" and n["is_available"] and n["item_count"] == 1
    r = run("get_sub_dealer_credit_note_by_return", {"return_id": F.CREDIT_NOTES[1]["return_id"]})["data"]
    assert r["credit_note_number"] == "CN-2026-00002" and r["direction"] == "received" and r["days_to_apply"] == 2
    assert run("get_sub_dealer_credit_note_by_return", {"return_id": "none"})["data"] in (None, [], {})


# ---- debit notes --------------------------------------------------------------------------------------------
def test_debit_note_list_defaults_to_received_and_shows_what_i_owe():
    out = run("list_sub_dealer_debit_notes")
    t = out["note"]["page_totals"]
    assert [n["debit_note_number"][-1] for n in out["data"]] == ["1", "2"]
    assert t["outstanding"] == 1200.0 and t["paid"] == 400.0
    assert {n["counterparty_name"] for n in out["data"]} == {"Geetha Dealer"}
    assert out["data"][0]["status_label"] == "Pending Payment"


def test_debit_notes_unpaid_only_for_the_issued_side():
    out = run("list_sub_dealer_debit_notes", {"view": "issued", "unpaid_only": True})
    assert [n["debit_note_number"][-1] for n in out["data"]] == ["4"] and out["data"][0]["counterparty_name"] == "Sub Two"


def test_debit_notes_filtered_by_invoice_have_no_parent_type_so_the_view_decides_direction():
    out = run("list_sub_dealer_debit_notes", {"invoice_id": "INV-2026-00004", "view": "issued"})
    assert [n["direction"] for n in out["data"]] == ["issued"] and out["data"][0]["counterparty_name"] == "Sub One"
    out = run("list_sub_dealer_debit_notes", {"invoice_id": "INV-2026-00002"})
    assert {n["direction"] for n in out["data"]} == {"received"}


def test_debit_note_summary_gives_both_sides_and_works_out_what_is_owed():
    d = run("get_sub_dealer_debit_note_summary")["data"]
    assert d["received"]["total_count"] == 2 and d["received"]["outstanding_value"] == 1200.0 and d["received"]["unpaid_count"] == 2
    assert d["issued"]["total_count"] == 2 and d["issued"]["outstanding_value"] == 900.0 and d["issued"]["paid_value"] == 300.0


def test_debit_note_detail():
    n = run("get_sub_dealer_debit_note", {"debit_note_id": F.DEBIT_NOTES[1]["debit_note_id"]})["data"]
    assert n["direction"] == "received" and n["is_unpaid"] and n["paid_pct"] == 40.0 and n["payment_modes"] == ["UPI"]
    assert n["counterparty_name"] == "Geetha Dealer"


# ---- privacy and robustness -----------------------------------------------------------------------------------
def test_no_phone_gst_or_address_in_any_answer():
    outs = [run("list_sub_dealer_invoices"), run("get_sub_dealer_invoice", {"invoice_id": INV["00002"]["invoice_id"]}),
            run("get_sub_dealer_invoice_totals"), run("list_sub_dealer_credit_notes"), run("list_sub_dealer_debit_notes")]
    text = json.dumps(outs)
    for secret in ("9111111111", "36AAAAA0000A1Z5", "36PPPPP0000P1Z5", "Pune"):
        assert secret not in text


def test_a_backend_failure_comes_back_as_an_error_not_a_crash():
    bad = lambda request: __import__("httpx").Response(500, json={"detail": "boom"})
    for tool in ("get_sub_dealer_invoice_totals", "get_sub_dealer_credit_note_summary", "get_sub_dealer_debit_note_summary", "list_sub_dealer_invoices"):
        assert run(tool, {}, bad)["ok"] is False


def test_free_text_reasons_and_remarks_are_masked():
    import httpx

    def handler(request):
        resp = F.backend(request)
        body = json.loads(resp.content)
        text = "call 9876543210 or mail a.b@x.com"
        for row in body["data"] if isinstance(body["data"], list) else []:
            row["reason"], row["remarks"], row["particulars"] = text, text, text
        return httpx.Response(200, json=body)

    out = run("list_sub_dealer_credit_notes", {}, handler)
    dump = json.dumps(out)
    assert out["data"] and "9876543210" not in dump and "a.b@x.com" not in dump
    out = run("list_sub_dealer_debit_notes", {}, handler)
    assert "9876543210" not in json.dumps(out) and "a.b@x.com" not in json.dumps(out)


def test_both_roles_and_module_gate():
    from tools import REGISTRY
    mine = [t for t in REGISTRY if t.metadata.get("module") == "SDL008"]
    assert len(mine) == 13
    assert all(set(t.metadata["roles"]) == {"sub-dealer admin", "sub-dealer"} for t in mine)


def test_odd_shapes_do_not_raise():
    import httpx
    for body in (None, [], "text", {"data": None}, {"data": {"x": 1}}):
        h = lambda request, b=body: httpx.Response(200, json=b)
        for tool, args in (("get_sub_dealer_invoice_totals", {}), ("list_sub_dealer_invoices", {"unpaid_only": True}),
                           ("get_sub_dealer_credit_note_summary", {}), ("list_sub_dealer_debit_notes", {"search": "x"}),
                           ("get_sub_dealer_invoice", {"invoice_id": "1"})):
            run(tool, args, h)


def test_available_credit_note_reason_is_masked():
    import httpx
    from tests.fixtures.partner import invoices as P

    def handler(request):
        rows = [dict(r, reason="ring 9876543210") for r in P.AVAILABLE]
        return httpx.Response(200, json={"data": rows})

    out = run("list_sub_dealer_available_credit_notes", {"invoice_id": INV["00004"]["invoice_id"]}, handler)
    assert out["ok"] and "9876543210" not in json.dumps(out)

    from tests.fixtures.partner import invoices as P