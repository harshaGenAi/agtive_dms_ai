"""Farmer cart, wishlist, coupons, notifications, referral and support.

Routes (all keyed to the caller's own user id by the backend, nothing taken from the request):
cart_service/router.py GET /cart/, /cart/coupons (source is not exposed, so it stays LOYALTY; source=LOCAL
is admin only); wishlist_service/router.py GET /wishlist/; common/notification_router.py GET /notifications/;
products/qr_router.py GET /products/qr/my-scans (matched on the caller scanner id; partner_code override not exposed);
referral_service/router.py GET /referral/me, /summary/me, /wallet-summary; support_service/router.py
GET /support/tickets/ (scoped via _org: FARMER uses own user_id, can_view checks the hierarchy) and
GET /support/contact (global).

Not exposed: cart/wishlist/coupon/referral/ticket writes, mark-read, /cart/influencer/{farmer_id}
(influencer only), /cart/coupons/{id} (admin), /cart/validate-points (compute), the loyalty service
routes (they need a partner-code header, covered by the referral wallet summary), referral settings
(Super Admin), ticket targets (create-form picker).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Flag, Limit, Num, Required, Skip, Text, call, farmer_tool

ROLES = ("Farmer",)


@farmer_tool(roles=ROLES)
async def get_my_farmer_cart(config: RunnableConfig):
    """The items in the farmer's cart right now: each item with product, quantity, price and retailer, plus the cart total and any price changes. Use for "what is in my cart" or "how much is my cart". For saved products use get_my_farmer_wishlist."""
    return await call(config, "/cart/", None)


@farmer_tool(roles=ROLES)
async def get_my_farmer_wishlist(config: RunnableConfig):
    """The products the farmer has saved to their wishlist: product name, brand, pack size and price. Use for "what is on my wishlist" or "products I saved". Returns one page (at most 100 rows shown, with the total). For items in the cart use get_my_farmer_cart."""
    return await call(config, "/wishlist/", None)


@farmer_tool(roles=ROLES)
async def list_my_farmer_coupons(
    config: RunnableConfig,
    status: Text("Coupon status filter, e.g. ACTIVE, USED, EXPIRED") = None,
):
    """The coupons issued to the farmer that can be used on an order: coupon value, minimum order value, redemption value and partner. Use for "do I have any coupons" or "my active coupons"; filter by status (ACTIVE, USED, EXPIRED). For reward or referral points use get_my_farmer_reward_points."""
    return await call(config, "/cart/coupons", dict(status=status))


@farmer_tool(roles=ROLES)
async def list_my_farmer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Text("One source only: CAMPAIGN, ORDER, INDENT or ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The farmer's notifications: title, message, source (such as order, activity or campaign), type, read or unread and date. Use for "any new notifications" or "my unread alerts"; filter by read state or source. Returns one page (at most 100 rows shown, with the total)."""
    return await call(config, "/notifications/", dict(is_read=is_read, source=source, skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def get_my_farmer_referral_code(config: RunnableConfig):
    """The farmer's own referral code and ready-made share message, with referral points earned, used and available. Use for "what is my referral code" or "how do I invite friends". For how many people were referred use get_my_farmer_referral_summary."""
    return await call(config, "/referral/me")


@farmer_tool(roles=ROLES)
async def get_my_farmer_referral_summary(config: RunnableConfig):
    """The farmer's referral totals: points earned, used and available, how many people joined, and how many referrals are pending or awarded. Use for "how many people have I referred". For the code itself use get_my_farmer_referral_code; for loyalty plus referral points use get_my_farmer_reward_points."""
    return await call(config, "/referral/summary/me")


@farmer_tool(roles=ROLES)
async def get_my_farmer_reward_points(config: RunnableConfig):
    """The farmer's combined reward wallet: loyalty points, referral points and the total reward points. Use for "how many reward points do I have" or "my loyalty balance". For referral-only details use get_my_farmer_referral_summary."""
    return await call(config, "/referral/wallet-summary")


@farmer_tool(roles=ROLES)
async def list_my_farmer_support_tickets(
    config: RunnableConfig,
    status_id: Text("Status id: IS01 Open, IS02 Assigned, IS03 In Progress, IS04 Pending Customer, IS05 Resolved, IS06 Closed, IS07 Reopened") = None,
    priority_id: Text("Priority id from get_farmer_support_lookups") = None,
    category_id: Text("Category id from get_farmer_support_lookups") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The support tickets the farmer has raised: ticket number, subject and status. Use for "my open complaints" or "what is the status of my ticket"; filter by status, priority or category id. Returns one page (at most 100 rows shown, with the total). For the comments on one ticket use get_my_farmer_support_ticket."""
    return await call(config, "/support/tickets/", dict(
            status_id=status_id, priority_id=priority_id, category_id=category_id, skip=skip, limit=limit))


@farmer_tool(roles=ROLES)
async def get_my_farmer_support_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_farmer_support_tickets")):
    """One of the farmer's support tickets in full, with its comment thread. Needs the ticket id from list_my_farmer_support_tickets. Use for "what did support reply on my ticket" after the farmer picks a ticket."""
    return await call(config, "/support/tickets/{ticket_id}", dict(ticket_id=ticket_id))


@farmer_tool(roles=ROLES)
async def get_farmer_support_lookups(config: RunnableConfig):
    """The ticket categories, priorities and statuses with their ids. Use only to turn a name such as "high priority" into the id that list_my_farmer_support_tickets filters on. It returns no tickets and no contact details."""
    return await call(config, "/support/tickets/lookups")


@farmer_tool(roles=ROLES)
async def get_farmer_support_contact(config: RunnableConfig):
    """Customer care phone number, email and business hours. Use for "how do I contact support" or "customer care number". It returns no tickets: for the farmer's own tickets use list_my_farmer_support_tickets."""
    return await call(config, "/support/contact")


@farmer_tool(roles=ROLES)
async def list_my_farmer_qr_scans(
    config: RunnableConfig,
    status: Text("Comma-separated subset of BLACKLISTED, VERIFIED_DUPLICATE, VERIFIED_GENUINE; default all") = None,
    page: Num("Page number, from 1", ge=1) = None,
    page_size: Num("Rows per page, 1 to 100", ge=1, le=100) = None,
):
    """The product QR codes the farmer has scanned to check authenticity: each scan with its product and result (genuine, duplicate or blacklisted), as one page with the total. Use for "was the product I scanned genuine" or "my QR scan history"; filter by result."""
    return await call(config, "/products/qr/my-scans", dict(status=status, page=page, page_size=page_size))
