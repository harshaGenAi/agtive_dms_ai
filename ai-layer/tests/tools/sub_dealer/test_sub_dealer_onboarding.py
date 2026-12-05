"""Sub-dealer onboarding (SDL007): waiting retailer applications, own approval chain, mapping requests, privacy."""
import json
from unittest import mock

import httpx

from tests.fixtures.sub_dealer.onboarding import REQUESTS, SECRETS, TODAY, Backend
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics


def run(tool, args=None, backend=None):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args or {}, backend or Backend(), CTX).content)


def leaked(out):
    text = json.dumps(out)
    return [s for s in SECRETS if s in text] + [k for k in ("request_id", "dealer_id", "partner_id", "parent_email", "url") if k in text]


def test_waiting_requests_get_waits_and_sla_flags_and_no_ids():
    backend = Backend()
    out = run("list_sub_dealer_retailer_onboarding_requests", {}, backend)
    assert backend.requests[0].url.params["limit"] == "25"
    by = {r["dealer_name"]: r for r in out["data"]}
    assert by["Green Retail"]["days_waiting"] == 20 and by["Green Retail"]["is_sla_overdue"] is True
    assert by["Green Retail"]["days_to_sla_due"] == -13
    assert by["Sunrise Agro"]["is_resubmitted"] is True and by["Sunrise Agro"]["days_since_last_action"] == 3
    assert by["Kisan Mart"]["is_sla_overdue"] is False and by["Kisan Mart"]["days_to_sla_due"] == 3
    assert out["note"]["page_totals"]["longest_wait_days"] == 20 and out["note"]["rows_total"] == 4
    assert not leaked(out), leaked(out)


def test_filters_read_every_waiting_request():
    over = run("list_sub_dealer_retailer_onboarding_requests", {"overdue_only": True})
    assert sorted(r["dealer_name"] for r in over["data"]) == ["Green Retail", "Sunrise Agro"] and over["note"]["scan"]["complete"]
    resub = run("list_sub_dealer_retailer_onboarding_requests", {"status": "RESUBMITTED"})
    assert [r["dealer_name"] for r in resub["data"]] == ["Sunrise Agro"]
    slow = run("list_sub_dealer_retailer_onboarding_requests", {"min_days_waiting": 10})
    assert sorted(r["dealer_name"] for r in slow["data"]) == ["Green Retail", "Sunrise Agro"]
    named = run("list_sub_dealer_retailer_onboarding_requests", {"search": "kisan"})
    assert [r["dealer_name"] for r in named["data"]] == ["Kisan Mart"]


def test_totals_read_every_page():
    many = [dict(REQUESTS[1], request_id=f"x{i}", dealer_name=f"R{i}") for i in range(130)]
    d = run("get_sub_dealer_retailer_onboarding_totals", {}, Backend(requests=many))
    assert d["data"]["waiting"] == 130 and d["note"]["scan"] == {"orders_read": 130, "orders_matching": 130, "complete": True}
    small = run("get_sub_dealer_retailer_onboarding_totals")["data"]
    assert small["waiting"] == 4 and small["resubmitted"] == 1 and small["sla_overdue"] == 2 and small["sla_overdue_pct"] == 50.0
    assert small["longest_wait_days"] == 20 and small["oldest"]["dealer_name"] == "Green Retail"
    assert small["waiting_over_14_days"] == 1 and small["waiting_over_7_days"] == 2 and small["average_wait_days"] == round((20 + 4 + 14 + 1) / 4, 1)
    assert small["by_current_role"] == {"Partner Admin": 3, "Sub-Dealer Admin": 1}
    assert not leaked(small)


def test_own_onboarding_keeps_the_chain_and_nothing_private():
    out = run("get_sub_dealer_onboarding_progress")
    assert out["ok"] and not leaked(out), leaked(out)
    d = out["data"]
    assert d["steps_total"] == 4 and d["steps_approved"] == 2 and d["steps_pending"] == 2 and d["progress_pct"] == 50.0
    assert d["current_step_label"] == "Partner Admin review" and d["current_step_number"] == 3 and d["is_fully_approved"] is False
    assert d["last_approved_on"] == "2026-11-20" and d["last_approved_by"] == "Bala"
    assert d["days_in_current_step"] == 14 and d["days_since_registered"] == 33
    assert d["documents_count"] == 2 and d["document_types"] == ["PAN", "Fertilizer License"]
    assert d["multi_level_approval"][0]["approvedBy"] == {"name": "Asha", "role": "TSM"}
    assert d["dealer"]["name"] == "Self Sub Dealer" and "pan_number" not in d["dealer"] and "primary_contact_mobile" not in d["dealer"]
    assert d["dealer"]["approved_credit_limit"] == 80000


def test_own_onboarding_asks_for_the_callers_own_org_not_a_model_value():
    backend = Backend()
    run("get_sub_dealer_onboarding_progress", {}, backend)
    assert "/by-dealer/PRT00001/workflow-detail" in backend.requests[0].url.path


def test_fully_approved_chain():
    done = json.loads(json.dumps(__import__("tests.fixtures.sub_dealer.onboarding", fromlist=["WORKFLOW"]).WORKFLOW))
    for step in done["multi_level_approval"]:
        step.update(status="approved", date_iso="2026-12-01T09:00:00+00:00")
    d = run("get_sub_dealer_onboarding_progress", {}, Backend(workflow=done))["data"]
    assert d["is_fully_approved"] is True and d["current_step_label"] is None and d["progress_pct"] == 100.0


def test_mapping_requests_drop_the_parent_email_and_mask_remarks():
    out = run("list_sub_dealer_parent_mapping_requests")
    assert out["ok"] and not leaked(out), leaked(out)
    by = {r["parent_name"]: r for r in out["data"]}
    assert by["North Dealer"]["is_pending"] is True and by["North Dealer"]["days_pending"] == 10
    assert by["South Dealer"]["decided_on"] == "2026-11-05" and by["South Dealer"]["days_to_decide"] == 4
    assert by["East Dealer"]["status"] == "REJECTED" and by["East Dealer"]["remarks"] == "not in region"
    assert out["note"]["page_totals"]["by_status"] == {"PENDING": 1, "APPROVED": 1, "REJECTED": 1}
    only = run("list_sub_dealer_parent_mapping_requests", {"status": "APPROVED"})
    assert [r["parent_name"] for r in only["data"]] == ["South Dealer"]


def test_no_tool_raises_on_an_odd_reply():
    calls = (("list_sub_dealer_retailer_onboarding_requests", {}), ("list_sub_dealer_retailer_onboarding_requests", {"overdue_only": True}),
             ("get_sub_dealer_retailer_onboarding_totals", {}), ("get_sub_dealer_onboarding_progress", {}),
             ("list_sub_dealer_parent_mapping_requests", {}), ("list_sub_dealer_parent_mapping_requests", {"status": "PENDING"}))
    for body in ([], None, "x", {"data": None}, {"data": {"odd": 1}}, {"data": [1, "a", None]}, {"data": {"multi_level_approval": "x", "documents": [1]}}):
        for tool, args in calls:
            json.loads(invoke(tool, args, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
