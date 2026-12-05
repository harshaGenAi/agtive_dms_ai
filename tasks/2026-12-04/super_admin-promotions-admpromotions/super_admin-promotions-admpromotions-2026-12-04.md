# Super Admin promotions (AD-R): module file, 2026-12-04

## 1. Goal and scope

Promocode Management: tools keep only the fields a question needs, add worked-out fields (real status today, usage share, uses left) and totals tools read every page. In: list, stats, one promocode, redemptions, plus new totals tools. Out: create, update, delete (writes) and the checkout routes `/validate`, `/status/{code}`, `/{id}/apply` (customer routes, one writes). Backend-fix prefix **AD-R**. Files: `ai-layer/tools/super_admin/promotions/tools.py`, `super_admin_promotions_metrics.py`; tests `tests/tools/super_admin/test_super_admin_promotions.py`, `tests/fixtures/super_admin/promotions.py`.

Scoping: the whole router is `RoleChecker(["Super Admin"])` except the checkout routes. The routes that take a promocode id (a number) are Super Admin only, so no ownership check is needed. The data is platform-wide; privacy: the list sends the ids of the people a private code is for and the ids of staff, neither is exposed; person names and the description are masked for contacts.

## 2. Base endpoint

`{base}/api/v1/promotions`. Header: `Authorization: Bearer <the user's token>`.

## 3. Backend endpoints

| Route | Used by | Status |
|---|---|---|
| GET /promotions/ | admin_list_promocodes, admin_get_promocode_totals | Tool |
| GET /promotions/stats | admin_get_promocode_stats | Tool |
| GET /promotions/{id} | admin_get_promocode | Tool |
| GET /promotions/{id}/usage | admin_get_promocode_usage, admin_get_promocode_usage_totals | Tool |
| POST /promotions/, PUT, DELETE /{id} | none | Skipped (writes) |
| POST /validate, GET /status/{code}, POST /{id}/apply | none | Skipped (checkout; one writes) |

## 4. Tools before the rework (4)

`admin_list_promocodes`, `admin_get_promocode_stats`, `admin_get_promocode`, `admin_get_promocode_usage`: bare pass-throughs. After: 4 reworked + 2 new = **6**.

## 5. Tool by tool

### admin_list_promocodes
- **Endpoint and inputs**: `GET /promotions`; `status`, `visibility`, `discount_type`, `search`, `skip`, `limit` (25 default), `sort_by`, `sort_dir`.
- **Fields from the backend**: 19 per row.
- **Kept (15)**: promocode_id, code, description (masked), discount_type, discount_value, max_discount_cap, min_order_value, valid_from, valid_to, usage_limit_per_user, total_usage_limit, visibility, status, current_usage, created_at.
- **Removed**: eligible_user_ids (people ids, privacy; replaced by a count), created_by, updated_by (staff ids), updated_at (not needed).
- **Added**: `discount_label`, `effective_status` (expired by date, scheduled, exhausted, else stored), `is_live`, `days_left`, `days_to_start`, `uses_left`, `usage_pct`, `is_exhausted`, `lapsed_but_active`, `eligible_user_count`; note `page_totals`.
- **Result**: 15 kept + 10 added vs 19.

### admin_get_promocode_stats
- **Fields from the backend**: 5 (total, active, expired, inactive, draft). All kept. **Added**: four `*_pct` shares and `scope` (stored status, deleted codes included, no end-date check). Note: AD-R1, AD-R2. The tool description sends "how many are active now" to the totals tool.

### admin_get_promocode
Same 19 fields and the same kept, removed and added as the list row (record form).

### admin_get_promocode_usage
- **Endpoint and inputs**: `GET /promotions/{id}/usage`; `promocode_id`, `skip`, `limit` (25 default). Route allows 200; the tool max stays 100.
- **Fields from the backend**: 6 (usage_id, user_id, user_name, order_id, discount_amount_applied, used_at).
- **Kept (4)**: user_name (name only, masked), order_id, discount_amount_applied, used_at. **Removed**: usage_id (row id), user_id (person id).
- **Added**: `used_on`, `days_ago`; note `page_totals` (redemptions, discount applied, people).

## 6. New tools

| Tool | Reason |
|---|---|
| `admin_get_promocode_totals` | the stat route counts stored status including deleted codes and never expires a code; questions "how many are active now", "expiring this week", "most used" need every code. Reads every page of `/promotions`. |
| `admin_get_promocode_usage_totals` | "how much discount did this code give": total, average, biggest, people, orders, last 7 and 30 days, top people (names only), first, last and busiest day. Reads every page of the usage route. |

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| Which promocodes are expired / active now? | Compute | admin_get_promocode_totals, list `effective_status` |
| How many promocodes are live? | Compute | totals `live_now` |
| Which codes expire this week / are near their limit? | Compute | totals `expiring_within_7_days`, `near_usage_limit` |
| Which code is most used? | Compute | totals `most_used` |
| Codes stored active though ended | Compute | totals `lapsed_but_active` |
| What does code X give, minimum order, validity? | Tool | admin_get_promocode |
| Who used code X? | Tool | admin_get_promocode_usage (names only) |
| How much discount did code X give in all? | Compute | admin_get_promocode_usage_totals |
| Which users is a private code for? | Gap | ids only in the backend, hidden; only the count is shown |
| Total discount across all promocodes | Gap | would need every code's usage (a loop); per-code totals only |
| Discount per order for an order | Gap | not in these routes |

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem |
|---|---|---|---|
| AD-R1 | **High** | Open | List, get-by-id, stats and usage do not filter `is_deleted` (promotion_service/repository.py:29-32 `_base_query`, :80, :210 `get_stats`; only `get_by_code` filters). A soft-deleted promocode still appears and is counted, although the router doc says it vanishes from every listing. The tools cannot tell, the row has no deleted flag. |
| AD-R2 | Medium | Open | Nothing sets `status` to `expired` when `valid_to` passes (promotion_service/service.py checks the date only at redemption), so the stats card under-counts expired and over-counts active. Tools work `effective_status` and `lapsed_but_active`. |
| AD-R3 | Medium | Open | `eligible_user_ids` (ids of people a private code is for) is sent in every list row (service.py `_build_response`); only ids, no names, so no tool can say who. Not exposed. |
| AD-R4 | Low | To verify | The tool calls `/promotions` while the route is `/` (needs the redirect to the trailing slash; same as the old tool). |
| AD-R5 | Low | Open | Usage route limit allows 200 while the list allows 100. |

## 9. Checklist

- [x] Fields kept and removed listed; computed fields added.
- [x] Totals read every page (cap and `scan.complete` said, tested over 230 rows).
- [x] 2 new tools, prefixed `admin_`, role gate unchanged.
- [x] No people ids, staff ids, phone or email reach the output (asserted).
- [x] Odd shapes tolerated (48 parametrised cases including bad dates and list-typed fields).
- [x] `tools-md-rows.md` written; TOOLS.md not edited.

## 10. Offline question check

`tests/tools/super_admin/test_super_admin_promotions.py`: 58 tests pass. Expected values worked out from the fixture (effective status by date, usage share, live, lapsed, near-limit, totals over 230 codes, discount sums). One test expectation was my own miscount (live codes 2 not 3), corrected; no tool bug found. Gaps listed in section 7.
