# Sub-dealer settings (SDL006), 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Closest finished module: partner `tasks/2026-12-01/partner-settings-prt010/` (same routes and shapes; its field lists and figures are reused, nothing is copied). Privacy-sensitive: two-step verification, devices, login sessions.

## 1. Goal and scope

The signed-in user's own account settings: notification switches, two-step verification, language, stock alert switches and login sessions, with figures worked out (what is on, what is off, how many devices, which sessions are stale), plus a one-page overview. Every route reads the caller's own account from the login and has no role check, so both Sub-Dealer roles are listed.

In: the two existing tools (reworked) and four new ones. Out (Skipped): all writes (enable or disable 2FA, change method, remove a trusted device, update notification, inventory or language preference, change, reset or forgot password, logout-others), login, OTP, token and logout routes (credentials), `/auth/menu` and `/auth/debug-menu`, `/legal/*` (documents), the organisation profile (`GET /dealers/{id}` returns PAN, Aadhaar and bank details and takes any id, dealer_service/router.py:977, so it is not wrapped). The backend has no sub-dealer org-settings route.

## 2. Base endpoints

`{backend}/api/v1/settings/...` (auth_service `settings_router`) and `{backend}/api/v1/auth/sessions`. Header `Authorization: Bearer <user token>`.

## 3. Backend endpoints of the module

| Method and path | Screen | Status |
|---|---|---|
| GET `/settings/notifications` | Notification settings | Tool `get_sub_dealer_notification_preferences` |
| GET `/settings/2fa` | Two-step verification | Tool `get_sub_dealer_two_factor_settings` |
| GET `/settings/language` | Language | New tool `get_sub_dealer_language_preference` |
| GET `/settings/inventory-preferences` | Stock alert preferences | New tool `get_sub_dealer_inventory_preferences` |
| GET `/auth/sessions` | Active sessions | New tool `list_sub_dealer_login_sessions` |
| (the five above) | All settings | New tool `get_sub_dealer_settings_overview` |
| PATCH/POST under `/settings/*`, `/auth/sessions/logout-others`, password routes | Writes | Skipped |
| `/auth/menu`, `/auth/debug-menu`, `/legal/*` | Menu, documents | Skipped |

## 4. Tools before the rework (2)

| Tool | Endpoint | Problem |
|---|---|---|
| `get_sub_dealer_notification_preferences` | `/settings/notifications` | Raw nested switches, no summary of what is off; the channel map has a key called `email`, which the trimmer turns from true/false into text (blank when false). |
| `get_sub_dealer_two_factor_settings` | `/settings/2fa` | Sent device ids (a trusted device id is a session id); no figures. |

## 5. Tool by tool

### `get_sub_dealer_notification_preferences` (reworked)
- **Endpoint and inputs:** `GET /settings/notifications`; none.
- **Total fields from the backend:** 2 top-level (channels: 4 switches; categories). Per category categoryId, name, preferences; per preference key, label, enabled.
- **Kept:** categories (name, preferences: label, enabled).
- **Removed (not added):** `channels` map (replaced by `channel_settings`, see notes), categoryId, and each preference `key` (internal keys).
- **Added:** `channel_settings` (list of channel and enabled), enabled_channels, disabled_channels, notification_types_total, notification_types_enabled, disabled_notifications ("Category: label"), all_on.
- **Result in numbers:** 1 kept + 7 added.
- **Notes:** the channel switches are re-listed because the trimmer masks any key named `email` as a contact, which turned the toggle into the text "True" or blank.

### `get_sub_dealer_two_factor_settings` (reworked)
- **Endpoint and inputs:** `GET /settings/2fa`; none.
- **Total fields from the backend:** 5 (status, method, availableMethods, lastLoginAt, trustedDevices); per device 4 (deviceId, name, isCurrentDevice, lastLoginAt).
- **Kept:** status, method, availableMethods, lastLoginAt, trustedDevices (name, isCurrentDevice, lastLoginAt).
- **Removed (not added):** deviceId (a session id: internal, and usable as a handle).
- **Added:** is_enabled, device_count, other_device_count, days_since_last_login.
- **Result in numbers:** 5 kept + 4 added, against 5. No code or secret is in the backend answer; none is shown.
- **Notes:** privacy test feeds mobile, email and a masked mobile into the payload and asserts none reaches the output.

### `get_sub_dealer_language_preference` (new)
- **Endpoint:** `GET /settings/language`. **Backend fields:** 2 (selectedLanguage, languages); per language code, name, nativeName.
- **Kept:** selectedLanguage, languages (code, name). **Removed:** nativeName (native-script duplicate of name). **Added:** selected_language_name, language_count.

### `get_sub_dealer_inventory_preferences` (new)
- **Endpoint:** `GET /settings/inventory-preferences`. **Backend fields:** 1 (preferences: five alert switches).
- **Kept:** preferences. **Removed:** none. **Added:** enabled_alerts, disabled_alerts, all_on.

### `list_sub_dealer_login_sessions` (new)
- **Endpoint:** `GET /auth/sessions`. **Backend fields:** 7 per session (session_id, device, location, ip_address, created_at, last_seen_at, is_current).
- **Kept:** device, location, created_at, last_seen_at, is_current. **Removed (not added):** session_id (internal id), ip_address (network identifier).
- **Added:** started_days_ago, last_seen_days_ago, is_stale (not used for 30 days). **Tool note:** `session_totals` (sessions, other_sessions, devices, stale).
- **Notes:** SD-T2 (the ids and IPs are dropped). location may hold a city name; it is kept, a coarse place the user already sees.

### `get_sub_dealer_settings_overview` (new)
- **Endpoints:** the five above, read together. Answer: two_factor (enabled, method, other devices), language (name, code), notifications (channels on and off, types on, total, off), stock_alerts (on, off), sessions (totals), unavailable. A part that could not be read is named in `unavailable`; if nothing reads the first error comes back; an empty session list counts as zero sessions.

## 6. Questions

| Question | Status | Tool |
|---|---|---|
| Is 2FA on for my account? Which method? | Tool | get_sub_dealer_two_factor_settings |
| How many devices are trusted, when did I last log in? | Compute | get_sub_dealer_two_factor_settings (device_count, days_since_last_login) |
| Which notifications do I get / which are off? Is WhatsApp on? | Compute | get_sub_dealer_notification_preferences |
| Which stock alerts are on? | Compute | get_sub_dealer_inventory_preferences |
| What language is my portal in? | Tool | get_sub_dealer_language_preference |
| Where am I logged in, any old sessions? | Compute | list_sub_dealer_login_sessions (is_stale, totals) |
| What are my settings / is my account secure? | Combine | get_sub_dealer_settings_overview |
| Turn 2FA on or off, change language, change a switch, log out other devices, change password | Skipped | writes |
| Show my phone number, email or the one-time code | Skipped | credentials and contacts are never returned |
| My organisation profile, GST, bank details | Skipped | no safe route (SD-T1) |

Offline question check: `tests/tools/sub_dealer/test_sub_dealer_settings.py` (13 tests) runs the real tools against the partner settings fixture (sessions with ids and IPs, devices with ids) plus payloads with a phone and an email added; counts and flags are worked out in plain code and the output is searched for every id, IP, phone and email. All pass, no WRONG.

## 7. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem | What the AI layer does today |
|---|---|---|---|---|
| SD-T1 | High | Open | `GET /dealers/{id}` (the organisation profile) returns PAN, Aadhaar and bank details and, for a non-partner caller, takes any id (dealer_service/router.py:977). | Not wrapped; no sub-dealer profile tool exists. |
| SD-T2 | Low | Open | `/auth/sessions` returns `ip_address` and a session id for each login, and `/settings/2fa` returns the session id as `deviceId`. | Both dropped in the tool. |
| SD-T3 | Low | Open | The notification channel map has a key named `email`; the shared trimmer masks that key name as a contact. | `channel_settings` carries the switches as a list (a trimmer fix is on the handoff list). |
| SD-T4 | Low | Open | No sub-dealer organisation-settings route exists (credit limit, working hours, bank). | None; the tools cover the user's own account only. |

## 8. Checklist

- [x] Endpoints collected; every route confirmed to read only the caller's own account (user id from the login).
- [x] Every tool reworked or added with its entry above (6 tools, was 2).
- [x] Tests: `tests/tools/sub_dealer/test_sub_dealer_settings.py` (13 passing), plus `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` and `tests/tools/sub_dealer/test_sub_dealer_tools.py`.
- [x] `tools-md-rows.md` written (6 rows, real field lists) for the lead to merge into `tools/sub_dealer/TOOLS.md`.
- [x] Backend fixes written (SD-T1 to SD-T4). Privacy: no phone, email, code, device id, session id or IP reaches the output; tests assert it.
- [ ] Live check: not part of the flow. Nothing committed.
