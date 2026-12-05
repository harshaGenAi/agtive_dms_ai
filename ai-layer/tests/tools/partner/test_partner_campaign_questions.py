"""Ask the partner campaign tools (PRT019) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true
answer is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID,
PARTIAL, GAP or WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import copy
import json
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import campaigns as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY = F.TODAY
C, I = F.CID, F.IID

# the truth is taken once, before anything can be changed
ORD = copy.deepcopy(F.ORDERS)
CAMP = copy.deepcopy(F.CAMPAIGNS)
d = date.fromisoformat
day = lambda r: d(r["created_at"][:10])
ssum = lambda rows, key="commission_amount": round(sum(r[key] for r in rows), 2)
of_status = lambda s: [r for r in ORD if r["commission_status_id"] == s]
names = lambda out: sorted(r["name"] for r in out["data"])
total = lambda out: out["note"]["rows_total"]
approx = lambda a, b: a is not None and abs(a - b) < 0.06
LIVE = [c for c in CAMP if c["is_live"]]
NAME = {v: k for k, v in F.CAMPAIGN_NAME.items()}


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


def same(got, want, detail=""):
    return (VALID, detail or str(got)) if got == want else (WRONG, f"{got} vs {want}")


def close(got, want, detail=""):
    return (VALID, detail or str(got)) if approx(got, want) else (WRONG, f"{got} vs {want}")


# =================================== A. campaigns ===================================
@question("A1", "How many campaigns do I have?", VALID)
def a1(ask):
    return same(ask("get_campaign_summary")["data"]["total_campaigns"], len(CAMP))


@question("A2", "How many campaigns are running right now?", VALID)
def a2(ask):
    s = ask("get_campaign_summary")["data"]
    return same((s["total_active_campaigns"], s["by_status"]["Active"]), (len(LIVE), len(LIVE)))


@question("A3", "Which campaigns are live?", VALID)
def a3(ask):
    return same(names(ask("list_campaigns", live_only=True)), sorted(c["name"] for c in LIVE))


@question("A4", "Which campaigns end in the next 7 days?", VALID)
def a4(ask):
    want = sorted(c["name"] for c in LIVE if (d(c["end_date"]) - TODAY).days <= 7)
    return same(names(ask("list_campaigns", ending_within_days=7)), want)


@question("A5", "Which campaigns have expired?", VALID)
def a5(ask):
    return same(names(ask("list_campaigns", status="Expired")), sorted(c["name"] for c in CAMP if c["effective_status_name"] == "Expired"))


@question("A6", "Which campaigns are coming up and when do they start?", VALID)
def a6(ask):
    out = ask("list_campaigns", status="Upcoming")
    want = {c["name"]: (d(c["start_date"]) - TODAY).days for c in CAMP if c["effective_status_name"] == "Upcoming"}
    return same({r["name"]: r["days_to_start"] for r in out["data"]}, want)


@question("A7", "How many campaigns have no products attached?", VALID)
def a7(ask):
    want = len([s for s in F.CAMPAIGN_SPECS if s[-1] == 0])
    return same(ask("get_campaign_summary")["data"]["without_products"], want)


@question("A8", "What is the promo code of Kharif Boost?", VALID)
def a8(ask):
    out = ask("list_campaigns", search="kharif")
    return same([r["promocode"] for r in out["data"]], ["KHARIF10"])


@question("A9", "Which products are in Kharif Boost and what discount does each get?", VALID)
def a9(ask):
    out = ask("list_campaign_products", campaign_id=C["c1"])
    want = [round((p["standard_price"] - p["selling_price"]) * 100 / p["standard_price"], 1) for p in F.products_of("c1")]
    return same([p["discount_pct"] for p in out["data"]], want)


@question("A10", "How much of its revenue target has each live campaign reached?", VALID)
def a10(ask):
    lines = {l["name"]: l["target_achieved_pct"] for l in ask("get_campaign_scorecard", live_only=True)["data"]["campaigns"]}
    want = {c["name"]: round(ssum([o for o in ORD if o["campaign_id"] == c["campaign_id"]], "order_value") * 100 / c["targeted_revenue"], 1) for c in LIVE}
    return same(lines, want)


@question("A11", "Which live campaigns are behind where they should be?", VALID)
def a11(ask):
    behind = []
    for c in LIVE:
        s, e = d(c["start_date"]), d(c["end_date"])
        elapsed = (TODAY - s).days + 1
        span = (e - s).days + 1
        got = ssum([o for o in ORD if o["campaign_id"] == c["campaign_id"]], "order_value") * 100 / c["targeted_revenue"]
        if got < elapsed * 100 / span:
            behind.append(c["name"])
    return same(sorted(ask("get_campaign_scorecard")["data"]["totals"]["live_behind_target"]), sorted(behind))


@question("A12", "How many days are left in Kharif Boost?", VALID)
def a12(ask):
    k = next(c for c in CAMP if c["name"] == "Kharif Boost")
    row = ask("list_campaigns", search="kharif")["data"][0]
    return same(row["days_left"], (d(k["end_date"]) - TODAY).days)


@question("A13", "Which campaigns have not had a single order?", VALID)
def a13(ask):
    lines = ask("get_campaign_scorecard")["data"]["campaigns"]
    want = sorted(c["name"] for c in CAMP if not [o for o in ORD if o["campaign_id"] == c["campaign_id"]])
    return same(sorted(l["name"] for l in lines if l["orders"] == 0), want)


@question("A14", "Which campaign brought in the most revenue?", VALID)
def a14(ask):
    best = max(CAMP, key=lambda c: ssum([o for o in ORD if o["campaign_id"] == c["campaign_id"]], "order_value"))
    return same(ask("get_campaign_scorecard")["data"]["totals"]["top_by_revenue"]["name"], best["name"])


@question("A15", "What types of campaign can I run?", VALID)
def a15(ask):
    return same([t["name"] for t in ask("list_campaign_types")["data"]], [t["name"] for t in F.TYPES])


@question("A16", "How long does the Kharif Boost campaign run?", VALID)
def a16(ask):
    k = next(c for c in CAMP if c["name"] == "Kharif Boost")
    return same(ask("get_campaign", campaign_id=k["campaign_id"])["data"]["duration_days"], (d(k["end_date"]) - d(k["start_date"])).days + 1)


# =================================== B. performance and trends ===================================
@question("B1", "Who is the top influencer in Kharif Boost?", VALID)
def b1(ask):
    mine = [o for o in ORD if o["campaign_id"] == C["c1"]]
    best = max({o["influencer_name"] for o in mine}, key=lambda n: ssum([o for o in mine if o["influencer_name"] == n], "order_value"))
    return same(ask("get_campaign_performance", campaign_id=C["c1"])["data"]["top_influencer"]["name"], best)


@question("B2", "What share of Kharif Boost revenue did each influencer bring?", VALID)
def b2(ask):
    mine = [o for o in ORD if o["campaign_id"] == C["c1"]]
    all_rev = ssum(mine, "order_value")
    want = {n: round(ssum([o for o in mine if o["influencer_name"] == n], "order_value") * 100 / all_rev, 1) for n in {o["influencer_name"] for o in mine}}
    got = {p["influencer_name"]: p["share_of_revenue_pct"] for p in ask("get_campaign_performance", campaign_id=C["c1"])["data"]["influencers"]}
    return same({k: v for k, v in got.items() if v}, want)


@question("B3", "How many influencers in Kharif Boost have not sold anything?", VALID)
def b3(ask):
    sold = {o["influencer_id"] for o in ORD if o["campaign_id"] == C["c1"]}
    got = ask("get_campaign_performance", campaign_id=C["c1"])["data"]["totals"]
    return same((got["influencers"], got["influencers_with_no_orders"]), (4, 4 - len(sold)))


@question("B4", "How many orders did Kharif Boost get in the last week?", VALID)
def b4(ask):
    want = len([o for o in ORD if o["campaign_id"] == C["c1"] and (TODAY - day(o)).days < 7])
    return same(ask("get_campaign_trends", campaign_id=C["c1"], days=7)["data"]["trend_summary"]["orders"], want)


@question("B5", "Which was the best day for Kharif Boost this week?", VALID)
def b5(ask):
    mine = [o for o in ORD if o["campaign_id"] == C["c1"] and (TODAY - day(o)).days < 7]
    best = max(mine, key=lambda o: o["order_value"])
    got = ask("get_campaign_trends", campaign_id=C["c1"], days=7)["data"]["trend_summary"]["best_day"]
    return same((got["date"], got["revenue"]), (str(day(best)), best["order_value"]))


@question("B6", "What does reach mean for an influencer?", VALID)
def b6(ask):
    note = ask("get_campaign_performance", campaign_id=C["c1"])["note"]["definitions"]["reach"]
    return (VALID, note) if "click" in note else (WRONG, note)


@question("B7", "Which campaign had the most revenue in the last 30 days, and what share is that?", VALID)
def b7(ask):
    d_ = ask("get_campaign_analytics")["data"]
    return same((d_["top_campaign"]["name"], d_["top_campaign"]["pct"]), ("Kharif Boost", 68.2))


@question("B8", "What is the average order value across campaigns in the last 30 days?", VALID)
def b8(ask):
    return close(ask("get_campaign_analytics")["data"]["summary"]["avg_order_value"], 14666.67)


@question("B9", "How many people took part in the campaigns?", PARTIAL)
def b9(ask):
    defs = ask("get_campaign_analytics")["note"]["definitions"]["total_participants"]
    return (PARTIAL, "the backend counts link clicks, not people, and the answer says so") if "not people" in defs else (WRONG, defs)


# =================================== C. commission ===================================
@question("C1", "How much commission have all the campaigns earned in total?", VALID)
def c1(ask):
    return same(ask("get_campaign_commission_summary")["data"]["total_commission"], ssum(ORD))


@question("C2", "How much commission is still pending?", VALID)
def c2(ask):
    return same(ask("get_campaign_commission_summary")["data"]["pending_commission"], ssum(of_status("CS001")))


@question("C3", "How much commission has been approved?", VALID)
def c3(ask):
    return same(ask("get_campaign_commission_summary")["data"]["approved_commission"], ssum(of_status("CS002")))


@question("C4", "How much of the total commission was rejected?", VALID)
def c4(ask):
    return same(ask("get_campaign_commission_summary")["data"]["rejected_commission"], ssum(of_status("CS003")))


@question("C5", "How much commission have I actually paid out to influencers?", VALID)
def c5(ask):
    out = ask("get_campaign_commission_summary")["data"]
    settled = round(sum(s[1] for s in F.PAYOUT_SPECS if s[2] == "SETTLED"), 2)
    return same((out["settled_amount"], out["credited_not_paid_out"]), (settled, round(ssum(of_status("CS002")) - settled, 2)),
                "paid out is the settled payouts, not the approved commission")


@question("C6", "Which campaign has the most pending commission?", VALID)
def c6(ask):
    pend = {}
    for o in of_status("CS001"):
        pend[o["campaign_name"]] = pend.get(o["campaign_name"], 0) + o["commission_amount"]
    best = max(pend, key=pend.get)
    return same(ask("get_commission_totals")["data"]["by_campaign"]["most_pending_commission"]["name"], best)


@question("C7", "How much commission does each influencer have?", VALID)
def c7(ask):
    want = {n: ssum([o for o in ORD if o["influencer_name"] == n]) for n in {o["influencer_name"] for o in ORD}}
    got = {p["name"]: p["commission"] for p in ask("get_commission_totals")["data"]["by_influencer"]["top_by_revenue"]}
    return same(got, want)


@question("C8", "How much commission came in each month?", VALID)
def c8(ask):
    months = {}
    for o in ORD:
        months[str(day(o))[:7]] = months.get(str(day(o))[:7], 0) + o["commission_amount"]
    got = {m["month"]: m["commission"] for m in ask("get_commission_totals")["data"]["by_month"]}
    return same(got, {k: round(v, 2) for k, v in months.items()})


@question("C9", "How does November commission compare with October?", VALID)
def c9(ask):
    nov = ssum([o for o in ORD if str(day(o)).startswith("2026-11")])
    octo = ssum([o for o in ORD if str(day(o)).startswith("2026-10")])
    got = ask("get_commission_totals", date_from="2026-11-01", date_to="2026-11-30", compare_from="2026-10-01", compare_to="2026-10-31")["data"]["compare"]["commission"]
    return same((got["now"], got["before"], got["change_pct"]), (nov, octo, round((nov - octo) * 100 / octo, 1)))


@question("C10", "How long has my oldest pending commission been waiting?", VALID)
def c10(ask):
    return same(ask("get_commission_totals")["data"]["pending"]["oldest_days"], max((TODAY - day(o)).days for o in of_status("CS001")))


@question("C11", "Show the orders whose commission is pending.", VALID)
def c11(ask):
    out = ask("list_campaign_orders", status_id="CS001")
    return same(sorted(r["order_number"] for r in out["data"]), sorted(o["order_number"] for o in of_status("CS001")))


@question("C12", "How much commission did Ravi Patil earn?", VALID)
def c12(ask):
    return same(ask("get_commission_totals", influencer="ravi")["data"]["orders"]["commission"], ssum([o for o in ORD if o["influencer_name"] == "Ravi Patil"]))


@question("C13", "What percentage of order value goes out as commission?", VALID)
def c13(ask):
    want = round(ssum(ORD) * 100 / ssum(ORD, "order_value"), 1)
    return same(ask("get_commission_totals")["data"]["orders"]["commission_pct_of_value"], want)


@question("C14", "Which farmers bought through Asha Rao?", VALID)
def c14(ask):
    out = ask("list_campaign_orders", influencer="asha")
    return same(sorted(r["farmer_name"] for r in out["data"]), sorted(o["farmer_name"] for o in ORD if o["influencer_name"] == "Asha Rao"))


@question("C15", "Which product sold the most through campaigns?", PARTIAL)
def c15(ask):
    out = ask("list_campaign_orders")
    counts = {}
    for r in out["data"]:
        counts[r["product_name"]] = counts.get(r["product_name"], 0) + 1
    want = {}
    for o in ORD:
        want[o["product_name"]] = want.get(o["product_name"], 0) + 1
    return (PARTIAL, "every order carries its product, but no tool groups by product, so the model must count the rows") if counts == want else (WRONG, counts)


@question("C16", "Which orders came in on 27 November?", VALID)
def c16(ask):
    out = ask("list_campaign_orders", order_date="2026-11-27")
    return same(sorted(r["order_number"] for r in out["data"]), sorted(o["order_number"] for o in ORD if str(day(o)) == "2026-11-27"))


@question("C17", "What is the average commission per order?", VALID)
def c17(ask):
    return close(ask("get_commission_totals")["data"]["orders"]["avg_commission_per_order"], ssum(ORD) / len(ORD))


@question("C18", "How was the commission for order SO-2026-00003 paid for?", VALID)
def c18(ask):
    out = ask("list_commission_attributions", search="00003")
    return same([r["payment_mode"] for r in out["data"]], ["UPI"])


# =================================== D. payouts ===================================
SPEC = F.PAYOUT_SPECS
OPEN = [s for s in SPEC if s[2] in ("PENDING", "APPROVED")]


@question("D1", "How many payout requests are waiting?", VALID)
def d1(ask):
    s = ask("get_payout_request_summary")["data"]
    return same((s["open_requests"], s["pending_requests"], s["approved_requests"]), (len(OPEN), len([x for x in SPEC if x[2] == "PENDING"]), len([x for x in SPEC if x[2] == "APPROVED"])))


@question("D2", "How much money is waiting to be paid out?", VALID)
def d2(ask):
    return same(ask("get_payout_request_summary")["data"]["open_amount"], round(sum(s[1] for s in OPEN), 2))


@question("D3", "How many payouts are settled and for how much?", VALID)
def d3(ask):
    s = ask("get_payout_request_summary")["data"]
    done = [x for x in SPEC if x[2] == "SETTLED"]
    return same((s["settled_requests"], s["total_amount_settled"]), (len(done), round(sum(x[1] for x in done), 2)))


@question("D4", "How many days does a payout take to settle on average?", VALID)
def d4(ask):
    done = [(d(x[5]) - d(x[3])).days for x in SPEC if x[2] == "SETTLED"]
    return same(ask("get_payout_totals")["data"]["speed"]["avg_days_to_settle"], round(sum(done) / len(done), 1))


@question("D5", "Who has been waiting the longest for a payout?", VALID)
def d5(ask):
    oldest = min(OPEN, key=lambda x: d(x[3]))
    got = ask("get_payout_totals")["data"]["open"]
    return same((got["oldest"]["influencer"], got["oldest"]["amount"], got["oldest_days"]),
                (F.INFLUENCERS[oldest[0]]["name"], oldest[1], (TODAY - d(oldest[3])).days))


@question("D6", "Which influencer has the most money waiting?", VALID)
def d6(ask):
    per = {}
    for x in OPEN:
        per[x[0]] = per.get(x[0], 0) + x[1]
    top = max(per, key=per.get)
    got = ask("get_payout_totals")["data"]["by_influencer"]["most_open"]
    return same((got["name"], got["open"]), (F.INFLUENCERS[top]["name"], per[top]))


@question("D7", "Show the payout requests that were rejected.", VALID)
def d7(ask):
    return same(total(ask("list_payout_requests", status_id="REJECTED")), len([x for x in SPEC if x[2] == "REJECTED"]))


@question("D8", "How many payout requests were raised in November?", VALID)
def d8(ask):
    return same(ask("get_payout_totals", date_from="2026-11-01", date_to="2026-11-30")["data"]["requests"]["count"], len([x for x in SPEC if x[3].startswith("2026-11")]))


@question("D9", "How long does it take to review a payout request?", VALID)
def d9(ask):
    spent = [(d(x[4]) - d(x[3])).days for x in SPEC if x[4]]
    return same(ask("get_payout_totals")["data"]["speed"]["avg_days_to_review"], round(sum(spent) / len(spent), 1))


# =================================== E. wallet ledger ===================================
LS = F.LEDGER_SPECS


@question("E1", "How much commission has been credited to wallets in total?", VALID)
def e1(ask):
    return same(ask("list_wallet_transactions")["note"]["page_totals"]["earned"], round(sum(x[2] for x in LS if x[1] == "WTT001"), 2))


@question("E2", "How much has been paid out of wallets?", VALID)
def e2(ask):
    return same(ask("list_wallet_transactions")["note"]["page_totals"]["paid_out"], round(sum(x[2] for x in LS if x[1] == "WTT002"), 2))


@question("E3", "Show Asha Rao's wallet activity.", VALID)
def e3(ask):
    return same(total(ask("list_wallet_transactions", influencer="asha")), len([x for x in LS if x[0] == "i1"]))


@question("E4", "What was the latest commission credited, and to whom?", VALID)
def e4(ask):
    last = max((x for x in LS if x[1] == "WTT001"), key=lambda x: x[4])
    first = next(r for r in ask("list_wallet_transactions", type="earned")["data"])
    return same((first["influencer_name"], first["amount"]), (F.INFLUENCERS[last[0]]["name"], last[2]))


@question("E5", "What is each influencer's wallet balance now?", PARTIAL)
def e5(ask):
    rows = ask("list_wallet_transactions")["data"]                       # newest first
    latest = {}
    for r in rows:
        latest.setdefault(r["influencer_name"], r["closing_balance"])
    want = {}
    for x in sorted(LS, key=lambda x: x[4], reverse=True):
        want.setdefault(F.INFLUENCERS[x[0]]["name"], x[3])
    if latest != want:
        return WRONG, f"{latest} vs {want}"
    return PARTIAL, "each entry carries the balance after it, so the newest entry per influencer is the balance; no tool gives it directly"


# =================================== F. influencers and tiers ===================================
@question("F1", "How many influencers do I have?", VALID)
def f1(ask):
    return same(total(ask("list_campaign_influencers")), len(F.INFLUENCERS))


@question("F2", "Which influencers have not brought a single order?", VALID)
def f2(ask):
    sold = {o["influencer_name"] for o in ORD}
    return same(names(ask("list_campaign_influencers", no_orders_only=True)), sorted(v["name"] for v in F.INFLUENCERS.values() if v["name"] not in sold))


@question("F3", "Who has joined the most campaigns?", VALID)
def f3(ask):
    rows = ask("list_campaign_influencers")["data"]
    top = max(F.INFLUENCERS.values(), key=lambda v: v["joined"])
    best = max(rows, key=lambda r: r["campaigns_joined"])
    return same((best["name"], best["campaigns_joined"]), (top["name"], top["joined"]))


@question("F4", "What are the commission tiers and what revenue does each need?", VALID)
def f4(ask):
    out = ask("list_commission_tiers")["data"]
    want = [(t["name"], t["commission_rate"]) for t in sorted(F.TIERS, key=lambda t: t["level"])]
    return same([(t["name"], t["commission_rate"]) for t in out], want)


@question("F5", "What tier is Meena Kale on and how much more revenue does she need for the next one?", VALID)
def f5(ask):
    rev = ssum([o for o in ORD if o["influencer_name"] == "Meena Kale"], "order_value")
    gold = next(t for t in F.TIERS if t["name"] == "Gold")
    got = ask("get_influencer_commission_tier", influencer_id=I["i3"])["data"]
    return same((got["name"], got["attributed_revenue"], got["next_tier"], got["revenue_to_next_tier"]), ("Silver", rev, "Gold", round(gold["revenue_min"] - rev, 2)))


@question("F6", "What is the commission rate of each influencer's tier?", PARTIAL)
def f6(ask):
    out = ask("get_influencer_commission_tier", influencer_id=I["i2"])
    return (PARTIAL, "one influencer at a time; no tool lists every influencer's tier in one go") if out["ok"] is False or out["data"].get("name") else (WRONG, out)


# =================================== G. what the tools cannot do ===================================
@question("G1", "How many farmers visited each influencer's referral link?", PARTIAL)
def g1(ask):
    rows = ask("get_campaign_performance", campaign_id=C["c1"])["data"]["influencers"]
    return (PARTIAL, "clicks per influencer are there as reach; visitors by farmer are not exposed") if all("reach" in r for r in rows) else (WRONG, rows[0])


@question("G2", "Approve this payout request.", GAP)
def g2(ask):
    return GAP, "writes are out of scope: no tool approves, rejects or settles a payout"


@question("G3", "Which campaign gave the best return for the discount it offered?", GAP)
def g3(ask):
    return GAP, "discount percent and revenue are both available, but discount given away per order is not recorded, so a return cannot be worked out"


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
    assert len(ids) == len(set(ids)) == 66
    assert {v for _, _, v, _ in QUESTIONS} <= {VALID, PARTIAL, GAP}


# =================================== the checks must be able to fail ===================================
def _bump(rows, index, key, amount):
    rows = copy.deepcopy(rows)
    rows[index][key] += amount
    return rows


@pytest.mark.parametrize("qid,patches", [
    ("C1", {"ORDERS": ("commission_amount", 3, 100.0), "ATTRIBUTIONS": ("commission_amount", 3, 100.0)}),
    ("C7", {"ORDERS": ("commission_amount", 3, 100.0)}),
    ("C10", {"ORDERS": ("created_at", 2, None)}),
    ("D2", {"PAYOUTS": ("requested_amount", 2, 100.0)}),
    ("E1", {"LEDGER": ("amount", 0, 100.0)}),
])
def test_a_changed_backend_makes_the_check_fail(qid, patches):
    """Change one number in the fake backend; the question must now come out WRONG, or the check proves nothing."""
    fn = next(q[3] for q in QUESTIONS if q[0] == qid)
    changed = {}
    for name, (key, index, amount) in patches.items():
        source = getattr(F, name)
        if amount is None:                              # move a pending order's date a month back
            rows = copy.deepcopy(source)
            rows[index][key] = "2026-10-01T10:00:00+00:00"
            changed[name] = rows
        else:
            changed[name] = _bump(source, index, key, amount)
    with mock.patch.multiple(F, **changed):
        verdict, _ = fn(Ask())
    assert verdict == WRONG
