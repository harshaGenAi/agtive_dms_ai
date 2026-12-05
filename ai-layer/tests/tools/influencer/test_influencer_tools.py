"""Influencer tools: role lock, portal lock and name uniqueness."""
from collections import Counter

import tools
from tools import tools_for
from tools._base import REGISTRY


def _influencer_tools():
    return [t for t in REGISTRY if "INFLUENCER" in (t.metadata or {}).get("portals", [])]


def test_influencer_tools_exist():
    assert 30 <= len(_influencer_tools()) <= 100


def test_every_tool_has_roles_and_only_the_influencer_portal():
    for t in _influencer_tools():
        assert t.metadata["roles"] == ["influencer"], t.name
        assert t.metadata["portals"] == ["INFLUENCER"], t.name
        assert t.metadata["module"] is None, t.name


def test_names_are_unique_across_the_whole_registry():
    dupes = [n for n, c in Counter(t.name for t in REGISTRY).items() if c > 1]
    assert dupes == []


def test_only_influencer_role_gets_them():
    own = {t.name for t in _influencer_tools()}
    assert {t.name for t in tools_for("INFLUENCER", set(), "Influencer")} == own
    assert {t.name for t in tools_for("INFLUENCER", set(), " influencer ")} == own
    assert not own & {t.name for t in tools_for("INFLUENCER", set(), "Farmer")}
    assert tools_for("INFLUENCER", set(), "Farmer") == []
    assert tools_for("INFLUENCER", set(), None) == []


def test_other_portals_never_get_them():
    own = {t.name for t in _influencer_tools()}
    for org_type in ("FARMER", "FPO", "PARTNER", "DEALER", "RETAILER", "SUB_DEALER"):
        assert not own & {t.name for t in tools_for(org_type, {"PRT019", "DLR012"}, "Influencer")}
