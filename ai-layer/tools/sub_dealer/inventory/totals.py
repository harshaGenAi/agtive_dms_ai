"""Reading the sub-dealer's whole stock product list inside a tool (SDL002, SDL010).

/orders/my-products has no paging: it sends every product in stock in one reply. The shared `call` helper cuts a list to 100 rows, so a
sub-dealer with more stocked products would lose the rest before a filter or a total saw them. This reads the reply whole (the partner
`read_all`), works the figures out over every product, and leaves the paging to the caller.
"""
from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from tools.partner.inventory.metrics import read_all, rows_of
from tools.sub_dealer.inventory import metrics as sm

STOCK_PATH = "/orders/my-products"


async def read_stock_products(config: RunnableConfig, search: str | None = None):
    """Returns ((rows, source, note), None) or (None, failure). Every row has catalogue_price, mrp and warehouse_count; the note has
    the definitions and stock_totals over every product read."""
    got, failure = await read_all(config, STOCK_PATH, dict(search=search))
    if failure:
        return None, failure
    payload, source = got
    rows = rows_of(payload)
    return (rows, source, sm.add_stock_product_figures(rows)), None
