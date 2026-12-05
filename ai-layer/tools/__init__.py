"""The portal tools, written as LangChain tools.

    tools/_base.py     decorators and the one function that calls the backend
    tools/<portal>/<module>/   one folder per menu module: tools.py (the tools), metrics.py, totals.py, scan.py (helpers)
    tools/shared/      helpers used by more than one portal
    tools/partner/     Partner portal tools   (@partner_tool, menu modules PRTxxx)
    tools/dealer/      Dealer portal tools    (@dealer_tool,  menu modules DLRxxx)
    tools/sub_dealer/, tools/retailer/   (@sub_dealer_tool / @retailer_tool, menu modules SDLxxx / RETxxx, optional roles)
    tools/super_admin/   (@super_admin_tool: org type PLATFORM, role "Super Admin", no menus)
    tools/farmer/, tools/influencer/, tools/fpo/   (@farmer_tool / @influencer_tool / @fpo_tool: no menus, roles required)

Importing this package imports every tool module, which registers the tools. Then:

    from tools import tools_for
    llm_with_tools = llm.bind_tools(tools_for(ctx.org_type, ctx.allowed_modules))

To add a tool: write an async function in the module for its menu module, decorate it with
@partner_tool(module="PRTxxx") or @dealer_tool(module="DLRxxx"), and end it with
`return await call(config, "/path", dict(param=param, ...))` (list the tool's own parameters; never locals()). Tool names must be unique across both portals.

    tools/files/       template download and confirmed bulk upload (FILE_REGISTRY, file_tools_for).
                       Kept out of REGISTRY on purpose: tools_for() stays GET-only.
"""
from . import dealer, farmer, files, fpo, influencer, partner, retailer, sub_dealer, super_admin  # noqa: F401  (imported for their side effect: registering the tools)
from ._base import (  # noqa: F401
    CONTEXT_KEYS, REGISTRY, call, dealer_tool, farmer_tool, fpo_tool, influencer_tool, partner_tool,
    retailer_tool, sub_dealer_tool, super_admin_tool, tools_for,
)

from .files import FILE_REGISTRY, file_tools_for  # noqa: E402,F401

__all__ = ["REGISTRY", "tools_for", "partner_tool", "dealer_tool", "call", "FILE_REGISTRY", "file_tools_for"]
