"""Farmer tools (@farmer_tool). Farmers have no menu modules, so every tool lists its allowed roles."""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    account,
    catalog,
    learn,
    orders,
    profile,
)
