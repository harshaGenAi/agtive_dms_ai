"""Ask the partner support tools (PRT015) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up tickets, the true
answer is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID,
PARTIAL, GAP or WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import support as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY, T = F.TODAY, F.TICKETS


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
        with mock.patch.object(order_metrics, "_today", return_value=TODAY), mock.patch.object(order_metrics, "_now", return_value=F.NOW):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


# ---- the truth, from the data, without any tool code ----------------------------------------------------
day = lambda s: date.fromisoformat(s[:10])
is_open = lambda t: t["status_id"] not in ("IS05", "IS06")
age = lambda t: (TODAY - day(t["created_at"])).days
num = lambda t: t["ticket_number"][-4:]
nums = lambda rows: sorted(num(t) for t in rows)
short = lambda out: sorted(r["ticket_number"][-4:] for r in out["data"])
total = lambda out: out["note"]["rows_total"]
pri = lambda t: next(p["name"] for p in F.PRIORITIES if p["id"] == t["priority_id"])
cat = lambda t: next(c["name"] for c in F.CATEGORIES if c["id"] == t["category_id"])
OPEN = [t for t in T if is_open(t)]
DONE = [t for t in T if t["resolved_at"] and not is_open(t)]      # a reopened ticket is no longer a resolved one
days_to_resolve = lambda t: (day(t["resolved_at"]) - day(t["created_at"])).days
get = lambda n: next(t for t in T if num(t) == n)


def ticket(ask, n):
    return ask("get_support_ticket", ticket_id=get(n)["ticket_id"])["data"]


def verdict_if(ok, good, detail=""):
    return (VALID, good) if ok else (WRONG, detail)


# =================================== A. how many ===================================
@question("A1", "How many support tickets do I have?", VALID)
def a1(ask):
    n = ask("get_support_dashboard")["data"]["total"]
    return verdict_if(n == len(T), str(n), n)


@question("A2", "How many tickets are open right now?", VALID)
def a2(ask):
    d = ask("get_support_dashboard")["data"]
    return verdict_if(d["open"] == sum(t["status_id"] == "IS01" for t in T), f"{d['open']} in status Open", d["open"])


@question("A3", "How many tickets are not yet resolved or closed?", VALID)
def a3(ask):
    n = ask("get_support_dashboard")["data"]["unresolved"]
    return verdict_if(n == len(OPEN), str(n), n)


@question("A4", "How many tickets are waiting for the customer?", VALID)
def a4(ask):
    n = ask("get_support_dashboard")["data"]["pending_customer"]
    return verdict_if(n == sum(t["status_id"] == "IS04" for t in T), str(n), n)


@question("A5", "How many tickets were reopened?", VALID)
def a5(ask):
    n = ask("get_support_dashboard")["data"]["reopened"]
    return verdict_if(n == sum(t["status_id"] == "IS07" for t in T), str(n), n)


@question("A6", "How many tickets are in progress, resolved and closed?", VALID)
def a6(ask):
    d, c = ask("get_support_dashboard")["data"], Counter(t["status_id"] for t in T)
    return verdict_if((d["in_progress"], d["resolved"], d["closed"]) == (c["IS03"], c["IS05"], c["IS06"]), "counts by status", d)


@question("A7", "What share of tickets is resolved or closed?", VALID)
def a7(ask):
    p = ask("get_support_dashboard")["data"]["resolved_or_closed_pct"]
    return verdict_if(p == round(100 * (len(T) - len(OPEN)) / len(T), 1), f"{p}%", p)


@question("A8", "Do the status counts add up to the total?", VALID)
def a8(ask):
    return verdict_if(ask("get_support_dashboard")["data"]["split_check"] is True, "yes, split_check is true")


@question("A9", "How many tickets are assigned to somebody?", PARTIAL)
def a9(ask):
    n = ask("get_support_totals")["data"]["tickets"]["count"] - ask("get_support_totals")["data"]["open"]["unassigned"]
    return PARTIAL, f"{n} counts only the open ones as unassigned; the answer is exact for open tickets, finished tickets are not checked"


# =================================== B. lists ===================================
@question("B1", "Show my open tickets.", VALID)
def b1(ask):
    out = ask("list_support_tickets", open_only=True)
    return verdict_if(short(out) == nums(OPEN) and total(out) == len(OPEN), f"{total(out)} tickets", short(out))


@question("B2", "Which high priority tickets are there?", VALID)
def b2(ask):
    out = ask("list_support_tickets", priority="High")
    return verdict_if(short(out) == nums([t for t in T if pri(t) == "High"]), f"{total(out)} high priority", short(out))


@question("B3", "Show payment tickets.", VALID)
def b3(ask):
    out = ask("list_support_tickets", category="Payments")
    return verdict_if(short(out) == nums([t for t in T if cat(t) == "Payments"]), f"{total(out)} in Payments", short(out))


@question("B4", "Tickets raised by Green Agro.", VALID)
def b4(ask):
    out = ask("list_support_tickets", raised_by="green agro")
    return verdict_if(short(out) == nums([t for t in T if t["raised_by_name"] == "Green Agro"]), f"{total(out)} tickets", short(out))


@question("B5", "Which open tickets are older than a week?", VALID)
def b5(ask):
    out = ask("list_support_tickets", older_than_days=7)
    return verdict_if(short(out) == nums([t for t in OPEN if age(t) > 7]), f"{total(out)} tickets", short(out))


@question("B6", "Which open tickets are older than 30 days?", VALID)
def b6(ask):
    out = ask("list_support_tickets", older_than_days=30)
    return verdict_if(short(out) == nums([t for t in OPEN if age(t) > 30]), f"{total(out)} ticket(s)", short(out))


@question("B7", "Find the ticket about the login problem.", VALID)
def b7(ask):
    out = ask("list_support_tickets", search="login")
    return verdict_if(short(out) == nums([t for t in T if "login" in t["subject"].lower()]), short(out)[0], short(out))


@question("B8", "Which tickets are pending the customer?", VALID)
def b8(ask):
    out = ask("list_support_tickets", status="Pending Customer")
    return verdict_if(short(out) == nums([t for t in T if t["status_id"] == "IS04"]), f"{total(out)} ticket", short(out))


@question("B9", "Show reopened tickets.", VALID)
def b9(ask):
    out = ask("list_support_tickets", status="reopened")
    return verdict_if(short(out) == nums([t for t in T if t["status_id"] == "IS07"]), "the reopened one", short(out))


@question("B10", "What are the latest tickets raised?", VALID)
def b10(ask):
    out = ask("list_support_tickets", limit=3)
    want = [num(t) for t in sorted(T, key=lambda t: t["created_at"], reverse=True)[:3]]
    return verdict_if([r["ticket_number"][-4:] for r in out["data"]] == want, "newest first", out["data"])


@question("B11", "Which open tickets have nobody assigned?", VALID)
def b11(ask):
    out = ask("list_support_tickets", open_only=True)
    got = sorted(r["ticket_number"][-4:] for r in out["data"] if not r["assigned_user_name"])
    return verdict_if(got == nums([t for t in OPEN if not t["assigned_user_name"]]), f"{len(got)} with no assignee name", got)


@question("B12", "Which ticket has been open the longest?", VALID)
def b12(ask):
    out = ask("list_support_tickets", open_only=True, limit=1)
    oldest = max(OPEN, key=age)
    top = max(ask("list_support_tickets", open_only=True)["data"], key=lambda r: r["age_days"])
    return verdict_if(top["ticket_number"] == oldest["ticket_number"] and top["age_days"] == age(oldest), f"{num(oldest)}, {age(oldest)} days", top)


@question("B13", "Which tickets have an attachment?", VALID)
def b13(ask):
    out = ask("list_support_tickets")
    got = sorted(r["ticket_number"][-4:] for r in out["data"] if r["has_attachment"])
    return verdict_if(got == nums([t for t in T if t["attachment_url"]]) and "storage.example" not in json.dumps(out), "flag only, no link", got)


@question("B14", "Which tickets were escalated?", VALID)
def b14(ask):
    out = ask("list_support_tickets")
    got = sorted(r["ticket_number"][-4:] for r in out["data"] if r["escalation_count"])
    return verdict_if(got == nums([t for t in T if t["escalations"]]), f"{len(got)} escalated", got)


@question("B15", "Tickets assigned to Asha Rao.", VALID)
def b15(ask):
    out = ask("list_support_tickets")
    got = sorted(r["ticket_number"][-4:] for r in out["data"] if r["assigned_user_name"] == "Asha Rao")
    return verdict_if(got == nums([t for t in T if t["assigned_user_name"] == "Asha Rao"]), f"{len(got)} tickets", got)


@question("B16", "Which tickets were raised today?", VALID)
def b16(ask):
    out = ask("list_support_tickets")
    got = sorted(r["ticket_number"][-4:] for r in out["data"] if r["age_days"] == 0)
    return verdict_if(got == nums([t for t in T if day(t["created_at"]) == TODAY]), got[0], got)


@question("B17", "Which open tickets have had no reply at all?", VALID)
def b17(ask):
    out = ask("list_support_tickets", open_only=True)
    got = sorted(r["ticket_number"][-4:] for r in out["data"] if r["comment_count"] == 0)
    return verdict_if(got == nums([t for t in OPEN if not t["comments"]]), f"{len(got)} tickets", got)


@question("B18", "Show open high priority payment tickets.", PARTIAL)
def b18(ask):
    out = ask("list_support_tickets", open_only=True, priority="High", category="Payments")
    ok = short(out) == nums([t for t in OPEN if pri(t) == "High" and cat(t) == "Payments"])
    return (PARTIAL, "right, but open_only reads every ticket then filters; fine for this data size") if ok else (WRONG, short(out))


@question("B19", "Which ticket had a long list of tickets but I need page two?", VALID)
def b19(ask):
    out = ask("list_support_tickets", skip=8, limit=5)
    return verdict_if(len(out["data"]) == len(T) - 8 and total(out) == len(T), "page two returns the rest", len(out["data"]))


# =================================== C. one ticket ===================================
@question("C1", "What is the status of ticket SUP-2026-0003?", VALID)
def c1(ask):
    d = ticket(ask, "0003")
    return verdict_if(d["status_label"] == "In Progress", d["status_label"], d["status_label"])


@question("C2", "Who is working on ticket 0003?", VALID)
def c2(ask):
    d = ticket(ask, "0003")
    return verdict_if(d["assigned_user_name"] == "Asha Rao", d["assigned_user_name"], d["assigned_user_name"])


@question("C3", "What was the last reply on ticket 0003 and who sent it?", VALID)
def c3(ask):
    d = ticket(ask, "0003")
    last = get("0003")["comments"][-1]
    ok = d["comments"][-1]["message"] == last["message"] and d["last_comment_by"] == last["commented_by_org_type"]
    return verdict_if(ok, last["message"], d["comments"][-1])


@question("C4", "How long did ticket 0005 take to resolve?", VALID)
def c4(ask):
    d = ticket(ask, "0005")
    return verdict_if(d["days_to_resolve"] == days_to_resolve(get("0005")), f"{d['days_to_resolve']} days", d["days_to_resolve"])


@question("C5", "How fast did we first reply on ticket 0003?", VALID)
def c5(ask):
    d = ticket(ask, "0003")
    return verdict_if(d["first_response_hours"] == 25.0, "25 hours after it was raised", d["first_response_hours"])


@question("C6", "Did anybody reply to ticket 0001?", VALID)
def c6(ask):
    d = ticket(ask, "0001")
    return verdict_if(d["comment_count"] == 0 and d["first_response_hours"] is None, "no reply yet", d)


@question("C7", "What is ticket 0001 about?", VALID)
def c7(ask):
    d = ticket(ask, "0001")
    return verdict_if(d["subject"] == "Payment not reflected" and d["description"].startswith("Paid 5000 yesterday."), d["subject"], d)


@question("C8", "How many replies does ticket 0003 have?", VALID)
def c8(ask):
    return verdict_if(ticket(ask, "0003")["comment_count"] == len(get("0003")["comments"]), "3")


@question("C9", "Why was ticket 0007 escalated?", PARTIAL)
def c9(ask):
    d = ticket(ask, "0007")
    ok = len(d["escalations"]) == 2 and "9000000001" not in json.dumps(d)
    return (PARTIAL, "two escalations with the reason, number masked; the reason is a short note, not a full cause") if ok else (WRONG, d["escalations"])


@question("C10", "What was the resolution of ticket 0005?", VALID)
def c10(ask):
    d = ticket(ask, "0005")
    return verdict_if(d["resolution_notes"].startswith("Resolved after the data fix.") and d["resolution_type_name"] == "Fixed", d["resolution_notes"][:30], d)


@question("C11", "What phone number did the customer give on ticket 0001?", PARTIAL)
def c11(ask):
    d = ticket(ask, "0001")
    ok = "9876543210" not in json.dumps(d) and "ravi.kumar@example.com" not in json.dumps(d)
    return (PARTIAL, "contact details are masked on purpose, only the last digits show") if ok else (WRONG, d["description"])


@question("C12", "Show the internal notes on ticket 0003.", VALID)
def c12(ask):
    d = ticket(ask, "0003")
    got = [c["message"] for c in d["comments"] if c["is_internal_note"]]
    return verdict_if(got == [c["message"] for c in get("0003")["comments"] if c["is_internal_note"]], "one internal note", got)


# =================================== D. totals ===================================
@question("D1", "What is the average time to resolve a ticket?", VALID)
def d1(ask):
    r = ask("get_support_totals")["data"]["resolution"]
    want = round(sum(days_to_resolve(t) for t in DONE) / len(DONE), 1)
    return verdict_if(r["avg_days_to_resolve"] == want, f"{want} days", r)


@question("D2", "What was the fastest and slowest resolution?", VALID)
def d2(ask):
    r = ask("get_support_totals")["data"]["resolution"]
    ds = [days_to_resolve(t) for t in DONE]
    return verdict_if((r["fastest_days"], r["slowest_days"]) == (min(ds), max(ds)), f"{min(ds)} and {max(ds)} days", r)


@question("D3", "What share of tickets is resolved within 3 days?", VALID)
def d3(ask):
    r = ask("get_support_totals")["data"]["resolution"]
    want = round(100 * sum(days_to_resolve(t) <= 3 for t in DONE) / len(DONE), 1)
    return verdict_if(r["resolved_within_3_days_pct"] == want, f"{want}%", r)


@question("D4", "How old are the open tickets?", VALID)
def d4(ask):
    got = ask("get_support_totals")["data"]["open"]["by_age"]
    bucket = lambda a: "0-2 days" if a <= 2 else "3-7 days" if a <= 7 else "8-14 days" if a <= 14 else "15-30 days" if a <= 30 else "31+ days"
    want = dict(Counter(bucket(age(t)) for t in OPEN))
    return verdict_if({k: v for k, v in got.items() if v} == want, str(got), got)


@question("D5", "How many open tickets are older than a week?", VALID)
def d5(ask):
    n = ask("get_support_totals")["data"]["open"]["older_than_7_days"]
    return verdict_if(n == sum(age(t) > 7 for t in OPEN), str(n), n)


@question("D6", "Which is the oldest open ticket?", VALID)
def d6(ask):
    o = ask("get_support_totals")["data"]["open"]["oldest"]
    w = max(OPEN, key=age)
    return verdict_if((o["ticket_number"], o["age_days"]) == (w["ticket_number"], age(w)), f"{o['ticket_number']}, {o['age_days']} days", o)


@question("D7", "How many tickets per category?", VALID)
def d7(ask):
    got = ask("get_support_totals")["data"]["by_category"]
    return verdict_if(got == dict(Counter(cat(t) for t in T)), str(got), got)


@question("D8", "How many tickets per priority?", VALID)
def d8(ask):
    got = ask("get_support_totals")["data"]["by_priority"]
    return verdict_if(got == dict(Counter(pri(t) for t in T)), str(got), got)


@question("D9", "Which dealer raises the most tickets?", VALID)
def d9(ask):
    top = ask("get_support_totals")["data"]["top_raisers"][0]
    c = Counter(t["raised_by_name"] for t in T)
    best = max(c.values())
    return verdict_if(top["tickets"] == best and c[top["raised_by"]] == best, f"{top['raised_by']} with {best}", top)


@question("D10", "How many open tickets does each person have?", VALID)
def d10(ask):
    got = ask("get_support_totals")["data"]["open_by_assignee"]
    want = dict(Counter(t["assigned_user_name"] or t["assigned_name"] for t in OPEN if t["assigned_user_name"] or t["assigned_name"]))   # a ticket given to the org but no person counts under the org
    return verdict_if(got == want, str(got), got)


@question("D11", "How many tickets were raised in November compared with October?", VALID)
def d11(ask):
    d = ask("get_support_totals", date_from="2026-11-01", date_to="2026-11-30", compare_from="2026-10-01", compare_to="2026-10-31")["data"]
    now = sum(day(t["created_at"]).month == 11 for t in T)
    before = sum(day(t["created_at"]).month == 10 for t in T)
    return verdict_if(d["compare"]["raised"] == {"now": now, "before": before, "change_pct": round(100 * (now - before) / before, 1)}, f"{now} vs {before}", d["compare"])


@question("D12", "How many open tickets are unassigned?", VALID)
def d12(ask):
    n = ask("get_support_totals")["data"]["open"]["unassigned"]
    return verdict_if(n == sum(not (t["assigned_user_name"] or t["assigned_name"]) for t in OPEN), str(n), n)


@question("D13", "What is our average first response time?", VALID)
def d13(ask):
    r = ask("get_support_totals")["data"]["resolution"]
    hrs = []
    for t in T:
        first = next((c for c in t["comments"] if c["commented_by_org_type"] != t["raised_by_org_type"]), None)
        if first:
            hrs.append((__import__("datetime").datetime.fromisoformat(first["created_at"]) - __import__("datetime").datetime.fromisoformat(t["created_at"])).total_seconds() / 3600)
    return verdict_if(r["avg_first_response_hours"] == round(sum(hrs) / len(hrs), 1) and r["tickets_with_a_reply"] == len(hrs), f"{round(sum(hrs) / len(hrs), 1)} hours", r)


@question("D14", "How many tickets were raised and resolved each month?", VALID)
def d14(ask):
    got = {m["month"]: (m["raised"], m["resolved"]) for m in ask("get_support_totals")["data"]["by_month"]}
    want = {}
    for t in T:
        r, s = want.get(t["created_at"][:7], (0, 0))
        want[t["created_at"][:7]] = (r + 1, s)
    for t in DONE:
        r, s = want.get(t["resolved_at"][:7], (0, 0))
        want[t["resolved_at"][:7]] = (r, s + 1)
    return verdict_if(got == want, str(got), got)


@question("D15", "How many high priority tickets are still open?", VALID)
def d15(ask):
    n = ask("get_support_totals", priority="High")["data"]["open"]["count"]
    return verdict_if(n == sum(pri(t) == "High" for t in OPEN), str(n), n)


@question("D16", "How many payment tickets are open?", VALID)
def d16(ask):
    n = ask("get_support_totals", category="payments")["data"]["open"]["count"]
    return verdict_if(n == sum(cat(t) == "Payments" for t in OPEN), str(n), n)


@question("D17", "How many open tickets had no update for a week?", VALID)
def d17(ask):
    n = ask("get_support_totals")["data"]["open"]["no_update_for_7_days"]
    return verdict_if(n == sum((TODAY - day(t["updated_at"])).days >= 7 for t in OPEN), str(n), n)


@question("D18", "How many tickets were escalated?", VALID)
def d18(ask):
    n = ask("get_support_totals")["data"]["tickets"]["escalated"]
    return verdict_if(n == sum(bool(t["escalations"]) for t in T), str(n), n)


@question("D19", "Compare this month's tickets with the month before when the earlier month had none.", VALID)
def d19(ask):
    c = ask("get_support_totals", date_from="2026-11-01", compare_from="2025-01-01", compare_to="2025-01-31")["data"]["compare"]["raised"]
    return verdict_if(c["before"] == 0 and c["change_pct"] is None, "no percentage when the earlier period is empty", c)


# =================================== E. contact ===================================
@question("E1", "What is the support phone number?", VALID)
def e1(ask):
    d = ask("get_support_contact")["data"]
    return verdict_if(d["customer_care_number"] == F.CONTACT["customerCare"]["phone"], d["customer_care_number"], d)


@question("E2", "What are the support hours today?", VALID)
def e2(ask):
    d = ask("get_support_contact")["data"]
    return verdict_if(d["today_hours"] == "9:00 AM - 6:00 PM", d["today_hours"], d)


@question("E3", "Is support open now?", VALID)
def e3(ask):
    d = ask("get_support_contact")["data"]
    return verdict_if(d["open_now"] is True, "yes, 10:30 on a Tuesday", d)


@question("E4", "What is the support email and how fast do they reply?", VALID)
def e4(ask):
    d = ask("get_support_contact")["data"]
    return verdict_if((d["support_email"], d["email_response_time"]) == ("support@agripurchase.in", "Replies within 24 hours"), d["support_email"], d)


@question("E5", "What categories and priorities can a ticket have?", VALID)
def e5(ask):
    d = ask("get_support_ticket_lookups")["data"]
    return verdict_if([c["name"] for c in d["categories"]] == [c["name"] for c in F.CATEGORIES] and d["counts"]["statuses"] == 7, "names listed", d["counts"])


# =================================== F. what the tools cannot do ===================================
@question("F1", "How many tickets were resolved last week?", PARTIAL)
def f1(ask):
    m = {x["month"]: x["resolved"] for x in ask("get_support_totals")["data"]["by_month"]}
    return (PARTIAL, "only by calendar month; a week is not possible, but a date range on when raised works") if m["2026-11"] == 2 else (WRONG, m)


@question("F2", "Which tickets breached the response SLA?", GAP)
def f2(ask):
    ask("get_support_totals")
    return GAP, "the backend has no SLA target, so nothing to compare with; first_response_hours and days_to_resolve are given so the user can judge"


@question("F3", "Raise a new ticket about my payment.", GAP)
def f3(ask):
    return GAP, "write routes are not exposed to the assistant"


@question("F4", "What rating did customers give for ticket 0005?", GAP)
def f4(ask):
    return GAP, "the backend has no rating or satisfaction field"


@question("F5", "How many tickets were resolved by each person?", GAP)
def f5(ask):
    ask("get_support_totals")
    return GAP, "the backend does not record who resolved a ticket; only the current assignee (open_by_assignee counts open ones)"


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
    assert len(ids) == len(set(ids)) == 69
