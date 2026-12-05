"""Super Admin live-activity tools, checked against plain code over the made-up data in super_admin_user_activity_fixture.py."""
import json
import re
from unittest import mock

import httpx
import pytest

from tests import super_admin_user_activity_fixture as fx
from tests.test_core import invoke
from tools._base import UserContext
from tools.super_admin import super_admin_user_activity_metrics as ua

SA = UserContext(token="t", user_id="u1", org_id=None, org_type="PLATFORM", allowed_modules=set())
TOOLS = ("admin_get_active_users_summary", "admin_get_active_users_trend", "admin_list_live_user_activity",
         "admin_get_active_users_by_geography", "admin_get_live_activity_totals")
PRIVATE = (fx.PHONE_IN_NAME, "sess-", "10.1.", "ip_address", "session_id", "user_id", "login_location", "Region, India", "Home State",
           "registered_")


def run(tool, args=None, backend=None):
    backend = backend or fx.Backend()
    with mock.patch.object(ua, "_now", return_value=fx.NOW):
        text = invoke(tool, args or {}, backend, SA).content
    out = json.loads(text)
    out["_text"], out["_calls"] = text, backend.calls
    return out


def clean(out):
    for s in PRIVATE:
        assert s not in out["_text"], s
    assert not re.search(r"user-\d", out["_text"])


def test_summary_names_the_groups_and_says_who_is_not_counted():
    out = run("admin_get_active_users_summary", {"window_minutes": 15})
    d = out["data"]
    clean(out)
    assert d["total_active"] == 11 and d["largest_group"] == {"name": "Dealers", "count": 5} and d["groups_with_nobody_active"] == ["Sub dealers"]
    assert "by_type" not in d and "label" not in d["tiles"]["dealers"] and d["tiles"]["retailers"]["change_pct"] == -50.0
    assert "super admins are not in any tile" in d["meaning"] and out["_calls"][-1][1] == {"window_minutes": "15"}


def test_trend_summary_covers_every_snapshot_and_the_points_are_thinned():
    out = run("admin_get_active_users_trend", {"range": "6h"})
    d, pts = out["data"], fx.TREND["points"]
    assert d["points_total"] == 60 and d["points_shown"] == 48 and len(d["points"]) == 48
    assert d["points"][0] == pts[0] and d["points"][-1] == pts[-1]
    s = d["summary"]
    totals = [p["total_active"] for p in pts]
    assert s["snapshots"] == 60 and s["peak"]["total_active"] == max(totals) == 36 and s["peak"]["captured_at"] == pts[41]["captured_at"]
    assert s["lowest"]["total_active"] == min(totals) and s["average_active"] == round(sum(totals) / 60, 1)
    assert s["latest"]["total_active"] == totals[-1] and s["change_first_to_latest"] == totals[-1] - totals[0]
    assert s["by_type"]["retailers"] == {"average": 2.0, "peak": 2} and s["typical_gap_minutes"] == 5.0 and s["largest_gap_minutes"] == 35.0
    few = json.loads(invoke("admin_get_active_users_trend", {}, lambda r: httpx.Response(200, json={"data": {"range": "1h", "points": []}}), SA).content)
    assert few["data"]["summary"]["note"] == "no snapshots were saved in this range" and few["data"]["points_shown"] == 0


def test_geography_ranks_caps_and_adds_the_unplaced_people():
    out = run("admin_get_active_users_by_geography", {"limit": 10})
    d, groups = out["data"], fx.GEO["data"]
    assert d["groups_total"] == 30 and d["groups_shown"] == 10 and d["data"][0]["rank"] == 1 and d["data"][9]["rank"] == 10
    assert d["users_in_groups_not_shown"] == sum(g["active_users"] for g in groups[10:])
    assert d["total"] == fx.GEO["total"] and d["withoutLocation"] == 15 and d["total_active"] == fx.GEO["total"] + 15
    assert d["without_location_pct"] == round(15 * 100 / (fx.GEO["total"] + 15), 1) and d["top_group"]["group"] == "State 00"
    assert len(run("admin_get_active_users_by_geography")["data"]["data"]) == 25


def test_live_page_has_no_ids_ip_or_phone_and_flags_online():
    out = run("admin_list_live_user_activity")
    clean(out)
    rows = out["data"]["data"]
    assert out["_calls"][-1][1]["limit"] == "25" and len(rows) == 25 and out["data"]["total"] == 130
    assert set(rows[0]) == {"user_name", "user_type", "type_label", "city", "state", "status", "is_online", "last_active_at",
                            "minutes_since_active", "device"}
    assert [r["is_online"] for r in rows[:5]] == [True, True, True, False, False] and rows[0]["minutes_since_active"] == 0.5
    assert rows[1]["minutes_since_active"] == 1.5 and rows[3]["minutes_since_active"] == 3.5
    pt = out["note"]["page_totals"]
    assert pt["sessions"] == 25 and pt["online_now"] == 3 and "only the sessions on this page" in pt["scope"]
    assert sum(pt["by_type"].values()) == 25 and "twice" in out["note"]["meaning"]
    named = run("admin_list_live_user_activity", {"search": "Person 3", "user_type": "end_users"})
    assert named["data"]["data"] and all(r["type_label"] == "End users" for r in named["data"]["data"])
    assert any(r["user_name"] == "Person ***" for r in named["data"]["data"])


def test_live_totals_read_every_page_count_people_once_and_return_no_ids():
    out = run("admin_get_live_activity_totals")
    clean(out)
    d, rows = out["data"], fx.SESSIONS
    assert out["note"]["scan"] == {"sessions_read": 130, "sessions_matching": 130, "complete": True}
    assert len([c for c in out["_calls"] if c[0].endswith("/live")]) == 2
    people = {r["user_id"] for r in rows}
    assert d["sessions"] == 130 and d["distinct_people"] == len(people) == 110 and d["people_with_more_than_one_session"] == 20
    assert d["people_online_now"] == 3 and d["last_seen_within_minutes"]["5"] == 5 and d["last_seen_within_minutes"]["15"] == 15
    by_type = {}
    for uid in people:
        t = fx.TYPES[int(uid.split("-")[1]) % 4]
        by_type[t] = by_type.get(t, 0) + 1
    assert sorted(d["by_type"].values()) == sorted(by_type.values()) and sum(d["by_type"].values()) == 110
    assert d["people_with_no_state"] == sum(1 for u in range(110) if fx.STATES[u % 4] is None)
    assert d["by_device"] == {"Android app": 65, "Chrome on Windows": 65}
    assert "Person" not in out["_text"]


def test_live_totals_say_when_the_page_cap_is_hit():
    many = fx.make_sessions(2100)
    out = run("admin_get_live_activity_totals", backend=fx.Backend(sessions=many))
    scan = out["note"]["scan"]
    assert scan["complete"] is False and scan["sessions_read"] == 2000 and scan["sessions_matching"] == 2100 and "sessions" in scan["warning"]


def test_safe_name_blanks_phone_and_email_shapes():
    assert ua.safe_name("Ravi 98765 43210") == "Ravi ***" and ua.safe_name("a.b@x.com Kumar") == "*** Kumar"
    assert ua.safe_name(None) is None and len(ua.safe_name("n" * 200)) == 80


ODD = ({"data": []}, {"data": None}, {"data": [1, "x"]}, {"data": {"tiles": "x", "points": 5, "data": "x", "total": "n"}},
       {"data": {"data": [None, 3, {"last_active_at": "bad", "user_name": 7}], "total": 3, "tiles": {"dealers": 4}, "points": [None, {"captured_at": "bad"}]}},
       [], None)


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("body", ODD)
def test_odd_shapes_never_raise(tool, body):
    out = json.loads(invoke(tool, {}, lambda r: httpx.Response(200, json=body), SA).content)
    assert isinstance(out, dict) and "ok" in out
