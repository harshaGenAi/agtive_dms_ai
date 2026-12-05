# Super Admin settings (AD-S): module file, 2026-12-04

## 1. Goal and scope

System and app configuration. Tools keep only the fields a question needs, add worked-out fields and never show a secret: only whether something is configured. In: system settings, current, history and one version of the app config, referral settings, audit-log filter lists, plus two new tools. Out: writes (`PUT /admin/settings`, `POST /admin/app-config/publish`, referral update and reset), legal documents, `/admin/stats`, the public branding and upload-limit reads. Backend-fix prefix **AD-S**. Files: `ai-layer/tools/super_admin/settings/tools.py`, `super_admin_settings_metrics.py`; tests `tests/tools/super_admin/test_super_admin_settings.py`, `tests/fixtures/super_admin/settings.py`.

Scoping: `/admin/settings` and `/referral/settings` are Super Admin only; app-config and audit-log filters allow Super Admin, Platform Admin and Admin. Tools are gated to Super Admin. `/audit-logs/filters` takes `actor_user_id` from the model: acceptable because the portal is Super Admin only and the answer is a list of filter values, not log rows.

**Secrets.** The system settings route returns eight plain values and no secret exists in it (admin_service/schemas/admin_schema.py:11). The tool still keeps only those eight names, so a secret added later (SMTP, gateway key, webhook secret) cannot reach the model; tested with `smtp_password` and `gateway_api_key` in the fake reply. The app config is a loose document and is rebuilt into a safe view: support email and phone dropped (`has_support_contact` only), every URL dropped (update links, deep links, icons, endpoint overrides; only `overridden_endpoints` names), free text masked and cut to 300 characters, feature flags reduced to names (a flag whose name looks like a secret is counted in `flags_hidden`, never named; a non-boolean flag is named only).

## 2. Base endpoints

`{base}/api/v1/admin/settings`, `/admin/app-config/*`, `/referral/settings`, `/audit-logs/filters`. Header: `Authorization: Bearer <the user's token>`.

## 3. Backend endpoints

| Route | Used by | Status |
|---|---|---|
| GET /admin/settings | admin_get_system_settings, admin_get_settings_overview | Tool |
| GET /admin/app-config/current | admin_get_current_app_config, overview | Tool |
| GET /admin/app-config/history | admin_list_app_config_history | Tool |
| GET /admin/app-config/{version} | admin_get_app_config_version, admin_compare_app_config_versions | Tool |
| GET /referral/settings | admin_get_referral_settings, overview | Tool |
| GET /audit-logs/filters | admin_get_audit_log_filters | Tool |
| PUT /admin/settings, POST /admin/app-config/publish, PUT /referral/settings, POST /referral/settings/reset | none | Skipped (writes) |
| GET /admin/settings/upload-limit, GET /admin/branding | none | Skipped (already in system settings) |

## 4. Tools before the rework (6)

`admin_get_system_settings`, `admin_get_current_app_config`, `admin_list_app_config_history`, `admin_get_app_config_version`, `admin_get_referral_settings`, `admin_get_audit_log_filters`: pass-throughs; the three app-config tools sent the whole document including support email and phone and the endpoint URLs. After: 6 reworked + 2 new = **8**.

## 5. Tool by tool

### admin_get_system_settings
- **Fields from the backend**: 8. **Kept**: all eight (platform_name masked for contacts). **Removed**: none (nothing else is sent; a whitelist guards the future).
- **Added**: `session_timeout_hours`, `attention` (maintenance on, registration closed).

### admin_get_current_app_config and admin_get_app_config_version
- **Endpoint and inputs**: `GET /admin/app-config/current`; `GET /admin/app-config/{version}` with `version`.
- **Fields from the backend**: 16 top level (config_version, min_supported_config_version, ttl_seconds, maintenance{8}, app_update{ios{4}, android{4}}, whats_new{9}, feature_flags{any}, remote_settings{5}, endpoints_override{3}, localization{2}, is_current, published_by, created_at, updated_at).
- **Kept**: config_version, min_supported_config_version, ttl_seconds, is_current, created_at, updated_at; maintenance (8 fields, title and message masked); per platform minimum_supported_version, minimum_supported_build_number, latest_version; whats_new (show_popup, campaign_id, display_once, min_version_to_show, max_display_count, title, cta_text); remote_settings timeouts and upload limit; localization (supported_locales, force_locale).
- **Removed**: published_by (staff id); update_url (x2), cta_deep_link, items[].icon_url (links); remote_settings.support_email and support_phone (contacts); endpoints_override.base_api_url, cdn_url, websocket_url (URLs); whats_new.items[].description (free text, may hold contacts; headlines kept); raw feature_flags dict (reduced).
- **Added**: `has_update_url` (per platform), `has_support_contact`, `has_endpoint_override`, `overridden_endpoints` (names), `enabled_flags`, `disabled_flags`, `other_flag_names`, `flags_enabled`, `flags_disabled`, `flags_total`, `flags_hidden`, `maintenance_active`, `supported_locale_count`, `whats_new_item_count`, `headlines`, `item_count`, `days_since_published`.
- **Notes**: current answers "nothing published" via the 404. AD-S2.

### admin_list_app_config_history
- **Inputs**: `skip`, `limit` (25 default, max 100).
- **Kept**: config_version, is_current, created_at, min_supported_config_version, ttl_seconds. **Removed**: the whole document (maintenance text, update, whats_new, remote settings, endpoints, locales, published_by, updated_at).
- **Added**: `maintenance_active`, `flags_enabled`, `flags_disabled`, `flags_total`, `ios_min_version`, `android_min_version`, `force_locale`, `days_since_published`, `has_endpoint_override`, `changed_from_previous` (sections changed, flags turned on, turned off, added, removed against the next older row of the page; the oldest row of a page has none); note `page_totals`.

### admin_get_referral_settings
- **Fields from the backend**: 5. **Kept**: referrer_reward_points, referee_reward_points, points_expiry_days, is_active. **Removed**: settings_key (internal).
- **Added**: `points_per_referral`, `rewards_are_zero`, `is_effectively_on` (active and a reward above zero). AD-S1.

### admin_get_audit_log_filters
- **Fields from the backend**: 5 (entity_types, actions, statuses, entity_type_options, action_options). **Kept**: the three plain lists. **Removed**: the two `*_options` lists (value plus label, a repeat).
- **Added**: `entity_type_count`, `action_count`, `status_count`.

## 6. New tools

| Tool | Reason | Endpoints |
|---|---|---|
| `admin_compare_app_config_versions` | "what changed between versions": a safe diff (sections, flags on/off/added/removed, from-to of plain values, endpoint names). Free text and URLs never shown; versions taken in either order. | `/admin/app-config/{version}` twice |
| `admin_get_settings_overview` | one answer for "is anything in maintenance": system settings, referral and live app config together with `attention` and `unavailable` (a part that cannot be read does not fail the rest). | settings, referral, app-config current |

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| Is maintenance mode on? Is registration open? | Tool | admin_get_system_settings (`attention`), overview |
| Session timeout in hours | Compute | `session_timeout_hours` |
| Is the mobile app in maintenance, which services? | Tool | admin_get_current_app_config |
| Which feature flags are on or off? | Compute | enabled_flags, disabled_flags |
| Minimum iOS or Android app version? | Tool | current config, history |
| What app config versions were published, when was a flag turned on? | Compute | admin_list_app_config_history `changed_from_previous` |
| What changed between version 6 and 7? | Combine | admin_compare_app_config_versions |
| How many points does a referral earn, is it on? | Compute | admin_get_referral_settings |
| What kinds of actions are logged? | Tool | admin_get_audit_log_filters |
| Is an SMTP, payment gateway or webhook secret configured? | Gap | no such route; nothing secret is held in these routes (AD-S5) |
| Support email or phone in the app config, update links, API URLs | Skipped | contacts and URLs are never shown; only that they are set |
| Legal documents | Gap | not in this module |

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| AD-S1 | Medium | Open | The referral reset sets both rewards to 0 but leaves `is_active` true (referral_service/router.py:258, service.py:270). The tool adds `is_effectively_on`. |
| AD-S2 | Medium | Open | App-config current, history and version return `support_email`, `support_phone` and the `endpoints_override` URLs to Admin and Platform Admin as well, and `feature_flags`/free text are unvalidated loose dicts (app_config_service/schemas, admin_routers.py:26-47). The tools drop them. |
| AD-S3 | Low | Open | App-config history `limit` has no upper bound (admin_routers.py:38). |
| AD-S4 | Low | Open | `/audit-logs/filters` rejects a non-UUID `actor_user_id` with 422; the tool reports it. |
| AD-S5 | Low | To verify | No route exposes SMTP, gateway or webhook secrets, so the platform has no "is it configured" answer; confirm none are stored elsewhere before adding a tool. |
| AD-S6 | Low | Open | `/admin/app-config/current` answers 404 when nothing is published; the tool shows "Nothing found". |

## 9. Checklist

- [x] Fields kept and removed listed; computed fields added.
- [x] Secrets, URLs, contacts never reach output (tested with planted secrets, links, contacts, secret-named flags).
- [x] 2 new tools, prefixed `admin_`, role gate unchanged.
- [x] Odd shapes tolerated (nested wrong types, strings, lists, None) across all 8 tools.
- [x] `tools-md-rows.md` written; TOOLS.md not edited.

## 10. Offline question check

`tests/tools/super_admin/test_super_admin_settings.py`: 76 tests pass. Expected values worked out from the fixture (hours, flag sets, change between versions in both orders, referral totals, overview attention). One test fixed (it matched the key name `has_update_url`); no tool bug found. Gaps listed in section 7.
