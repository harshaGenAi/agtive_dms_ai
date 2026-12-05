# AI layer: Redis, database and feature roadmap

Saved 2026-12-05. Starting point: the AI layer had no Redis and no database. The only state was in memory: chat sessions (`_sessions` in `app/main.py`, lost on restart) and the template cache (`app/files/templates.py`, local to one process). Tracing goes to Langfuse; uploaded files are handled in `files.py` and `attachments.py`.

Suggested order: Redis sessions, Postgres conversations with the audit log, the tool-result cache, then charts and export, then alerts.

## Status

| Item | State |
|---|---|
| Redis session store | **Done 2026-12-05** (`app/session/store.py`, `REDIS_URL`; not yet checked against a real Redis server) |
| Postgres conversations and messages, audit log (Database items 1 and 2) | **Done 2026-12-05** (`app/history/`, `DATABASE_URL`; verified on real Postgres 2026-12-06; Alembic migrations and retention added 2026-12-06) |
| Tool-result cache (Redis item 2) | **Done 2026-12-05** (`app/core/cache.py`, `TOOL_CACHE_SECONDS`, memory or Redis; fakeredis only) |
| Rate limits, concurrency gate, user-context cache, idempotency keys (Redis 3, 4, 6) | **Done 2026-12-05** (`app/core/limits.py`, `idempotency.py`, `app/session/context_cache.py`) |
| Feedback, saved reports, preferences, usage and quota (Database 3 to 6) | **Done 2026-12-05** (`app/history/`, `app/routes/`) |
| Charts and tables, multilingual replies, follow-up focus, insight cards (Features 1, 5, 7, 9) | **Done 2026-12-05** (`app/chat/blocks.py`, `focus.py`, `app/insights.py`; the web app does not draw them yet) |
| Export to Excel and PDF, pull-model alerts (Features 2, 3) | **Done 2026-12-05** (`app/files/export.py`, `app/alerts/`) |
| Not done: background job queue (Redis 5), pgvector (Database 7), confirmed write actions (Features 4), scheduled reports and push delivery (Features 3, 6), voice, cross-portal comparisons (Features 8) | Need a decision, a credential or a backend route: see the reasons in the session summary |

## Redis

1. **Session and conversation store (first).** History is lost on restart and cannot be shared between two workers; both block running more than one instance. Keep it in Redis with a TTL of about 24 hours, keyed by user and session. Streams or lists suit the turn history.
2. **Tool-result cache, short TTL (30 to 120 seconds).** Key by user, tool and arguments. Helps the totals tools that read 20 to 30 pages, and a model that calls the same read twice in one turn. Never cache across users: keep the user id in every key. For write-adjacent data, invalidate or skip.
3. **Rate limiting and concurrency control.** Per-user and per-tenant request limits, a cap on concurrent LLM calls, and a semaphore per backend host so one heavy question cannot flood the DMS backend.
4. **Cached user context.** `session.py` calls `/auth/menu` and `/users/me` on each request. Cache the result per token for 1 to 5 minutes.
5. **Streaming and background jobs.** Bulk upload runs and long exports can use Redis queues (RQ or Arq) with progress stored in Redis. The chat polls or subscribes instead of holding the request.
6. **Idempotency keys** for uploads and edits, so a retry does not redo the work.

## Database (Postgres is the natural fit)

1. **Conversations and messages.** Redis is the hot copy; Postgres is the permanent record: sessions, turns, tool calls, citations and feedback. Gives a history list, "continue where I left off", and search.
2. **Audit log.** Who asked what, which tools ran, row counts and timings, no payloads. Matters for super-admin and influencer data.
3. **Feedback and quality data.** Thumbs up or down per answer, with a reason. Store the question, the tools used and the answer. It becomes the regression question set (the live-check gap).
4. **Saved reports and answers.** Pin an answer with its tool inputs and re-run it later with fresh data.
5. **User preferences.** Language, default period, the portal view, favourite questions.
6. **Usage and cost tracking.** Tokens per user, per tenant and per tool. Supports quotas and billing, and shows which tools cost the most.
7. **Optional: pgvector.** Embed FAQ and help content so "how do I...?" questions are answered without a tool call. Also useful for choosing among 60-plus tools per portal by retrieving the likely tool set first.

## Features

1. **Charts and tables in answers.** The tools already return totals, shares and monthly splits; render them as charts and sortable tables.
2. **Export of an answer** as Excel or PDF (sheet and upload code already exists).
3. **Proactive alerts.** Scheduled checks: overdue invoices, stuck orders, low stock, pending approvals, payout requests waiting. Push as notifications or WhatsApp. The stuck-order and aging tools were built for this.
4. **Confirmed write actions.** Start with low-risk ones such as raising a support ticket, then returns and approvals. Confirm step, stored audit row, role checks.
5. **Multilingual chat.** Users are farmers, FPOs and retailers: Hindi and regional languages, and voice input.
6. **Scheduled reports.** "Send me this every Monday", by email or WhatsApp.
7. **Follow-up context.** Remember which retailer, product or period the user was talking about, so "what about last month?" works.
8. **Cross-portal comparisons** for dealers and partners: a retailer against the network average, a territory against others.
9. **Anomaly and insight cards:** "sales are down 30% against last month", with the tool figures behind it.
