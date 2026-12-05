"""Ask the partner catalog tools (PRT003) the questions a partner would ask, and check each answer against the data.

Same method as the invoice, return and network checks: the real tool runs against a fake backend with made-up data, the true answer
is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID, PARTIAL, GAP or WRONG
(a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import catalog as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY = F.TODAY
LIVE = F.PRODUCTS


def question(qid: str, text: str, expected: str):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, tool: str, **args) -> dict:
        self.calls.append(tool)
        with mock.patch.object(order_metrics, "_today", return_value=TODAY):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


# ---- the truth, from the data, without any tool code -------------------------------------------------
d = date.fromisoformat
by_name = {p["name"]: p for p in F.ALL_PRODUCTS}
names = lambda out: [r["name"] for r in out["data"]]
total = lambda out: out["note"]["rows_total"]
same = lambda got, truth: sorted(got) == sorted(truth)
priced = [p for p in LIVE if p["selling_price"]]
days_old = lambda p: (TODAY - d(p["created_at"][:10])).days
out_of_stock = [p for p in LIVE if p["stock_quantity"] is not None and p["stock_quantity"] <= 0]
low_stock = [p for p in LIVE if p["stock_quantity"] is not None and 0 < p["stock_quantity"] < 10]
discount = lambda p: (p["standard_price"] - p["selling_price"]) * 100 / p["standard_price"]
cat_name = {c["category_id"]: c["name"] for c in F.CATEGORIES}


# =================================== A. counts ===================================
@question("A1", "How many products do I have?", VALID)
def a1(ask):
    n = ask("get_catalog_stats")["data"]["total"]
    return (VALID, f"{n} (archived products are not counted)") if n == len(LIVE) else (WRONG, n)


@question("A2", "How many products are active and how many inactive?", VALID)
def a2(ask):
    s = ask("get_catalog_stats")["data"]
    t = (sum(p["is_active"] for p in LIVE), sum(not p["is_active"] for p in LIVE))
    return (VALID, f"{t[0]} active, {t[1]} inactive") if (s["active"], s["inactive"]) == t else (WRONG, s)


@question("A3", "How many products are published, and how many are not?", VALID)
def a3(ask):
    s = ask("get_catalog_stats")["data"]
    t = (sum(p["is_published"] for p in LIVE), sum(not p["is_published"] for p in LIVE))
    return (VALID, f"{t[0]} published, {t[1]} not") if (s["published"], s["unpublished"]) == t else (WRONG, s)


@question("A4", "How many products are archived?", VALID)
def a4(ask):
    n = ask("get_catalog_stats")["data"]["archived"]
    return (VALID, str(n)) if n == len(F.ARCHIVED) else (WRONG, n)


@question("A5", "How many products have a seasonal price?", VALID)
def a5(ask):
    n = ask("get_catalog_stats")["data"]["seasonal_count"]
    return (VALID, str(n)) if n == len(F.WINDOWS) else (WRONG, n)


@question("A6", "How many products are featured?", VALID)
def a6(ask):
    n = ask("get_catalog_totals")["data"]["products"]["featured"]
    t = sum(bool(p["feature_products"]) for p in LIVE)
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("A7", "How many products did I add in the last 30 days, and which?", VALID)
def a7(ask):
    r = ask("get_catalog_totals")["data"]["recent"]
    fresh = sorted([p for p in LIVE if days_old(p) <= 30], key=days_old)
    ok = r["added"] == len(fresh) and [n["name"] for n in r["newest"]] == [p["name"] for p in fresh[:5]]
    return (VALID, f"{r['added']} added, newest {[p['name'] for p in fresh[:3]]}") if ok else (WRONG, r)


@question("A8", "How many products did I add in November?", VALID)
def a8(ask):
    n = ask("get_catalog_totals", added_from="2026-11-01", added_to="2026-11-30")["data"]["products"]["count"]
    t = len([p for p in LIVE if "2026-11-01" <= p["created_at"][:10] <= "2026-11-30"])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


# =================================== B. finding products ===================================
@question("B1", "Show my products in the Fertilisers category.", VALID)
def b1(ask):
    out = ask("list_catalog_products", category_id="CAT0001", limit=100)
    t = [p["name"] for p in LIVE if p["category_id"] == "CAT0001"]
    return (VALID, f"{len(t)} products") if same(names(out), t) and total(out) == len(t) else (WRONG, names(out))


@question("B2", "Find the products called Urea.", VALID)
def b2(ask):
    t = [p["name"] for p in LIVE if "urea" in p["name"].lower()]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", search="urea")), t) else (WRONG, "")


@question("B3", "Find the product with product code PRD0003.", VALID)
def b3(ask):
    return (VALID, "DAP 50kg") if names(ask("list_catalog_products", search="PRD0003")) == ["DAP 50kg"] else (WRONG, "")


@question("B4", "Find the product with SKU SKU0003.", VALID)
def b4(ask):
    out = ask("list_catalog_products", item_code="SKU0003")
    return (VALID, "found by item code; the backend's own search does not match it") if names(out) == ["DAP 50kg"] else (WRONG, names(out))


@question("B5", "Show the products that are not published.", VALID)
def b5(ask):
    t = [p["name"] for p in LIVE if not p["is_published"]]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", is_published=False)), t) else (WRONG, "")


@question("B6", "Show my archived products.", VALID)
def b6(ask):
    t = [p["name"] for p in F.ARCHIVED]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", archived=True)), t) else (WRONG, "")


@question("B7", "Which products do I sell under the brand AgriGold?", VALID)
def b7(ask):
    out = ask("list_catalog_products", brand="AgriGold", limit=100)
    t = [p["name"] for p in LIVE if p["brand_name"] == "AgriGold"]
    return (VALID, f"{len(t)} products") if same(names(out), t) and total(out) == len(t) else (WRONG, names(out))


@question("B8", "Which are my three cheapest products?", VALID)
def b8(ask):
    got = names(ask("list_catalog_products", sort_by="selling_price", sort_dir="asc", limit=3))
    t = [p["name"] for p in sorted(priced, key=lambda p: p["selling_price"])[:3]]
    return (VALID, f"{got}") if got == t else (WRONG, f"{got} vs {t}")


@question("B9", "Which are my three most expensive products?", VALID)
def b9(ask):
    got = names(ask("list_catalog_products", sort_by="selling_price", sort_dir="desc", limit=3))
    t = [p["name"] for p in sorted(priced, key=lambda p: -p["selling_price"])[:3]]
    return (VALID, f"{got}, products with no price left to the end") if got == t else (WRONG, f"{got} vs {t}")


@question("B10", "Which products are out of stock?", VALID)
def b10(ask):
    out = ask("list_catalog_products", stock="out_of_stock", limit=100)
    return (VALID, f"{names(out)}") if same(names(out), [p["name"] for p in out_of_stock]) else (WRONG, names(out))


@question("B11", "Which products are low on stock?", VALID)
def b11(ask):
    out = ask("list_catalog_products", stock="low", limit=100)
    return (VALID, f"{names(out)}") if same(names(out), [p["name"] for p in low_stock]) else (WRONG, names(out))


@question("B12", "Which products have no price set?", VALID)
def b12(ask):
    t = [p["name"] for p in LIVE if not p["selling_price"]]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", issue="no_price")), t) else (WRONG, "")


@question("B13", "Which products have no image?", VALID)
def b13(ask):
    t = [p["name"] for p in LIVE if not p["image_url"]]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", issue="no_image")), t) else (WRONG, "")


@question("B14", "Which products are on offer right now?", VALID)
def b14(ask):
    t = [p["name"] for p in LIVE if p["percentage_offer"] and d(p["offer_from"][:10]) <= TODAY <= d(p["offer_to"][:10])]
    return (VALID, f"{t}; Fungicide X's offer ended in October") if same(names(ask("list_catalog_products", issue="on_offer")), t) else (WRONG, "")


@question("B15", "Which products are priced above their MRP?", VALID)
def b15(ask):
    t = [p["name"] for p in priced if p["selling_price"] > p["standard_price"]]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", issue="selling_above_mrp")), t) else (WRONG, "")


@question("B16", "Which products are published but out of stock, so customers cannot buy them?", VALID)
def b16(ask):
    out = ask("list_catalog_products", stock="out_of_stock", is_published=True, limit=100)
    t = [p["name"] for p in out_of_stock if p["is_published"]]
    return (VALID, f"{t}") if same(names(out), t) else (WRONG, names(out))


# =================================== C. one product ===================================
def one(ask, name):
    return ask("get_catalog_product", sku_id=by_name[name]["sku_id"])["data"]


@question("C1", "What is the price of Urea 50kg (MRP, selling, ceiling)?", VALID)
def c1(ask):
    x = one(ask, "Urea 50kg")
    ok = (x["standard_price"], x["selling_price"], x["ceiling_price"], x["mrp_discount_pct"]) == (300.0, 270.0, 300.0, 10.0)
    return (VALID, "MRP 300, selling 270, ceiling 300, 10% below MRP") if ok else (WRONG, x)


@question("C2", "Is DAP 50kg in stock?", VALID)
def c2(ask):
    x = one(ask, "DAP 50kg")
    return (VALID, "0 units, out of stock") if (x["stock_quantity"], x["stock_status"], x["attention"]) == (0, "out_of_stock", ["out of stock"]) else (WRONG, x)


@question("C3", "What is the dosage of Urea 50kg?", VALID)
def c3(ask):
    x = one(ask, "Urea 50kg")
    return (VALID, x["dosage"]) if x["dosage"] == "50 kg per acre" and x["usage_instructions"] == "Spread evenly" else (WRONG, x["dosage"])


@question("C4", "What HSN code and GST rate does Urea 50kg have?", VALID)
def c4(ask):
    x = one(ask, "Urea 50kg")
    return (VALID, "HSN 3102, 5% GST") if (x["hsn_code"], x["gst_percentage"]) == ("3102", 5.0) else (WRONG, x)


@question("C5", "Which category is Urea 50kg in?", VALID)
def c5(ask):
    x = one(ask, "Urea 50kg")
    return (VALID, f"{x['category']} > {x['subcategory']} > {x['child_category']}") if (x["category"], x["subcategory"], x["child_category"]) == ("Fertilisers", "Urea", "Neem Coated Urea") else (WRONG, x)


@question("C6", "Does Urea 50kg have a seasonal price right now?", VALID)
def c6(ask):
    x = one(ask, "Urea 50kg")
    ok = (x["active_seasonal_price"], x["is_on_offer"], x["seasonal_windows"]) == (250.0, True, 1) and x["seasonal_availability"][0]["festival"] == "Rabi sowing"
    return (VALID, "250 until 10 December (Rabi sowing), and a 10% offer") if ok else (WRONG, x)


@question("C7", "When was Bio Fertiliser added?", VALID)
def c7(ask):
    x = one(ask, "Bio Fertiliser")
    return (VALID, f"{x['created_at'][:10]}, {x['days_since_added']} day ago") if (x["created_at"][:10], x["days_since_added"]) == ("2026-11-30", 1) else (WRONG, x)


# =================================== D. pricing ===================================
@question("D1", "What is the average discount against the MRP?", VALID)
def d1(ask):
    got = ask("get_catalog_totals")["data"]["pricing"]["avg_discount_pct"]
    t = sum(discount(p) for p in priced) / len(priced)
    return (VALID, f"{got}%") if abs(got - t) < 0.1 else (WRONG, f"{got} vs {t:.2f}")


@question("D2", "Which products have a selling price above their ceiling price?", VALID)
def d2(ask):
    got = ask("get_catalog_totals")["data"]["attention"]["above ceiling price"]
    t = [p["name"] for p in priced if p["ceiling_price"] and p["selling_price"] > p["ceiling_price"]]
    return (VALID, f"{t}") if got["examples"] == t and got["count"] == len(t) else (WRONG, got)


@question("D3", "What are my cheapest and dearest products?", VALID)
def d3(ask):
    p = ask("get_catalog_totals")["data"]["pricing"]
    lo, hi = min(priced, key=lambda x: x["selling_price"]), max(priced, key=lambda x: x["selling_price"])
    return (VALID, f"{lo['name']} {lo['selling_price']}, {hi['name']} {hi['selling_price']}") if (p["cheapest"]["name"], p["dearest"]["name"]) == (lo["name"], hi["name"]) else (WRONG, p)


@question("D4", "What is the average MRP and the average selling price?", VALID)
def d4(ask):
    p = ask("get_catalog_totals")["data"]["pricing"]
    mrp, sell = sum(x["standard_price"] for x in priced) / len(priced), sum(x["selling_price"] for x in priced) / len(priced)
    return (VALID, f"MRP {p['avg_mrp']}, selling {p['avg_selling_price']}") if abs(p["avg_mrp"] - mrp) < 0.01 and abs(p["avg_selling_price"] - sell) < 0.01 else (WRONG, p)


# =================================== E. stock ===================================
@question("E1", "How many products are out of stock and how many are low?", VALID)
def e1(ask):
    s = ask("get_catalog_totals")["data"]["stock"]
    return (VALID, f"{s['out_of_stock']} out, {s['low_stock']} low") if (s["out_of_stock"], s["low_stock"]) == (len(out_of_stock), len(low_stock)) else (WRONG, s)


@question("E2", "How many units are on hand across the catalog?", VALID)
def e2(ask):
    n = ask("get_catalog_totals")["data"]["stock"]["units_on_hand"]
    t = sum(p["stock_quantity"] for p in LIVE if p["stock_quantity"] is not None)
    return (VALID, f"{n} units (the product's own stock figure, not the inventory module)") if n == t else (WRONG, f"{n} vs {t}")


@question("E3", "How many products are healthy on stock (10 units or more)?", VALID)
def e3(ask):
    n = ask("get_catalog_totals")["data"]["stock"]["healthy"]
    t = len([p for p in LIVE if p["stock_quantity"] is not None and p["stock_quantity"] >= 10])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


@question("E4", "Which products have no stock figure at all?", PARTIAL)
def e4(ask):
    n = ask("get_catalog_totals")["data"]["stock"]["no_stock_figure"]
    t = [p["name"] for p in LIVE if p["stock_quantity"] is None]
    if n != len(t):
        return WRONG, f"{n} vs {t}"
    return PARTIAL, f"the count ({n}) is right; the names ({t}) need the model to read stock_quantity on every row, there is no filter for a missing stock figure"


# =================================== F. data quality ===================================
@question("F1", "Which products have no HSN code?", VALID)
def f1(ask):
    t = [p["name"] for p in LIVE if not p["hsn_code"]]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", issue="no_hsn")), t) else (WRONG, "")


@question("F2", "Which products have no GST rate?", VALID)
def f2(ask):
    t = [p["name"] for p in LIVE if p["gst_percentage"] is None]
    return (VALID, f"{t}") if same(names(ask("list_catalog_products", issue="no_gst")), t) else (WRONG, "")


@question("F3", "Which products need attention, and for what?", VALID)
def f3(ask):
    out = ask("list_catalog_products", issue="any_problem", limit=100)
    sick = {p["name"] for p in LIVE if (not p["selling_price"]) or not p["image_url"] or not p["hsn_code"] or p["gst_percentage"] is None
            or (p["stock_quantity"] is not None and p["stock_quantity"] < 10) or not p["is_active"] or not p["is_published"]
            or (p["selling_price"] and p["selling_price"] > p["standard_price"]) or (p["selling_price"] and p["ceiling_price"] and p["selling_price"] > p["ceiling_price"])}
    ok = set(names(out)) == sick and total(out) == len(sick) and all(r["attention"] for r in out["data"])
    return (VALID, f"{len(sick)} products, each with the list of its problems") if ok else (WRONG, names(out))


# =================================== G. categories and brands ===================================
@question("G1", "What categories do we have?", VALID)
def g1(ask):
    got = [r["name"] for r in ask("list_categories", limit=100)["data"]]
    return (VALID, f"{len(got)} categories, with level and path") if sorted(got) == sorted(c["name"] for c in F.CATEGORIES) else (WRONG, got)


@question("G2", "What is under the Fertilisers category?", VALID)
def g2(ask):
    got = [r["path"] for r in ask("get_category_tree", category_id="CAT0001")["data"]]
    return (VALID, f"{got}") if got == ["Fertilisers", "Fertilisers > Urea", "Fertilisers > Urea > Neem Coated Urea"] else (WRONG, got)


@question("G3", "How many of my own products are in each category?", VALID)
def g3(ask):
    got = {c["name"]: c["products"] for c in ask("get_catalog_totals")["data"]["by_category"]}
    t = Counter(cat_name.get(p["category_id"], "Not set") if p["category_id"] else "Not set" for p in LIVE)
    return (VALID, f"{got}") if got == dict(t) else (WRONG, f"{got} vs {dict(t)}")


@question("G4", "Which category has the most of my products?", VALID)
def g4(ask):
    top = ask("get_catalog_totals")["data"]["by_category"][0]
    best = Counter(cat_name[p["category_id"]] for p in LIVE if p["category_id"]).most_common(1)[0]
    return (VALID, f"{best[0]} with {best[1]}") if (top["name"], top["products"]) == best else (WRONG, top)


@question("G5", "How many products are in the Seeds category on the whole platform?", VALID)
def g5(ask):
    out = ask("list_categories", search="Seeds", limit=100)
    row = next(r for r in out["data"] if r["name"] == "Seeds")
    ok = row["product_count"] == 300 and "every product on the platform" in out["note"]["product_count"]
    return (VALID, "300, and the note says it is platform-wide, not the partner's own 4") if ok else (WRONG, row)


@question("G6", "Which brands do we sell?", VALID)
def g6(ask):
    got = names(ask("list_brands", limit=100))
    return (VALID, f"{got}") if sorted(got) == sorted(b["name"] for b in F.BRANDS) else (WRONG, got)


@question("G7", "Which brand has the most products?", VALID)
def g7(ask):
    rows = ask("list_brands", limit=100)["data"]
    best = max(rows, key=lambda r: r["product_count"])
    t = Counter(p["brand_name"] for p in LIVE if p["brand_name"]).most_common(1)[0]
    return (VALID, f"{best['name']} with {best['product_count']}") if (best["name"], best["product_count"]) == t else (WRONG, best)


@question("G8", "Which brands have no products in my catalog?", VALID)
def g8(ask):
    got = [r["name"] for r in ask("list_brands", limit=100)["data"] if not r["has_products"]]
    t = [b["name"] for b in F.BRANDS if b["name"] not in {p["brand_name"] for p in LIVE}]
    return (VALID, f"{got}") if sorted(got) == sorted(t) else (WRONG, f"{got} vs {t}")


@question("G9", "Which of our brands are inactive?", GAP)
def g9(ask):
    rows = ask("list_brands", limit=100)["data"]
    if any(r["is_active"] is False for r in rows):
        return WRONG, "an inactive brand came back"
    return GAP, "the backend lists only active brands for a partner (it forces include_inactive off), so inactive brands cannot be listed"


# =================================== H. seasonal offers ===================================
def offers_by(ask, status):
    return ask("list_seasonal_offers", status=status, limit=100)


@question("H1", "Which seasonal offers are running now?", VALID)
def h1(ask):
    out = offers_by(ask, "active")
    t = [r["name"] for r in F.offers() if r["start_date"] <= TODAY.isoformat() <= r["end_date"]]
    return (VALID, f"{t}") if same(names(out), t) and total(out) == len(t) else (WRONG, names(out))


@question("H2", "Which offers are coming up, and when do they start?", VALID)
def h2(ask):
    rows = offers_by(ask, "upcoming")["data"]
    t = [(r["name"], (d(r["start_date"]) - TODAY).days) for r in F.offers() if d(r["start_date"]) > TODAY]
    return (VALID, f"{t}") if [(r["name"], r["days_to_start"]) for r in rows] == t else (WRONG, rows)


@question("H3", "Which offers have expired?", VALID)
def h3(ask):
    t = [r["name"] for r in F.offers() if d(r["end_date"]) < TODAY]
    return (VALID, f"{t}") if same(names(offers_by(ask, "expired")), t) else (WRONG, "")


@question("H4", "Which running offers end in the next 10 days?", PARTIAL)
def h4(ask):
    got = sorted(r["name"] for r in offers_by(ask, "active")["data"] if r["days_left"] is not None and r["days_left"] <= 10)
    t = sorted(r["name"] for r in F.offers() if d(r["start_date"]) <= TODAY <= d(r["end_date"]) and (d(r["end_date"]) - TODAY).days <= 10)
    if got != t:
        return WRONG, f"{got} vs {t}"
    return PARTIAL, "right, but there is no filter for offers ending soon: the model reads days_left on each running offer"


@question("H5", "How big is the seasonal discount on Urea 50kg?", VALID)
def h5(ask):
    r = next(x for x in ask("list_seasonal_offers", search="Urea 50kg")["data"])
    return (VALID, f"{r['seasonal_discount_pct']}% below the selling price, {r['seasonal_vs_mrp_pct']}% below the MRP") if (r["seasonal_discount_pct"], r["seasonal_vs_mrp_pct"]) == (7.4, 16.7) else (WRONG, r)


@question("H6", "Which states is the Maize Seeds offer for?", VALID)
def h6(ask):
    r = next(x for x in ask("list_seasonal_offers", search="Maize")["data"])
    return (VALID, f"{r['states']}") if r["states"] == ["Telangana", "Maharashtra"] and r["festival"] == "Winter offer" else (WRONG, r)


@question("H7", "Which products have no seasonal offer at all?", PARTIAL)
def h7(ask):
    with_offer = {r["name"] for r in ask("list_seasonal_offers", limit=100)["data"]}
    t = [p["name"] for p in LIVE if p["name"] not in with_offer]
    if len(t) != len(LIVE) - len(F.WINDOWS):
        return WRONG, t
    return PARTIAL, "the products with an offer are listed; the ones without need the model to subtract them from the catalog list itself"


# =================================== I. the structure ===================================
@question("I1", "What are my top-level categories?", VALID)
def i1(ask):
    got = [r["name"] for r in ask("get_category_tree")["data"] if r["level"] == "category"]
    t = [c["name"] for c in F.CATEGORIES if not c["parent_category_id"] and c["status"] != "inactive"]
    return (VALID, f"{got} (inactive categories are not in the tree)") if got == t else (WRONG, f"{got} vs {t}")


@question("I2", "How many products were changed in the last 30 days?", VALID)
def i2(ask):
    n = ask("get_catalog_totals")["data"]["recent"]["updated"]
    t = len([p for p in LIVE if (TODAY - d(p["updated_at"][:10])).days <= 30])
    return (VALID, str(n)) if n == t else (WRONG, f"{n} vs {t}")


# =================================== running ===================================
def run_all():
    results = []
    for qid, text, want, fn in QUESTIONS:
        ask = Ask()
        verdict, detail = fn(ask)
        results.append((qid, text, want, verdict, detail, ", ".join(dict.fromkeys(ask.calls))))
    return results


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 60
