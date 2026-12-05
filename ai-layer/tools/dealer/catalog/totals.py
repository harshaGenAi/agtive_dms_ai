"""Totals over the dealer's whole catalog: what the product list cannot give on its own.

Pure functions over products already read by the scan (dealer_network_totals.read_pages reads every page of
my-catalog-products). Nothing here calls the backend. The rows carry no id, image link or contact detail.
"""
from __future__ import annotations

from typing import Any

from tools.partner.orders.metrics import _pct, _top
from tools.dealer.catalog.metrics import _count, add_product_flags

_TOP = 10


def matches(row: dict[str, Any], only: str | None) -> bool:
    """The filter the backend does not have: `only` is one of not_priced, priced, pending, attention (flags already set)."""
    return (not only or (only == "not_priced" and not row["farmer_price_set"]) or (only == "priced" and row["farmer_price_set"])
            or (only == "pending" and bool(row.get("is_pending"))) or (only == "attention" and bool(row["attention"])))


def flagged(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        probe = dict(r)
        add_product_flags(probe)
        out.append(probe)
    return out


def _lowest(rows: list[dict[str, Any]], n: int = 5) -> list[dict[str, Any]]:
    with_margin = sorted((r for r in rows if r.get("margin_on_mrp_pct") is not None), key=lambda r: r["margin_on_mrp_pct"])
    return [{"product_name": r.get("product_name"), "buying_price": r["buying_price"], "mrp": r.get("mrp"),
             "margin_on_mrp_pct": r["margin_on_mrp_pct"]} for r in with_margin[:n]]


def summarise_products(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything get_my_catalog_totals reports for the products it read."""
    products = flagged(rows)
    n = len(products)
    margins = [r["margin_on_mrp_pct"] for r in products if r["margin_on_mrp_pct"] is not None]
    farmer_margins = [r["farmer_margin_pct"] for r in products if r["farmer_margin_pct"] is not None]
    priced = sum(r["farmer_price_set"] for r in products)
    issues: dict[str, int] = {}
    for r in products:
        for i in r["attention"]:
            issues[i] = issues.get(i, 0) + 1
    return {
        "products": n,
        "mapped": sum(bool(r.get("is_mapped")) for r in products), "pending_mapping": sum(bool(r.get("is_pending")) for r in products),
        "farmer_price": {"set": priced, "not_set": n - priced, "set_pct": _pct(priced, n),
                         "above_mrp": sum(r["farmer_price_above_mrp"] for r in products),
                         "below_buying_price": sum(r["farmer_price_below_buying"] for r in products),
                         "average_margin_pct": round(sum(farmer_margins) / len(farmer_margins), 1) if farmer_margins else None},
        "margin_on_mrp": {"average_pct": round(sum(margins) / len(margins), 1) if margins else None,
                          "highest_pct": max(margins) if margins else None, "lowest_pct": min(margins) if margins else None,
                          "lowest_products": _lowest(products)},
        "by_category": _top(_count(products, "category_name"), _TOP * 2),
        "by_brand": _top(_count(products, "brand_name"), _TOP),
        "attention": {"products_needing_attention": sum(bool(r["attention"]) for r in products), "by_issue": issues},
    }
