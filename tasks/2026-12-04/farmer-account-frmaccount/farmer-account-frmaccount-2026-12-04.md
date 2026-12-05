# Farmer account (frmaccount), 2026-12-04

Module code: the farmer portal has eight menu codes (`FMR001` to `FMR008`, list in `auth_service/service.py`) but nothing in the backend, UI or docs ties them to screens, and the farmer tools are locked by role (`@farmer_tool(roles=("Farmer",))`), not by module. So the folder uses `frm` + the module name. One file covers the whole module (cart, wishlist, coupons, notifications, rewards and referral, support, QR scans).

## 1. Goal and scope

Finish the 11 farmer account tools so a farmer's likely questions are answered with ready-made figures: cart total, lines and savings; wishlist count and value; coupons usable now, expiring soon and their value; unread notifications by source; points balances; ticket counts by status, age and resolution time; QR scans genuine vs duplicate vs blacklisted. Three totals tools were added (notifications, support, QR scans) because their routes are paged.

In scope: reads. Out of scope: every write (cart, wishlist, coupon apply, referral apply, mark-read, ticket raise/reply/escalate/photo upload), the ticket WebSocket (does not check ticket access), `/support/tickets/targets` (feeds the raise form), `/referral/members/me` (lists the people the farmer referred, with their email and mobile), influencer-only and admin-only routes.

Code: `ai-layer/tools/farmer/account/tools.py` (tools), `farmer_account_metrics.py` (fields and arithmetic), `farmer_account_totals.py` (page readers). Support reuses `tools/partner/support/metrics.py` and `partner/support/tools.py`. Tests: `ai-layer/tests/tools/farmer/test_farmer_account.py` with `tests/fixtures/farmer/account.py`.

## 2. Base endpoint

`{BASE}/api/v1/...` with `Authorization: Bearer <farmer token>`. Mounts: `/cart`, `/wishlist`, `/notifications`, `/referral`, `/products/qr`, `/support/tickets`, `/support` (contact). Every route is keyed to the caller's own user id by the backend; the tools send no user id.

## 3. Backend endpoints of the module

| Screen / use | Route | Status |
|---|---|---|
| Cart | `GET /cart/` | Tool `get_my_farmer_cart` |
| Cart | `GET /cart/coupons` (source=LOYALTY only for a farmer) | Tool `list_my_farmer_coupons` |
| Cart | `GET /cart/loyalty-tiers`, `GET /cart/coupon-usage-history/me`, `GET /cart/validate-points`, `GET /cart/retailers/{sku_id}` | Todo (tier, coupon history), skipped (validate-points is a calculator; retailers per product is the catalogue tool) |
| Cart | `POST/PUT/DELETE /cart/items...`, `apply-coupon`, `apply-referral`, `apply-points`, `apply-loyalty-points`, `remove-*` | Skipped (writes) |
| Wishlist | `GET /wishlist/` (sort_by, stock) | Tool `get_my_farmer_wishlist` |
| Wishlist | `POST /wishlist/share`, `POST /wishlist/item`, `GET /wishlist/shared/{token}` | Skipped (writes, public link) |
| Notifications | `GET /notifications/` | Tools `list_my_farmer_notifications`, `get_my_farmer_notification_totals` |
| Notifications | `GET /notifications/unread-count` | Tool (cross-check inside `get_my_farmer_notification_totals`) |
| Notifications | `PATCH /notifications/{source}/{id}/read` | Skipped (write) |
| Rewards | `GET /referral/me`, `/referral/summary/me`, `/referral/wallet-summary` | Tools `get_my_farmer_referral_code`, `..._referral_summary`, `..._reward_points` |
| Rewards | `GET /referral/members/me`, `/history/me`, `/usage-history/me` | Todo (members carry email and mobile: names and counts only if added; history and usage history are a possible tool) |
| Rewards | `POST /referral/...`, `PUT /referral/settings` | Skipped (writes, Super Admin) |
| Support | `GET /support/tickets/` | Tools `list_my_farmer_support_tickets`, `get_my_farmer_support_totals` |
| Support | `GET /support/tickets/{id}`, `/lookups`, `/support/contact` | Tools `get_my_farmer_support_ticket`, `get_farmer_support_lookups`, `get_farmer_support_contact` |
| Support | `GET /support/tickets/dashboard` | Not used: the totals tool reads every ticket (the dashboard misses two statuses) |
| Support | `GET /support/tickets/targets`, WebSocket, `POST` raise/comment/escalate/status/assign/upload | Skipped |
| QR | `GET /products/qr/my-scans` | Tools `list_my_farmer_qr_scans`, `get_my_farmer_qr_scan_totals` |

## 4. Tools before the rework (11, all `@farmer_tool`)

| Tool | Endpoint | Problem |
|---|---|---|
| `get_my_farmer_cart` | `/cart/` | Raw response: userId, orgId, farmerId, cart row (17 fields), 24 fields a line, nested snapshot; no totals computed |
| `get_my_farmer_wishlist` | `/wishlist/` | 31 fields a row; description said "one page" but the route is not paged |
| `list_my_farmer_coupons` | `/cart/coupons` | status help said ACTIVE/USED/EXPIRED, which the loyalty service does not know (ISSUED, CLAIMED, REDEEMED, LOCKED, EXPIRED); no usable-now figure |
| `list_my_farmer_notifications` | `/notifications/` | Backend default 10 rows; no unread count by source; message returned raw |
| `get_my_farmer_referral_code`, `..._referral_summary`, `..._reward_points` | `/referral/...` | User ids and loyalty member/program ids returned; wallet not summed |
| `list_my_farmer_support_tickets` | `/support/tickets/` | 30 fields a row including raised_by_* (the farmer himself), the whole comment thread and escalations; ids only for filters |
| `get_my_farmer_support_ticket` | `/support/tickets/{id}` | Whole thread with user ids, can_edit, free text unmasked |
| `get_farmer_support_lookups` | `/support/tickets/lookups` | Also returned resolution types and help topics (create-form data) |
| `get_farmer_support_contact` | `/support/contact` | Raw (nested keys the model could miss) |
| `list_my_farmer_qr_scans` | `/products/qr/my-scans` | Backend default 20 rows; raw rows with scanner id, street address, QR ids, whole catalogue product |

## 5. Tool by tool

Common to all: names and ids are never returned unless needed to call another tool; no phone, email, PAN, GST, OTP or PIN is kept. Rows are cut to 100 by the trimmer, so where a route is not paged the totals are computed before the cut (cart, wishlist, coupons).

### get_my_farmer_cart
- **Endpoint and inputs**: `GET /cart/`, no inputs.
- **Total fields from the backend**: top level 6 (cart, items, total, priceChanges, appliedCoupon, billDetails); `cart` 17; each line 24 (+ `wishlisted`, + the nested `productSnapshot` of 8); `billDetails` 9; `priceChanges` row 5; `appliedCoupon` about 17.
- **Kept**: per line `name`, `brand_name`, `uom_name` (from the snapshot), `quantity`, `unit_price`, `final_price`, `discount_percent`, `line_total`, `gst_percentage`, `points_applied`, `wishlisted`; `bill` (all 9 of billDetails, renamed); `coupon` (code, name, type, value, you_saved); `price_changes` (name, old, new); `summary`.
- **Removed (not added)**: internal ids (cartItemId, cartId, skuId, packSizeId, parentId, redemptionRequestId, retailerPriceMappingId, dealerPriceMappingId, uomId); retailerId, dealerId (ids only, see FA1); the `cart` row (userId, orgType, orgId, farmerId, status, couponSource, autoCouponDismissed, pointsDismissed and amounts that billDetails repeats); imageUrl; totalAmount (gross, = unit x quantity), adjustedLineTotal (= line total less points), discountAmount (per-unit, line_saving covers it); the snapshot (flattened); applied coupon's campaignId, partnerCode, validity.
- **Added after processing**: `line_saving` ((list price - final price) x quantity); `summary.lines`, `total_quantity`, `net_payable`, `you_save`, `coupon_code`, `is_empty`, `lines_repriced`; `price_changes[].change` (new - old).
- **Result in numbers**: line 12 kept (1 added) of 24; bill 9 of 9; whole answer 6 blocks against 6 backend blocks plus a 17-field cart row dropped.
- **Notes and open points**: the cart route reprices and writes on every read (FA4). No retailer name on a cart line (FA1).

### get_my_farmer_wishlist
- **Endpoint and inputs**: `GET /wishlist/`; new inputs `stock` (all, in_stock, out_of_stock) and `sort_by` (newest, oldest, price_asc, price_desc, name_asc), both backend inputs.
- **Total fields from the backend**: 31 a row; the route returns every row (not paged).
- **Kept**: `name`, `brandName`, `packSizeLabel`, `uomName`, `unitPrice`, `finalPrice`, `retailerName`, `inStock`, `isCart`, `cartQuantity`, `addedAt`.
- **Removed (not added)**: ids (wishlistId, skuId, packSizeId, retailerId, savedRetailerId, dealerId, savedDealerId, retailerPriceMappingId, dealerPriceMappingId, uomId, priceUomId, salesUomId, unitPackUomId); imageUrl; dealerName (only for unverified FPO); price-unit labels (pricePer, priceUomName, unitPackPrice); `rating` (always null); `wishlisted` (always true).
- **Added after processing**: row `added_on`, `days_on_wishlist`, `discount_percent`; note `wishlist_totals` (products, in_stock, out_of_stock, already_in_cart, on_discount, total_price of one unit of each).
- **Result in numbers**: 11 kept + 3 added = 14 of 31.
- **Notes**: totals are exact because the route returns everything; the old "one page" claim was wrong.

### list_my_farmer_coupons
- **Endpoint and inputs**: `GET /cart/coupons`; `status` stays but now means usable/active, used, expired, or a backend status (CLAIMED, LOCKED...). The tool asks the backend for all and filters here so the totals cover everything. Not exposed: `source` (LOCAL is admin only).
- **Total fields from the backend**: 17 a row.
- **Kept**: `couponCode`, `campaignName`, `couponType`, `couponValue`, `minOrderValue`, `status`, `validFrom`, `validUntil`, `redeemedAt`, `redemptionValue`, `partnerName`.
- **Removed (not added)**: campaignId, partnerCode, orderId (ids); issuedSource, issuedAt; `source` (always LOYALTY).
- **Added after processing**: row `value_label` ("10% off", "Rs 100 off"), `is_usable_now` (ISSUED or CLAIMED, started, not past its end date), `is_expired` (EXPIRED, or the end date passed), `days_to_expiry`, `expires_soon` (within 7 days); note `coupon_totals` (coupons, usable_now, expiring_within_7_days, used, expired, value_flat_usable, usable_by_partner, next_to_expire, saved_with_used_coupons).
- **Result in numbers**: 11 kept + 5 added = 16 of 17.
- **Notes**: value_flat_usable adds only rupee coupons; a percent coupon has no rupee value until it is used on an order. FA2.

### list_my_farmer_notifications
- **Endpoint and inputs**: `GET /notifications/`; inputs `is_read`, `source` (upper-cased), `skip`, `limit` (25 when not given; the backend default is 10).
- **Total fields from the backend**: 7 a row.
- **Kept**: `source`, `type`, `title`, `message` (masked and cut to 300 characters), `is_read`, `created_at`.
- **Removed (not added)**: `notification_id` (no mark-read tool).
- **Added after processing**: `created_on`, `age_days`; note `page_totals` (this page only: shown, unread, by source).
- **Result in numbers**: 6 kept + 2 added = 8 of 7 (the message is rewritten, not added).

### get_my_farmer_notification_totals (new)
- **Reason**: "how many unread, and which source" cannot be answered from a page of 25.
- **Endpoint and inputs**: reads every page of `GET /notifications/` (100 a page, cap 20 pages = 2,000), plus `GET /notifications/unread-count`; inputs `source`, `date_from`, `date_to`.
- **Kept / added**: notifications, unread, read, unread_pct, by_source (total and unread each), unread_by_source, by_type (top 10), received_today, received_last_7_days, newest_days_ago, oldest_unread_days, `unread_count_backend` and `unread_matches` (cross-check, only without filters).
- **Notes**: `note.scan` says how many were read of how many and warns when the cap is hit.

### get_my_farmer_referral_code
- **Endpoint**: `GET /referral/me`. **Backend fields**: 6. **Kept**: `referral_code`, `share_message`, three points fields. **Removed**: `user_id`. **Added**: `has_code`, `points_check` (earned - used = available). 5 kept + 2 added.

### get_my_farmer_referral_summary
- **Endpoint**: `GET /referral/summary/me`. **Backend fields**: 8. **Kept**: referral_code, three points fields, member_count, pending_referrals, awarded_referrals. **Removed**: `user_id`. **Added**: `not_yet_awarded` (members - awarded), `awarded_pct`, `points_check`. 7 kept + 3 added = 10.

### get_my_farmer_reward_points
- **Endpoint**: `GET /referral/wallet-summary`. **Backend fields**: top level 6; `loyalty` 4; `referral` 7; each loyalty member 13.
- **Kept**: `loyalty` (4 of 4), `referral` (7 of 7), `total_reward_points`, per member `partner_name`, `program_name`, `program_status`, `member_status`, `member_type` and the four point fields (9 of 13).
- **Removed (not added)**: `dealer_id`, `referral_user_id` (the user's own id); per member member_id, program_id, partner_code, current_tier_id.
- **Added after processing**: `summary` (loyalty_available, referral_available, total_available, loyalty_locked, total_earned_ever, total_used_ever, partners, total_matches).
- **Notes**: FA5, FA12.

### list_my_farmer_support_tickets
- **Endpoint and inputs**: `GET /support/tickets/` (the farmer sees only tickets raised by self). New inputs: `status`, `priority`, `category` by name, `open_only`, `older_than_days`; the old `status_id`, `priority_id`, `category_id` stay. Default 25 rows. `open_only` and `older_than_days` read every ticket (cap 2,000) and filter here, so the total is exact. Names are turned into ids with the lookups route (partner helper `_resolve`).
- **Total fields from the backend**: 30 a row (comments and escalations are nested lists).
- **Kept (12)**: `ticket_id` (needed for the detail tool), `ticket_number`, `subject`, `status_id`, `status_label`, `resolution_type_name`, `assigned_role`, `assigned_name`, `created_at`, `updated_at`, `resolved_at`, `closed_at`.
- **Removed (not added)**: `description` (text; only its length is kept), `raised_by_org_type`, `raised_by_org_id`, `raised_by_name`, `raised_by_code`, `raised_by_user_name` (the farmer himself; the user name can be an object with an email), `attachment_url`, `category_id`, `priority_id` (replaced by names), `resolution_type_id`, `resolution_notes`, `help_topic_id`, `assigned_org_id`, `assigned_code`, `assigned_user_name` (a person), `freescout_conversation_id`, `comments`, `escalations` (counted).
- **Added after processing (11)**: `category`, `priority` (names), `is_open`, `age_days`, `days_to_resolve`, `days_since_update`, `comment_count`, `last_comment_on`, `escalation_count`, `description_length`, `has_attachment`; note `page_totals`.
- **Result in numbers**: 12 kept + 11 added = 23 of 30, and 30 to 23 fields with no personal field.

### get_my_farmer_support_ticket
- **Endpoint and inputs**: `GET /support/tickets/{ticket_id}`, input `ticket_id`.
- **Total fields**: 30 plus comments (8 each) and escalations (5 each).
- **Kept**: the 12 list fields plus `description`, `resolution_notes` (both masked with `support_metrics.clean_text`: emails, phones, PAN, GST, Aadhaar, grouped digit runs; cut to 600/400 characters), `comments` (`message` masked and cut, `commented_by_org_type`, `created_at`), `escalations` (from_role, to_role, reason masked, escalated_at).
- **Removed**: the list's removed fields, plus per comment comment_id, is_internal_note, commented_by_user_id, commented_by_user_name, can_edit; escalation_id.
- **Added**: the 11 list figures plus `first_response_hours`, `last_comment_by`, `text_shortened`.

### get_farmer_support_lookups
- **Endpoint**: `GET /support/tickets/lookups`. **Kept**: `categories`, `priorities`, `statuses` (id, name) and `counts`. **Removed**: `resolution_types`, `help_topics` (raise-form data; the resolution type name is already on a ticket).

### get_farmer_support_contact
- **Endpoint**: `GET /support/contact` (public, no login needed). **Kept**: `customer_care_number`, `customer_care_hours`, `support_email`, `email_response_time`, `businessHours` and added `open_now`, `today_hours` (India time). This is the company's care line, not a person: its purpose is unchanged. The care phone is deliberately returned under a key the trimmer does not mask (it is public company contact). No farmer or ticket data is on the route.

### get_my_farmer_support_totals (new)
- **Reason**: ticket counts, ages and resolution time need every ticket.
- **Endpoint and inputs**: every page of `GET /support/tickets/` (cap 20 pages); `date_from`, `date_to`, `status`, `priority`, `category`.
- **Output**: partner `summarise_tickets` (counts, open by age, unassigned, older than 7 days, no update for 7 days, oldest, resolution average/fastest/slowest, first response, by status/priority/category/month) with `top_raisers` and `open_by_assignee` removed (the farmer is the only raiser; the handler's staff names stay out).

### list_my_farmer_qr_scans
- **Endpoint and inputs**: `GET /products/qr/my-scans`; `status` accepts genuine, duplicate, blacklisted (comma list) or the backend words; `page`; `page_size` (25 when not given, the backend default is 20). Not exposed: `partner_code` override.
- **Total fields from the backend**: 21 a scan (scanId, qrCodeValue, verificationStatus, verificationMessage, scannedAt, scannedByType, scannedById, scanCity, scanState, scanDistrict, scanAddress, isSuspicious, alertTriggered, alertType, qrId, productId, batchId, serialNumber, qrStatus, expiryDate, product) and a `product` object of about 20 catalogue fields plus what the label itself says.
- **Kept (17 flat fields)**: `scan_result`, `verification_status`, `message` (masked, 200 characters), `product_name`, `product_code`, `batch`, `serial_number`, `scanned_at`, `scanned_on`, `days_ago`, `city`, `state`, `is_suspicious`, `alert_triggered`, `expiry_date`, `product_expired`, `qr_code` (cut to 80 characters).
- **Removed (not added)**: scanId, qrId, productId, scannedById, scannedByType (ids and the farmer himself); scanAddress, scanDistrict (street-level location); alertType; qrStatus; the whole catalogue product (composition, formulation, pack sizes, images, brochure, registration, usage text); the response wrapper (scannerId, statuses, partnerCode).
- **Added after processing**: `scan_result` (Genuine, Duplicate, Blacklisted), `scanned_on`, `days_ago`, `product_expired`; note `page_totals`, `paging`.
- **Result in numbers**: 17 flat fields (4 added) against 21 + the product object.

### get_my_farmer_qr_scan_totals (new)
- **Reason**: "how many of my scans were genuine" needs all pages.
- **Endpoint and inputs**: every page of `GET /products/qr/my-scans` (100 a page, cap 20 pages = 2,000 scans), plus one count call per result (page size 1) for `exact_by_result` (not affected by the cap); inputs `date_from`, `date_to` (then the exact counts are left out).
- **Output**: scans, by_result, genuine_pct, problem_scans (duplicate + blacklisted), suspicious, alerts_triggered, expired_product_scans, distinct_products, distinct_codes, codes_scanned_more_than_once, by_product (top 10, with the result split), by_month, scans_last_30_days, first and last scan.
- **Notes**: `note.scan` warns when the cap is hit. FA7.

## 6. New tools

`get_my_farmer_notification_totals`, `get_my_farmer_support_totals`, `get_my_farmer_qr_scan_totals` (entries above). Cart, wishlist, coupons and points need no totals tool: their routes return everything, so the totals are computed inside the tool.

## 7. Questions (Tool, Compute, Combine, Gap)

| Group | Question | Tool | Kind | Offline check |
|---|---|---|---|---|
| Cart | What is in my cart? | get_my_farmer_cart | Tool | ok |
| Cart | How much is my cart / how much do I pay? | get_my_farmer_cart (`summary.net_payable`) | Compute | ok (3400.5) |
| Cart | How much am I saving? | `summary.you_save`, `bill.total_savings` | Compute | ok (260) |
| Cart | How many items / how many units? | `summary.lines`, `total_quantity` | Compute | ok (3 / 6) |
| Cart | Did any price change? | `price_changes` | Tool | ok |
| Cart | Which shop is my cart from? | none | Gap (FA1: ids only) | |
| Wishlist | What did I save? How many? | get_my_farmer_wishlist, `wishlist_totals.products` | Compute | ok |
| Wishlist | What would it cost to buy everything saved? Which are out of stock? On discount? Already in the cart? | `wishlist_totals`, `stock=out_of_stock` | Compute | ok |
| Coupons | Do I have coupons? Which can I use now? | list_my_farmer_coupons, `is_usable_now` | Compute | ok |
| Coupons | Which coupon expires soon / when? | `expires_soon`, `next_to_expire` | Compute | ok |
| Coupons | How much can my coupons save? | `value_flat_usable` | Compute (rupee coupons only; percent has no fixed value) | ok |
| Coupons | Which coupons did I use? How much did I save with them? | `status=used`, `saved_with_used_coupons` | Compute | ok |
| Coupons | Coupon history across orders | none | Gap (`/cart/coupon-usage-history/me` not wrapped) | |
| Notifications | Any new notifications? Show my unread | list_my_farmer_notifications (`is_read=false`) | Tool | ok |
| Notifications | How many unread, by order/activity/campaign/indent? | get_my_farmer_notification_totals | Compute | ok (matches plain count and the backend's unread count) |
| Notifications | Anything this week? What has waited longest? | same totals | Compute | ok |
| Rewards | How many reward points do I have? Locked? | get_my_farmer_reward_points `summary` | Compute | ok (250) |
| Rewards | Points per partner programme | `loyalty_members` | Tool | ok |
| Rewards | My referral code / how do I invite? | get_my_farmer_referral_code | Tool | ok |
| Rewards | How many people did I refer? Awarded? Pending? | get_my_farmer_referral_summary | Compute | ok (5, 3, 2) |
| Rewards | Who did I refer? Points history? | none | Gap (members carry email and mobile; history routes not wrapped) | |
| Support | Status of my ticket? My open complaints? | list_my_farmer_support_tickets (`open_only`) | Tool | ok |
| Support | How many tickets are open / resolved? How old is the oldest? Open more than a week? | get_my_farmer_support_totals | Compute | ok |
| Support | Average time to resolve? First reply time? | totals, `get_my_farmer_support_ticket` | Compute | ok (2.5 days) |
| Support | What did support reply? | get_my_farmer_support_ticket | Tool | ok (text masked) |
| Support | Which category/priority are my tickets? | list/totals by name | Compute | ok |
| Support | How do I contact support? Is it open now? | get_farmer_support_contact | Compute | ok |
| QR | Was the product I scanned genuine? | list_my_farmer_qr_scans | Tool | ok |
| QR | How many scans genuine / duplicate / blacklisted? | get_my_farmer_qr_scan_totals | Compute | ok (230 scans over 3 pages equal the plain count and the backend's own counts) |
| QR | Which product did I scan most? Any expired product? Scanned in the last month? | totals | Compute | ok |
| QR | Scans that came back "expired" | none | Gap (FA7: the route rejects that filter) | |

Check method: `tests/tools/farmer/test_farmer_account.py` runs the real tools against a fake backend (`tests/fixtures/farmer/account.py`) and computes each answer from the made-up data in plain code. 145 tests; every WRONG found was fixed (the first run found that a text or null reply made the shared `scan_orders` raise; `scan_list` now turns that into a plain failure). No Gap is a tool bug.

## 8. Backend fixes (prefix FA)

| Id | Where | Problem | Impact | Status | AI layer today |
|---|---|---|---|---|---|
| FA1 | `cart_service/serializer.py` `cart_item_to_dict` | A cart line carries only `retailerId`; the snapshot has no retailer name (wishlist rows have `retailerName`) | Medium: cannot say which shop a cart line is from | Open | Not shown; gap in the questions |
| FA2 | `cart_service/router.py` `/coupons`, `_list_loyalty_member_coupons` | The status filter goes straight to loyalty (ISSUED, CLAIMED, REDEEMED, LOCKED, EXPIRED); the old tool help named ACTIVE/USED, which match nothing. A coupon past `valid_until` may still read ISSUED (not verified in the loyalty service) | Medium | To verify | Tool asks for all and works status and dates out itself |
| FA3 | `wishlist_service/router.py` `/` | Not paged and no total | Low | Open | Totals computed in the tool; old docs said "one page" |
| FA4 | `cart_service/service.py` `get_cart` | A GET reprices, recalculates and commits | Low | Open | Nothing |
| FA5 | `referral_service/router.py` (all GETs) | Errors come back as `error_response(...)` returned as a dict, so HTTP 200 with `status: false` and `data: null` | Medium: the tool shows `ok: true` with empty data and the reason is lost | Open | Tolerated, not surfaced |
| FA6 | `referral_service/router.py` `/members/me` | Returns every referred person's email and mobile | Medium (privacy) | Open | Route not wrapped |
| FA7 | `qr_contract.py` `scans_by_scanner` | `VERIFIED_EXPIRED` exists in `qr_scans` but the filter refuses it and the default leaves it out, so those scans are neither listed nor counted | Medium: totals miss them | Open | Documented here only |
| FA8 | `support_service/router.py` | `/tickets/dashboard` has no Pending Customer or Reopened bucket (known); list has no search or date filter, 100 rows at most | Low | Open | Totals tool reads every page |
| FA9 | `referral_service/service.py` `get_combined_reward_wallet` | A partner whose loyalty lookup fails is silently left out (`_lookup` returns `[]`), so the balance can be under-reported with no signal | Medium | Open | `summary.total_matches` only checks the sum |
| FA10 | `auth_service/service.py` | Farmer menu codes FMR001-FMR008 are not tied to any module or screen | Low | Open | Module named `frmaccount` |

## 9. Checklist

- [x] Endpoints collected, tools recorded, one entry per tool
- [x] Computed fields in the output; every removed field listed above
- [x] Three totals tools added; paged routes are read to the end, cap and warning in `note.scan`
- [x] Tests: `tests/tools/farmer/test_farmer_account.py` (145), `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` pass
- [ ] `tests/tools/farmer/test_farmer_tools.py::test_farmer_tools_exist` fails (asserts at most 45 farmer tools; the farmer portal now has 47 with the three totals tools added here and the other farmer agents' tools): the lead raises the bound
- [x] `python -c "import tools"` works
- [ ] `TOOLS.md` rows: written to `tools-md-rows.md`, to be merged by the lead
