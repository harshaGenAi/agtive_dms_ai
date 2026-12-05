# Partner · Activity Management Dashboard (PRT017) — rework, 2026-12-01

Offline only. One tool: `get_activity_analytics` in `ai-layer/tools/partner/activities/tools.py` (helpers in `activity_metrics.py`). Main module file: `../partner-activities-prt006/partner-activities-prt006-2026-12-01.md`.

## Backend route
`GET /api/v1/activities/reports/analytics`: params date_from, date_to, region, zone, type_id, employee_id, trend_grouping, coverage_dimension, employee_limit. Defaults to the last 30 days; counts activities created in the period that are not draft. Returns kpis (completion rate, on-time completion rate, activities per employee, regional coverage, each with change_percent and trend), counts, charts, and echoes `filters` / `filter_options`.

## Tool: get_activity_analytics (reworked)
- Inputs: date_from, date_to, type_id, trend_grouping, **new** region, zone, coverage_dimension, employee_limit. employee_id is not offered (a caller-supplied person id).
- Kept: kpis, counts, charts (employee completion, regional coverage, completion trend, type mix, planned vs completed by type, average days to complete by type).
- Removed: `filters` and `filter_options` echoes (noise); employee_id and type_id inside chart rows (internal ids, stripped by `project_analytics`).
- Added: kpi trend wording, `counts.not_completed`, `completion_rate_pct` per type in planned vs completed, `charts_summary` (best employee, busiest period, lowest-completion type, least covered region), `ANALYTICS_DEFINITIONS` in the note.
- Caveat in the tool text: the on-time rate counts auto-completed activities as late (AC12).

## Questions (6, all VALID; see G1–G6 in the questions test)
Completion rate and movement; type that completes least; best employee; least covered region; not completed in the period; busiest completion period.

## Backend fixes
| Id | Priority | Problem |
|---|---|---|
| AC12 | Medium | `on_time_completion_rate` counts activities the scheduler completes by itself (30 min after end, completed_at = now) as late; same cause as AC4 |
| AC13 | Low | Defaults to the last 30 days silently; `change_percent` is None when the previous period is 0; `employee_limit` default 10 |
| AC14 | Low | Response echoes `filters` / `filter_options` on every call (size, no value for the model) |
