"""Bulk-upload template headers (cached) and the backend's upload size limit."""
from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.core.config import settings
from app.files.sheets import SheetError, parse_sheet
from app.session.context import UserContext
from tools._base import BackendError, fetch_bytes, fetch_json

logger = logging.getLogger(__name__)

TEMPLATE_PATHS = {
    "products": "/partner/products/bulk-upload/template",
    "dealers": "/dealers/bulk-upload/template",
    "partners": "/partners/bulk-upload/template",
    "non_partner_products": "/non-partner-products/bulk-upload/template",
}
UPLOAD_LIMIT_PATH = "/admin/settings/upload-limit"

# cache key -> (expires_at, headers). The product template is the same for every user, so it is keyed by
# kind alone. The backend serves a different DEALER template per caller (a Dealer gets the sub-dealer
# template, a Sub-Dealer Admin the retailer one, PARTNER-org callers no Partner ID column...), so dealer
# templates are keyed by (kind, org_type, role). The fetch itself always uses the asking user's token.
_CACHE: dict[tuple, tuple[float, list[str]]] = {}


def _cache_key(ctx: UserContext, kind: str) -> tuple:
    if kind == "dealers":
        return (kind, ctx.org_type or "", (ctx.role or "").lower())
    return (kind,)


def _with_extension(name: str, content_type: str) -> str:
    if name.lower().endswith((".csv", ".xlsx")):
        return name
    return name + (".csv" if "csv" in (content_type or "").lower() else ".xlsx")


async def template_headers(ctx: UserContext, http: httpx.AsyncClient, kinds: set[str],
                           cache: dict | None = None, clock=time.monotonic) -> dict[str, list[str]]:
    """Header row of each requested kind's template. A kind that cannot be fetched or read is omitted."""
    store = _CACHE if cache is None else cache
    out: dict[str, list[str]] = {}
    for kind in sorted(kinds):
        path = TEMPLATE_PATHS.get(kind)
        if path is None:
            continue
        key = _cache_key(ctx, kind)
        hit = store.get(key)
        if hit and hit[0] > clock():
            out[kind] = list(hit[1])
            continue
        try:
            content, name, ctype = await fetch_bytes(ctx, http, path)
            headers = parse_sheet(content, _with_extension(name, ctype)).headers
        except (BackendError, SheetError) as e:
            logger.warning("template_unavailable", extra={"kind": kind, "error": type(e).__name__})
            continue
        if not headers:
            continue
        store[key] = (clock() + settings.TEMPLATE_CACHE_SECONDS, headers)
        out[kind] = list(headers)
    return out


async def upload_limit_mb(ctx: UserContext, http: httpx.AsyncClient) -> int:
    """The backend's file size limit in MB; the configured fallback on any failure."""
    try:
        body: Any = await fetch_json(ctx, http, UPLOAD_LIMIT_PATH)
        value = int(body["data"]["file_upload_size_limit_mb"])
        if value > 0:
            return value
    except (BackendError, KeyError, TypeError, ValueError):
        pass
    return settings.FALLBACK_UPLOAD_LIMIT_MB
