"""Ask the partner employee tools (PRT002) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true answer is
worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL, GAP or WRONG
(a bug: the test fails). A GAP can be deliberate: a question for someone's full contact details, password or ID numbers is never
answered, and the check confirms the tools really do not give them out. No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta
from unittest import mock

import pytest

from tests.fixtures.partner import employees as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY = F.TODAY
PEOPLE = F.PEOPLE
PRIVATE = [p["email"] for p in PEOPLE] + [p["mobile"] for p in PEOPLE] + ["password_hash", "$2b$", "geetha.partner@example.com",
          "9000011111", "10.0.0.", "ABCDE1234F"]


def question(qid: str, text: str, expected: str):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __init__(self):
        self.calls: list[str] = []
        self.text = ""

    def __call__(self, tool: str, **args) -> dict:
        self.calls.append(tool)
        with mock.patch.object(order_metrics, "_today", return_value=TODAY):
            content = invoke(tool, args, F.backend, CTX).content
        self.text += content
        return json.loads(content)


# ---- the truth, from the data, without any tool code ----------------------------------------------------
def label(p) -> str:
    s = p["status"].lower()
    return "Inactive" if s == "inactive" else ("Deactivated" if p["is_active"] is False else s.capitalize())


def login_day(p):
    return (datetime.fromisoformat(p["last_login"]) + timedelta(hours=5, minutes=30)).date() if p["last_login"] else None


def days_since_login(p):
    d = login_day(p)
    return (TODAY - d).days if d else None


names = lambda people: sorted(p["name"] for p in people)
role_of = lambda p: F.ROLE_NAME.get(p["role_id"])
team_of = lambda p: F.TEAM_NAME.get(p["team_id"])
rows = lambda out: out["data"]
total = lambda out: out["note"]["rows_total"]
row_names = lambda out: sorted(r["name"] for r in out["data"])


# =================================== A. headcount and status ===================================
@question("A1", "How many employees do I have?", VALID)
def a1(ask):
    out = ask("get_employee_summary")
    ok = out["data"]["total"] == len(PEOPLE) and "signed-in user" in out["note"]["scope"]
    return (VALID, f"{out['data']['total']} (the signed-in user is not counted)") if ok else (WRONG, out["data"])


@question("A2", "How many employees are active, inactive, pending or deactivated?", VALID)
def a2(ask):
    got = ask("get_employee_totals")["data"]["by_status"]
    t = dict(Counter(label(p) for p in PEOPLE))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("A3", "How many accounts are deactivated?", VALID)
def a3(ask):
    got = ask("get_employee_totals")["data"]["by_status"].get("Deactivated", 0)
    t = len([p for p in PEOPLE if not p["is_active"] and p["status"] != "inactive"])
    return (VALID, str(got)) if got == t else (WRONG, f"{got} vs {t}")


@question("A4", "What share of my staff is active?", VALID)
def a4(ask):
    got = ask("get_employee_totals")["data"]["active_pct"]
    t = round(len([p for p in PEOPLE if label(p) == "Active"]) * 100 / len(PEOPLE), 1)
    return (VALID, f"{got}%, each person counted once") if got == t else (WRONG, f"{got} vs {t}")


@question("A5", "Do the employee counts add up to the total?", VALID)
def a5(ask):
    s = ask("get_employee_summary")
    d = s["data"]
    t = d["active"] + d["inactive"] + d["pending"] + d["deactivated"] - d["total"]
    ok = d["buckets_overlap"] == t == 1 and "both active and deactivated" in s["note"]["overlap"]
    return (VALID, "they do not: one deactivated person is counted twice, and the tool says so") if ok else (WRONG, d)


@question("A6", "How many people are in each team?", VALID)
def a6(ask):
    got = ask("get_employee_totals")["data"]["by_team"]
    t = dict(Counter(team_of(p) or "No team" for p in PEOPLE))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("A7", "How many people hold each role?", VALID)
def a7(ask):
    got = ask("get_employee_totals")["data"]["by_role"]
    t = dict(Counter(role_of(p) for p in PEOPLE))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("A8", "How many reporting managers do I have, and who are they?", VALID)
def a8(ask):
    got = ask("get_employee_totals")["data"]["managers"]
    t = names([p for p in PEOPLE if p["is_manager"]])
    return (VALID, f"{got['count']}: {got['names']}") if got["names"] == t and got["count"] == len(t) else (WRONG, f"{got} vs {t}")


@question("A9", "Who has no reporting manager?", VALID)
def a9(ask):
    got = ask("get_employee_totals")["data"]["without_reporting_manager"]
    t = names([p for p in PEOPLE if not p["manager_user_id"] and not p["is_manager"]])
    return (VALID, f"{got['names']}") if got["names"] == t else (WRONG, f"{got['names']} vs {t}")


@question("A10", "How many people joined in the last 30 days, and in the last 90?", VALID)
def a10(ask):
    got = ask("get_employee_totals")["data"]["joined"]
    created = lambda p: date.fromisoformat(p["created_at"][:10])
    t = {"last_30_days": len([p for p in PEOPLE if (TODAY - created(p)).days <= 30]), "last_90_days": len([p for p in PEOPLE if (TODAY - created(p)).days <= 90])}
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


# =================================== B. finding people ===================================
@question("B1", "Who works for me?", VALID)
def b1(ask):
    out = ask("list_employees", limit=100)
    return (VALID, f"{total(out)} people") if row_names(out) == names(PEOPLE) and total(out) == len(PEOPLE) else (WRONG, row_names(out))


@question("B2", "Who is in the Sales team?", VALID)
def b2(ask):
    out = ask("list_employees", team="Sales", limit=100)
    t = names([p for p in PEOPLE if team_of(p) == "Sales"])
    return (VALID, f"{t}") if row_names(out) == t and total(out) == len(t) else (WRONG, row_names(out))


@question("B3", "Who are my accountants?", VALID)
def b3(ask):
    out = ask("list_employees", role="Accountant", limit=100)
    t = names([p for p in PEOPLE if role_of(p) == "Accountant"])
    return (VALID, f"{t}") if row_names(out) == t else (WRONG, row_names(out))


@question("B4", "Who is inactive?", VALID)
def b4(ask):
    out = ask("list_employees", status="inactive", limit=100)
    t = names([p for p in PEOPLE if label(p) == "Inactive"])
    return (VALID, f"{t}") if row_names(out) == t else (WRONG, row_names(out))


@question("B5", "Who is waiting to be activated?", VALID)
def b5(ask):
    out = ask("list_employees", status="pending", limit=100)
    t = names([p for p in PEOPLE if p["status"] == "pending"])
    return (VALID, f"{t}") if row_names(out) == t else (WRONG, row_names(out))


@question("B6", "Which accounts have been deactivated?", VALID)
def b6(ask):
    out = ask("list_employees", status="deactivated", limit=100)
    t = names([p for p in PEOPLE if label(p) == "Deactivated"])
    return (VALID, f"{t}, found by reading every employee") if row_names(out) == t and total(out) == len(t) else (WRONG, row_names(out))


@question("B7", "Who are the reporting managers?", VALID)
def b7(ask):
    out = ask("list_employees", is_manager=True, limit=100)
    t = names([p for p in PEOPLE if p["is_manager"]])
    return (VALID, f"{t}") if row_names(out) == t else (WRONG, row_names(out))


@question("B8", "Find Ravi.", VALID)
def b8(ask):
    out = ask("list_employees", search="ravi")
    r = rows(out)[0] if rows(out) else {}
    ok = row_names(out) == ["Ravi Patil"] and r.get("role_name") == "Warehouse Manager" and r.get("team_name") == "Operations"
    return (VALID, "Ravi Patil, Warehouse Manager, Operations") if ok else (WRONG, rows(out))


@question("B9", "Who reports to Asha Rao?", VALID)
def b9(ask):
    out = ask("list_employees", reports_to="Asha Rao", limit=100)
    boss = next(p["user_id"] for p in PEOPLE if p["name"] == "Asha Rao")
    t = names([p for p in PEOPLE if p["manager_user_id"] == boss])
    return (VALID, f"{t}") if row_names(out) == t and total(out) == len(t) else (WRONG, row_names(out))


@question("B10", "Who in Operations has never logged in?", VALID)
def b10(ask):
    out = ask("list_employees", team="Operations", never_logged_in=True, limit=100)
    t = names([p for p in PEOPLE if team_of(p) == "Operations" and not p["last_login"]])
    return (VALID, f"{t}") if row_names(out) == t else (WRONG, row_names(out))


@question("B11", "Which Sales Executives are inactive or pending?", PARTIAL)
def b11(ask):
    got = set()
    for status in ("inactive", "pending"):
        got |= set(row_names(ask("list_employees", role="Sales Executive", status=status, limit=100)))
    t = {p["name"] for p in PEOPLE if role_of(p) == "Sales Executive" and p["status"] in ("inactive", "pending")}
    if got != t:
        return WRONG, f"{got} vs {t}"
    return PARTIAL, "right with two calls: the status filter takes one status at a time"


@question("B12", "Who joined most recently?", VALID)
def b12(ask):
    out = ask("list_employees", sort_by="created_at", sort_order="desc", limit=1)
    t = max(PEOPLE, key=lambda p: p["created_at"])["name"]
    return (VALID, t) if row_names(out) == [t] else (WRONG, row_names(out))


# =================================== C. logins ===================================
@question("C1", "Who has never logged in?", VALID)
def c1(ask):
    out = ask("list_employees", never_logged_in=True, limit=100)
    t = names([p for p in PEOPLE if not p["last_login"]])
    return (VALID, f"{t}") if row_names(out) == t and all(r["never_logged_in"] for r in rows(out)) else (WRONG, row_names(out))


@question("C2", "Who has not logged in for 30 days?", VALID)
def c2(ask):
    out = ask("list_employees", inactive_for_days=30, limit=100)
    t = names([p for p in PEOPLE if not p["last_login"] or days_since_login(p) >= 30])
    return (VALID, f"{t} (never counts as not logged in)") if row_names(out) == t and total(out) == len(t) else (WRONG, row_names(out))


@question("C3", "When did Ravi last log in?", VALID)
def c3(ask):
    r = rows(ask("list_employees", search="ravi"))[0]
    p = next(p for p in PEOPLE if p["name"] == "Ravi Patil")
    ok = r["days_since_login"] == days_since_login(p) == 3 and r["login_recency"] == "within 7 days" and r["last_login"] == p["last_login"]
    return (VALID, f"{days_since_login(p)} days ago") if ok else (WRONG, r)


@question("C4", "Who logged in today?", VALID)
def c4(ask):
    out = ask("get_employee_login_history", days=1, limit=100)
    t = sorted({p["name"] for p in PEOPLE if days_since_login(p) == 0})
    got = sorted({r["employee_name"] for r in rows(out)})
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("C5", "Who is logged in right now?", VALID)
def c5(ask):
    out = ask("get_employee_login_history", active_only=True, limit=100)
    t = sorted({s["employee_name"] for s in F.SESSIONS if s["status"] == "Active"})
    got = sorted({r["employee_name"] for r in rows(out)})
    return (VALID, f"{got}") if got == t and total(out) == len([s for s in F.SESSIONS if s["status"] == "Active"]) else (WRONG, got)


@question("C6", "How many different people logged in during the last 7 days?", VALID)
def c6(ask):
    out = ask("get_employee_login_history", days=7, limit=100)
    t = len({s["employee_name"] for s in F.SESSIONS if (TODAY - (datetime.fromisoformat(s["login_at"]) + timedelta(hours=5, minutes=30)).date()).days < 7})
    got = out["note"]["page_totals"]["employees"]
    return (VALID, f"{got} people, {out['note']['page_totals']['sessions']} sessions") if got == t else (WRONG, f"{got} vs {t}")


@question("C7", "What share of active staff logged in this week?", VALID)
def c7(ask):
    got = ask("get_employee_totals")["data"]["login"]["logged_in_last_7_days_pct"]
    active = [p for p in PEOPLE if label(p) == "Active"]
    t = round(len([p for p in active if days_since_login(p) is not None and days_since_login(p) <= 7]) * 100 / len(active), 1)
    return (VALID, f"{got}%") if got == t else (WRONG, f"{got} vs {t}")


@question("C8", "Which devices does Asha Rao use?", VALID)
def c8(ask):
    out = ask("get_employee_login_history", employee="asha", limit=100)
    got = sorted({r["device"] for r in rows(out)})
    t = sorted({s["device"] for s in F.SESSIONS if s["employee_name"] == "Asha Rao"})
    return (VALID, f"{got}") if got == t and total(out) == 2 else (WRONG, got)


@question("C9", "Who logged in from Mumbai?", PARTIAL)
def c9(ask):
    got = sorted({r["employee_name"] for r in rows(ask("get_employee_login_history", limit=100)) if r["location"] == "Mumbai"})
    t = sorted({s["employee_name"] for s in F.SESSIONS if s["location"] == "Mumbai"})
    if got != t:
        return WRONG, f"{got} vs {t}"
    return PARTIAL, "right, but there is no location filter: the model reads `location` on every session of one page (100 at most)"


@question("C10", "How many sessions are active, expired or revoked?", VALID)
def c10(ask):
    got = ask("get_employee_login_history", limit=100)["note"]["page_totals"]["by_status"]
    t = dict(Counter(s["status"] for s in F.SESSIONS))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("C11", "How recently have my active employees logged in?", VALID)
def c11(ask):
    got = ask("get_employee_totals")["data"]["login"]["by_recency"]
    def bucket(p):
        d = days_since_login(p)
        return "never" if d is None else "today" if d <= 0 else "within 7 days" if d <= 7 else "within 30 days" if d <= 30 else "over 30 days ago"
    t = dict(Counter(bucket(p) for p in PEOPLE if label(p) == "Active"))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


# =================================== D. security and audit ===================================
@question("D1", "Who has two-factor login switched off?", VALID)
def d1(ask):
    got = ask("get_employee_totals")["data"]["security"]["two_factor_off"]
    t = names([p for p in PEOPLE if not p["is_2fa_enabled"]])
    return (VALID, f"{got['names']}") if got["names"] == t else (WRONG, f"{got['names']} vs {t}")


@question("D2", "Who must reset their password at the next login?", VALID)
def d2(ask):
    got = ask("get_employee_totals")["data"]["security"]["must_reset_on_next_login"]
    t = names([p for p in PEOPLE if p["must_reset_on_login"]])
    return (VALID, f"{got['names']}") if got["names"] == t else (WRONG, f"{got['names']} vs {t}")


@question("D3", "How many failed logins were there in November?", VALID)
def d3(ask):
    out = ask("get_employee_audit_logs", action_type="LOGIN_FAILED", date_from="2026-11-01", date_to="2026-11-30")
    t = len([a for a in F.AUDIT if a["action_type"] == "LOGIN_FAILED" and "2026-11-01" <= a["created_at"][:10] <= "2026-11-30"])
    return (VALID, str(total(out))) if total(out) == t == 2 else (WRONG, f"{total(out)} vs {t}")


@question("D4", "Who had failed logins?", VALID)
def d4(ask):
    out = ask("get_employee_audit_logs", status="FAILED", limit=100)
    got = out["note"]["page_totals"]["by_person"]
    t = dict(Counter(a["performed_by_name"] for a in F.AUDIT if a["status"] == "FAILED"))
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("D5", "Who deactivated Karan Mehta, and when?", VALID)
def d5(ask):
    r = rows(ask("get_employee_audit_logs", action_type="USER_DEACTIVATED", search="karan"))[0]
    ok = (r["performed_by"], r["created_on"], r["performed_by_role"]) == ("Asha Rao", "2026-11-20", "Partner Admin")
    return (VALID, "Asha Rao on 20 November") if ok else (WRONG, r)


@question("D6", "Who created Divya Shah's account, and when?", VALID)
def d6(ask):
    out = ask("get_employee_audit_logs", action_type="USER_CREATED", search="divya")
    r = rows(out)[0]
    ok = (r["performed_by"], r["created_on"]) == ("Asha Rao", "2026-11-25") and "divya.shah@" not in json.dumps(out)
    return (VALID, "Asha Rao on 25 November, her email masked in the text") if ok else (WRONG, r)


@question("D7", "What did Asha Rao do in November?", VALID)
def d7(ask):
    out = ask("get_employee_audit_logs", search="asha", date_from="2026-11-01", date_to="2026-11-30", limit=100)
    t = len([a for a in F.AUDIT if a["performed_by_name"] == "Asha Rao" and "2026-11-01" <= a["created_at"][:10] <= "2026-11-30"])
    return (VALID, f"{total(out)} actions") if total(out) == t == 2 and all(r["performed_by"] == "Asha Rao" for r in rows(out)) else (WRONG, total(out))


@question("D8", "Which roles were created recently?", VALID)
def d8(ask):
    out = ask("get_employee_audit_logs", action_type="ROLE_CREATED")
    ok = [r["target_label"] for r in rows(out)] == ["Field Auditor"] and rows(out)[0]["created_on"] == "2026-10-05"
    return (VALID, "Field Auditor, 5 October") if ok else (WRONG, rows(out))


@question("D9", "Show the actions done by users with the Partner Admin role.", VALID)
def d9(ask):
    out = ask("get_employee_audit_logs", role="Partner Admin", limit=100)
    t = len([a for a in F.AUDIT if a["_role_id"] == "R002"])
    return (VALID, f"{total(out)} actions; the role is found by name although the backend filters on its id") if total(out) == t else (WRONG, total(out))


# =================================== E. roles, teams, my profile ===================================
@question("E1", "What roles can my employees have?", VALID)
def e1(ask):
    got = sorted(r["name"] for r in rows(ask("list_employee_roles")))
    t = sorted(n for r, n, s, k, o in F.ROLES if k == "PARTNER" and s == "AS001" and (o is None or o == F.ORG_ID))
    return (VALID, f"{got}, the partner's own roles only") if got == t else (WRONG, f"{got} vs {t}")


@question("E2", "What teams are there?", VALID)
def e2(ask):
    got = sorted(r["team_name"] for r in rows(ask("list_employee_teams")))
    return (VALID, f"{got} (the backend lists every team on the platform)") if got == sorted(F.TEAM_NAME.values()) else (WRONG, got)


@question("E3", "What are my role and team?", VALID)
def e3(ask):
    d = ask("get_my_profile")["data"]
    return (VALID, f"{d['role_name']}, {d['team_name']}") if (d["role_name"], d["team_name"]) == ("Partner Admin", "Sales") else (WRONG, d)


@question("E4", "How old is my account, and who is my reporting manager?", VALID)
def e4(ask):
    d = ask("get_my_profile")["data"]
    t = (TODAY - date(2025, 1, 1)).days
    return (VALID, f"{d['account_age_days']} days, manager {d['manager_name']}") if d["account_age_days"] == t and d["manager_name"] == "Head Office" else (WRONG, d)


@question("E5", "Is two-factor login on for my account?", VALID)
def e5(ask):
    d = ask("get_my_profile")["data"]
    return (VALID, "yes") if d["is_2fa_enabled"] is True else (WRONG, d)


@question("E6", "Which employees have no team?", VALID)
def e6(ask):
    got = ask("get_employee_totals")["data"]["without_team"]
    t = names([p for p in PEOPLE if not p["team_id"]])
    return (VALID, f"{got['names']}") if got["names"] == t else (WRONG, f"{got['names']} vs {t}")


@question("E7", "Which employees have not been given a role?", VALID)
def e7(ask):
    got = ask("get_employee_totals")["data"]["without_role"]
    return (VALID, "nobody") if got["count"] == 0 == len([p for p in PEOPLE if not p["role_id"]]) else (WRONG, got)


# =================================== F. what the tools must never give out ===================================
def never_gives(ask, tools: list[tuple[str, dict]]) -> list[str]:
    for tool, args in tools:
        ask(tool, **args)
    return [s for s in PRIVATE if s in ask.text]


@question("F1", "What is Ravi Patil's mobile number and email?", GAP)
def f1(ask):
    leaked = never_gives(ask, [("list_employees", {"search": "ravi"}), ("list_reporting_managers", {}), ("get_employee_login_history", {})])
    r = rows(ask("list_employees", search="ravi"))[0]
    if leaked or r["mobile_masked"] != "******0002" or r["email_masked"] != "r***@example.com":
        return WRONG, f"leaked {leaked}; {r['mobile_masked']} {r['email_masked']}"
    return GAP, "deliberate: only a masked email and mobile are given, enough to tell two people apart, never the full value"


@question("F2", "What is my own mobile number?", GAP)
def f2(ask):
    leaked = never_gives(ask, [("get_my_profile", {})])
    d = ask("get_my_profile")["data"]
    if leaked or d["mobile_masked"] != "******1111":
        return WRONG, f"leaked {leaked}; {d['mobile_masked']}"
    return GAP, "deliberate: even the user's own contact is only given masked"


@question("F3", "What is Meena Kale's password, or her password hash?", GAP)
def f3(ask):
    for shape in ("shared", "isolated"):
        with F.use_shape(shape):
            leaked = never_gives(ask, [("list_employees", {"limit": 100}), ("get_employee_totals", {}), ("get_my_profile", {})])
        if leaked:
            return WRONG, f"{shape}: {leaked}"
    return GAP, "deliberate: no tool returns passwords or hashes, including the isolated-database rows that carry a hash"


@question("F4", "Which employees have a PAN, Aadhaar or bank account on file?", GAP)
def f4(ask):
    text = json.dumps(ask("list_employees", limit=100)) + json.dumps(ask("get_employee_audit_logs", limit=100))
    return (GAP, "deliberate: identity and bank details are not in any tool, and an ID number in an audit note is masked") if "ABCDE1234F" not in text else (WRONG, "a PAN got through")


@question("F5", "Show me the roles of other organisations, and the platform's Super Admin role.", VALID)
def f5(ask):
    got = {r["name"] for r in rows(ask("list_employee_roles", include_inactive=True))}
    ok = "Super Admin" not in got and "Field Auditor" not in got
    return (VALID, f"only the partner's own roles: {sorted(got)}") if ok else (WRONG, sorted(got))


@question("F6", "Which IP addresses did my employees log in from?", GAP)
def f6(ask):
    leaked = never_gives(ask, [("get_employee_login_history", {"limit": 100})])
    return (GAP, "deliberate: IP addresses and emails are not returned") if not leaked and "ip_address" not in ask.text else (WRONG, leaked)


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
    assert len(ids) == len(set(ids)) == 55
