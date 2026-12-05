"""A made-up partner's account settings and a fake backend that serves them (the shapes come from the auth and user services).

"Today" is Tuesday 2026-12-01 (India). The sessions carry session ids and IP addresses and the 2FA devices carry device ids, as the
real routes do, so a test can check none of them reaches the model.
"""
from __future__ import annotations

from datetime import date

import httpx

TODAY = date(2026, 12, 1)

NOTIFICATIONS = {
    "channels": {"notificationAlerts": True, "whatsapp": True, "sms": False, "email": True},
    "categories": [
        {"categoryId": "order", "name": "Order", "preferences": [
            {"key": "order_status_updates", "label": "Order Status Updates", "enabled": True},
            {"key": "order_approval", "label": "Order Approval", "enabled": True},
            {"key": "pickup_reminders", "label": "Pickup Reminders", "enabled": False}]},
        {"categoryId": "payments", "name": "Payments", "preferences": [
            {"key": "payment_receipts", "label": "Payment Receipts", "enabled": True}]},
        {"categoryId": "weather", "name": "Weather", "preferences": [
            {"key": "rain_alert", "label": "Rain Alert", "enabled": False},
            {"key": "weather_activity_reminders", "label": "Activity Reminders", "enabled": True},
            {"key": "weather_attendance_updates", "label": "Attendance Updates", "enabled": True}]},
        {"categoryId": "promotional", "name": "Promotional", "preferences": [
            {"key": "promotional_offers", "label": "Promotional Offers", "enabled": False}]},
    ],
}
LANGUAGE = {"selectedLanguage": "te", "languages": [
    {"code": "en", "name": "English", "nativeName": "English"}, {"code": "hi", "name": "Hindi", "nativeName": "हिन्दी"},
    {"code": "te", "name": "Telugu", "nativeName": "తెలుగు"}, {"code": "ta", "name": "Tamil", "nativeName": "தமிழ்"}]}
TWO_FACTOR = {"status": "ENABLED", "method": "MOBILE_OTP", "availableMethods": ["MOBILE_OTP", "EMAIL_OTP"], "lastLoginAt": "2026-12-01T05:30:00+00:00",
              "trustedDevices": [
                  {"deviceId": "sess-1111", "name": "Chrome on Windows", "isCurrentDevice": True, "lastLoginAt": "2026-12-01T05:30:00+00:00"},
                  {"deviceId": "sess-2222", "name": "Safari on iPhone", "isCurrentDevice": False, "lastLoginAt": "2026-10-20T09:00:00+00:00"}]}
SESSIONS = [
    {"session_id": "sess-1111", "device": "Chrome on Windows", "location": "Hyderabad", "ip_address": "49.205.10.20",
     "created_at": "2026-12-01T05:30:00+00:00", "last_seen_at": "2026-12-01T06:00:00+00:00", "is_current": True},
    {"session_id": "sess-2222", "device": "Safari on iPhone", "location": "Unknown location", "ip_address": "106.51.7.8",
     "created_at": "2026-10-20T09:00:00+00:00", "last_seen_at": "2026-10-25T09:00:00+00:00", "is_current": False},
    {"session_id": "sess-3333", "device": "Chrome on Windows", "location": "Pune", "ip_address": "103.1.2.3",
     "created_at": "2026-11-28T09:00:00+00:00", "last_seen_at": "2026-11-29T09:00:00+00:00", "is_current": False},
]
INVENTORY = {"preferences": {"low_stock_alerts": True, "critical_stock_alerts": True, "expired_stock_alerts": False,
                             "overstock_alerts": True, "out_of_stock_alerts": False}}
LEGAL = {
    "privacy_policy": {"type": "PRIVACY_POLICY", "title": "Privacy Policy", "url": "https://azappwbuat01.example.net/api/v1/legal/privacy_policy/view",
                       "version": "2.1", "effective_date": "2026-09-01"},
    "terms_conditions": {"type": "TERMS_CONDITIONS", "title": "Terms & Conditions", "url": "https://azappwbuat01.example.net/api/v1/legal/terms_conditions/view",
                         "version": None, "effective_date": None},
}


def backend(request: httpx.Request) -> httpx.Response:
    path = request.url.path

    def ok(data):
        return httpx.Response(200, json={"data": data})

    if path.endswith("/settings/notifications"):
        return ok(NOTIFICATIONS)
    if path.endswith("/settings/language"):
        return ok(LANGUAGE)
    if path.endswith("/settings/2fa"):
        return ok(TWO_FACTOR)
    if path.endswith("/settings/inventory-preferences"):
        return ok(INVENTORY)
    if path.endswith("/auth/sessions"):
        return ok(SESSIONS)
    if "/legal/" in path:
        doc = LEGAL.get(path.rsplit("/", 1)[1])
        return ok(doc) if doc else httpx.Response(404, json={"detail": "No published document found."})
    return httpx.Response(404, json={"detail": f"fixture has no route {path}"})
