"""FPO tools: every tool is role locked, FPO-portal only, uniquely named, and offered only to the FPO role."""
import tools  # noqa: F401  (registers every tool)
from tools import REGISTRY, tools_for
from tools.fpo.activities import tools as activities
from tools.fpo.catalog import tools as catalog
from tools.fpo.content_support import tools as content_support
from tools.fpo.members import tools as members
from tools.fpo.orders import tools as orders
from tools.fpo.profile import tools as profile

FPO_MODULES = (activities, catalog, content_support, members, orders, profile)


def _fpo_tools():
    return [t for t in REGISTRY if (t.metadata or {}).get("portals") == ["FPO"]]


def test_fpo_tools_exist():
    assert 25 <= len(_fpo_tools()) <= 70


def test_every_fpo_tool_has_roles_and_no_module():
    for t in _fpo_tools():
        assert t.metadata["roles"], t.name
        assert "fpo" in t.metadata["roles"], t.name
        assert t.metadata["module"] is None, t.name


def test_fpo_tools_are_fpo_portal_only():
    for t in _fpo_tools():
        assert t.metadata["portals"] == ["FPO"], t.name


def test_names_unique_across_registry():
    names = [t.name for t in REGISTRY]
    assert len(names) == len(set(names))


def test_fpo_tools_are_all_registered_from_fpo_modules():
    declared = {n for m in FPO_MODULES for n, v in vars(m).items() if hasattr(v, "metadata") and (v.metadata or {}).get("portals") == ["FPO"]}
    assert declared == {t.name for t in _fpo_tools()}


def test_only_the_fpo_role_gets_them():
    mine = {t.name for t in _fpo_tools()}
    assert {t.name for t in tools_for("FPO", set(), "Fpo")} == mine
    assert {t.name for t in tools_for("FPO", set(), "FPO")} == mine
    assert not mine & {t.name for t in tools_for("FPO", set(), "Farmer")}
    assert tools_for("FPO", set(), None) == []
    assert not mine & {t.name for t in tools_for("FARMER", set(), "Fpo")}
    assert not mine & {t.name for t in tools_for("PARTNER", {"PRT001"}, "Fpo")}
