"""FPO tools (@fpo_tool). No menu modules, so every tool lists its allowed roles."""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    activities,
    catalog,
    content_support,
    members,
    orders,
    profile,
)
