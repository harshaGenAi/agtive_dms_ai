"""Reading every page of the retailer's catalog inside a tool (RET003).

dealer_network_totals.read_pages reads every page of my-catalog-products, but it can raise on a reply of an unexpected shape; here that
comes back as a plain failure for the model. Reading is capped (MAX_PAGES pages of PAGE rows) and the note says when the cap is hit.
"""
from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import _fail
from tools.dealer.network.totals import read_pages

CATALOG_PATH = "/dealers/{org_id}/my-catalog-products"


async def read_catalog(config: RunnableConfig, args: dict[str, Any], fields: list[Any]):
    """Every product of my-catalog-products for `args`. Returns (Pages, None) or (None, failure)."""
    try:
        return await read_pages(config, CATALOG_PATH, args, "products", fields=fields)
    except (TypeError, ValueError, AttributeError, KeyError):
        return None, _fail("The backend returned a reply this tool could not read.", {})
