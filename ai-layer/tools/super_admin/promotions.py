"""Promocodes: promotion routes (Super Admin only). Not exposed: create, update and delete."""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Required, Skip, Text, call, super_admin_tool


@super_admin_tool()
async def admin_list_promocodes(
    config: RunnableConfig,
    status: Choice("Status", "active", "inactive", "expired", "draft") = None,
    visibility: Choice("Visibility", "public", "private") = None,
    discount_type: Choice("Discount type", "percentage", "flat_amount") = None,
    search: Text("Promocode or description") = None, skip: Skip = None, limit: Limit = None,
    sort_by: Choice("Sort field", "code", "discount_value", "min_order_value", "valid_to", "status", "created_at") = None,
    sort_dir: Choice("Sort direction", "asc", "desc") = None,
):
    """One page of promocodes across the platform: code, description, discount type and value, minimum order value, validity dates, usage limit and status. Use for "which promocodes are expired". Filter by status, visibility, discount type or search. For totals use admin_get_promocode_stats."""
    return await call(config, "/promotions", dict(
            status=status, visibility=visibility, discount_type=discount_type, search=search, skip=skip,
            limit=limit, sort_by=sort_by, sort_dir=sort_dir))


@super_admin_tool()
async def admin_get_promocode_stats(config: RunnableConfig):
    """Promocode totals across the platform: total, active, expired, inactive and draft counts. Use for "how many promocodes are active". For the promocodes themselves use admin_list_promocodes."""
    return await call(config, "/promotions/stats")


@super_admin_tool()
async def admin_get_promocode(
    config: RunnableConfig, promocode_id: Required("Promocode id (a number) from admin_list_promocodes"),
):
    """One promocode in full: code, description, discount type and value, maximum discount cap, minimum order value, validity dates, usage limit and status. Needs the promocode id (a number) from admin_list_promocodes. For who redeemed it use admin_get_promocode_usage."""
    return await call(config, "/promotions/{promocode_id}", dict(promocode_id=promocode_id))


@super_admin_tool()
async def admin_get_promocode_usage(
    config: RunnableConfig, promocode_id: Required("Promocode id (a number)"), skip: Skip = None, limit: Limit = None,
):
    """One page of redemptions of one promocode: who used it, on which order, the discount applied and when. Needs the promocode id (a number) from admin_list_promocodes. Use for "who used promocode X"."""
    return await call(config, "/promotions/{promocode_id}/usage", dict(promocode_id=promocode_id, skip=skip, limit=limit))
