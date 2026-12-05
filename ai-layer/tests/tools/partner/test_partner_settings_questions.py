"""Ask the partner account-settings tools (PRT010) the questions a partner would ask, and check each answer against the data.

Same method as test_partner_invoice_questions.py: the real tool runs against a fake backend with made-up data, the true answer
is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL, GAP or
WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import settings as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
N, TF, SES, INV = F.NOTIFICATIONS, F.TWO_FACTOR, F.SESSIONS, F.INVENTORY["preferences"]
KINDS = [(c["name"], p) for c in N["categories"] for p in c["preferences"]]
d = date.fromisoformat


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


# =================================== A. notifications ===================================
@question("A1", "Which notification channels are on?")
def a1(ask):
    c = ask("get_notification_preferences")["data"]["enabled_channels"]
    return ok(c == sorted(k for k, v in N["channels"].items() if v), c)


@question("A2", "Which notification channels are off?")
def a2(ask):
    c = ask("get_notification_preferences")["data"]["disabled_channels"]
    return ok(c == sorted(k for k, v in N["channels"].items() if not v), c)


@question("A3", "Is the email channel on?")
def a3(ask):
    ch = {x["channel"]: x["enabled"] for x in ask("get_notification_preferences")["data"]["channel_settings"]}
    return ok(ch["email"] is True, ch["email"])


@question("A4", "Is SMS on?")
def a4(ask):
    ch = {x["channel"]: x["enabled"] for x in ask("get_notification_preferences")["data"]["channel_settings"]}
    return ok(ch["sms"] is False, ch["sms"])


@question("A5", "How many kinds of notifications do I get?")
def a5(ask):
    n = ask("get_notification_preferences")["data"]["notification_types_total"]
    return ok(n == len(KINDS), n)


@question("A6", "How many notification kinds are switched on?")
def a6(ask):
    n = ask("get_notification_preferences")["data"]["notification_types_enabled"]
    return ok(n == len([k for k in KINDS if k[1]["enabled"]]), n)


@question("A7", "Which notifications have I turned off?")
def a7(ask):
    off = ask("get_notification_preferences")["data"]["disabled_notifications"]
    return ok(off == [f"{c}: {p['label']}" for c, p in KINDS if not p["enabled"]], off)


@question("A8", "Are all my notifications on?")
def a8(ask):
    return ok(ask("get_notification_preferences")["data"]["all_on"] is False, "some are off")


@question("A9", "Is the rain alert on?")
def a9(ask):
    cats = {c["name"]: c for c in ask("get_notification_preferences")["data"]["categories"]}
    p = next(p for p in cats["Weather"]["preferences"] if p["label"] == "Rain Alert")
    return ok(p["enabled"] is False, p)


@question("A10", "What order notifications do I get?")
def a10(ask):
    cats = {c["name"]: c for c in ask("get_notification_preferences")["data"]["categories"]}
    return ok([p["label"] for p in cats["Order"]["preferences"]] == ["Order Status Updates", "Order Approval", "Pickup Reminders"], "order labels")


@question("A11", "Do I get promotional offers?")
def a11(ask):
    cats = {c["name"]: c for c in ask("get_notification_preferences")["data"]["categories"]}
    return ok(cats["Promotional"]["preferences"][0]["enabled"] is False, "off")


@question("A12", "Turn off WhatsApp notifications.", GAP)
def a12(ask):
    return GAP, "read-only: changing a setting is out of scope"


# =================================== B. language ===================================
@question("B1", "Which language is my portal in?")
def b1(ask):
    return ok(ask("get_language_preference")["data"]["selected_language_name"] == "Telugu", "Telugu")


@question("B2", "What is my language code?")
def b2(ask):
    return ok(ask("get_language_preference")["data"]["selectedLanguage"] == F.LANGUAGE["selectedLanguage"], "te")


@question("B3", "Which languages can I choose from?")
def b3(ask):
    langs = [x["name"] for x in ask("get_language_preference")["data"]["languages"]]
    return ok(langs == [x["name"] for x in F.LANGUAGE["languages"]], langs)


@question("B4", "How many languages are available?")
def b4(ask):
    return ok(ask("get_language_preference")["data"]["language_count"] == len(F.LANGUAGE["languages"]), "4")


@question("B5", "Show the language names in their own script.", PARTIAL)
def b5(ask):
    text = json.dumps(ask("get_language_preference"), ensure_ascii=False)
    return (PARTIAL, "English names are shown; native-script names are left out on purpose") if "తెలుగు" not in text else (WRONG, "native name leaked")


# =================================== C. two-step verification ===================================
@question("C1", "Is two-step verification on?")
def c1(ask):
    return ok(ask("get_two_factor_settings")["data"]["is_enabled"] is (TF["status"] == "ENABLED"), "enabled")


@question("C2", "Which 2FA method am I using?")
def c2(ask):
    return ok(ask("get_two_factor_settings")["data"]["method"] == TF["method"], TF["method"])


@question("C3", "Which 2FA methods are available?")
def c3(ask):
    return ok(ask("get_two_factor_settings")["data"]["availableMethods"] == TF["availableMethods"], TF["availableMethods"])


@question("C4", "How many trusted devices do I have?")
def c4(ask):
    return ok(ask("get_two_factor_settings")["data"]["device_count"] == len(TF["trustedDevices"]), "2")


@question("C5", "How many trusted devices are not this one?")
def c5(ask):
    n = ask("get_two_factor_settings")["data"]["other_device_count"]
    return ok(n == len([x for x in TF["trustedDevices"] if not x["isCurrentDevice"]]), n)


@question("C6", "Which devices are trusted?")
def c6(ask):
    devs = [x["name"] for x in ask("get_two_factor_settings")["data"]["trustedDevices"]]
    return ok(devs == [x["name"] for x in TF["trustedDevices"]], devs)


@question("C7", "When did I last log in, how many days ago?")
def c7(ask):
    n = ask("get_two_factor_settings")["data"]["days_since_last_login"]
    return ok(n == (F.TODAY - d(TF["lastLoginAt"][:10])).days, n)


@question("C8", "Show the device ids of my trusted devices.", PARTIAL)
def c8(ask):
    text = json.dumps(ask("get_two_factor_settings"))
    return (PARTIAL, "names are shown; device ids are session ids and are left out") if "sess-" not in text else (WRONG, "id leaked")


# =================================== D. login sessions ===================================
@question("D1", "How many active login sessions do I have?")
def d1(ask):
    n = ask("list_my_login_sessions")["note"]["session_totals"]["sessions"]
    return ok(n == len(SES), n)


@question("D2", "How many sessions are not this device?")
def d2(ask):
    n = ask("list_my_login_sessions")["note"]["session_totals"]["other_sessions"]
    return ok(n == len([s for s in SES if not s["is_current"]]), n)


@question("D3", "Which sessions are stale (unused for 30 days or more)?")
def d3(ask):
    out = ask("list_my_login_sessions")
    stale = [r for r in out["data"] if r["is_stale"]]
    want = [s for s in SES if (F.TODAY - d(s["last_seen_at"][:10])).days >= 30]
    return ok(len(stale) == len(want) == out["note"]["session_totals"]["stale"], len(want))


@question("D4", "Where am I logged in from?")
def d4(ask):
    locs = sorted(r["location"] for r in ask("list_my_login_sessions")["data"])
    return ok(locs == sorted(s["location"] for s in SES), locs)


@question("D5", "When was my oldest session started, in days?")
def d5(ask):
    n = max(r["started_days_ago"] for r in ask("list_my_login_sessions")["data"])
    return ok(n == max((F.TODAY - d(s["created_at"][:10])).days for s in SES), n)


@question("D6", "How many different devices am I logged in on?")
def d6(ask):
    n = ask("list_my_login_sessions")["note"]["session_totals"]["devices"]
    return ok(n == len({s["device"] for s in SES}), n)


@question("D7", "Which session is the current one?")
def d7(ask):
    cur = [r["device"] for r in ask("list_my_login_sessions")["data"] if r["is_current"]]
    return ok(cur == [s["device"] for s in SES if s["is_current"]], cur)


@question("D8", "What is the IP address of my other sessions?", PARTIAL)
def d8(ask):
    text = json.dumps(ask("list_my_login_sessions"))
    return (PARTIAL, "location is shown; IP addresses are never given") if not any(s["ip_address"] in text for s in SES) else (WRONG, "ip leaked")


@question("D9", "Log out my other sessions.", GAP)
def d9(ask):
    return GAP, "read-only: ending a session is out of scope"


# =================================== E. legal, alerts, overview ===================================
@question("E1", "What version of the privacy policy is current?")
def e1(ask):
    return ok(ask("get_legal_document_info", doc_type="privacy_policy")["data"]["version"] == "2.1", "2.1")


@question("E2", "When did the privacy policy take effect, and how many days ago?")
def e2(ask):
    r = ask("get_legal_document_info", doc_type="privacy_policy")["data"]
    return ok(r["effective_date"] == "2026-09-01" and r["days_since_effective"] == (F.TODAY - date(2026, 9, 1)).days, r["days_since_effective"])


@question("E3", "Has the terms and conditions document been published?")
def e3(ask):
    return ok(ask("get_legal_document_info", doc_type="terms_conditions")["data"]["is_published"] is False, "no version yet")


@question("E4", "Which stock alerts are on?")
def e4(ask):
    a = ask("get_inventory_preferences")["data"]["enabled_alerts"]
    return ok(a == sorted(k for k, v in INV.items() if v), a)


@question("E5", "Which stock alerts are off?")
def e5(ask):
    a = ask("get_inventory_preferences")["data"]["disabled_alerts"]
    return ok(a == sorted(k for k, v in INV.items() if not v), a)


@question("E6", "Are all stock alerts on?")
def e6(ask):
    return ok(ask("get_inventory_preferences")["data"]["all_on"] is False, "two are off")


@question("E7", "Is my account secure? Give me an overview of my settings.")
def e7(ask):
    d_ = ask("get_my_settings_overview")["data"]
    good = d_["two_factor"]["enabled"] is True and d_["sessions"]["other_sessions"] == 2 and d_["language"]["selected"] == "Telugu"
    return ok(good and d_["unavailable"] == [], d_["two_factor"])


@question("E8", "In the overview, which notification channels and kinds are off?")
def e8(ask):
    n = ask("get_my_settings_overview")["data"]["notifications"]
    return ok(n["channels_off"] == ["sms"] and n["types_total"] == len(KINDS) and len(n["types_off"]) == len([k for k in KINDS if not k[1]["enabled"]]), n["types_off"])


@question("E9", "Change my password.", GAP)
def e9(ask):
    return GAP, "read-only: a password is never read or changed here"


@question("E10", "Show my personal and company profile settings.", GAP)
def e10(ask):
    return GAP, "no partner organisation-settings route exists in the backend"


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 44


def test_a_wrong_tool_answer_is_caught():
    class Bad(Ask):
        def __call__(self, tool, **args):
            out = super().__call__(tool, **args)
            if tool == "get_notification_preferences":
                out["data"]["notification_types_total"] += 1
            return out
    assert a5(Bad())[0] == WRONG
