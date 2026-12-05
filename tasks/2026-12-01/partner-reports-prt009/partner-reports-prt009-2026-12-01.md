# Partner reports and analytics (PRT009): module file (2026-12-01)

Menu module PRT009 "Reports & Analytics". Backend: `reports_service` (`router.py`, `service.py`, `reward_analytics.py`, `lookup.py`, `schema.py`, `scope.py`, mounted at `/api/v1/reports`). Tools: `ai-layer/tools/partner/reports/tools.py`; helper `report_metrics.py`; tests `ai-layer/tests/tools/partner/test_partner_reports.py` (unit tests and the questions), fixture `partner_reports_fixture.py`. The method is in `tasks/MODULE_WORKFLOW.md`. Order, invoice, indent and stock analytics live with their own modules.

## 1. Goal and scope

Answer the inventory and rewards questions a partner asks from the two report routes, with the screen-shaped payloads flattened to named figures, and list every part of the payload left out.

**In scope:** `/reports/partner/inventory`, `/reports/partner/rewards`, `/reports/partner/filters`.
**Out of scope:** `/reports/admin/*` (Super Admin analytics, not partner scoped) and its export (binary).

## 2. All backend endpoints

| # | Method | Path | What it is | Status |
|---|---|---|---|---|
| 1 | GET | `/reports/partner/inventory` | Composite inventory report: cards, five reports, insights | Tool `get_inventory_report` |
| 2 | GET | `/reports/partner/rewards` | The partner's own loyalty figures | Tool `get_rewards_report` |
| 3 | GET | `/reports/partner/filters` | Option lists for the filter bar | Tool `get_report_filters` |
| 4 | GET | `/reports/admin/...` | Super Admin analytics and export | Skipped |

## 3. Tools before the rework (3)

`get_inventory_report`, `get_rewards_report`, `get_report_filters`. The tools passed the whole payload through: the inventory report came back with cards that each carry a label, a format and a delta object, the aging report as nested warehouse maps, the scope with every warehouse id, and the insights with rule metrics; the rewards report had colours and keys for every tier and reward. Nothing was worked out: shares, the share older than 90 days, items that sold nothing and net points had to be added up by the model.

After the rework: the same 3 tools, no new ones. There is no second route to build a new tool on: the backend already compares each figure with the period before, and a second period would be a second call of the same tool (RP3).

## 4. Tool by tool: what each returns, what was left out

The payloads are nested and built for a screen, so the counts below are by block, not by row.

### 4.1 `get_inventory_report`

**Endpoint:** `GET /reports/partner/inventory`

**Inputs:** all 13 backend inputs exposed (`stateId`, `territoryId`, `divisionId`, `zoneId`, `customZoneId`, `fromDate`, `toDate`, `categoryId`, `agingCriteria`, `agingMetric`, `warehouseScope`, `valuationBasis`, `limit`). Not exposed: none. Default period is the 1st of this month to today; `limit` is 5 rows in the fast and slow lists.

**Total blocks from the backend: 9** (`module`, `context`, `filters`, `valuationBasis`, `scope`, `kpis`, `reports`, `insights`; `reports` holds 5 sub-reports).

- **Kept as figures:**
  - `kpis` (5 cards) flattened to `total_inventory_value`, `active_skus`, `low_stock_items`, `out_of_stock_items`, `stock_turnover_rate`, each with `_previous` and `_change_pct` where the card has a delta.
  - `reports.stockAvailability` to `stock_positions`, `in_stock_count`, `low_stock_count`, `out_of_stock_count`.
  - `reports.inventoryValueByCategory` to `value_by_category` (category, inventory_value, share_pct).
  - `reports.fastMovingProducts` to `fast_moving` (name, units_sold); `reports.slowMovingProducts` to `slow_moving` (name, units_sold, stock_on_hand, age_days) and `slow_moving_criteria`.
  - `reports.stockAging` to `aging_metric`, `aging_buckets` (amount, share_pct, batches), `aging_by_warehouse` (warehouse name and its buckets).
  - `insights` to a list of title, message and severity.
  - `filters.period` to `period`; `scope` to `scope_summary` (warehouse_scope, warehouses, entities, geo_filtered, unsupported_filters); `valuationBasis`.
- **Removed, not added:**
  - repeated in the flat figures: `module`, `context`, `kpis`, `reports`, `filters`, `scope`
  - warehouse ids (`scope.warehouseIds`, `warehouseId` in aging), `partnerId`, `geoFiltersSupported`: internal ids
  - SKU ids (`skuId`) in the fast and slow lists
  - category ids (`categoryId`): the name is kept
  - card display parts: `label`, `format`, `severity`, `note`, `delta.direction`, `delta.vsLabel`: screen wording
  - stock availability `label` and `percent` (the share is recomputed as `low_or_out_of_stock_pct`)
  - insight `key`, `ruleType`, `metrics`: internal
  - echoed filters that were not set (`stateId`, `territoryId`, `divisionId`, `zoneId`, `customZoneId`, `categoryId`, `agingCriteria`): they are what the caller sent
- **Added after processing (10):** `low_or_out_of_stock_pct`, `top_category_share_pct`, `no_sales_items`, `no_sales_units`, `aged_over_90_share_pct`, `share_pct` in categories and aging, `value_by_category`'s shares, `scope_summary`, `period` and the `_previous` and `_change_pct` pairs.

**Result:** about 29 named fields in place of 9 nested blocks.

**Notes:** the backend's `turnover` and `change` figures are compared with the period immediately before the chosen one. With the default period (1 day on the 1st of the month) the figures are for a single day; ask for a range for a month. A `limit` of 5 means "the slowest 5", so `no_sales_items` counts within that list only.

### 4.2 `get_rewards_report`

**Endpoint:** `GET /reports/partner/rewards`. **Inputs:** `date_from`, `date_to` (both exposed; default the last 30 days).

**Total blocks from the backend: 6** (`period`, `summary` (10 fields), `points_trend`, `top_redeemed_rewards`, `tier_distribution`, `program_performance`).

- **Kept:** `period`; `summary` as `summary_figures` (10 fields renamed: `points_issued`, `points_redeemed`, `active_members`, `redemption_rate_pct` and their changes, `points_expiring_soon` and its days); `points_trend` as `trend` (label, dates, issued, redeemed); `top_redeemed_rewards` as `top_rewards` (reward, redemptions, points); `tier_distribution` as `tiers` (tier, members, pct) and `tier_members`; `program_performance` as `programs` (program, issued, redeemed).
- **Removed, not added:** `reward_key`, `program_id`, tier `key`, `level` and `color`: internal ids and display colours.
- **Added after processing (6):** `net_points`, `points_issued_per_member`, `peak_issued` (the busiest trend bucket), `share_pct` of each top reward, `redemption_rate_pct` of each program.

**Result:** 10 summary fields + 6 added in place of 6 nested blocks.

### 4.3 `get_report_filters`

**Endpoint:** `GET /reports/partner/filters`. **Inputs:** `stateId`, `scope`, `warehouseScope` (all exposed).

- **Kept:** `source`, `states`, `territories`, `divisions`, `zones`, `customZones`, `categories`, `agingCriteria`, `agingMetrics`, `valuationBases`, `defaults`.
- **Removed, not added:** `scope` (warehouse ids), `unplacedWarehouses`, `zoneOptions` (a merge of zones and custom zones, repeated), `geoFiltersSupported`.
- **Added:** `note.counts` (how many options each list has).

## 5. Totals at a glance

| # | Tool | Inputs | Backend blocks | Kept as figures | Removed | Added | Fields now |
|---|---|---|---|---|---|---|---|
| 4.1 | `get_inventory_report` | 13 | 9 | 8 groups | 8 groups of ids and wording | 10 | about 29 |
| 4.2 | `get_rewards_report` | 2 | 6 | 6 | ids and colours | 6 | 16 + lists |
| 4.3 | `get_report_filters` | 3 | 15 | 11 | 4 | 1 | 11 + counts |

## 6. Questions

27 questions a partner would ask, each run against the real tool on made-up data (`ai-layer/tests/tools/partner/test_partner_reports.py`, a fake backend, the true answer worked out by plain code). Groups: inventory 1 to 15, rewards 16 to 24, not answerable 25 to 27.

**Result: 27 questions. 24 valid, 1 partial, 2 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| Q1 | What is my total inventory value? | VALID | get_inventory_report | 500000 |
| Q2 | How has inventory value changed against the period before? | VALID | get_inventory_report | up 25% |
| Q3 | How many products are out of stock? | VALID | get_inventory_report | 4 |
| Q4 | How many products are low on stock? | VALID | get_inventory_report | 6 |
| Q5 | What share of my stock is at risk? | VALID | get_inventory_report | 20% |
| Q6 | What is my stock turnover? | VALID | get_inventory_report | 2.5 times |
| Q7 | Which products sell fastest? | VALID | get_inventory_report | Urea 50kg, DAP 50kg, Potash |
| Q8 | Which products are slow moving and how much stock do they hold? | VALID | get_inventory_report | {'Zinc Sulphate': 300.0, 'Borax': 50.0, 'Gypsum': 700.0} |
| Q9 | How many items are holding stock but selling nothing? | VALID | get_inventory_report | 2 items, 350 units |
| Q10 | Which category holds the most inventory value? | VALID | get_inventory_report | Fertilisers, 60.0% |
| Q11 | How much stock is older than 90 days? | VALID | get_inventory_report | 80000.0, 16.0% |
| Q12 | Which warehouse holds the most aged stock? | VALID | get_inventory_report | North Yard |
| Q13 | What does the report say I should worry about? | VALID | get_inventory_report | 4 products are out of stock and 6 products have fallen to their reorder level. |
| Q14 | Show the inventory report for the network. | VALID |  | network scope sent |
| Q15 | Which states can I filter the reports by? | VALID | get_report_filters | Karnataka, Tamil Nadu |
| Q16 | How many points did I issue and redeem? | VALID | get_rewards_report | 10000 issued, 4000 redeemed |
| Q17 | How many points are unredeemed this period? | VALID | get_rewards_report | 6000 |
| Q18 | What is my redemption rate and how did it change? | VALID | get_rewards_report | 40%, down 6 points |
| Q19 | How many active members do I have? | VALID | get_rewards_report | 50 |
| Q20 | How many points expire soon? | VALID | get_rewards_report | 1200 within 30 days |
| Q21 | Which reward is redeemed the most? | VALID | get_rewards_report | T-shirt (75.0%) |
| Q22 | How are my members split across tiers? | VALID | get_rewards_report | {'Bronze': 30, 'Silver': 15, 'Gold': 5} |
| Q23 | Which week were the most points issued? | VALID | get_rewards_report | Week 2 |
| Q24 | Which program performs best? | VALID | get_rewards_report | Kharif Rewards issued 8000 |
| Q25 | Which of my dealers earned the most points? | GAP | get_rewards_report | the report covers the partner's own loyalty, not a per-dealer breakdown |
| Q26 | What is my inventory profit margin? | GAP | get_inventory_report | stock is valued at selling or standard price; the schema has no cost price, so no margin |
| Q27 | Compare this month's rewards with last month's in full. | PARTIAL | get_rewards_report | the change against the period before is given for points, members and rate; the earlier period's own figures a |

## 7. Backend fixes found

Found by reading `reports_service/router.py`, `service.py`, `reward_analytics.py`, `lookup.py`, `schema.py` and `scope.py`. None is checked against the live backend. Impact: High wrong or missing answers or exposes something; Medium forces a workaround; Low cleanup.

| # | Where | Problem | Impact | Status |
|---|---|---|---|---|
| RP1 | `GET /reports/partner/inventory` | The default period is the 1st of the current month to today, so on the 1st it is a single day and the turnover and sales figures are close to zero; the card change compares with the period just before of the same length | Medium | Open |
| RP2 | `GET /reports/partner/inventory` | `limit` caps every ranked list at 5 by default (50 at most), and the slow-moving list orders by units sold then stock, so it is not 'all items with no sales'; there is no count of items that sold nothing | Medium | Open |
| RP3 | `GET /reports/partner/rewards` | Only the change against the previous period is returned, never the earlier period's own figures, and no per-dealer or per-program history | Low | Open |
| RP4 | `GET /reports/partner/inventory` | Stock value uses the selling price or the standard price; there is no cost price in the schema, so margin and cost of stock cannot be reported | Medium | Open |
| RP5 | `GET /reports/partner/inventory` (aging) | The aging buckets are fixed (0-30, 31-60, 61-90, 90+) while `agingCriteria` offers 30+ to 120+ only for the slow-moving list, so a 120+ question cannot be answered from the aging report | Low | Open |
| RP6 | `GET /reports/partner/inventory` | The report returns warehouse ids and every echoed filter on each call, and the insights carry rule metrics, all of which the screen uses and a question does not | Low | Open |

### Fixes the AI layer works around (do these later)

| Backend fix | Workaround in the AI layer | Cost |
|---|---|---|
| RP2 count of items with no sales | `no_sales_items` and `no_sales_units` from the slow list (that list only) | none |
| RP6 lighter payload | the field list drops ids, colours and wording | none |

### Fixes nothing in the AI layer can replace

| Backend fix | What stays wrong or missing | Why |
|---|---|---|
| RP1 sensible default period | the default is a single day on the 1st | the tool passes what the route defaults to; the model can ask for a range |
| RP3 earlier period figures | only the change is known | the route does not send the earlier figures |
| RP4 cost price | no margin | the data does not exist |

## 8. Checklist

- [x] Endpoints collected and sorted (section 2)
- [x] Tools reworked one by one, each with its breakdown (section 4)
- [x] Questions generated and checked on made-up data (section 6)
- [x] Backend fixes written (section 7)
- [x] `TOOLS.md` rows written to `../partner-support-prt015/tools-md-rows.md` (the lead merges them)
- [ ] Not done: nothing is committed; no new tool (see section 3)
