"""The Super Admin settings tools: what each keeps, drops and adds, and that no secret, URL or contact reaches the output."""
import json

import httpx
import pytest

from tests import super_admin_settings_fixture as F
from tests.test_core import BASE_PATH, invoke
from tools._base import UserContext

SA = UserContext(token="t", user_id="u1", org_id="PLT1", org_type="PLATFORM", role="Super Admin", allowed_modules=set())
SECRETS = ("hunter2", "smtp_password", "sk_live_123", "gateway_api_key", "support@example.com", "9123456789", "9876543210", "help@example.com",
           "a@b.com", "https://", '"update_url"', "internal.example", "payment_api_secret", "apps.example", "cdn/x.png", "deep/link",
           "11111111-aaaa", "published_by", "support_email", "support_phone", "cta_deep_link")


def run(tool, args=None, handler=F.backend):
    return json.loads(invoke(tool, args or {}, handler, SA).content)


def clean(out):
    text = json.dumps(out)
    for bad in SECRETS:
        assert bad not in text, bad


def test_system_settings_keeps_only_the_eight_values_and_no_secret():
    out = run("admin_get_system_settings")
    d = out["data"]
    assert set(d) == {"platform_name", "session_timeout_minutes", "file_upload_size_limit_mb", "default_list_page_size", "default_language",
                      "log_retention_days", "maintenance_mode", "allow_registration", "session_timeout_hours", "attention"}
    assert d["session_timeout_hours"] == 1.5 and d["attention"] == ["maintenance mode is ON", "new registration is closed"]
    clean(out)


def test_current_config_is_safe_and_worked_out():
    out = run("admin_get_current_app_config")
    d = out["data"]
    assert d["config_version"] == 3 and d["maintenance_active"] is True and d["days_since_published"] == 2
    assert d["enabled_flags"] == ["dark_mode", "new_checkout"] and d["disabled_flags"] == ["beta_chat"] and d["other_flag_names"] == ["rollout"]
    assert d["flags_enabled"] == 2 and d["flags_disabled"] == 1 and d["flags_hidden"] == 1 and d["flags_total"] == 5
    assert d["has_endpoint_override"] is True and d["overridden_endpoints"] == ["base_api_url"]
    assert d["remote_settings"]["has_support_contact"] is True and d["app_update"]["ios"]["has_update_url"] is True
    assert d["app_update"]["ios"]["minimum_supported_version"] == "1.2.0" and d["whats_new"]["headlines"] == ["Faster orders"]
    assert "feature_flags" not in d and "endpoints_override" not in d
    assert "Call support on" in d["maintenance"]["message"]
    clean(out)


def test_no_config_published_says_so():
    out = run("admin_get_current_app_config", {}, F.make_backend(published=False))
    assert out["ok"] is False


def test_history_summarises_and_says_what_changed():
    out = run("admin_list_app_config_history", {})
    rows = {r["config_version"]: r for r in out["data"]}
    assert out["note"]["rows_total"] == 3 and rows[3]["is_current"] and rows[3]["ios_min_version"] == "1.2.0"
    ch = rows[3]["changed_from_previous"]
    assert ch["previous_version"] == 2 and ch["flags_turned_on"] == ["dark_mode"] and ch["flags_turned_off"] == []
    assert "maintenance" in ch["sections_changed"] and "app_update" in ch["sections_changed"]
    ch2 = rows[2]["changed_from_previous"]
    assert ch2["flags_added"] == ["beta_chat"] and ch2["flags_turned_on"] == ["new_checkout"] and "payment_api_secret" not in json.dumps(ch2)
    assert rows[1]["changed_from_previous"] is None
    clean(out)


def test_history_asks_for_25():
    seen = []

    def spy(request):
        seen.append(request)
        return F.backend(request)

    run("admin_list_app_config_history", {}, spy)
    assert dict(seen[0].url.params)["limit"] == "25"


def test_one_version_and_path():
    seen = []

    def spy(request):
        seen.append(request)
        return F.backend(request)

    out = run("admin_get_app_config_version", {"version": "2"}, spy)
    assert seen[0].url.path == BASE_PATH + "/admin/app-config/2" and out["data"]["config_version"] == 2
    clean(out)


def test_compare_two_versions_either_order():
    a = run("admin_compare_app_config_versions", {"version_a": "3", "version_b": "2"})["data"]
    b = run("admin_compare_app_config_versions", {"version_a": "2", "version_b": "3"})["data"]
    assert a == b and a["from_version"] == 2 and a["to_version"] == 3
    fields = {c["field"]: c for c in a["value_changes"]}
    assert fields["maintenance.is_active"] == {"field": "maintenance.is_active", "from": False, "to": True}
    assert fields["ios.minimum_supported_version"]["to"] == "1.2.0" and a["flags_turned_on"] == ["dark_mode"]
    clean(a)


def test_compare_missing_version_fails_cleanly():
    assert run("admin_compare_app_config_versions", {"version_a": "3", "version_b": "99"})["ok"] is False


def test_referral_adds_totals_and_flags_zero_rewards():
    d = run("admin_get_referral_settings")["data"]
    assert d["points_per_referral"] == 75 and d["is_effectively_on"] is True and "settings_key" not in d
    z = run("admin_get_referral_settings", {}, F.make_backend(referral=dict(F.REFERRAL, referrer_reward_points=0, referee_reward_points=0)))["data"]
    assert z["rewards_are_zero"] is True and z["is_effectively_on"] is False and z["is_active"] is True


def test_audit_filters_counts_and_no_option_duplicates():
    out = run("admin_get_audit_log_filters")
    d = out["data"]
    assert d["entity_type_count"] == 2 and d["action_count"] == 3 and d["status_count"] == 2 and "entity_type_options" not in d


def test_overview_combines_and_lists_attention():
    out = run("admin_get_settings_overview")
    d = out["data"]
    assert d["system"]["maintenance_mode"] is True and d["referral"]["is_effectively_on"] is True and d["app_config"]["config_version"] == 3
    assert "maintenance mode is ON" in d["attention"] and "the mobile app is in maintenance" in d["attention"] and d["unavailable"] == {}
    clean(out)


def test_overview_survives_a_missing_config():
    d = run("admin_get_settings_overview", {}, F.make_backend(published=False))["data"]
    assert "app_config" in d["unavailable"] and "system" in d


TOOLS = ["admin_get_system_settings", "admin_get_current_app_config", "admin_list_app_config_history", "admin_get_app_config_version",
         "admin_compare_app_config_versions", "admin_get_referral_settings", "admin_get_audit_log_filters", "admin_get_settings_overview"]


@pytest.mark.parametrize("body", [None, [], "x", {"data": None}, {"data": "x"}, {"data": [1, "a", None]}, {"data": {"maintenance": 5, "feature_flags": 3,
                          "whats_new": {"items": "x"}, "app_update": [], "endpoints_override": "u", "localization": {"supported_locales": 4}}},
                                  {"data": [{"feature_flags": "x", "created_at": 5}]}])
@pytest.mark.parametrize("tool", TOOLS)
def test_odd_replies_never_raise(tool, body):
    handler = lambda request: httpx.Response(200, json=body)
    result = invoke(tool, {"version": "1", "version_a": "1", "version_b": "2"}, handler, SA)
    assert json.loads(result.content)["ok"] in (True, False)
