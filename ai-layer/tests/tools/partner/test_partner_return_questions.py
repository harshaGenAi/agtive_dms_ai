"""Ask the partner purchase-return tools (PRT008) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true
answer is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID,
PARTIAL, GAP or WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import returns as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY = F.TODAY
RET = F.RETURNS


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


# ---- the truth, from the data, without any tool code -----------------------------------------------------
d = lambda s: date.fromisoformat(s[:10])
COUNTED = ("SUBMITTED", "APPROVED", "COMPLETED")
counted = [r for r in RET if r["status"] in COUNTED]
num = lambda rows: sorted(r["return_number"][-3:] for r in rows)
short = lambda out: sorted(r["return_number"][-3:] for r in out["data"])
total = lambda out: out["note"]["rows_total"]


def submitted_on(r) -> date:
    stamps = [h["changed_on"] for h in r["status_history"] if h["status"] == "SUBMITTED"]
    return d(stamps[-1]) if stamps else d(r["created_on"])


def waiting_days(r) -> int:
    return (TODAY - submitted_on(r)).days


NOV = ("2026-11-01", "2026-11-30")
in_nov = lambda r: NOV[0] <= r["created_on"][:10] <= NOV[1]


def totals(ask, **args) -> dict:
    return ask("get_return_totals", **args)["data"]


# =================================== A. counts and status ===================================
@question("A1", "How many returns have my dealers raised?", VALID)
def a1(ask):
    t = totals(ask)
    return (VALID, f"{t['returns']['count']} that went through; {t['not_counted']} not counted") if t["returns"]["count"] == len(counted) else (WRONG, t["returns"])


@question("A2", "How many returns are waiting for my approval?", VALID)
def a2(ask):
    n = totals(ask)["waiting_for_decision"]["count"]
    t = len([r for r in RET if r["status"] == "SUBMITTED"])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A3", "How many returns have I approved and how many rejected?", VALID)
def a3(ask):
    x = totals(ask)["decisions"]
    t = (len([r for r in RET if r["status"] in ("APPROVED", "COMPLETED")]), len([r for r in RET if r["status"] == "REJECTED"]))
    return (VALID, f"approved {x['approved']}, rejected {x['rejected']}") if (x["approved"], x["rejected"]) == t else (WRONG, x)


@question("A4", "How many approved returns are not yet completed?", VALID)
def a4(ask):
    x = totals(ask)["decisions"]
    t = [r for r in RET if r["status"] == "APPROVED"]
    return (VALID, f"{x['approved_not_completed']}, worth {x['approved_not_completed_value']}") if (x["approved_not_completed"], x["approved_not_completed_value"]) == (len(t), sum(r["total_amount"] for r in t)) else (WRONG, x)


@question("A5", "How many returns are in each status?", VALID)
def a5(ask):
    got = {s: v["returns"] for s, v in totals(ask)["by_status"].items()}
    t = Counter(r["status"] for r in RET)
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("A6", "What is my approval rate?", VALID)
def a6(ask):
    got = totals(ask)["decisions"]["approval_rate_pct"]
    approved, rejected = len([r for r in RET if r["status"] in ("APPROVED", "COMPLETED")]), len([r for r in RET if r["status"] == "REJECTED"])
    t = round(approved * 100 / (approved + rejected), 1)
    return (VALID, f"{got}% of the decided returns") if got == t else (WRONG, f"{got} vs {t}")


@question("A7", "How many returns were raised in November?", VALID)
def a7(ask):
    n = totals(ask, date_from=NOV[0], date_to=NOV[1])["returns"]["count"]
    t = len([r for r in counted if in_nov(r)])
    return (VALID, f"{n} (drafts, rejected and cancelled ones are not counted)") if n == t else (WRONG, f"{n} vs {t}")


@question("A8", "How many returns came in during the last 7 days?", VALID)
def a8(ask):
    out = ask("list_returns", date_from="2026-11-24", date_to="2026-12-01", limit=100)
    t = [r for r in RET if "2026-11-24" <= r["created_on"][:10] <= "2026-12-01"]
    return (VALID, f"{num(t)}") if short(out) == num(t) and total(out) == len(t) else (WRONG, short(out))


@question("A9", "How many returns are drafts, rejected or cancelled?", VALID)
def a9(ask):
    got = totals(ask)["not_counted"]
    t = {s: len([r for r in RET if r["status"] == s]) for s in ("DRAFT", "REJECTED", "CANCELLED")}
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


# =================================== B. finding returns ===================================
@question("B1", "Show the returns waiting for my approval.", VALID)
def b1(ask):
    out = ask("list_returns", status="SUBMITTED", limit=100)
    t = [r for r in RET if r["status"] == "SUBMITTED"]
    return (VALID, f"{num(t)}") if short(out) == num(t) and all(r["is_waiting_for_decision"] for r in out["data"]) else (WRONG, short(out))


@question("B2", "Which return has been waiting the longest?", VALID)
def b2(ask):
    out = ask("list_returns", status="SUBMITTED", sort_by="created_on", sort_dir="asc", limit=1)
    t = max([r for r in RET if r["status"] == "SUBMITTED"], key=waiting_days)
    row = out["data"][0]
    return (VALID, f"{row['return_number']}, {row['days_waiting']} days") if row["return_number"] == t["return_number"] and row["days_waiting"] == waiting_days(t) else (WRONG, row)


@question("B3", "Which returns have been waiting more than 10 days?", VALID)
def b3(ask):
    out = ask("list_returns", min_days_waiting=11, limit=100)
    t = [r for r in RET if r["status"] == "SUBMITTED" and waiting_days(r) >= 11]
    return (VALID, f"{num(t)}") if short(out) == num(t) and total(out) == len(t) else (WRONG, short(out))


@question("B4", "Show the damaged returns.", VALID)
def b4(ask):
    out = ask("list_returns", return_reason="DAMAGED", limit=100)
    t = [r for r in RET if r["return_reason"] == "DAMAGED"]
    return (VALID, f"{num(t)}") if short(out) == num(t) else (WRONG, short(out))


@question("B5", "Show the expired returns.", VALID)
def b5(ask):
    out = ask("list_returns", return_reason="EXPIRED", limit=100)
    t = [r for r in RET if r["return_reason"] == "EXPIRED"]
    return (VALID, f"{num(t)}") if short(out) == num(t) else (WRONG, short(out))


@question("B6", "Show the returns from dealer Sunrise Traders.", VALID)
def b6(ask):
    out = ask("list_returns", dealer="sunrise", limit=100)
    t = [r for r in RET if r["dealer_name"] == "Sunrise Traders"]
    return (VALID, f"{num(t)}") if short(out) == num(t) and total(out) == len(t) else (WRONG, short(out))


@question("B7", "Which returns contain Zinc?", VALID)
def b7(ask):
    out = ask("list_returns", product="zinc", limit=100)
    t = [r for r in RET if any(i["product_name"] == "Zinc" for i in r["items"])]
    return (VALID, f"{num(t)}") if short(out) == num(t) else (WRONG, short(out))


@question("B8", "Which returns asked for a replacement?", VALID)
def b8(ask):
    out = ask("list_returns", return_mode="REPLACEMENT", limit=100)
    t = [r for r in RET if r["return_mode"] == "REPLACEMENT"]
    return (VALID, f"{num(t)}") if short(out) == num(t) else (WRONG, short(out))


@question("B9", "Find return RET-2026-005.", VALID)
def b9(ask):
    out = ask("list_returns", search="005")
    return (VALID, "found by number") if short(out) == ["005"] else (WRONG, short(out))


@question("B10", "Which are my biggest returns by value?", VALID)
def b10(ask):
    out = ask("list_returns", sort_by="total_amount", sort_dir="desc", limit=3)
    t = [r["return_number"][-3:] for r in sorted(RET, key=lambda r: -r["total_amount"])[:3]]
    got = [r["return_number"][-3:] for r in out["data"]]
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("B11", "Show the rejected returns and why.", VALID)
def b11(ask):
    out = ask("list_returns", status="REJECTED")
    row = out["data"][0]
    return (VALID, f"{row['return_number']}: {row['rejection_reason']}") if short(out) == ["004"] and row["rejection_reason"] == "Not eligible" else (WRONG, row)


@question("B12", "Show the returns raised in November.", VALID)
def b12(ask):
    out = ask("list_returns", date_from=NOV[0], date_to=NOV[1], limit=100)
    t = [r for r in RET if in_nov(r)]
    return (VALID, f"{len(t)} returns, including the ones raised on 30 November") if short(out) == num(t) else (WRONG, f"{short(out)} vs {num(t)}")


# =================================== C. one return ===================================
@question("C1", "What is in return RET-2026-005?", VALID)
def c1(ask):
    x = ask("get_return", return_id=RET[4]["return_id"])["data"]
    ok = [(i["product_name"], i["quantity"]) for i in x["items"]] == [("DAP", 1.0), ("Zinc", 4.0)] and x["total_amount"] == 1700.0 and x["return_reason"] == "EXPIRED"
    return (VALID, "two lines, 1700, expired") if ok else (WRONG, x)


@question("C2", "Why was return RET-2026-004 rejected?", VALID)
def c2(ask):
    x = ask("get_return", return_id=RET[3]["return_id"])["data"]
    return (VALID, x["rejection_reason"]) if x["rejection_reason"] == "Not eligible" and x["decision"] == "REJECTED" else (WRONG, x)


@question("C3", "Who approved return RET-2026-001 and when?", VALID)
def c3(ask):
    x = ask("get_return", return_id=RET[0]["return_id"])["data"]
    return (VALID, f"{x['approved_by_name']} on {x['decided_on']}") if (x["approved_by_name"], x["decided_on"]) == ("Asha Rao", "2026-11-04") else (WRONG, x)


@question("C4", "How long did it take to decide return RET-2026-009?", VALID)
def c4(ask):
    x = ask("get_return", return_id=RET[8]["return_id"])["data"]
    t = (d("2026-11-27") - d("2026-11-25")).days
    return (VALID, f"{x['days_to_decision']} days") if x["days_to_decision"] == t else (WRONG, f"{x['days_to_decision']} vs {t}")


@question("C5", "Is there a credit note for return RET-2026-001?", VALID)
def c5(ask):
    x = ask("get_return", return_id=RET[0]["return_id"])["data"]
    return (VALID, f"{x['credit_note']['credit_note_number']}, {x['credit_note']['status_label']}") if x["has_credit_note"] and x["credit_note"]["credit_note_number"] == "CN-2026-00011" else (WRONG, x["credit_note"])


@question("C6", "Does return RET-2026-002 have photo evidence?", VALID)
def c6(ask):
    x = ask("get_return", return_id=RET[1]["return_id"])["data"]
    ok = x["has_evidence"] and [a["file_name"] for a in x["attachments"]] == ["a.jpg", "b.jpg"] and "files.example.com" not in json.dumps(x)
    return (VALID, "2 files, no link shown") if ok else (WRONG, x["attachments"])


@question("C7", "How bad is the damage on return RET-2026-007?", VALID)
def c7(ask):
    x = ask("get_return", return_id=RET[6]["return_id"])["data"]
    return (VALID, f"{x['highest_damage_severity']}, {x['damage_types']}") if x["highest_damage_severity"] == "CRITICAL" else (WRONG, x)


@question("C8", "How long has return RET-2026-003 been waiting?", VALID)
def c8(ask):
    x = ask("get_return", return_id=RET[2]["return_id"])["data"]
    return (VALID, f"{x['days_waiting']} days") if x["days_waiting"] == waiting_days(RET[2]) else (WRONG, f"{x['days_waiting']} vs {waiting_days(RET[2])}")


# =================================== D. money and totals ===================================
@question("D1", "How much value has been returned?", VALID)
def d1(ask):
    v = totals(ask)["returns"]["value"]
    t = sum(r["total_amount"] for r in counted)
    return (VALID, f"{v}") if v == t else (WRONG, f"{v} vs {t}")


@question("D2", "How many units have been returned?", VALID)
def d2(ask):
    v = totals(ask)["returns"]["units"]
    t = sum(r["total_quantity"] for r in counted)
    return (VALID, f"{v}") if v == t else (WRONG, f"{v} vs {t}")


@question("D3", "What is the value waiting for my decision?", VALID)
def d3(ask):
    v = totals(ask)["waiting_for_decision"]["value"]
    t = sum(r["total_amount"] for r in RET if r["status"] == "SUBMITTED")
    return (VALID, f"{v}") if v == t else (WRONG, f"{v} vs {t}")


@question("D4", "How much was returned for each reason?", VALID)
def d4(ask):
    got = {k: v["value"] for k, v in totals(ask)["by_reason"].items()}
    t: Counter = Counter()
    for r in counted:
        t[r["return_reason"]] += r["total_amount"]
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("D5", "What is the value of returns by month?", VALID)
def d5(ask):
    got = {m["month"]: m["value"] for m in totals(ask)["by_month"]}
    t: Counter = Counter()
    for r in counted:
        t[r["created_on"][:7]] += r["total_amount"]
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("D6", "What is the average value of a return?", VALID)
def d6(ask):
    v = totals(ask)["returns"]["avg_value"]
    t = round(sum(r["total_amount"] for r in counted) / len(counted), 2)
    return (VALID, f"{v}") if v == t else (WRONG, f"{v} vs {t}")


@question("D7", "How do returns in November compare with October?", VALID)
def d7(ask):
    c = totals(ask, date_from=NOV[0], date_to=NOV[1], compare_from="2026-10-01", compare_to="2026-10-31")["compare"]
    now = len([r for r in counted if in_nov(r)])
    before = len([r for r in counted if "2026-10-01" <= r["created_on"][:10] <= "2026-10-31"])
    return (VALID, f"{now} against {before}: {c['returns']['change_pct']}%") if c["returns"] == {"now": now, "before": before, "change_pct": round((now - before) * 100 / before, 1)} else (WRONG, c["returns"])


@question("D8", "How many returns have evidence photos?", VALID)
def d8(ask):
    x = totals(ask)["returns"]
    t = len([r for r in counted if r["attachments"]])
    return (VALID, f"{x['with_evidence']} of {x['count']} ({x['evidence_rate_pct']}%)") if x["with_evidence"] == t else (WRONG, x)


@question("D9", "How many units were returned as critical or high damage?", VALID)
def d9(ask):
    got = totals(ask)["by_damage_severity_units"]
    t: Counter = Counter()
    for r in counted:
        for i in r["items"]:
            if i["damage_severity"]:
                t[i["damage_severity"]] += i["quantity"]
    return (VALID, f"critical {got.get('CRITICAL')}, high {got.get('HIGH')}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


# =================================== E. dealers, products, orders ===================================
@question("E1", "Which dealer returns the most?", VALID)
def e1(ask):
    got = totals(ask)["by_dealer"]
    by: Counter = Counter()
    val: Counter = Counter()
    for r in counted:
        by[r["dealer_name"]] += 1
        val[r["dealer_name"]] += r["total_amount"]
    top = max(by, key=lambda n: (by[n], val[n]))
    return (VALID, f"{top} ({by[top]} returns, {val[top]})") if got["most_returns"] == {"dealer": top, "returns": by[top]} and got["top_by_value"][0]["dealer"] == top else (WRONG, got["most_returns"])


@question("E2", "Which dealer has the most returns waiting for me?", VALID)
def e2(ask):
    got = totals(ask)["by_dealer"]["most_waiting"]
    by = Counter(r["dealer_name"] for r in RET if r["status"] == "SUBMITTED")
    name, n = by.most_common(1)[0]
    return (VALID, f"{name}: {n}") if got == {"dealer": name, "waiting": n} else (WRONG, got)


@question("E3", "Which dealer has had the most returns rejected?", VALID)
def e3(ask):
    got = totals(ask)["by_dealer"]["most_rejected"]
    by = Counter(r["dealer_name"] for r in RET if r["status"] == "REJECTED")
    name, n = by.most_common(1)[0]
    return (VALID, f"{name}: {n}") if got == {"dealer": name, "rejected": n} else (WRONG, got)


@question("E4", "Which product is returned the most?", VALID)
def e4(ask):
    got = totals(ask)["by_product"]["top_by_units"]
    by: Counter = Counter()
    for r in counted:
        for i in r["items"]:
            by[i["product_name"]] += i["quantity"]
    name, units = by.most_common(1)[0]
    return (VALID, f"{name}: {units} units") if (got[0]["product"], got[0]["units"]) == (name, units) else (WRONG, got[0])


@question("E5", "How much Zinc has been returned and what is it worth?", VALID)
def e5(ask):
    m = totals(ask, product="zinc")["by_product"]["matching"]
    units = sum(i["quantity"] for r in counted for i in r["items"] if i["product_name"] == "Zinc")
    value = sum(i["total_amount"] for r in counted for i in r["items"] if i["product_name"] == "Zinc")
    return (VALID, f"{m[0]['units']} units, {m[0]['value']}") if len(m) == 1 and (m[0]["units"], m[0]["value"]) == (units, value) else (WRONG, m)


@question("E6", "Which product category is returned the most?", VALID)
def e6(ask):
    out = ask("get_my_returns_category_coverage")
    top = max(F.COVERAGE, key=lambda c: c["coverage_pct"])
    row = out["data"][0]
    return (VALID, f"{row['category']} at {row['coverage_pct']}% of units sold") if (row["category"], row["coverage_pct"], row["rank"]) == (top["category"], top["coverage_pct"], 1) else (WRONG, row)


@question("E7", "What is my overall return rate?", PARTIAL)
def e7(ask):
    t = ask("get_my_returns_category_coverage")["note"]["totals"]
    returned, sold = sum(c["returned_qty"] for c in F.COVERAGE), sum(c["sold_qty"] for c in F.COVERAGE)
    if t["overall_return_rate_pct"] != round(returned * 100 / sold, 1):
        return WRONG, t
    return PARTIAL, f"{t['overall_return_rate_pct']}% of units sold, over all time, but it counts drafts, rejected and cancelled returns and sales include cancelled orders (PR3), so it is not the rate of returns that went through"


@question("E8", "Which order has the most returns?", VALID)
def e8(ask):
    top = totals(ask)["by_order"]["top"][0]
    by: Counter = Counter(r["order_id"] for r in counted if r["order_id"])
    best = max(by, key=lambda o: (by[o], sum(r["total_amount"] for r in counted if r["order_id"] == o)))
    ok = top["order_id"] == best and top["returns"] == by[best] and top["order_number"] == "SO-2026-00002"
    return (VALID, f"{top['order_number']} with {top['returns']} returns") if ok else (WRONG, top)


@question("E9", "What share of my orders had a return?", VALID)
def e9(ask):
    x = totals(ask)["by_order"]
    t = round(len({r["order_id"] for r in counted if r["order_id"]}) * 100 / F.TOTAL_ORDERS, 1)
    return (VALID, f"{x['orders_with_returns']} of {x['orders_total']} orders: {x['return_rate_pct']}%") if x["return_rate_pct"] == t else (WRONG, f"{x['return_rate_pct']} vs {t}")


@question("E10", "How many returns have no order behind them?", VALID)
def e10(ask):
    n = totals(ask)["by_order"]["returns_without_an_order"]
    t = len([r for r in counted if not r["order_id"]])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


# =================================== F. audit ===================================
@question("F1", "What happened to return RET-2026-001?", VALID)
def f1(ask):
    rows = ask("get_return_audit_trail", return_id=RET[0]["return_id"])["data"]
    t = [a["action_type"] for a in sorted([a for a in F.AUDIT if a["return_number"] == "RET-2026-001"], key=lambda a: a["created_at"])]
    return (VALID, f"{[r['action_label'] for r in rows]}") if [r["action_type"] for r in rows] == t else (WRONG, [r["action_type"] for r in rows])


@question("F2", "Who approved return RET-2026-009?", VALID)
def f2(ask):
    rows = ask("list_return_audit_logs", return_number="009", action="APPROVED")["data"]
    ok = len(rows) == 1 and rows[0]["performed_by_name"] == "Ravi Patil" and "example.com" not in json.dumps(rows)
    return (VALID, "Ravi Patil, found by return number, no email shown") if ok else (WRONG, rows)


@question("F3", "How much stock has been deducted for returns?", VALID)
def f3(ask):
    out = ask("list_return_audit_logs", action="INVENTORY_DEDUCTED")
    t = sum(a["quantity"] for a in F.AUDIT if a["action_type"] == "INVENTORY_DEDUCTED")
    got = out["note"]["page_totals"]["units_deducted"]
    return (VALID, f"{got} units over {total(out)} entries") if got == t and out["note"]["scan"]["complete"] else (WRONG, f"{got} vs {t}")


@question("F4", "Which returns had stock moved in November?", VALID)
def f4(ask):
    out = ask("list_return_audit_logs", action="INVENTORY_DEDUCTED", date_from=NOV[0], date_to=NOV[1])
    t = sorted({a["return_number"] for a in F.AUDIT if a["action_type"] == "INVENTORY_DEDUCTED" and NOV[0] <= a["created_at"][:10] <= NOV[1]})
    return (VALID, f"{t}") if sorted({r["return_number"] for r in out["data"]}) == t else (WRONG, [r["return_number"] for r in out["data"]])


@question("F5", "Who has been acting on returns?", VALID)
def f5(ask):
    got = ask("list_return_audit_logs", limit=100)["note"]["page_totals"]["by_person"]
    t: Counter = Counter()
    for a in F.AUDIT:
        who = a["performed_by_name"]
        t[who["name"] if isinstance(who, dict) else who] += 1
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


# =================================== G. what the tools cannot answer ===================================
@question("G1", "How long, on average, between approving a return and completing it?", GAP)
def g1(ask):
    x = totals(ask)["decisions"]
    if "avg_days_to_complete" in x:
        return VALID, "available"
    done = ask("get_return", return_id=RET[0]["return_id"])["data"]
    return GAP, f"no average: the completed date is only in each return's status history (return 001: {done['days_in_current_status']} days in COMPLETED), so the model would have to open every completed return"


@question("G2", "Which dealers return mostly expired stock and which mostly damaged?", GAP)
def g2(ask):
    x = totals(ask)["by_dealer"]
    if "by_reason" in x["top_by_value"][0]:
        return VALID, "available"
    return GAP, "reason is grouped overall and dealers are grouped overall, not against each other: list_returns with dealer and return_reason together gives it one dealer at a time"


@question("G3", "What is each dealer's return rate against what they bought?", GAP)
def g3(ask):
    x = totals(ask)["by_dealer"]["top_by_value"][0]
    if "return_rate_pct" in x:
        return VALID, "available"
    return GAP, "returns per dealer are there but not what each dealer bought: the order totals are per partner, and the coverage route is per category, not per dealer"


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
    assert len(ids) == len(set(ids)) == 56
