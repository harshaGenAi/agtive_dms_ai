"""Sub-dealer network (SDL004): retailers with onboarding figures, the summary and the totals."""
import json
from datetime import timedelta

import httpx

from app.session.context import UserContext
from tests.helpers import invoke
from tools.partner.orders.metrics import _today

TODAY = _today()
CTX = UserContext(token="t", user_id="u1", org_id="SDL00001", org_type="SUB_DEALER", role="Sub-Dealer",
                  allowed_modules={"SDL004"})


def ago(days):
    return f"{(TODAY - timedelta(days=days)).isoformat()} 09:00:00"


def retailer(i, status="Active", territory="Nashik", created=100, submitted=None, contact="Person"):
    return {"dealer_id": f"D{i}", "dealer_code": f"R{i}", "name": f"Retailer {i}", "network_type": "Retailer",
            "primary_contact_name": contact if contact != "Person" else f"Person {i}", "primary_contact_mobile": f"98765{i:05d}",
            "primary_contact_email": f"r{i}@x.com", "territory": territory, "status": status, "request_id": f"rq{i}",
            "submitted_at": ago(submitted) if submitted is not None else None, "created_at": ago(created)}


RETAILERS = [
    retailer(1, "Active", created=400),
    retailer(2, "Pending", created=60, submitted=45),
    retailer(3, "Pending", created=10, submitted=5, territory=None),
    retailer(4, "Inactive", "Pune", created=20),
    retailer(5, "Rejected", "Pune", created=200),
    retailer(6, "Active", "Nashik", created=25, contact={"name": "Obj Person", "email": "o@x.com", "mobile": "9000000001"}),
]
CALLS = []


def backend(request):
    CALLS.append(request)
    q, path = dict(request.url.params), request.url.path
    if path.endswith("/sub-dealer-summary"):
        assert q["parent_dealer_id"] == "SDL00001" and q["network_type"] == "Retailer"        # from the login, fixed tier
        rows = list(RETAILERS)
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
        return httpx.Response(200, json={"data": {"sub_dealers": 0, "retailers": 6, "top_sub_dealers": [
            {"dealer_id": "D1", "name": "Retailer 1", "sales_volume": 300000.0, "growth_pct": 12.5},
            {"dealer_id": "D2", "name": "Retailer 2", "sales_volume": 100000.0, "growth_pct": 0.0}]}})
    return httpx.Response(404)


def run(tool, args=None, handler=backend):
    CALLS.clear()
    return json.loads(invoke(tool, args or {}, handler, CTX).content)


def test_retailers_carry_onboarding_figures_and_no_contact_details():
    out = run("list_my_retailers")
    rows = {r["dealer_code"]: r for r in out["data"]["rows"]}
    assert set(rows) == {f"R{i}" for i in range(1, 7)} and CALLS[0].url.params["limit"] == "25"
    assert rows["R1"]["days_since_onboarded"] == 400 and rows["R1"]["days_pending"] is None
    assert rows["R2"]["days_pending"] == 45 and rows["R3"]["days_pending"] == 5
    assert rows["R3"]["has_territory"] is False and rows["R1"]["has_territory"] is True
    text = json.dumps(out)
    for gone in ("98765", "@x.com", "request_id", "rq2", "primary_contact_mobile", "primary_contact_email", "9000000001", "o@x.com"):
        assert gone not in text
    assert rows["R6"]["primary_contact_name"] == "Obj Person"
    assert out["data"]["counts"] == {"total": 6, "pending": 2, "active": 2, "inactive": 1, "rejected": 1}
    pt = out["note"]["page_totals"]
    assert pt["pending"] == 2 and pt["longest_pending_days"] == 45 and pt["without_territory"] == 1


def test_status_filter_goes_to_the_backend_and_the_tier_is_always_retailer():
    out = run("list_my_retailers", {"status": "pending"})
    assert CALLS[0].url.params["status"] == "pending" and CALLS[0].url.params["network_type"] == "Retailer"
    assert [r["dealer_code"] for r in out["data"]["rows"]] == ["R2", "R3"]
    assert [r["dealer_code"] for r in run("list_my_retailers", {"status": "live"})["data"]["rows"]] == ["R1", "R4", "R6"]


def test_territory_and_pending_over_days_read_every_retailer_and_filter_here():
    out = run("list_my_retailers", {"territory": "nash"})
    assert [r["dealer_code"] for r in out["data"]["rows"]] == ["R1", "R2", "R6"] and out["data"]["total"] == 3
    assert out["note"]["scan"]["complete"] is True and out["note"]["scan"]["retailers_matching"] == 6
    out = run("list_my_retailers", {"pending_over_days": 30})
    assert [r["dealer_code"] for r in out["data"]["rows"]] == ["R2"] and out["data"]["rows"][0]["days_pending"] == 45
    out = run("list_my_retailers", {"territory": "pune", "limit": 1, "skip": 1})
    assert out["data"]["total"] == 2 and [r["dealer_code"] for r in out["data"]["rows"]] == ["R5"]


def test_summary_renames_the_top_list_ranks_it_and_drops_the_always_zero_sub_dealers():
    d = run("get_sub_dealer_network_summary")["data"]
    assert d["retailers"] == 6 and d["top_sales_total"] == 400000.0 and "sub_dealers" not in d and "top_sub_dealers" not in d
    assert [(t["rank"], t["share_of_top_pct"]) for t in d["top_retailers"]] == [(1, 75.0), (2, 25.0)]
    assert CALLS[0].url.path.endswith("/dealers/SDL00001/network-summary")


def test_totals_work_out_the_whole_network():
    out = run("get_sub_dealer_network_totals")
    d = out["data"]["network"]
    assert d["children"] == 6 and d["by_status"] == {"Active": 2, "Pending": 2, "Inactive": 1, "Rejected": 1}
    assert d["territory"]["with_territory"] == 5 and d["territory"]["without_territory"] == 1
    assert d["territory"]["by_territory"] == {"Nashik": 3, "Pune": 2}
    assert d["onboarding"]["new_last_30_days"] == 3 and d["onboarding"]["new_last_90_days"] == 4
    assert d["pending"]["count"] == 2 and d["pending"]["over_30_days"] == 1 and d["pending"]["longest_days"] == 45
    assert d["pending"]["oldest"][0] == {"name": "Retailer 2", "network_type": "Retailer", "days_pending": 45}
    assert out["data"]["counts_from_backend"]["total"] == 6 and out["note"]["scan"]["complete"] is True
    assert "98765" not in json.dumps(out) and "@x.com" not in json.dumps(out)


def test_totals_read_every_page():
    many = [retailer(i, "Active" if i % 2 else "Pending", created=i, submitted=i) for i in range(1, 251)]

    def handler(request):
        q = dict(request.url.params)
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
        counts = {"total": len(many), "pending": 125, "active": 125, "inactive": 0, "rejected": 0}
        return httpx.Response(200, json={"data": {"rows": many[skip:skip + limit], "total": len(many), "counts": counts}})

    out = run("get_sub_dealer_network_totals", handler=handler)
    assert out["data"]["network"]["children"] == 250 and out["note"]["scan"]["complete"] is True
    assert out["data"]["network"]["by_status"] == {"Active": 125, "Pending": 125}


def test_a_failed_read_is_handed_back_and_odd_replies_do_not_raise():
    bad = lambda r: httpx.Response(403, json={"detail": "no"})
    for tool, args in (("list_my_retailers", {"territory": "x"}), ("get_sub_dealer_network_totals", {}),
                       ("get_sub_dealer_network_summary", {}), ("list_my_retailers", {})):
        assert run(tool, args, bad)["ok"] is False
    for body in ([], None, "x", {"data": None}, {"data": []}, {"data": {"rows": "x"}}, {"data": {"top_sub_dealers": "x"}}):
        for tool, args in (("list_my_retailers", {}), ("list_my_retailers", {"territory": "x"}),
                           ("get_sub_dealer_network_totals", {}), ("get_sub_dealer_network_summary", {})):
            assert isinstance(run(tool, args, lambda r, b=body: httpx.Response(200, json=b)), dict)


def test_roles_module_and_count():
    from tools import REGISTRY
    mine = [t for t in REGISTRY if t.metadata.get("module") == "SDL004"]
    assert sorted(t.name for t in mine) == ["get_sub_dealer_network_summary", "get_sub_dealer_network_totals", "list_my_retailers"]
    assert all(set(t.metadata["roles"]) == {"sub-dealer admin", "sub-dealer"} for t in mine)
