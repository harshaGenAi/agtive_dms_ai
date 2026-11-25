"""Shared plumbing for the LangChain tools in this package.

Every tool is an async function decorated with @partner_tool(module=...). The decorator
turns it into a LangChain StructuredTool (name, description and JSON schema come from the
function name, docstring and type hints) and registers it in REGISTRY.

Each tool body is one call to `call(config, path, locals())`, which is the ONLY code that
talks to the backend. It can only issue GET requests, with the caller's own token, to the
path written in the tool. The model supplies only the arguments in the function signature.
{org_id}-style placeholders in a path come from the logged-in user, never from the model.

Run-time inputs (the user and the HTTP client) travel in `config["configurable"]`, which the
model never sees: {"user_ctx": UserContext, "http": httpx.AsyncClient}.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from email.message import Message
from typing import Annotated, Any, Callable, Literal, Optional
from urllib.parse import quote

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from langchain_core.tools import tool as lc_tool
from pydantic import Field

from app.config import settings
from app.session import UserContext
from app.trimmer import trim

logger = logging.getLogger(__name__)

CONTEXT_KEYS = {"org_id", "org_type", "user_id"}
_PLACEHOLDER_RE = re.compile(r"{(\w+)}")

REGISTRY: list[StructuredTool] = []

# Org types that have no menu modules in the backend: only a role check can gate their tools.
# PLATFORM is the Super Admin's org type; no Super Admin menu has been captured, so it is role-gated too.
ROLE_ONLY_PORTALS = frozenset({"FARMER", "INFLUENCER", "FPO", "PLATFORM"})


# --- argument type helpers: keep the tool signatures short -----------------------------------
def Text(desc: str):
    return Annotated[Optional[str], Field(description=desc)]


def Num(desc: str, ge: int | None = None, le: int | None = None):
    return Annotated[Optional[int], Field(description=desc, ge=ge, le=le)]


def Flag(desc: str):
    return Annotated[Optional[bool], Field(description=desc)]


def Choice(desc: str, *values):
    return Annotated[Optional[Literal[values]], Field(description=desc)]


def Required(desc: str):
    return Annotated[str, Field(description=desc, min_length=1)]


DateFrom = Text("Start date, YYYY-MM-DD")
DateTo = Text("End date, YYYY-MM-DD")
Skip = Num("Rows to skip, for paging", ge=0)
Limit = Num("Rows to return, 1 to 100", ge=1, le=100)
SortDir = Choice("Sort direction", "asc", "desc")


# --- registration ----------------------------------------------------------------------------
def _explain_validation_error(e: Exception) -> str:
    """Tell the model what was wrong with its arguments so it can retry correctly."""
    errors = e.errors() if hasattr(e, "errors") else []
    detail = "; ".join(f"{'.'.join(str(p) for p in err.get('loc', ()))}: {err.get('msg')}" for err in errors)
    return json.dumps({"ok": False, "error": f"Invalid arguments. {detail or str(e)}"})


def portal_tool(module: str | None, portals: tuple[str, ...], register: bool = True,
                roles: tuple[str, ...] | None = None) -> Callable:
    """Make an async function a LangChain tool and register it.

    `module` is the menu module id: the tool is offered only when the user's /auth/menu
    grants 'view' on it (None = portal only). `portals` are the org types that may use it.
    Use partner_tool / dealer_tool rather than calling this directly.
    `roles` are the role names (case-insensitive) allowed to use the tool, e.g. ("Retailer Admin",).
    A tool with roles is offered only when the user's role is one of them; no role known = no tool.
    Portals without menu modules (Farmer, Influencer, FPO) MUST pass roles, since module=None
    would otherwise offer the tool to every user of that type.
    register=False builds the tool but leaves it out of REGISTRY, so tools_for() never offers it
    to the model (used for the write tools, which are built but not bound yet).
    """
    allowed_roles = tuple(r.strip().lower() for r in (roles or ()))

    def deco(fn: Callable) -> StructuredTool:
        if not module and not allowed_roles and set(portals) & ROLE_ONLY_PORTALS:
            raise ValueError(f"{fn.__name__}: portals {sorted(set(portals) & ROLE_ONLY_PORTALS)} have no menu "
                             "modules, so the tool must list the roles allowed to use it")
        t = lc_tool(fn, response_format="content_and_artifact")
        t.description = " ".join(t.description.split())  # docstring line breaks and indents are noise for the model
        t.metadata = {"module": module, "portals": list(portals), "roles": list(allowed_roles)}
        t.handle_tool_error = True          # a failing tool becomes text for the model, not a crash
        t.handle_validation_error = _explain_validation_error  # so does a bad argument
        if register:
            REGISTRY.append(t)
        return t
    return deco


def partner_tool(module: str | None) -> Callable:
    """A tool for the Partner portal. Menu modules look like PRT005."""
    return portal_tool(module, ("PARTNER",))


def partner_action_tool(module: str | None) -> Callable:
    """A Partner portal tool that CHANGES data (POST). Built but NOT registered, so it is never
    bound to the model. To bind one later, register it deliberately behind a confirmation step."""
    return portal_tool(module, ("PARTNER",), register=False)


def dealer_tool(module: str | None) -> Callable:
    """A tool for the Dealer portal. Menu modules look like DLR004."""
    return portal_tool(module, ("DEALER",))


def sub_dealer_tool(module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """A tool for the Sub-Dealer portal. Menu modules look like SDL002. Roles: "Sub-Dealer Admin", "Sub-Dealer"."""
    return portal_tool(module, ("SUB_DEALER",), roles=roles)


def retailer_tool(module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """A tool for the Retailer portal. Menu modules look like RET002. Roles: "Retailer Admin", "Retailer"."""
    return portal_tool(module, ("RETAILER",), roles=roles)


def farmer_tool(roles: tuple[str, ...]) -> Callable:
    """A tool for Farmer users. No menu modules exist, so roles are required (role "Farmer")."""
    return portal_tool(None, ("FARMER",), roles=roles)


def influencer_tool(roles: tuple[str, ...]) -> Callable:
    """A tool for Influencer users. No menu modules exist, so roles are required (role "Influencer")."""
    return portal_tool(None, ("INFLUENCER",), roles=roles)


def fpo_tool(roles: tuple[str, ...]) -> Callable:
    """A tool for FPO users. No menu modules exist, so roles are required (role "Fpo")."""
    return portal_tool(None, ("FPO",), roles=roles)


def super_admin_tool() -> Callable:
    """A tool for the Super Admin (org type PLATFORM, role "Super Admin"). No menu modules are used,
    so the tool is gated by role alone. The backend still re-checks the role on every call."""
    return portal_tool(None, ("PLATFORM",), roles=("Super Admin",))


def tools_for(org_type: str | None, allowed_modules: set[str], role: str | None = None,
              registry: list[StructuredTool] | None = None) -> list[StructuredTool]:
    """Portal lock + menu lock + role lock: the tools this user may bind to the model.

    Fails closed: a tool that lists roles is offered only when the user's role is known and listed.
    `registry` defaults to REGISTRY (the GET-only tools); tools.files passes FILE_REGISTRY.
    """
    out = []
    role_key = (role or "").strip().lower()
    for t in (REGISTRY if registry is None else registry):
        meta = t.metadata or {}
        if (org_type or "").upper() not in meta.get("portals", []):
            continue
        module = meta.get("module")
        if module and module not in allowed_modules:
            continue
        roles = meta.get("roles") or []
        if roles and role_key not in roles:
            continue
        out.append(t)
    return out


# --- the one place that calls the backend ------------------------------------------------------
def _result(out: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """(content for the model, artifact for the app). The artifact carries the citation."""
    return json.dumps(out, default=str), {**out["source"], "ok": out["ok"]}


def _fail(message: str, source: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return _result({"ok": False, "error": message, "source": source})


async def call(config: RunnableConfig, path: str, args: dict[str, Any] | None = None,
               context_query: dict[str, str] | None = None):
    """GET `path` with the caller's token and return (json text, source) for the tool message.

    `args` is the tool's arguments (pass `locals()`); None and empty values are dropped.
    `context_query` maps a query parameter to a user-context key, for routes that take the
    caller's own id as a query parameter, e.g. {"parent_dealer_id": "org_id"}. The value comes
    from the login, so the model cannot change it.
    Never raises for backend problems: the model gets a short error it can read.
    """
    conf = (config or {}).get("configurable", {})
    ctx: UserContext | None = conf.get("user_ctx")
    http: httpx.AsyncClient | None = conf.get("http")
    source: dict[str, Any] = {}  # the chat engine adds the tool name when it records the citation
    if ctx is None or http is None:
        return _fail("This tool was called without a signed-in user.", source)

    args = {k: v for k, v in (args or {}).items() if k != "config" and v is not None and v != ""}
    ctx_vals = ctx.context_values()
    values: dict[str, str] = {}
    for ph in _PLACEHOLDER_RE.findall(path):
        if ph in CONTEXT_KEYS:
            if ph not in ctx_vals:
                return _fail(f"your account has no {ph}, so this tool can't be used", source)
            values[ph] = quote(str(ctx_vals[ph]), safe="")
        elif ph in args:
            values[ph] = quote(str(args.pop(ph)), safe="")
        else:
            return _fail(f"missing required parameter '{ph}'", source)
    query = args
    for param, ctx_key in (context_query or {}).items():
        if ctx_key not in ctx_vals:
            return _fail(f"your account has no {ctx_key}, so this tool can't be used", source)
        query[param] = ctx_vals[ctx_key]  # overrides anything the model might have sent
    final_path = path.format(**values)

    source.update(endpoint=f"GET {final_path}",
                  fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        resp = await http.get(
            f"{settings.base_url}{final_path}", params=query,
            headers={"Authorization": f"Bearer {ctx.token}"}, timeout=settings.REQUEST_TIMEOUT_SECONDS)
    except httpx.HTTPError as e:
        logger.warning("tool_backend_unreachable", extra={"path": path, "error": type(e).__name__})
        return _fail("The backend could not be reached.", source)

    if resp.status_code in (401, 403):
        return _fail("You don't have access to this data.", source)
    if resp.status_code == 404:
        return _fail("Nothing found for that request.", source)
    if resp.status_code >= 400:
        return _fail(f"The backend returned an error ({resp.status_code}).", source)
    try:
        payload = resp.json()
    except ValueError:
        return _fail("The backend returned a non-JSON response.", source)

    data, note = trim(payload, None, settings.DEFAULT_MAX_ROWS)
    return _result({"ok": True, "data": data, "note": note, "source": source})


async def write_call(config: RunnableConfig, path: str, args: dict[str, Any] | None = None,
                     body_fields: tuple[str, ...] = ()):
    """POST `path` with the caller's token. The only write helper; `call` stays GET-only.

    Placeholders in `path` are filled like in `call`. Only the names in `body_fields` go into the
    JSON body (empty values dropped); everything else in `args` is ignored. The backend decides
    whether the caller's role may do this, so a non-admin gets a 403, mapped like in `call`.
    """
    conf = (config or {}).get("configurable", {})
    ctx: UserContext | None = conf.get("user_ctx")
    http: httpx.AsyncClient | None = conf.get("http")
    source: dict[str, Any] = {}
    if ctx is None or http is None:
        return _fail("This tool was called without a signed-in user.", source)

    args = {k: v for k, v in (args or {}).items() if k != "config" and v is not None and v != ""}
    ctx_vals = ctx.context_values()
    values: dict[str, str] = {}
    for ph in _PLACEHOLDER_RE.findall(path):
        if ph in CONTEXT_KEYS:
            if ph not in ctx_vals:
                return _fail(f"your account has no {ph}, so this tool can't be used", source)
            values[ph] = quote(str(ctx_vals[ph]), safe="")
        elif ph in args:
            values[ph] = quote(str(args[ph]), safe="")
        else:
            return _fail(f"missing required parameter '{ph}'", source)
    body = {k: args[k] for k in body_fields if k in args}
    final_path = path.format(**values)

    source.update(endpoint=f"POST {final_path}",
                  fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        resp = await http.post(
            f"{settings.base_url}{final_path}", json=body,
            headers={"Authorization": f"Bearer {ctx.token}"}, timeout=settings.REQUEST_TIMEOUT_SECONDS)
    except httpx.HTTPError as e:
        logger.warning("tool_backend_unreachable", extra={"path": path, "error": type(e).__name__})
        return _fail("The backend could not be reached.", source)

    if resp.status_code in (401, 403):
        return _fail("You don't have permission to do this.", source)
    if resp.status_code == 404:
        return _fail("Nothing found for that request.", source)
    if resp.status_code >= 400:
        return _fail(f"The backend refused the change ({resp.status_code}).", source)
    try:
        payload = resp.json()
    except ValueError:
        return _fail("The backend returned a non-JSON response.", source)

    data, note = trim(payload, None, settings.DEFAULT_MAX_ROWS)
    return _result({"ok": True, "data": data, "note": note, "source": source})


# --- file helpers: used by the separate file-tool registry, never by `call` --------------------
class BackendError(Exception):
    """A backend call failed. `status` is the HTTP status, or 0 for a timeout. `message` is safe to show.

    `detail` is the backend's own explanation for a 400/413/422 (e.g. "Could not parse file: ..."),
    scrubbed of personal data and trimmed; None when there is none.
    """

    def __init__(self, status: int, message: str, detail: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.detail = detail


_DETAIL_STATUSES = (400, 413, 422)
_DETAIL_MAX = 200


def _error_detail(resp: httpx.Response) -> str | None:
    """The backend's string `message` or `detail` for a 400/413/422, scrubbed and trimmed. Never logged."""
    if resp.status_code not in _DETAIL_STATUSES:
        return None
    try:
        body = resp.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    for key in ("message", "detail"):
        value = body.get(key)
        if isinstance(value, str) and value.strip():
            from app.bulk import scrub  # local import: app.bulk imports this module
            return scrub(value.strip())[:_DETAIL_MAX]
    return None


def _status_error(status: int, detail: str | None = None) -> BackendError:
    if status in (401, 403):
        return BackendError(status, "You don't have access to this.")
    if status == 404:
        return BackendError(status, "Nothing found for that request.")
    return BackendError(status, f"The backend returned an error ({status}).", detail)


def _filename(resp: httpx.Response, path: str) -> str:
    """Name from Content-Disposition (RFC 6266/2231 aware), else the last path segment."""
    header = resp.headers.get("content-disposition")
    name = None
    if header:
        msg = Message()
        msg["content-disposition"] = header
        name = msg.get_filename()
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name or path.rstrip("/").rsplit("/", 1)[-1]


async def _send(http: httpx.AsyncClient, method: str, path: str, token: str, **kw) -> httpx.Response:
    try:
        resp = await http.request(method, f"{settings.base_url}{path}",
                                  headers={"Authorization": f"Bearer {token}"}, **kw)
    except httpx.TimeoutException as e:
        logger.warning("file_backend_timeout", extra={"path": path, "error": type(e).__name__})
        raise BackendError(0, "The backend did not answer in time.") from None
    except httpx.HTTPError as e:
        logger.warning("file_backend_unreachable", extra={"path": path, "error": type(e).__name__})
        raise BackendError(0, "The backend could not be reached.") from None
    if resp.status_code >= 400:
        logger.warning("file_backend_error", extra={"path": path, "status": resp.status_code})
        raise _status_error(resp.status_code, _error_detail(resp))
    return resp


async def fetch_bytes(ctx: UserContext, http: httpx.AsyncClient, path: str) -> tuple[bytes, str, str]:
    """GET `path` with the user's token. Returns (content, filename, content_type)."""
    resp = await _send(http, "GET", path, ctx.token, timeout=settings.REQUEST_TIMEOUT_SECONDS)
    return resp.content, _filename(resp, path), resp.headers.get("content-type", "application/octet-stream")


async def fetch_json(ctx: UserContext, http: httpx.AsyncClient, path: str,
                     params: dict | None = None) -> Any:
    """GET `path` with the user's token and return the parsed JSON."""
    resp = await _send(http, "GET", path, ctx.token, params=params, timeout=settings.REQUEST_TIMEOUT_SECONDS)
    try:
        return resp.json()
    except ValueError:
        raise BackendError(resp.status_code, "The backend returned a non-JSON response.") from None


async def post_multipart(ctx: UserContext, http: httpx.AsyncClient, path: str,
                         files: dict[str, tuple[str, bytes, str]], timeout: float = 120) -> Any:
    """POST multipart `files` with the user's token to the fixed `path`. Returns the parsed JSON."""
    resp = await _send(http, "POST", path, ctx.token, files=files, timeout=timeout)
    try:
        return resp.json()
    except ValueError:
        raise BackendError(resp.status_code, "The backend returned a non-JSON response.") from None
