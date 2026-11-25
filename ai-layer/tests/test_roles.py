"""Role lock in tools_for(): tools that list roles are offered only to those roles (fail closed)."""
import pytest

import tools._base as base
from tools._base import farmer_tool, retailer_tool, tools_for


async def _noop(config):
    """Does nothing."""
    return None


@pytest.fixture
def registry(monkeypatch):
    monkeypatch.setattr(base, "REGISTRY", [])
    return base.REGISTRY


def _make(deco, name):
    async def fn(config):
        """Does nothing."""
        return None
    fn.__name__ = name
    return deco(fn)


def test_farmer_tool_without_roles_is_refused_at_definition():
    with pytest.raises(ValueError):
        base.portal_tool(None, ("FARMER",))(_noop)


def test_role_locked_tool_is_offered_only_to_listed_roles(registry):
    _make(farmer_tool(roles=("Farmer",)), "farmer_only")
    assert [t.name for t in tools_for("FARMER", set(), "Farmer")] == ["farmer_only"]
    assert [t.name for t in tools_for("FARMER", set(), " farmer ")] == ["farmer_only"]  # case/space insensitive
    assert tools_for("FARMER", set(), "Influencer") == []
    assert tools_for("FARMER", set(), None) == []  # unknown role fails closed
    assert tools_for("INFLUENCER", set(), "Farmer") == []  # portal lock still applies


def test_menu_lock_and_role_lock_both_apply(registry):
    _make(retailer_tool("RET004", roles=("Retailer Admin",)), "admin_invoices")
    assert tools_for("RETAILER", {"RET004"}, "Retailer Admin")
    assert tools_for("RETAILER", set(), "Retailer Admin") == []        # no menu permission
    assert tools_for("RETAILER", {"RET004"}, "Retailer") == []         # wrong role


def test_tools_without_roles_keep_working_as_before(registry):
    _make(base.partner_tool("PRT001"), "plain")
    assert [t.name for t in tools_for("PARTNER", {"PRT001"}, None)] == ["plain"]
