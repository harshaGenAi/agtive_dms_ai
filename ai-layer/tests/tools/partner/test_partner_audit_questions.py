"""Ask the partner audit-log tools (PRT021) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true answer
is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL, GAP or
WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from unittest import mock

import pytest

from tests.fixtures.partner import audit as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
A = F.AUDIT


def question(qid: str, text: str, expected: str = VALID):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __call__(self, tool: str, **args) -> dict:
        with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


def ok(cond, detail=""):
    return (VALID, str(detail)) if cond else (WRONG, str(detail))


ids = lambda out: sorted(r["entity_id"] for r in out["data"])


@question("A1", "How many actions have I done in total?")
def a1(ask):
    n = ask("get_audit_totals")["data"]["entries"]
    return ok(n == len(A), n)


@question("A2", "How many of my actions failed, and which?")
def a2(ask):
    f = ask("get_audit_totals")["data"]["failed"]
    bad = [r for r in A if r["status"] == "FAILED"]
    return ok(f["count"] == len(bad) and [x["record"] for x in f["latest"]] == [r["entity_name"] for r in bad], f["count"])


@question("A3", "What did I do most, by action?")
def a3(ask):
    n = ask("get_audit_totals")["data"]["by_action"]
    return ok(n == dict(Counter(r["action"] for r in A)), n)


@question("A4", "Which kind of record did I change the most?")
def a4(ask):
    n = ask("get_audit_totals")["data"]["by_record_type"]
    return ok(n == dict(Counter(r["entity_type"] for r in A)), n)


@question("A5", "Who did what? Count of entries per person.")
def a5(ask):
    n = ask("get_audit_totals")["data"]["by_person"]
    return ok(n == dict(Counter(r["user_name"] for r in A)), n)


@question("A6", "How many failed order actions are there since 30 November?")
def a6(ask):
    out = ask("get_audit_totals", entity_type="ORDER", status="FAILED", date_from="2026-11-30")
    want = [r for r in A if r["entity_type"] == "ORDER" and r["status"] == "FAILED" and r["created_at"][:10] >= "2026-11-30"]
    return ok(out["data"]["entries"] == len(want), len(want))


@question("A7", "Show everything done on order SO-2026-00010.")
def a7(ask):
    out = ask("list_audit_logs", entity_id="o10")
    return ok(ids(out) == ["o10"] and out["data"][0]["changes"] == [{"field": "status", "from": "Invoice", "to": "APPROVED"}], ids(out))


@question("A8", "What did I change on dealer Green Agro?")
def a8(ask):
    row = ask("list_audit_logs", entity_id="dl1")["data"][0]
    return ok(row["changed_fields"] == ["pan_number", "credit_limit"], row["changed_fields"])


@question("A9", "Show my latest 3 actions.")
def a9(ask):
    out = ask("list_audit_logs", limit=3)
    want = [r["entity_id"] for r in sorted(A, key=lambda r: r["created_at"], reverse=True)[:3]]
    return ok([r["entity_id"] for r in out["data"]] == want, want)


@question("A10", "Show my login history.")
def a10(ask):
    out = ask("list_audit_logs", action="LOGIN")
    return ok(ids(out) == ["u1"], ids(out))


@question("A11", "Which actions were done last week (23-29 November)?")
def a11(ask):
    out = ask("list_audit_logs", date_from="2026-11-23", date_to="2026-11-29")
    want = sorted(r["entity_id"] for r in A if "2026-11-23" <= r["created_at"][:10] <= "2026-11-29")
    return ok(ids(out) == want, want)


@question("A12", "How many days ago did I last delete something?")
def a12(ask):
    row = ask("list_audit_logs", action="DELETE")["data"][0]
    return ok(row["days_ago"] == 11, row["days_ago"])


@question("A13", "Why did the dispatch of order 7 fail?")
def a13(ask):
    row = ask("list_audit_logs", entity_id="o7")["data"][0]
    return ok(row["is_failed"] and "insufficient stock" in row["description"], row["description"])


@question("A14", "What is the phone number or email of the person on that approval?", PARTIAL)
def a14(ask):
    text = json.dumps(ask("list_audit_logs", limit=100))
    leaked = any(p in text for p in ("9876543210", "@example.com", "x@y.com"))
    return (PARTIAL, "names and actions are shown; contact details are scrubbed") if not leaked else (WRONG, "personal data leaked")


@question("A15", "Show what my warehouse manager and other staff did.", PARTIAL)
def a15(ask):
    out = ask("get_audit_totals")
    return (PARTIAL, "the backend shows non-admin roles only their own actions") if out["data"]["covers"] == "the signed-in user's own actions" else (WRONG, "no caveat")


@question("A16", "Delete the audit entry for order 7.", GAP)
def a16(ask):
    return GAP, "audit logs are read-only"


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    qs = [q[0] for q in QUESTIONS]
    assert len(qs) == len(set(qs)) == 16


def test_a_wrong_tool_answer_is_caught():
    class Bad(Ask):
        def __call__(self, tool, **args):
            out = super().__call__(tool, **args)
            if tool == "get_audit_totals":
                out["data"]["entries"] += 1
            return out
    assert a1(Bad())[0] == WRONG
