"""Ask the partner activity tools (PRT006, PRT017) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true answer is
worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL, GAP or WRONG
(a bug: the test fails). A GAP is a question the tools deliberately do not answer (a person's contact details, a write), and the
check confirms the private value is not in anything the tools return. No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import pytest

from tests import partner_activities_fixture as F
from tests.test_core import CTX, invoke
from tools.partner import order_metrics as om

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
A = F.ACTIVITIES
IST = timezone(timedelta(hours=5, minutes=30))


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
        with mock.patch.object(om, "_today", return_value=F.TODAY), mock.patch.object(om, "_now", return_value=F.NOW):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


# ---- the truth, from the data without any tool code --------------------------------------------------
def dt(s):
    return datetime.fromisoformat(s) if s else None


def day(s):
    return dt(s).astimezone(IST).date() if s else None


def ids(rows):
    return sorted(a["activity_id"][-2:] for a in rows)


def got(out):
    return sorted(r["activity_id"][-2:] for r in out["data"])


def where(pred):
    return [a for a in A if pred(a)]


def upcoming(a):
    return a["status_id"] in ("PLANNED", "PENDING", "APPROVED") and dt(a["start_datetime"]) > F.NOW


def past_end(a):
    return a["status_id"] == "APPROVED" and dt(a["end_datetime"]) < F.NOW and not a["completion_requested"]


def days_to_start(a):
    return (day(a["start_datetime"]) - F.TODAY).days


def one(ask, tool, **args):
    return ask(tool, **args)["data"]


def same(out, truth) -> bool:
    return got(out) == ids(truth) and out["note"]["rows_total"] == len(truth)


# =================================== A. counts ===================================
@question("A1", "How many activities do I have?", VALID)
def a1(ask):
    n = one(ask, "get_activity_summary")["total"]
    return (VALID, str(n)) if n == len(A) else (WRONG, n)


@question("A2", "How many activities are waiting for approval?", VALID)
def a2(ask):
    n, t = one(ask, "get_activity_summary")["awaiting_approval"], len(where(lambda a: a["status_id"] == "PENDING"))
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A3", "How many activities are completed, and what share is that?", VALID)
def a3(ask):
    s, t = one(ask, "get_activity_summary"), len(where(lambda a: a["status_id"] == "COMPLETED"))
    return (VALID, f"{t}, {s['completed_pct']}%") if s["completed"] == t and s["completed_pct"] == round(t * 100 / len(A), 1) else (WRONG, s)


@question("A4", "How many activities are in the pipeline (planned, pending or approved)?", VALID)
def a4(ask):
    n, t = one(ask, "get_activity_summary")["active"], len(where(lambda a: a["status_id"] in ("PLANNED", "PENDING", "APPROVED")))
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A5", "How many completion requests are waiting for approval?", VALID)
def a5(ask):
    n, t = one(ask, "get_activity_summary")["completion_requested"], len(where(lambda a: a["completion_requested"]))
    return (VALID, f"{n}, read in a second call because the backend summary has no bucket for them") if n == t else (WRONG, f"{n} vs {t}")


@question("A6", "How many activities were rejected, and how many are still drafts?", VALID)
def a6(ask):
    s = one(ask, "get_activity_summary")
    t = (len(where(lambda a: a["status_id"] == "REJECTED")), len(where(lambda a: a["status_id"] == "DRAFT")))
    return (VALID, f"{t}") if (s["rejected"], s["draft"]) == t else (WRONG, s)


# =================================== B. finding activities ===================================
@question("B1", "Show the planned activities.", VALID)
def b1(ask):
    out, t = ask("list_activities", status_id="PLANNED"), where(lambda a: a["status_id"] == "PLANNED")
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, got(out))


@question("B2", "Show activities waiting for completion approval.", VALID)
def b2(ask):
    out, t = ask("list_activities", completion_requested=True), where(lambda a: a["completion_requested"])
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, got(out))


@question("B3", "Show activities in the North territory.", VALID)
def b3(ask):
    out, t = ask("list_activities", territory="North", limit=100), where(lambda a: a["territory"] == "North")
    return (VALID, f"{len(t)} activities") if same(out, t) else (WRONG, got(out))


@question("B4", "Show the training activities.", VALID)
def b4(ask):
    out, t = ask("list_activities", type_id="TRAINING"), where(lambda a: a["type_id"] == "TRAINING")
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, got(out))


@question("B5", "Which activities are assigned to Ravi?", VALID)
def b5(ask):
    out, t = ask("list_activities", search="ravi", limit=100), where(lambda a: a["employee_name"] == "Ravi Patil")
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, got(out))


@question("B6", "Which activities start in the next 7 days?", VALID)
def b6(ask):
    out, t = ask("list_activities", upcoming_days=7), where(lambda a: upcoming(a) and days_to_start(a) <= 7)
    return (VALID, f"{ids(t)}, read across every page by the tool") if same(out, t) else (WRONG, f"{got(out)} vs {ids(t)}")


@question("B7", "Which approved activities have ended but are not completed?", VALID)
def b7(ask):
    out, t = ask("list_activities", past_end_only=True), where(past_end)
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, f"{got(out)} vs {ids(t)}")


@question("B8", "Which activities have waited for approval for 5 days or more?", VALID)
def b8(ask):
    out = ask("list_activities", waiting_approval_days=5)
    t = where(lambda a: a["status_id"] == "PENDING" and (F.TODAY - day(a["submitted_at"])).days >= 5)
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, f"{got(out)} vs {ids(t)}")


@question("B9", "Which activities start in December?", VALID)
def b9(ask):
    out = ask("list_activities", start_from="2026-12-01", start_to="2026-12-31", limit=100)
    t = where(lambda a: day(a["start_datetime"]).strftime("%Y-%m") == "2026-12")
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, f"{got(out)} vs {ids(t)}")


@question("B10", "Show the activities assigned to me.", VALID)
def b10(ask):
    out, t = ask("list_assigned_activities"), where(lambda a: a["assigned_to_user_id"] == "uuid-asha")
    return (VALID, f"{ids(t)}") if same(out, t) else (WRONG, got(out))


# =================================== C. one activity ===================================
@question("C1", "What is activity ACT00001?", VALID)
def c1(ask):
    d = one(ask, "get_activity", activity_id="ACT00001")
    ok = (d["name"], d["type_name"], d["status_name"], d["budget"], d["employee_name"]) == ("Training 01", "Training", "Completed", 10000.0, "Asha Rao")
    return (VALID, "name, type, status, budget, owner") if ok else (WRONG, d["name"])


@question("C2", "Who rejected activity ACT00006 and why?", VALID)
def c2(ask):
    d = one(ask, "get_activity", activity_id="ACT00006")
    step = next(h for h in d["history"] if h["action"] == "REJECTED")
    ok = d["rejection_reason"] == "Budget too high" == step["remarks"] and step["actor_name"] == "Priya Admin" and step["actor_role"] == "Partner Admin"
    return (VALID, "Priya Admin (Partner Admin): Budget too high") if ok else (WRONG, step)


@question("C3", "How long did approval of ACT00002 take?", VALID)
def c3(ask):
    out = ask("get_activity_history", activity_id="ACT00002")
    t = (dt(F.BY_ID["ACT00002"]["approved_at"]) - dt(F.BY_ID["ACT00002"]["submitted_at"])).total_seconds() / 86400
    return (VALID, f"{out['note']['timeline']['approval_days']} days") if out["note"]["timeline"]["approval_days"] == round(t, 1) else (WRONG, out["note"])


@question("C4", "How many days did ACT00010 take to complete?", VALID)
def c4(ask):
    a = F.BY_ID["ACT00010"]
    t = round((dt(a["completed_at"]) - dt(a["created_at"])).total_seconds() / 86400, 1)
    v = ask("list_activities", search="ACT00010")["data"][0]["days_to_complete"]
    return (VALID, f"{v} days from creation to completion") if v == t else (WRONG, f"{v} vs {t}")


@question("C5", "Was ACT00001 completed on time?", VALID)
def c5(ask):
    d = one(ask, "get_activity", activity_id="ACT00001")
    a = F.BY_ID["ACT00001"]
    t = dt(a["completed_at"]) <= dt(a["end_datetime"])
    return (VALID, f"{d['completed_on_time']} (completed after its end time)") if d["completed_on_time"] is t is False else (WRONG, d["completed_on_time"])


@question("C6", "How many days until ACT00004 starts?", VALID)
def c6(ask):
    d = one(ask, "get_activity", activity_id="ACT00004")
    return (VALID, f"{d['days_to_start']} days") if d["days_to_start"] == days_to_start(F.BY_ID["ACT00004"]) and d["phase"] == "upcoming" else (WRONG, d["days_to_start"])


@question("C7", "Which products were shown at ACT00002?", VALID)
def c7(ask):
    d = one(ask, "get_activity", activity_id="ACT00002")
    return (VALID, "Urea (Agtive), 10") if d["showcase_products"] == [{"product_name": "Urea", "brand_name": "Agtive", "quantity": 10}] else (WRONG, d["showcase_products"])


@question("C8", "How many dealers were invited to ACT00004?", VALID)
def c8(ask):
    n = ask("list_activities", search="ACT00004")["data"][0]["target_dealer_count"]
    return (VALID, str(n)) if n == len(F.BY_ID["ACT00004"]["target_dealer_ids"]) else (WRONG, n)


@question("C9", "Who was the trainer at ACT00001, and what was learned?", VALID)
def c9(ask):
    d = one(ask, "get_activity", activity_id="ACT00001")["details_summary"]["training_detail"]
    return (VALID, f"{d}") if d == {"trainer_name": "Dr Iyer", "learning_outcomes": "Dose and timing"} else (WRONG, d)


@question("C10", "How many people took part in ACT00001?", VALID)
def c10(ask):
    d = one(ask, "get_activity", activity_id="ACT00001")
    return (VALID, f"{d['participant_count']} (a count; their names are not shown)") if d["participant_count"] == 5 == d["section_row_counts"]["training_participant"] else (WRONG, d)


# =================================== D. approvals and completion ===================================
@question("D1", "How long does approval take on average?", VALID)
def d1(ask):
    v = one(ask, "get_activity_totals")["approvals"]["avg_days_to_decide"]
    spans = [(dt(a["approved_at"] or a["rejected_at"]) - dt(a["submitted_at"])).total_seconds() / 86400 for a in A if a["approved_at"] or a["rejected_at"]]
    spans = [round(s, 1) for s in spans]
    return (VALID, f"{v} days over {len(spans)} decided activities") if v == round(sum(spans) / len(spans), 1) else (WRONG, v)


@question("D2", "What is the rejection rate?", VALID)
def d2(ask):
    v = one(ask, "get_activity_totals")["approvals"]["rejection_rate_pct"]
    decided = len(where(lambda a: a["approved_at"] or a["rejected_at"]))
    t = round(len(where(lambda a: a["status_id"] == "REJECTED")) * 100 / decided, 1)
    return (VALID, f"{v}% of decided") if v == t else (WRONG, f"{v} vs {t}")


@question("D3", "Which activity has been waiting for approval longest?", VALID)
def d3(ask):
    w = one(ask, "get_activity_totals")["approvals"]["oldest_waiting"][0]
    pend = max(where(lambda a: a["status_id"] == "PENDING"), key=lambda a: (F.TODAY - day(a["submitted_at"])).days)
    return (VALID, f"{w['activity_id']}, {w['days_waiting']} days") if w["activity_id"] == pend["activity_id"] and w["days_waiting"] == (F.TODAY - day(pend["submitted_at"])).days else (WRONG, w)


@question("D4", "What is the completion rate by activity type?", VALID)
def d4(ask):
    got_ = {g["name"]: g["completion_rate_pct"] for g in one(ask, "get_activity_totals")["by_type"]}
    t = {}
    for a in A:
        n, c = t.get(a["type_name"], (0, 0))
        t[a["type_name"]] = (n + 1, c + (a["status_id"] == "COMPLETED"))
    t = {k: round(c * 100 / n, 1) for k, (n, c) in t.items()}
    return (VALID, f"{got_}") if got_ == t else (WRONG, f"{got_} vs {t}")


@question("D5", "What share of completed activities finished on time?", VALID)
def d5(ask):
    v = one(ask, "get_activity_totals")["completion"]["on_time_pct"]
    done = where(lambda a: a["status_id"] == "COMPLETED")
    t = round(sum(dt(a["completed_at"]) <= dt(a["end_datetime"]) for a in done) * 100 / len(done), 1)
    return (VALID, f"{v}% (the backend completes an approved activity by itself 30 minutes after its end, so those count as late)") if v == t else (WRONG, f"{v} vs {t}")


@question("D6", "How long does an activity take from creation to completion?", VALID)
def d6(ask):
    v = one(ask, "get_activity_totals")["completion"]["avg_days_to_complete"]
    spans = [round((dt(a["completed_at"]) - dt(a["created_at"])).total_seconds() / 86400, 1) for a in A if a["status_id"] == "COMPLETED"]
    return (VALID, f"{v} days") if v == round(sum(spans) / len(spans), 1) else (WRONG, f"{v} vs {spans}")


# =================================== E. schedule, budget, owners, places ===================================
@question("E1", "How many activities start in the next 7 and 30 days?", VALID)
def e1(ask):
    u = one(ask, "get_activity_totals")["upcoming"]
    t = (len(where(lambda a: upcoming(a) and days_to_start(a) <= 7)), len(where(lambda a: upcoming(a) and days_to_start(a) <= 30)))
    return (VALID, f"{t}") if (u["next_7_days"], u["next_30_days"]) == t else (WRONG, u)


@question("E2", "What is my total activity budget, and the average?", VALID)
def e2(ask):
    b = one(ask, "get_activity_totals")["budget"]
    total = sum(a["budget"] for a in A)
    return (VALID, f"{b['total']} total, {b['avg_per_activity']} average") if (b["total"], b["avg_per_activity"]) == (total, round(total / len(A), 2)) else (WRONG, b)


@question("E3", "Which activity type has the biggest budget?", VALID)
def e3(ask):
    by = {g["name"]: g["budget"] for g in one(ask, "get_activity_totals")["by_type"]}
    t: dict[str, float] = {}
    for a in A:
        t[a["type_name"]] = t.get(a["type_name"], 0) + a["budget"]
    return (VALID, f"{max(by, key=by.get)}: {max(by.values())}") if by == t else (WRONG, f"{by} vs {t}")


@question("E4", "Which employee has the most open activities?", VALID)
def e4(ask):
    owners = one(ask, "get_activity_totals")["by_owner"]
    t: dict[str, int] = {}
    for a in A:
        if a["status_id"] in ("PLANNED", "PENDING", "APPROVED"):
            t[a["employee_name"]] = t.get(a["employee_name"], 0) + 1
    best = max(o["open"] for o in owners)
    ok = {o["name"]: o["open"] for o in owners} == t and best == max(t.values())
    return (VALID, f"{[o['name'] for o in owners if o['open'] == best]} with {best} (a tie)") if ok else (WRONG, owners)


@question("E5", "How many activities do I have per month?", VALID)
def e5(ask):
    got_ = {m["month"]: m["activities"] for m in one(ask, "get_activity_totals")["by_month"]}
    t: dict[str, int] = {}
    for a in A:
        t[day(a["start_datetime"]).strftime("%Y-%m")] = t.get(day(a["start_datetime"]).strftime("%Y-%m"), 0) + 1
    return (VALID, f"{got_}, by start month") if got_ == t else (WRONG, f"{got_} vs {t}")


@question("E6", "Which state has the most activities?", VALID)
def e6(ask):
    by = {g["name"]: g["activities"] for g in one(ask, "get_activity_totals")["by_state"]}
    t: dict[str, int] = {}
    for a in A:
        t[a["state"]] = t.get(a["state"], 0) + 1
    return (VALID, f"{max(by, key=by.get)}") if by == t else (WRONG, f"{by} vs {t}")


@question("E7", "How many activities do I have in total for training in November?", VALID)
def e7(ask):
    d = one(ask, "get_activity_totals", type_id="TRAINING", start_from="2026-11-01", start_to="2026-11-30")
    t = where(lambda a: a["type_id"] == "TRAINING" and day(a["start_datetime"]).strftime("%Y-%m") == "2026-11")
    return (VALID, f"{len(t)}") if d["activities"]["count"] == len(t) else (WRONG, d["activities"]["count"])


# =================================== F. attendance and feedback ===================================
def attendance():
    done = {k: v for k, v in F.ENROLLMENTS.items()}
    enrolled = sum(sum(1 for r in v["data"] if r["enrolled"]) for v in done.values())
    attended = sum(sum(1 for r in v["data"] if r["attendance_marked"]) for v in done.values())
    return enrolled, attended


@question("F1", "What is our attendance rate across completed activities?", VALID)
def f1(ask):
    o = one(ask, "get_activity_participation")["overall"]
    enrolled, attended = attendance()
    return (VALID, f"{o['attendance_rate_pct']}% ({attended} of {enrolled})") if (o["enrolled"], o["attended"], o["attendance_rate_pct"]) == (enrolled, attended, round(attended * 100 / enrolled, 1)) else (WRONG, o)


@question("F2", "Which activity had the best attendance, and which the worst?", VALID)
def f2(ask):
    d = one(ask, "get_activity_participation")
    rates = {k: sum(r["attendance_marked"] for r in v["data"] if r["enrolled"]) / sum(1 for r in v["data"] if r["enrolled"]) for k, v in F.ENROLLMENTS.items()}
    return (VALID, f"best {d['best_attendance']['activity_id']}, worst {d['worst_attendance']['activity_id']}") if (
        d["best_attendance"]["activity_id"], d["worst_attendance"]["activity_id"]) == (max(rates, key=rates.get), min(rates, key=rates.get)) else (WRONG, d["best_attendance"])


@question("F3", "How do dealers rate our events on average?", VALID)
def f3(ask):
    o = one(ask, "get_activity_participation")["overall"]
    per = [sum(r["feedback_rating"] for r in v["data"] if r["feedback_rating"]) / sum(1 for r in v["data"] if r["feedback_rating"]) for v in F.ENROLLMENTS.values()
           if any(r["feedback_rating"] for r in v["data"])]
    return (VALID, f"{o['average_rating']} (the average of each activity's average)") if o["average_rating"] == round(sum(per) / len(per), 2) else (WRONG, o)


@question("F4", "Which dealers attended ACT00001?", VALID)
def f4(ask):
    d = one(ask, "get_activity_enrollments", activity_id="ACT00001")
    names = sorted(r["dealer_name"] for r in d["data"] if r["participation"].startswith("Attended"))
    t = sorted(r["dealer_name"] for r in F.ENROLLMENTS["ACT00001"]["data"] if r["attendance_marked"])
    return (VALID, f"{t}") if names == t else (WRONG, names)


@question("F5", "Which invited dealers did not enrol in ACT00001, and what is the attendance rate?", VALID)
def f5(ask):
    f = one(ask, "get_activity_enrollments", activity_id="ACT00001")["figures"]
    ok = f["invited_not_enrolled"] == 1 and f["attendance_rate_pct"] == 66.7 and f["enrolled_not_attended"] == 1
    return (VALID, "1 invited dealer did not enrol; 66.7% of those enrolled attended") if ok else (WRONG, f)


@question("F6", "Which activities did nobody attend?", PARTIAL)
def f6(ask):
    d = one(ask, "get_activity_participation")
    zero = sorted(r["activity_id"] for r in d["activities"] if r["enrolled"] and not r["attended"])
    if zero != ["ACT00010"] or d["overall"]["activities_nobody_attended"] != 1:
        return WRONG, zero
    return PARTIAL, "right for the newest 40 completed activities; an activity nobody enrolled in is not counted, and the tool reads at most 40"


# =================================== G. analytics (PRT017) ===================================
@question("G1", "What is my activity completion rate and how has it moved?", VALID)
def g1(ask):
    k = one(ask, "get_activity_analytics")["kpis"]["activity_completion_rate"]
    return (VALID, f"{k['value']}%, {k['trend']} {k['change_percent']}%") if (k["value"], k["change_percent"], k["trend"]) == (25.0, 50.0, "up") else (WRONG, k)


@question("G2", "Which activity type completes least?", VALID)
def g2(ask):
    s = one(ask, "get_activity_analytics")["charts_summary"]["lowest_completion_type"]
    return (VALID, f"{s['type_name']} ({s['completed']} of {s['planned']})") if (s["type_name"], s["completion_rate_pct"]) == ("Product Demo", 0.0) else (WRONG, s)


@question("G3", "Which employee has the best completion rate?", VALID)
def g3(ask):
    s = one(ask, "get_activity_analytics")["charts_summary"]["best_employee"]
    return (VALID, f"{s['employee_name']}, {s['completion_rate']}%") if s == {"employee_name": "Asha Rao", "completion_rate": 50.0} else (WRONG, s)


@question("G4", "Which region is least covered?", VALID)
def g4(ask):
    s = one(ask, "get_activity_analytics")["charts_summary"]["least_covered"]
    return (VALID, f"{s['name']}, {s['coverage_rate']}%") if s == {"name": "Karnataka", "coverage_rate": 0.0} else (WRONG, s)


@question("G5", "How many assigned activities are not completed in the period?", VALID)
def g5(ask):
    c = one(ask, "get_activity_analytics")["counts"]
    return (VALID, f"{c['not_completed']} of {c['assigned']}") if c["not_completed"] == c["assigned"] - c["completed"] == 6 else (WRONG, c)


@question("G6", "When were most activities completed?", VALID)
def g6(ask):
    s = one(ask, "get_activity_analytics")["charts_summary"]
    return (VALID, f"{s['busiest_period']}") if s["busiest_period"] == {"period": "2026-12", "completed": 3} else (WRONG, s)


# =================================== H. lookups ===================================
@question("H1", "What kinds of activity are there?", VALID)
def h1(ask):
    out = ask("list_activity_types")
    return (VALID, f"{[t['name'] for t in out['data']]}") if sorted(t["name"] for t in out["data"]) == sorted(v[0] for v in F.TYPES.values()) else (WRONG, out["data"])


@question("H2", "Which territories do we hold activities in?", VALID)
def h2(ask):
    out = ask("list_activity_territories")
    return (VALID, f"{out['data']}") if out["data"] == sorted({a["territory"] for a in A}) else (WRONG, out["data"])


@question("H3", "Who can I assign an activity to?", VALID)
def h3(ask):
    out = ask("list_activity_assignees")
    return (VALID, f"{[p['name'] for p in out['data']]}, no contact details") if sorted(p["name"] for p in out["data"]) == sorted(F.EMPLOYEES) else (WRONG, out["data"])


# =================================== I. what the tools do not answer ===================================
def none_of(ask, tool_args, *values):
    text = json.dumps([ask(t, **a) for t, a in tool_args])
    return [v for v in values if v in text]


@question("I1", "What is the assigned employee's mobile number or email?", GAP)
def i1(ask):
    leaked = none_of(ask, [("list_activities", {}), ("get_activity", {"activity_id": "ACT00001"}), ("list_activity_assignees", {})], "9111100001", "asha.rao@example.com")
    return (GAP, "never answered: contact details are not in any activity tool's output") if not leaked else (WRONG, leaked)


@question("I2", "Give me the names and phone numbers of the farmers who attended ACT00001.", GAP)
def i2(ask):
    leaked = none_of(ask, [("get_activity", {"activity_id": "ACT00001"}), ("get_activity_enrollments", {"activity_id": "ACT00001"})], "Farmer 0", "98000000", "Mr Contact", "9333300001")
    return (GAP, "only counts and dealer names are shown, never the people or their numbers") if not leaked else (WRONG, leaked)


@question("I3", "Where exactly was ACT00002 held (address, coordinates)?", GAP)
def i3(ask):
    leaked = none_of(ask, [("get_activity", {"activity_id": "ACT00002"}), ("list_activities", {})], "Plot 12", "18.52", "73.85", "411001")
    return (GAP, "only the territory, state, zone and cluster are shown") if not leaked else (WRONG, leaked)


@question("I4", "Show me the photos and files attached to ACT00001.", GAP)
def i4(ask):
    leaked = none_of(ask, [("get_activity", {"activity_id": "ACT00001"})], "blob.example.com", "SECRET")
    return (GAP, "media routes are not exposed (any logged-in user can read any activity's media by id); no link comes out") if not leaked else (WRONG, leaked)


@question("I5", "Approve activity ACT00003.", GAP)
def i5(ask):
    from tools import REGISTRY
    names = {t.name for t in REGISTRY}
    return (GAP, "a write: approve, reject and complete are built in activity_actions.py but never bound") if not names & {"approve_activity", "reject_activity", "complete_activity", "reject_activity_completion"} else (WRONG, "a write tool is bound")


@question("I6", "How many dealers gave a rating of 4 or more, across all events?", PARTIAL)
def i6(ask):
    d = one(ask, "get_activity_participation")
    t = sum(1 for v in F.ENROLLMENTS.values() for r in v["data"] if (r["feedback_rating"] or 0) >= 4)
    if d["overall"]["gave_feedback"] != 3:
        return WRONG, d["overall"]
    return PARTIAL, f"the tool gives how many gave feedback (3) and the average rating, not how many rated 4 or more ({t}): the ratings of single dealers are only in get_activity_enrollments, one activity at a time"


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
    ids_ = [q[0] for q in QUESTIONS]
    assert len(ids_) == len(set(ids_)) == 60
