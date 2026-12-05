"""The partner dealer-network tools (PRT007): what each keeps, drops and adds, and that nothing private gets through."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import network as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

# Values from the dealer rows that must never reach the model: identifiers, bank and signature data, contacts, addresses.
PRIVATE = ("ABCDE0", "1234 5678", "24ABCDE", "HDFC", "account_number", "50100123456789", "ifsc", "base64", "signature", "@example.com",
           "98000000", "Mill Road", "persons_data", "999988887777", "licence.pdf", "bank_facilities", "pan_number", "aadhar", "gst_number")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None, handler=F.backend):
    seen = []

    def spy(request):
        seen.append(request)
        return handler(request)

    return run(tool, args, spy), seen


def no_private(out):
    text = json.dumps(out)
    leaked = [p for p in PRIVATE if p in text]
    assert not leaked, leaked


def codes(out):
    return sorted(r["dealer_code"] for r in out["data"])


# =================================== list_dealers ===================================
def test_dealer_list_keeps_21_fields_adds_3_and_returns_nothing_private():
    out = run("list_dealers", {"limit": 100})
    no_private(out)
    row = next(r for r in out["data"] if r["dealer_code"] == "DC001")
    assert sorted(row) == sorted(["dealer_id", "dealer_code", "name", "network_type", "dealer_type", "status", "is_active", "deactivation_reason",
                                  "city", "district", "state", "tsm_territory", "primary_contact_name", "recommended_credit_limit",
                                  "approved_credit_limit", "credit_period", "credit_score", "risk_level", "parent_type", "parent_name",
                                  "created_at", "days_since_onboarded", "has_territory", "has_credit_limit"])
    assert (row["state"], row["tsm_territory"], row["approved_credit_limit"], row["risk_level"], row["parent_type"]) == ("Gujarat", "North", 100000.0, "Low", "Partner")


def test_dealer_list_default_shows_active_and_inactive_only_and_asks_for_25():
    out, seen = recorded("list_dealers")
    assert seen[0].url.params["limit"] == "25" and out["note"]["rows_total"] == 11
    assert "DC007" not in codes(out)                                    # the pending dealer is on the onboarding page, not here
    assert [r["dealer_code"] for r in out["data"]][0] == "DC006"        # newest first


def test_dealer_list_flags():
    rows = {r["dealer_code"]: r for r in run("list_dealers", {"limit": 100})["data"]}
    assert (rows["DC005"]["days_since_onboarded"], rows["DC005"]["has_territory"]) == (21, False)
    assert rows["DC003"]["has_credit_limit"] is False and rows["DC001"]["has_credit_limit"] is True
    assert rows["SD002"]["deactivation_reason"] == "Closed shop" and rows["SD001"]["parent_name"] == "Green Agro" and rows["RT001"]["parent_type"] == "Sub-Dealer"


def test_dealer_list_page_totals():
    t = run("list_dealers", {"limit": 100})["note"]["page_totals"]
    assert t["dealers"] == 11 and t["by_status"] == {"active": 9, "inactive": 2} and t["by_network_type"] == {"Dealer": 6, "Sub-Dealer": 2, "Retailer": 3}
    assert t["by_state"] == {"Gujarat": 5, "Maharashtra": 3, "Karnataka": 2, "Telangana": 1}
    assert (t["without_territory"], t["without_credit_limit"], t["approved_credit_limit_total"]) == (1, 3, 292000.0)
    assert "this page" in t["scope"]


def test_dealer_list_backend_filters_are_sent():
    _, seen = recorded("list_dealers", {"status": "pending", "network_type": "Dealer", "search": "pend", "unassigned": True, "sort_by": "name",
                                        "sort_dir": "asc", "date_from": "2026-11-01"})
    q = seen[0].url.params
    assert (q["status"], q["network_type"], q["search"], q["unassigned"], q["sort_by"], q["date_from"]) == ("pending", "Dealer", "pend", "true", "name", "2026-11-01")
    assert codes(run("list_dealers", {"status": "pending"})) == ["DC007"]
    assert codes(run("list_dealers", {"unassigned": True})) == ["DC005"]


def test_dealer_list_filters_the_backend_lacks_read_every_dealer_and_give_an_exact_total():
    by_state = run("list_dealers", {"state": "guj", "limit": 100})
    assert codes(by_state) == ["DC001", "DC003", "DC006", "RT001", "SD001"] and by_state["note"]["rows_total"] == 5 and by_state["note"]["scan"]["complete"] is True
    assert codes(run("list_dealers", {"risk_level": "low", "limit": 100})) == ["DC001", "DC005", "RT001", "SD001"]
    assert codes(run("list_dealers", {"territory": "nor", "limit": 100})) == ["DC001", "DC003", "DC006", "RT001", "SD001"]   # the backend wants an exact name
    assert codes(run("list_dealers", {"no_credit_limit": True, "limit": 100})) == ["DC003", "RT002", "SD002"]
    assert codes(run("list_dealers", {"state": "Gujarat", "no_credit_limit": True})) == ["DC003"]


def test_dealer_list_scan_mode_pages_and_keeps_privacy():
    out = run("list_dealers", {"state": "Gujarat", "skip": 1, "limit": 2})
    assert len(out["data"]) == 2 and out["note"]["rows_total"] == 5
    no_private(out)


# =================================== get_network_summary ===================================
def test_summary_has_the_counts_the_ranks_and_the_shares():
    out, seen = recorded("get_network_summary")
    d = out["data"]
    assert seen[0].url.path.endswith("/dealers/partner/PRT00001/summary")
    assert (d["dealers"], d["sub_dealers"], d["retailers"], d["influencers"], d["network_entities"]) == (7, 2, 3, 4, 12)
    assert [(t["rank"], t["name"], t["share_of_top_pct"]) for t in d["top_dealers"]] == [(1, "Green Agro", 60.0), (2, "Sunrise Traders", 30.0), (3, "Delta Inputs", 10.0)]
    assert d["top_dealers_total_sales"] == 100000.0


def test_summary_counts_differ_from_the_list_and_the_note_says_why():
    out = run("get_network_summary")
    assert out["data"]["dealers"] == 7 and run("list_dealers", {"network_type": "Dealer"})["note"]["rows_total"] == 6      # 7 includes the pending dealer
    assert "whatever their status" in out["note"]["definitions"]["counts"] and "0.0 also means" in out["note"]["definitions"]["growth_pct"]


# =================================== get_network_totals ===================================
def totals(args=None):
    return run("get_network_totals", args)["data"]


def test_totals_counts():
    d = totals()["dealers"]
    assert (d["count"], d["active"], d["inactive"]) == (11, 9, 2)
    assert d["by_status"] == {"active": 9, "inactive": 2} and d["by_network_type"] == {"Dealer": 6, "Sub-Dealer": 2, "Retailer": 3}


def test_totals_onboarding_territory_geography():
    d = totals()
    assert d["onboarding"]["new_last_30_days"] == 2 and d["onboarding"]["new_last_90_days"] == 2 and d["onboarding"]["latest_onboarded_on"] == "2026-11-20"
    assert d["onboarding"]["by_month"]["2026-11"] == 2
    assert d["territory"] == {"with_territory": 10, "without_territory": 1, "by_territory": {"North": 5, "West": 3, "South": 2}}
    assert d["geography"] == {"states": 4, "by_state": {"Gujarat": 5, "Maharashtra": 3, "Karnataka": 2, "Telangana": 1}}


def test_totals_credit_and_risk():
    c = totals()["credit"]
    assert (c["with_limit"], c["without_limit"], c["total_approved_limit"], c["avg_approved_limit"], c["total_recommended_limit"]) == (8, 3, 292000.0, 36500.0, 375000.0)
    assert c["by_risk_level"] == {"Low": 4, "Medium": 3, "High": 1, "Not set": 3}
    assert c["largest_limits"][0] == {"dealer": "Green Agro", "dealer_code": "DC001", "approved_credit_limit": 100000.0, "risk_level": "Low"}
    assert c["by_credit_period"]["30"] == 4


def test_totals_inactive_and_parents():
    d = totals()
    assert d["inactive"] == {"count": 2, "by_reason": {"Credit default": 1, "Closed shop": 1}}
    assert d["parents"]["by_parent"]["Geetha Partner"] == 6 and d["parents"]["by_parent"]["Green Agro"] == 1


def test_totals_filters_are_sent_and_the_scan_is_reported():
    out, seen = recorded("get_network_totals", {"network_type": "Dealer", "status": "pending", "date_from": "2026-11-01"})
    q = seen[0].url.params
    assert (q["network_type"], q["status"], q["date_from"]) == ("Dealer", "pending", "2026-11-01")
    assert out["data"]["dealers"]["count"] == 1 and out["data"]["scope"] == {"network_type": "Dealer", "status": "pending", "date_from": "2026-11-01"}
    assert out["note"]["scan"]["complete"] is True


def test_totals_never_carry_a_private_value_and_cope_with_an_empty_network():
    no_private(run("get_network_totals"))
    empty = lambda r: httpx.Response(200, json={"data": [], "total": 0})
    d = run("get_network_totals", handler=empty)["data"]
    assert d["dealers"]["count"] == 0 and d["credit"]["avg_approved_limit"] is None and d["onboarding"]["latest_onboarded_on"] is None


# =================================== list_dealers_without_orders ===================================
def silent(args=None, handler=F.backend):
    return run("list_dealers_without_orders", args, handler)


def test_silent_dealers_default_30_days():
    out = silent()
    assert [(r["dealer_code"], r["never_ordered"], r["last_order_on"], r["days_since_last_order"]) for r in out["data"]] == [
        ("DC003", True, None, None), ("DC006", True, None, None), ("DC002", False, "2026-09-15", 77)]
    n = out["note"]
    assert (n["dealers_checked"], n["ordered_recently"], n["silent_pct"], n["never_ordered"], n["days"]) == (5, 2, 60.0, 2, 30)


def test_a_cancelled_order_does_not_count_and_the_window_moves_the_answer():
    assert [r["dealer_code"] for r in silent({"days": 90})["data"]] == ["DC003", "DC006"]        # DC002's 77-day-old order is inside 90 days
    five = silent({"days": 5})["data"]                                                           # DC001 last ordered 6 days ago
    assert [r["dealer_code"] for r in five] == ["DC003", "DC006", "DC002", "DC001"] and five[-1]["days_since_last_order"] == 6
    assert "DC003" in [r["dealer_code"] for r in silent({"days": 90})["data"]]                    # only a cancelled order: still never ordered


def test_silent_dealers_options():
    assert [r["dealer_code"] for r in silent({"include_inactive": True})["data"]] == ["DC004", "DC003", "DC006", "DC002"]   # never ordered first, by name
    assert [r["dealer_code"] for r in silent({"state": "gujarat"})["data"]] == ["DC003", "DC006"]


def test_only_the_dealer_tier_is_looked_at_and_nothing_private_is_returned():
    out, seen = recorded("list_dealers_without_orders")
    assert any(r.url.params.get("network_type") == "Dealer" for r in seen if r.url.path.endswith("/dealers/"))
    assert {r["dealer_code"] for r in out["data"]}.isdisjoint({"SD001", "RT001"})
    no_private(out)


def test_silent_dealers_warn_when_not_every_order_was_read():
    def handler(request):
        if request.url.path.endswith("/orders/list-orders"):
            skip = int(request.url.params["skip"])
            rows = [dict(F.ORDERS[0], order_id=f"x{skip + i}", created_at="2026-11-25T08:00:00+00:00") for i in range(100)]
            return httpx.Response(200, json={"data": rows, "total": 2500})
        return F.backend(request)

    n = silent(handler=handler)["note"]
    assert n["orders_scan"]["complete"] is False and "never ordered" in n["warning"] and "2000 of 2500" in n["warning"]


# =================================== get_network_state_distribution ===================================
def test_state_distribution_for_one_tier_lists_only_states_with_a_network():
    out, seen = recorded("get_network_state_distribution", {"network_type": "Dealer"})
    d = out["data"]
    assert [(s["rank"], s["state_name"], s["total_count"], s["share_pct"]) for s in d["states"]] == [(1, "Gujarat", 3, 60.0), (2, "Maharashtra", 1, 20.0), (3, "Telangana", 1, 20.0)]
    assert d["summary"] == {"total_network_count": 5, "states_with_network": 3, "max_state_count": 3, "unmatched_count": 0}
    assert d["top_state"] == {"state_name": "Gujarat", "total_count": 3} and len(seen) == 1
    text = json.dumps(d)
    for gone in ("legend", "filter_options", "color", "fpo_count", "Kerala", "Goa"):
        assert gone not in text, gone


def test_state_distribution_without_a_tier_adds_the_three_tiers_and_never_asks_for_the_platform_wide_one():
    out, seen = recorded("get_network_state_distribution")
    assert sorted(r.url.params["network_type"] for r in seen) == ["Dealer", "Retailer", "Sub-Dealer"]
    s = {x["state_name"]: x for x in out["data"]["states"]}
    assert (s["Gujarat"]["dealer_count"], s["Gujarat"]["sub_dealer_count"], s["Gujarat"]["retailer_count"], s["Gujarat"]["total_count"]) == (3, 1, 1, 5)
    assert s["Maharashtra"]["total_count"] == 2 and out["data"]["summary"]["total_network_count"] == 9 and out["data"]["summary"]["states_with_network"] == 4
    assert out["data"]["network_type"] == "all"


def test_state_distribution_sends_its_filters():
    _, seen = recorded("get_network_state_distribution", {"network_type": "Dealer", "onboarding_status": "all", "date_from": "2026-11-01"})
    q = seen[0].url.params
    assert (q["onboarding_status"], q["date_from"]) == ("all", "2026-11-01")


# =================================== list_network_entities_in_state ===================================
def test_entities_in_a_state_by_id_keep_no_phone_or_email():
    out, seen = recorded("list_network_entities_in_state", {"network_type": "Dealer", "state_id": "STA-001"})
    text = json.dumps(out)
    assert "contact_mobile" not in text and "contact_email" not in text and "@example.com" not in text and "98000000" not in text
    assert [r["code"] for r in out["data"]["rows"]] == ["DC001", "DC003", "DC006"] and out["data"]["state_name"] == "Gujarat" and out["note"]["rows_total"] == 3
    assert seen[0].url.params["limit"] == "25" and out["data"]["rows"][2]["days_since_onboarded"] == 11
    assert out["note"]["page_totals"]["by_status"] == {"approved": 3} and out["note"]["page_totals"]["by_city"] == {"Surat": 1, "Rajkot": 1, "Vadodara": 1}


def test_entities_in_a_state_by_name_find_the_id_first():
    out, seen = recorded("list_network_entities_in_state", {"network_type": "Dealer", "state_name": "gujarat"})
    assert [r.url.path.rsplit("/", 1)[1] for r in seen] == ["state-distribution", "entities"] and seen[1].url.params["state_id"] == "STA-001"
    assert [r["code"] for r in out["data"]["rows"]] == ["DC001", "DC003", "DC006"]
    assert [r["code"] for r in run("list_network_entities_in_state", {"network_type": "Retailer", "state_name": "mahar"})["data"]["rows"]] == ["RT003"]


def test_entities_need_a_state_and_a_known_one():
    out, seen = recorded("list_network_entities_in_state", {"network_type": "Dealer"})
    assert out["ok"] is False and "state_id or state_name" in out["error"] and not seen
    assert "No state called" in run("list_network_entities_in_state", {"network_type": "Dealer", "state_name": "Atlantis"})["error"]


# =================================== list_network_users ===================================
def test_users_of_one_tier_have_masked_contacts_and_no_ids():
    out, seen = recorded("list_network_users", {"network_type": "Dealer"})
    text = json.dumps(out)
    assert "asha.rao" not in text and "9811112222" not in text and "user_id" not in text and "org_id" not in text
    row = out["data"][0]
    assert row["name"] == "Asha Rao" and row["email"].startswith("a***@") and row["mobile"].endswith("2222") and row["mobile"].startswith("*")
    assert (row["role"], row["dealer_name"], row["dealer_code"], row["network_type"]) == ("Dealer Admin", "Green Agro", "DC001", "Dealer")
    t = out["note"]["totals"]
    assert (t["users"], t["active"], t["dealers_with_users"]) == (3, 2, 2) and t["by_role"] == {"Dealer Admin": 2, "Accountant": 1}
    assert seen[0].url.params["network_type"] == "Dealer"


def test_users_of_all_tiers_ask_for_each_tier_and_never_for_farmers():
    out, seen = recorded("list_network_users")
    assert sorted(r.url.params["network_type"] for r in seen) == ["Dealer", "Retailer", "Sub-Dealer"]
    assert out["note"]["totals"]["users"] == 5 and "Some Farmer" not in json.dumps(out) and out["note"]["totals"]["by_network_type"] == {"Dealer": 3, "Sub-Dealer": 1, "Retailer": 1}


def test_users_can_be_filtered_by_role_and_status():
    assert [u["name"] for u in run("list_network_users", {"role": "account"})["data"]] == ["Ravi Patil"]
    active = run("list_network_users", {"network_type": "Dealer", "active_only": True})
    assert [u["name"] for u in active["data"]] == ["Asha Rao", "Ravi Patil"] and active["note"]["totals"]["users"] == 2
    assert [u["name"] for u in run("list_network_users", {"network_type": "Dealer", "search": "sunrise"})["data"]] == ["Meena Kale"]


# =================================== list_dealer_audit_logs ===================================
def test_audit_has_names_only_dates_and_counts():
    out, seen = recorded("list_dealer_audit_logs")
    text = json.dumps(out)
    assert "example.com" not in text and "avatar" not in text and "log_id" not in text and "entity_id" not in text
    assert seen[0].url.params["limit"] == "25"
    assert [r["performed_by"] for r in out["data"]] == ["Asha Rao", "Ravi Patil", "Asha Rao", "Asha Rao"]
    first = out["data"][3]
    assert (first["created_on"], first["days_ago"], first["dealer_code"]) == ("2026-12-01", 0, "DC005")
    t = out["note"]["page_totals"]
    assert t["entries"] == 4 and t["dealers_touched"] == 3 and t["by_person"] == {"Asha Rao": 3, "Ravi Patil": 1}
    assert t["by_action"] == {"Approved": 1, "Submitted": 1, "Deactivated": 1, "Updated": 1} and (t["newest_on"], t["oldest_on"]) == ("2026-12-01", "2026-11-15")


def test_audit_filters_are_sent():
    _, seen = recorded("list_dealer_audit_logs", {"action": "APPROVE", "date_from": "2026-11-01", "limit": 5})
    q = seen[0].url.params
    assert (q["action"], q["date_from"], q["limit"]) == ("APPROVE", "2026-11-01", "5")


# =================================== list_dealer_onboarding_requests ===================================
def test_onboarding_under_review_shows_progress_and_waiting_time_not_the_email():
    out, seen = recorded("list_dealer_onboarding_requests", {"tab": "under_review"})
    text = json.dumps(out)
    assert "dealer_email" not in text and "@example.com" not in text and '"steps"' not in text and seen[0].url.params["limit"] == "25"
    rows = {r["onboarding_id"]: r for r in out["data"]}
    assert (rows["REQ-3"]["steps_done"], rows["REQ-3"]["steps_total"], rows["REQ-3"]["current_step"], rows["REQ-3"]["progress_pct"], rows["REQ-3"]["days_waiting"]) == (1, 4, 2, 25.0, 3)
    assert (rows["REQ-2"]["progress_pct"], rows["REQ-2"]["days_waiting"]) == (75.0, 21) and rows["REQ-1"]["days_waiting"] == 61
    assert rows["REQ-3"]["days_since_rejected"] is None
    t = out["note"]["page_totals"]
    assert (t["requests"], t["longest_wait_days"], t["avg_wait_days"]) == (3, 61, 28.3) and t["by_partner_type"] == {"Dealer": 1, "Sub-Dealer": 1, "Retailer": 1}


def test_onboarding_rejected_shows_when_and_how():
    rows = {r["onboarding_id"]: r for r in run("list_dealer_onboarding_requests", {"tab": "rejected"})["data"]}
    assert (rows["REQ-9"]["days_since_rejected"], rows["REQ-9"]["onboard_type"], rows["REQ-8"]["days_since_rejected"]) == (11, "Self Onboard", 3)
    assert rows["REQ-9"]["days_waiting"] is None and rows["REQ-9"]["steps_done"] is None and "dealer_email" not in rows["REQ-9"]


def test_onboarding_needs_a_tab_and_sends_its_filters():
    refused = run("list_dealer_onboarding_requests", {})
    assert refused["ok"] is False
    _, seen = recorded("list_dealer_onboarding_requests", {"tab": "under_review", "partner_type": "Dealer", "sort_by": "requested_date", "sort_dir": "asc", "month": 11, "year": 2026})
    q = seen[0].url.params
    assert (q["partner_type"], q["sort_by"], q["sort_dir"], q["month"], q["year"]) == ("Dealer", "requested_date", "asc", "11", "2026")
