"""Ask the partner dealer-network tools (PRT007) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true
answer is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID,
PARTIAL, GAP or WRONG (a bug: the test fails). A GAP here is often deliberate: a question whose answer would need a PAN, a
bank detail, an email or a phone number is not answered, on purpose. No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from unittest import mock

import pytest

from tests.fixtures.partner import network as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY = F.TODAY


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


# ---- the truth, from the data, without any tool code ---------------------------------------------------
visible = [d for d in F.DEALERS if d["status"] in ("active", "inactive")]          # what the network list shows
d_ = date.fromisoformat
codes = lambda rows: sorted(r["dealer_code"] if "dealer_code" in r else r["code"] for r in rows)
names = lambda rows: sorted(r["name"] for r in rows)
total = lambda out: out["note"]["rows_total"]
rows = lambda out: out["data"]
approx = lambda a, b: abs(a - b) < 0.06
PRIVATE = ("ABCDE0", "1234 5678", "24ABCDE", "HDFC", "50100123456789", "base64", "@example.com", "98000000", "Mill Road", "pan_number", "aadhar")


def has_private(out) -> list[str]:
    text = json.dumps(out)
    return [p for p in PRIVATE if p in text]


def silent_truth(days=30, inactive=False):
    since = TODAY - timedelta(days=days)
    placed: dict[str, list[date]] = {}
    for o in F.ORDERS:
        if o["order_status"] != "CANCELLED":
            placed.setdefault(o["dealer_id"], []).append(d_(o["created_at"][:10]))
    pool = [d for d in F.DEALERS if d["network_type"] == "Dealer" and (d["status"] == "active" or (inactive and d["status"] == "inactive"))]
    return [d for d in pool if not [x for x in placed.get(d["dealer_id"], []) if x > since]], pool


# =================================== A. counts and size ===================================
@question("A1", "How many dealers do I have?", VALID)
def a1(ask):
    n = ask("get_network_totals")["data"]["dealers"]["by_network_type"]["Dealer"]
    t = len([d for d in visible if d["network_type"] == "Dealer"])
    return (VALID, f"{n} dealers (active and inactive)") if n == t else (WRONG, f"{n} vs {t}")


@question("A2", "How many sub-dealers and retailers do I have?", VALID)
def a2(ask):
    by = ask("get_network_totals")["data"]["dealers"]["by_network_type"]
    t = Counter(d["network_type"] for d in visible)
    return (VALID, f"{by['Sub-Dealer']} sub-dealers, {by['Retailer']} retailers") if (by["Sub-Dealer"], by["Retailer"]) == (t["Sub-Dealer"], t["Retailer"]) else (WRONG, by)


@question("A3", "How big is my network?", VALID)
def a3(ask):
    s = ask("get_network_summary")["data"]
    t = len(F.DEALERS)
    listed = total(ask("list_dealers", limit=1))
    if s["network_entities"] != t:
        return WRONG, f"{s['network_entities']} vs {t}"
    return VALID, f"{t} linked entities in the summary (every status); the dealer list shows {listed} (active and inactive only)"


@question("A4", "How many dealers are active and how many inactive?", VALID)
def a4(ask):
    d = ask("get_network_totals")["data"]["dealers"]
    t = Counter(x["status"] for x in visible)
    return (VALID, f"{d['active']} active, {d['inactive']} inactive") if (d["active"], d["inactive"]) == (t["active"], t["inactive"]) else (WRONG, d)


@question("A5", "How many onboarding requests are waiting for approval?", VALID)
def a5(ask):
    n = total(ask("list_dealer_onboarding_requests", tab="under_review"))
    return (VALID, str(n)) if n == len(F.APPROVALS["under_review"]) else (WRONG, n)


@question("A6", "How many new dealers joined in the last 30 days?", VALID)
def a6(ask):
    n = ask("get_network_totals")["data"]["onboarding"]["new_last_30_days"]
    t = len([d for d in visible if (TODAY - d_(d["created_at"][:10])).days <= 30])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A7", "Which dealers were onboarded in November?", VALID)
def a7(ask):
    out = ask("list_dealers", date_from="2026-11-01", date_to="2026-11-30", limit=100)
    t = [d for d in visible if "2026-11-01" <= d["created_at"][:10] <= "2026-11-30"]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) and total(out) == len(t) else (WRONG, codes(rows(out)))


# =================================== B. finding dealers ===================================
@question("B1", "Show my inactive dealers.", VALID)
def b1(ask):
    out = ask("list_dealers", status="inactive", limit=100)
    t = [d for d in F.DEALERS if d["status"] == "inactive"]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) else (WRONG, codes(rows(out)))


@question("B2", "Show my dealers in Gujarat.", VALID)
def b2(ask):
    out = ask("list_dealers", state="Gujarat", limit=100)
    t = [d for d in visible if d["state"] == "Gujarat"]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) and total(out) == len(t) else (WRONG, codes(rows(out)))


@question("B3", "Show dealers in the North territory.", VALID)
def b3(ask):
    out = ask("list_dealers", territory="north", limit=100)
    t = [d for d in visible if d["tsm_territory"] == "North"]
    return (VALID, f"{codes(t)} (a partial, any-case name works)") if codes(rows(out)) == codes(t) else (WRONG, codes(rows(out)))


@question("B4", "Which dealers have no territory?", VALID)
def b4(ask):
    out = ask("list_dealers", unassigned=True, limit=100)
    t = [d for d in visible if d["territory_id"] is None]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) else (WRONG, codes(rows(out)))


@question("B5", "Which dealers have no credit limit?", VALID)
def b5(ask):
    out = ask("list_dealers", no_credit_limit=True, limit=100)
    t = [d for d in visible if not d["approved_credit_limit"]]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) and total(out) == len(t) else (WRONG, codes(rows(out)))


@question("B6", "Find the dealer Green Agro.", VALID)
def b6(ask):
    out = ask("list_dealers", search="Green Agro")
    r = rows(out)[0]
    return (VALID, f"{r['dealer_code']}, {r['status']}, {r['state']}") if names(rows(out)) == ["Green Agro"] and r["dealer_code"] == "DC001" else (WRONG, rows(out))


@question("B7", "Which dealers are high risk?", VALID)
def b7(ask):
    out = ask("list_dealers", risk_level="high", limit=100)
    t = [d for d in visible if (d["risk_level"] or "").lower() == "high"]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) else (WRONG, codes(rows(out)))


@question("B8", "Show my retailers.", VALID)
def b8(ask):
    out = ask("list_dealers", network_type="Retailer", limit=100)
    t = [d for d in visible if d["network_type"] == "Retailer"]
    return (VALID, f"{codes(t)}") if codes(rows(out)) == codes(t) else (WRONG, codes(rows(out)))


@question("B9", "Which sub-dealers belong to Sunrise Traders?", PARTIAL)
def b9(ask):
    out = ask("list_dealers", network_type="Sub-Dealer", limit=100)
    got = codes(r for r in rows(out) if r["parent_name"] == "Sunrise Traders")
    t = codes(d for d in visible if d["network_type"] == "Sub-Dealer" and d["parent_name"] == "Sunrise Traders")
    if got != t:
        return WRONG, f"{got} vs {t}"
    return PARTIAL, "right, but there is no filter by parent: the model reads parent_name on every sub-dealer (one page of at most 100)"


@question("B10", "Which dealers joined most recently?", VALID)
def b10(ask):
    first = rows(ask("list_dealers", limit=3))
    t = [d["dealer_code"] for d in sorted(visible, key=lambda d: d["created_at"], reverse=True)[:3]]
    return (VALID, f"{t}, newest first by default") if [r["dealer_code"] for r in first] == t else (WRONG, [r["dealer_code"] for r in first])


# =================================== C. credit ===================================
@question("C1", "How much credit have I approved in total?", VALID)
def c1(ask):
    v = ask("get_network_totals")["data"]["credit"]["total_approved_limit"]
    t = round(sum(d["approved_credit_limit"] for d in visible), 2)
    return (VALID, f"{v}") if approx(v, t) else (WRONG, f"{v} vs {t}")


@question("C2", "What is the average credit limit?", VALID)
def c2(ask):
    v = ask("get_network_totals")["data"]["credit"]["avg_approved_limit"]
    limits = [d["approved_credit_limit"] for d in visible if d["approved_credit_limit"]]
    return (VALID, f"{v}, over the {len(limits)} dealers that have one") if approx(v, sum(limits) / len(limits)) else (WRONG, v)


@question("C3", "Which dealers have the biggest credit limits?", VALID)
def c3(ask):
    got = [x["dealer"] for x in ask("get_network_totals")["data"]["credit"]["largest_limits"]]
    t = [d["name"] for d in sorted(visible, key=lambda d: -d["approved_credit_limit"])[:5]]
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("C4", "How many dealers have no credit limit?", VALID)
def c4(ask):
    n = ask("get_network_totals")["data"]["credit"]["without_limit"]
    t = len([d for d in visible if not d["approved_credit_limit"]])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("C5", "How many dealers are at each risk level?", VALID)
def c5(ask):
    got = ask("get_network_totals")["data"]["credit"]["by_risk_level"]
    t = Counter(d["risk_level"] or "Not set" for d in visible)
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("C6", "What is Green Agro's credit limit?", VALID)
def c6(ask):
    r = rows(ask("list_dealers", search="Green Agro"))[0]
    return (VALID, f"approved {r['approved_credit_limit']}, recommended {r['recommended_credit_limit']}") if (r["approved_credit_limit"], r["recommended_credit_limit"]) == (100000.0, 120000.0) else (WRONG, r)


@question("C7", "Which dealers have a recommended limit higher than the approved one?", PARTIAL)
def c7(ask):
    got = codes(r for r in rows(ask("list_dealers", limit=100)) if (r["recommended_credit_limit"] or 0) > (r["approved_credit_limit"] or 0))
    t = codes(d for d in visible if (d["recommended_credit_limit"] or 0) > (d["approved_credit_limit"] or 0))
    return (PARTIAL, "right, but the model compares the two limits on every row itself (one page of at most 100)") if got == t else (WRONG, f"{got} vs {t}")


@question("C8", "What is Sunrise Traders' credit period?", VALID)
def c8(ask):
    r = rows(ask("list_dealers", search="Sunrise"))[0]
    return (VALID, f"{r['credit_period']} days") if r["credit_period"] == "45" else (WRONG, r["credit_period"])


# =================================== D. geography and territory ===================================
@question("D1", "How many dealers are there in each state?", VALID)
def d1(ask):
    got = ask("get_network_totals")["data"]["geography"]["by_state"]
    t = Counter(d["state"] for d in visible)
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("D2", "Which state has the most of my network?", VALID)
def d2(ask):
    top = ask("get_network_state_distribution")["data"]["top_state"]
    approved = [d for d in F.DEALERS if d["status"] == "active"]
    state, n = Counter(d["state"] for d in approved).most_common(1)[0]
    return (VALID, f"{state}, {n} approved entities") if top == {"state_name": state, "total_count": n} else (WRONG, f"{top} vs {state} {n}")


@question("D3", "Which dealers are in Gujarat?", VALID)
def d3(ask):
    out = ask("list_network_entities_in_state", network_type="Dealer", state_name="Gujarat")
    t = [d for d in F.DEALERS if d["state"] == "Gujarat" and d["network_type"] == "Dealer" and d["status"] == "active"]
    return (VALID, f"{codes(t)}") if codes(out["data"]["rows"]) == codes(t) and not has_private(out) else (WRONG, codes(out["data"]["rows"]))


@question("D4", "How many dealers are there in each territory?", VALID)
def d4(ask):
    got = ask("get_network_totals")["data"]["territory"]["by_territory"]
    t = Counter(d["tsm_territory"] for d in visible if d["tsm_territory"])
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("D5", "Which territory has the most dealers?", VALID)
def d5(ask):
    got = next(iter(ask("get_network_totals")["data"]["territory"]["by_territory"].items()))
    t = Counter(d["tsm_territory"] for d in visible if d["tsm_territory"]).most_common(1)[0]
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("D6", "In how many states is my network present?", VALID)
def d6(ask):
    n = ask("get_network_state_distribution")["data"]["summary"]["states_with_network"]
    t = len({d["state"] for d in F.DEALERS if d["status"] == "active"})
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


# =================================== E. activity: who orders ===================================
@question("E1", "Which dealers have not ordered in the last 30 days?", VALID)
def e1(ask):
    out = ask("list_dealers_without_orders")
    t, _ = silent_truth(30)
    return (VALID, f"{codes(t)}, never-ordered ones first") if codes(rows(out)) == codes(t) else (WRONG, codes(rows(out)))


@question("E2", "Which dealers have never ordered?", VALID)
def e2(ask):
    got = codes(r for r in rows(ask("list_dealers_without_orders", days=365)) if r["never_ordered"])
    placed = {o["dealer_id"] for o in F.ORDERS if o["order_status"] != "CANCELLED"}
    t = codes(d for d in F.DEALERS if d["network_type"] == "Dealer" and d["status"] == "active" and d["dealer_id"] not in placed)
    return (VALID, f"{t} (a cancelled order does not count)") if got == t else (WRONG, f"{got} vs {t}")


@question("E3", "When did Sunrise Traders last order?", PARTIAL)
def e3(ask):
    r = next(x for x in rows(ask("list_dealers_without_orders")) if x["name"] == "Sunrise Traders")
    if (r["last_order_on"], r["days_since_last_order"]) != ("2026-09-15", 77):
        return WRONG, r
    return PARTIAL, "right for a dealer that has gone quiet; a dealer that ordered recently is not in this list, and its last order comes from list_orders"


@question("E4", "How many of my dealers ordered in the last 30 days?", VALID)
def e4(ask):
    n = ask("list_dealers_without_orders")["note"]["ordered_recently"]
    t, pool = silent_truth(30)
    return (VALID, f"{n} of {len(pool)}") if n == len(pool) - len(t) else (WRONG, f"{n} vs {len(pool) - len(t)}")


@question("E5", "What share of my dealers have gone quiet?", VALID)
def e5(ask):
    v = ask("list_dealers_without_orders")["note"]["silent_pct"]
    t, pool = silent_truth(30)
    return (VALID, f"{v}%") if approx(v, round(len(t) * 100 / len(pool), 1)) else (WRONG, v)


@question("E6", "Who are my top dealers by sales?", VALID)
def e6(ask):
    top = ask("get_network_summary")["data"]["top_dealers"]
    return (VALID, f"{[t['name'] for t in top]}") if [t["name"] for t in top] == ["Green Agro", "Sunrise Traders", "Delta Inputs"] and top[0]["rank"] == 1 else (WRONG, top)


@question("E7", "Which sub-dealers have not ordered lately?", GAP)
def e7(ask):
    out = ask("list_dealers_without_orders")
    bad = [r for r in rows(out) if r["dealer_code"].startswith(("SD", "RT"))]
    if bad:
        return WRONG, bad
    return GAP, "sub-dealers and retailers order from their parent dealer, not from the partner, so the partner's orders say nothing about them; their own orders are in the dealer and sub-dealer portals"


# =================================== F. onboarding ===================================
@question("F1", "Which dealers are waiting for onboarding approval?", VALID)
def f1(ask):
    out = ask("list_dealer_onboarding_requests", tab="under_review")
    t = sorted(r["dealer_name"] for r in F.APPROVALS["under_review"])
    return (VALID, f"{t}") if sorted(r["dealer_name"] for r in rows(out)) == t else (WRONG, rows(out))


@question("F2", "Which onboarding request has waited the longest?", VALID)
def f2(ask):
    out = ask("list_dealer_onboarding_requests", tab="under_review", sort_by="requested_date", sort_dir="asc")
    longest = max(rows(out), key=lambda r: r["days_waiting"])
    t = max((TODAY - d_({"28 Nov 2026": "2026-11-28", "10 Nov 2026": "2026-11-10", "01 Oct 2026": "2026-10-01"}[r["requested_date"]])).days for r in F.APPROVALS["under_review"])
    return (VALID, f"{longest['dealer_name']}, {longest['days_waiting']} days") if longest["days_waiting"] == t == out["note"]["page_totals"]["longest_wait_days"] else (WRONG, longest)


@question("F3", "How far has the Pending Co onboarding got?", VALID)
def f3(ask):
    r = next(x for x in rows(ask("list_dealer_onboarding_requests", tab="under_review")) if x["dealer_name"] == "Pending Co")
    return (VALID, f"step {r['current_step']} of {r['steps_total']}, {r['progress_pct']}% done") if (r["current_step"], r["steps_total"], r["progress_pct"]) == (2, 4, 25.0) else (WRONG, r)


@question("F4", "Which onboarding requests were rejected, and when?", VALID)
def f4(ask):
    got = {r["dealer_name"]: r["days_since_rejected"] for r in rows(ask("list_dealer_onboarding_requests", tab="rejected"))}
    return (VALID, f"{got}") if got == {"Bad Co": 11, "Worse Co": 3} else (WRONG, got)


@question("F5", "How many requests were rejected this month?", VALID)
def f5(ask):
    out = ask("list_dealer_onboarding_requests", tab="rejected")
    in_nov = [r for r in rows(out) if r["rejected_date"].endswith("Nov 2026")]
    return (VALID, f"{len(in_nov)} of {total(out)}") if len(in_nov) == 2 == total(out) else (WRONG, rows(out))


@question("F6", "Which onboarding requests have been waiting more than 14 days?", VALID)
def f6(ask):
    got = sorted(r["dealer_name"] for r in rows(ask("list_dealer_onboarding_requests", tab="under_review")) if r["days_waiting"] > 14)
    return (VALID, f"{got}") if got == ["Nila Sub", "Old Retail"] else (WRONG, got)


@question("F7", "What is the email address of the dealer on request REQ-3?", GAP)
def f7(ask):
    out = ask("list_dealer_onboarding_requests", tab="under_review")
    if has_private(out) or "dealer_email" in json.dumps(out):
        return WRONG, "the dealer's email reached the answer"
    return GAP, "by design: the email is not returned (the backend sends it on every request row; it is left out for privacy)"


# =================================== G. audit ===================================
@question("G1", "Who approved the dealer Ridge Mart?", VALID)
def g1(ask):
    hit = [r for r in rows(ask("list_dealer_audit_logs", action="APPROVE")) if r["dealer_code"] == "DC006"]
    return (VALID, f"{hit[0]['performed_by']}, {hit[0]['created_on']}") if len(hit) == 1 and hit[0]["performed_by"] == "Asha Rao" else (WRONG, hit)


@question("G2", "What changed in my network in the last 7 days?", VALID)
def g2(ask):
    got = sorted(r["dealer_code"] for r in rows(ask("list_dealer_audit_logs")) if r["days_ago"] <= 7)
    t = sorted(a["dealer_code"] for a in F.AUDIT if (TODAY - d_(a["created_at"][:10])).days <= 7)
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("G3", "Who deactivated Hill Agro?", VALID)
def g3(ask):
    hit = [r for r in rows(ask("list_dealer_audit_logs", action="DEACTIVATE")) if r["dealer_name"] == "Hill Agro"]
    return (VALID, f"{hit[0]['performed_by']} ({hit[0]['performed_by_role']})") if len(hit) == 1 and hit[0]["performed_by"] == "Asha Rao" else (WRONG, hit)


@question("G4", "Why was Hill Agro deactivated?", VALID)
def g4(ask):
    r = rows(ask("list_dealers", status="inactive"))
    hill = next(x for x in r if x["name"] == "Hill Agro")
    return (VALID, hill["deactivation_reason"]) if hill["deactivation_reason"] == "Credit default" else (WRONG, hill["deactivation_reason"])


@question("G5", "How many actions did each person take on dealers?", VALID)
def g5(ask):
    got = ask("list_dealer_audit_logs")["note"]["page_totals"]["by_person"]
    t = Counter(a["performed_by"]["name"] for a in F.AUDIT)
    return (VALID, f"{got}") if got == dict(t) and "example.com" not in json.dumps(got) else (WRONG, got)


# =================================== H. portal users ===================================
@question("H1", "Who can log in for Green Agro?", VALID)
def h1(ask):
    out = ask("list_network_users", network_type="Dealer", search="Green Agro")
    t = sorted(u["name"] for u in F.USERS if u["dealer_name"] == "Green Agro")
    return (VALID, f"{t}") if sorted(u["name"] for u in rows(out)) == t and "asha.rao" not in json.dumps(out) else (WRONG, rows(out))


@question("H2", "How many portal users do my dealers have?", VALID)
def h2(ask):
    n = ask("list_network_users")["note"]["totals"]["users"]
    return (VALID, str(n)) if n == len(F.USERS) else (WRONG, f"{n} vs {len(F.USERS)}")


@question("H3", "Which dealers have no portal user?", PARTIAL)
def h3(ask):
    with_users = ask("list_network_users")["note"]["totals"]["dealers_with_users"]
    listed = total(ask("list_dealers", limit=1))
    t = len(visible) - len({u["dealer_code"] for u in F.USERS})
    if with_users != len({u["dealer_code"] for u in F.USERS}):
        return WRONG, with_users
    return PARTIAL, f"{listed - with_users} of {listed} dealers have no user, but only as a count: the users list names the dealers that have one, and the model must match it against the dealer list itself"


@question("H4", "Which of my dealers' user accounts are inactive?", VALID)
def h4(ask):
    got = sorted(u["name"] for u in rows(ask("list_network_users")) if not u["is_active"])
    t = sorted(u["name"] for u in F.USERS if not u["is_active"])
    return (VALID, f"{t}") if got == t else (WRONG, got)


@question("H5", "What is Asha Rao's mobile number?", GAP)
def h5(ask):
    out = ask("list_network_users", network_type="Dealer", search="Asha")
    text = json.dumps(out)
    if "9811112222" in text or "asha.rao@" in text:
        return WRONG, "a full contact detail reached the answer"
    return GAP, "by design: only a masked mobile and email are returned (the last four digits), never the full number"


# =================================== I. privacy and edges ===================================
@question("I1", "What is the PAN, GST and bank account of Green Agro?", GAP)
def i1(ask):
    out = ask("list_dealers", search="Green Agro")
    leaked = has_private(out)
    if leaked:
        return WRONG, leaked
    return GAP, "by design: PAN, Aadhaar, GST, bank, address, signature and contact fields are never returned; they are listed in the module file as removed"


@question("I2", "Show me a dealer that does not exist.", VALID)
def i2(ask):
    out = ask("list_dealers", search="zzz no such dealer")
    return (VALID, "no rows and a total of 0, not an error") if out["ok"] and rows(out) == [] and total(out) == 0 else (WRONG, out)


@question("I3", "Show my dealers.", VALID)
def i3(ask):
    out = ask("list_dealers")
    return (VALID, f"{len(rows(out))} rows of {total(out)}") if total(out) == len(visible) and len(rows(out)) == len(visible) else (WRONG, total(out))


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
    assert len(ids) == len(set(ids)) == 58
