"""A made-up settings backend (admin_service /admin/settings, app_config_service admin routes, referral settings, audit-log filters).

The app config rows carry what must NOT reach the model: support email and phone, update and deep links, the endpoint overrides, a flag whose
name looks like a secret, contacts written into free text. Dates are relative to today.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

TODAY = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def stamp(offset: int) -> str:
    return (datetime.combine(TODAY, datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=offset, hours=6)).isoformat()


SYSTEM = {"platform_name": "Agtive", "session_timeout_minutes": 90, "file_upload_size_limit_mb": 10, "default_list_page_size": 20,
          "default_language": "en", "log_retention_days": 180, "maintenance_mode": True, "allow_registration": False,
          "smtp_password": "hunter2", "gateway_api_key": "sk_live_123"}


def config(version, flags, maintenance=False, ios="1.0.0", current=False, days_ago=0, locales=("en", "te")):
    return {
        "config_version": version, "min_supported_config_version": 1, "ttl_seconds": 300, "is_current": current,
        "maintenance": {"is_active": maintenance, "type": "full" if maintenance else "none", "title": "Down for work",
                        "message": "Call support on 9876543210 or mail help@example.com", "start_time": None, "end_time": None,
                        "affected_services": ["orders"], "retry_after_seconds": 60},
        "app_update": {"ios": {"minimum_supported_version": ios, "minimum_supported_build_number": 10, "latest_version": "2.0.0",
                               "update_url": "https://apps.example/ios?key=abc"},
                       "android": {"minimum_supported_version": "1.1.0", "minimum_supported_build_number": 11, "latest_version": "2.0.0",
                                   "update_url": "https://play.example/x"}},
        "whats_new": {"show_popup": True, "campaign_id": "c1", "display_once": True, "min_version_to_show": "1.0.0", "max_display_count": 1,
                      "title": "New", "items": [{"icon_url": "https://cdn/x.png", "headline": "Faster orders", "description": "mail me a@b.com"}],
                      "cta_text": "Go", "cta_deep_link": "https://deep/link"},
        "feature_flags": flags,
        "remote_settings": {"session_timeout_minutes": 60, "max_upload_size_mb": 5, "api_request_timeout_seconds": 30,
                            "support_email": "support@example.com", "support_phone": "9123456789"},
        "endpoints_override": {"base_api_url": "https://internal.example/api", "cdn_url": None, "websocket_url": None},
        "localization": {"supported_locales": list(locales), "force_locale": None},
        "published_by": "11111111-aaaa-bbbb-cccc-000000000001", "created_at": stamp(-days_ago), "updated_at": stamp(-days_ago),
    }


CONFIGS = [
    config(3, {"new_checkout": True, "dark_mode": True, "beta_chat": False, "payment_api_secret": True, "rollout": "10%"}, maintenance=True, ios="1.2.0",
           current=True, days_ago=2),
    config(2, {"new_checkout": True, "dark_mode": False, "beta_chat": False, "payment_api_secret": True}, ios="1.0.0", days_ago=20),
    config(1, {"new_checkout": False, "dark_mode": False}, ios="1.0.0", days_ago=60, locales=("en",)),
]
REFERRAL = {"settings_key": "default", "referrer_reward_points": 50, "referee_reward_points": 25, "points_expiry_days": 365, "is_active": True}
FILTERS = {"entity_types": ["USER", "ORDER"], "actions": ["CREATE", "UPDATE", "DELETE"], "statuses": ["SUCCESS", "FAILED"],
           "entity_type_options": [{"value": "USER", "label": "User"}], "action_options": [{"value": "CREATE", "label": "Create"}]}


def make_backend(system=None, configs=None, referral=None, published=True):
    sy, cf, rf = (SYSTEM if system is None else system), (CONFIGS if configs is None else configs), (REFERRAL if referral is None else referral)

    def backend(request: httpx.Request) -> httpx.Response:
        path, q = request.url.path, dict(request.url.params)
        if path.endswith("/admin/settings"):
            return httpx.Response(200, json={"data": sy})
        if path.endswith("/referral/settings"):
            return httpx.Response(200, json={"data": rf})
        if path.endswith("/audit-logs/filters"):
            return httpx.Response(200, json={"data": FILTERS})
        if path.endswith("/app-config/current"):
            cur = [c for c in cf if c["is_current"]]
            return httpx.Response(200, json={"data": cur[0]}) if cur and published else httpx.Response(404, json={})
        if path.endswith("/app-config/history"):
            lo = int(q.get("skip", 0))
            return httpx.Response(200, json={"data": cf[lo:lo + int(q.get("limit", 50))], "total": len(cf)})
        one = [c for c in cf if path.endswith(f"/app-config/{c['config_version']}")]
        return httpx.Response(200, json={"data": one[0]}) if one else httpx.Response(404, json={})

    return backend


backend = make_backend()
