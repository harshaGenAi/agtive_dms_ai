"""File tools: bulk-upload template download, the confirmed bulk upload, sheet readers, and
propose_edits (stages edits on a working copy; only the user's Approve endpoint applies them).

These tools are kept in their own FILE_REGISTRY, never in REGISTRY, so the GET-only guarantee
of `tools_for()` / `call()` is untouched. The chat engine binds `file_tools_for(...)` next to
`tools_for(...)` only when a file store is available.

Gating is the same as for the read tools: portal (org type) + menu module + role, fail closed.
The backend re-checks the role and scopes every upload to the caller's own token.
"""
from __future__ import annotations

from typing import Callable

from langchain_core.tools import StructuredTool

from .._base import portal_tool, tools_for

FILE_REGISTRY: list[StructuredTool] = []

# Roles the backend's dealer bulk upload accepts that exist on the PARTNER / DEALER / SUB_DEALER portals.
# Super Admin / Platform Admin / Admin are deliberately left out: uploading for a chosen partner is deferred.
DEALER_UPLOAD_ROLES = ("Partner Admin", "TSM", "ASM", "ZM", "Dealer", "Dealer Admin", "Sub-Dealer Admin")
DEALER_UPLOAD_PORTALS = ("PARTNER", "DEALER", "SUB_DEALER")


def file_tool(portals: tuple[str, ...], module: str | None, roles: tuple[str, ...] | None = None) -> Callable:
    """Like portal_tool, but the tool goes into FILE_REGISTRY and never into REGISTRY."""
    build = portal_tool(module, portals, register=False, roles=roles)

    def deco(fn: Callable) -> StructuredTool:
        t = build(fn)
        FILE_REGISTRY.append(t)
        return t
    return deco


def file_tools_for(org_type: str | None, allowed_modules: set[str], role: str | None) -> list[StructuredTool]:
    """The file tools this user may bind: same portal/module/role rules as tools_for()."""
    return tools_for(org_type, allowed_modules, role, registry=FILE_REGISTRY)


from . import uploads  # noqa: E402,F401  (imported for its side effect: registering the tools)
from . import sheet_read  # noqa: E402,F401  (registers the sheet reader tools)
from . import edits  # noqa: E402,F401  (registers propose_edits; staging only, nothing applies edits)

__all__ = ["FILE_REGISTRY", "file_tool", "file_tools_for", "DEALER_UPLOAD_ROLES", "uploads"]
