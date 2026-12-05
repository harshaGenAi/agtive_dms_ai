# Agtive AI Chat

A separate FastAPI app that answers partner questions in chat. It answers questions with read-only tools (the DMS backend's GET endpoints as LangChain tools), can upload a spreadsheet the user attached and confirmed, and can propose fixes to that spreadsheet which the user approves. It is outside `dms_backend-main` and changes nothing there.

## Project layout

```
ai-layer/
  app/                    the FastAPI service
    main.py                 routes and start-up (run it: uvicorn app.main:app)
    core/                   config, LLM client, Langfuse tracing, result trimmer, tool-result cache
    chat/                   chat engine (tool loop), follow-ups, text-call parsing
    session/                who is asking (context.py) and the fast conversation copy (store.py: memory or Redis)
    history/                the permanent record in SQL: conversations, messages, audit log, feedback, reports, preferences, usage
    routes/                 HTTP routes of the optional features (feedback, reports, preferences, usage, export, alerts)
    alerts/                 alert rules per portal and their snooze state
    insights.py             insight cards from tool figures
    files/                  attachments, sheet parsing, templates, bulk upload, edits, file store
  tools/                  the read tools the model may call
    _base.py                decorators and the one function that calls the backend
    <portal>/               partner, dealer, sub_dealer, retailer, farmer, fpo, influencer, super_admin
      TOOLS.md                every tool of the portal: endpoint, fields kept, fields added
      <module>/               one folder per menu module (orders, invoices, ...)
        tools.py                the tool functions
        metrics.py              field lists and per-row calculations
        totals.py               totals over every page (only where the module needs them)
        scan.py                 reading every page of a list route (only where needed)
    shared/                 helpers used by more than one portal
    files/                  template download and confirmed bulk upload tools
  tests/
    helpers.py              shared test helpers (default user, run one tool)
    app/                    service tests
    tools/<portal>/         tool tests per portal; tools/files/ for the upload tools
    fixtures/<portal>/      made-up backend replies used by the tool tests
    live_check/             tests of the live-check harness
  live_check/             question check against the real LLM (see its README)
  scripts/                one-off helpers
  docs/                   references and design notes
  frontend-multi/         the React web app
```

Other portals reuse the partner helpers (for example `tools/partner/orders/metrics.py`), so import them instead of copying.

## Run

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # set BACKEND_BASE_URL and LLM_API_KEY
.venv\Scripts\uvicorn app.main:app --port 8019
.venv\Scripts\python -m pytest
```

To use Redis and Postgres set `REDIS_URL` and `DATABASE_URL` in `.env`, then run `python scripts/check_services.py` to check both against the real servers (it also creates the tables).

`BACKEND_BASE_URL` is the gateway including `/api/v1`, for example `http://localhost:8000/api/v1`.

## API

- `GET /health`
- `GET /tools` shows which tools the caller may use. Needs `Authorization: Bearer <the user's DMS token>`.
- `POST /chat` with `{"message": "...", "session_id": "optional"}` and the same header. Returns `{session_id, answer, sources, tool_calls}`. Sessions are kept in memory and lost on restart.

### Testing without sending a header

Set `DEV_BEARER_TOKEN=<a DMS access token>` in `.env`. Requests that send no `Authorization` header then use it, so `/docs` works with the field left empty. A real header always wins, and the token is only used for requests from the same machine. It is re-read on every request, so you can paste a fresh one without restarting. Tokens expire, so when you see `Invalid or expired token`, log in again and replace it. Keep it empty in any shared or deployed environment.

## How it stays safe

1. **Reviewed tools only.** Tools are the `@partner_tool` and `@dealer_tool` functions in the `tools/` package (`tools/partner/`, `tools/dealer/`). Each makes one GET (through `call()`, which is GET-only) to one backend path, with only the arguments in its signature. File tools are a separate registry: they may POST only multipart to the fixed bulk-upload paths, only for a file the user attached and confirmed.
2. **Portal lock.** A tool lists the portals (PARTNER, DEALER) that may use it, and `tools_for()` returns only those for the user's org type.
3. **Menu lock.** At the start of each chat request the user's `/auth/menu` is read, and a tool is bound to the model (`llm.bind_tools(...)`) only if the user can view its `module`.
4. **User's own token.** Every call uses the caller's token, so the backend's own scoping still applies. `org_id` in paths comes from the user's profile, never from the model.
5. **Trimmed and redacted.** Rows are capped, secrets are dropped, and mobile and email are masked.
6. **GET-only question tools.** `call()` can only build GET requests, and a test checks this. File tools are a separate registry (see "Uploading files from chat").

## Uploading files from chat

A user can attach a spreadsheet to the chat and have the assistant upload it as a bulk upload. Each upload kind is the backend's own bulk route, offered only to the roles the backend allows:

| Kind | Who (org type, role) | Backend route | Attach with the sheet |
|---|---|---|---|
| `products` (partner catalog) | Partner users with the product menu (PRT003) | `POST /partner/products/bulk-upload` | a `.zip` of images/documents when the sheet names files |
| `dealers` (Dealers, Sub-Dealers, Retailers) | Partner Admin, TSM, ASM, ZM; Dealer, Dealer Admin; Sub-Dealer Admin; and the platform admins (Super Admin, Platform Admin, Admin) | `POST /dealers/bulk-upload` | an optional documents `.zip` |
| `partners` | the platform admins (Super Admin, Platform Admin, Admin) | `POST /partners/bulk-upload` | an optional documents `.zip` |
| `non_partner_products` (a dealer's brand products) | Dealer, Dealer Admin | `POST /non-partner-products/bulk-upload` | the images `.zip` (required), at least one Brand Authorization `.pdf` and one Agency Credentials `.pdf` (required), licence `.pdf`s (optional); the user also gives the brand name |

The backend decides what each caller may create: a Dealer's upload is forced to Sub-Dealers under itself, a Sub-Dealer Admin's to Retailers, a partner-tier caller's to its own partner. The platform admins choose the partner and parent per row in the sheet, and the backend validates each id. A Partner Admin is not offered partner upload although the backend guard would allow it. Each brand product becomes a request that is reviewed before it goes live. Fix proposals (`propose_edits`) and row readers exist for product and dealer sheets only; for the other kinds the user fixes the failed-rows file and attaches it again.

### The flow

1. The assistant offers the template (a downloadable file) for the kind of upload.
2. The user attaches a `.csv` or `.xlsx` (and, where needed, a `.zip` of images or documents) with the attach button. No message is needed.
3. The service inspects the sheet (kind, row count, missing or extra columns, empty rows) and the assistant summarises it.
4. A confirm card appears ("Upload N rows now"). Only the user's click on that button confirms the upload.
5. The assistant uploads with the user's own token and reports the counts.
6. If rows fail, the errors are explained in plain words (with the allowed values for lookup columns) and the failed rows are offered as a downloadable sheet in their original numbering.
7. If the fixes are safe, the assistant proposes them as an edit card (row, column, old value, new value, reason). The user clicks "Apply fixes and re-upload N rows" or "Reject".
8. After approval the assistant re-uploads only the corrected rows and reports the counts.

### Endpoints

All need `Authorization: Bearer <the user's DMS token>`.

- `POST /chat/files` uploads one file (multipart field `file`). Returns the file id, name, size and, for a sheet, the inspection.
- `GET /chat/files/{id}` downloads a file the assistant made or the user attached (owner only).
- `POST /chat/files/{id}/confirm` records the user's consent to upload that file.
- `DELETE /chat/files/{id}` deletes only that file. The web app's Cancel button deletes the sheet and, with a second call, its companion `.zip`.
- `POST /chat/files/{id}/edits/approve` applies the proposed edits to the working copy. The JSON body `{"proposal_id": "..."}` is required and must be the `proposal_id` of the `edit_proposal` card the user saw (a new id is generated every time a proposal is staged). Returns `{file_id, applied}`; `409` with `{detail}` when refused or when the proposal was replaced by a newer one; `422` when the id is missing or blank.
- `POST /chat/files/{id}/edits/reject` discards the proposed edits, with the same required `{"proposal_id": "..."}` body. Returns `{file_id, applied: 0}`.

Limits: a file is kept for 30 minutes; at most 10 pending files per user at a time (a chat turn carries at most 6) (templates and files already uploaded do not count; templates are capped separately at 3, the oldest replaced first); a sheet may have at most 10,000 data rows and 200 columns; the size limit is read from the backend's upload limit, with a 10 MB fallback; only `.csv`, `.xlsx`, `.zip` and `.pdf` are accepted (a `.pdf` must start with the PDF signature; the backend validates it fully).

### Streaming events and response fields

`POST /chat/stream` and `POST /chat` take `file_ids` (the files this turn may use). Besides `session`, `token`, `tool`, `followups` and `done`, the stream sends `files` (files made by this turn, such as templates and failed-rows sheets) and `card` (a confirm card or an edit proposal). The same data is in the `done` payload as `files` and `cards`. After `done`, the order is followups, then files, then cards. A `confirm_upload` card may carry `duplicate: true` when the same file was already uploaded; the UI shows its label as a warning.

### Safety rules

- Only the user's button confirms an upload or applies edits. The model cannot do either.
- File bytes never enter the model context. The model sees a summary; sensitive columns are masked and cannot be searched.
- Edits go to a working copy, never to the original, and only for lookup, fixed-choice or plain-text columns.
- There is no automatic retry of an upload. If a result is unknown (timeout, dropped connection), the assistant tells the user to check their list first before uploading again.

### Deployment note

The web framework spools the whole multipart body before our size check runs, so put a request-size cap in front of the service, for example nginx `client_max_body_size` set to roughly the largest allowed upload. nginx's default is 1 MB, which blocks real uploads, so it must be raised.

The file store keeps every file in memory and has no global memory cap: each user may hold up to 10 pending files of up to the backend's upload limit (25 MB by default), plus templates and already-uploaded files until they expire. Size the process memory for your expected number of concurrent uploaders.

### Known limits

- The file store is in memory: a restart loses pending files. It is also per process, so run a single process.
- Platform admins upload dealers and partners only. Their product-catalog upload does not exist in the backend (it is partner-only).
- The confirm click covers the sheet. For a dealer's brand products the model picks which attached PDF fills which slot and passes the brand name; the result echoes both, and every product is reviewed before it goes live.
- The confirm card for brand products appears only when the sheet, the images ZIP and at least two PDFs are attached in the same turn.
- None of the new kinds has live-UAT verification yet (templates per role, result shapes): it needs a fresh token.

### Tests and manual smoke test

- Backend: `pytest`. Web app: `cd frontend-multi && npm run typecheck` (there is no JS test runner).
- Manual smoke test (run by the controller, not in CI): set `BACKEND_BASE_URL` and `LLM_API_KEY` in `.env`, start the service, and sign in as a fresh partner (log in again; old tokens expire). Attach a sheet with one bad category, confirm, check the counts, approve the proposed fix, and check that only the corrected rows re-upload. Also attach a file with a wrong extension (refused), a `.pdf` that is not a PDF (refused), the same file twice (warning, no second upload), and a partner sheet as a Partner Admin (role message). As a Super Admin, upload a partner sheet and a dealer sheet with a Partner ID column; as a Dealer Admin, upload a brand-products sheet with the images ZIP and two PDFs.


## Adding a tool

1. Pick the module folder in `tools/<portal>/` (for example `tools/partner/orders/tools.py`), or add a new folder with a `tools.py` and an `__init__.py` that imports it, then list the folder in the portal's `__init__.py`.
2. Write an async function, decorate it with `@partner_tool(module="PRTxxx")` or `@dealer_tool(module="DLRxxx")`, and end it with `return await call(config, "/backend/path", dict(param=param, ...))`, listing the function's own parameters (never `locals()`: anything else in scope would leak into the query). The function name is the tool name, the docstring is what the model reads, and the type hints (`Text`, `Num`, `Choice`, `Required`, ...) become the argument schema. A `{placeholder}` in the path is filled from an argument of the same name; `{org_id}` comes from the logged-in user and must not be an argument. If a route takes the caller's own id as a query parameter, pass `context_query={"param": "org_id"}` to `call`. Tool names must be unique across both portals.
3. Run `pytest`. It calls every tool with a value for every argument and checks it sends exactly one GET with the user's token. Do not add the routes listed in the module docstrings (`orders/tools.py`, `network/tools.py`, ...) until the backend scopes them (doc 21).

`python scripts/generate_draft.py` lists the gateway's GET endpoints with a risk flag, as a checklist.

## Chat history and audit log (Postgres)

Optional. Set `DATABASE_URL=postgresql://user:password@host:5432/dbname` and every chat is stored (`app/history/`). The tables `conversations`, `messages` and `audit_log` are created at start-up. With it empty nothing is stored and the routes below answer 503.

- `GET /conversations?limit=20&offset=0` lists the caller's own chats, most recent first.
- `GET /conversations/{session_id}` returns one chat with its messages and citations. Missing and someone else's both answer 404.
- `DELETE /conversations/{session_id}` deletes the chat from the database and the Redis or memory copy.
- A chat continues where it left off: if the session's fast copy expired or the service restarted, the last turns are loaded back from the database.
- The audit log has one row per request: user, organisation, role, session, status, the tool names that ran (with ok or not), counts of characters and files, and the duration. It holds no question or answer text and no tool results, and it survives the deletion of a chat.
- A database problem never fails a chat: the write is logged (`history_unavailable`) and skipped.
- The messages are a permanent copy of business questions and answers. Set `HISTORY_RETENTION_DAYS` (chats) and `LOG_RETENTION_DAYS` (audit and usage rows) before production; 0 keeps everything. A background task purges every `RETENTION_CHECK_HOURS`. The schema is versioned with Alembic (`migrations/README.md`) and applied at start-up on Postgres.

## Tool-result cache

A read tool's result is reused for `TOOL_CACHE_SECONDS` (default 60, 0 turns it off). It saves the repeat reads of one question (the model calling the same tool twice, or the totals tools that read 20 to 30 pages) and identical reads started together make one backend call. It is kept in memory, or in Redis when `REDIS_URL` is set so every worker shares it (`app/core/cache.py`).

- What is kept is the finished tool result (already slimmed and redacted), never the backend's raw reply.
- Keys start with the user id and hold a hash of the token, so one user is never served another's result and a new login starts empty.
- Only successful reads are kept. After a bulk upload the user's cached reads are dropped, so the next question sees the new data. Data changed elsewhere (another screen, another user) can still show up to `TOOL_CACHE_SECONDS` late.
- A cache hit shows `"cached": true` in the citation. A Redis problem is just a miss.
- Two partner readers (`campaigns/metrics.py`, `inventory/metrics.py`) call the backend directly and are not cached yet.

## Limits and retries

**Limits and retries.** `app/core/limits.py` protects the service from overload. Chat requests are limited per user and per organisation in a one-minute window (`RATE_LIMIT_PER_USER_PER_MINUTE`, `RATE_LIMIT_PER_ORG_PER_MINUTE`, 0 = off); over the limit the answer is 429 with a `Retry-After` header. A gate caps concurrent LLM calls (`MAX_CONCURRENT_LLM_CALLS`) and backend reads, globally and per user (`MAX_CONCURRENT_BACKEND_CALLS`, `..._PER_USER`), so one heavy question cannot flood the DMS backend; a call that cannot get a slot within `GATE_WAIT_SECONDS` fails with a plain "busy, try again" message. Counters live in Redis when `REDIS_URL` is set (shared by every worker) and in memory otherwise; a broken Redis lets requests through. Gate caps are per process.

The user context (menu and profile) is cached per token for `TOKEN_CONTEXT_CACHE_SECONDS` (key = SHA-256 of the token; a revoked permission can show for up to that long; failed or partial results are never cached).

`app/core/idempotency.py`: a POST with an `Idempotency-Key` header (1-128 characters: letters, digits, `- _ . :`) returns the first 2xx answer on retry (header `Idempotent-Replay: true`), kept 24 hours per user and route. The same key while the first request runs, or with a different body, gets 409; errors release the key. `/chat/stream` is not replayed.

## Answers with charts, tables and insights

**Answers with charts and tables.** After the tools have run, `app/chat/blocks.py` turns their output into at most three
structured blocks (tables of list results, bar/line/pie charts of the groupings the totals tools already compute)
and returns them as `blocks` next to `sources`. They come from tool output only, never from the model's text, and carry
no ids, contact details or secrets. Each turn also returns `usage` (tokens of every model call, model name and the time of
each tool call), a `focus` (the last period and the names or business ids looked up, from `app/chat/focus.py`, kept in
the session store next to the turns so "last month?" and "and for him?" work), and every source carries the model's
tool `args`. `language` (en, hi, bn, ta, te, kn, ml, mr, gu, pa, or, as, ur) makes the assistant answer in that language
(names, codes and numbers stay as they are); without it the assistant replies in the language the user wrote in.
`ChatEngine(gate=...)` wraps each model call in `gate.llm()` (see `app/core/limits.py`).

## Feedback, saved reports, preferences and usage

**Feedback, saved reports, preferences and usage.** With `DATABASE_URL` set, four more small features use the same database (`app/history/features.py`, routes in `app/routes/`). `POST /feedback` records a thumbs up or down (with an optional reason of up to 500 characters) on an answer; one vote per user and answer, a second vote replaces the first. `scripts/export_feedback.py --i-understand-this-contains-business-data` writes the rated answers as JSONL (question, answer, tools, rating, reason; no user ids) as the seed of a regression question set. `POST /reports` pins an answer; `POST /reports/{id}/run` repeats its tool calls with fresh data (no model, the user's own role and menu lock apply, at most 8 calls, the tool cache is bypassed). `GET/PUT /preferences` keep the language, the default period and up to 10 favourite questions. `usage_events` records tokens and tool time per request; `GET /usage/me` shows the caller's totals and `GET /usage/summary` (Super Admin only) the totals per day, tool and organisation type. `DAILY_TOKEN_QUOTA_PER_USER` (default 0 = off) refuses a chat with 429 once the user's tokens for the UTC day are used up. Reasons, favourite questions and report answers are user or business text: they are stored, never logged.

## Export, alerts and insight cards

**Export, alerts and insight cards.** `POST /export` turns a stored answer (text, tables and charts) into an XLSX or a
PDF for the owner of the chat (needs `DATABASE_URL`); cells that start with `=`, `+`, `-` or `@` are neutralised, sheets
are capped at 5000 rows and PDFs at 30 pages. `GET /alerts` works out rules such as stuck orders, low or expiring stock,
overdue invoices and waiting payouts, per portal, from the existing read tools with the caller's own token and tool
locks; `POST /alerts/{rule_id}/snooze` and `/dismiss` hide a rule for that user (kept in the `alert_state` table, 503
without a database). Alerts are pulled when the app asks: scheduled reports and WhatsApp or e-mail delivery need a
long-lived background credential the backend does not give us, so they are out of scope. Answers can also carry up to
three deterministic insight cards (blocks of type `insight`, from `app/insights.py`) with figures copied from the tool output.

## Tracing with Langfuse

Optional. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env` (and `LANGFUSE_BASE_URL` for a self-hosted server) and every `/chat` question becomes one trace: the model calls and each tool call nested under it, with timings, token counts and the tool results. The chat session id becomes the Langfuse session and the user's id the Langfuse user. With the keys empty, tracing is off and nothing changes.

- Not sent: the user's bearer token and the LLM API key. Everything is masked first (`app/core/observability.py`): secret-looking fields are dropped and mobiles and emails are masked.
- Still sent: the question, the answer and the trimmed tool results, which are business data (orders, invoices, dealer names). Use a self-hosted Langfuse if that data must stay in your network.
- A tracing failure is logged and never breaks a chat.

## Known limits

- 115 tools: 68 Partner and 47 Dealer. Loyalty is left out on purpose: the loyalty service has no authentication.
- Dealer menu module ids (`DLRxxx`) come from the code seed. The live partner menu differed from its seed (doc 4), so check a real dealer's `GET /auth/menu`. A wrong id hides a tool, it never exposes one.
- Dealer tools never use `GET /dealers/` or `GET /dealers/{id}`: for non-partner callers they are unscoped and return PAN and bank data (doc 12).
- Super Admin (`tools/super_admin/`, org type `PLATFORM`, role "Super Admin"): 55 GET-only `admin_*` tools, gated by role only because no Super Admin menu has been captured. Not yet run against a real Super Admin login.
- Responses are capped at `DEFAULT_MAX_ROWS` and redacted, but not field-trimmed per tool, because response shapes haven't been reviewed against live data yet.
- The answer is returned in one piece, not streamed.
- Not yet run against a live backend or the real model.

## Web app (React)

The chat UI lives in `frontend/` (Vite + React + TypeScript). It talks to `POST /chat/stream` (Server-Sent Events).

```
frontend/src/
  api/         fetch client, SSE reader, types
  hooks/       useAuth (sign-in state), useChat (streaming conversation, retry)
  components/  LoginForm, ChatScreen, MessageList, MessageBubble, Markdown, Composer, Suggestions, CopyButton
  lib/         markdown (marked + DOMPurify), starter-question suggestions, safe storage
  styles/      index.css, markdown.css
```

- **Develop:** `cd frontend && npm install && npm run dev` (http://localhost:5173, proxies the API on :8019).
- **Ship:** `npm run build`, then the API serves `frontend/dist` at `/`. Without a build it falls back to `app/static/index.html`.
- **Check:** `npm run typecheck` and `npm test`.
