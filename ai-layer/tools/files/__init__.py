"""File tools: bulk-upload template download, the confirmed bulk upload, sheet readers, and
propose_edits (stages edits on a working copy; only the user's Approve endpoint applies them).

These tools are kept in their own FILE_REGISTRY, never in REGISTRY, so the GET-only guarantee
of `tools_for()` / `call()` is untouched. The chat engine binds `file_tools_for(...)` next to
`tools_for(...)` only when a file store is available.

Gating is the same as for the read tools: portal (org type) + menu module + role, fail closed.
Who may upload what is defined ONCE here (upload_kinds); the attach endpoint uses it too. The sheet
readers and propose_edits are offered to anyone who may upload some kind, and each call then checks
the kind of the sheet it touches (sheet_kind_allowed). The backend re-checks the role and scopes
every upload to the caller's own token.
"""
from __future__ import annotations

from typing import Callable

from langchain_core.tools import StructuredTool

from .._base import portal_tool, tools_for

FILE_REGISTRY: list[StructuredTool] = []

# Product bulk upload: the Partner portal's catalog module.
PRODUCT_UPLOAD_MODULE = "PRT003"
PRODUCT_UPLOAD_PORTALS = ("PARTNER",)
# Roles the backend's dealer bulk upload accepts that exist on the PARTNER / DEALER / SUB_DEALER portals.
# Super Admin / Platform Admin / Admin are deliberately left out: uploading for a chosen partner is deferred.
DEALER_UPLOAD_ROLES = ("Partner Admin", "TSM", "ASM", "ZM", "Dealer", "Dealer Admin", "Sub-Dealer Admin")
DEALER_UPLOAD_PORTALS = ("PARTNER", "DEALER", "SUB_DEALER")
SHEET_TOOL_PORTALS = tuple(dict.fromkeys(PRODUCT_UPLOAD_PORTALS + DEALER_UPLOAD_PORTALS))
_SHEET_GATE = "any_upload_kind"  # metadata flag: offered when upload_kinds(...) is not empty


def upload_kinds(org_type: str | None, allowed_modules: set[str] | None, role: str | None) -> set[str]:
    """Bulk-upload kinds this user may use. Super Admin / platform roles get none (deferred)."""
    kinds: set[str] = set()
    org = (org_type or "").upper()
    if org in PRODUCT_UPLOAD_PORTALS and PRODUCT_UPLOAD_MODULE in (allowed_modules or set()):
        kinds.add("products")
    if (role or "").strip().lower() in {r.lower() for r in DEALER_UPLOAD_ROLES} and org in DEALER_UPLOAD_PORTALS:
        kinds.add("dealers")
    return kinds


def sheet_kind_allowed(ctx, kind: str | None) -> bool:
    """May this user read / propose edits on a sheet of this kind? Same rules as uploading it."""
    return kind in upload_kinds(ctx.org_type, ctx.allowed_modules, ctx.role)


def file_tool(portals: tuple[str, ...], module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """Like portal_tool, but the tool goes into FILE_REGISTRY and never into REGISTRY."""
    build = portal_tool(module, portals, register=False, roles=roles)

    def deco(fn: Callable) -> StructuredTool:
        t = build(fn)
        FILE_REGISTRY.append(t)
        return t
    return deco


def sheet_tool(fn: Callable) -> StructuredTool:
    """A sheet reader / propose_edits: offered to anyone who may upload SOME kind; the tool itself must
    check the sheet's kind with sheet_kind_allowed."""
    t = file_tool(SHEET_TOOL_PORTALS, None)(fn)
    t.metadata = {**(t.metadata or {}), _SHEET_GATE: True}
    return t


def file_tools_for(org_type: str | None, allowed_modules: set[str], role: str | None) -> list[StructuredTool]:
    """The file tools this user may bind: same portal/module/role rules as tools_for(), and the sheet
    tools only for users who may upload at least one kind."""
    can_upload = bool(upload_kinds(org_type, allowed_modules, role))
    return [t for t in tools_for(org_type, allowed_modules, role, registry=FILE_REGISTRY)
            if can_upload or not (t.metadata or {}).get(_SHEET_GATE)]


from . import uploads  # noqa: E402,F401  (imported for its side effect: registering the tools)
from . import sheet_read  # noqa: E402,F401  (registers the sheet reader tools)
from . import edits  # noqa: E402,F401  (registers propose_edits; staging only, nothing applies edits)

__all__ = ["FILE_REGISTRY", "file_tool", "file_tools_for", "sheet_tool", "sheet_kind_allowed", "upload_kinds",
           "DEALER_UPLOAD_ROLES", "DEALER_UPLOAD_PORTALS", "PRODUCT_UPLOAD_MODULE", "PRODUCT_UPLOAD_PORTALS",
           "uploads"]
