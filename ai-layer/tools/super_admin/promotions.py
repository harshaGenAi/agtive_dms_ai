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
    """All promocodes with status, discount, validity and usage counts."""
    return await call(config, "/promotions", locals())


@super_admin_tool()
async def admin_get_promocode_stats(config: RunnableConfig):
    """Promocode totals: how many are active, expired or draft, and how often they were used."""
    return await call(config, "/promotions/stats")


@super_admin_tool()
async def admin_get_promocode(
    config: RunnableConfig, promocode_id: Required("Promocode id (a number) from admin_list_promocodes"),
):
    """One promocode in full: discount rules, validity, limits and status."""
    return await call(config, "/promotions/{promocode_id}", locals())


@super_admin_tool()
async def admin_get_promocode_usage(
    config: RunnableConfig, promocode_id: Required("Promocode id (a number)"), skip: Skip = None, limit: Limit = None,
):
    """Who redeemed a promocode, when, on which order and for how much."""
    return await call(config, "/promotions/{promocode_id}/usage", locals())
