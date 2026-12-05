"""The partner employee tools (PRT002): what each keeps, drops, masks and adds, in both shapes the backend sends."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import employees as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

SHAPES = ("shared", "isolated")


def run(tool, args=None, handler=F.backend, ctx=CTX):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, ctx).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


def by_name(out):
    return {r["name"]: r for r in out["data"]}


def listed(args=None, shape="shared"):
    with F.use_shape(shape):
        return run("list_employees", {"limit": 100, **(args or {})})


# every value that must never reach the model, from the fixture
SECRETS = [p["email"] for p in F.PEOPLE] + [p["mobile"] for p in F.PEOPLE] + ["geetha.partner@example.com", "9000011111",
          "password_hash", "$2b$", "HASHHASH", "mfa_method", "10.0.0.", "img.example.com", "ABCDE1234F", "Left the company"]


# =================================== list_employees ===================================
def test_list_keeps_names_masked_contacts_and_worked_out_fields_in_both_shapes():
    expected_keys = {"user_id", "name", "email_masked", "mobile_masked", "role_id", "role_name", "team_id", "team_name", "status",
                     "status_label", "is_active", "is_manager", "manager_name", "last_login", "created_at", "is_2fa_enabled",
                     "must_reset_on_login", "days_since_login", "never_logged_in", "login_recency", "days_since_created"}
    for shape in SHAPES:
        out = listed(shape=shape)
        assert out["ok"] and len(out["data"]) == 9 and out["note"]["rows_total"] == 9
        assert all(set(r) == expected_keys for r in out["data"]), shape


def test_list_names_the_role_team_and_manager_from_their_ids():
    r = by_name(listed())
    assert (r["Ravi Patil"]["role_name"], r["Ravi Patil"]["team_name"], r["Ravi Patil"]["manager_name"]) == ("Warehouse Manager", "Operations", "Asha Rao")
    assert (r["Anil Kumar"]["role_name"], r["Anil Kumar"]["manager_name"]) == ("Warehouse Manager", "Pooja Iyer")
    assert (r["Neha Joshi"]["team_id"], r["Neha Joshi"]["team_name"], r["Neha Joshi"]["manager_name"]) == (None, None, None)
    assert r["Asha Rao"]["is_manager"] is True and r["Ravi Patil"]["is_manager"] is False


def test_list_status_labels_follow_the_backend_summary():
    r = by_name(listed())
    assert {n: r[n]["status_label"] for n in ("Asha Rao", "Suresh Nair", "Divya Shah", "Karan Mehta")} == {
        "Asha Rao": "Active", "Suresh Nair": "Inactive", "Divya Shah": "Pending", "Karan Mehta": "Deactivated"}
    assert r["Karan Mehta"]["status"] == "active" and r["Karan Mehta"]["is_active"] is False      # switched off, status not inactive


def test_list_login_figures_use_the_india_day():
    r = by_name(listed())
    assert (r["Asha Rao"]["days_since_login"], r["Asha Rao"]["login_recency"]) == (0, "today")          # 03:00 UTC is 08:30 in India
    assert (r["Ravi Patil"]["days_since_login"], r["Ravi Patil"]["login_recency"]) == (3, "within 7 days")
    assert (r["Meena Kale"]["days_since_login"], r["Meena Kale"]["login_recency"]) == (21, "within 30 days")
    assert (r["Suresh Nair"]["days_since_login"], r["Suresh Nair"]["login_recency"]) == (91, "over 30 days ago")
    assert (r["Divya Shah"]["days_since_login"], r["Divya Shah"]["never_logged_in"], r["Divya Shah"]["login_recency"]) == (None, True, "never")
    assert (r["Divya Shah"]["days_since_created"], r["Anil Kumar"]["days_since_created"]) == (6, 61)


def test_list_masks_email_and_mobile_and_never_returns_the_full_value():
    for shape in SHAPES:
        r = by_name(listed(shape=shape))
        assert r["Asha Rao"]["email_masked"] == "a***@example.com" and r["Asha Rao"]["mobile_masked"] == "******0001"
        text = json.dumps(listed(shape=shape))
        for secret in SECRETS:
            assert secret not in text, (shape, secret)


def test_the_isolated_shape_never_lets_the_password_hash_through():
    with F.use_shape("isolated"):
        raw = json.loads(F.backend(httpx.Request("GET", "http://x/api/v1/users/")).content)["data"][0]
    assert "password_hash" in raw and "mfa_method" in raw and "deactivation_reason" in raw            # the backend does send them
    text = json.dumps(listed(shape="isolated"))
    for gone in ("password_hash", "$2b$", "mfa_method", "deactivation_reason", "preferences", "created_by", "is_email_verified"):
        assert gone not in text, gone


def test_list_page_totals_and_the_page_size_default():
    out, seen = recorded("list_employees", {})
    t = out["note"]["page_totals"]
    assert [r for r in seen if r.url.path.endswith("/users/")][0].url.params["limit"] == "25"
    assert t["employees"] == 9 and t["by_status"] == {"Active": 6, "Inactive": 1, "Pending": 1, "Deactivated": 1}
    assert t["never_logged_in"] == 2 and t["managers"] == 2 and "this page" in t["scope"]
    assert "masked" in out["note"]["contact"]


def test_list_reads_the_role_team_and_manager_lists_with_extra_requests():
    _, seen = recorded("list_employees", {})
    assert sorted(r.url.path.split("/users")[1] for r in seen) == ["/", "/reporting-managers/dropdown", "/roles", "/teams/dropdown"]
    assert next(r for r in seen if r.url.path.endswith("/roles")).url.params["status_id"] == "ALL"
    assert all(r.method == "GET" for r in seen)


def test_list_still_answers_when_a_lookup_fails():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if request.url.path.endswith("/roles") else F.backend(request)

    out = run("list_employees", {"limit": 100}, handler)
    assert out["ok"] and out["data"][0]["role_name"] is None and out["data"][0]["team_name"] is not None


def test_list_takes_a_role_or_team_by_name_and_sends_its_id():
    out, seen = recorded("list_employees", {"role": "accountant", "limit": 100})
    sent = next(r for r in seen if r.url.path.endswith("/users/")).url.params
    assert sent["role_id"] == "R011" and sorted(r["name"] for r in out["data"]) == ["Karan Mehta", "Meena Kale"]
    out, seen = recorded("list_employees", {"team": "SALES", "role": "Sales Executive"})
    sent = next(r for r in seen if r.url.path.endswith("/users/")).url.params
    assert (sent["team_id"], sent["role_id"]) == ("T1", "R012") and sorted(r["name"] for r in out["data"]) == ["Divya Shah", "Suresh Nair"]
    assert recorded("list_employees", {"role": "manager"})[0]["note"]["rows_total"] == 2          # part of "Warehouse Manager"


def test_list_with_a_role_or_team_name_that_matches_nothing_says_what_exists():
    out = run("list_employees", {"role": "Astronaut"})
    assert out["ok"] is True and out["data"] == [] and "Accountant" in out["note"]["roles"] and "no role" in out["note"]["not_found"]
    out = run("list_employees", {"team": "Piracy"})
    assert out["data"] == [] and "Sales" in out["note"]["teams"]


def test_list_status_goes_to_the_backend_in_the_word_it_filters_on():
    for shape in SHAPES:                                     # the isolated list compares exactly, so it must be lower case
        with F.use_shape(shape):
            out = run("list_employees", {"status": "inactive"})
        assert [r["name"] for r in out["data"]] == ["Suresh Nair"], shape


def test_list_deactivated_reads_every_employee_and_filters_here():
    out = listed({"status": "deactivated"})
    assert [r["name"] for r in out["data"]] == ["Karan Mehta"] and out["note"]["rows_total"] == 1 and out["note"]["scan"]["complete"] is True


def test_list_login_and_manager_filters():
    assert sorted(r["name"] for r in listed({"is_manager": True})["data"]) == ["Asha Rao", "Pooja Iyer"]
    assert sorted(r["name"] for r in listed({"never_logged_in": True})["data"]) == ["Anil Kumar", "Divya Shah"]
    stale = listed({"inactive_for_days": 30})
    assert sorted(r["name"] for r in stale["data"]) == ["Anil Kumar", "Divya Shah", "Karan Mehta", "Suresh Nair"]
    assert stale["note"]["rows_total"] == 4
    both = listed({"inactive_for_days": 30, "team": "Operations"})
    assert [r["name"] for r in both["data"]] == ["Anil Kumar"]


def test_list_filters_work_in_the_isolated_shape_too():
    assert sorted(r["name"] for r in listed({"never_logged_in": True}, "isolated")["data"]) == ["Anil Kumar", "Divya Shah"]
    assert sorted(r["name"] for r in listed({"inactive_for_days": 30}, "isolated")["data"]) == ["Anil Kumar", "Divya Shah", "Karan Mehta", "Suresh Nair"]


def test_list_scan_pages_the_filtered_result():
    out = listed({"inactive_for_days": 1, "skip": 1, "limit": 2})
    assert out["note"]["rows_total"] >= 5 and len(out["data"]) == 2


def test_list_search_and_sort_are_sent():
    out, seen = recorded("list_employees", {"search": "ravi", "sort_by": "name", "sort_order": "desc"})
    sent = next(r for r in seen if r.url.path.endswith("/users/")).url.params
    assert (sent["search"], sent["sort_by"], sent["sort_order"]) == ("ravi", "name", "desc") and [r["name"] for r in out["data"]] == ["Ravi Patil"]


# =================================== get_employee_summary and the dropdowns ===================================
def test_summary_keeps_the_counts_and_says_when_its_buckets_overlap():
    out = run("get_employee_summary")
    d = out["data"]
    assert (d["total"], d["active"], d["inactive"], d["pending"], d["deactivated"]) == (9, 7, 1, 1, 1)       # Karan: status active, switched off
    assert (d["buckets_total"], d["buckets_overlap"]) == (10, 1)                                                 # one person is counted twice
    assert d["status_share_pct"] == {"active": 77.8, "inactive": 11.1, "pending": 11.1, "deactivated": 11.1}
    assert "signed-in user" in out["note"]["scope"] and "both active and deactivated" in out["note"]["overlap"]


def test_summary_with_nobody_has_no_division_error():
    empty = lambda r: httpx.Response(200, json={"data": {"total": 0, "active": 0, "inactive": 0, "pending": 0, "deactivated": 0}})
    d = run("get_employee_summary", handler=empty)["data"]
    assert d["buckets_total"] == 0 and d["buckets_overlap"] == 0 and d["status_share_pct"]["active"] is None


def test_teams_and_statuses_and_managers():
    assert run("list_employee_teams")["data"][0] == {"team_id": "T1", "team_name": "Sales"}
    statuses = run("list_employee_statuses")["data"]
    assert statuses[0] == {"status_id": "AS001", "name": "Active", "filter_value": "active"}
    out = run("list_reporting_managers")
    assert out["data"] == [{"user_id": F.uid(1), "manager_name": "Asha Rao", "email_masked": "a***@example.com"},
                           {"user_id": F.uid(7), "manager_name": "Pooja Iyer", "email_masked": "p***@example.com"}]
    assert "asha.rao@" not in json.dumps(out) and out["note"]["managers"] == 2


# =================================== roles ===================================
def test_roles_are_the_partners_own_only():
    out = run("list_employee_roles")
    names = {r["name"]: r for r in out["data"]}
    assert set(names) == {"Partner Admin", "Warehouse Manager", "Accountant", "Sales Executive", "Operations Lead"}     # no platform role, no other org's
    assert names["Accountant"]["is_partner_role"] is True and names["Partner Admin"]["is_partner_role"] is False
    assert set(names["Accountant"]) == {"role_id", "name", "description", "status", "is_partner_role"}
    assert out["note"]["roles"] == 5 and out["note"]["active"] == 5


def test_roles_can_include_the_inactive_ones():
    out, seen = recorded("list_employee_roles", {"include_inactive": True})
    assert seen[0].url.params["status_id"] == "ALL" and "Old Cashier" in {r["name"] for r in out["data"]}
    assert next(r for r in out["data"] if r["name"] == "Old Cashier")["status"] == "Inactive"


# =================================== get_my_profile ===================================
def test_profile_is_a_short_record_with_names_and_masked_contacts():
    out = run("get_my_profile")
    d = out["data"]
    assert set(d) == {"user_id", "name", "first_name", "last_name", "email_masked", "mobile_masked", "partner_code", "role_name",
                      "team_name", "manager_name", "status", "status_label", "is_active", "is_manager", "is_2fa_enabled",
                      "is_email_verified", "must_reset_on_login", "created_at", "account_age_days"}
    assert (d["role_name"], d["team_name"], d["manager_name"], d["status_label"]) == ("Partner Admin", "Sales", "Head Office", "Active")
    assert (d["email_masked"], d["mobile_masked"], d["account_age_days"]) == ("g***@example.com", "******1111", 699)
    text = json.dumps(out)
    for secret in ("password_hash", "$2b$", "HASHHASH", "geetha.partner@example.com", "9000011111", "preferences", "personalization", "theme"):
        assert secret not in text, secret


# =================================== login history ===================================
def test_login_history_keeps_names_and_drops_the_email_ip_and_session_id():
    out = run("get_employee_login_history", {"limit": 100})
    first = out["data"][0]
    assert set(first) == {"user_id", "employee_name", "device", "location", "login_at", "last_seen_at", "logged_out_at", "status",
                          "is_current", "login_on", "days_ago", "minutes_active", "is_active_now"}
    text = json.dumps(out)
    for secret in ("10.0.0.", "example.com", "session_id", "employee_email"):
        assert secret not in text, secret


def test_login_history_figures_and_totals():
    out = run("get_employee_login_history")
    rows = out["data"]
    assert (rows[0]["login_on"], rows[0]["days_ago"], rows[0]["minutes_active"], rows[0]["is_active_now"]) == ("2026-12-01", 0, 150, True)
    assert (rows[2]["status"], rows[2]["minutes_active"], rows[2]["is_active_now"]) == ("Revoked", 60, False)
    t = out["note"]["page_totals"]
    assert (t["sessions"], t["active_now"], t["employees"]) == (7, 1, 6) and t["by_employee"]["Asha Rao"] == 2
    assert t["by_status"] == {"Expired": 3, "Revoked": 3, "Active": 1} and t["newest_login"] == "2026-12-01" and t["oldest_login"] == "2026-09-01"
    assert "example.com" not in json.dumps(t)


def test_login_history_filters_read_every_session():
    out = run("get_employee_login_history", {"employee": "asha"})
    assert [r["employee_name"] for r in out["data"]] == ["Asha Rao", "Asha Rao"] and out["note"]["rows_total"] == 2
    assert run("get_employee_login_history", {"active_only": True})["note"]["rows_total"] == 1
    recent = run("get_employee_login_history", {"days": 7})
    assert sorted(r["employee_name"] for r in recent["data"]) == ["Asha Rao", "Asha Rao", "Pooja Iyer", "Ravi Patil"]
    assert recent["note"]["scan"]["complete"] is True


def test_login_history_for_one_employee_sends_the_id():
    _, seen = recorded("get_employee_login_history", {"user_id": F.uid(2)})
    assert seen[0].url.params["user_id"] == F.uid(2)


def test_login_history_tolerates_a_name_sent_as_an_object():
    def handler(request):
        rows = json.loads(F.backend(request).content)
        rows["data"][0]["employee_name"] = {"name": "Asha Rao", "email": "asha.rao@example.com"}
        return httpx.Response(200, json=rows)

    out = run("get_employee_login_history", {}, handler)
    assert out["data"][0]["employee_name"] == "Asha Rao" and "asha.rao@" not in json.dumps(out)


# =================================== audit logs ===================================
def test_audit_shows_names_not_emails_and_scrubs_the_text():
    out = run("get_employee_audit_logs")
    text = json.dumps(out)
    for secret in ("divya.shah@example.com", "9876500005", "ABCDE1234F", "meena.kale@example.com", "avatar", "performed_by_email", "audit_id"):
        assert secret not in text, secret
    rows = {r["action_type"] + r["created_on"]: r for r in out["data"]}
    created = rows["USER_CREATED2026-11-25"]
    assert created["performed_by"] == "Asha Rao" and created["details"] == "Created account for Divya Shah (d***@example.com, ******0005)"
    assert rows["USER_UPDATED2026-11-12"]["target_label"] == "m***@example.com"
    assert rows["USER_ACTIVATED2026-10-02"]["details"] == "Activated Anil Kumar; PAN *** recorded"


def test_audit_figures_and_totals():
    out = run("get_employee_audit_logs")
    rows = out["data"]
    assert rows[0]["created_on"] == "2026-11-29" and rows[0]["days_ago"] == 2 and rows[0]["is_failed"] is True and rows[0]["action_label"] == "Failed login"
    t = out["note"]["page_totals"]
    assert (t["entries"], t["failed"]) == (7, 2) and t["by_action"]["Failed login"] == 2 and t["by_person"] == {"Asha Rao": 4, "Suresh Nair": 2, "Pooja Iyer": 1}
    assert t["by_role"]["Partner Admin"] == 4 and t["by_status"] == {"FAILED": 2, "SUCCESS": 5}


def test_audit_takes_a_role_by_name_and_sends_its_id():
    out, seen = recorded("get_employee_audit_logs", {"role": "partner admin"})
    sent = next(r for r in seen if r.url.path.endswith("/audit-logs")).url.params
    assert sent["role"] == "R002" and {r["performed_by"] for r in out["data"]} == {"Asha Rao"} and out["note"]["rows_total"] == 4
    none = run("get_employee_audit_logs", {"role": "Astronaut"})
    assert none["ok"] and none["data"] == [] and "Accountant" in none["note"]["roles"]


def test_audit_filters_and_the_default_page():
    out, seen = recorded("get_employee_audit_logs", {"action_type": "LOGIN_FAILED", "status": "FAILED", "date_from": "2026-11-01", "search": "suresh"})
    q = seen[0].url.params
    assert (q["action_type"], q["status"], q["date_from"], q["search"], q["limit"]) == ("LOGIN_FAILED", "FAILED", "2026-11-01", "suresh", "25")
    assert out["note"]["rows_total"] == 2


# =================================== get_employee_totals ===================================
def totals(args=None, shape="shared"):
    with F.use_shape(shape):
        return run("get_employee_totals", args)


def test_totals_by_status_role_and_team_in_both_shapes():
    for shape in SHAPES:
        d = totals(shape=shape)["data"]
        assert d["employees"] == 9 and d["by_status"] == {"Active": 6, "Inactive": 1, "Deactivated": 1, "Pending": 1}, shape
        assert d["active_pct"] == 66.7                                                    # each person once, unlike the summary
        assert d["by_role"] == {"Sales Executive": 3, "Accountant": 2, "Warehouse Manager": 2, "Operations Lead": 1, "Partner Admin": 1}
        assert d["by_team"] == {"Operations": 3, "Sales": 3, "Finance": 2, "No team": 1}


def test_totals_managers_login_and_security():
    d = totals()["data"]
    assert d["managers"] == {"count": 2, "names": ["Asha Rao", "Pooja Iyer"], "more": 0}
    assert d["without_reporting_manager"] == {"count": 1, "names": ["Neha Joshi"], "more": 0}
    assert d["login"]["by_recency"] == {"within 30 days": 2, "within 7 days": 2, "never": 1, "today": 1} and d["login"]["active_employees"] == 6
    assert d["login"]["never_logged_in"] == {"count": 2, "names": ["Anil Kumar", "Divya Shah"], "more": 0}
    assert d["login"]["not_logged_in_for_30_days"]["count"] == 0 and d["login"]["logged_in_last_7_days_pct"] == 50.0
    assert d["security"]["two_factor_off"]["names"] == ["Divya Shah", "Meena Kale"]
    assert d["security"]["must_reset_on_next_login"]["names"] == ["Divya Shah", "Pooja Iyer"]
    assert d["joined"] == {"last_30_days": 1, "last_90_days": 2}


def test_totals_for_one_role_or_team_and_a_clear_answer_for_an_unknown_one():
    d = totals({"team": "operations"})["data"]
    assert d["employees"] == 3 and d["by_team"] == {"Operations": 3} and d["scope"] == {"team": "operations"}
    assert totals({"role": "accountant"})["data"]["by_status"] == {"Active": 1, "Deactivated": 1}
    out = totals({"role": "Astronaut"})
    assert out["ok"] and out["data"] == [] and "no role" in out["note"]["not_found"]


def test_totals_name_people_but_never_give_contacts_and_report_the_scan():
    out = totals()
    text = json.dumps(out)
    for secret in SECRETS:
        assert secret not in text, secret
    assert out["note"]["scan"] == {"orders_read": 9, "orders_matching": 9, "complete": True}


def test_totals_with_nobody_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = run("get_employee_totals", handler=empty)["data"]
    assert d["employees"] == 0 and d["login"]["logged_in_last_7_days_pct"] is None and d["by_role"] == {}


# =================================== nothing private leaves any tool ===================================
def test_no_tool_returns_a_full_email_mobile_hash_ip_or_pan_in_either_shape():
    calls = [("list_employees", {"limit": 100}), ("get_employee_summary", {}), ("get_employee_totals", {}), ("list_employee_roles", {}),
             ("list_employee_teams", {}), ("list_employee_statuses", {}), ("list_reporting_managers", {}), ("get_my_profile", {}),
             ("get_employee_login_history", {"limit": 100}), ("get_employee_audit_logs", {"limit": 100})]
    for shape in SHAPES:
        with F.use_shape(shape):
            for tool, args in calls:
                text = json.dumps(run(tool, args))
                for secret in SECRETS:
                    assert secret not in text, (shape, tool, secret)
