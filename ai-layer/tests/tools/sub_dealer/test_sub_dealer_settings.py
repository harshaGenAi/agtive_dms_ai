"""The sub-dealer account-settings tools (SDL006): what each keeps, drops and adds, and that nothing private gets through.

The routes are the same for every org type, so the payloads are the partner settings fixture's (shapes read from the auth and
user services). Sessions carry session ids and IP addresses and the 2FA devices carry device ids, as the real routes do, so the
tests can check none of them reaches the model.
"""
import json
from unittest import mock

import httpx

from app.session.context import UserContext
from tests.fixtures.partner import settings as F
from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = UserContext(token="t", user_id="u1", org_id="11111111-2222-3333-4444-555555555555", org_type="SUB_DEALER",
                  role="Sub-Dealer", allowed_modules={"SDL006"})
TOOLS = ("get_sub_dealer_notification_preferences", "get_sub_dealer_two_factor_settings", "get_sub_dealer_language_preference",
         "get_sub_dealer_inventory_preferences", "list_sub_dealer_login_sessions", "get_sub_dealer_settings_overview")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def test_notifications_keep_the_toggles_and_the_email_switch_stays_a_boolean():
    d = run("get_sub_dealer_notification_preferences")["data"]
    assert d["channel_settings"] == [{"channel": "notificationAlerts", "enabled": True}, {"channel": "whatsapp", "enabled": True},
                                     {"channel": "sms", "enabled": False}, {"channel": "email", "enabled": True}]
    assert "channels" not in d and "categoryId" not in json.dumps(d) and '"key"' not in json.dumps(d)
    assert d["enabled_channels"] == ["email", "notificationAlerts", "whatsapp"] and d["disabled_channels"] == ["sms"]
    assert (d["notification_types_total"], d["notification_types_enabled"], d["all_on"]) == (8, 5, False)
    assert d["disabled_notifications"] == ["Order: Pickup Reminders", "Weather: Rain Alert", "Promotional: Promotional Offers"]


def test_email_switch_off_is_still_false_not_blank():
    off = {"channels": {"email": False, "sms": True}, "categories": []}
    d = run("get_sub_dealer_notification_preferences", handler=lambda r: httpx.Response(200, json={"data": off}))["data"]
    assert {c["channel"]: c["enabled"] for c in d["channel_settings"]} == {"email": False, "sms": True}


def test_two_factor_keeps_status_and_drops_device_ids_and_contacts():
    def handler(request):
        body = dict(F.TWO_FACTOR, mobile="9876543210", email="me@example.com", maskedMobile="98765*****")
        return httpx.Response(200, json={"data": body})

    d = run("get_sub_dealer_two_factor_settings", handler=handler)["data"]
    assert d["status"] == "ENABLED" and d["method"] == "MOBILE_OTP" and d["is_enabled"] is True
    assert (d["device_count"], d["other_device_count"], d["days_since_last_login"]) == (2, 1, 0)
    assert d["trustedDevices"][0] == {"name": "Chrome on Windows", "isCurrentDevice": True, "lastLoginAt": "2026-12-01T05:30:00+00:00"}
    text = json.dumps(d)
    for secret in ("sess-1111", "sess-2222", "deviceId", "9876543210", "me@example.com", "98765*****"):
        assert secret not in text


def test_two_factor_off():
    off = dict(F.TWO_FACTOR, status="DISABLED", method=None, trustedDevices=[])
    d = run("get_sub_dealer_two_factor_settings", handler=lambda r: httpx.Response(200, json={"data": off}))["data"]
    assert d["is_enabled"] is False and d["device_count"] == 0


def test_language_gets_the_name_and_loses_the_native_script():
    d = run("get_sub_dealer_language_preference")["data"]
    assert (d["selectedLanguage"], d["selected_language_name"], d["language_count"]) == ("te", "Telugu", 4)
    assert d["languages"][0] == {"code": "en", "name": "English"} and "nativeName" not in json.dumps(d)


def test_inventory_preferences():
    d = run("get_sub_dealer_inventory_preferences")["data"]
    assert d["enabled_alerts"] == ["critical_stock_alerts", "low_stock_alerts", "overstock_alerts"]
    assert d["disabled_alerts"] == ["expired_stock_alerts", "out_of_stock_alerts"] and d["all_on"] is False


def test_sessions_drop_ids_and_ip_addresses_and_work_out_staleness():
    out = run("list_sub_dealer_login_sessions")
    text = json.dumps(out)
    for secret in ("sess-1111", "49.205.10.20", "106.51.7.8", "103.1.2.3", "session_id", "ip_address"):
        assert secret not in text
    rows = {r["device"] + r["location"]: r for r in out["data"]}
    assert rows["Safari on iPhoneUnknown location"]["is_stale"] is True and rows["Safari on iPhoneUnknown location"]["last_seen_days_ago"] == 37
    assert out["note"]["session_totals"] == {"sessions": 3, "other_sessions": 2, "devices": 2, "stale": 1}


def test_no_open_session_is_an_empty_list_not_an_error():
    out = run("list_sub_dealer_login_sessions", handler=lambda r: httpx.Response(200, json={"data": []}))
    assert out["ok"] and out["data"] == []


def test_overview_puts_the_reads_in_one_answer():
    d = run("get_sub_dealer_settings_overview")["data"]
    assert d["two_factor"] == {"enabled": True, "method": "MOBILE_OTP", "other_devices": 1}
    assert d["language"] == {"selected": "Telugu", "code": "te"}
    assert d["notifications"]["channels_off"] == ["sms"] and d["notifications"]["types_on"] == 5
    assert d["stock_alerts"]["off"] == ["expired_stock_alerts", "out_of_stock_alerts"]
    assert d["sessions"] == {"sessions": 3, "other_sessions": 2, "devices": 2, "stale": 1} and d["unavailable"] == []


def test_overview_names_the_part_it_could_not_read_and_errors_when_nothing_reads():
    def handler(request):
        if request.url.path.endswith("/settings/2fa"):
            return httpx.Response(500, json={"detail": "boom"})
        return F.backend(request)

    out = run("get_sub_dealer_settings_overview", handler=handler)
    assert out["ok"] and out["note"]["unavailable"] == ["two_factor"] and "two_factor" not in out["data"]
    assert run("get_sub_dealer_settings_overview", handler=lambda r: httpx.Response(500, json={"detail": "x"}))["ok"] is False


def test_nothing_private_reaches_the_model_from_any_settings_tool():
    text = json.dumps([run(t) for t in TOOLS])
    for secret in ("sess-1111", "sess-2222", "49.205.10.20", "ip_address", "session_id", "deviceId", "nativeName"):
        assert secret not in text


def test_tools_tolerate_odd_replies():
    for name in TOOLS:
        for body in ([], None, "x", {"data": "x"}, {"data": {}}, {"data": []}, {"data": [1, "a"]}):
            out = json.loads(invoke(name, {}, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
            assert isinstance(out, dict)


def test_roles_module_and_read_only():
    from tools import REGISTRY
    mine = [t for t in REGISTRY if t.metadata.get("module") == "SDL006"]
    assert sorted(t.name for t in mine) == sorted(TOOLS)
    assert all(set(t.metadata["roles"]) == {"sub-dealer admin", "sub-dealer"} for t in mine)
    methods = []

    def handler(request):
        methods.append(request.method)
        return F.backend(request)

    for t in TOOLS:
        run(t, handler=handler)
    assert set(methods) == {"GET"}
