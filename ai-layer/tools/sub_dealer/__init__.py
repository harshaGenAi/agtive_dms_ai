"""Sub-Dealer portal tools. Importing this package registers them (see tools/_base.py).

Menu module ids (SDLxxx) come from the code seed `CANONICAL_MODULES` in dms_backend-main/main.py.
Check a real sub-dealer's GET /auth/menu and correct the ids here if they differ. A wrong id only
hides a tool; it never exposes one.

Roles: every tool lists the Sub-Dealer role names the backend lets through ("Sub-Dealer Admin",
"Sub-Dealer"). Admin-only routes list only "Sub-Dealer Admin". The menu-module gate applies on top.

Names are get_sub_dealer_... / list_sub_dealer_... so they never clash with the dealer, partner or
retailer tool names.
"""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    catalog,
    dashboard,
    indents,
    inventory,
    invoices,
    network,
    onboarding,
    orders,
    reports,
    returns,
    settings,
    support,
)
