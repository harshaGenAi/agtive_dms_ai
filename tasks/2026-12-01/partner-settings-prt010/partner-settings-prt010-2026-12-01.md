# Partner settings (PRT010): module file (2026-12-01)

Menu module PRT010 "Settings". Backend: `user_service` and `auth_service` (`/settings/*`, `/auth/sessions`, `/legal/*`). Tools: `ai-layer/tools/partner/settings/tools.py`, helpers `settings_metrics.py`. Tests: `tests/tools/partner/test_partner_settings.py` (19), `tests/tools/partner/test_partner_settings_questions.py` (44 questions, 46 tests), fixture `tests/fixtures/partner/settings.py`. Offline only, no live check.

## 1. Goal and scope

Make every read question about the signed-in user's own account settings answerable (notifications, language, two-step verification, login sessions, legal documents, stock alerts) with the figures worked out, and never let a secret, id or IP address reach the model.

**In scope:** the read routes. **Out of scope:** every write (switch a channel, change language, enable 2FA, end a session, change a password).

## 2. All backend endpoints

| # | Method | Path | Status |
|---|---|---|---|
| 1 | GET | `/settings/notifications` | Tool `get_notification_preferences` |
| 2 | GET | `/settings/language` | Tool `get_language_preference` |
| 3 | GET | `/settings/2fa` | Tool `get_two_factor_settings` |
| 4 | GET | `/auth/sessions` | Tool `list_my_login_sessions` |
| 5 | GET | `/legal/{doc_type}` | Tool `get_legal_document_info` |
| 6 | GET | `/settings/inventory-preferences` | **New tool** `get_inventory_preferences` (had no tool) |
| 7 | all five reads together | | **New tool** `get_my_settings_overview` |
| 8 | PUT, POST, DELETE | settings, 2FA, sessions | Skipped (writes) |

## 3. Tools: before and after

Before: 5 tools. After: the same 5 reworked plus 2 new, **7 in all**. A settings read can arrive as a list, None or empty from the backend; every enrich function and the overview tolerate that and never raise.

## 4. Tool by tool

### 4.1 `get_notification_preferences`

**Total fields: 2** top level (`channels` with 4 switches, `categories`); each category has `categoryId`, `name`, `preferences` (each `key`, `label`, `enabled`).
- **Kept:** `categories` as `name` and `preferences` (`label`, `enabled`).
- **Removed:** `channels` (raw map), `categoryId`, preference `key`. **Why `channels` is dropped:** the trimmer masks any key named `email` as a contact, which turned the email switch (true or false) into the text "True" or blank. See ST1.
- **Added (7):** `channel_settings` (list of `{channel, enabled}`), `enabled_channels`, `disabled_channels`, `notification_types_total`, `notification_types_enabled`, `disabled_notifications` (`Category: label`), `all_on`.

### 4.2 `get_language_preference`

**Total fields: 2** (`selectedLanguage`, `languages` of `code`, `name`, `nativeName`). **Kept:** `selectedLanguage`, `languages` (`code`, `name`). **Removed:** `nativeName` (native script, which can garble in text). **Added (2):** `selected_language_name`, `language_count`.

### 4.3 `get_two_factor_settings`

**Total fields: 5** (`status`, `method`, `availableMethods`, `lastLoginAt`, `trustedDevices` of `deviceId`, `name`, `isCurrentDevice`, `lastLoginAt`). **Kept:** all but `deviceId`. **Removed:** `deviceId` (it is a session id). **Added (4):** `is_enabled`, `device_count`, `other_device_count`, `days_since_last_login`.

### 4.4 `list_my_login_sessions`

**Total fields: 7 per session** (`session_id`, `device`, `location`, `ip_address`, `created_at`, `last_seen_at`, `is_current`). **Kept (5):** `device`, `location`, `created_at`, `last_seen_at`, `is_current`. **Removed (2):** `session_id` (could be used to take over or revoke), `ip_address` (personal data). **Added (3):** `started_days_ago`, `last_seen_days_ago`, `is_stale` (30 days or more). **Note:** `session_totals` (sessions, other_sessions, devices, stale).

### 4.5 `get_legal_document_info`

**Total fields: 5** (`type`, `title`, `url`, `version`, `effective_date`). **Kept:** all 5. **Removed: 0.** **Added (2):** `is_published`, `days_since_effective`.

### 4.6 `get_inventory_preferences` (new)

**Total fields: 1** (`preferences`, a map of 5 stock-alert switches). **Kept:** `preferences`. **Added (3):** `enabled_alerts`, `disabled_alerts`, `all_on`.

### 4.7 `get_my_settings_overview` (new)

Reads the five endpoints in parallel and answers "what are my settings" and "is my account secure": 2FA (on, method, other devices), language, notification channels and kinds on and off, stock alerts, session counts. A part that cannot be read is listed in `unavailable`; if nothing can be read the first failure is returned. Zero sessions counts as zero, not a failure.

## 5. Totals table

| Tool | Backend fields | Kept | Removed | Added | Result |
|---|---|---|---|---|---|
| `get_notification_preferences` | 2 (+ nested) | categories | channels, ids, keys | 7 | 8 |
| `get_language_preference` | 2 | 2 | nativeName | 2 | 4 |
| `get_two_factor_settings` | 5 | 4 | deviceId | 4 | 8 |
| `list_my_login_sessions` | 7 | 5 | 2 | 3 | 8 |
| `get_legal_document_info` | 5 | 5 | 0 | 2 | 7 |
| `get_inventory_preferences` (new) | 1 | 1 | 0 | 3 | 4 |
| `get_my_settings_overview` (new) | 5 reads | - | - | - | one summary |

## 6. Questions and results

44 questions in `tests/tools/partner/test_partner_settings_questions.py`: A notifications (12), B language (5), C two-step verification (8), D sessions (9), E legal, stock alerts, overview (10).

**Result: 37 VALID, 3 PARTIAL, 4 GAP, 0 WRONG.** Partial: B5 native-script language names (left out on purpose), C8 device ids (never shown), D8 IP addresses (never shown). Gaps: A12 turn off a channel, D9 log out other sessions, E9 change password, E10 organisation profile settings (no such partner route). The email-switch bug was found and fixed while writing the tests (see ST1).

## 7. Backend problems and fixes for later

| Id | Problem | Why it matters | Suggested fix |
|---|---|---|---|
| ST1 | **High (shared file, not backend).** `app/core/trimmer.py` masks only keys named exactly `mobile`, `email`, `phone`, `contact_number` and replaces the value with text, so a boolean `email` switch becomes "True" or blank | Wrong answers about the email notification channel | Do not touch boolean values; also mask keys that end in mobile, phone or email |
| ST2 | A trusted device id is a session id, and sessions carry IP addresses | Ids and IPs must not reach the model | Return a separate device id; leave out the IP for the portal |
| ST3 | `GET /settings/inventory-preferences` had no tool | A gap | Done: new tool |
| ST4 | No partner organisation-settings route exists | The portal has none to read | Add one if it is wanted |
| ST5 | `/legal/{doc}` returns 404 until a document is published, and `version` and `effective_date` are None before the first publish | A missing document looks like an error | Return an empty record |

## 8. Shared-file needs

`app/core/trimmer.py`: see ST1 (not touched; the tool works around it by dropping the raw `channels` map).
