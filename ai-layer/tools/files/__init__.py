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
# The platform's own admins (org type PLATFORM). Backend: `CAN_CREATE_DEALER` and the partner upload guard.
PLATFORM_ADMIN_ROLES = ("Super Admin", "Platform Admin", "Admin")
PLATFORM_PORTALS = ("PLATFORM",)
# Roles the backend's dealer bulk upload accepts. A Partner-tier, Dealer or Sub-Dealer Admin caller is forced
# to its own partner / child tier by the backend; the platform admins pick the partner and parent per row in
# the sheet (the backend validates each Partner ID and Parent Dealer ID).
DEALER_UPLOAD_ROLES = ("Partner Admin", "TSM", "ASM", "ZM", "Dealer", "Dealer Admin", "Sub-Dealer Admin",
                       *PLATFORM_ADMIN_ROLES)
DEALER_UPLOAD_PORTALS = ("PARTNER", "DEALER", "SUB_DEALER", *PLATFORM_PORTALS)
# Partner bulk upload (POST /partners/bulk-upload). The backend guard also lets a Partner Admin call it, but a
# partner creating other partners looks like a backend permissions gap, so only the platform admins get it here.
PARTNER_UPLOAD_ROLES = PLATFORM_ADMIN_ROLES
PARTNER_UPLOAD_PORTALS = PLATFORM_PORTALS
# Dealer brand products (POST /non-partner-products/bulk-upload): the backend allows Dealer and Dealer Admin only.
NON_PARTNER_UPLOAD_ROLES = ("Dealer", "Dealer Admin")
NON_PARTNER_UPLOAD_PORTALS = ("DEALER",)
SHEET_TOOL_PORTALS = tuple(dict.fromkeys(PRODUCT_UPLOAD_PORTALS + DEALER_UPLOAD_PORTALS + PARTNER_UPLOAD_PORTALS
                                         + NON_PARTNER_UPLOAD_PORTALS))
_SHEET_GATE = "any_upload_kind"  # metadata flag: offered when upload_kinds(...) is not empty


def upload_kinds(org_type: str | None, allowed_modules: set[str] | None, role: str | None) -> set[str]:
    """Bulk-upload kinds this user may use: products, dealers, partners, non_partner_products."""
    kinds: set[str] = set()
    org = (org_type or "").upper()
    if org in PRODUCT_UPLOAD_PORTALS and PRODUCT_UPLOAD_MODULE in (allowed_modules or set()):
        kinds.add("products")
    role_key = (role or "").strip().lower()
    if role_key in {r.lower() for r in DEALER_UPLOAD_ROLES} and org in DEALER_UPLOAD_PORTALS:
        kinds.add("dealers")
    if role_key in {r.lower() for r in PARTNER_UPLOAD_ROLES} and org in PARTNER_UPLOAD_PORTALS:
        kinds.add("partners")
    if role_key in {r.lower() for r in NON_PARTNER_UPLOAD_ROLES} and org in NON_PARTNER_UPLOAD_PORTALS:
        kinds.add("non_partner_products")
    return kinds


def sheet_kind_allowed(ctx, kind: str | None) -> bool:
    """May this user read / propose edits on a sheet of this kind? Same rules as uploading it."""
    return kind in upload_kinds(ctx.org_type, ctx.allowed_modules, ctx.role)


def file_tool(portals: tuple[str, ...], module: str | None, roles: tuple[str, ...] | None = None,
              extra_gate: bool = False) -> Callable:
    """Like portal_tool, but the tool goes into FILE_REGISTRY and never into REGISTRY."""
    build = portal_tool(module, portals, register=False, roles=roles, extra_gate=extra_gate)

    def deco(fn: Callable) -> StructuredTool:
        t = build(fn)
        FILE_REGISTRY.append(t)
        return t
    return deco


def sheet_tool(fn: Callable) -> StructuredTool:
    """A sheet reader / propose_edits: offered to anyone who may upload SOME kind; the tool itself must
    check the sheet's kind with sheet_kind_allowed."""
    t = file_tool(SHEET_TOOL_PORTALS, None, extra_gate=True)(fn)  # gated by _SHEET_GATE in file_tools_for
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
           "PARTNER_UPLOAD_ROLES", "PARTNER_UPLOAD_PORTALS", "NON_PARTNER_UPLOAD_ROLES", "NON_PARTNER_UPLOAD_PORTALS",
           "uploads"]
