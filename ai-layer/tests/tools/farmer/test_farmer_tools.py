"""Farmer tools: every tool is role locked, FARMER-portal only, uniquely named, and offered only to the Farmer role."""
import tools  # noqa: F401  (registers every tool)
from tools import REGISTRY, tools_for
from tools.farmer.account import tools as account
from tools.farmer.catalog import tools as catalog
from tools.farmer.learn import tools as learn
from tools.farmer.orders import tools as orders
from tools.farmer.profile import tools as profile

FARMER_MODULES = (account, catalog, learn, orders, profile)


def _farmer_tools():
    return [t for t in REGISTRY if (t.metadata or {}).get("portals") == ["FARMER"]]


def test_farmer_tools_exist():
    assert 25 <= len(_farmer_tools()) <= 60


def test_every_farmer_tool_has_roles_and_no_module():
    for t in _farmer_tools():
        assert t.metadata["roles"] == ["farmer"], t.name
        assert t.metadata["module"] is None, t.name


def test_names_unique_across_registry():
    names = [t.name for t in REGISTRY]
    assert len(names) == len(set(names))


def test_farmer_tools_are_all_registered_from_farmer_modules():
    declared = {n for m in FARMER_MODULES for n, v in vars(m).items()
                if hasattr(v, "metadata") and (v.metadata or {}).get("portals") == ["FARMER"]}
    assert declared == {t.name for t in _farmer_tools()}


def test_only_the_farmer_role_gets_them():
    mine = {t.name for t in _farmer_tools()}
    assert not mine & {t.name for t in tools_for("FARMER", set(), "Influencer")}
    assert not mine & {t.name for t in tools_for("FARMER", set(), None)}
    assert {t.name for t in tools_for("FARMER", set(), "Farmer")} == mine
    assert {t.name for t in tools_for("FARMER", set(), "FARMER")} == mine
    assert not mine & {t.name for t in tools_for("DEALER", set(), "Farmer")}
