# Partner dashboard (PRT001): module file (2026-12-01)

Menu module PRT001 "Dashboard". Backend: `partner_service` (`router.py`, `service.py`, mounted at `/api/v1/partners`). Tool: `ai-layer/tools/partner/dashboard/tools.py`; helper `dashboard_metrics.py`; tests `ai-layer/tests/tools/partner/test_partner_dashboard.py` (unit tests and the questions), fixture `partner_dashboard_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`.

## 1. Goal and scope

Answer the questions behind the partner's home screen (network size, revenue, the sales trend, stock health and pending indents), for any window the dashboard can show.

**In scope:** `GET /partners/dashboard-overview`. **Out of scope:** the rest of the partner routes (list, profile, product stats, bulk upload, lookup), which belong to other modules or to admins.

## 2. All backend endpoints

| # | Method | Path | What it is | Status |
|---|---|---|---|---|
| 1 | GET | `/partners/dashboard-overview` | One payload for the partner's own dashboard | Tool `get_dashboard_overview` |

## 3. Tool before the rework (1)

`get_dashboard_overview` exposed 2 of the route's 11 inputs (`trend_period` and `indent_limit`) and passed the raw nested payload through. Choosing last month, a calendar month, a custom range or a weekly trend was impossible, and nothing was worked out.

After the rework: the same tool with 9 inputs (the 3 groups of window controls added), no new tool.

## 4. Tool by tool: what it returns, what was left out

### 4.1 `get_dashboard_overview`

**Endpoint:** `GET /partners/dashboard-overview`

**Inputs:** **`range`** (this_month, last_month, last_3_months), **`date_from`** and **`date_to`** (sent as `from_date` and `to_date`; both together, up to 366 days, not in the future), **`timeframe`**, **`month`**, **`year`**, **`group_by`**, `trend_period` (sent as `period`: 7, 30, 90, 365; the old name is kept), `indent_limit` (0 to 50): 9 inputs (was 2).

**Backend inputs not exposed:** `trend_calendar` (switches the trend to the current calendar period; a screen detail), and the deprecated `trend_period` alias is used under the name `period`.

**Total blocks from the backend: 6** (`stat_cards` (3 cards), `revenue` (4 presets), `sales_order_trend` (a list of buckets), `stock_health`, `pending_indents`, `trend_meta`).

- **Kept as figures:**
  - `stat_cards` to `network` (dealers, sub_dealers, retailers, each with its change_pct, and `total`).
  - `revenue` to `revenue_by_period` (day, week, month, year: value, change_pct, compared_with).
  - `sales_order_trend` to `trend` (bucket, sales_value, order_volume, growth_rate).
  - `stock_health` to `stock` (total_skus, healthy, low_stock, out_of_stock).
  - `pending_indents` to `pending_indents_summary` and `pending_indents_list` (request_id, dealer, requested_date, products, estimated_value).
  - `trend_meta` to `window` (from_date, to_date, group_by, group_by_options).
- **Removed, not added:**
  - `indent_id` (internal id) and `network_type` (always Dealer in the pending list)
  - the nested originals (`stat_cards`, `revenue`, `sales_order_trend`, `stock_health`, `pending_indents`, `trend_meta`): replaced by the flat names above
- **Added after processing (11):** `network.total`, `trend_totals` (sales_value, orders, avg_order_value, buckets, empty_buckets, best_bucket), `stock.healthy_pct`, `stock.at_risk_pct`, `pending_indents_summary` (total_pending, shown, value_shown, oldest_shown_days), `days_waiting` on each indent.

**Result:** 8 named groups in place of 6 nested blocks.

**Notes:** `revenue_by_period` is by CALENDAR period of the window's last day (this month is the month so far, not the last 30 days), and the trend covers the chosen window, so the two can differ. The pending-indent list is the top `indent_limit` (default 5), so `shown` can be less than `total_pending`. The route is for Partner accounts only (it refuses any other role).

## 5. Totals at a glance

| # | Tool | Inputs | Backend blocks | Kept as figures | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 4.1 | `get_dashboard_overview` | 9 (was 2) | 6 | 6 | 2 fields | 11 | 8 groups |

## 6. Questions

18 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_dashboard.py`, a fake backend, the true answer worked out by plain code). Groups: network Q1 to Q4, revenue Q5 to Q7, trend Q8 to Q11, stock Q12 to Q13, indents Q14 to Q15, windows Q16, not answerable Q17 to Q18.

**Result: 18 questions. 15 valid, 1 partial, 2 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| Q1 | How many dealers do I have? | VALID | get_dashboard_overview | 20 |
| Q2 | How many sub-dealers and retailers? | VALID | get_dashboard_overview | 30 and 50 |
| Q3 | How big is my whole network? | VALID | get_dashboard_overview | 100 |
| Q4 | Is my dealer count growing? | VALID | get_dashboard_overview | up 5% |
| Q5 | What is my revenue this month and how does it compare? | VALID | get_dashboard_overview | 300000, up 12.5% vs last month |
| Q6 | How much did I sell today? | VALID | get_dashboard_overview | 10000, down 20% vs yesterday |
| Q7 | What is my total revenue this year? | VALID | get_dashboard_overview | 3000000 |
| Q8 | How many orders did I get over the last three days? | VALID | get_dashboard_overview | 5 |
| Q9 | What is my average order value in this window? | VALID | get_dashboard_overview | 8000.0 |
| Q10 | Which was my best selling day? | VALID | get_dashboard_overview | 2026-11-30 |
| Q11 | How many days had no orders? | VALID | get_dashboard_overview | 1 |
| Q12 | How many products are out of stock or low? | VALID | get_dashboard_overview | 6 low, 4 out |
| Q13 | What share of my SKUs is healthy? | VALID | get_dashboard_overview | 75% |
| Q14 | How many indents are waiting for my approval? | VALID | get_dashboard_overview | 7 |
| Q15 | Which dealers have indents pending and for how long? | PARTIAL | get_dashboard_overview | names and days waiting for the indents the dashboard returns (up to 50); the total pending can be larger. Use  |
| Q16 | Show last month's dashboard. | VALID |  | the window is sent to the backend |
| Q17 | Which dealer bought the most this month? | GAP | get_dashboard_overview | the dashboard has no per-dealer sales; use the order totals tool |
| Q18 | What is my profit? | GAP | get_dashboard_overview | the dashboard has revenue only, no cost or profit |

## 7. Backend fixes found

Found by reading `partner_service/router.py` and the dashboard SQL in `service.py`. None is checked against the live backend. Impact: High wrong or missing answers or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| DB1 | `GET /partners/dashboard-overview`, revenue | The revenue card sums `net_amount` of every order that is not deleted, with no status filter, so cancelled and rejected orders count as revenue | High | To verify |
| DB2 | `GET /partners/dashboard-overview` | The `trend_period` and `period` inputs are two names for the same thing and `trend_period` defaults to 30 while `period` has no default; a window from `range`, `timeframe` or `from_date` silently overrides both | Low | Open |
| DB3 | `GET /partners/dashboard-overview`, network cards | The dealer, sub-dealer and retailer counts count active network members created before the window end, with no way to ask for inactive ones, and the 'previous' figure is a count at the window start, so a dealer that was deactivated in the window is not shown as lost | Medium | Open |
| DB4 | `GET /partners/dashboard-overview`, pending indents | The list shows only indents waiting for this partner's own approval and, when a calendar month or year is picked, only those raised in it; the screen total and the all-time pending count can differ | Low | Open |
| DB5 | `GET /partners/dashboard-overview` | No per-dealer, per-product or per-category breakdown of sales: the dashboard has totals only | Medium | Open |
| DB6 | `GET /partners/dashboard-overview`, trend | `growth_rate` is empty for the first bucket and after any bucket with no sales, so a recovery after a zero day shows no growth | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| DB5 breakdowns | the order totals tool (PRT004 orders) answers per dealer and product | none |
| DB2 two names for one input | the tool takes one (`trend_period`) | none |

### Fixes nothing in the AI layer can replace

| Backend fix | What stays wrong or missing | Why |
|---|---|---|
| DB1 only count valid orders | revenue may include cancelled orders | the route sums it |
| DB3 inactive members | no lost-member count | the route does not return it |

## 8. Checklist

- [x] Endpoint collected (section 2)
- [x] Tool reworked, with its breakdown (section 4)
- [x] Questions generated and checked on made-up data (section 6)
- [x] Backend fixes written (section 7)
- [x] `TOOLS.md` rows written to `../partner-support-prt015/tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; `trend_calendar` is not exposed
