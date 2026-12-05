# Sub-dealer network (SDL004), 2026-12-04

Method: `tasks/MODULE_WORKFLOW.md`. Closest finished module: dealer `tasks/2026-12-01/dealer-network-dlr008/` (same routes, one tier up; its field lists, flags and totals are reused). A sub-dealer's network is its retailers.

## 1. Goal and scope

The retailers directly under the sub-dealer: how many, in which status, how long the pending ones have waited, which territories, plus a summary with the top retailers. A totals tool reads every retailer.

In: the two existing reads (reworked) and one new totals tool. Out (Skipped): writes (create, update, bulk upload, credit limit, status, approve or reject), `GET /dealers/` and `GET /dealers/{id}` (unscoped or caller-supplied id, full PAN, Aadhaar and bank data), `/{id}/mapping*` and `/{id}/entity-product-mapping` (caller-supplied child id; a write flow), `/dealers/audit-logs`, `/{id}/sub-dealer-requests` (always empty for a sub-dealer: nothing addressed to one), `/network-users`, `/network-map/*`, `/partner/*` (partner-wide), `/export`.

## 2. Base endpoint

`{backend}/api/v1/dealers/...` (dealer_service at `/dealers`), header `Authorization: Bearer <user token>`. The id is the sub-dealer's own, taken from the login (`parent_dealer_id` on the list, `{org_id}` on the summary). The tier is fixed to Retailer in the tool.

## 3. Backend endpoints of the module

| Method and path | Screen | Status |
|---|---|---|
| GET `/dealers/sub-dealer-summary` | Retailer list with status counts | Tools `list_my_retailers`, `get_sub_dealer_network_totals` |
| GET `/dealers/{dealer_id}/network-summary` | Associated entities and top retailers | Tool `get_sub_dealer_network_summary` |
| GET `/dealers/{id}/sub-dealer-requests` | Sub-dealer Request tab | Skipped (empty for a sub-dealer) |
| GET `/dealers/`, `/dealers/{id}`, `/{id}/performance`, `/{id}/indents`, `/{id}/product-stats` | Admin dealer detail | Skipped: unscoped or caller-supplied id, full dealer record |

## 4. Tools before the rework (2)

| Tool | Endpoint | Problem |
|---|---|---|
| `list_my_retailers` | `sub-dealer-summary` | Rows carried `primary_contact_mobile`, `primary_contact_email` and `request_id`; backend page of 10; status choice `approved` matches no row (SD-N1); the description invited a search by mobile or email. |
| `get_sub_dealer_network_summary` | `{id}/network-summary` | Sent `sub_dealers: 0` (always zero for a sub-dealer) and filed the top retailers under the key `top_sub_dealers`; no rank, share or total. |

## 5. Tool by tool

### `list_my_retailers` (reworked)
- **Endpoint and inputs:** `GET /dealers/sub-dealer-summary` (`parent_dealer_id` from the login, `network_type=Retailer` fixed). Inputs: search (name or code), status (now active, inactive, pending, rejected, live; the old `approved` is gone), skip, limit (25 when none); new `territory` and `pending_over_days` (read every retailer and filter here).
- **Total fields from the backend:** 12 per retailer; the answer also has `total` and `counts`.
- **Kept:** dealer_id, dealer_code, name, network_type, primary_contact_name (cut to a name), territory, status, submitted_at, created_at (9); `counts` (total, pending, active, inactive, rejected) stays in the data.
- **Removed (not added):** primary_contact_mobile, primary_contact_email (contact details); request_id (internal id).
- **Added:** `days_since_onboarded`, `days_pending` (a Pending retailer: days since submitted, or created if never submitted), `has_territory`.
- **Result in numbers:** 9 kept + 3 added = 12, against 12 (two contacts and an id out, three figures in).
- **Tool note:** `page_totals` (children, by status, by tier, by territory, without territory, pending, longest pending) for the page only. With a filter done here, `scan` says how many retailers were read.
- **Notes:** `counts` follows the search but not the status filter (backend). SD-N2 (the search also matches mobile and email).

### `get_sub_dealer_network_summary` (reworked)
- **Endpoint and inputs:** `GET /dealers/{org_id}/network-summary`; none.
- **Total fields from the backend:** 3 (sub_dealers, retailers, top_sub_dealers); 4 per top row (dealer_id, name, sales_volume, growth_pct).
- **Kept:** retailers; the top list as `top_retailers` (dealer_id, name, sales_volume, growth_pct).
- **Removed (not added):** `sub_dealers` (always 0 for a sub-dealer).
- **Added:** per top row `rank` and `share_of_top_pct`; `top_sales_total`. The key is renamed `top_retailers`; the tool reads either the backend's `top_sub_dealers` or `top_retailers`.
- **Result in numbers:** 2 kept + 1 added at the top, 4 + 2 per top row.
- **Tool note:** `definitions`. **Notes:** every status is counted, so pending and rejected retailers are in `retailers`. The top five are by total purchases, cancelled orders included (SD-N3). The backend counts retailers by `parent_dealer_id` or an approved mapping.

## 6. New tools

### `get_sub_dealer_network_totals` (new)
Reason: "how many retailers are pending", "which territory has most retailers", "how long has the oldest waited" need every retailer.
- **Endpoint:** `GET /dealers/sub-dealer-summary`, every page (100 a page, at most 20 pages). No inputs.
- **Answer:** `network` {children, by_status, by_network_type, by_tier_and_status, territory {with, without, by_territory}, onboarding {new in 30 and 90 days, by month, latest created}, pending {count, over 30 days, longest, five oldest by name}} and `counts_from_backend`.
- **Tool note:** `scan` (retailers read of matching, complete, a warning when the cap cuts it short).

## 7. Questions

| Question | Status | Tool |
|---|---|---|
| How many retailers do I have? | Tool | list_my_retailers (counts), get_sub_dealer_network_totals |
| How big is my network? | Tool | get_sub_dealer_network_summary |
| Who are my best retailers? | Tool | get_sub_dealer_network_summary (top, rank, share, growth) |
| Which retailers are pending approval? | Tool | list_my_retailers (status pending) |
| How long has the oldest one waited? | Compute | list_my_retailers (days_pending), totals |
| Retailers pending more than 30 days | Compute | list_my_retailers (pending_over_days) |
| Retailers in territory X | Compute | list_my_retailers (territory) |
| Which territory has most retailers? | Compute | get_sub_dealer_network_totals |
| How many joined in the last 30 days / by month? | Compute | get_sub_dealer_network_totals |
| Find retailer X | Tool | list_my_retailers (search) |
| Which retailers owe me money or have not ordered lately? | Combine | Gap here: invoices (get_sub_dealer_invoice_totals, by_counterparty) and orders modules |
| Show a retailer's phone, GST or bank details | Skipped | contacts and tax ids are never returned; the detail route has no ownership check |
| Approve or reject a retailer | Skipped | write |

Offline question check: `tests/tools/sub_dealer/test_sub_dealer_network.py` (8 tests) runs the real tools against a fake backend with six retailers (one with a contact given as an object); expected figures (days pending, counts by status and territory, new in 30 and 90 days, shares, 250 rows over three pages) are worked out in plain code. All pass, no WRONG.

## 8. Backend fixes (recorded, not made)

| Id | Impact | Status | Problem | What the AI layer does today |
|---|---|---|---|---|
| SD-N1 | Medium | Open | `sub-dealer-summary` documents `status = pending | approved | rejected` but the display status is Active, Inactive, Pending or Rejected; `approved` matches no row (service.py `get_sub_dealer_summary`, router.py:1038). | The tool offers active, inactive, pending, rejected and live. |
| SD-N2 | Low | Open | `sub-dealer-summary` searches the child's mobile and email too and returns them on every row; the status counts follow the search but not the status filter. | Both contact fields dropped; search described as name or code. |
| SD-N3 | Low | Open | The top retailers rank by net amount of all orders including cancelled ones; growth 0.0 means both "no change" and "no orders last month". `sub_dealers` is always 0 for a sub-dealer and the top retailers are filed under `top_sub_dealers` (service.py:3895-4030). | Renamed and described in `definitions`; `sub_dealers` dropped. |
| SD-N4 | High | Open | `sub-dealer-summary`, `network-summary` and the dealer detail routes need only a login (`get_current_user`) and take a caller-supplied dealer id with no check that it is the caller's own org (router.py:1038, :1589). Any logged-in user can read another business's network. `GET /dealers/{id}` also returns PAN, Aadhaar and bank details. | The tools always send the login's id; the detail routes are not wrapped. |
| SD-N5 | Low | Open | The summary route reads every child, sorts in Python and slices: no sort option, no territory filter. | `territory` and `pending_over_days` are done in the tool. |

## 9. Checklist

- [x] Endpoints collected and sorted; the sub-dealer branch of `get_dealer_network_summary` read (retailers are direct children).
- [x] Every tool reworked with its entry above; one new tool (3 tools, was 2).
- [x] Tests: `tests/tools/sub_dealer/test_sub_dealer_network.py` (8 passing), plus `tests/tools/test_core.py`, `tests/tools/test_new_reads.py` and `tests/tools/sub_dealer/test_sub_dealer_tools.py`.
- [x] `tools-md-rows.md` written (3 rows, real field lists) for the lead to merge into `tools/sub_dealer/TOOLS.md`.
- [x] Backend fixes written (SD-N1 to SD-N5). Privacy: no retailer mobile or email reaches the output; tests assert it.
- [ ] Live check: not part of the flow. Nothing committed.
