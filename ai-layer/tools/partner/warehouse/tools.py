"""Warehouse management: inventory_service/routers/warehouse_routers.py (/inventories/warehouses-management).

Module PRT005, same as inventory.py: the Warehouse module PRT023 has no permission rows, so the
menu would never mark it viewable and the tools would never be offered.

Each tool keeps only the fields a question needs and adds worked-out ones (see stock_metrics.py); what is left out, and why,
is listed in tasks/2026-12-01/partner-indent-stock-prt005/.

Not exposed:
- GET /warehouses-management/{warehouse_id}: no ownership check on the warehouse id (IDOR); the
  list below already carries the same details for the partner's own warehouses.
- /warehouses-management/assignments (list and by id): no org scoping, caller-supplied ids (IDOR).
- /warehouses-management/managers/check: availability check that only feeds the create/edit form.
- POST, PUT, PATCH, DELETE on warehouses and assignments: writes.
- entity_id, items and order_id on the list route: they read another entity's warehouses or feed the dispatch picker; never sent.
"""
from langchain_core.runnables import RunnableConfig

from tools._base import Flag, Text, call, package_result, partner_tool
from tools.partner.inventory.metrics import MANAGER_FIELDS, WAREHOUSE_FIELDS, add_manager_figures, add_warehouse_figures, read_all, rows_of


@partner_tool(module="PRT005")
async def list_warehouse_details(
    config: RunnableConfig,
    search: Text("Warehouse name or location ID") = None,
):
    """Lists the partner's own warehouses, active and inactive, with management details: name, location id, address, city,
    state, postal code, manager, capacity, whether it is active, whether it holds stock (read from the stock view) and
    has_manager and status_label worked out. The note has page_totals (warehouses, active, inactive, without a manager, holding
    stock, total capacity). Use for "where is my warehouse", "who manages warehouse X" or "which warehouses have no manager".
    For the stock held use get_stock_totals."""
    got, failure = await read_all(config, "/inventories/warehouses-management", dict(search=search))
    if failure:
        return failure
    payload, source = got
    warehouses = rows_of(payload)
    stock, _failed = await read_all(config, "/inventories/warehouses")      # which warehouses hold stock; active warehouses only
    holding = {str(w.get("warehouse_id")): bool(w.get("has_stock")) for w in rows_of(stock[0])} if stock else {}
    for w in warehouses:
        w["has_stock"] = holding.get(str(w.get("warehouse_id")))
    return package_result({"data": warehouses, "total": len(warehouses)}, source, WAREHOUSE_FIELDS, add_warehouse_figures,
                          note={} if stock else {"has_stock": "could not be read, so it is empty"})


@partner_tool(module="PRT005")
async def list_warehouse_managers(
    config: RunnableConfig,
    exclude_assigned: Flag("True to list only managers not yet running a warehouse") = None,
):
    """Lists the active Warehouse Manager employees the partner created: name, email and mobile (masked), status, whether each
    already runs a warehouse, and availability worked out (Free, Running a warehouse or Inactive); exclude_assigned shows only free
    managers. The note has page_totals (managers, assigned, free, active). Use for "who can manage a warehouse" or "how many
    managers are free". For warehouses use list_warehouse_details."""
    return await call(config, "/inventories/warehouses-management/managers", dict(exclude_assigned=exclude_assigned),
                      fields=MANAGER_FIELDS, enrich=add_manager_figures)
