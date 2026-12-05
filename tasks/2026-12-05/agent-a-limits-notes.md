# Agent A: limits, context cache, idempotency

## Built

| File | What |
|---|---|
| ai-layer/app/core/limits.py | `RateLimited`, `GateBusy`, `MemoryLimiter`, `RedisLimiter` (INCR+EXPIRE in one pipeline, fixed 60 s window, fail open), `NullLimiter`, `async create_limiter(redis_url, per_user=None, per_org=None)`, `rate_limit_dependency(limiter_or_getter, context_dependency)`, `Gate` (`llm()`, `backend(user_id)`), `NullGate`, `create_gate(...)` (sync) |
| ai-layer/app/session/context_cache.py | `MemoryContextCache`, `RedisContextCache`, `NullContextCache`, `async create_context_cache(redis_url, ttl)`; key `agtive:ai:ctx:{sha256(token)}`, value holds no token |
| ai-layer/app/session/context.py | `set_context_cache(cache)`; `build_context` checks the cache first. Cached only when /auth/menu AND /users/me both succeeded. No cache installed = old behaviour (existing tests that monkeypatch `main.build_context` are unaffected) |
| ai-layer/app/core/idempotency.py | `IdempotencyStore` (protocol), `MemoryIdempotencyStore`, `RedisIdempotencyStore`, `NullIdempotency`, `async create_idempotency(redis_url, ttl)`, `run_once(store, request, user_id, route, body_bytes, handler)` |
| ai-layer/tools/_base.py | `_Request` got a `gate` field (filled from `config["configurable"]["gate"]`); the HTTP request in `_send_tool_request` runs in `async with req.gate.backend(user_id)`; `GateBusy` becomes a normal `_fail("... is busy right now. Please try again in a moment.")`. No gate = unchanged |
| ai-layer/tests/app/test_limits.py, test_context_cache.py, test_idempotency.py | 83 tests (memory + fakeredis, fake clocks, concurrency, Redis down) |

Tests: my 3 files 83 passed; with tests/tools/test_core.py, tests/app/test_chat.py, tests/app/test_auth.py: 135 passed. No new dependencies (fastapi, redis, fakeredis already installed).

## New settings (app/core/config.py, under `# Limits (app/core/limits.py)`)

| Name | Default | Meaning |
|---|---|---|
| RATE_LIMIT_PER_USER_PER_MINUTE | 30 | chat requests per user per minute; 0 = off |
| RATE_LIMIT_PER_ORG_PER_MINUTE | 300 | same per organisation; 0 = off |
| MAX_CONCURRENT_LLM_CALLS | 8 | LLM calls at once per process; 0 = no cap |
| MAX_CONCURRENT_BACKEND_CALLS | 24 | backend requests at once per process; 0 = no cap |
| MAX_CONCURRENT_BACKEND_CALLS_PER_USER | 4 | backend requests at once per user per process; 0 = no cap |
| GATE_WAIT_SECONDS | 20 | longest wait for a slot, then `GateBusy` |
| TOKEN_CONTEXT_CACHE_SECONDS | 120 | user-context cache TTL; 0 = off |
| IDEMPOTENCY_TTL_SECONDS | 86400 | how long a first answer is replayable; 0 = off |

## Wiring for app/main.py

Imports:
```python
from app.core.idempotency import create_idempotency, run_once
from app.core.limits import create_gate, create_limiter, rate_limit_dependency
from app.session.context import UserContext, build_context, set_context_cache
from app.session.context_cache import create_context_cache
```

Lifespan, after `app.state.flight = SingleFlight()`:
```python
app.state.limiter = await create_limiter(settings.REDIS_URL)
app.state.gate = create_gate()
app.state.idempotency = await create_idempotency(settings.REDIS_URL, settings.IDEMPOTENCY_TTL_SECONDS)
app.state.context_cache = await create_context_cache(settings.REDIS_URL, settings.TOKEN_CONTEXT_CACHE_SECONDS)
set_context_cache(app.state.context_cache)
```
Shutdown (before the tool cache close is fine):
```python
set_context_cache(None)
await app.state.context_cache.close()
await app.state.idempotency.close()
await app.state.limiter.close()
```

Rate limit: declare once after `current_context`, use on /chat and /chat/stream only (not on history/files routes):
```python
rate_limited_context = rate_limit_dependency(lambda: app.state.limiter, current_context)
...
async def chat(req: ChatRequest, ctx: UserContext = Depends(rate_limited_context)): ...
async def chat_stream(req: ChatRequest, ctx: UserContext = Depends(rate_limited_context)): ...
```
It returns the same `UserContext`, raises 429 with `Retry-After`. (The limiter counts after authentication, so unauthenticated floods hit the 401 path, which is cheap; it also means the key is the real user id.)

Gate: pass `app.state.gate` to the engine (agent C) so it lands in `config["configurable"]["gate"]` and around LLM calls (`async with gate.llm():`). Tools already honour it.

Idempotency: wrap the body of each POST handler. Example for /chat (non-streaming):
```python
async def chat(req: ChatRequest, request: Request, ctx: UserContext = Depends(rate_limited_context)):
    async def handler():
        ...existing body, returns the response model/dict...
    return await run_once(app.state.idempotency, request, ctx.user_id, "POST /chat",
                          req.model_dump_json().encode(), handler)
```
- `route` string must include path ids: `f"POST /edits/{edit_id}/approve"`, `f"POST /confirm/{id}"`.
- File attach: pass a hash-able body, e.g. `body_bytes = content` (the file bytes already read) plus filename: `content + filename.encode()`; read the file first, then call `run_once` around the store+upload step.
- Do NOT wrap /chat/stream (streams are not replayed; documented in the module docstring). A client may still send the header there; it is ignored.
- The Idempotency-Key header must be allowed through CORS: add `"Idempotency-Key"` to `allow_headers` (if the CORS middleware lists headers explicitly) and `"Idempotent-Replay"`, `"Retry-After"` to `expose_headers` if the frontend should read them.
- 409 means "first still running" (has `Retry-After: 2`) or "same key, different body". Invalid key: 400.

## README paragraph (suggested, under "Project layout" plus a section "Limits and retries")

> **Limits and retries.** `app/core/limits.py` protects the service from overload. Chat requests are limited per user and per organisation in a one-minute window (`RATE_LIMIT_PER_USER_PER_MINUTE`, `RATE_LIMIT_PER_ORG_PER_MINUTE`, 0 = off); over the limit the answer is 429 with a `Retry-After` header. A gate caps concurrent LLM calls (`MAX_CONCURRENT_LLM_CALLS`) and backend reads, globally and per user (`MAX_CONCURRENT_BACKEND_CALLS`, `..._PER_USER`), so one heavy question cannot flood the DMS backend; a call that cannot get a slot within `GATE_WAIT_SECONDS` fails with a plain "busy, try again" message. Counters live in Redis when `REDIS_URL` is set (shared by every worker) and in memory otherwise; a broken Redis lets requests through. Gate caps are per process.
>
> The user context (menu and profile) is cached per token for `TOKEN_CONTEXT_CACHE_SECONDS` (key = SHA-256 of the token; a revoked permission can show for up to that long; failed or partial results are never cached).
>
> `app/core/idempotency.py`: a POST with an `Idempotency-Key` header (1-128 characters: letters, digits, `- _ . :`) returns the first 2xx answer on retry (header `Idempotent-Replay: true`), kept 24 hours per user and route. The same key while the first request runs, or with a different body, gets 409; errors release the key. `/chat/stream` is not replayed.

## .env.example lines

```
# Limits. 0 turns a limit off.
RATE_LIMIT_PER_USER_PER_MINUTE=30
RATE_LIMIT_PER_ORG_PER_MINUTE=300
MAX_CONCURRENT_LLM_CALLS=8
MAX_CONCURRENT_BACKEND_CALLS=24
MAX_CONCURRENT_BACKEND_CALLS_PER_USER=4
GATE_WAIT_SECONDS=20
# User context (menu and profile) reuse per token, seconds
TOKEN_CONTEXT_CACHE_SECONDS=120
# How long an Idempotency-Key replays the first answer, seconds
IDEMPOTENCY_TTL_SECONDS=86400
```

## Open points

- Gate caps are per process (asyncio), not cluster-wide; with N workers the real ceiling is N times the cap. A Redis semaphore was left out as over-engineering for now.
- A gate wait counts against the chat's total time; `GATE_WAIT_SECONDS` x tool calls could add up, so keep it under the request timeout. A timed-out tool call is a normal tool failure, the model may retry it (each retry waits again).
- `run_once` stores a non-`Response` handler result as status 200; if a route declares another `status_code`, return a `JSONResponse` from the handler instead.
- Idempotency "running" lock lasts 180 s: if a worker dies mid-request, retries get 409 until then.
- Rate limiting is by fixed window, so a burst at a window boundary can reach 2x the limit for a moment.
- Context cache: logout does not clear it (a logged-out token stays valid for up to the TTL in this layer; the backend still rejects it on tool calls).
- Full tests/ run was started but not awaited (the suite is slow while other agents edit); only the requested paths were run.
