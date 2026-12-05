"""Proactive alerts: the rules (pure checks over realistic tool results), the service and the routes."""
import asyncio
import json
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi import Depends, FastAPI, Header
from fastapi.testclient import TestClient

from app.alerts import rules as R
from app.alerts import service
from app.alerts.rules import RULES, RULES_BY_ID, rules_for
from app.alerts.service import applicable_rules, evaluate_alerts
from app.alerts.state import DISMISS_DAYS, AlertState
from app.history import NullHistory, create_history
from app.routes import alerts as alerts_routes
from app.session.context import UserContext
from tools import REGISTRY


def run(coro):
    return asyncio.run(coro)


def ok(data=None, note=None):
    return {"ok": True, "data": data, "note": note or {}}


# ---- every rule is wired to a real tool, with arguments the tool accepts ----
def test_every_rule_names_a_registered_tool_for_its_portal_with_valid_arguments():
    by_name = {t.name: t for t in REGISTRY}
    for rule in RULES:
        tool = by_name.get(rule.tool)
        assert tool is not None, rule.id
        assert set(rule.portals) <= set(tool.metadata["portals"]), rule.id
        tool.args_schema.model_validate(rule.args)  # raises on a wrong name, type or range


def test_every_portal_has_rules_and_ids_are_unique():
    for org in ("PARTNER", "DEALER", "SUB_DEALER", "RETAILER", "FARMER", "FPO", "INFLUENCER", "PLATFORM"):
        assert rules_for(org), org
    assert len(RULES_BY_ID) == len(RULES)
    assert rules_for("NOBODY") == []


# ---- the checks, with realistic tool results ----
def rule(rule_id):
    return RULES_BY_ID[rule_id]


def test_stuck_orders_fire_and_stay_quiet():
    rows = [{"order_number": "SO-1", "days_in_current_status": 16}, {"order_number": "SO-2", "days_in_current_status": 6}]
    a = rule("partner.stuck_orders").evaluate(ok(rows, {"rows_shown": 2, "rows_total": 7}))
    assert (a["severity"], a["count"]) == ("alert", 7)
    assert a["figures"] == {"orders": 7, "min_days": 5, "longest_days": 16}
    assert rule("partner.stuck_orders").evaluate(ok(rows[1:], {"rows_total": 1}))["severity"] == "warning"
    assert rule("partner.stuck_orders").evaluate(ok([], {"rows_total": 0})) is None


def test_low_stock_counts_out_of_stock_only_when_every_row_was_shown():
    rows = [{"alert_type": "Out of Stock"}, {"alert_type": "Low Stock"}]
    a = rule("dealer.low_stock").evaluate(ok(rows, {"rows_total": 2}))
    assert a["severity"] == "alert" and a["figures"] == {"alerts": 2, "out_of_stock": 1}
    partial = rule("dealer.low_stock").evaluate(ok(rows, {"rows_total": 150}))
    assert "out_of_stock" not in partial["figures"] and partial["severity"] == "warning"
    assert rule("dealer.low_stock").evaluate(ok([], {"rows_total": 0})) is None


def test_expiring_stock_reads_the_totals_note():
    note = {"totals": {"value_at_risk": 125000.5, "by_status": {"EXPIRED": {"batches": 1, "value": 9000},
                                                                "EXPIRING SOON": {"batches": 3, "value": 116000},
                                                                "GOOD": {"batches": 40, "value": 900000}}}}
    a = rule("partner.expiring_stock").evaluate(ok([], note))
    assert a["severity"] == "alert" and a["count"] == 4 and a["figures"]["value_at_risk"] == 125000.5
    assert rule("partner.expiring_stock").evaluate(ok([], {"totals": {"by_status": {"GOOD": {"batches": 5}}}})) is None


def test_overdue_invoices_severity_follows_age_and_share():
    data = {"past_due": {"count": 4, "amount": 80000, "oldest_days_overdue": 12}, "unpaid": {"outstanding": 400000}}
    a = rule("partner.overdue_invoices").evaluate(ok(data))
    assert a["severity"] == "warning" and a["figures"]["share_of_unpaid_pct"] == 20.0
    data["past_due"]["oldest_days_overdue"] = 45
    assert rule("partner.overdue_invoices").evaluate(ok(data))["severity"] == "alert"
    assert rule("partner.overdue_invoices").evaluate(ok({"past_due": {"count": 0, "amount": 0}})) is None


def test_dealer_invoices_split_what_i_owe_from_what_is_owed_to_me():
    data = {"received": {"past_due": {"count": 2, "amount": 5000, "oldest_days_overdue": 3}, "unpaid": {"outstanding": 90000}},
            "issued": {"past_due": {"count": 0, "amount": 0}, "unpaid": {"outstanding": 10000}}}
    assert rule("dealer.invoices_i_owe_overdue").evaluate(ok(data))["count"] == 2
    assert rule("dealer.invoices_owed_to_me_overdue").evaluate(ok(data)) is None
    assert rule("sub_dealer.invoices_i_owe_overdue").evaluate(ok(data))["figures"]["amount"] == 5000


def test_payouts_returns_and_orders_awaiting_approval():
    a = rule("partner.payouts_waiting").evaluate(ok({"open_requests": 3, "open_amount": 42000, "oldest_open_days": 9}))
    assert a["severity"] == "alert" and a["figures"] == {"requests": 3, "amount": 42000.0, "oldest_days": 9}
    assert rule("partner.payouts_waiting").evaluate(ok({"open_requests": 0})) is None
    r = rule("partner.returns_waiting").evaluate(ok({"waiting_for_decision": {"count": 2, "value": 7000, "oldest_days": 2}}))
    assert r["severity"] == "warning" and r["figures"]["returns"] == 2
    assert rule("partner.orders_awaiting_approval").evaluate(ok({"pending_approval": 5, "open_orders": 12}))["count"] == 5
    assert rule("partner.orders_awaiting_approval").evaluate(ok({"pending_approval": 0})) is None


def test_waiting_lists_use_the_exact_total_and_the_longest_wait_when_all_rows_are_shown():
    rows = [{"days_waiting": 20}, {"days_waiting": 4}]
    a = rule("partner.onboarding_waiting").evaluate(ok(rows, {"rows_total": 2}))
    assert a["severity"] == "alert" and a["figures"] == {"items": 2, "longest_days": 20}
    big = rule("partner.onboarding_waiting").evaluate(ok(rows, {"rows_total": 300}))
    assert big["count"] == 300 and "longest_days" not in big["figures"]
    assert rule("retailer.orders_awaiting_approval").evaluate(ok([{"days_open": 1}], {"rows_total": 1}))["severity"] == "warning"
    assert rule("fpo.overdue_orders").evaluate(ok([{"days_late": 3}], {"rows_total": 1}))["count"] == 1


def test_retailer_farmer_fpo_influencer_and_admin_checks():
    stock = {"catalog": {"products": 30}, "not_in_stock": {"count": 2}, "low_stock": {"below_units": 10, "count": 3}}
    a = rule("retailer.low_stock").evaluate(ok(stock))
    assert a["severity"] == "alert" and a["count"] == 5
    assert rule("retailer.low_stock").evaluate(ok({"not_in_stock": {"count": 0}, "low_stock": {"count": 0}})) is None
    assert rule("farmer.ready_for_pickup").evaluate(ok({"ready_for_pickup": 1}))["severity"] == "info"
    assert rule("fpo.indents_to_receive").evaluate(
        ok({"still_to_receive": 2, "with_shortage": 1, "units_to_arrive": 50}))["severity"] == "warning"
    note = {"payout_totals": {"pending": {"count": 1, "amount": 100}, "approved_not_paid": {"count": 1, "amount": 50},
                              "still_to_receive": 150, "oldest_waiting_days": 20}}
    assert rule("influencer.payouts").evaluate(ok([], note))["severity"] == "warning"
    assert rule("influencer.unread_notifications").evaluate(ok({"unread_count": 4})) is None
    assert rule("influencer.unread_notifications").evaluate(ok({"unread_count": 9}))["count"] == 9
    assert rule("super_admin.pending_payouts").evaluate(ok({"pending_payout_value": 12000, "total_payout_value": 90000}))
    assert rule("super_admin.kyc_pending").evaluate(ok({"active_needing_kyc": 3, "users": 100})) is None
    assert rule("super_admin.kyc_pending").evaluate(ok({"active_needing_kyc": 30, "users": 100}))["count"] == 30


def test_a_failed_or_odd_result_gives_no_alert():
    assert rule("partner.stuck_orders").evaluate({"ok": False, "error": "no access"}) is None
    assert rule("partner.overdue_invoices").evaluate(ok("not a dict")) is None
    assert rule("partner.low_stock").evaluate(ok(None, None)) is None


# ---- the service, with a mock backend ----
def ctx(user="u1", org_type="INFLUENCER", role="Influencer", modules=()):
    return UserContext(token=f"tok-{user}", user_id=user, org_id="o1", org_type=org_type, allowed_modules=set(modules),
                       role=role)


def backend(payout_rows=None, unread=9, fail=()):
    """Answers the two influencer routes; `fail` lists path endings that answer 500."""
    calls = []

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append((path, request.headers.get("authorization")))
        if any(path.endswith(f) for f in fail):
            return httpx.Response(500, json={"detail": "boom"})
        if path.endswith("/wallet/my-payout-requests"):
            rows = payout_rows if payout_rows is not None else []
            return httpx.Response(200, json={"data": rows, "total": len(rows)})
        if path.endswith("/influencer/notifications/unread-count"):
            return httpx.Response(200, json={"data": {"unread_count": unread}})
        return httpx.Response(404, json={})

    return httpx.AsyncClient(transport=httpx.MockTransport(handle)), calls


def waiting_payout(days=20, amount=5000, status="PENDING"):
    return {"payout_request_id": "p1", "partner_id": "x", "partner_name": "Acme Seeds", "requested_amount": amount,
            "status_id": status, "requested_at": (date.today() - timedelta(days=days)).isoformat()}


def test_service_runs_the_applicable_rules_with_the_users_token_and_sorts_by_severity():
    async def go():
        http, calls = backend([waiting_payout(20)], unread=9)
        alerts, stats = await evaluate_alerts(ctx(), http, None, with_stats=True)
        assert [a["rule_id"] for a in alerts] == ["influencer.payouts", "influencer.unread_notifications"]
        assert [a["severity"] for a in alerts] == ["warning", "info"]
        assert stats == {"checked": 2, "failed": 0}
        assert {c[1] for c in calls} == {"Bearer tok-u1"}
    run(go())


def test_a_rule_that_does_not_fire_gives_nothing():
    async def go():
        http, _ = backend([], unread=1)
        assert await evaluate_alerts(ctx(), http, None) == []
    run(go())


def test_a_tool_the_user_may_not_use_is_skipped_and_never_called():
    async def go():
        http, calls = backend()
        # a partner without any menu module is offered none of the partner tools
        assert await evaluate_alerts(ctx(org_type="PARTNER", role="Partner Admin"), http, None) == []
        assert calls == []
        # an influencer-portal user with an unknown role has no influencer tools either
        assert await evaluate_alerts(ctx(role="Farmer"), http, None) == []
        assert calls == []
        assert applicable_rules(ctx(org_type="PARTNER", role="Partner Admin", modules={"PRT019"}))[0].id == \
            "partner.payouts_waiting"
    run(go())


def test_a_failing_tool_is_skipped_and_the_others_still_answer():
    async def go():
        http, _ = backend([waiting_payout(20)], unread=9, fail=("/wallet/my-payout-requests",))
        alerts = await evaluate_alerts(ctx(), http, None)
        assert [a["rule_id"] for a in alerts] == ["influencer.unread_notifications"]
        http2, _ = backend(fail=("/wallet/my-payout-requests", "/unread-count"))
        assert await evaluate_alerts(ctx(), http2, None) == []
    run(go())


def test_a_rule_that_raises_is_counted_as_failed_and_never_propagates(monkeypatch):
    def boom(parsed):
        raise RuntimeError("bug")
    bad = R.Rule("influencer.broken", ("INFLUENCER",), "x", "get_influencer_unread_notification_count", {}, boom)
    monkeypatch.setattr(service, "rules_for", lambda org: [bad])

    async def go():
        http, _ = backend()
        alerts, stats = await evaluate_alerts(ctx(), http, None, with_stats=True)
        assert alerts == [] and stats == {"checked": 1, "failed": 1}
    run(go())


def test_the_gate_wraps_every_tool_call():
    class Gate:
        entered = 0

        async def __aenter__(self):
            Gate.entered += 1

        async def __aexit__(self, *a):
            return False

    async def go():
        http, _ = backend([waiting_payout()], unread=9)
        await evaluate_alerts(ctx(), http, None, gate=Gate())
        assert Gate.entered == 2
    run(go())


# ---- the state table ----
_db = {"url": ""}


@pytest.fixture
def database():
    with tempfile.TemporaryDirectory() as folder:
        _db["url"] = f"sqlite+aiosqlite:///{(Path(folder) / 'alerts.db').as_posix()}"
        yield


def test_snooze_and_dismiss_hide_a_rule_until_they_expire(database):
    async def go():
        history = await create_history(_db["url"])
        st = AlertState(history.engine)
        now = datetime.now(timezone.utc)
        assert await st.hidden("u1") == set()
        until = await st.snooze("u1", "partner.low_stock", 2, now=now)
        assert until == now + timedelta(days=2)
        await st.dismiss("u1", "partner.stuck_orders", now=now)
        assert await st.hidden("u1", now=now + timedelta(days=1)) == {"partner.low_stock", "partner.stuck_orders"}
        assert await st.hidden("u1", now=now + timedelta(days=3)) == {"partner.stuck_orders"}
        assert await st.hidden("u1", now=now + timedelta(days=DISMISS_DAYS + 1)) == set()
        await st.snooze("u1", "partner.low_stock", 5, now=now)  # the same rule again updates its row
        assert await st.hidden("u1", now=now + timedelta(days=4)) == {"partner.low_stock", "partner.stuck_orders"}
        assert await st.hidden("u2", now=now) == set()  # owner-scoped
        await history.close()
    run(go())


def test_a_broken_database_hides_nothing_and_reports_failure(database):
    from sqlalchemy import text

    async def go():
        history = await create_history(_db["url"])
        async with history.engine.begin() as conn:
            await conn.execute(text("drop table alert_state"))
        st = AlertState(history.engine)
        assert await st.hidden("u1") == set()
        assert await st.snooze("u1", "partner.low_stock", 1) is None
        assert await st.dismiss("u1", "partner.low_stock") is None
        await history.close()
    run(go())


def test_snoozed_rules_are_not_evaluated(database):
    async def go():
        history = await create_history(_db["url"])
        st = AlertState(history.engine)
        await st.snooze("u1", "influencer.unread_notifications", 3)
        http, calls = backend([waiting_payout()], unread=9)
        alerts = await evaluate_alerts(ctx(), http, None, state=st)
        assert [a["rule_id"] for a in alerts] == ["influencer.payouts"]
        assert not any(p.endswith("unread-count") for p, _ in calls)
        await history.close()
    run(go())


# ---- the routes ----
def make_app(history, http):
    async def current_context(authorization: str | None = Header(default=None)):
        user = (authorization or "").removeprefix("Bearer ")
        return ctx(user=user)

    app = FastAPI()
    app.state.http = http
    app.state.history = history
    app.include_router(alerts_routes.make_router(current_context))
    return app


def auth(user):
    return {"Authorization": f"Bearer {user}"}


def test_routes_list_snooze_and_dismiss_per_owner(database):
    history = run(create_history(_db["url"]))
    http, _ = backend([waiting_payout(20)], unread=9)
    with TestClient(make_app(history, http)) as c:
        body = c.get("/alerts", headers=auth("u1")).json()
        assert [a["rule_id"] for a in body["items"]] == ["influencer.payouts", "influencer.unread_notifications"]
        assert body["checked"] == 2 and body["failed"] == 0
        first = body["items"][0]
        assert set(first) == {"rule_id", "severity", "title", "detail", "count", "figures"}

        r = c.post("/alerts/influencer.payouts/snooze", json={"days": 3}, headers=auth("u1"))
        assert r.status_code == 200 and r.json()["rule_id"] == "influencer.payouts" and r.json()["hidden_until"]
        assert [a["rule_id"] for a in c.get("/alerts", headers=auth("u1")).json()["items"]] == \
            ["influencer.unread_notifications"]
        # another user still sees both: snoozes are per owner
        assert len(c.get("/alerts", headers=auth("u2")).json()["items"]) == 2

        assert c.post("/alerts/influencer.unread_notifications/dismiss", headers=auth("u1")).status_code == 200
        assert c.get("/alerts", headers=auth("u1")).json()["items"] == []
    run(history.close())


def test_routes_validate_input(database):
    history = run(create_history(_db["url"]))
    http, _ = backend()
    with TestClient(make_app(history, http)) as c:
        for days in (0, 31, "x"):
            assert c.post("/alerts/influencer.payouts/snooze", json={"days": days}, headers=auth("u1")).status_code == 422
        assert c.post("/alerts/nope.nope/dismiss", headers=auth("u1")).status_code == 404  # unknown rule
        assert c.post("/alerts/partner.low_stock/dismiss", headers=auth("u1")).status_code == 404  # not this portal
        assert c.post("/alerts/..%2Fx/dismiss", headers=auth("u1")).status_code in (404, 422)
    run(history.close())


def test_without_a_database_alerts_work_but_snooze_and_dismiss_answer_503():
    http, _ = backend([waiting_payout()], unread=9)
    for history in (NullHistory(), None):
        app = make_app(history, http)
        if history is None:
            del app.state.history
        with TestClient(app) as c:
            assert len(c.get("/alerts", headers=auth("u1")).json()["items"]) == 2
            assert c.post("/alerts/influencer.payouts/snooze", json={"days": 1}, headers=auth("u1")).status_code == 503
            assert c.post("/alerts/influencer.payouts/dismiss", headers=auth("u1")).status_code == 503


def test_the_response_never_carries_contact_fields():
    rows = [{**waiting_payout(), "mobile": "9876543210", "email": "a@b.c", "partner_name": "Acme Seeds"}]
    http, _ = backend(rows, unread=9)
    with TestClient(make_app(NullHistory(), http)) as c:
        text = c.get("/alerts", headers=auth("u1")).text
    for banned in ("9876543210", "a@b.c", "Acme Seeds", "mobile", "email", "phone"):
        assert banned not in text
    assert json.loads(text)["items"]
