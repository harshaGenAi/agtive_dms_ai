"""Dealer network (DLR008): children with onboarding figures, the summary, the requests, and the totals."""
import json
from datetime import timedelta

import httpx

from tests.test_core import CTX, invoke
from tools.partner.order_metrics import _today

TODAY = _today()


def ago(days):
    return f"{(TODAY - timedelta(days=days)).isoformat()} 09:00:00"


def child(i, tier="Sub-Dealer", status="Active", territory="Nashik", created=100, submitted=None):
    return {"dealer_id": f"D{i}", "dealer_code": f"C{i}", "name": f"Child {i}", "network_type": tier,
            "primary_contact_name": f"Person {i}", "primary_contact_mobile": f"98765{i:05d}",
            "primary_contact_email": f"c{i}@x.com", "territory": territory, "status": status, "request_id": f"rq{i}",
            "submitted_at": ago(submitted) if submitted is not None else None, "created_at": ago(created)}


CHILDREN = [
    child(1, status="Active", created=400),
    child(2, status="Pending", created=60, submitted=45),                      # pending 45 days
    child(3, status="Pending", created=10, submitted=5, territory=None),       # pending 5 days, no territory
    child(4, "Retailer", "Inactive", "Pune", created=20),
    child(5, status="Rejected", created=200, territory="Pune"),
    child(6, "Retailer", "Active", "Nashik", created=25),
]
REQUESTS = [
    {"request_id": "q1", "requester_name": "Asha", "business_name": "Asha Agro", "contact_mobile": "9811100000",
     "contact_email": "a@x.com", "territory": "Nashik", "status": "Pending", "remarks": None, "requested_at": ago(12)},
    {"request_id": "q2", "requester_name": "Ravi", "business_name": "Ravi Seeds", "contact_mobile": "9822200000",
     "contact_email": "r@x.com", "territory": "Pune", "status": "Approved", "remarks": "ok", "requested_at": ago(90)},
    {"request_id": "q3", "requester_name": "Meena", "business_name": "Meena Traders", "contact_mobile": "9833300000",
     "contact_email": "m@x.com", "territory": "Nashik", "status": "Pending", "requested_at": ago(3)},
]
CALLS = []


def backend(request):
    CALLS.append(request)
    q, path = dict(request.url.params), request.url.path
    if path.endswith("/sub-dealer-summary"):
        assert q["parent_dealer_id"] == "PRT00001"                              # from the login
        tiers = q.get("network_type", "Sub-Dealer").split(",")
        rows = [r for r in CHILDREN if r["network_type"] in tiers]
        if q.get("search"):
            rows = [r for r in rows if q["search"].lower() in r["name"].lower()]
        counts = {"total": len(rows), **{k: sum(r["status"].lower() == k for r in rows)
                                          for k in ("pending", "active", "inactive", "rejected")}}
        if q.get("status") == "live":
            rows = [r for r in rows if r["status"] in ("Active", "Inactive")]
        elif q.get("status"):
            rows = [r for r in rows if r["status"].lower() == q["status"]]
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        return httpx.Response(200, json={"data": {"rows": rows[skip:skip + limit], "total": len(rows), "counts": counts}})
    if path.endswith("/network-summary"):
        return httpx.Response(200, json={"data": {"sub_dealers": 4, "retailers": 7, "top_sub_dealers": [
            {"dealer_id": "D1", "name": "Child 1", "sales_volume": 300000.0, "growth_pct": 12.5},
            {"dealer_id": "D2", "name": "Child 2", "sales_volume": 100000.0, "growth_pct": 0.0}]}})
    if path.endswith("/sub-dealer-requests"):
        return httpx.Response(200, json={"data": REQUESTS})
    return httpx.Response(404)


def run(tool, args=None):
    CALLS.clear()
    return json.loads(invoke(tool, args or {}, backend, CTX).content)


def test_children_carry_onboarding_figures_and_no_contact_details():
    out = run("list_my_sub_dealers")
    rows = {r["dealer_code"]: r for r in out["data"]["rows"]}
    assert set(rows) == {"C1", "C2", "C3", "C5"} and CALLS[0].url.params["limit"] == "25"
    assert rows["C1"]["days_since_onboarded"] == 400 and rows["C1"]["days_pending"] is None
    assert rows["C2"]["days_pending"] == 45 and rows["C3"]["days_pending"] == 5
    assert rows["C3"]["has_territory"] is False and rows["C1"]["has_territory"] is True
    text = json.dumps(out["data"]["rows"])
    for gone in ("98765", "@x.com", "request_id", "rq2", "primary_contact_mobile", "primary_contact_email"):
        assert gone not in text
    assert out["data"]["counts"] == {"total": 4, "pending": 2, "active": 1, "inactive": 0, "rejected": 1}
    pt = out["note"]["page_totals"]
    assert pt["pending"] == 2 and pt["longest_pending_days"] == 45 and pt["without_territory"] == 1


def test_both_tiers_and_the_status_filter_go_to_the_backend():
    out = run("list_my_sub_dealers", {"network_type": "both", "status": "pending"})
    assert CALLS[0].url.params["network_type"] == "Sub-Dealer,Retailer" and CALLS[0].url.params["status"] == "pending"
    assert [r["dealer_code"] for r in out["data"]["rows"]] == ["C2", "C3"]
    assert run("list_my_sub_dealers", {"network_type": "both"})["data"]["counts"]["total"] == 6


def test_territory_and_pending_over_days_read_every_child_and_filter_here():
    out = run("list_my_sub_dealers", {"network_type": "both", "territory": "nash"})
    assert [r["dealer_code"] for r in out["data"]["rows"]] == ["C1", "C2", "C6"] and out["data"]["total"] == 3
    assert out["note"]["scan"]["complete"] is True
    out = run("list_my_sub_dealers", {"pending_over_days": 30})
    assert [r["dealer_code"] for r in out["data"]["rows"]] == ["C2"]
    assert out["data"]["rows"][0]["days_pending"] == 45
    out = run("list_my_sub_dealers", {"network_type": "both", "territory": "pune", "limit": 1, "skip": 1})
    assert out["data"]["total"] == 2 and [r["dealer_code"] for r in out["data"]["rows"]] == ["C5"]


def test_summary_ranks_the_top_children_and_adds_the_total():
    d = run("get_my_network_summary")["data"]
    assert d["network_entities"] == 11 and d["top_sales_total"] == 400000.0
    top = d["top_sub_dealers"]
    assert [(t["rank"], t["share_of_top_pct"]) for t in top] == [(1, 75.0), (2, 25.0)]
    assert CALLS[0].url.path.endswith("/dealers/PRT00001/network-summary")


def test_requests_get_age_flags_and_filters_in_the_tool():
    out = run("list_my_sub_dealer_requests")
    rows = {r["business_name"]: r for r in out["data"]}
    assert rows["Asha Agro"]["is_pending"] is True and rows["Asha Agro"]["days_since_requested"] == 12
    assert rows["Ravi Seeds"]["is_pending"] is False and out["data"][0]["requester_name"] == "Asha"
    text = json.dumps(out["data"])
    for gone in ("9811100000", "a@x.com", "contact_mobile", "contact_email", "request_id"):
        assert gone not in text
    pt = out["note"]["page_totals"]
    assert pt["pending"] == 2 and pt["oldest_pending_days"] == 12 and pt["by_status"] == {"Pending": 2, "Approved": 1}
    out = run("list_my_sub_dealer_requests", {"older_than_days": 10})
    assert [r["business_name"] for r in out["data"]] == ["Asha Agro", "Ravi Seeds"]
    assert [r["business_name"] for r in run("list_my_sub_dealer_requests", {"pending_only": True, "search": "meena"})["data"]] == ["Meena Traders"]
    assert run("list_my_sub_dealer_requests", {"status": "approved"})["data"][0]["business_name"] == "Ravi Seeds"


def test_totals_work_out_the_whole_network():
    out = run("get_my_network_totals")
    d = out["data"]["network"]
    assert d["children"] == 6 and d["by_status"] == {"Active": 2, "Pending": 2, "Inactive": 1, "Rejected": 1}
    assert d["by_network_type"] == {"Sub-Dealer": 4, "Retailer": 2}
    assert d["by_tier_and_status"]["Retailer"] == {"Inactive": 1, "Active": 1}
    assert d["territory"]["with_territory"] == 5 and d["territory"]["without_territory"] == 1
    assert d["territory"]["by_territory"] == {"Nashik": 3, "Pune": 2}
    assert d["onboarding"]["new_last_30_days"] == 3 and d["onboarding"]["new_last_90_days"] == 4        # created 10, 20, 25 / + 60
    assert d["pending"]["count"] == 2 and d["pending"]["over_30_days"] == 1 and d["pending"]["longest_days"] == 45
    assert d["pending"]["oldest"][0] == {"name": "Child 2", "network_type": "Sub-Dealer", "days_pending": 45}
    req = out["data"]["requests"]
    assert req["requests"] == 3 and req["pending"] == 2 and req["oldest_pending"][0]["days_waiting"] == 12
    assert out["note"]["scan"]["complete"] is True
    assert "98765" not in json.dumps(out["data"]) and "@x.com" not in json.dumps(out["data"])


def test_a_failed_request_list_does_not_sink_the_totals():
    def half(request):
        if request.url.path.endswith("/sub-dealer-requests"):
            return httpx.Response(500, json={"detail": "boom"})
        return backend(request)
    out = json.loads(invoke("get_my_network_totals", {}, half, CTX).content)
    assert out["ok"] is True and out["data"]["network"]["children"] == 6
    assert "unavailable" in out["data"]["requests"]


def test_a_failed_read_is_handed_back():
    out = json.loads(invoke("list_my_sub_dealers", {"territory": "x"}, lambda r: httpx.Response(403, json={"detail": "no"}), CTX).content)
    assert out["ok"] is False
