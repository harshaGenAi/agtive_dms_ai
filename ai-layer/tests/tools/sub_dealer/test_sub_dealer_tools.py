"""Sub-Dealer tools: every tool has roles, only the SUB_DEALER portal, unique names, role lock works."""
import asyncio
from collections import Counter

import httpx

from app.session.context import UserContext
from tools import REGISTRY, tools_for

SD_ROLES = {"sub-dealer admin", "sub-dealer"}
SD_TOOLS = [t for t in REGISTRY if "SUB_DEALER" in (t.metadata or {}).get("portals", [])]


def test_sub_dealer_tools_exist():
    assert len(SD_TOOLS) >= 25


def test_every_tool_has_roles_and_only_sub_dealer_roles():
    for t in SD_TOOLS:
        roles = t.metadata["roles"]
        assert roles, f"{t.name} has no roles"
        assert set(roles) <= SD_ROLES, f"{t.name} lists non Sub-Dealer roles {roles}"


def test_only_sub_dealer_portal_and_a_module():
    for t in SD_TOOLS:
        assert t.metadata["portals"] == ["SUB_DEALER"], t.name
        assert (t.metadata["module"] or "").startswith("SDL"), t.name


def test_tool_names_unique_across_all_portals():
    dupes = [n for n, c in Counter(t.name for t in REGISTRY).items() if c > 1]
    assert not dupes, dupes


def test_admin_only_tool_not_offered_to_plain_sub_dealer():
    admin_only = [t for t in SD_TOOLS if t.metadata["roles"] == ["sub-dealer admin"]]
    assert admin_only, "expected at least one admin-only tool"
    for t in admin_only:
        module = t.metadata["module"]
        assert t.name in {x.name for x in tools_for("SUB_DEALER", {module}, "Sub-Dealer Admin")}
        assert t.name not in {x.name for x in tools_for("SUB_DEALER", {module}, "Sub-Dealer")}
        assert tools_for("SUB_DEALER", {module}, None) == [] or t.name not in {
            x.name for x in tools_for("SUB_DEALER", {module}, None)}
        assert t.name not in {x.name for x in tools_for("DEALER", {module}, "Sub-Dealer Admin")}


def test_menu_lock_still_applies():
    t = next(t for t in SD_TOOLS if t.metadata["module"] == "SDL003")
    assert t.name in {x.name for x in tools_for("SUB_DEALER", {"SDL003"}, "Sub-Dealer")}
    assert t.name not in {x.name for x in tools_for("SUB_DEALER", {"SDL001"}, "Sub-Dealer")}


def test_other_portals_do_not_get_sub_dealer_tools():
    names = {t.name for t in SD_TOOLS}
    every_module = {t.metadata["module"] for t in SD_TOOLS}
    for portal in ("PARTNER", "DEALER", "RETAILER"):
        assert not names & {x.name for x in tools_for(portal, every_module, "Sub-Dealer Admin")}


def test_own_id_comes_from_login_not_model():
    ctx = UserContext(token="t", user_id="u1", org_id="SD-OWN", org_type="SUB_DEALER", allowed_modules={"SDL004"})
    seen = []

    def handler(request):
        seen.append(request.url)
        return httpx.Response(200, json={"data": []})

    tool = next(t for t in SD_TOOLS if t.name == "list_my_retailers")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            call = {"name": tool.name, "args": {"search": "x"}, "id": "c1", "type": "tool_call"}
            await tool.ainvoke(call, {"configurable": {"user_ctx": ctx, "http": http}})

    asyncio.run(go())
    q = dict(seen[0].params)
    assert q["parent_dealer_id"] == "SD-OWN" and q["network_type"] == "Retailer"
