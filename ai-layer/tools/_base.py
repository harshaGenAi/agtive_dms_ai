"""Shared plumbing for the LangChain tools in this package.

Each tool is an async function decorated with a portal decorator (partner_tool, dealer_tool, ...).
The decorator turns it into a LangChain StructuredTool (name, description and JSON schema come from
the function name, docstring and type hints) and registers it in REGISTRY.

A tool body makes one call to `call(config, path, dict(...))`, which is the ONLY code that talks to
the backend. Tools can only issue GET requests (write_call is the sole POST helper), with the caller's
own token, to the path written in the tool. The model supplies only the arguments in the function
signature, and any value put into a path is refused if it is "." or "..".
{org_id}-style placeholders in a path come from the logged-in user, never from the model.

Run-time inputs (the user and the HTTP client) travel in `config["configurable"]`, which the model
never sees: {"user_ctx": UserContext, "http": httpx.AsyncClient}, and optionally "cache" and "flight"
(app/core/cache.py), which `call` uses to reuse a result for a few seconds, and "gate" (app/core/limits.py), which
caps how many backend requests run at once.
"""
from __future__ import annotations

import json
import logging
import re
from contextlib import nullcontext
from datetime import datetime, timezone
from email.message import Message
from typing import Annotated, Any, Callable, Literal, NamedTuple, Optional
from urllib.parse import quote

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from langchain_core.tools import tool as lc_tool
from pydantic import Field

from app.core.cache import cache_key
from app.core.config import settings
from app.core.limits import GateBusy
from app.session.context import UserContext
from app.core.trimmer import _rows_of, trim

logger = logging.getLogger(__name__)

CONTEXT_KEYS = {"org_id", "org_type", "user_id"}
_PLACEHOLDER_RE = re.compile(r"{(\w+)}")
_DOT_SEGMENTS = frozenset({".", ".."})
_DETAIL_STATUSES = (400, 413, 422)
_DETAIL_MAX = 200

REGISTRY: list[StructuredTool] = []

# What an order list needs. The backend sends about 60 fields per order (addresses, dispatch and invoice
# blocks, image links), which is ~1,800 tokens a row. The full order stays available from the get-order tools.
ORDER_LIST_FIELDS: list[Any] = [
    "order_id", "order_number", "order_status", "created_at", "expected_delivery_date", "priority",
    "requester_type", "dealer_name", "dealer_code", "farmer_name", "fpo_name", "seller_name", "partner_id",
    "territory", "payment_terms",
    "total_amount", "discount_amount", "coupon_discount", "points_discount", "total_discount", "tax_amount",
    "net_amount", "total_products", "total_quantity", "invoice_number",
    ("items", ["product_name", "ordered_qty", "unit_price", "discount_percent", "amount"]),
]

# Org types with no menu modules in the backend: only a role check can gate their tools.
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
                roles: tuple[str, ...] | None = None, extra_gate: bool = False) -> Callable:
    """Make an async function a LangChain tool and register it.

    module:     menu module id (e.g. PRT005). Offered only if the user's /auth/menu grants 'view' on it.
                None = portal only.
    portals:    org types that may use the tool.
    roles:      role names (case-insensitive) allowed to use it. No role known = no tool.
                Portals without menu modules MUST pass roles.
    register:   False builds the tool but keeps it out of REGISTRY, so it is never bound to the model.
    extra_gate: the caller applies its own gate on top (the sheet tools), so roles are not required.
                Use it for nothing else.
    Use the portal shortcuts below rather than calling this directly.
    """
    allowed_roles = tuple(r.strip().lower() for r in (roles or ()))
    gated_portals = sorted(set(portals) & ROLE_ONLY_PORTALS)

    def deco(fn: Callable) -> StructuredTool:
        if not extra_gate and not module and not allowed_roles and gated_portals:
            raise ValueError(f"{fn.__name__}: portals {gated_portals} have no menu "
                             "modules, so the tool must list the roles allowed to use it")
        t = lc_tool(fn, response_format="content_and_artifact")
        t.description = " ".join(t.description.split())  # docstring line breaks and indents are noise
        t.metadata = {"module": module, "portals": list(portals), "roles": list(allowed_roles)}
        t.handle_tool_error = True                            # a failing tool becomes text, not a crash
        t.handle_validation_error = _explain_validation_error  # so does a bad argument
        if register:
            REGISTRY.append(t)
        return t
    return deco


# Portal shortcuts. Each only fixes the portal (and passes module/roles through).
def partner_tool(module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """Partner portal tool. Menu modules look like PRT005. Give roles when the backend route is admin-only."""
    return portal_tool(module, ("PARTNER",), roles=roles)


def partner_action_tool(module: str | None) -> Callable:
    """Partner portal tool that CHANGES data (POST). Built but never registered, so it is never bound to the model."""
    return portal_tool(module, ("PARTNER",), register=False)


def dealer_tool(module: str | None) -> Callable:
    """Dealer portal tool. Menu modules look like DLR004."""
    return portal_tool(module, ("DEALER",))


def sub_dealer_tool(module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """Sub-Dealer portal tool. Menu modules look like SDL002. Roles: "Sub-Dealer Admin", "Sub-Dealer"."""
    return portal_tool(module, ("SUB_DEALER",), roles=roles)


def retailer_tool(module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """Retailer portal tool. Menu modules look like RET002. Roles: "Retailer Admin", "Retailer"."""
    return portal_tool(module, ("RETAILER",), roles=roles)


def farmer_tool(roles: tuple[str, ...]) -> Callable:
    """Farmer tool. No menu modules exist, so roles are required (role "Farmer")."""
    return portal_tool(None, ("FARMER",), roles=roles)


def influencer_tool(roles: tuple[str, ...]) -> Callable:
    """Influencer tool. No menu modules exist, so roles are required (role "Influencer")."""
    return portal_tool(None, ("INFLUENCER",), roles=roles)


def fpo_tool(roles: tuple[str, ...]) -> Callable:
    """FPO tool. No menu modules exist, so roles are required (role "Fpo")."""
    return portal_tool(None, ("FPO",), roles=roles)


def super_admin_tool() -> Callable:
    """Super Admin tool (org type PLATFORM, role "Super Admin"). Gated by role alone; the backend re-checks it."""
    return portal_tool(None, ("PLATFORM",), roles=("Super Admin",))


def tools_for(org_type: str | None, allowed_modules: set[str], role: str | None = None,
              registry: list[StructuredTool] | None = None) -> list[StructuredTool]:
    """Portal lock + menu lock + role lock: the tools this user may bind to the model.

    Fails closed: a tool that lists roles is offered only when the user's role is known and listed.
    `registry` defaults to REGISTRY; tools.files passes FILE_REGISTRY.
    """
    org = (org_type or "").upper()
    role_key = (role or "").strip().lower()

    def allowed(t: StructuredTool) -> bool:
        meta = t.metadata or {}
        module = meta.get("module")
        roles = meta.get("roles") or []
        return (org in meta.get("portals", [])
                and not (module and module not in allowed_modules)
                and not (roles and role_key not in roles))

    return [t for t in (REGISTRY if registry is None else registry) if allowed(t)]


# --- the one place that calls the backend ------------------------------------------------------
def _result(out: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """(content for the model, artifact for the app). The artifact carries the citation."""
    return json.dumps(out, default=str), {**out["source"], "ok": out["ok"]}


def _fail(message: str, source: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return _result({"ok": False, "error": message, "source": source})


def _path_segment(value: Any) -> str | None:
    """`value` as one safe URL path segment, or None if it must be refused.

    quote(safe="") encodes "/", "?" and "#", but a bare "." or ".." survives it and the HTTP client
    collapses it ("/orders/get-order/.." becomes "/orders"), which would let the model steer a
    "get one" tool to its parent route. Those values are refused.
    """
    text = str(value)
    if not text or text.strip() in _DOT_SEGMENTS:
        return None
    return quote(text, safe="")


class _Request(NamedTuple):
    ctx: UserContext
    http: httpx.AsyncClient
    path: str                  # the final path, placeholders filled
    args: dict[str, Any]       # tool arguments left after path placeholders are removed
    source: dict[str, Any]     # the citation, filled in once the path is known
    gate: Any = None           # app/core/limits.py Gate, when the chat engine passes one


def _prepare(config: RunnableConfig, path: str, args: dict[str, Any] | None,
             context_query: dict[str, str] | None = None) -> tuple[_Request | None, tuple[str, dict[str, Any]] | None]:
    """Shared by GET and POST: the signed-in user, the filled path, the cleaned arguments.

    Returns (request, None) or (None, a ready-made failure for the model).
    None and empty arguments are dropped. {org_id}-style placeholders in `path` come from the login;
    any other placeholder comes from `args` and goes through _path_segment. `context_query` maps a
    query parameter to a user-context key and overrides whatever the model sent for it.
    """
    conf = (config or {}).get("configurable", {})
    ctx: UserContext | None = conf.get("user_ctx")
    http: httpx.AsyncClient | None = conf.get("http")
    source: dict[str, Any] = {}  # the chat engine adds the tool name when it records the citation
    if ctx is None or http is None:
        return None, _fail("This tool was called without a signed-in user.", source)

    rest = {k: v for k, v in (args or {}).items() if k != "config" and v is not None and v != ""}
    ctx_vals = ctx.context_values()

    def no_account(key: str):
        return None, _fail(f"your account has no {key}, so this tool can't be used", source)

    values: dict[str, str] = {}
    for ph in _PLACEHOLDER_RE.findall(path):
        if ph in CONTEXT_KEYS:
            if ph not in ctx_vals:
                return no_account(ph)
            raw = ctx_vals[ph]
        elif ph in rest:
            raw = rest.pop(ph)
        else:
            return None, _fail(f"missing required parameter '{ph}'", source)
        segment = _path_segment(raw)
        if segment is None:
            return None, _fail(f"invalid value for '{ph}'", source)
        values[ph] = segment

    for param, ctx_key in (context_query or {}).items():
        if ctx_key not in ctx_vals:
            return no_account(ctx_key)
        rest[param] = ctx_vals[ctx_key]  # overrides anything the model sent

    return _Request(ctx, http, path.format(**values), rest, source, conf.get("gate")), None


def _response_failure(resp: httpx.Response, source: dict[str, Any], denied: str, refused: str):
    """A ready-made failure for an error status, or None when the response is fine."""
    if resp.status_code in (401, 403):
        return _fail(denied, source)
    if resp.status_code == 404:
        return _fail("Nothing found for that request.", source)
    if resp.status_code >= 400:
        return _fail(f"{refused} ({resp.status_code}).", source)
    return None


def _enrich_rows(payload: Any, enrich: Callable[[list[Any]], dict[str, Any] | None],
                 record: bool = False) -> dict[str, Any]:
    """Run `enrich` on the rows of a list response before they are slimmed. It adds figures to the rows in
    place and may return extra entries for the tool note. A response that is one record (a summary, say)
    is passed as a list of one."""
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    rows, _ = (None, None) if record else _rows_of(data)
    if rows is None and isinstance(data, dict):
        rows = [data]
    return (enrich(rows) or {}) if rows else {}


def package_result(payload: Any, source: dict[str, Any], fields=None, enrich=None, record: bool = False,
                   note: dict[str, Any] | None = None):
    """The (json text, source) a tool returns, built from a backend-style payload ({"data": ..., "total": ...}).

    `_send_tool_request` uses it for one response. A tool that gathers its own rows (several pages, or several
    calls) uses it too, so its answer is slimmed, enriched and redacted the same way. `note` adds entries to the
    tool note, for example how many pages were read."""
    extras = _enrich_rows(payload, enrich, record) if enrich else {}
    data, trimmed = trim(payload, fields, settings.DEFAULT_MAX_ROWS, record)
    trimmed.update(extras)
    trimmed.update(note or {})
    return _result({"ok": True, "data": data, "note": trimmed, "source": source})


async def _send_tool_request(req: _Request, method: str, denied: str, refused: str, fields=None, enrich=None,
                             record: bool = False, **kw):
    """Send the request and turn the answer into (json text, source). Never raises for backend problems."""
    req.source.update(endpoint=f"{method} {req.path}",
                      fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        # With a gate, the request waits for a free backend slot (bounded), so one user cannot flood the backend.
        async with (req.gate.backend(req.ctx.user_id) if req.gate else nullcontext()):
            resp = await req.http.request(
                method, f"{settings.base_url}{req.path}", headers={"Authorization": f"Bearer {req.ctx.token}"},
                timeout=settings.REQUEST_TIMEOUT_SECONDS, **kw)
    except GateBusy as e:
        return _fail(str(e), req.source)
    except httpx.HTTPError as e:
        logger.warning("tool_backend_unreachable", extra={"path": req.path, "error": type(e).__name__})
        return _fail("The backend could not be reached.", req.source)

    if failure := _response_failure(resp, req.source, denied, refused):
        return failure
    try:
        payload = resp.json()
    except ValueError:
        return _fail("The backend returned a non-JSON response.", req.source)

    return package_result(payload, req.source, fields, enrich, record)


async def call(config: RunnableConfig, path: str, args: dict[str, Any] | None = None,
               context_query: dict[str, str] | None = None, fields: list[Any] | None = None,
               enrich: Callable[[list[Any]], dict[str, Any] | None] | None = None, record: bool = False):
    """GET `path` with the caller's token and return (json text, source) for the tool message.

    `args` is an explicit dict of the tool's parameters, e.g. `dict(search=search, limit=limit)`.
    Never pass locals(). `context_query` maps a query parameter to a user-context key, e.g.
    {"parent_dealer_id": "org_id"}; the value comes from the login, so the model cannot change it.
    `fields` keeps only those fields of each row (see trimmer._project), so a long list does not flood the model.
    `enrich` adds worked-out figures to the rows before they are slimmed (list it in `fields` to keep them),
    and returns extra entries for the note. See tools/partner/order_metrics.py.
    `record=True` says the answer is one record (an order has an "items" key, which would otherwise make it
    look like a list).
    """
    req, failure = _prepare(config, path, args, context_query)
    if failure:
        return failure

    async def fetch():
        return await _send_tool_request(req, "GET", "You don't have access to this data.",
                                        "The backend returned an error", fields=fields, enrich=enrich, record=record,
                                        params=req.args)

    conf = (config or {}).get("configurable", {})
    cache = conf.get("cache")
    if cache is None or cache.ttl <= 0 or not req.ctx.user_id:
        return await fetch()
    key = cache_key(req.ctx.user_id, req.ctx.token, [req.path, req.args, fields, _callable_id(enrich), record])
    if hit := await cache.get(key):
        return hit[0], {**hit[1], "cached": True}

    async def fetch_and_keep():
        result = await fetch()
        if result[1].get("ok"):  # a refusal or an outage is never kept
            await cache.set(key, result)
        return result

    flight = conf.get("flight")
    return await (flight.run(key, fetch_and_keep) if flight else fetch_and_keep())


def _callable_id(fn: Callable | None) -> str | None:
    """A stable name for the enrich function, so two tools that read the same route differently never share an entry."""
    code = getattr(fn, "__code__", None)
    if fn is None:
        return None
    return f"{fn.__module__}:{fn.__qualname__}:{code.co_firstlineno}" if code else repr(fn)


async def write_call(config: RunnableConfig, path: str, args: dict[str, Any] | None = None,
                     body_fields: tuple[str, ...] = ()):
    """POST `path` with the caller's token. The only write helper; `call` stays GET-only.

    Only the names in `body_fields` go into the JSON body (empty values dropped). The backend decides
    whether the caller's role may do this, so a non-admin gets a 403, mapped like in `call`.
    """
    req, failure = _prepare(config, path, args)
    if failure:
        return failure
    body = {k: req.args[k] for k in body_fields if k in req.args}
    return await _send_tool_request(req, "POST", "You don't have permission to do this.",
                                    "The backend refused the change", json=body)


# --- file helpers: used by the separate file-tool registry, never by `call` --------------------
class BackendError(Exception):
    """A backend call failed. `status` is the HTTP status, or 0 for a timeout. `message` is safe to show.

    `detail` is the backend's own explanation for a 400/413/422, scrubbed and trimmed; None if there is none.
    """

    def __init__(self, status: int, message: str, detail: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.detail = detail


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
            from app.files.bulk import scrub  # local import: app.bulk imports this module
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
    name = None
    if header := resp.headers.get("content-disposition"):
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


def _parse_json(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        raise BackendError(resp.status_code, "The backend returned a non-JSON response.") from None


async def fetch_bytes(ctx: UserContext, http: httpx.AsyncClient, path: str) -> tuple[bytes, str, str]:
    """GET `path` with the user's token. Returns (content, filename, content_type)."""
    resp = await _send(http, "GET", path, ctx.token, timeout=settings.REQUEST_TIMEOUT_SECONDS)
    return resp.content, _filename(resp, path), resp.headers.get("content-type", "application/octet-stream")


async def fetch_json(ctx: UserContext, http: httpx.AsyncClient, path: str,
                     params: dict | None = None) -> Any:
    """GET `path` with the user's token and return the parsed JSON."""
    resp = await _send(http, "GET", path, ctx.token, params=params, timeout=settings.REQUEST_TIMEOUT_SECONDS)
    return _parse_json(resp)


async def post_multipart(ctx: UserContext, http: httpx.AsyncClient, path: str,
                         files: dict[str, tuple[str, bytes, str]] | list[tuple[str, tuple[str, bytes, str]]],
                         timeout: float = 120, data: dict[str, str] | None = None) -> Any:
    """POST multipart `files` (and plain form `data`) with the user's token to the fixed `path`.

    `files` is a dict (one file per field) or a list of (field, file) pairs, for a field that takes
    several files. Returns the parsed JSON.
    """
    extra = {"data": data} if data else {}
    resp = await _send(http, "POST", path, ctx.token, files=files, timeout=timeout, **extra)
    return _parse_json(resp)