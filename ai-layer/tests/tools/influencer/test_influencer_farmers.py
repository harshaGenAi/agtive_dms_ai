"""Influencer farmer roster tools: summary, list, totals and privacy. Expected values come from the fixture in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.influencer.farmers import FARMERS, SECRETS, farmer, make_backend
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 12, 4)
CTX = UserContext(token="t", user_id="u9", org_id="", org_type="INFLUENCER", allowed_modules=set())


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def test_summary_has_counts_and_recent_names_only():
    out, text, _ = run("get_influencer_farmer_hub_summary")
    d = out["data"]
    assert d["total_farmers"] == 5 and d["farmers_onboarded_this_month"] == 2 and d["new_in_last_24_hours"] == 1
    assert d["recent_onboards"] == [{"farmer_id": "f-1", "name": "Ramesh Patil", "display_id": "FRM0001", "onboarded_on": "2026-12-03"}]
    for s in SECRETS:
        assert s not in text


def test_list_rows_are_slim_and_have_no_phone():
    out, text, backend = run("list_influencer_farmers")
    assert backend.seen[0]["pageSize"] == "25" and backend.seen[0]["page"] == "1"
    assert out["note"]["rows_total"] == 5
    row = out["data"][0]
    assert row == {"farmer_id": "f-1", "name": "Ramesh Patil", "display_id": "FRM0001", "village": "Khed", "state": "Maharashtra",
                   "land_area_acres": 4.0, "status": "ACTIVE", "source": "influencer_onboarded", "onboarded_on": "2026-12-03",
                   "days_since_onboarded": 1, "is_new": True}
    for s in SECRETS:
        assert s not in text, s


def test_state_comes_from_location_when_there_is_no_village():
    out, _, _ = run("list_influencer_farmers")
    anita = next(r for r in out["data"] if r["name"] == "Anita Joshi")
    assert anita["state"] == "Gujarat" and anita["village"] is None and anita["is_new"] is False
    assert out["note"]["page_totals"]["new_in_last_30_days"] == 3        # Dec 3, Dec 1, Nov 10 (24 days)


def test_village_filter_reads_every_page_and_total_is_exact():
    many = [farmer(i, f"Farmer {i}", "Khed" if i % 4 == 0 else "Sinnar", "Maharashtra", 1.0, "ACTIVE", "referral", "2026-11-01")
            for i in range(250)]
    backend = make_backend(many)
    out, _, _ = run("list_influencer_farmers", {"village": "khe", "pageSize": 10, "page": 2}, backend)
    expect = sum(1 for i in range(250) if i % 4 == 0)
    assert out["note"]["rows_total"] == expect and out["data"]["total"] == expect and len(out["data"]["farmers"]) == 10
    assert out["note"]["scan"]["complete"] is True and len(backend.seen) == 3


def test_search_and_filter_reach_the_backend():
    out, _, backend = run("list_influencer_farmers", {"search": "sita", "filter": "all", "page": 2, "pageSize": 5})
    assert backend.seen[0] == {"filter": "all", "search": "sita", "page": "2", "pageSize": "5"}


def test_totals_match_plain_sums():
    out, text, backend = run("get_influencer_farmer_totals")
    d = out["data"]
    acres = sum(f["landAreaAcres"] or 0 for f in FARMERS)
    assert d["farmers"]["count"] == 5 and d["farmers"]["active"] == 4 and d["farmers"]["inactive"] == 1
    assert d["farmers"]["by_source"] == {"influencer_onboarded": 3, "referral": 2}
    assert d["land"]["total_acres"] == acres and d["land"]["farmers_without_land"] == 1
    assert d["land"]["largest_holders"][0] == {"name": "Mohan Rao", "display_id": "FRM0003", "village": "Sinnar", "acres": 12.0}
    assert d["onboarding"]["new_this_month"] == 2 and d["onboarding"]["new_last_7_days"] == 2
    assert d["onboarding"]["new_last_30_days"] == 3 and d["onboarding"]["by_month"] == {"2026-10": 2, "2026-11": 1, "2026-12": 2}
    assert d["villages"]["by_village"]["Khed"] == {"farmers": 2, "acres": 6.5} and d["villages"]["farmers_without_village"] == 1
    assert d["states"]["by_state"] == {"Maharashtra": 4, "Gujarat": 1}
    assert out["note"]["scan"]["complete"] is True
    for s in SECRETS:
        assert s not in text


def test_totals_read_every_page():
    many = [farmer(i, f"Farmer {i}", "Khed", "Maharashtra", 1.0, "ACTIVE", "referral", "2026-11-01") for i in range(230)]
    backend = make_backend(many)
    out, _, _ = run("get_influencer_farmer_totals", backend=backend)
    assert out["data"]["farmers"]["count"] == 230 and out["data"]["land"]["total_acres"] == 230.0 and len(backend.seen) == 3


def test_cap_is_reported():
    many = [farmer(i, f"Farmer {i}", "Khed", "Maharashtra", 1.0, "ACTIVE", "referral", "2026-11-01") for i in range(2100)]
    out, _, _ = run("get_influencer_farmer_totals", backend=make_backend(many))
    assert out["note"]["scan"]["complete"] is False and "partial" in out["note"]["scan"]["warning"]


def test_phone_in_a_deployed_row_with_other_key_names_does_not_leak():
    odd = [{**FARMERS[0], "contact_number": "9000000001", "email": "ramesh@example.com", "aadhaar": "123412341234", "panNumber": "ABCDE1234F"}]
    for tool in ("list_influencer_farmers", "get_influencer_farmer_totals"):
        text = run(tool, backend=make_backend(odd))[1]
        for s in ("9000000001", "ramesh@example.com", "123412341234", "ABCDE1234F", "9876543210"):
            assert s not in text, (tool, s)


def test_odd_replies_never_raise():
    for body in ([], None, {"data": None}, {"data": {"x": 1}}, {"data": ["a", 3], "total": 2}, "text", {"data": [{"name": {"n": 1}}], "total": "x"}):
        handler = lambda request, b=body: httpx.Response(200, json=b)  # noqa: E731
        for tool, args in (("list_influencer_farmers", {}), ("list_influencer_farmers", {"village": "x"}),
                           ("get_influencer_farmer_totals", {}), ("get_influencer_farmer_hub_summary", {})):
            assert isinstance(json.loads(invoke(tool, args, handler, CTX).content), dict)
