"""Influencer tools (@influencer_tool). No menu modules, so every tool lists its allowed roles.

The influencer role is named "Influencer" (AuthService.MOBILE_USER_TYPE_NAME_MAP in
dms_backend-main/services/auth_service/service.py; INFLUENCER_USER_TYPE_NAME in
influencer_service/services/influencer_service.py). An influencer is identified by their own
user_id, not an org id; the backend scopes every wrapped route to the caller.

Names contain "influencer" so they never clash with other portals' tools.
"""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    activities,
    campaigns,
    dashboard,
    farmers,
    notifications,
    orders,
    profile,
    support,
    wallet,
)
