"""Retailer portal tools. Importing this package registers them (see tools/_base.py).

Menu module ids (RETxxx) come from the code seed `CANONICAL_MODULES` in dms_backend-main/main.py:
RET001 Dashboard, RET002 My Orders, RET003 Catalog Management, RET004 Invoice Management,
RET005 Reports, RET006 Settings, RET007 Indent Management, RET008 Return Management,
RET009 Support Tickets. A wrong id only hides a tool; it never exposes one.

Access also depends on the user's role ("Retailer Admin" or "Retailer"): every tool lists the
roles the backend allows. None of the read routes wrapped here restrict by role in the backend,
so all of them pass both roles explicitly.

Names contain "retailer" so they never clash with the dealer, partner or sub-dealer tools.
"""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    catalog,
    dashboard,
    indents,
    invoices,
    orders,
    reports,
    returns,
    support,
)
