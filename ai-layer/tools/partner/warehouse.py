"""Warehouse management: inventory_service/routers/warehouse_routers.py (/inventories/warehouses-management).

Module PRT005, same as inventory.py: the Warehouse module PRT023 has no permission rows, so the
menu would never mark it viewable and the tools would never be offered.

Not exposed:
- GET /warehouses-management/{warehouse_id}: no ownership check on the warehouse id (IDOR); the
  list below already carries the same details for the partner's own warehouses.
- /warehouses-management/assignments (list and by id): no org scoping, caller-supplied ids (IDOR).
- /warehouses-management/managers/check: availability check that only feeds the create/edit form.
- POST, PUT, PATCH, DELETE on warehouses and assignments: writes.
- entity_id on the list route: lets the caller read another entity's warehouses; never sent.
"""
from langchain_core.runnables import RunnableConfig

from .._base import Flag, Text, call, partner_tool


@partner_tool(module="PRT005")
async def list_warehouse_details(
    config: RunnableConfig,
    search: Text("Warehouse name or location ID") = None,
):
    """The partner's own warehouses with full management details: address, city, state,
    capacity, manager and active status. Use for questions about warehouse capacity,
    location or who manages a warehouse."""
    return await call(config, "/inventories/warehouses-management", locals())


@partner_tool(module="PRT005")
async def list_warehouse_managers(
    config: RunnableConfig,
    exclude_assigned: Flag("True to list only managers not yet running a warehouse") = None,
):
    """Active 'Warehouse Manager' employees the partner created, with contact details and
    whether each already runs a warehouse."""
    return await call(config, "/inventories/warehouses-management/managers", locals())
