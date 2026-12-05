"""The partner audit-log tools (PRT021): what each keeps, drops and adds, and that no personal data gets through."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import audit as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

PRIVATE = ("asha@example.com", "ravi@example.com", "x@y.com", "9876543210", "ABCDE1234F", "abcde9999z", "img.example.com", "49.205.10.20",
           "user_email", "user_avatar_url", "log-00", "user-asa", "user-rav", "/api/v1/")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


by_entity = lambda out: {r["entity_id"]: r for r in out["data"]}


# =================================== list_audit_logs ===================================
def test_list_keeps_10_fields_adds_5_and_drops_the_22_minus_10():
    row = by_entity(run("list_audit_logs"))["o10"]
    base = [k for k in row if k not in ("created_on", "days_ago", "is_failed", "changed_fields", "changes")]
    assert sorted(base) == sorted(["created_at", "user_name", "user_role", "action", "status", "entity_type", "entity_id", "entity_name",
                                   "target_user_name", "description"]) and len(row) == 15
    for gone in ("log_id", "user_id", "user_email", "user_avatar_url", "user_org_type", "user_org_id", "http_method", "endpoint",
                 "target_user_id", "old_value", "new_value", "event_metadata"):
        assert gone not in row, gone


def test_nothing_private_survives_in_the_whole_answer():
    text = json.dumps(run("list_audit_logs", {"limit": 100}))
    for private in PRIVATE:
        assert private not in text, private


def test_description_is_scrubbed_but_still_readable():
    rows = by_entity(run("list_audit_logs", {"limit": 100}))
    assert rows["o10"]["description"] == "Approved order SO-2026-00010 for customer ***"
    assert "***" in rows["dl1"]["description"] and "Updated dealer Green Agro" in rows["dl1"]["description"]
    assert "asha@" not in rows["dl1"]["description"] and "abcde9999z" not in rows["dl1"]["description"]


def test_an_update_shows_what_changed_without_ids_or_unchanged_fields():
    row = by_entity(run("list_audit_logs", {"limit": 100}))["o10"]
    assert row["changed_fields"] == ["status"]
    assert row["changes"] == [{"field": "status", "from": "Invoice", "to": "APPROVED"}]


def test_private_looking_fields_are_named_but_their_values_are_hidden():
    row = by_entity(run("list_audit_logs", {"limit": 100}))["dl1"]
    assert row["changed_fields"] == ["pan_number", "credit_limit"]
    assert row["changes"] == [{"field": "pan_number", "from": None, "to": None, "hidden": True},
                              {"field": "credit_limit", "from": "1000", "to": "2000"}]


def test_a_create_lists_the_fields_it_set_but_shows_no_values():
    row = by_entity(run("list_audit_logs", {"limit": 100}))["i77"]
    assert row["changed_fields"] == ["indent_value", "contact_email", "items"] and row["changes"] == []


def test_dates_and_failures():
    rows = by_entity(run("list_audit_logs", {"limit": 100}))
    assert (rows["o7"]["is_failed"], rows["o7"]["status"], rows["o7"]["days_ago"], rows["o7"]["created_on"]) == (True, "FAILED", 0, "2026-12-01")
    assert (rows["o10"]["is_failed"], rows["o10"]["days_ago"]) == (False, 1) and rows["p1"]["days_ago"] == 11
    assert rows["r1"]["target_user_name"] == "Asha Rao" and rows["o10"]["target_user_name"] is None


def test_page_totals_use_names_only():
    out, seen = recorded("list_audit_logs")
    t = out["note"]["page_totals"]
    assert seen[0].url.params["limit"] == "25" and out["note"]["rows_total"] == 7
    assert (t["entries"], t["failed"]) == (7, 2) and t["by_person"] == {"Asha Rao": 5, "Ravi Patil": 2}
    assert t["by_action"] == {"UPDATE": 3, "APPROVE": 1, "CREATE": 1, "DELETE": 1, "LOGIN": 1}
    assert t["by_record_type"]["ORDER"] == 2 and t["by_status"] == {"SUCCESS": 5, "FAILED": 2}
    assert (t["newest_on"], t["oldest_on"]) == ("2026-12-01", "2026-11-20") and "this page" in t["scope"]


def test_list_sends_every_filter_including_the_role():
    out, seen = recorded("list_audit_logs", {"entity_type": "ORDER", "entity_id": "o7", "action": "UPDATE", "status": "FAILED", "search": "stock",
                                             "role": "Partner Admin", "date_from": "2026-11-01", "date_to": "2026-12-01", "skip": 0, "limit": 5})
    q = seen[0].url.params
    assert (q["entity_type"], q["entity_id"], q["action"], q["status"], q["search"], q["role"], q["limit"]) == \
           ("ORDER", "o7", "UPDATE", "FAILED", "stock", "Partner Admin", "5")
    assert [r["entity_id"] for r in out["data"]] == ["o7"]


def test_the_actor_may_arrive_as_an_object_and_only_the_name_is_kept():
    odd = dict(F.AUDIT[0], user_name={"name": "Asha Rao", "email": "asha@example.com", "avatar_url": "https://img.example.com/a.png"})
    out = run("list_audit_logs", handler=lambda r: httpx.Response(200, json={"data": [odd], "total": 1}))
    assert out["data"][0]["user_name"] == "Asha Rao" and "example.com" not in json.dumps(out)


def test_an_entry_with_no_description_or_values_does_not_fail():
    bare = dict(F.AUDIT[0], description=None, old_value=None, new_value=None, user_name=None, status=None)
    d = run("list_audit_logs", handler=lambda r: httpx.Response(200, json={"data": [bare], "total": 1}))["data"][0]
    assert (d["description"], d["user_name"], d["status"], d["changed_fields"], d["changes"], d["is_failed"]) == (None, "-", "SUCCESS", [], [], False)


def test_the_tool_says_it_shows_only_the_users_own_actions():
    text = " ".join(next(t for t in __import__("tools").REGISTRY if t.name == "list_audit_logs").description.split())
    assert "ONLY THE SIGNED-IN USER'S OWN ACTIONS" in text


# =================================== get_audit_totals ===================================
def test_totals_count_everything_and_name_the_failures():
    out = run("get_audit_totals")
    d = out["data"]
    assert d["entries"] == 7 and d["failed"]["count"] == 2 and d["failed"]["pct"] == 28.6 and d["covers"] == "the signed-in user's own actions"
    assert d["failed"]["latest"][0] == {"action": "UPDATE", "record_type": "ORDER", "record": "SO-2026-00007", "on": "2026-12-01", "by": "Asha Rao"}
    assert d["failed"]["latest"][1]["record"] == "Green Agro" and d["failed"]["latest"][1]["on"] == "2026-11-28"
    assert out["note"]["scan"] == {"orders_read": 7, "orders_matching": 7, "complete": True}


def test_totals_groupings_and_days():
    d = run("get_audit_totals")["data"]
    assert d["by_action"] == {"UPDATE": 3, "APPROVE": 1, "CREATE": 1, "DELETE": 1, "LOGIN": 1}
    assert d["by_person"] == {"Asha Rao": 5, "Ravi Patil": 2} and d["by_role"] == {"Partner Admin": 5, "Warehouse Manager": 2}
    assert d["by_record_type"] == {"ORDER": 2, "DEALER": 1, "INDENT": 1, "PRODUCT": 1, "RETURN": 1, "USER": 1} and d["by_status"] == {"SUCCESS": 5, "FAILED": 2}
    assert d["days"]["active_days"] == 5 and (d["days"]["first"], d["days"]["last"]) == ("2026-11-20", "2026-12-01")
    assert d["days"]["busiest"]["entries"] == 2
    assert d["days"]["last_14_days"]["2026-11-20"] == 1 and d["days"]["last_14_days"]["2026-11-29"] == 2


def test_totals_for_one_record_type_and_a_period():
    out, seen = recorded("get_audit_totals", {"entity_type": "ORDER", "date_from": "2026-11-30", "status": "FAILED"})
    assert out["data"]["entries"] == 1 and out["data"]["scope"] == {"entity_type": "ORDER", "date_from": "2026-11-30", "status": "FAILED"}
    assert seen[0].url.params["entity_type"] == "ORDER" and seen[0].url.params["limit"] == "100"


def test_totals_never_contain_personal_data():
    text = json.dumps(run("get_audit_totals"))
    for private in PRIVATE:
        assert private not in text, private


def test_totals_with_no_entries_do_not_divide_by_zero():
    d = run("get_audit_totals", handler=lambda r: httpx.Response(200, json={"data": [], "total": 0}))["data"]
    assert d["entries"] == 0 and d["failed"]["pct"] is None and d["days"]["busiest"] is None
