"""Dealer portal tools. Importing this package registers them (see tools/_base.py).

Menu module ids (DLRxxx) come from the code seed `CANONICAL_MODULES` in dms_backend-main/main.py.
Doc 4 shows the live partner menu differs from the partner seed, so check a real dealer's
GET /auth/menu and correct the ids here if they differ. A wrong id only hides a tool; it never
exposes one.

Names start with get_my_ / list_my_ because everything here is the dealer's own business.
"""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    activities,
    catalog,
    dashboard,
    indents,
    inventory,
    invoices,
    network,
    orders,
    returns,
    support,
)
