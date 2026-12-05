"""AI chat service: answers questions about the Agtive backend with read-only tools, and can upload
a spreadsheet the user attached and confirmed.

Run: uvicorn app.main:app --port 8019
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
import logging
import re
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import openai
import httpx
from dotenv import dotenv_values
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, Field, StringConstraints, model_validator

from tools import tools_for
from tools.files import upload_kinds

from app.files.attachments import question_for
from app.chat.engine import ChatEngine
from app.core.config import settings
from app.files.edits import Edit, apply_edits
from app.files.store import FileNotFound, FileStore, FileStoreFull
from app.core.llm import create_llm
from app.core.observability import Tracing
from app.session.context import UserContext, build_context, set_context_cache
from app.session.context_cache import create_context_cache
from app.core.cache import SingleFlight, create_cache
from app.core.idempotency import create_idempotency, run_once
from app.core.limits import create_gate, create_limiter, rate_limit_dependency
from app.history import create_history
from app.history.retention import run_forever as retention_loop
from app.history.features import Features
from app.history.usage import QuotaExceeded
from app.routes import alerts as alerts_routes
from app.routes import export as export_routes
from app.routes import feedback as feedback_routes
from app.routes import preferences as preferences_routes
from app.routes import reports as reports_routes
from app.routes import usage as usage_routes
from app.session.store import MemoryStore, SessionOwnerError, create_store
from app.files.sheets import SheetError, inspect_sheet, parse_sheet
from app.files.templates import template_headers, upload_limit_mb

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
MAX_HISTORY_TURNS = 5
_memory_sessions = MemoryStore(max_turns=MAX_HISTORY_TURNS)
_sessions = _memory_sessions.data  # the in-memory sessions (used when REDIS_URL is not set); tests read this


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=settings.REQUEST_TIMEOUT_SECONDS)
    app.state.tracing = Tracing().start()
    app.state.files = FileStore(ttl=settings.FILE_TTL_SECONDS, max_per_user=settings.MAX_FILES_PER_USER)
    app.state.sessions = await create_store(settings.REDIS_URL, ttl=settings.SESSION_TTL_SECONDS,
                                            max_turns=MAX_HISTORY_TURNS, memory=_memory_sessions)
    app.state.history = await create_history(settings.DATABASE_URL)
    app.state.cache = await create_cache(settings.REDIS_URL, settings.TOOL_CACHE_SECONDS)
    app.state.flight = SingleFlight()
    app.state.features = Features.from_history(app.state.history)
    app.state.limiter = await create_limiter(settings.REDIS_URL)
    app.state.gate = create_gate()
    app.state.idempotency = await create_idempotency(settings.REDIS_URL, settings.IDEMPOTENCY_TTL_SECONDS)
    app.state.context_cache = await create_context_cache(settings.REDIS_URL, settings.TOKEN_CONTEXT_CACHE_SECONDS)
    set_context_cache(app.state.context_cache)
    retention = asyncio.create_task(retention_loop(app.state.history, settings.HISTORY_RETENTION_DAYS,
                                                   settings.LOG_RETENTION_DAYS, settings.RETENTION_CHECK_HOURS))
    yield
    retention.cancel()
    set_context_cache(None)
    await app.state.context_cache.close()
    await app.state.idempotency.close()
    await app.state.limiter.close()
    await app.state.cache.close()
    await app.state.history.close()
    await app.state.sessions.close()
    app.state.tracing.stop()
    await app.state.http.aclose()


app = FastAPI(title="Agtive AI Chat", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    expose_headers=["Idempotent-Replay", "Retry-After", "Content-Disposition"],
)


class ChatRequest(BaseModel):
    message: str = Field("", max_length=2000)
    # a sheet, its ZIP and the brand PDFs of a dealer's product upload
    file_ids: list[Annotated[str, Field(max_length=64)]] = Field(default_factory=list, max_length=6)
    # becomes part of a Redis key, so only plain characters
    session_id: str | None = Field(None, pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    # the language to answer in (en, hi, ta, ...); without it the saved preference, then the language of the question
    language: str | None = Field(None, pattern=r"^[a-z]{2}$")

    @model_validator(mode="after")
    def message_or_file(self) -> "ChatRequest":
        if not self.message.strip() and not self.file_ids:
            raise ValueError("Send a message or attach a file.")
        return self


_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _dev_token(request: Request) -> str | None:
    """Local-testing shortcut: DEV_BEARER_TOKEN from .env, re-read on every call so the
    token can be refreshed without a restart. Used only when the request sends no
    Authorization header AND comes from this machine; a real header always wins."""
    if not request.client or request.client.host not in _LOCAL_HOSTS:
        return None
    value = (dotenv_values(".env").get("DEV_BEARER_TOKEN") or settings.DEV_BEARER_TOKEN or "").strip()
    return value.removeprefix("Bearer ").strip() or None


async def current_context(request: Request, authorization: str | None = Header(default=None)) -> UserContext:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif not authorization and (dev := _dev_token(request)):
        token = dev
    else:
        raise HTTPException(401, "Missing bearer token")
    try:
        return await build_context(token, app.state.http)
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (401, 403):
            raise HTTPException(401, "Invalid or expired token") from None
        raise HTTPException(502, "Backend error while loading your profile") from None
    except httpx.HTTPError:
        raise HTTPException(502, "Backend could not be reached") from None


rate_limited_context = rate_limit_dependency(lambda: app.state.limiter, current_context)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=200)


@app.post("/auth/login")
async def login(req: LoginRequest):
    """Sign-in for the bundled web UI. Forwards the credentials to the backend's own
    /auth/login (BACKEND_BASE_URL) and returns only what the UI needs. The password is
    never logged or stored here."""
    try:
        r = await app.state.http.post(
            f"{settings.base_url}/auth/login", json={"email": req.email, "password": req.password})
    except httpx.HTTPError:
        raise HTTPException(502, "Backend could not be reached") from None
    try:
        body = r.json()
    except ValueError:
        raise HTTPException(502, f"Backend returned an error ({r.status_code})") from None
    data = body.get("data") or {}
    if r.status_code >= 400 or not data.get("access_token"):
        if data.get("mfa_token") or data.get("requires_2fa"):
            raise HTTPException(400, "This account uses 2FA, which this sign-in doesn't support yet.")
        msg = body.get("message") or f"Sign-in failed ({r.status_code})"
        raise HTTPException(401 if r.status_code in (400, 401, 403) else 502, msg)
    return {k: data.get(k) for k in ("access_token", "username", "email", "role", "org_type", "org_id")}


@app.get("/", include_in_schema=False)
async def ui():
    """The React app if it has been built (`npm run build` in frontend/), else the bundled basic page."""
    built = FRONTEND_DIST / "index.html"
    return FileResponse(built if built.exists() else Path(__file__).parent / "static" / "index.html")


if (FRONTEND_DIST / "assets").is_dir():  # hashed JS/CSS from the Vite build
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/health")
async def health():
    return {"service": "ai-chat", "status": "ok"}


@app.get("/tools")
async def my_tools(ctx: UserContext = Depends(current_context)):
    """What this user can ask about (tool names only)."""
    tools = tools_for(ctx.org_type, ctx.allowed_modules, ctx.role)
    return {"org_type": ctx.org_type, "tools": [{"name": t.name, "module": (t.metadata or {}).get("module")} for t in tools]}


def llm_error(e: Exception, ctx: UserContext) -> tuple[int, str]:
    """(HTTP status, user-facing message) for a failure while answering. Logs the cause."""
    if isinstance(e, openai.RateLimitError):
        logger.warning("llm_rate_limited")
        return 429, "The assistant is busy right now. Please try again in a moment."
    if isinstance(e, (openai.AuthenticationError, openai.PermissionDeniedError)):
        logger.error("llm_auth_failed")
        return 503, "The assistant is not configured correctly. Please contact support."
    if isinstance(e, (openai.APITimeoutError, openai.APIConnectionError)):
        logger.warning("llm_unreachable")
        return 502, "The assistant could not be reached. Please try again."
    if isinstance(e, openai.APIStatusError):  # overloaded, 5xx, bad request
        logger.error("llm_api_error", extra={"status": e.status_code})
        return 502, "The assistant had a problem answering. Please try again."
    logger.exception("chat_failed", extra={"user_id": ctx.user_id}, exc_info=e)
    return 500, "Something went wrong while answering. Please try again."


async def open_session(req: ChatRequest, ctx: UserContext) -> tuple[str, dict]:
    if not settings.LLM_API_KEY:
        raise HTTPException(503, "LLM_API_KEY is not configured")
    sid = req.session_id or str(uuid.uuid4())
    try:
        sess = await app.state.sessions.open(sid, ctx.user_id)
    except SessionOwnerError:
        raise HTTPException(403, "This session belongs to another user") from None
    history = app.state.history
    if history.enabled and not sess["turns"]:  # the fast copy is new or expired: continue from the database
        turns = await history.recent_turns(ctx.user_id, sid, 2 * MAX_HISTORY_TURNS)
        if turns:
            await app.state.sessions.seed(sid, sess, turns)
    return sid, sess


async def remember(sid: str, sess: dict, question: str, answer: str, focus: dict | None = None) -> None:
    await app.state.sessions.remember(sid, sess, question, answer, focus=focus)


async def chat_options(req: ChatRequest, ctx: UserContext) -> dict:
    """The per-request inputs of the engine: the answer language (asked for, or saved; English = mirror the user)."""
    language = req.language
    features = app.state.features
    if language is None and features is not None:
        saved = (await features.preferences.get(ctx.user_id)).get("language")
        language = saved if saved and saved != "en" else None
    return {"language": language}


async def check_quota(ctx: UserContext) -> None:
    features = app.state.features
    if features is None:
        return
    try:
        await features.usage.check_quota(ctx.user_id)
    except QuotaExceeded as e:
        raise HTTPException(429, f"Daily token limit reached ({e.used} of {e.limit}). It resets at 00:00 UTC.") from None


async def record_usage(ctx: UserContext, sid: str, result: dict) -> None:
    features = app.state.features
    if features is not None:
        tools = [{"tool": t.get("tool"), "ms": t.get("ms", 0)} for t in (result.get("usage") or {}).get("tool_ms") or []]
        await features.usage.record(ctx, sid, result.get("usage"), tools)


def public(result: dict) -> dict:
    """What the client gets: the answer and what goes with it, not the internal usage and focus."""
    return {k: v for k, v in result.items() if k not in ("usage", "focus")}


async def record_turn(ctx: UserContext, sid: str, req: ChatRequest, result: dict, started: float) -> None:
    await app.state.history.record_turn(
        ctx=ctx, session_id=sid, question=question_for(req.message), answer=result["answer"],
        sources=result.get("sources"), blocks=result.get("blocks"), files=len(req.file_ids),
        duration_ms=int((time.monotonic() - started) * 1000))
    await record_usage(ctx, sid, result)


async def record_failure(ctx: UserContext, sid: str, req: ChatRequest, status: int, started: float) -> None:
    await app.state.history.record_failure(
        ctx=ctx, session_id=sid, question_chars=len(req.message), files=len(req.file_ids), error_status=status,
        duration_ms=int((time.monotonic() - started) * 1000))


def new_engine() -> ChatEngine:
    return ChatEngine(create_llm(), app.state.http, app.state.tracing, files=app.state.files, cache=app.state.cache,
                      flight=app.state.flight, gate=app.state.gate)


@app.post("/chat")
async def chat(req: ChatRequest, request: Request, ctx: UserContext = Depends(rate_limited_context)):
    """The whole answer as JSON: {session_id, answer, followups, sources, tool_calls, files, cards, blocks}.

    A retry with the same Idempotency-Key header gets the first answer back instead of asking the model again."""
    async def handler():
        started = time.monotonic()
        await check_quota(ctx)
        sid, sess = await open_session(req, ctx)
        engine = new_engine()
        try:
            result = await engine.answer(ctx, sess["turns"], req.message, session_id=sid, file_ids=req.file_ids,
                                         focus=sess.get("focus"), **await chat_options(req, ctx))
        except Exception as e:
            status, message = llm_error(e, ctx)
            await record_failure(ctx, sid, req, status, started)
            raise HTTPException(status, message) from None
        # never store an empty user turn
        await remember(sid, sess, question_for(req.message), result["answer"], focus=result.get("focus"))
        await record_turn(ctx, sid, req, result, started)
        return {"session_id": sid, **public(result)}

    return await run_once(app.state.idempotency, request, ctx.user_id, "POST /chat",
                          req.model_dump_json().encode(), handler)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest, ctx: UserContext = Depends(rate_limited_context)):
    """Same as /chat, but sent as Server-Sent Events while the model writes.

    Events: `session` (session_id, first), `token` ({text}), `tool` ({name}: drop the text shown so far,
    the model is calling a tool), `done` (the final {answer, followups, sources, tool_calls, files, cards, blocks}),
    `followups` ({questions}: up to 3 suggested next questions, right after `done`), then `files`
    ({files}: downloadable files from this turn, only when there are any) and one `card` ({card}) per
    confirm-upload or edit-proposal card, or `error` ({status, detail}) if it fails after the stream has started.
    """
    started = time.monotonic()
    await check_quota(ctx)
    sid, sess = await open_session(req, ctx)  # auth / session errors are still plain HTTP errors
    engine = new_engine()
    options = await chat_options(req, ctx)

    async def events():
        yield sse("session", {"session_id": sid})
        try:
            async for ev in engine.stream(ctx, sess["turns"], req.message, session_id=sid, file_ids=req.file_ids,
                                          focus=sess.get("focus"), **options):
                if ev["type"] == "done":
                    result = ev["result"]
                    await remember(sid, sess, question_for(req.message), result["answer"], focus=result.get("focus"))
                    await record_turn(ctx, sid, req, result, started)
                    yield sse("done", {"session_id": sid, **public(result)})
                    yield sse("followups", {"questions": result["followups"]})
                    if files := result.get("files"):
                        yield sse("files", {"files": files})
                    for card in result.get("cards") or []:
                        yield sse("card", {"card": card})
                elif ev["type"] == "token":
                    yield sse("token", {"text": ev["text"]})
                else:
                    yield sse("tool", {"name": ev["name"]})
        except Exception as e:
            status, message = llm_error(e, ctx)
            await record_failure(ctx, sid, req, status, started)
            yield sse("error", {"status": status, "detail": message})

    # no-cache + X-Accel-Buffering keep proxies (nginx) from holding the stream back
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---- conversations: the user's own past chats (needs DATABASE_URL) ----
SESSION_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,128}$"


def history_store():
    if not app.state.history.enabled:
        raise HTTPException(503, "Chat history is not configured (DATABASE_URL is empty)")
    return app.state.history


@app.get("/conversations")
async def list_conversations(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                             ctx: UserContext = Depends(current_context)):
    """The caller's own chats, most recently used first: {items: [{id, title, message_count, created_at, updated_at}]}."""
    return {"items": await history_store().list_conversations(ctx.user_id, limit, offset)}


@app.get("/conversations/{session_id}")
async def get_conversation(session_id: str = PathParam(pattern=SESSION_ID_PATTERN), ctx: UserContext = Depends(current_context)):
    """One of the caller's chats with all its messages. Missing and someone else's both answer 404."""
    conv = await history_store().get_conversation(ctx.user_id, session_id)
    if conv is None:
        raise HTTPException(404, "Conversation not found")
    return conv


@app.delete("/conversations/{session_id}")
async def delete_conversation(session_id: str = PathParam(pattern=SESSION_ID_PATTERN),
                              ctx: UserContext = Depends(current_context)):
    """Delete one of the caller's chats (database and the fast copy). The audit log keeps its rows; they hold no text."""
    if not await history_store().delete_conversation(ctx.user_id, session_id):
        raise HTTPException(404, "Conversation not found")
    try:
        await app.state.sessions.open(session_id, ctx.user_id)  # owner check: only forget what is the caller's own
        await app.state.sessions.forget(session_id)
    except SessionOwnerError:
        pass
    return {"deleted": True}


# ---- optional features, each a router (needs DATABASE_URL where it stores something) ----
for _routes in (feedback_routes, reports_routes, preferences_routes, usage_routes, export_routes, alerts_routes):
    app.include_router(_routes.make_router(current_context))


# ---- chat files: attach, download, confirm, delete ----
# All handlers are `async def` on purpose: the FileStore has no lock and is only safe because every
# call to it happens on the one event loop. Never call it from threadpool code.
SHEET_EXTENSIONS = (".csv", ".xlsx")
FILE_EXTENSIONS = SHEET_EXTENSIONS + (".zip", ".pdf")
PDF_MAGIC = b"%PDF-"
DUPLICATE_WARNING = "This file has already been uploaded in this session; uploading it again may create duplicates."


def allowed_kinds(ctx: UserContext) -> set[str]:
    """Bulk-upload kinds this user may use (one definition: tools.files.upload_kinds)."""
    return upload_kinds(ctx.org_type, ctx.allowed_modules, ctx.role)


def _clean_name(name: str | None) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    return re.sub(r"[\x00-\x1f\x7f]", "", base).strip()[:200]


NO_USER_ID = "Files need a signed-in user with a user id; this account has none."


def _owner(ctx: UserContext) -> str:
    """The file owner for this caller. Fails closed: without a user id there is no file namespace."""
    if not ctx.user_id:
        raise HTTPException(403, NO_USER_ID)
    return ctx.user_id


def _owned_file(request: Request, ctx: UserContext, file_id: str):
    owner = _owner(ctx)
    try:
        return request.app.state.files.get(owner, file_id)
    except FileNotFound:
        raise HTTPException(404, "File not found or expired") from None


@app.post("/chat/files")
async def attach_file(request: Request, file: UploadFile = File(...), ctx: UserContext = Depends(current_context)):
    owner = _owner(ctx)
    name = _clean_name(file.filename)
    if not name.lower().endswith(FILE_EXTENSIONS):
        raise HTTPException(400, "Only .csv and .xlsx files can be attached (a .zip or .pdf only with a sheet).")
    limit = await upload_limit_mb(ctx, request.app.state.http) * 1024 * 1024
    # starlette has already spooled the body (to disk above 1 MB); read at most limit+1 bytes into memory
    if (file.size or 0) > limit:
        raise HTTPException(413, "That file is too large.")
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "That file is too large.")
    if not content:
        raise HTTPException(400, "That file is empty.")
    store: FileStore = request.app.state.files
    if name.lower().endswith(".pdf"):
        if not content.startswith(PDF_MAGIC):  # a cheap check that it is a PDF at all; the backend validates it fully
            raise HTTPException(400, "That file is not a valid PDF.")
        kind, inspection = "companion", None
    elif name.lower().endswith(".zip"):
        kind, inspection = "companion", None
    else:
        kind = "upload"
        try:
            sheet = parse_sheet(content, name)
        except SheetError as e:
            raise HTTPException(400, str(e)) from None
        kinds = allowed_kinds(ctx)
        templates = await template_headers(ctx, request.app.state.http, kinds) if kinds else {}
        inspection = inspect_sheet(sheet, templates, kinds, unavailable_kinds=kinds - templates.keys())
    try:
        stored = store.put(owner, name, content, kind=kind)
    except FileStoreFull:
        raise HTTPException(429, "Too many files attached; wait a few minutes or remove one.") from None
    if inspection is not None:
        if store.find_consumed_duplicate(owner, stored.sha256):
            inspection["warnings"] = [*inspection["warnings"], DUPLICATE_WARNING]
        stored.inspection = inspection
    logger.info("file_attached", extra={"user_id": ctx.user_id, "file_id": stored.file_id,
                                        "size": len(content), "kind": (inspection or {}).get("kind") or kind})
    return {"file_id": stored.file_id, "name": stored.name, "size": len(content), "inspection": inspection}


@app.get("/chat/files/{file_id}")
async def download_file(file_id: str, request: Request, ctx: UserContext = Depends(current_context)):
    f = _owned_file(request, ctx, file_id)
    ascii_name = re.sub(r'[^A-Za-z0-9._-]', "_", f.name) or "file"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(f.name, safe='')}"
    media = ("text/csv" if f.name.lower().endswith(".csv") else "application/octet-stream")
    # nosniff: the browser must never render a user's file as HTML/script, whatever its bytes look like
    return Response(f.content, media_type=media,
                    headers={"Content-Disposition": disposition, "X-Content-Type-Options": "nosniff"})


@app.post("/chat/files/{file_id}/confirm")
async def confirm_file(file_id: str, request: Request, ctx: UserContext = Depends(current_context)):
    """The user's consent for ONE bulk write of a clean, inspected sheet. A file that was already sent can
    be confirmed again (the duplicate card asks for that); it stays consumed, so the upload tool still
    needs override_duplicate, and the upload uses this confirmation up."""
    f = _owned_file(request, ctx, file_id)
    insp = f.inspection
    if f.kind not in ("upload", "working") or not insp or not insp.get("allowed") or insp.get("problem"):
        problem = (insp or {}).get("problem")
        raise HTTPException(409, f"This file cannot be confirmed ({problem})." if problem else "This file cannot be confirmed.")
    f.confirmed = True
    logger.info("file_confirmed", extra={"user_id": ctx.user_id, "file_id": f.file_id})
    return {"file_id": f.file_id, "confirmed": True}


class ProposalRef(BaseModel):
    """Names the proposal the user's card showed; a button can only act on that exact proposal."""
    proposal_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


STALE_PROPOSAL = "This proposal was replaced. Review the latest one."
# What apply_edits / openpyxl raise for a bad edit or an unreadable workbook. Anything else is a bug: 500.
APPLY_ERRORS = (ValueError, KeyError, zipfile.BadZipFile, InvalidFileException)


def _current_proposal(f, ref: ProposalRef) -> None:
    if f.proposal_id is None or ref.proposal_id != f.proposal_id:
        raise HTTPException(409, STALE_PROPOSAL)


@app.post("/chat/files/{file_id}/edits/approve")
async def approve_edits(file_id: str, ref: ProposalRef, request: Request,
                        ctx: UserContext = Depends(current_context)):
    return await run_once(app.state.idempotency, request, ctx.user_id, f"POST /chat/files/{file_id}/edits/approve",
                          ref.model_dump_json().encode(), lambda: _approve_edits(file_id, ref, request, ctx))


async def _approve_edits(file_id: str, ref: ProposalRef, request: Request, ctx: UserContext):
    """The user's Approve button: the ONLY place staged edits are applied, and only the proposal whose
    id the button carries. Applies them to the working copy and confirms it for the re-upload (one click
    for fixes + upload). All-or-nothing."""
    f = _owned_file(request, ctx, file_id)
    if f.kind != "working":
        raise HTTPException(409, "Only a failed-rows working copy can be edited.")
    if f.consumed:
        raise HTTPException(409, "This working copy was already uploaded, so it can no longer be changed.")
    _current_proposal(f, ref)
    if not f.staged:
        raise HTTPException(409, "There are no proposed changes to apply.")
    staged = list(f.staged)
    try:
        content = apply_edits(f.content, f.name, [Edit(**e) for e in staged])
    except APPLY_ERRORS as e:  # nothing has been changed; the message may hold cell or column text: never logged
        logger.warning("edits_apply_failed", extra={"error": type(e).__name__, "file_id": f.file_id,
                                                    "user_id": ctx.user_id})
        raise HTTPException(409, "The proposed changes could not be applied to this file; nothing was changed.") from None
    f.content, f.sha256 = content, hashlib.sha256(content).hexdigest()
    f.staged, f.proposal_id, f.confirmed = [], None, True
    logger.info("edits_approved", extra={"user_id": ctx.user_id, "file_id": f.file_id, "applied": len(staged)})
    return {"file_id": f.file_id, "applied": len(staged)}


@app.post("/chat/files/{file_id}/edits/reject")
async def reject_edits(file_id: str, ref: ProposalRef, request: Request,
                       ctx: UserContext = Depends(current_context)):
    return await run_once(app.state.idempotency, request, ctx.user_id, f"POST /chat/files/{file_id}/edits/reject",
                          ref.model_dump_json().encode(), lambda: _reject_edits(file_id, ref, request, ctx))


async def _reject_edits(file_id: str, ref: ProposalRef, request: Request, ctx: UserContext):
    """The user's Reject button: drop the named proposal; the file itself is untouched. A stale card
    (a newer proposal replaced it) gets 409 and cannot clear the newer one."""
    f = _owned_file(request, ctx, file_id)
    _current_proposal(f, ref)
    f.staged, f.proposal_id = [], None
    logger.info("edits_rejected", extra={"user_id": ctx.user_id, "file_id": f.file_id})
    return {"file_id": f.file_id, "applied": 0}


@app.delete("/chat/files/{file_id}")
async def delete_file(file_id: str, request: Request, ctx: UserContext = Depends(current_context)):
    request.app.state.files.delete(_owner(ctx), file_id)
    return {"file_id": file_id, "deleted": True}
