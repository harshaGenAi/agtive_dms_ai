"""Ask the partner invoice tools (PRT004) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_order_questions.py: the real tool runs against a fake backend with made-up data, the true answer
is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL,
GAP or WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from unittest import mock

import pytest

from tests.fixtures.partner import invoices as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY = F.TODAY
INV = F.INVOICES


def question(qid: str, text: str, expected: str):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, tool: str, **args) -> dict:
        self.calls.append(tool)
        with mock.patch.object(order_metrics, "_today", return_value=TODAY):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


# ---- the truth, from the data, without any tool code -------------------------------------------------
d = date.fromisoformat
unpaid = lambda r: r["balance_amount"] > 0.005
past_due = lambda r: unpaid(r) and d(r["due_date"]) < TODAY
nums = lambda rows: sorted(r["invoice_number"][-5:] for r in rows)
short = lambda out: sorted(r["invoice_number"][-5:] for r in out["data"])
total = lambda out: out["note"]["rows_total"]
rows = lambda out: out["data"]
approx = lambda a, b: abs(a - b) < 0.06


# =================================== A. counts ===================================
@question("A1", "How many invoices do I have?", VALID)
def a1(ask):
    n = ask("get_invoice_summary")["data"]["total"]
    return (VALID, str(n)) if n == len(INV) else (WRONG, n)


@question("A2", "How many invoices are paid, partially paid, issued, overdue?", VALID)
def a2(ask):
    s, c = ask("get_invoice_summary")["data"], Counter(r["status"] for r in INV)
    ok = (s["paid"], s["partial_paid"], s["issue"], s["over_due"]) == (c["paid"], c["partial_paid"], c["issue"], c["over_due"])
    return (VALID, "counts by status") if ok else (WRONG, s)


@question("A3", "How many invoices are still unpaid?", VALID)
def a3(ask):
    n = ask("get_invoice_summary")["data"]["unpaid"]
    t = len([r for r in INV if r["status"] != "paid"])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A4", "What share of my invoices are paid?", VALID)
def a4(ask):
    p = ask("get_invoice_summary")["data"]["paid_pct"]
    t = round(len([r for r in INV if r["status"] == "paid"]) * 100 / len(INV), 1)
    return (VALID, f"{p}%") if p == t else (WRONG, f"{p} vs {t}")


@question("A5", "How many invoices were raised in November?", VALID)
def a5(ask):
    n = ask("get_invoice_summary", date_from="2026-11-01", date_to="2026-11-30")["data"]["total"]
    t = len([r for r in INV if "2026-11-01" <= r["invoice_date"] <= "2026-11-30"])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A6", "How many invoices are overdue right now, counted by the due date?", VALID)
def a6(ask):
    n = ask("get_invoice_totals")["data"]["past_due"]["count"]
    flagged = ask("get_invoice_summary")["data"]["over_due"]
    t = len([r for r in INV if past_due(r)])
    if n != t:
        return WRONG, f"{n} vs {t}"
    return VALID, f"{n} by due date; the backend's flag says {flagged} (it flags once a day)"


# =================================== B. finding invoices ===================================
@question("B1", "Show invoices for dealer Kisan Mart.", VALID)
def b1(ask):
    out = ask("list_invoices", dealer_id="Kisan Mart", limit=100)
    t = [r for r in INV if r["dealer_name"] == "Kisan Mart"]
    return (VALID, f"{nums(t)}") if short(out) == nums(t) and total(out) == len(t) else (WRONG, short(out))


@question("B2", "Show my overdue invoices.", VALID)
def b2(ask):
    out = ask("list_invoices", past_due_only=True, limit=100)
    t = [r for r in INV if past_due(r)]
    return (VALID, f"{nums(t)}, including one the backend has not yet flagged") if short(out) == nums(t) and total(out) == len(t) else (WRONG, short(out))


@question("B3", "Show unpaid invoices.", VALID)
def b3(ask):
    out = ask("list_invoices", unpaid_only=True, limit=100)
    t = [r for r in INV if unpaid(r)]
    return (VALID, f"{nums(t)}") if short(out) == nums(t) else (WRONG, short(out))


@question("B4", "Show invoices paid by cheque.", VALID)
def b4(ask):
    out = ask("list_invoices", payment_mode="Cheque", limit=100)
    t = [r for r in INV if any(p["payment_mode"] == "Cheque" for p in r["payments"])]
    return (VALID, f"{nums(t)}") if short(out) == nums(t) else (WRONG, short(out))


@question("B5", "Show invoices raised in November.", VALID)
def b5(ask):
    out = ask("list_invoices", date_from="2026-11-01", date_to="2026-11-30", limit=100)
    t = [r for r in INV if "2026-11-01" <= r["invoice_date"] <= "2026-11-30"]
    return (VALID, f"{nums(t)}") if short(out) == nums(t) else (WRONG, short(out))


@question("B6", "Find invoice INV-2026-00004.", VALID)
def b6(ask):
    out = ask("list_invoices", search="00004")
    return (VALID, "found by number") if short(out) == ["00004"] else (WRONG, short(out))


@question("B7", "Which invoice belongs to order SO-2026-00004?", VALID)
def b7(ask):
    d_ = ask("get_invoice_by_order", order_id=INV[3]["order_id"])["data"]
    return (VALID, d_["invoice_number"]) if d_["invoice_number"] == "INV-2026-00004" and d_["order_number"] == "SO-2026-00004" else (WRONG, d_)


@question("B8", "Which unpaid invoices are the biggest?", VALID)
def b8(ask):
    out = ask("list_invoices", unpaid_only=True, sort_by="balance_amount", sort_dir="desc", limit=3)
    t = [r["invoice_number"][-5:] for r in sorted([r for r in INV if unpaid(r)], key=lambda r: -r["balance_amount"])[:3]]
    got = [r["invoice_number"][-5:] for r in rows(out)]
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("B9", "Which unpaid invoices are due in the next 10 days?", PARTIAL)
def b9(ask):
    out = ask("list_invoices", unpaid_only=True, sort_by="due_date", sort_dir="asc", limit=100)
    got = sorted(r["invoice_number"][-5:] for r in rows(out) if r["days_to_due"] is not None and r["days_to_due"] <= 10)
    t = nums([r for r in INV if unpaid(r) and 0 <= (d(r["due_date"]) - TODAY).days <= 10])
    if got != t:
        return WRONG, f"{got} vs {t}"
    return PARTIAL, "right, but there is no due-date filter: the model reads days_to_due on every unpaid invoice (one page of at most 100)"


# =================================== C. one invoice ===================================
@question("C1", "What is on invoice INV-2026-00006?", VALID)
def c1(ask):
    x = ask("get_invoice", invoice_id=INV[5]["invoice_id"])["data"]
    ok = x["total_amount"] == 4000.0 and x["items"][0]["product_name"] == "Urea" and x["status"] == "over_due"
    return (VALID, "amounts, lines, status") if ok else (WRONG, x)


@question("C2", "How much has been paid on invoice INV-2026-00006 and what is left?", VALID)
def c2(ask):
    x = ask("get_invoice", invoice_id=INV[5]["invoice_id"])["data"]
    ok = (x["paid_amount"], x["credited_amount"], x["balance_amount"], x["paid_pct"]) == (1000.0, 1500.0, 1500.0, 62.5)
    return (VALID, "1000 paid, 1500 credited, 1500 left (62.5% settled)") if ok else (WRONG, x)


@question("C3", "How was invoice INV-2026-00007 paid?", VALID)
def c3(ask):
    x = ask("get_invoice", invoice_id=INV[6]["invoice_id"])["data"]
    ok = x["payment_modes"] == ["Cash", "Cheque"] and [p["amount_paid"] for p in x["payments"]] == [1500.0, 1000.0]
    return (VALID, "cheque and cash, with the amounts and dates") if ok else (WRONG, x)


@question("C4", "How late is invoice INV-2026-00003?", VALID)
def c4(ask):
    x = ask("get_invoice", invoice_id=INV[2]["invoice_id"])["data"]
    t = (TODAY - d(INV[2]["due_date"])).days
    return (VALID, f"{x['days_overdue']} days, {x['aging_bucket']}") if x["days_overdue"] == t else (WRONG, f"{x['days_overdue']} vs {t}")


@question("C5", "Was a credit note used on invoice INV-2026-00006?", VALID)
def c5(ask):
    x = ask("get_invoice", invoice_id=INV[5]["invoice_id"])["data"]
    ok = [n["credit_note_number"] for n in x["credit_notes"]] == ["CN-2026-00002"] and x["credit_notes"][0]["amount"] == 1500.0
    return (VALID, "CN-2026-00002, 1500") if ok else (WRONG, x["credit_notes"])


@question("C6", "Was invoice INV-2026-00002 billed for fewer units than ordered?", VALID)
def c6(ask):
    x = ask("get_invoice", invoice_id=INV[1]["invoice_id"])["data"]
    ok = x["has_short_billing"] is True and (x["qty_ordered"], x["qty_billed"]) == (10.0, 8.0)
    return (VALID, "10 ordered, 8 billed") if ok else (WRONG, x)


@question("C7", "What credit limit and available credit does the dealer on invoice INV-2026-00004 have?", VALID)
def c7(ask):
    c = ask("get_invoice", invoice_id=INV[3]["invoice_id"])["data"]["credit_summary"]
    return (VALID, f"limit {c['overall_credit_limit']}, available {c['available_credit']}") if c["available_credit"] == 41000.0 else (WRONG, c)


# =================================== D. money ===================================
@question("D1", "How much is outstanding in total?", VALID)
def d1(ask):
    v = ask("get_invoice_totals")["data"]["unpaid"]["outstanding"]
    t = round(sum(r["balance_amount"] for r in INV if unpaid(r)), 2)
    return (VALID, f"{v}") if approx(v, t) else (WRONG, f"{v} vs {t}")


@question("D2", "How much is overdue?", VALID)
def d2(ask):
    v = ask("get_invoice_totals")["data"]["past_due"]["amount"]
    t = round(sum(r["balance_amount"] for r in INV if past_due(r)), 2)
    flagged = round(sum(r["balance_amount"] for r in INV if r["status"] == "over_due"), 2)
    if not approx(v, t):
        return WRONG, f"{v} vs {t}"
    return VALID, f"{v} by due date (the backend's flag alone would say {flagged})"


@question("D3", "How much did I invoice in November?", VALID)
def d3(ask):
    v = ask("get_invoice_totals", date_from="2026-11-01", date_to="2026-11-30")["data"]["invoices"]["invoiced"]
    t = round(sum(r["total_amount"] for r in INV if "2026-11-01" <= r["invoice_date"] <= "2026-11-30"), 2)
    return (VALID, f"{v}") if approx(v, t) else (WRONG, f"{v} vs {t}")


@question("D4", "How much has been collected in cash?", VALID)
def d4(ask):
    v = ask("get_invoice_totals")["data"]["invoices"]["paid_in_cash"]
    t = round(sum(r["paid_amount"] for r in INV), 2)
    return (VALID, f"{v}") if approx(v, t) else (WRONG, f"{v} vs {t}")


@question("D5", "What is my collection rate?", VALID)
def d5(ask):
    v = ask("get_invoice_totals")["data"]["invoices"]["collection_rate_pct"]
    t = round(sum(r["paid_amount"] + r["credited_amount"] for r in INV) * 100 / sum(r["total_amount"] for r in INV), 1)
    return (VALID, f"{v}% (cash and credit notes together; the analytics' own rate counts cash only)") if abs(v - t) < 0.06 else (WRONG, f"{v} vs {t}")


@question("D6", "How old is what is outstanding?", VALID)
def d6(ask):
    got = {a["bucket"]: a["outstanding"] for a in ask("get_invoice_totals")["data"]["aging"]}
    t = Counter()
    for r in INV:
        if unpaid(r):
            days = (TODAY - d(r["due_date"])).days
            t["Not yet due" if days <= 0 else "1-30 days" if days <= 30 else "31-60 days" if days <= 60 else "61-90 days" if days <= 90 else "90+ days"] += r["balance_amount"]
    ok = all(approx(got[b], t.get(b, 0.0)) for b in got)
    return (VALID, f"{got}") if ok else (WRONG, f"{got} vs {dict(t)}")


@question("D7", "Which dealer owes me the most?", VALID)
def d7(ask):
    got = ask("get_invoice_totals")["data"]["by_dealer"]["most_outstanding"]
    owed = Counter()
    for r in INV:
        if unpaid(r):
            owed[r["dealer_name"]] += r["balance_amount"]
    name, amount = owed.most_common(1)[0]
    a = ask("get_invoice_analytics")["data"]["dealer_outstanding"][0]["dealer_name"]
    return (VALID, f"{name} owes {amount}") if got == {"dealer": name, "outstanding": round(amount, 2)} and a == name else (WRONG, f"{got} / {a}")


@question("D8", "How long do dealers take to pay?", VALID)
def d8(ask):
    got = ask("get_invoice_totals")["data"]["avg_days_to_pay"]
    spans = [(d(max(p["payment_date"] for p in r["payments"])) - d(r["invoice_date"])).days for r in INV if not unpaid(r) and r["payments"]]
    t = round(sum(spans) / len(spans), 1)
    return (VALID, f"{got} days over {len(spans)} paid invoices") if got == t else (WRONG, f"{got} vs {t}")


@question("D9", "How does invoicing this November compare with October?", VALID)
def d9(ask):
    c = ask("get_invoice_totals", date_from="2026-11-01", date_to="2026-11-30", compare_from="2026-10-01", compare_to="2026-10-31")["data"]["compare"]
    now = sum(r["total_amount"] for r in INV if "2026-11-01" <= r["invoice_date"] <= "2026-11-30")
    before = sum(r["total_amount"] for r in INV if "2026-10-01" <= r["invoice_date"] <= "2026-10-31")
    t = round((now - before) * 100 / before, 1)
    return (VALID, f"{t}% on value") if c["invoiced"]["change_pct"] == t else (WRONG, f"{c['invoiced']} vs {t}")


@question("D10", "What are my invoiced amounts by month?", VALID)
def d10(ask):
    got = {m["month"]: m["invoiced"] for m in ask("get_invoice_totals")["data"]["by_month"]}
    t: dict[str, float] = {}
    for r in INV:
        t[r["invoice_date"][:7]] = round(t.get(r["invoice_date"][:7], 0) + r["total_amount"], 2)
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("D11", "How much tax and discount are on my invoices?", VALID)
def d11(ask):
    s = ask("get_invoice_totals")["data"]["invoices"]
    ok = approx(s["tax"], round(sum(r["tax_amount"] for r in INV), 2)) and approx(s["discount"], round(sum(r["discount_amount"] for r in INV), 2))
    return (VALID, f"tax {s['tax']}, discount {s['discount']}") if ok else (WRONG, s)


@question("D12", "What are my receivables against payables?", VALID)
def d12(ask):
    r = ask("get_invoice_analytics")["data"]["receivables_vs_payables"]
    return (VALID, f"net {r['net_position']}") if r["receivables"] == 14000.0 and r["payables"] == 0.0 else (WRONG, r)


@question("D13", "Which payment modes do dealers use?", VALID)
def d13(ask):
    got = {m: v["payments"] for m, v in ask("get_invoice_totals")["data"]["by_payment_mode"].items()}
    t = Counter(p["payment_mode"] for r in INV for p in r["payments"])
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("D14", "How much is outstanding according to the analytics, and how does it compare with the overdue figure?", PARTIAL)
def d14(ask):
    a = ask("get_invoice_analytics")["data"]["summary"]
    totals = ask("get_invoice_totals")["data"]
    if not approx(a["outstanding_amount"], round(a["pending_amount"] + a["overdue_amount"], 2)):
        return WRONG, a
    # the analytics' overdue amount follows the backend flag, so it is lower than the real past-due amount until the nightly flag
    if a["overdue_amount"] >= totals["past_due"]["amount"]:
        return WRONG, "expected the flag-based overdue amount to be lower in this data"
    return PARTIAL, f"analytics says overdue {a['overdue_amount']}, the due-date figure is {totals['past_due']['amount']}: the two differ until the nightly flag runs, so use get_invoice_totals for exact overdue"


# =================================== E. credit notes ===================================
@question("E1", "How many credit notes are there?", VALID)
def e1(ask):
    s = ask("get_credit_note_summary")["data"]
    return (VALID, f"{s['total_count']} in all, {s['active_count']} not cancelled") if (s["total_count"], s["active_count"]) == (4, 3) else (WRONG, s)


@question("E2", "How much unspent credit is there?", VALID)
def e2(ask):
    s = ask("get_credit_note_summary")["data"]
    t = sum(n["total_amount"] for n in F.CREDIT_NOTES if n["status"] == "Issued")
    return (VALID, f"{s['available_value']} in {s['available_count']} notes") if s["available_value"] == t else (WRONG, f"{s['available_value']} vs {t}")


@question("E3", "Show credit notes for dealer Kisan Mart.", VALID)
def e3(ask):
    out = ask("list_credit_notes", search="Kisan Mart")
    t = sorted(n["credit_note_number"] for n in F.CREDIT_NOTES if n["dealer_name"] == "Kisan Mart")
    return (VALID, f"{t}") if sorted(r["credit_note_number"] for r in rows(out)) == t and total(out) == len(t) else (WRONG, rows(out))


@question("E4", "Which credit note was raised for return RET-2026-002?", VALID)
def e4(ask):
    note = ask("get_credit_note_by_return", return_id=F.CREDIT_NOTES[1]["return_id"])["data"]
    return (VALID, note["credit_note_number"]) if note["credit_note_number"] == "CN-2026-00002" else (WRONG, note)


@question("E5", "Which credit notes are still unspent?", VALID)
def e5(ask):
    out = ask("list_credit_notes", status="Issued")
    t = sorted(n["credit_note_number"] for n in F.CREDIT_NOTES if n["status"] == "Issued")
    return (VALID, f"{t}") if sorted(r["credit_note_number"] for r in rows(out)) == t and all(r["is_available"] for r in rows(out)) else (WRONG, rows(out))


@question("E6", "Can a credit note be used to pay invoice INV-2026-00006?", VALID)
def e6(ask):
    out = ask("list_available_credit_notes", invoice_id=INV[5]["invoice_id"])
    t = out["note"]["totals"]
    return (VALID, f"{t['usable_notes']} of {t['notes']} can be applied, worth {t['usable_value']}") if (t["usable_notes"], t["usable_value"]) == (1, 500.0) else (WRONG, t)


@question("E7", "What is on credit note CN-2026-00002?", VALID)
def e7(ask):
    n = ask("get_credit_note", credit_note_id=F.CREDIT_NOTES[1]["credit_note_id"])["data"]
    ok = (n["total_amount"], n["redeemed_invoice_number"], n["reason"]) == (1500.0, "INV-2026-00006", "Wrong product")
    return (VALID, "amount, invoice spent on, reason") if ok else (WRONG, n)


@question("E8", "How long do credit notes take to be applied, on average?", PARTIAL)
def e8(ask):
    got = [r["days_to_apply"] for r in rows(ask("list_credit_notes", limit=100)) if r["days_to_apply"] is not None]
    if got != [2]:
        return WRONG, got
    return PARTIAL, "each applied note has days_to_apply (2 here); the average over all notes is arithmetic the model does itself, there is no ready figure"


# =================================== F. debit notes ===================================
@question("F1", "How many debit notes are there?", VALID)
def f1(ask):
    s = ask("get_debit_note_summary")["data"]
    return (VALID, f"{s['total_count']}, by status {s['by_status']}") if s["total_count"] == 3 and set(s["by_status"]) == {"Issued", "Partially Paid", "Paid"} else (WRONG, s)


@question("F2", "How much is owed on debit notes?", VALID)
def f2(ask):
    v = ask("get_debit_note_summary")["data"]["outstanding_value"]
    t = round(sum(n["balance_amount"] for n in F.DEBIT_NOTES), 2)
    return (VALID, f"{v}") if v == t else (WRONG, f"{v} vs {t}")


@question("F3", "Show the debit notes on invoice INV-2026-00002.", VALID)
def f3(ask):
    out = ask("list_debit_notes", invoice_id="INV-2026-00002")
    return (VALID, "DN-2026-00001") if [r["debit_note_number"] for r in rows(out)] == ["DN-2026-00001"] else (WRONG, rows(out))


@question("F4", "Which debit notes are unpaid?", VALID)
def f4(ask):
    out = ask("list_debit_notes", unpaid_only=True)
    t = sorted(n["debit_note_number"] for n in F.DEBIT_NOTES if n["balance_amount"] > 0)
    return (VALID, f"{t}") if sorted(r["debit_note_number"] for r in rows(out)) == t else (WRONG, rows(out))


@question("F5", "What is on debit note DN-2026-00002, and has it been paid?", VALID)
def f5(ask):
    n = ask("get_debit_note", debit_note_id=F.DEBIT_NOTES[1]["debit_note_id"])["data"]
    ok = (n["status"], n["paid_amount"], n["balance_amount"], n["paid_pct"]) == ("Partially Paid", 400.0, 600.0, 40.0)
    return (VALID, "partly paid: 400 of 1000") if ok else (WRONG, n)


# =================================== G. audit ===================================
@question("G1", "Who recorded the payment on invoice INV-2026-00002?", VALID)
def g1(ask):
    out = ask("list_invoice_audit_logs", action="PAYMENT_RECORDED")
    hit = [r for r in rows(out) if r["document_number"] == "INV-2026-00002"]
    ok = len(hit) == 1 and hit[0]["performed_by"] == "Asha Rao" and hit[0]["amount"] == 500.0 and "example.com" not in json.dumps(out)
    return (VALID, "Asha Rao, 500, no email in the answer") if ok else (WRONG, hit)


@question("G2", "What changed on invoices, credit notes and debit notes in November?", VALID)
def g2(ask):
    out = ask("list_invoice_audit_logs", date_from="2026-11-01", date_to="2026-11-30")
    return (VALID, f"{total(out)} entries (the backend filters this one)") if total(out) == 4 else (WRONG, total(out))


@question("G3", "How many payments were recorded and for how much?", PARTIAL)
def g3(ask):
    t = ask("list_invoice_audit_logs", action="PAYMENT_RECORDED")["note"]["page_totals"]
    if (t["payments_recorded"], t["payments_recorded_amount"]) != (2, 1500.0):
        return WRONG, t
    return PARTIAL, "right for the entries on one page; the log has no totals and no month filter on the amount, so a long history needs paging"


# =================================== running ===================================
def run_all():
    results = []
    for qid, text, want, fn in QUESTIONS:
        ask = Ask()
        verdict, detail = fn(ask)
        results.append((qid, text, want, verdict, detail, ", ".join(dict.fromkeys(ask.calls))))
    return results


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 52
