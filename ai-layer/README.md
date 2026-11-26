# Agtive AI Chat

A separate FastAPI app that answers partner questions in chat. It answers questions with read-only tools (the DMS backend's GET endpoints as LangChain tools), can upload a spreadsheet the user attached and confirmed, and can propose fixes to that spreadsheet which the user approves. It is outside `dms_backend-main` and changes nothing there.

## Run

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # set BACKEND_BASE_URL and ANTHROPIC_API_KEY
.venv\Scripts\uvicorn app.main:app --port 8019
.venv\Scripts\python -m pytest
```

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

A user can attach a spreadsheet to the chat and have the assistant upload it as a bulk product or dealer upload.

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

Limits: a file is kept for 30 minutes; at most 5 pending files per user at a time (templates and files already uploaded do not count; templates are capped separately at 3, the oldest replaced first); a sheet may have at most 10,000 data rows and 200 columns; the size limit is read from the backend's upload limit, with a 10 MB fallback; only `.csv`, `.xlsx` and `.zip` are accepted.

### Streaming events and response fields

`POST /chat/stream` and `POST /chat` take `file_ids` (the files this turn may use). Besides `session`, `token`, `tool`, `followups` and `done`, the stream sends `files` (files made by this turn, such as templates and failed-rows sheets) and `card` (a confirm card or an edit proposal). The same data is in the `done` payload as `files` and `cards`. After `done`, the order is followups, then files, then cards. A `confirm_upload` card may carry `duplicate: true` when the same file was already uploaded; the UI shows its label as a warning.

### Safety rules

- Only the user's button confirms an upload or applies edits. The model cannot do either.
- File bytes never enter the model context. The model sees a summary; sensitive columns are masked and cannot be searched.
- Edits go to a working copy, never to the original, and only for lookup, fixed-choice or plain-text columns.
- There is no automatic retry of an upload. If a result is unknown (timeout, dropped connection), the assistant tells the user to check their list first before uploading again.

### Deployment note

The web framework spools the whole multipart body before our size check runs, so put a request-size cap in front of the service, for example nginx `client_max_body_size` set to roughly the largest allowed upload. nginx's default is 1 MB, which blocks real uploads, so it must be raised.

The file store keeps every file in memory and has no global memory cap: each user may hold up to 5 pending files of up to the backend's upload limit (25 MB by default), plus templates and already-uploaded files until they expire. Size the process memory for your expected number of concurrent uploaders.

### Known limits

- The file store is in memory: a restart loses pending files. It is also per process, so run a single process.
- Super Admin and other platform roles cannot upload yet.
- Partners and non-partner bulk uploads are not covered.

### Tests and manual smoke test

- Backend: `pytest`. Web app: `cd frontend-multi && npm run typecheck` (there is no JS test runner).
- Manual smoke test (run by the controller, not in CI): set `BACKEND_BASE_URL` and `ANTHROPIC_API_KEY` in `.env`, start the service, and sign in as a fresh partner (log in again; old tokens expire). Attach a sheet with one bad category, confirm, check the counts, approve the proposed fix, and check that only the corrected rows re-upload. Also attach a PDF (refused), the same file twice (warning, no second upload), and a dealer sheet as a Super Admin (role message).


## Adding a tool

1. Pick the module file in `tools/partner/` or `tools/dealer/` (for example `tools/partner/orders.py`), or add a new file and import it in that folder's `__init__.py`.
2. Write an async function, decorate it with `@partner_tool(module="PRTxxx")` or `@dealer_tool(module="DLRxxx")`, and end it with `return await call(config, "/backend/path", locals())`. The function name is the tool name, the docstring is what the model reads, and the type hints (`Text`, `Num`, `Choice`, `Required`, ...) become the argument schema. A `{placeholder}` in the path is filled from an argument of the same name; `{org_id}` comes from the logged-in user and must not be an argument. If a route takes the caller's own id as a query parameter, pass `context_query={"param": "org_id"}` to `call`. Tool names must be unique across both portals.
3. Run `pytest`. It calls every tool with a value for every argument and checks it sends exactly one GET with the user's token. Do not add the routes listed in the module docstrings (`orders.py`, `network.py`, ...) until the backend scopes them (doc 21).

`python scripts/generate_draft.py` lists the gateway's GET endpoints with a risk flag, as a checklist.

## Tracing with Langfuse

Optional. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env` (and `LANGFUSE_BASE_URL` for a self-hosted server) and every `/chat` question becomes one trace: the model calls and each tool call nested under it, with timings, token counts and the tool results. The chat session id becomes the Langfuse session and the user's id the Langfuse user. With the keys empty, tracing is off and nothing changes.

- Not sent: the user's bearer token and the Anthropic key. Everything is masked first (`app/observability.py`): secret-looking fields are dropped and mobiles and emails are masked.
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
