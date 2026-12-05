"""The Super Admin promocode tools: what each keeps, drops and adds.

Expected values are worked out from the fixture rows in plain code, not copied from the tool's output.
"""
import json

import httpx
import pytest

from tests import super_admin_promotions_fixture as F
from tests.test_core import BASE_PATH, invoke
from tools._base import UserContext

SA = UserContext(token="t", user_id="u1", org_id="PLT1", org_type="PLATFORM", role="Super Admin", allowed_modules=set())
LEAKS = ("eligible_user_ids", "created_by", "updated_by", "11111111-aaaa", "usage_id", "9876543210", "ops@example.com", '"user_id"', "u-1", "u-2")


def run(tool, args=None, handler=F.backend):
    return json.loads(invoke(tool, args or {}, handler, SA).content)


def recorded(tool, args=None, handler=F.backend):
    seen = []

    def wrapper(request):
        seen.append(request)
        return handler(request)

    return run(tool, args, wrapper), seen


def effective(p):
    if p["status"] == "expired" or p["valid_to"][:10] < F.TODAY.isoformat():
        return "expired"
    if p["status"] == "active" and p["valid_from"][:10] > F.TODAY.isoformat():
        return "scheduled"
    if p["status"] == "active" and p["total_usage_limit"] and p["current_usage"] >= p["total_usage_limit"]:
        return "exhausted"
    return p["status"]


def test_list_adds_real_status_and_figures_and_drops_ids():
    out, seen = recorded("admin_list_promocodes")
    assert dict(seen[0].url.params)["limit"] == "25"
    rows = {r["code"]: r for r in out["data"]}
    assert {c: r["effective_status"] for c, r in rows.items()} == {p["code"]: effective(p) for p in F.PROMOS}
    assert rows["OLDONE"]["effective_status"] == "expired" and rows["OLDONE"]["lapsed_but_active"] is True and rows["OLDONE"]["is_live"] is False
    assert rows["FLAT100"]["effective_status"] == "exhausted" and rows["FLAT100"]["is_exhausted"] is True and rows["FLAT100"]["usage_pct"] == 100.0
    assert rows["KHARIF10"]["is_live"] and rows["KHARIF10"]["usage_pct"] == 40.0 and rows["KHARIF10"]["uses_left"] == 60
    assert rows["KHARIF10"]["discount_label"] == "10% off, up to 200" and rows["FLAT100"]["discount_label"] == "100 off"
    assert rows["KHARIF10"]["days_left"] == 10 and rows["SOON"]["effective_status"] == "scheduled" and rows["SOON"]["days_to_start"] == 4
    assert rows["VIP"]["eligible_user_count"] == 3 and rows["VIP"]["visibility"] == "private"
    text = json.dumps(out)
    for gone in LEAKS:
        assert gone not in text, gone
    pt = out["note"]["page_totals"]
    assert pt["promocodes"] == 8 and pt["live_now"] == 2 and pt["lapsed_but_active"] == 1 and pt["redemptions"] == sum(p["current_usage"] for p in F.PROMOS)


def test_description_contacts_are_masked():
    rows = {r["code"]: r for r in run("admin_list_promocodes")["data"]}
    assert "9876543210" not in str(rows["FLAT100"]["description"]) and "ops@example.com" not in str(rows["VIP"]["description"])
    assert rows["FLAT100"]["description"].startswith("Flat 100 call")


def test_list_filters_are_sent():
    out, seen = recorded("admin_list_promocodes", {"status": "draft", "limit": 5})
    q = dict(seen[0].url.params)
    assert q["status"] == "draft" and q["limit"] == "5" and [r["code"] for r in out["data"]] == ["DRAFT1"]


def test_stats_shares_and_the_warning_about_stored_status():
    out, seen = recorded("admin_get_promocode_stats")
    assert seen[0].url.path == BASE_PATH + "/promotions/stats"
    d = out["data"]
    assert d["total"] == 8 and d["active_pct"] == round(5 * 100 / 8, 1) and d["draft_pct"] == 12.5 and "deleted" in d["scope"]


def test_totals_work_the_real_counts_over_every_code():
    d = run("admin_get_promocode_totals")["data"]
    eff = {}
    for p in F.PROMOS:
        eff[effective(p)] = eff.get(effective(p), 0) + 1
    assert d["promocodes"] == 8 and d["by_effective_status"] == eff
    assert d["live_now"] == 2 and d["by_stored_status"]["active"] == 5
    assert d["lapsed_but_active"] == {"count": 1, "codes": ["OLDONE"]}
    assert d["expiring_within_7_days"] == {"count": 0, "codes": []}
    assert d["exhausted"] == 1 and d["near_usage_limit"]["codes"] == [{"code": "VIP", "usage_pct": 80.0}]
    assert d["redemptions_total"] == sum(p["current_usage"] for p in F.PROMOS) == 75
    assert d["most_used"][0] == {"code": "KHARIF10", "redemptions": 40}
    assert d["live_never_used"] == {"count": 0, "codes": []}
    assert d["private_codes"] == 1 and d["by_discount_type"] == {"percentage": 5, "flat_amount": 3}
    assert d["avg_percentage_discount"] == round((10 + 5 + 20 + 15 + 8) / 5, 1)
    for gone in LEAKS:
        assert gone not in json.dumps(d), gone


def test_totals_read_every_page_and_say_when_partial():
    many = [dict(F.PROMOS[0], promocode_id=i, code=f"C{i}") for i in range(230)]
    out = run("admin_get_promocode_totals", {}, F.make_backend(promo_rows=many))
    assert out["data"]["promocodes"] == 230 and out["note"]["scan"]["complete"] is True and out["data"]["redemptions_total"] == 230 * 40


def test_one_promocode_and_path():
    out, seen = recorded("admin_get_promocode", {"promocode_id": "5"})
    assert seen[0].url.path == BASE_PATH + "/promotions/5"
    d = out["data"]
    assert d["code"] == "VIP" and d["eligible_user_count"] == 3 and d["usage_pct"] == 80.0
    for gone in LEAKS:
        assert gone not in json.dumps(out), gone


def test_usage_rows_have_names_not_ids_and_page_totals():
    out, seen = recorded("admin_get_promocode_usage", {"promocode_id": "1"})
    assert seen[0].url.path == BASE_PATH + "/promotions/1/usage" and dict(seen[0].url.params)["limit"] == "25"
    first = out["data"][0]
    assert first["user_name"] == "Asha Rao" and first["days_ago"] == 1 and first["discount_amount_applied"] == "27.00"
    for gone in ("usage_id", '"user_id"', "u-1"):
        assert gone not in json.dumps(out), gone
    pt = out["note"]["page_totals"]
    assert pt["redemptions"] == 5 and pt["discount_applied"] == 183.0 and pt["people"] == 3


def test_usage_totals_over_every_redemption():
    d = run("admin_get_promocode_usage_totals", {"promocode_id": "1"})["data"]
    amounts = [float(a) for _, _, _, a, _ in F.USAGE_SPEC]
    assert d["redemptions"] == 5 and d["discount_applied_total"] == round(sum(amounts), 2) == 183.0
    assert d["discount_applied_avg"] == round(sum(amounts) / 5, 2) and d["biggest_discount"] == 100.0
    assert d["people"] == 3 and d["orders"] == 4 and d["last_7_days"] == 2 and d["last_30_days"] == 3
    assert d["top_people"] == {"Asha Rao": 2, "Ravi Kumar": 2, "Meena Devi": 1}
    assert d["first_used_on"] == F.stamp(-41)[:10] and d["last_used_on"] == F.stamp(-1)[:10]
    for gone in ("u-1", '"user_id"', "usage_id"):
        assert gone not in json.dumps(d), gone


def test_usage_totals_read_every_page():
    many = [dict(F.USAGE[0], usage_id=i) for i in range(230)]
    out = run("admin_get_promocode_usage_totals", {"promocode_id": "1"}, F.make_backend(usage_rows=many))
    assert out["data"]["redemptions"] == 230 and out["note"]["scan"]["complete"] is True


TOOLS = ["admin_list_promocodes", "admin_get_promocode_stats", "admin_get_promocode_totals", "admin_get_promocode", "admin_get_promocode_usage",
         "admin_get_promocode_usage_totals"]


@pytest.mark.parametrize("body", [None, [], "x", {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"total": "n"}},
                                  {"data": [{"valid_to": 5, "eligible_user_ids": 3, "current_usage": "x"}]}])
@pytest.mark.parametrize("tool", TOOLS)
def test_odd_replies_never_raise(tool, body):
    handler = lambda request: httpx.Response(200, json=body)
    result = invoke(tool, {"promocode_id": "1"}, handler, SA)
    assert json.loads(result.content)["ok"] in (True, False)
