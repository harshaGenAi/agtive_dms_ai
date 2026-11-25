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
    """The items currently in the farmer's cart with retailer, prices and total."""
    return await call(config, "/cart/", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_wishlist(config: RunnableConfig):
    """The products the farmer has saved to their wishlist."""
    return await call(config, "/wishlist/", locals())


@farmer_tool(roles=ROLES)
async def list_my_farmer_coupons(
    config: RunnableConfig,
    status: Text("Coupon status filter, e.g. ACTIVE, USED, EXPIRED") = None,
):
    """The coupons issued to the farmer that can be used on an order."""
    return await call(config, "/cart/coupons", locals())


@farmer_tool(roles=ROLES)
async def list_my_farmer_notifications(
    config: RunnableConfig,
    is_read: Flag("true = only read, false = only unread") = None,
    source: Text("One source only: CAMPAIGN, ORDER, INDENT or ACTIVITY") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """The farmer's notifications (order updates, activity invitations, offers)."""
    return await call(config, "/notifications/", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_referral_code(config: RunnableConfig):
    """The farmer's own referral code and share message, with their referral wallet balance."""
    return await call(config, "/referral/me")


@farmer_tool(roles=ROLES)
async def get_my_farmer_referral_summary(config: RunnableConfig):
    """The farmer's referral totals: points earned, available points and number of people referred."""
    return await call(config, "/referral/summary/me")


@farmer_tool(roles=ROLES)
async def get_my_farmer_reward_points(config: RunnableConfig):
    """The farmer's combined reward wallet: loyalty points plus referral points."""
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
    """The support tickets the farmer has raised, with status."""
    return await call(config, "/support/tickets/", locals())


@farmer_tool(roles=ROLES)
async def get_my_farmer_support_ticket(config: RunnableConfig, ticket_id: Required("Ticket id as shown in list_my_farmer_support_tickets")):
    """One support ticket with its comment thread. Needs the ticket id."""
    return await call(config, "/support/tickets/{ticket_id}", locals())


@farmer_tool(roles=ROLES)
async def get_farmer_support_lookups(config: RunnableConfig):
    """Ticket categories, priorities and statuses with their ids, for filtering tickets."""
    return await call(config, "/support/tickets/lookups")


@farmer_tool(roles=ROLES)
async def get_farmer_support_contact(config: RunnableConfig):
    """Customer care phone, email and business hours."""
    return await call(config, "/support/contact")


@farmer_tool(roles=ROLES)
async def list_my_farmer_qr_scans(
    config: RunnableConfig,
    status: Text("Comma-separated subset of BLACKLISTED, VERIFIED_DUPLICATE, VERIFIED_GENUINE; default all") = None,
    page: Num("Page number, from 1", ge=1) = None,
    page_size: Num("Rows per page, 1 to 100", ge=1, le=100) = None,
):
    """The product QR codes the farmer has scanned to check authenticity, with the product and result."""
    return await call(config, "/products/qr/my-scans", locals())
