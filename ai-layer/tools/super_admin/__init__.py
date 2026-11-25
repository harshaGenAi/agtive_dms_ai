"""Super Admin tools (@super_admin_tool): org type PLATFORM, role "Super Admin". No menu modules, so
every tool is gated by that role alone (the backend re-checks the role on every call).

Read-only, platform-wide views: analytics, live user activity, the partner directory, the admin
product catalogue, promocodes, influencers and their money, end users, and system settings.
Names start with "admin_" so they never clash with the partner or influencer tools.

Not exposed on purpose: every write route, exports and QR/binary downloads, dropdown helpers,
edit-form fetches, and the routes shared with other roles that take a caller-supplied id.
"""
from . import (  # noqa: F401  (imported for their side effect: registering the tools)
    analytics,
    catalog,
    end_users,
    influencers,
    partner_directory,
    promotions,
    settings,
    user_activity,
)
