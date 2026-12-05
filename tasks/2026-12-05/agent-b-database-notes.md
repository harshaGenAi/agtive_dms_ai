# Agent B: feedback, saved reports, preferences, usage and quota

Tests: 45 passed (test_feedback 9, test_reports 12, test_preferences 17 incl. parametrised, test_usage 8 approx; run together). test_history.py still passes (21).

## What was built and where

| File | Content |
|---|---|
| app/history/models_feedback.py, models_reports.py, models_preferences.py, models_usage.py | the four tables (registered on the shared `metadata`) |
| app/history/feedback.py | `FeedbackRepo` (`vote`, `mine`, `regression_rows`), shared helper `message_at` |
| app/history/reports.py | `ReportsRepo` (`create`, `list`, `get`, `touch`, `delete`), `calls_from_sources`, `MAX_CALLS = 8`, `MAX_REPORTS_PER_USER = 50` |
| app/history/preferences.py | `PreferencesRepo` (`get`, `update`), allowed values |
| app/history/usage.py | `UsageRepo` (`record`, `tokens_today`, `check_quota`, `my_usage`, `summary`), `QuotaExceeded(used, limit)` |
| app/history/features.py | `Features` (attributes `feedback`, `reports`, `preferences`, `usage`), `Features.from_history(history)` (None when history is off) |
| app/routes/feedback.py, reports.py, preferences.py, usage.py | `make_router(current_context)` each; 503 "Chat history is not configured" when `app.state.features` is None |
| scripts/export_feedback.py | JSONL export for the regression set |
| app/core/config.py | one line: `DAILY_TOKEN_QUOTA_PER_USER: int = 0` under `# Usage (app/history/usage.py)` |

No new dependencies. Every repo takes an `AsyncEngine`; errors are logged as `history_unavailable` (with `op`) and degrade (empty list, False, defaults, "unavailable", 0). Reasons and favourite questions are never logged.

## Tables

- `feedback`: id (bigint auto), conversation_id (FK conversations, cascade), message_id (FK messages, cascade; the assistant message), user_id, rating ('up'|'down'), reason (String 500, null), created_at. Unique (user_id, message_id).
- `saved_reports`: id (uuid string 36, pk), user_id, title (200), question (text), calls (JSON [{tool, args}]), answer (text), created_at, last_run_at (null). Index (user_id, created_at).
- `user_preferences`: user_id (pk), language, default_period, favourite_questions (JSON list), updated_at.
- `usage_events`: id, ts, user_id, org_id, org_type, session_id, model, input_tokens, output_tokens, total_tokens, tool_count, tools (JSON [{tool, ms}]). Indexes (user_id, ts) and (ts).

Note: deleting a conversation removes its feedback through the Postgres foreign-key cascade (SQLite does not enforce it, tests only). Saved reports and usage events are independent of the chat and survive its deletion.

## Routes (for the frontend)

All need the bearer token. `session_id` matches `^[A-Za-z0-9_.:-]{1,128}$`. `message_index` is the position of the message in the `messages` array of `GET /conversations/{id}` (the user message is 0, its answer 1, and so on). Errors: 401 (no/bad token), 422 (validation), 503 `{"detail": "Chat history is not configured"}` (history off).

**POST /feedback** body `{session_id, message_index, rating: "up"|"down", reason?: string<=500}` (unknown fields refused). 200 `{saved: true, message_index, rating}`. 404 conversation/message not found or not the caller's. 422 when the message is a user message. 503 also when the database fails. A second vote on the same answer replaces the first.

**GET /feedback/mine?session_id=** 200 `{items: [{message_index, rating, reason, created_at}]}` (empty for unknown or someone else's chat).

**POST /reports** body `{session_id, message_index, title (1-200)}`. 201 `{id, title, question, tools: [names], created_at, last_run_at: null, answer, calls: [{tool, args}]}`. 404 not found. 422 with detail "This answer cannot be saved as a report: no data lookup in it can be repeated (it has no tool call with recorded arguments)." when no source has tool + args + ok true (also 422 for a user message). 409 after 50 reports. Duplicate calls are kept once, at most 8.

**GET /reports** 200 `{items: [{id, title, question, tools, created_at, last_run_at}]}` newest first.

**GET /reports/{id}** 200 same as the POST response; 404 missing or not the caller's. `id` must be a 36-char uuid (422 otherwise).

**POST /reports/{id}/run** 200 `{title, question, ran_at, results: [{tool, ok, data, note}]}`. `data` is the parsed tool JSON (the same JSON the model sees; `data.ok`, `data.error`, rows...), `note` is the tool error text or a skip reason ("Skipped: you can no longer use this tool", "The call could not be run") or null. No model is used, the saved answer text is not regenerated; the UI shows `data`. Sets `last_run_at`.

**DELETE /reports/{id}** 200 `{deleted: true}`, 404 otherwise.

**GET /preferences** 200 `{language, default_period, favourite_questions}`; defaults `{"en", "this_month", []}`.

**PUT /preferences** partial body, any of `language` (en hi bn ta te kn ml mr gu pa or as ur), `default_period` (today last_7_days last_30_days this_month last_month this_quarter this_year), `favourite_questions` (list, max 10, each 1-200 chars after trimming, no control characters or newlines, duplicates dropped). Returns the whole preferences. 422 on anything else.

**GET /usage/me** 200 `{today, last_7_days, last_30_days: {requests, input_tokens, output_tokens, total_tokens}, top_tools: [{tool, calls}], daily_token_quota}` (quota 0 = off). "Today" is since 00:00 UTC.

**GET /usage/summary?days=7** (1-90). Role must be "Super Admin" (case-insensitive) else 403. 200 `{days, per_day: [{day, requests, total_tokens}], per_tool: [{tool, calls, avg_ms}], per_org_type: [{org_type, requests, total_tokens}]}`. No user ids.

## Settings

`DAILY_TOKEN_QUOTA_PER_USER` (int, default 0 = off). Add to .env.example: `DAILY_TOKEN_QUOTA_PER_USER=0`.

## EXACT wiring for app/main.py

Imports:
```python
from app.history.features import Features
from app.history.usage import QuotaExceeded
from app.routes import feedback as feedback_routes, preferences as preferences_routes, reports as reports_routes, usage as usage_routes
```
State (where `app.state.history` is created in the lifespan, right after it):
```python
app.state.features = Features.from_history(app.state.history)
```
Routers (after `current_context` is defined, before/after the conversations routes):
```python
for module in (feedback_routes, reports_routes, preferences_routes, usage_routes):
    app.include_router(module.make_router(current_context))
```
Quota (in /chat and /chat/stream, before the model runs, after the rate limit; both routes):
```python
if app.state.features is not None:
    try:
        await app.state.features.usage.check_quota(ctx.user_id)
    except QuotaExceeded as e:
        raise HTTPException(429, f"Daily token limit reached ({e.used} of {e.limit}). It resets at 00:00 UTC.")
```
Usage record (next to `record_turn`, after a successful answer; `result["usage"]` is from agent C; tools list of {tool, ms} needs per-tool timings, so take `ms` from the citation if C adds one, else 0):
```python
if app.state.features is not None:
    await app.state.features.usage.record(
        ctx, sid, result.get("usage"),
        [{"tool": s.get("tool"), "ms": s.get("ms", 0)} for s in result.get("sources") or []])
```
`record` never raises. If `result["usage"]` is absent a row with zero tokens is stored (the tool counts still show).

Order matters: `record_turn` must have stored the turn before the user can rate it; that already holds (the UI rates after the answer is shown).

## Dependencies on other agents

- Agent C must put `args` in each citation of `messages.sources` (`{tool, args, endpoint, ok, ...}`). Until then POST /reports answers 422 for every answer. Saving also needs `ok` to be exactly `true`.
- Agent C adds `result["usage"]` = `{model, input_tokens, output_tokens, total_tokens}`.

## README paragraph (suggested, under "Chat history and audit log")

> **Feedback, saved reports, preferences and usage.** With `DATABASE_URL` set, four more small features use the same database (`app/history/features.py`, routes in `app/routes/`). `POST /feedback` records a thumbs up or down (with an optional reason of up to 500 characters) on an answer; one vote per user and answer, a second vote replaces the first. `scripts/export_feedback.py --i-understand-this-contains-business-data` writes the rated answers as JSONL (question, answer, tools, rating, reason; no user ids) as the seed of a regression question set. `POST /reports` pins an answer; `POST /reports/{id}/run` repeats its tool calls with fresh data (no model, the user's own role and menu lock apply, at most 8 calls, the tool cache is bypassed). `GET/PUT /preferences` keep the language, the default period and up to 10 favourite questions. `usage_events` records tokens and tool time per request; `GET /usage/me` shows the caller's totals and `GET /usage/summary` (Super Admin only) the totals per day, tool and organisation type. `DAILY_TOKEN_QUOTA_PER_USER` (default 0 = off) refuses a chat with 429 once the user's tokens for the UTC day are used up. Reasons, favourite questions and report answers are user or business text: they are stored, never logged.

## Open points

- The report run does not pass the `cache` (so data is fresh) and there is no `gate` (no gate object exists in app state that I could find; add `"gate"` to `config` in `run_calls` in app/routes/reports.py if the lead's limits module needs it).
- Reports re-run only tools from `tools.tools_for` (not file tools) and sequentially.
- Usage per-tool timing (`ms`) depends on agent C or the lead; zero otherwise.
- `message_index` is positional: if a chat is later edited or messages deleted, indexes shift (no such feature today).
- The quota check races (two parallel requests can both pass); acceptable for a soft cap. It fails open when the database is down.
- Retention: usage_events, feedback and saved reports grow without limit; no clean-up job yet.
- Day grouping in the summary uses the database `date(ts)` (UTC on Postgres if the session time zone is UTC).
