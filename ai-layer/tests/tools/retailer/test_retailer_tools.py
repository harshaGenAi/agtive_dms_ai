"""Retailer tools: every tool has roles, only the RETAILER portal, unique names, role lock works."""
import tools  # noqa: F401  (registers every tool)
import tools._base as base
from tools._base import REGISTRY, retailer_tool, tools_for

RETAILER_ROLES = {"retailer admin", "retailer"}


def _retailer_tools():
    return [t for t in REGISTRY if "RETAILER" in (t.metadata or {}).get("portals", [])]


def test_retailer_tools_exist():
    assert len(_retailer_tools()) >= 20


def test_every_retailer_tool_has_roles_and_only_the_retailer_portal():
    for t in _retailer_tools():
        meta = t.metadata
        assert meta["portals"] == ["RETAILER"], t.name
        assert meta["roles"], f"{t.name} has no roles"
        assert set(meta["roles"]) <= RETAILER_ROLES, t.name
        assert meta["module"] is None or meta["module"].startswith("RET"), t.name


def test_tool_names_are_unique_across_all_portals():
    names = [t.name for t in REGISTRY]
    assert len(names) == len(set(names))


def test_retailer_tools_are_not_offered_to_other_portals():
    for org in ("PARTNER", "DEALER", "SUB_DEALER", "FARMER"):
        offered = {t.name for t in tools_for(org, {f"RET00{i}" for i in range(1, 10)}, "Retailer")}
        assert not offered & {t.name for t in _retailer_tools()}, org


def test_retailer_tools_follow_modules_and_roles():
    all_modules = {f"RET00{i}" for i in range(1, 10)}
    offered = {t.name for t in tools_for("RETAILER", all_modules, "Retailer")}
    assert offered == {t.name for t in _retailer_tools()}
    assert not {t.name for t in tools_for("RETAILER", all_modules, "Dealer")}
    assert not {t.name for t in tools_for("RETAILER", all_modules, None)}
    # menu gating on top of roles: without RET004 no invoice tool
    no_inv = {t.name for t in tools_for("RETAILER", all_modules - {"RET004"}, "Retailer Admin")}
    assert "list_retailer_invoices" not in no_inv and "list_retailer_orders" in no_inv


def test_admin_only_tool_is_not_offered_to_plain_retailer(monkeypatch):
    monkeypatch.setattr(base, "REGISTRY", [])

    @retailer_tool(module="RET006", roles=("Retailer Admin",))
    async def admin_only_probe(config):
        """Probe."""
        return None

    assert [t.name for t in tools_for("RETAILER", {"RET006"}, "Retailer Admin")] == ["admin_only_probe"]
    assert tools_for("RETAILER", {"RET006"}, "Retailer") == []
