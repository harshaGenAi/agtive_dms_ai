"""Who is asking: org type/id and which menu modules they can view.

Built by calling the backend with the user's OWN token (GET /auth/menu and
/users/me). The JWT is read only as a fallback for org info; the backend still
verifies the token on every tool call, so a forged token gets nothing.

A finished context can be kept for a short time per token (app/session/context_cache.py); main.py installs the
cache at startup with `set_context_cache`. Without one, every call goes to the backend.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field

import httpx

from app.core.config import settings
from app.session.context_cache import ContextCache


@dataclass
class UserContext:
    token: str
    user_id: str | None = None
    org_id: str | None = None
    org_type: str | None = None
    role: str | None = None
    allowed_modules: set[str] = field(default_factory=set)

    def context_values(self) -> dict[str, str]:
        return {k: v for k, v in
                {"org_id": self.org_id, "org_type": self.org_type, "user_id": self.user_id}.items() if v}


def _jwt_claims(token: str) -> dict:
    try:
        body = token.split(".")[1]
        body += "=" * (-len(body) % 4)
        return json.loads(base64.urlsafe_b64decode(body))
    except Exception:
        return {}


def _view_modules(menu: list[dict]) -> set[str]:
    out: set[str] = set()
    for item in menu or []:
        for node in [item, *(item.get("sub_links") or [])]:
            perms = node.get("permissions") or {}
            if any(str(k).lower() == "view" and v for k, v in perms.items()):
                out.add(node["module_id"])
    return out


_cache: ContextCache | None = None


def set_context_cache(cache: ContextCache | None) -> None:
    """Install the context cache (None removes it)."""
    global _cache
    _cache = cache


async def build_context(token: str, client: httpx.AsyncClient | None = None) -> UserContext:
    """The user's context, from the cache when it has this exact token, else from the backend.

    A failed call raises before anything is cached, and a profile that could not be read (not a 200) is returned but
    not kept, so a half-built context is never served again.
    """
    cache = _cache if _cache is not None and _cache.ttl > 0 else None
    if cache is not None and (hit := await cache.get(token)) is not None:
        return hit
    ctx, complete = await _fetch_context(token, client)
    if cache is not None and complete:
        await cache.set(token, ctx)
    return ctx


async def _fetch_context(token: str, client: httpx.AsyncClient | None) -> tuple[UserContext, bool]:
    claims = _jwt_claims(token)
    ctx = UserContext(
        token=token, user_id=claims.get("sub"), org_id=claims.get("org_id"),
        org_type=claims.get("org_type"), role=claims.get("role"),
    )
    headers = {"Authorization": f"Bearer {token}"}
    complete = False
    own = client is None
    client = client or httpx.AsyncClient(timeout=settings.REQUEST_TIMEOUT_SECONDS)
    try:
        r = await client.get(f"{settings.base_url}/auth/menu", headers=headers)
        r.raise_for_status()
        ctx.allowed_modules = _view_modules(r.json().get("data") or [])
        r = await client.get(f"{settings.base_url}/users/me", headers=headers)
        if r.status_code == 200:
            me = r.json().get("data") or {}
            ctx.user_id = str(me.get("user_id") or ctx.user_id or "") or None
            ctx.org_id = me.get("org_id") or me.get("orgId") or ctx.org_id
            ctx.org_type = me.get("org_type") or me.get("orgType") or ctx.org_type
            role = me.get("role")  # the backend returns the role as an object or a plain name
            ctx.role = (role.get("name") if isinstance(role, dict) else role) or ctx.role
            complete = True
    finally:
        if own:
            await client.aclose()
    return ctx, complete
