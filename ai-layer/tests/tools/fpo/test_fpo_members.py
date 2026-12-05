"""FPO member tools: slim rows, privacy, totals over every page, group totals, odd shapes. Expected values come from the fixture in plain code."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.fixtures.fpo.members import DETAIL, FARMERS, GROUPS, REQUESTS, SECRETS, TODAY
from tests.helpers import invoke
from tools._base import UserContext
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u9", org_id="FPO00001", org_type="FPO", allowed_modules=set())


def paged(rows, params, key, extra=None):
    page, size = int(params.get("page", 1)), int(params.get("pageSize", 20))
    total = len(rows)
    body = {key: rows[(page - 1) * size:page * size],
            "pagination": {"page": page, "pageSize": size, "totalCount": total, "totalPages": -(-total // size)}}
    return {**body, **(extra or {})}


def make_backend(farmers=None, fail=None):
    seen = []
    farmers = FARMERS if farmers is None else farmers

    def backend(request):
        path, params = request.url.path, dict(request.url.params)
        seen.append((path, params))
        if fail and path.endswith(fail):
            return httpx.Response(500, json={})
        if path.endswith("/farmer-management/summary"):
            ingroups = sum(1 for f in farmers if f["groupId"])
            recent = [{"userId": "f-uuid-001", "name": "Farmer 001", "displayUserId": "FRM0001", "onboardedOn": "2026-12-04T01:00:00+00:00"}]
            return httpx.Response(200, json={"data": {"totalFarmers": len(farmers), "totalFarmerGroups": 4, "totalFarmersInGroups": ingroups,
                                                      "groupsCreatedThisMonth": 1, "recentOnboards": recent}})
        if path.endswith("/farmers/join-requests"):
            return httpx.Response(200, json={"data": paged(REQUESTS, params, "requests")})
        if path.endswith("/fpo/farmers"):
            rows = farmers
            if params.get("filter") == "not_in_group":
                rows = [f for f in rows if not f["groupId"]]
            if params.get("search"):
                rows = [f for f in rows if params["search"].lower() in f["name"].lower()]
            return httpx.Response(200, json={"data": paged(rows, params, "farmers")})
        if "/fpo/farmers/" in path:
            return httpx.Response(200, json={"data": DETAIL})
        if path.endswith("/farmer-groups"):
            extra = {"totalGroups": 4, "totalFarmersInGroups": 150, "groupsCreatedThisMonth": 1}
            return httpx.Response(200, json={"data": paged(GROUPS, params, "groups", extra)})
        if path.endswith("/members"):
            g = next((g for g in GROUPS if g["displayGroupId"] == path.split("/")[-2]), None)
            if g is None:
                return httpx.Response(404, json={})
            rows = [{**f, "addedToGroupAt": "2026-11-01T00:00:00+00:00"} for f in farmers if f["groupId"] == g["groupId"]]
            return httpx.Response(200, json={"data": paged(rows, params, "members")})
        if "/farmer-groups/" in path:
            gid = path.split("/")[-1]
            g = next((g for g in GROUPS if g["displayGroupId"] == gid), None)
            if g is None:
                return httpx.Response(404, json={})
            return httpx.Response(200, json={"data": {"groupId": g["groupId"], "displayGroupId": gid, "name": g["name"], "status": "ACTIVE",
                                                      "leader": g["leader"], "totalMembers": g["memberCount"], "createdAt": g["createdAt"]}})
        return httpx.Response(404, json={})

    backend.seen = seen
    return backend


def run(tool, args=None, backend=None):
    backend = backend or make_backend()
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        text = invoke(tool, args or {}, backend, CTX).content
    return json.loads(text), text, backend


def no_secrets(text):
    for s in SECRETS:
        assert s not in text, s


def day(f):
    return date.fromisoformat(f["onboardedOn"][:10])


def test_totals_match_plain_code_over_all_pages():
    out, text, backend = run("get_my_fpo_member_totals")
    d = out["data"]
    n = len(FARMERS)
    assert d["members"]["count"] == n == 230 and out["note"]["scan"]["complete"] is True
    assert d["members"]["inactive"] == sum(f["status"] == "inactive" for f in FARMERS)
    assert d["members"]["in_a_group"] == sum(bool(f["groupId"]) for f in FARMERS)
    assert d["members"]["not_in_a_group"] == sum(not f["groupId"] for f in FARMERS)
    assert d["land"]["total_acres"] == round(sum(f["landAreaAcres"] or 0 for f in FARMERS), 2)
    assert d["land"]["farmers_without_land"] == sum(not f["landAreaAcres"] for f in FARMERS)
    khed = [f for f in FARMERS if f["village"] == "Khed"]
    assert d["villages"]["by_village"]["Khed"] == {"farmers": len(khed), "acres": round(sum(f["landAreaAcres"] or 0 for f in khed), 2)}
    assert d["villages"]["farmers_without_village"] == sum(f["village"] is None for f in FARMERS)
    assert d["states"]["by_state"] == {"Maharashtra": n}
    assert d["onboarding"]["new_this_month"] == sum(day(f).month == 12 and day(f).year == 2026 for f in FARMERS)
    assert d["onboarding"]["new_last_30_days"] == sum((TODAY - day(f)).days <= 30 for f in FARMERS)
    assert d["land"]["largest_holders"][0]["acres"] == max(f["landAreaAcres"] or 0 for f in FARMERS)
    assert sum(d["land"]["farmers_by_land_size"].values()) == sum(bool(f["landAreaAcres"]) for f in FARMERS)
    assert d["groups"]["count"] == 4 and d["groups"]["largest_groups"][0]["members"] == max(g["memberCount"] for g in GROUPS)
    assert d["join_requests"]["pending"] == 12 and d["join_requests"]["oldest_waiting_days"] == 22
    assert d["join_requests"]["waiting_over_7_days"] == sum(i * 2 > 7 for i in range(12))
    no_secrets(text)


def test_totals_say_when_the_cap_is_hit():
    many = [dict(FARMERS[i % 230], farmerId=f"x{i}") for i in range(2100)]
    out, _, _ = run("get_my_fpo_member_totals", backend=make_backend(many))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["farmers_read"] == 2000 and scan["farmers_matching"] == 2100 and "partial" in scan["warning"]


def test_totals_with_crops_reads_the_farmers():
    out, text, backend = run("get_my_fpo_member_totals", {"with_crops": True})
    c = out["data"]["crops"]
    assert c["farmers_read"] == 150 and c["farmers_total"] == 230 and c["complete"] is False and "partial" in c["warning"]
    assert c["by_crop"]["Onion"] == {"farmers": 150, "acres": 450.0}
    no_secrets(text)


def test_list_default_page_is_25_and_rows_are_slim():
    out, text, backend = run("list_my_fpo_farmers")
    assert backend.seen[-1][1]["pageSize"] == "25"
    rows = out["data"]["farmers"]
    assert len(rows) == 25 and out["data"]["total"] == 230 and out["note"]["rows_total"] == 230
    first = FARMERS[0]
    assert rows[0]["name"] == first["name"] and rows[0]["display_id"] == first["displayId"] and rows[0]["village"] == first["village"]
    assert rows[0]["state"] == "Maharashtra" and rows[0]["land_area_acres"] == first["landAreaAcres"]
    for r in rows:
        f = next(x for x in FARMERS if x["farmerId"] == r["farmer_id"])
        assert r["in_group"] == bool(f["groupId"]) and (r["group_name"] is not None) == bool(f["groupId"])
        assert r["days_since_onboarded"] == (TODAY - day(f)).days and r["is_new"] == ((TODAY - day(f)).days <= 30)
    no_secrets(text)
    for k in ("mobile", "phone", "email", "fpoCode", "onboardedAt", "group_id"):
        assert k not in rows[0]


def test_list_by_village_reads_everything_and_filters():
    out, text, _ = run("list_my_fpo_farmers", {"village": "khed", "pageSize": 10, "page": 2})
    khed = [f for f in FARMERS if f["village"] == "Khed"]
    assert out["data"]["total"] == len(khed) and len(out["data"]["farmers"]) == 10
    assert out["data"]["farmers"][0]["name"] == khed[10]["name"]
    no_secrets(text)


def test_not_in_group_and_search_pass_through():
    out, _, backend = run("list_my_fpo_farmers", {"filter": "not_in_group", "search": "Farmer 00"})
    want = [f for f in FARMERS if not f["groupId"] and "farmer 00" in f["name"].lower()]
    assert out["data"]["total"] == len(want) and all(not r["in_group"] for r in out["data"]["farmers"])


def test_summary_adds_not_in_group_and_pending():
    out, text, _ = run("get_my_fpo_farmer_summary")
    d = out["data"]
    assert d["total_farmers"] == 230 and d["farmers_not_in_group"] == sum(not f["groupId"] for f in FARMERS)
    assert d["pending_join_requests"] == 12
    assert d["recent_onboards"][0] == {"name": "Farmer 001", "display_id": "FRM0001", "onboarded_on": "2026-12-04"}
    assert d["pct_in_groups"] == round(sum(bool(f["groupId"]) for f in FARMERS) * 100 / 230, 1)
    no_secrets(text)


def test_join_requests_days_waiting():
    out, text, _ = run("list_my_fpo_join_requests")
    rows = out["data"]["requests"]
    assert len(rows) == 12 and rows[3]["days_waiting"] == 6 and rows[3]["waiting_over_7_days"] is False
    assert rows[5]["waiting_over_7_days"] is True and rows[0]["source"] == "invite" and rows[1]["source"] == "self_signup"
    no_secrets(text)


def test_groups_list_and_detail():
    out, text, _ = run("list_my_fpo_farmer_groups")
    rows = out["data"]["groups"]
    assert [r["group_code"] for r in rows] == ["FG-001", "FG-002", "FG-003", "FG-004"] and rows[0]["leader"] == GROUPS[0]["leader"]["name"]
    assert rows[1]["member_count"] == GROUPS[1]["memberCount"] and rows[1]["days_since_created"] == 40
    assert rows[1]["avg_acres_per_member"] == round(GROUPS[1]["totalLandAreaAcres"] / GROUPS[1]["memberCount"], 2)
    assert out["data"]["page_members"] == sum(g["memberCount"] for g in GROUPS) and "group_id" not in rows[0]
    no_secrets(text)
    one, text, _ = run("get_my_fpo_farmer_group", {"group_id": "FG-003"})
    assert one["data"]["name"] == "Group 3" and one["data"]["member_count"] == GROUPS[2]["memberCount"]
    assert one["data"]["days_since_created"] == 200
    no_secrets(text)


def test_group_members_with_group_totals():
    out, text, _ = run("list_my_fpo_farmer_group_members", {"group_id": "FG-002", "pageSize": 5})
    members = [f for f in FARMERS if f["groupId"] == GROUPS[1]["groupId"]]
    d = out["data"]
    assert d["total"] == len(members) and len(d["members"]) == 5 and d["group"]["group_code"] == "FG-002"
    assert d["group_totals"]["members"] == len(members)
    assert d["group_totals"]["total_land_acres"] == round(sum(f["landAreaAcres"] or 0 for f in members), 2)
    assert d["members"][0]["added_to_group_on"] == "2026-11-01"
    no_secrets(text)
    bad, _, _ = run("list_my_fpo_farmer_group_members", {"group_id": "FG-999"})
    assert bad["ok"] is False


def test_farmer_detail_keeps_land_and_crops_not_identity():
    out, text, _ = run("get_my_fpo_farmer", {"farmer_id": "f-uuid-001"})
    d = out["data"]
    assert d["name"] == "Farmer 001" and d["age_years"] == 35 and d["kyc_status"] == "VERIFIED" and d["preferred_dealer"] == "Green Agro"
    assert d["land_summary"]["total_acres"] == round(4 + 2 * 2.47105, 2)
    assert d["crop_summary"]["acres_by_crop"] == {"Onion": 3.0, "Paddy": 1.0}
    assert d["bank_detail_status"]["on_file"] is True and d["bank_detail_status"]["account_verified"] is True
    assert d["kyc_progress"]["current_stage"] == "verified" and d["kyc_progress"]["documents_verified"] == 3
    assert d["address"] == {"village": "Khed", "city": "Nashik", "state": "Maharashtra", "pincode": "422001"}
    no_secrets(text)


def test_odd_shapes_do_not_raise_or_leak():
    tools = [("get_my_fpo_farmer_summary", {}), ("list_my_fpo_farmers", {}), ("list_my_fpo_farmers", {"village": "x"}),
             ("get_my_fpo_farmer", {"farmer_id": "f1"}), ("list_my_fpo_join_requests", {}), ("list_my_fpo_farmer_groups", {}),
             ("get_my_fpo_farmer_group", {"group_id": "FG-001"}), ("list_my_fpo_farmer_group_members", {"group_id": "FG-001"}),
             ("get_my_fpo_member_totals", {"with_crops": True})]
    odd_bodies = ([], None, "text", [dict(FARMERS[0], email="leak@example.com"), dict(FARMERS[1])], {"unexpected": 1},
                  {"farmers": "bad", "groups": 3, "requests": [1, None], "members": {"a": 1}, "pagination": []})
    for tool, args in tools:
        for odd in odd_bodies:
            def backend(request, odd=odd):
                return httpx.Response(200, json={"data": odd})
            _, text, _ = run(tool, args, backend)
            assert "leak@example.com" not in text and FARMERS[0]["mobile"] not in text and FARMERS[1]["phone"] not in text, tool


def test_backend_error_is_reported_not_raised():
    out, _, _ = run("get_my_fpo_member_totals", backend=make_backend(fail="/fpo/farmers"))
    assert out["ok"] is False
