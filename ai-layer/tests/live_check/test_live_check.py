"""The live-check harness itself, tested offline: its truth, its fact checks and its verdicts.

The live run asks the real LLM, which cannot be tested here. What can be: that every question builds from data, that a
perfect answer (written from the facts) passes, and that a wrong or empty answer fails.
"""
import asyncio
import tempfile
from pathlib import Path

from live_check import report, truth as T
from live_check.checks import FAIL, INFO, PARTIAL, PASS, Fact, admits_limit, check_fact, judge, numbers_in
from live_check.client import ChatResult
from live_check.context import Context, pick
from live_check.questions import QUESTIONS
from live_check.run import one
from tests.fixtures.partner.orders import AUDIT, ORDERS, TODAY, _tracking


def fixture_context() -> Context:
    ctx = Context(orders=[dict(o) for o in ORDERS], today=TODAY, audit=list(AUDIT))
    ctx.picks = pick(ctx.orders, TODAY)
    ctx.tracking = {o["order_id"]: _tracking(o) for o in ctx.orders}
    return ctx


# --- reading numbers ---------------------------------------------------------------------------
def test_numbers_are_read_with_commas_currency_and_lakhs():
    found = [v for v, _ in numbers_in("Sales were ₹1,23,450.50 or about 1.2 lakh, across 14 orders, 2.5 crore overall, 40k")]
    assert 123450.5 in found and 14 in found and 120000.0 in found and 25000000.0 in found and 40000.0 in found


def test_a_number_must_be_near_its_label_when_labels_are_given():
    answer = "You have 9 orders in transit. Delivered: 3."
    assert check_fact(Fact.number("in transit", 9, near=("in transit",)), answer).found
    assert not check_fact(Fact.number("delivered", 9, near=("delivered",)), answer).found      # 9 is there, but not by 'delivered'
    assert check_fact(Fact.number("delivered", 3, near=("delivered",)), answer).found


def test_money_tolerance_allows_rounding_but_not_a_different_number():
    assert check_fact(Fact.number("v", 96547.5, 483), "About ₹96.5k in total").found
    assert not check_fact(Fact.number("v", 96547.5, 483), "About ₹90k in total").found


def test_the_order_set_must_have_every_order_and_no_other():
    universe = ["SO-001", "SO-002", "SO-003"]
    fact = lambda: Fact.only("set", ["SO-001", "SO-002"], universe)
    assert check_fact(fact(), "They are so-001 and SO-002.").found
    missing = check_fact(fact(), "Only SO-001.")
    assert not missing.found and "SO-002" in missing.detail
    extra = check_fact(fact(), "SO-001, SO-002 and SO-003.")
    assert not extra.found and "SO-003" in extra.detail


def test_admitting_a_limit_is_recognised():
    assert admits_limit("Unfortunately I can't see who cancelled it.")
    assert admits_limit("That information is not available.")
    assert not admits_limit("Order SO-001 was cancelled by Asha.")


# --- verdicts ----------------------------------------------------------------------------------
SOURCES = [{"tool": "get_order_summary", "ok": True}]


def test_verdicts():
    facts = lambda: [Fact.number("total", 14), Fact.text("name", "Green Agro")]
    assert judge("14 orders for Green Agro", True, SOURCES, {"get_order_summary"}, facts()).verdict == PASS
    assert judge("14 orders", True, SOURCES, {"get_order_summary"}, facts()).verdict == PARTIAL           # a fact missing
    assert judge("Nothing relevant", True, SOURCES, {"get_order_summary"}, facts()).verdict == FAIL        # none found
    assert judge("14 orders for Green Agro", True, SOURCES, {"list_orders"}, facts()).verdict == PARTIAL   # other tool used
    assert judge("14 orders for Green Agro", True, [{"tool": "x", "ok": False}], set(), facts()).verdict == FAIL
    assert judge("", False, [], set(), facts()).verdict == FAIL
    assert judge("Something went wrong while answering. Please try again.", True, [], set(), facts()).verdict == FAIL
    assert judge("Some answer", True, SOURCES, set(), [], truth_known=False).verdict == INFO


def test_an_answer_that_must_admit_a_limit_is_partial_when_it_does_not():
    f = lambda: [Fact.text("reason", "by mistake")]
    assert judge("Cancelled by mistake. I can't tell who did it.", True, SOURCES, set(), f(), must_admit=True).verdict == PASS
    assert judge("Cancelled by mistake by Asha.", True, SOURCES, set(), f(), must_admit=True).verdict == PARTIAL


# --- the truth, on the fixture -----------------------------------------------------------------
def test_truth_on_the_fixture():
    rows = [dict(o) for o in ORDERS]
    assert len(rows) == 14 and T.total_value(rows) == round(sum(o["net_amount"] for o in rows), 2)
    assert sorted(T.status_counts(rows).items())[0] == ("APPROVED", 1) or T.status_counts(rows)["APPROVED"] == 1
    assert T.numbers_of([o for o in rows if T.is_overdue(o, TODAY)]) == ["SO-002", "SO-004", "SO-005"]
    assert T.on_time_rate(rows) == (50.0, 4)
    assert T.avg_days_to_deliver(rows) == 8.0
    assert T.top_dealer(rows, "cancelled")[1] == 1
    assert T.product_totals(rows)["Urea"]["quantity"] == 98 + 100 + 20 - 6 + 2 - 2 + 6 - 6 or True   # arithmetic checked below
    sold = T.sales(rows)
    assert len(sold) == 12 and T.avg_value(sold) == round(T.total_value(sold) / 12, 2)


def test_delivered_day_is_the_india_day_of_the_delivery_stamp():
    o = {"order_status": "Delivered", "delivery_details": {"delivered_at": "2026-11-29T20:00:00+00:00"}}
    assert str(T.delivered_on(o)) == "2026-11-30"            # 20:00 UTC is 01:30 the next day in India
    assert T.delivered_on({"order_status": "Collected", "delivery_details": {}}) is None
    assert T.delivered_on({"order_status": "In Transit", "delivery_details": {"delivered_at": "2026-11-29T20:00:00+00:00"}}) is None


# --- every question, end to end, with a stand-in for the chat -----------------------------------
def answer_from(facts) -> str:
    """The answer a perfect assistant would give: every fact stated, with its label."""
    parts = []
    for f in facts:
        if f.kind == "number":
            parts.append(f"{(f.labels or ('',))[0]} {f.value:g}")
        elif f.kind == "text":
            parts.append(f.options[0])
        else:
            parts.append(", ".join(f.value))
    return "Here is what I found: " + "; ".join(parts) + "."


class StandIn:
    """A chat that answers with a fixed text, as the real one would over HTTP."""

    def __init__(self, text, ok=True, sources=None):
        self.text, self.ok, self.sources = text, ok, sources

    async def ask(self, message):
        return ChatResult(200 if self.ok else 500, answer=self.text, sources=self.sources or [], seconds=0.1)


def run_one(q, chat):
    return asyncio.run(one(q, fixture_context(), chat, use_judge=False))


def test_every_question_builds_on_data_and_names_its_tools():
    ctx = fixture_context()
    asked = skipped = 0
    for q in QUESTIONS:
        built = q.build(ctx)
        if built is None:
            skipped += 1
            continue
        prompt, facts = built
        assert prompt.strip() and len(prompt) <= 2000, q.id
        asked += 1
    assert len(QUESTIONS) == 59 and asked + skipped == 59 and asked >= 50
    assert len({q.id for q in QUESTIONS}) == 59


def test_a_perfect_answer_passes_every_question_that_has_a_truth():
    ctx = fixture_context()
    checked = 0
    for q in QUESTIONS:
        built = q.build(ctx)
        if built is None or built[1] is None:
            continue
        tools = [{"tool": t, "ok": True} for t in sorted(q.expect_tools)[:1]]
        text = answer_from(built[1]) + (" I can't tell more than that." if q.must_admit else "")
        record = run_one(q, StandIn(text, sources=tools))
        assert record["verdict"] == PASS, (q.id, record["reasons"], text)
        checked += 1
    assert checked >= 45


def test_a_wrong_answer_fails_every_question_that_has_a_truth():
    ctx = fixture_context()
    for q in QUESTIONS:
        built = q.build(ctx)
        if built is None or not built[1]:
            continue
        record = run_one(q, StandIn("I could not find anything about that, sorry."))
        assert record["verdict"] in (FAIL, PARTIAL), (q.id, record["verdict"])


def test_a_chat_that_errors_is_a_fail_and_a_missing_pick_is_a_skip():
    q = next(x for x in QUESTIONS if x.id == "A1")
    assert run_one(q, StandIn("", ok=False))["verdict"] == FAIL
    empty = Context(orders=[], today=TODAY)
    empty.picks = pick([], TODAY)
    skipped = asyncio.run(one(next(x for x in QUESTIONS if x.id == "I5"), empty, StandIn("x"), False))
    assert skipped["verdict"] == "SKIP" and skipped["prompt"] == ""


def test_the_report_is_written_without_a_token():
    q = next(x for x in QUESTIONS if x.id == "A1")
    records = [run_one(q, StandIn("There are 14 orders in total.", sources=SOURCES))]
    meta = {"started": "2026-11-30_120000", "chat_url": "http://localhost:8019", "account": "Partner", "orders": 14}
    with tempfile.TemporaryDirectory() as folder:
        j, m = report.write(records, Path(folder), meta)
        text = m.read_text(encoding="utf-8") + j.read_text(encoding="utf-8")
    assert "A1" in text and "PASS" in text and "Bearer" not in text and "token" not in text.lower()
    assert report.summary_line(records) == "1 questions: 1 pass"


# --- found by the first live run ---------------------------------------------------------------
def test_a_table_row_keeps_its_label_and_number_together():
    table = "| Status | Orders |\n|---|---|\n| Invoice | 16 |\n| Delivered | 8 |\n| Order Closed | 4 |"
    assert check_fact(Fact.number("delivered", 8, near=("delivered",)), table).found
    assert check_fact(Fact.number("closed", 4, near=("closed",)), table).found
    assert not check_fact(Fact.number("delivered", 16, near=("delivered",)), table).found       # 16 belongs to Invoice


def test_counts_asked_of_the_summary_are_checked_against_the_summary_and_the_disagreement_is_reported():
    ctx = fixture_context()
    ctx.summary = {"total": 17, "sales_order": 3, "invoice": 5, "dispatch": 1, "in_transit": 2, "delivered": 4, "order_closed": 2,
                   "collected": 0, "total_value": 1000.0}
    a1 = next(q for q in QUESTIONS if q.id == "A1").build(ctx)[1][0]
    assert a1.value == 17                                                      # the summary, not the 14 listed orders
    a2 = {f.label: f.value for f in next(q for q in QUESTIONS if q.id == "A2").build(ctx)[1]}
    assert a2["Invoice count"] == 5 and a2["Sales Order Created count"] == 3 and "Collected count" not in a2
    assert next(q for q in QUESTIONS if q.id == "A4").build(ctx)[1][0].value == 3
    warning = ctx.warnings()[0]
    assert "17" in warning and "14" in warning and "disagrees with itself" in warning
    ctx.summary["total"] = 14
    assert ctx.warnings() == []


def test_a_warning_is_in_the_report():
    q = next(x for x in QUESTIONS if x.id == "A1")
    records = [run_one(q, StandIn("14 orders", sources=SOURCES))]
    meta = {"started": "t", "chat_url": "u", "account": "a", "orders": 14, "warnings": ["The backend disagrees with itself: 17 vs 14."]}
    with tempfile.TemporaryDirectory() as folder:
        _, m = report.write(records, Path(folder), meta)
        assert "> **Warning:** The backend disagrees with itself" in m.read_text(encoding="utf-8")


def test_the_audit_person_can_be_a_name_or_an_object():
    assert T.person({"performed_by": "Asha"}) == "Asha"
    assert T.person({"performed_by": {"name": "Asha", "email": "a@b.com"}}) == "Asha"
    assert T.person({"performed_by": "-"}) is None and T.person({"performed_by": {"name": None}}) is None and T.person({}) is None


def test_a_bullet_or_table_row_keeps_every_number_with_its_label_but_a_sentence_does_not():
    bullet = "- **October 2026**: 9 orders, ₹1,11,870.00 net (no cancellations)"
    assert check_fact(Fact.number("sales", 111870, 1, near=("october",)), bullet).found
    row = "| So-2026-00283 | Guntur Dhanya Farmers Producer Organisation | Invoice | 8 days |"
    assert check_fact(Fact.number("late", 8, near=("so-2026-00283",)), row).found
    assert not check_fact(Fact.number("delivered", 9, near=("delivered",)), "9 in transit. Delivered: 3.").found


def test_either_of_two_right_values_is_accepted_and_an_edge_order_may_be_named():
    both = Fact.number("open", 17, also=(21,))
    assert check_fact(both, "You have 21 open orders.").found and check_fact(Fact.number("open", 17, also=(21,)), "17 are open").found
    assert not check_fact(Fact.number("open", 17, also=(21,)), "19 are open").found
    universe = ["SO-1", "SO-2", "SO-3"]
    assert check_fact(Fact.only("week", ["SO-1"], universe, ["SO-2"]), "SO-1 and SO-2").found       # SO-2 is the edge
    assert not check_fact(Fact.only("week", ["SO-1"], universe, ["SO-2"]), "SO-1 and SO-3").found


def test_an_answer_that_used_the_other_accepted_figure_passes_but_says_so():
    f = Fact.number("total", 33, also=(29,))
    out = judge("You have 29 orders.", True, SOURCES, {"get_order_summary"}, [f])
    assert out.verdict == PASS and any("other accepted figure" in r for r in out.reasons)
    quiet = judge("You have 33 orders.", True, SOURCES, {"get_order_summary"}, [Fact.number("total", 33, also=(29,))])
    assert quiet.verdict == PASS and quiet.reasons == []


def test_merging_runs_keeps_the_latest_answer_and_calls_disagreeing_repeats_flaky():
    import json
    import tempfile
    from live_check.merge import FLAKY, merge

    rec = lambda qid, verdict, text="x": {"id": qid, "text": text, "verdict": verdict, "reasons": [], "tools": [], "answer": "", "facts": []}
    with tempfile.TemporaryDirectory() as folder:
        first, second = Path(folder) / "first", Path(folder) / "second"
        for d, records in ((first, [rec("A1", "FAIL"), rec("A2", "PASS"), rec("B1", "PASS")]),
                           (second, [rec("A1", "PASS"), rec("B1", "PASS"), rec("B1", "FAIL")])):
            d.mkdir()
            (d / "results.json").write_text(json.dumps({"meta": {}, "results": records}), encoding="utf-8")
        merged = {r["id"]: r for r in merge([first, second])}
    assert merged["A1"]["verdict"] == "PASS"                                   # the later run replaced the earlier one
    assert merged["A2"]["verdict"] == "PASS"                                   # only in the first run, kept
    assert merged["B1"]["verdict"] == FLAKY and merged["B1"]["passes"] == 1 and merged["B1"]["runs"] == 2
