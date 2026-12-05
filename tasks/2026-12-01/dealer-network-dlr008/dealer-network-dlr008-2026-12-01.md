# Dealer network (DLR008), 2026-12-01

Method: `tasks/MODULE_WORKFLOW.md`. Handoff: `tasks/DEALER_PORTAL_HANDOFF.md` (wave 2). Partner counterpart (the partner's whole network, different routes): `tasks/2026-12-01/partner-dealer-network-prt007/`.

## 1. Goal and scope

The dealer's own network: the sub-dealers and retailers directly under it, their onboarding status, the sub-dealer requests made to it, and a summary with the top sub-dealers. Questions such as "how many sub-dealers are pending", "which have waited longest", "how big is my network" are answered with worked-out figures, and a totals tool reads every child.

In: the three existing reads and one new totals tool. Out (Skipped): writes (create, approve, reject a child or request), `GET /dealers/` and `GET /dealers/{id}` (unscoped, full PAN, Aadhaar and bank data), the dealer detail, performance, product-stats and indents routes (caller-supplied dealer id, full dealer record), the territory counts.

## 2. Base endpoint

`{backend}/api/v1/dealers/...` (dealer_service at `/dealers`), header `Authorization: Bearer <user token>`. The dealer's id comes from the login (`{org_id}`, or `parent_dealer_id` on the summary route).

## 3. Backend endpoints of the module

| Method and path | Screen | Status |
|---|---|---|
| GET `/dealers/sub-dealer-summary` | Sub-dealer list with status counts | Tool `list_my_sub_dealers`, `get_my_network_totals` |
| GET `/dealers/{dealer_id}/network-summary` | Associated entities and top sub-dealers | Tool `get_my_network_summary` |
| GET `/dealers/{dealer_id}/sub-dealer-requests` | Sub-dealer Request tab | Tool `list_my_sub_dealer_requests`, `get_my_network_totals` |
| GET `/dealers/`, `/dealers/{id}`, `/{id}/performance`, `/{id}/indents`, `/{id}/product-stats` | Admin dealer detail | Skipped: unscoped or caller-supplied id, full dealer record |

## 4. Tools before the rework

| Tool | Endpoint | Problem |
|---|---|---|
| `list_my_sub_dealers` | `sub-dealer-summary` | Rows carried `primary_contact_mobile` (masked but sent), `primary_contact_email` and a `request_id`; backend page 10; `status` choice "approved" matches nothing (DN1); no way to ask for sub-dealers and retailers together. |
| `get_my_network_summary` | `{id}/network-summary` | No total, rank or share. |
| `list_my_sub_dealer_requests` | `{id}/sub-dealer-requests` | Rows carried `contact_mobile` and `contact_email` (the trimmer masks only keys named exactly `mobile`/`email`, so they went through in full); no age, no filters. |

## 5. Tool by tool

### `list_my_sub_dealers` (reworked)
- **Endpoint and inputs:** `GET /dealers/sub-dealer-summary` (`parent_dealer_id` from the login). Inputs: network_type (Sub-Dealer, Retailer, new `both`), search, status (now active, inactive, pending, rejected, live; the old `approved` is gone), skip, limit (25 when none); new `territory` and `pending_over_days` (read every child and filter here).
- **Total fields from the backend:** 12 per child; the answer also has `total` and `counts`.
- **Kept:** dealer_id, dealer_code, name, network_type, primary_contact_name, territory, status, submitted_at, created_at (9); `counts` (total, pending, active, inactive, rejected) stays in the data.
- **Removed (not added):** primary_contact_mobile, primary_contact_email (contact details); request_id (internal id).
- **Added:** `days_since_onboarded`, `days_pending` (a Pending child: days since submitted, or created if never submitted), `has_territory`.
- **Result in numbers:** 9 kept + 3 added = 12, against 12 from the backend (two contact fields and an id out, three figures in).
- **Tool note:** `page_totals` (children, by status, by tier, by territory, without territory, pending, longest pending) for the page only. With a filter done here, `scan` says how many children were read.
- **Notes:** `counts` follows the search but not the status filter (backend). `submitted_at` is the child's latest approval request.

### `get_my_network_summary` (reworked)
- **Endpoint and inputs:** `GET /dealers/{org_id}/network-summary`. No inputs.
- **Total fields from the backend:** 3 (sub_dealers, retailers, top_sub_dealers); 4 per top row.
- **Kept:** all of them.
- **Removed:** none.
- **Added:** `network_entities` (sub-dealers + retailers), per top row `rank` and `share_of_top_pct`, `top_sales_total`.
- **Result in numbers:** 3 + 3 added at the top, 4 + 2 per top row.
- **Tool note:** `definitions`.
- **Notes:** the retailers counted are those under the dealer's sub-dealers; retailers that report straight to the dealer are not (DN2). The top five are by total purchases, cancelled orders included (DN3). Every status is counted.

### `list_my_sub_dealer_requests` (reworked)
- **Endpoint and inputs:** `GET /dealers/{org_id}/sub-dealer-requests`. New inputs (the backend has none): status, search (requester or business name), older_than_days, pending_only, skip, limit (25 when none).
- **Total fields from the backend:** 9 per request.
- **Kept:** requester_name, business_name, territory, status, remarks, requested_at (6).
- **Removed (not added):** contact_mobile, contact_email (contact details); request_id (internal id).
- **Added:** `is_pending`, `days_since_requested`.
- **Result in numbers:** 6 kept + 2 added = 8, against 9.
- **Tool note:** `page_totals` (requests, pending, by status, oldest pending days).
- **Notes:** the route returns every request in one list with no paging, so the tool reads and filters it all (the total is exact). Nothing in the repo creates rows in this table or decides them (DN4).

## 6. New tools

### `get_my_network_totals` (new)
Reason: "how many sub-dealers are pending", "which territory has most" and "how long has the oldest request waited" need every child and request.
- **Endpoints:** `GET /dealers/sub-dealer-summary` for both tiers, every page (100 a page, at most 20 pages), and `GET /dealers/{org_id}/sub-dealer-requests`. No inputs.
- **Answer:** network {children, by_status, by_network_type, by_tier_and_status, territory {with, without, by_territory}, onboarding {new in 30 and 90 days, by month, latest created}, pending {count, over 30 days, longest, five oldest by name}}, `counts_from_backend`, and requests {count, by status, pending, five oldest waiting, by territory}. If the requests cannot be read the network part is still returned and `requests` says unavailable.
- **Tool note:** `scan` (children read of matching, complete, a warning when the cap cuts it short).

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many sub-dealers / retailers do I have? | Tool | list_my_sub_dealers (counts), get_my_network_totals |
| How big is my network? | Tool | get_my_network_summary |
| Who are my best sub-dealers? | Tool | get_my_network_summary (top, rank, share, growth) |
| Which sub-dealers are pending approval? | Tool | list_my_sub_dealers (status pending) |
| How long has the oldest one waited? | Compute | list_my_sub_dealers (days_pending) / totals |
| Sub-dealers pending more than 30 days | Compute | list_my_sub_dealers (pending_over_days) |
| Sub-dealers in territory X | Compute | list_my_sub_dealers (territory) |
| Which territory has most sub-dealers? | Compute | get_my_network_totals |
| How many joined in the last 30 days / by month? | Compute | get_my_network_totals |
| Who has asked to join my network? | Tool | list_my_sub_dealer_requests |
| Requests waiting more than a week | Compute | list_my_sub_dealer_requests (older_than_days) |
| Find sub-dealer X | Tool | list_my_sub_dealers (search) |
| Which sub-dealers have not ordered lately / owe me money? | Combine | Gap here: orders and invoices modules (list_my_orders direction sold, get_my_invoice_totals by counterparty) |
| Approve or reject a request | Skipped | write |

Offline question check: `tests/tools/dealer/test_dealer_network.py` (8 tests) runs the real tools against a fake backend with six children and three requests; expected figures (days pending, counts by status and territory, new in 30 and 90 days) are worked out in plain code. All pass, no WRONG.

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem | What the AI layer does today |
|---|---|---|---|---|
| DN1 | Medium | Open | `sub-dealer-summary` documents `status = pending | approved | rejected`, but the display status is Active, Inactive, Pending or Rejected and `approved` matches no row (service.py `get_sub_dealer_summary`). | The tool offers active, inactive, pending, rejected and live. |
| DN2 | Medium | Open | `network-summary` counts retailers only under the dealer's sub-dealers, not retailers that report straight to the dealer, while `sub-dealer-summary` with `Retailer` lists those. The two screens can disagree. | The description says so; `get_my_network_totals` counts both tiers from the list. |
| DN3 | Low | Open | The top sub-dealers rank by net amount of all orders including cancelled ones; growth 0.0 means both "no change" and "no orders last month". | Described in the tool note (`definitions`). |
| DN4 | Low | To verify | Nothing in the repo creates or decides a `SubDealerRequest`; the Sub-dealer Request tab may always be empty. | The tool returns what the route gives. |
| DN5 | High | Open | `network-summary`, `sub-dealer-requests` and `sub-dealer-summary` need only a login (`get_current_user`) and take a caller-supplied dealer id, with no check that it is the caller's own org. Any logged-in user can read another dealer's network and the requesters' mobile and email. The tools always send the login's id. | None possible in the tool. Fix: compare the id to the caller's org for non-admin roles. |
| DN6 | Medium | Open | `sub-dealer-requests` returns every request in one list with no paging or filter, and sends `contact_mobile` and `contact_email` in full. | The tool reads, filters and pages the list itself and drops both fields. |
| DN7 | Low | Open | `sub-dealer-summary` searches the child's mobile and email too, and returns them on every row; the status counts follow the search but not the status filter. | Both contact fields dropped; the counts are described. |
| DN8 | Low | Open | The summary route sorts by latest submission in Python after reading all children, then slices: no sort option, no territory filter. | `territory` and `pending_over_days` are done in the tool. |

## 9. Checklist

- [x] Endpoints collected and sorted.
- [x] Every tool reworked with its entry above; one new tool.
- [x] Tests: `tests/tools/dealer/test_dealer_network.py` (8 passing), plus `tests/tools/test_core.py` and `tests/tools/test_new_reads.py` pass.
- [x] `tools-md-rows.md` written for the lead to merge into `tools/dealer/TOOLS.md`.
- [x] Backend fixes written (DN1 to DN8).
- [ ] Live check: not part of the flow. Nothing committed.
