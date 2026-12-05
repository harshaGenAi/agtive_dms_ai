"""The partner account-settings tools (PRT010): what each keeps, drops and adds, and that nothing private gets through."""
import json
from unittest import mock

import httpx

from tests.fixtures.partner import settings as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TOOLS = ("get_notification_preferences", "get_language_preference", "get_two_factor_settings", "list_my_login_sessions",
         "get_inventory_preferences", "get_my_settings_overview")


def run(tool, args=None, handler=F.backend):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


# =================================== notifications ===================================
def test_notifications_keep_the_toggles_and_drop_the_keys_and_ids():
    d = run("get_notification_preferences")["data"]
    # the email switch must stay a true/false value: the trimmer would turn a key called "email" into text
    assert d["channel_settings"] == [{"channel": "notificationAlerts", "enabled": True}, {"channel": "whatsapp", "enabled": True},
                                     {"channel": "sms", "enabled": False}, {"channel": "email", "enabled": True}]
    assert "channels" not in d
    assert d["categories"][0] == {"name": "Order", "preferences": [{"label": "Order Status Updates", "enabled": True},
                                                                   {"label": "Order Approval", "enabled": True},
                                                                   {"label": "Pickup Reminders", "enabled": False}]}
    assert "categoryId" not in json.dumps(d) and '"key"' not in json.dumps(d)


def test_notifications_figures():
    d = run("get_notification_preferences")["data"]
    assert d["enabled_channels"] == ["email", "notificationAlerts", "whatsapp"] and d["disabled_channels"] == ["sms"]
    assert (d["notification_types_total"], d["notification_types_enabled"], d["all_on"]) == (8, 5, False)
    assert d["disabled_notifications"] == ["Order: Pickup Reminders", "Weather: Rain Alert", "Promotional: Promotional Offers"]


def test_the_email_switch_off_is_still_false_and_not_blank():
    off = {"channels": {"email": False, "sms": True}, "categories": []}
    d = run("get_notification_preferences", handler=lambda r: httpx.Response(200, json={"data": off}))["data"]
    assert {c["channel"]: c["enabled"] for c in d["channel_settings"]} == {"email": False, "sms": True}
    assert d["disabled_channels"] == ["email"] and d["all_on"] is False


def test_notifications_all_on_when_nothing_is_off():
    everything = {"channels": {"email": True, "sms": True}, "categories": [{"categoryId": "o", "name": "Order",
                                                                           "preferences": [{"key": "k", "label": "L", "enabled": True}]}]}
    d = run("get_notification_preferences", handler=lambda r: httpx.Response(200, json={"data": everything}))["data"]
    assert d["all_on"] is True and d["disabled_notifications"] == [] and d["disabled_channels"] == []


# =================================== language ===================================
def test_language_gets_the_name_and_loses_the_native_script():
    d = run("get_language_preference")["data"]
    assert (d["selectedLanguage"], d["selected_language_name"], d["language_count"]) == ("te", "Telugu", 4)
    assert d["languages"][0] == {"code": "en", "name": "English"} and "nativeName" not in json.dumps(d) and "हिन्दी" not in json.dumps(d)


def test_language_with_an_unknown_code_has_no_name_but_still_answers():
    odd = {"selectedLanguage": "xx", "languages": F.LANGUAGE["languages"]}
    d = run("get_language_preference", handler=lambda r: httpx.Response(200, json={"data": odd}))["data"]
    assert d["selected_language_name"] is None and d["language_count"] == 4


# =================================== two-factor ===================================
def test_two_factor_keeps_the_status_and_drops_the_device_ids():
    d = run("get_two_factor_settings")["data"]
    assert (d["status"], d["method"], d["availableMethods"]) == ("ENABLED", "MOBILE_OTP", ["MOBILE_OTP", "EMAIL_OTP"])
    assert d["trustedDevices"][0] == {"name": "Chrome on Windows", "isCurrentDevice": True, "lastLoginAt": "2026-12-01T05:30:00+00:00"}
    assert "deviceId" not in json.dumps(d) and "sess-" not in json.dumps(d)


def test_two_factor_figures():
    d = run("get_two_factor_settings")["data"]
    assert (d["is_enabled"], d["device_count"], d["other_device_count"], d["days_since_last_login"]) == (True, 2, 1, 0)
    off = {"status": "DISABLED", "method": None, "availableMethods": [], "lastLoginAt": None, "trustedDevices": []}
    d = run("get_two_factor_settings", handler=lambda r: httpx.Response(200, json={"data": off}))["data"]
    assert (d["is_enabled"], d["device_count"], d["days_since_last_login"]) == (False, 0, None)


# =================================== sessions ===================================
def test_sessions_drop_the_ids_and_the_ip_addresses():
    out = run("list_my_login_sessions")
    text = json.dumps(out)
    for gone in ("session_id", "ip_address", "49.205.10.20", "106.51.7.8", "103.1.2.3", "sess-"):
        assert gone not in text, gone
    assert set(out["data"][0]) == {"device", "location", "created_at", "last_seen_at", "is_current", "started_days_ago", "last_seen_days_ago", "is_stale"}


def test_sessions_figures_and_totals():
    out = run("list_my_login_sessions")
    rows = out["data"]
    assert [(r["started_days_ago"], r["last_seen_days_ago"], r["is_stale"]) for r in rows] == [(0, 0, False), (42, 37, True), (3, 2, False)]
    assert out["note"]["session_totals"] == {"sessions": 3, "other_sessions": 2, "devices": 2, "stale": 1}


def test_no_open_session_is_an_empty_list_not_an_error():
    out = run("list_my_login_sessions", handler=lambda r: httpx.Response(200, json={"data": []}))
    assert out["ok"] is True and out["data"] == []


# =================================== legal document ===================================
def test_legal_document_published_and_not_yet_published():
    d = run("get_legal_document_info", {"doc_type": "privacy_policy"})["data"]
    assert (d["version"], d["is_published"], d["days_since_effective"], d["title"]) == ("2.1", True, 91, "Privacy Policy")
    t = run("get_legal_document_info", {"doc_type": "terms_conditions"})["data"]
    assert (t["version"], t["is_published"], t["days_since_effective"]) == (None, False, None)


def test_legal_document_unknown_type_is_a_clear_error():
    out = run("get_legal_document_info", {"doc_type": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== inventory preferences (new) ===================================
def test_inventory_preferences():
    d = run("get_inventory_preferences")["data"]
    assert d["enabled_alerts"] == ["critical_stock_alerts", "low_stock_alerts", "overstock_alerts"]
    assert d["disabled_alerts"] == ["expired_stock_alerts", "out_of_stock_alerts"] and d["all_on"] is False
    assert d["preferences"]["low_stock_alerts"] is True


# =================================== the overview (new) ===================================
def test_overview_puts_the_five_reads_in_one_answer():
    out = run("get_my_settings_overview")
    d = out["data"]
    assert d["two_factor"] == {"enabled": True, "method": "MOBILE_OTP", "other_devices": 1}
    assert d["language"] == {"selected": "Telugu", "code": "te"}
    assert d["notifications"]["channels_on"] == ["email", "notificationAlerts", "whatsapp"] and d["notifications"]["channels_off"] == ["sms"]
    assert (d["notifications"]["types_on"], d["notifications"]["types_total"]) == (5, 8) and len(d["notifications"]["types_off"]) == 3
    assert d["stock_alerts"] == {"on": ["critical_stock_alerts", "low_stock_alerts", "overstock_alerts"],
                                 "off": ["expired_stock_alerts", "out_of_stock_alerts"]}
    assert d["sessions"] == {"sessions": 3, "other_sessions": 2, "devices": 2, "stale": 1}
    assert d["unavailable"] == [] and out["note"]["unavailable"] == []


def test_overview_names_the_part_it_could_not_read_and_still_answers():
    def handler(request):
        return httpx.Response(500, json={"detail": "boom"}) if request.url.path.endswith("/settings/2fa") else F.backend(request)

    out = run("get_my_settings_overview", handler=handler)
    assert out["ok"] is True and "two_factor" not in out["data"] and out["data"]["unavailable"] == ["two_factor"] and "language" in out["data"]


def test_overview_with_nothing_readable_is_an_error_and_with_no_session_is_zero():
    assert run("get_my_settings_overview", handler=lambda r: httpx.Response(500, json={"detail": "boom"}))["ok"] is False

    def handler(request):
        return httpx.Response(200, json={"data": []}) if request.url.path.endswith("/auth/sessions") else F.backend(request)

    d = run("get_my_settings_overview", handler=handler)["data"]
    assert d["sessions"] == {"sessions": 0, "other_sessions": 0, "devices": 0, "stale": 0} and d["unavailable"] == []


# =================================== privacy ===================================
def test_nothing_private_reaches_the_model_from_any_settings_tool():
    for tool in TOOLS + ("get_legal_document_info",):
        args = {"doc_type": "privacy_policy"} if tool == "get_legal_document_info" else {}
        text = json.dumps(run(tool, args))
        for private in ("sess-1111", "sess-2222", "sess-3333", "49.205.10.20", "106.51.7.8", "103.1.2.3", "ip_address", "deviceId", "session_id"):
            assert private not in text, (tool, private)


def test_every_settings_tool_only_reads():
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    for tool in TOOLS:
        run(tool, handler=handler)
    assert seen and all(r.method == "GET" for r in seen)
