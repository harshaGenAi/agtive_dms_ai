"""Super Admin tools: role lock, portal lock, name uniqueness and read-only paths."""
import re
from collections import Counter

from tools import REGISTRY, tools_for


def _sa_tools():
    return [t for t in REGISTRY if "PLATFORM" in (t.metadata or {}).get("portals", [])]


def test_super_admin_tools_exist():
    assert 50 <= len(_sa_tools()) <= 120


def test_every_tool_has_the_role_and_only_the_platform_portal():
    for t in _sa_tools():
        assert t.metadata["roles"] == ["super admin"], t.name
        assert t.metadata["portals"] == ["PLATFORM"], t.name
        assert t.metadata["module"] is None, t.name


def test_names_are_unique_and_prefixed():
    assert [n for n, c in Counter(t.name for t in REGISTRY).items() if c > 1] == []
    assert all(t.name.startswith("admin_") for t in _sa_tools())


def test_only_super_admin_on_platform_gets_them():
    own = {t.name for t in _sa_tools()}
    assert {t.name for t in tools_for("PLATFORM", set(), "Super Admin")} == own
    assert {t.name for t in tools_for("PLATFORM", set(), " super admin ")} == own
    assert not own & {t.name for t in tools_for("PLATFORM", set(), "Platform Admin")}
    assert not own & {t.name for t in tools_for("PLATFORM", set(), None)}
    assert not own & {t.name for t in tools_for("PARTNER", {"PRT001"}, "Super Admin")}


def test_other_portals_never_get_super_admin_tools():
    own = {t.name for t in _sa_tools()}
    for org, role in (("PARTNER", "Partner Admin"), ("DEALER", "Dealer"), ("INFLUENCER", "Influencer")):
        assert not own & {t.name for t in tools_for(org, set(), role)}


def test_no_write_verbs_in_tool_names():
    bad = re.compile(r"_(create|update|delete|publish|approve|reject|retry|provision|sync|export)\b")
    assert [t.name for t in _sa_tools() if bad.search(t.name)] == []
