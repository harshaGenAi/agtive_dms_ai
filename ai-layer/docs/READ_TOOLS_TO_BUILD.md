# Read endpoints with no chat tool yet

Generated from `Endpoint_Reference.docx` data (`final.json`, snapshot 2026-11-24). 179 GET endpoints are marked "Not built yet (read route, no tool written)".
Not listed here: 198 GET endpoints already built, and 244 more that were deliberately left out (111 Loyalty/QR own-auth, 58 admin-only, 43 file/export, 32 unsafe id checks).
Check the access column before building: a route open to "any logged-in user" with a caller-supplied id may expose other tenants' data (see item 4 in OPEN_ISSUES_AND_DECISIONS.md).

## Status (updated)

Built from this list, 12 tools, only reads an end user would ask about and that the backend scopes to the caller:
`list_my_partners`, `list_my_partner_products`, `list_my_returnable_orders`, `get_my_returnable_order` (Dealer);
`list_sub_dealer_parent_products`, `list_sub_dealer_returnable_orders`, `get_sub_dealer_returnable_order` (Sub-Dealer);
`list_retailer_parent_products`, `list_retailer_returnable_orders`, `get_retailer_returnable_order` (Retailer);
`list_categories`, `list_brands` (Partner). Registered tools: 376.

Deliberately NOT built from the Product, Returns, Indent, Order, Credit and Debit Note sections:
- `GET /products/{sku_id}`: "any sku id works", no ownership check. `GET /products`: already covered by the `my-catalog` tools.
- Dropdown and form helpers: uoms, pack sizes, product statuses, category next-id/roots/types, cancellation reasons, `/indents/all-parents`, `my-children`, `child-products`, manual-order customers, credit/debit-note receivers, products and returns, `/returns/warehouses`.
- Admin or QR: catalog and invoice audit logs, counterfeit reports, QR journey and scan history.
- Public or unrelated: weather, nearest retailers, dashboard count.
- Influencer farmer returns: any influencer can target any farmer id.
- `/orders/retailer-parent-orders`: no role guard and unclear scoping. `/orders/invoices/{id}/available-credit-notes`: issuer-side form helper.


## Dealer (48)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /brand-requests` | List brand requests -- own only for a Dealer, all for Super Admin | Any logged-in user (get_current_user); non-reviewer callers need an org_id (else 403) a... |
| `GET /brand-requests/allowed-categories` | Dealer: categories unlocked by their approved licenses | Roles: Dealer, Dealer Admin |
| `GET /brand-requests/approved-brands` | Dealer: brands they're approved to sell (for the product-submission dropdown) | Roles: Dealer, Dealer Admin |
| `GET /brand-requests/rejection-reasons` | Fixed list of coded rejection reasons for the admin dropdown | No authentication: route has no dependency at all (public). |
| `GET /brand-requests/{request_id}` | Get a brand request | Any logged-in user |
| `GET /dealer/approvals/config` | Get workflow step configuration | Any logged-in user |
| `GET /dealer/approvals/pending` | List pending approvals for my role | Any logged-in user |
| `GET /dealer/approvals/sla-dashboard` | All SLA-breached requests | Any logged-in user |
| `GET /dealer/approvals/{request_id}` | Get approval request detail | Any logged-in user |
| `GET /dealer/approvals/{request_id}/history` | Full audit trail for a request | Any logged-in user |
| `GET /dealer/approvals/{request_id}/rejection-detail` | Rejection detail (dealer info + verification timeline) | Any logged-in user |
| `GET /dealer/approvals/{request_id}/workflow-detail` | Full onboarding workflow detail (dealer info + multi-level approval) | Any logged-in user |
| `GET /dealer/parent-mapping-requests/parent-pending` | Pending mapping requests anywhere in my partner network, awaiting my approval (Partner Admin portal) | Only role Partner Admin with org_type PARTNER (_require_partner_admin, else 403); not a... |
| `GET /dealers/applications` | Pending + deleted dealers for applications view | Any logged-in user (get_current_user); no role or org check. |
| `GET /dealers/check-identity` | Onboarding: is this email / mobile / PAN / GST / Aadhaar free? (live duplicate check, login required) | Any logged-in user |
| `GET /dealers/check-license` | Onboarding: is this license number free for this license type? (live duplicate check, login required) | Any logged-in user |
| `GET /dealers/license-types` | List license types (dealer onboarding License Type dropdown) | Any logged-in user |
| `GET /dealers/linkable` | Dealers platform-wide not yet mapped to a partner — for the 'Link Existing Dealer' picker | Any logged-in user (get_current_user); non-Partner callers must supply partner_id (400 ... |
| `GET /dealers/me/entity-default-price` | Dealer/Sub-Dealer: list its own per-product default tier prices | Guard CAN_MAP_CHILD_PRODUCTS (via _entity_mapping_svc): org_type PARTNER, DEALER or SUB... |
| `GET /dealers/territories` | List distinct territories used by this partner's dealers (dropdown) | Any logged-in user |
| `GET /dealers/{dealer_id}/entity-product-mapping` | Dealer/Sub-Dealer: list products mapped to one of its own Sub-Dealers/Retailers | Guard CAN_MAP_CHILD_PRODUCTS (via _entity_mapping_svc): org_type PARTNER, DEALER or SUB... |
| `GET /dealers/{dealer_id}/indents` | Dealer detail — Indent tab (summary + list) | Any logged-in user |
| `GET /dealers/{dealer_id}/mapping` | Dealer detail — Mapping tab (catalogs + territory) | Any logged-in user |
| `GET /dealers/{dealer_id}/mapping-non-partner` | Dealer detail — Mapping tab, Non-Partner Catalog mode (a Sub-Dealer or Retailer's own detail page) | Any logged-in user |
| `GET /dealers/{dealer_id}/mapping-non-partner/{category_id}/products` | Non-Partner Catalog product page — products in a category, for mapping to a Sub-Dealer or Retailer | Any logged-in user |
| `GET /dealers/{dealer_id}/mapping/{category_id}/products` | Dealer catalog product page — products in a category | Any logged-in user |
| `GET /dealers/{dealer_id}/my-catalog-non-partner-products` | Entity's own Catalog Management, Non-Partner Catalog mode — flat product list with optional category filter | Any logged-in user |
| `GET /dealers/{dealer_id}/my-non-partner-catalog` | Entity's own Catalog Management, Non-Partner Catalog mode — category drill-down (categories), only what was actually mapped to it | Any logged-in user |
| `GET /dealers/{dealer_id}/my-non-partner-catalog/{category_id}/products` | Entity's own Catalog Management, Non-Partner Catalog mode — products in a category, restricted to what was mapped to it | Any logged-in user |
| `GET /dealers/{dealer_id}/partner-mappings` | Partners connected to this dealer -- id, name, active status, and a live reachability check of their isolated DB | Super Admin, Platform Admin, Admin, Partner Admin, or a dealer-tier user (DEALER/SUB_DE... |
| `GET /dealers/{dealer_id}/partners/{partner_id}/products` | Products mapped to a dealer, scoped to a specific partner | Any logged-in user |
| `GET /dealers/{dealer_id}/product-stats` | Dealer detail — category-wise product counts, new products per month (dealer's own non-partner catalog only) | Any logged-in user |
| `GET /non-partner-products` | List non-partner product requests -- own only for a Dealer, all for Super Admin / Partner Admin | Any logged-in user. Super Admin, Platform Admin, Admin and Partner Admin see all dealer... |
| `GET /non-partner-products/brand-suggestions` | Autocomplete suggestions for the free-text Brand field | Any logged-in user |
| `GET /non-partner-products/catalog` | Dealer: browse existing Approved products under brands they're approved for, to add without re-typing | Dealer or Dealer Admin role (CAN_SUBMIT_NON_PARTNER_PRODUCT); caller needs org_id. |
| `GET /non-partner-products/{sku_id}` | Get a non-partner product request | Any logged-in user |
| `GET /non-partner-products/{sku_id}/comments` | List comments for a non-partner product request | Any logged-in user |
| `GET /non-partner-products/{sku_id}/history` | Approval history for a non-partner product request | Any logged-in user |
| `GET /public/registration/categories` | Active root categories (for the Licenses section's Category dropdown) | Public, no login, no rate limit. |
| `GET /public/registration/check-identity` | Self-registration: is this email / mobile / PAN / GST / Aadhaar free? (dealer-tier rules) | Public, no login; only a per-IP rate limit (30 per 10 min, rate_limit_identity_check). |
| `GET /public/registration/check-license` | Self-registration: is this license number free for this license type? | Public, no login; only a per-IP rate limit (30 per 10 min, rate_limit_identity_check). |
| `GET /public/registration/check-mobile` | Is this mobile number free to register? (checked on Verify) | Public: no login and no rate limit (unlike check-identity); reveals whether a mobile nu... |
| `GET /public/registration/dealers` | Active dealers under a partner (for the Dealer selection dropdown) | Public, no login, no rate limit; any partner_id works. |
| `GET /public/registration/license-types` | License types (for the Licenses section's License Type dropdown) | Public, no login, no rate limit. |
| `GET /public/registration/partners` | Active partners (for the Partner selection dropdown) | Public, no login, no rate limit. |
| `GET /public/registration/sub-dealers` | Active sub-dealers under a dealer (for the Sub-dealer selection dropdown) | Public, no login, no rate limit; any dealer_id works. |
| `GET /public/registration/track/{application_id}` | Track a self-registration application by public Application ID | Public: no login, no rate limit; anyone who knows an application_id sees the applicant'... |
| `GET /public/registration/upload-limit` | Max file-upload size (MB) for the public registration form | Public: no login, no rate limit; returns the max upload size setting. |

## Admin (Geography, Content, Directory) (23)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /admin/branding` | Public platform branding (name + default language) — no auth required, used for the browser tab title and as the Dealer/End-user i18n fallback before a user's own language preference is known | No login check in the route |
| `GET /admin/build-version` | Lists recorded frontend build versions, with optional search. | Public: no auth dependency on this route; callable without login. Not restricted at all... |
| `GET /admin/build-version/latest` | Gets the most recent active frontend build version, i.e. what is currently deployed. | Public: no auth dependency on this route; callable without login. |
| `GET /admin/country` | List countries | Public: no auth dependency on this route; callable without login. Geography master list... |
| `GET /admin/country/{country_id}` | Get country | Public: no auth dependency on this route; callable without login. |
| `GET /admin/district/{district_id}` | Get district | Public: no auth dependency on this route; callable without login. |
| `GET /admin/geography/reference-tree` | Get geography reference tree | Public: no auth dependency on this route; callable without login. READ_ROLES is defined... |
| `GET /admin/geography/state-summary` | Lists every state with its district, mandal and village counts for the geography reference screen. | Public: no auth dependency on this route; callable without login. READ_ROLES defined bu... |
| `GET /admin/mandal` | List mandals | Public: no auth dependency on this route; callable without login. |
| `GET /admin/mandal/{mandal_id}` | Get mandal | Public: no auth dependency on this route; callable without login. |
| `GET /admin/pincode` | List pincodes | Public: no auth dependency on this route; callable without login. |
| `GET /admin/pincode/{pincode_id}` | Get pincode | Public: no auth dependency on this route; callable without login. |
| `GET /admin/settings/upload-limit` | Read upload size limit | Any logged-in user |
| `GET /admin/state/{state_id}` | Get state | Public: no auth dependency on this route; callable without login. |
| `GET /admin/territory/by-pincode/{code}` | Get territory by pincode | Roles: ASM, Admin, Partner Admin, Platform Admin, Super Admin, TSM |
| `GET /admin/territory/dropdown` | List territories dropdown | Roles: Admin, Dealer, Dealer Admin, Partner Admin, Platform Admin, Retailer Admin, Sub-... |
| `GET /admin/village` | List villages | Public: no auth dependency on this route; callable without login. |
| `GET /admin/village/{village_id}` | Get village | Public: no auth dependency on this route; callable without login. |
| `GET /admin/zone` | List zones | Public: no auth dependency on this route; callable without login. Explicit empty depend... |
| `GET /admin/zone/{zone_id}` | Get zone | Public: no auth dependency on this route; callable without login. Explicit empty depend... |
| `GET /content/engagements/saved` | List saved contents | Any logged-in user |
| `GET /content/faq-categories` | List faq categories | Public: no auth dependency on this route; callable without login. Public reference data. |
| `GET /content/{content_id}/comments` | List comments | Public: no auth dependency on this route; callable without login. Any visitor can read ... |

## Product & Catalogue (21)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /brands` | List brands | Roles via RoleChecker (partner/admin list); Partner org users only see their own partne... |
| `GET /brands/{brand_id}` | Get brand by ID | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Partner, Partner Admin, Platform Adm... |
| `GET /catalog/audit-logs` | Get the audit trail for all catalog changes (Category/Brand/UOM/Status/Pack Size/Product) | Roles: Super Admin, Platform Admin, Admin, Partner Admin, Sub-Dealer Admin, Sub-Dealer,... |
| `GET /categories` | List categories | Roles: ASM, Admin, Dealer, Employee, FARMER, FPO, Farmer, Fpo, Influencer, Partner, Par... |
| `GET /categories/next-id` | Suggest the next free category ID for the Add form | Roles: ASM, Admin, Dealer, Employee, FARMER, FPO, Farmer, Fpo, Influencer, Partner, Par... |
| `GET /categories/roots` | List root-level categories (parent dropdown) | Roles: ASM, Admin, Dealer, Employee, FARMER, FPO, Farmer, Fpo, Influencer, Partner, Par... |
| `GET /categories/types` | List distinct category types (dropdown) | Roles: ASM, Admin, Dealer, Employee, FARMER, FPO, Farmer, Fpo, Influencer, Partner, Par... |
| `GET /categories/{category_id}` | Get category by ID | Roles: ASM, Admin, Dealer, Employee, FARMER, FPO, Farmer, Fpo, Influencer, Partner, Par... |
| `GET /pack-sizes` | List pack sizes | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Partner, Partner Admin, Platform Adm... |
| `GET /product-statuses` | List product statuses | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Partner, Partner Admin, Platform Adm... |
| `GET /products` | List products | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Influencer, Partner, Partner Admin, ... |
| `GET /products/dashboard-count` | Get home dashboard summary | Public (login optional) |
| `GET /products/mobile/nearest-retailers-haversine` | Get nearest retailers using Haversine distance | Public (login optional); a signed-in FPO is shown Dealers instead of Retailers. |
| `GET /products/qr/counterfeit-reports` | List counterfeit reports | Roles Super Admin, Platform Admin, Admin, Partner Admin, Partner, Dealer, Dealer Admin,... |
| `GET /products/qr/counterfeit-reports/{report_id}` | Get a single counterfeit report | Roles: QR_VERIFY_ROLES = the partner/admin role list (Super Admin, Platform Admin, Admi... |
| `GET /products/qr/{qr_code}/journey` | Get the full journey/traceability trail for a product QR code | Roles Super Admin, Platform Admin, Admin, Partner Admin, Partner, Dealer, Dealer Admin,... |
| `GET /products/qr/{qr_code}/scan-history` | Scan history log for a single QR code | Roles Super Admin, Platform Admin, Admin, Partner Admin, Partner, Dealer, Dealer Admin,... |
| `GET /products/weather` | Get current + hourly + 5-day weather forecast | Public (login optional) |
| `GET /products/{sku_id}` | Get product by SKU ID | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Partner, Partner Admin, Platform Adm... |
| `GET /uoms` | List UOMs | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Partner, Partner Admin, Platform Adm... |
| `GET /uoms/{uom_id}` | Get UOM by ID | Roles: ASM, Admin, Dealer, Dealer Admin, Employee, Partner, Partner Admin, Platform Adm... |

## Activity Management (19)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /activities/assignees` | List partner employees eligible to be assigned an activity (dropdown) | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/attendance-statuses` | List attendance statuses (dropdown) | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/categories` | List activity categories (dropdown) | Org types: FARMER, FPO, INFLUENCER, PARTNER; guard says: Only Partner/Farmer/FPO/Influe... |
| `GET /activities/dealer/my-activities/{activity_id}/feedback` | View submitted feedback for a completed event | Org types: DEALER, FARMER, FPO, INFLUENCER, RETAILER, SUB_DEALER; guard says: Only Deal... |
| `GET /activities/dealer/my-activities/{activity_id}/feedback/mobile` | View submitted feedback for a completed event (mobile, per-activity-type answers) | Org types: DEALER, FARMER, FPO, INFLUENCER, RETAILER, SUB_DEALER; guard says: Only Deal... |
| `GET /activities/dealer/my-activities/{activity_id}/feedback/questions` | Get the feedback question set for this event's activity type (mobile) | Org types: DEALER, FARMER, FPO, INFLUENCER, RETAILER, SUB_DEALER; guard says: Only Deal... |
| `GET /activities/dealer/notifications` | List the current user's notifications (Dealer/Sub-Dealer/Retailer/Farmer/Influencer/FPO/Partner) | Org types: FARMER, FPO, INFLUENCER, PARTNER; guard says: Only Dealer/Sub-Dealer/Retaile... |
| `GET /activities/dealer/notifications/unread-count` | Unread notification count (bell badge) | Org types: FARMER, FPO, INFLUENCER, PARTNER; guard says: Only Dealer/Sub-Dealer/Retaile... |
| `GET /activities/dealers` | List dealers eligible to be targeted for an activity (dropdown) | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/demos` | List this partner's Demo activities (dropdown for Harvest Day / Demo linkage) | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/my` | List activities assigned to the current user | Org types: PARTNER; guard says: Only partner users can access this resource (via _requi... |
| `GET /activities/my/summary` | Get summary counts for activities assigned to the current user | Org types: PARTNER; guard says: Only partner users can access this resource (via _requi... |
| `GET /activities/products` | Search the product catalogue (Crop Focus / Demo Products dropdown) | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/territories` | List distinct territories used by this partner's activities (dropdown) | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/{activity_id}/detail/{section}` | Get a singular (one-row) detail section | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/{activity_id}/media` | List an activity's media attachments | Any logged-in user (get_current_user via _media_read_svc, no org check); PARTNER sees o... |
| `GET /activities/{activity_id}/qr-code` | QR code (PNG) for this activity, to display/print at the venue — only valid when qr_checkin_enabled is set | Org type PARTNER with an org_id (any role); other org types get 403. |
| `GET /activities/{activity_id}/sections/{section}` | List rows for a type-specific detail section | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |
| `GET /activities/{activity_id}/target-audience/preview` | Every Dealer/Sub-Dealer/Retailer under this partner, labeled is_target/is_manual for review before submit | Org types: PARTNER; guard says: Only partner users can access this resource (via _svc, ... |

## Returns (7)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /returns/influencer/{farmer_id}/get-return/{return_id}` | Influencer: full detail of a farmer's return | INFLUENCER org type only (_require_influencer); farmer link check only confirms the far... |
| `GET /returns/influencer/{farmer_id}/list-returns` | Influencer: list returns raised on behalf of a farmer | INFLUENCER org type only (_require_influencer); farmer link check only confirms the far... |
| `GET /returns/influencer/{farmer_id}/orders` | Influencer: delivered orders for a farmer — Return 'Select Order ID' picker | INFLUENCER org type only (_require_influencer); farmer link check only confirms the far... |
| `GET /returns/influencer/{farmer_id}/orders/{order_id}` | Influencer: full product list of a farmer's selected order — populates return items | INFLUENCER org type only (_require_influencer); farmer link check only confirms the far... |
| `GET /returns/orders` | Delivered orders for the logged-in dealer — Purchase Return 'Select Order ID' picker (Expired + Damaged), no warehouse required | Any logged-in user |
| `GET /returns/orders/{order_id}` | Get the full product list of a selected order — populates the Expired/Damaged return items | Any logged-in user |
| `GET /returns/warehouses` | Get warehouses assigned to the current entity (scoped to its own tier) | Any logged-in user |

## Indent (6)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /indents/all-parents` | Sub-Dealer: every Dealer; Retailer: every Dealer and Sub-Dealer -- ignores parent mappings | Any logged-in user |
| `GET /indents/child-products` | Dealer/Sub-Dealer: get products I have mapped + priced to one of my own children (for manual order) | Any logged-in user passes the route; handler returns 403 unless org type is DEALER or S... |
| `GET /indents/my-children` | Dealer/Sub-Dealer: get my own direct children (for manual order target picker) | Any logged-in user passes the route; handler returns 403 unless org type is DEALER or S... |
| `GET /indents/my-partners` | Dealer: get list of partners mapped to me | Any logged-in user |
| `GET /indents/parent-products` | Sub-Dealer/Retailer: get products available from a specific dealer/sub-dealer | Any logged-in user passes the route; handler returns 403 unless org type is DEALER, SUB... |
| `GET /indents/partner-products` | Dealer: get products the Partner has actually mapped + priced to it | Any logged-in user |

## Order & Invoice (6)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /orders/cancellation-reasons` | Reasons offered in the cancellation dropdown | Any logged-in active user (get_current_user as route dependency); static list. |
| `GET /orders/invoices/audit-logs` | Partner Admin: audit trail for all financial transactions (invoices, credit notes, debit notes) | Any logged-in user |
| `GET /orders/invoices/{invoice_id}/available-credit-notes` | Issuer: unused credit notes that can pay this invoice | Approver org types only (PARTNER, DEALER, SUB_DEALER) via inline APPROVER_TYPES check, ... |
| `GET /orders/manual-order-customers` | Partner/Dealer/Sub-Dealer: every customer a manual order can be placed for | PARTNER, DEALER, SUB_DEALER or RETAILER only (inline MANUAL_ORDER_SELLER_TYPES check). |
| `GET /orders/manual-order-customers/lookup` | Partner/Dealer/Sub-Dealer/Retailer: is this New Customer's mobile/email already an account? | PARTNER, DEALER, SUB_DEALER or RETAILER only (inline MANUAL_ORDER_SELLER_TYPES check). |
| `GET /orders/retailer-parent-orders` | List orders where parent_type is RETAILER | Any logged-in active user (get_current_user); no role guard. |

## Users (6)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /users/end-users/{type_name}/count-by-org` | Count end users by org | Any logged-in user (get_current_user). |
| `GET /users/me/documents` | List user me documents | Any logged-in user |
| `GET /users/me/documents/{document_id}` | Get user me document | Any logged-in user |
| `GET /users/portal-user` | Get portal users | Any logged-in user (get_current_user). |
| `GET /users/roles` | Get all roles | Any logged-in user |
| `GET /users/user-types/dropdown` | Get user type dropdown | Any logged-in user |

## Campaign, Tiers & Wallet (4)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /campaigns/public/referral/{referral_code}` | Public product/campaign lookup by referral code — sets the attribution cookie | Public, no login (route declares dependencies=[], no guard). |
| `GET /campaigns/referral-links/{referral_link_id}/qr-code` | QR code (PNG) for one of the influencer's own referral links | Org type INFLUENCER only (any role); others get 403. |
| `GET /campaigns/{campaign_id}/qr-code` | QR code (PNG) for a published campaign with qr_applicable=true | Org type PARTNER with an org_id (any role); other org types get 403. |
| `GET /wallet/payout-requests/{payout_request_id}` | Partner-side: single payout request detail | Org types: PARTNER; guard says: Only partner users can access this resource (via _partn... |

## Influencer (4)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /influencer/dashboard/campaigns-dropdown` | Campaigns joined by the influencer, for filter dropdowns | Org types: INFLUENCER; guard says: Only influencer users can access this resource (via ... |
| `GET /influencer/farmers/{farmer_id}` | Full profile of one farmer on this influencer's roster | Org types: INFLUENCER; guard says: This endpoint is only available to Influencer accoun... |
| `GET /influencer/onboarding/dealers` | Influencer onboarding — search registered Dealers for the Referral & Experience Dealer Name | Org types: INFLUENCER; guard says: This endpoint is only available to Influencer accoun... |
| `GET /influencer/onboarding/sub-dealers` | Influencer onboarding — search registered Sub-Dealers for Linked Sub-Dealer | Org types: INFLUENCER; guard says: This endpoint is only available to Influencer accoun... |

## Cart & Coupons (4)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /cart/coupon-usage-history/me` | Coupon usage history me | Any logged-in user |
| `GET /cart/influencer/{farmer_id}` | Get farmer cart for influencer | Org type INFLUENCER only (_require_influencer inline). |
| `GET /cart/loyalty-tiers` | Caller's loyalty tier with each partner, plus progress to the next tier | Any logged-in user. |
| `GET /cart/validate-points` | Validate points | Any logged-in user |

## Auth & Settings (4)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /auth/debug-menu` | Debug menu | Any logged-in user. No role check. |
| `GET /auth/menu` | Get menu | Any logged-in user. No role gate. |
| `GET /auth/reset-password/validate` | Check whether a reset token/link is still valid, without consuming it | No login check in the route |
| `GET /settings/inventory-preferences` | Returns the caller's inventory alert toggles (low, critical, expired, overstock, out-of-stock), defaulting to on. | Any logged-in user. |

## Roles & Permissions (4)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /admin/roles` | List roles | Any logged-in user (get_current_user); scoping is in the service. |
| `GET /admin/roles/actions` | List actions | Any logged-in user |
| `GET /admin/roles/permissions` | List permissions | Any logged-in user |
| `GET /admin/roles/permissions-grid` | Get permissions grid | Any logged-in user |

## Partner (3)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /partners` | List all partners | Any logged-in user |
| `GET /partners/lookup` | Minimal partner list for dropdowns/selectors — partner_id, partner_code, name, user_id only | Any logged-in user |
| `GET /partners/stats` | Partner counts for the stat cards (total / active / inactive / pending / rejected) | Any logged-in active user (get_current_user); no role guard. |

## Inventory & Warehouse (3)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /inventories/my-products` | Get products this logged-in entity can act on -- its own created | Roles: Admin, Dealer, Dealer Admin, Partner Admin, Platform Admin, Retailer, Retailer A... |
| `GET /inventories/warehouses-management/assignments` | List warehouse assignments | Roles: Admin, Dealer, Dealer Admin, Partner Admin, Platform Admin, Retailer, Retailer A... |
| `GET /inventories/warehouses-management/managers/check` | Check whether a Warehouse Manager is free to assign (not already on another warehouse) | Roles: Admin, Dealer, Dealer Admin, Partner Admin, Platform Admin, Retailer, Retailer A... |

## Credit Notes (3)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /credit-notes/products` | Product picker scoped to a receiver -- narrower still if an invoice is given | Any logged-in user |
| `GET /credit-notes/receivers` | Partner/Dealer/Sub-Dealer: list my own children eligible to be credited | Any logged-in user |
| `GET /credit-notes/returns` | Approved returns for a receiver not yet linked to any credit note | Any logged-in user |

## QR Codes (2)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /{service}/{path:path}` | Orchestrate standard forward proxies from gateway router to target microservices. | No login at the gateway: forwards method, query, body and all headers (incl. Authorizat... |
| `GET /q` | Decode a scanned QR verify link into its QR code (short link; path set by QR_VERIFY_PATH, default /q) | Public, no login. Gateway forwards to the QR service /q; needs ?d signed payload (400 i... |

## Referral (2)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /referral/expiring-points` | Get Expiring Referral Points | Any logged-in user (get_current_user); no role check. |
| `GET /referral/usage-history/me` | Get Combined Reward Usage History | Any logged-in user (get_current_user); no role check. |

## Shared (Notifications, Audit Logs, Documents) (2)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /documents/image/{ref}` | Avatar / logo image by short reference (for <img> tags; documents are never served here) | Public, no login. Serves only avatar/logo images, found by an unguessable 12-character ... |
| `GET /notifications/unread-count` | Unread notification count for the current user, across every source | Any logged-in user. |

## Debit Notes (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /debit-notes/receivers` | Partner/Dealer/Sub-Dealer: list my own children eligible to be charged | Any logged-in user |

## Support Tickets (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /support/tickets/targets` | 'Raise a Ticket' target picker -- Farmer/Influencer get Retailers, FPO gets Partners | Any logged-in user |

## Promocodes (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /promotions/status/{code}` | Check MY OWN usage status for a code — no order_subtotal needed, never hard-fails except for an unknown code | Any logged-in user |

## App Config & Legal (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /app-config` | Get app config | Public, no login (documented in module as unauthenticated mobile launch call). |

## Crops (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /crops/categories` | List crop categories | Any logged-in user. |

## Reviews (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /reviews/order-items/{order_item_id}` | Farmer: get my review for an order item, if I've already rated it | Any logged-in user |

## Wishlist (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /wishlist/shared/{token}` | Lets anyone with a share link see a person's shared wishlist products, without logging in. | Public: no login; access is by the unguessable share token (active share, active owner). |

## System (health and root) (1)

| Endpoint | What it returns | Who can call |
|---|---|---|
| `GET /health` | Liveness check for the campaign service. | Public: no login check; unauthenticated health probe. |
