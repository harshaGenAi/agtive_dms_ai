"""Order lists are slimmed before the model sees them; the full order stays on the get-order tools."""
import asyncio
import json

import httpx

from app.session.context import UserContext
from app.core.trimmer import trim
from tests.helpers import BY_NAME

BIG_ROW = {
    "order_id": "o1", "order_number": "SO-2026-00001", "order_status": "APPROVED", "net_amount": 100.0,
    "total_discount": 10.0, "farmer_mobile": "9999999999", "invoice_details": {"billing_address": "x" * 200},
    "dispatch_details": {"lr_number": None}, "delivery_details": {"mobile_number": "1"},
    "items": [{"product_name": "Pumpkin", "ordered_qty": 1.0, "unit_price": 2400.0, "image": "https://img/x.png",
               "gst_amount": 120.0, "item_id": "i1"}],
}


def test_nested_fields_are_projected():
    data, _ = trim({"data": [BIG_ROW], "total": 1}, ["order_number", ("items", ["product_name"])], 20)
    assert data == [{"order_number": "SO-2026-00001", "items": [{"product_name": "Pumpkin"}]}]


def run(name, ctx):
    async def go():
        handler = lambda r: httpx.Response(200, json={"data": [BIG_ROW], "total": 1})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            call = {"name": name, "args": {}, "id": "c", "type": "tool_call"}
            return await BY_NAME[name].ainvoke(call, {"configurable": {"user_ctx": ctx, "http": http}})
    return json.loads(asyncio.run(go()).content)


def test_every_order_list_tool_returns_the_slim_row():
    farmer = UserContext(token="t", user_id="u", org_id="u", org_type="FARMER", allowed_modules=set(), role="Farmer")
    out = run("list_my_farmer_orders", farmer)
    row = out["data"][0]
    assert row["order_number"] == "SO-2026-00001" and row["net_amount"] == 100.0
    assert row["items"] == [{"product_name": "Pumpkin", "ordered_qty": 1.0, "unit_price": 2400.0}]
    for dropped in ("invoice_details", "dispatch_details", "delivery_details", "farmer_mobile"):
        assert dropped not in row
    assert out["note"]["rows_shown"] == 1 and out["note"]["rows_total"] == 1  # farmer note adds page_totals


def test_all_six_order_list_tools_use_a_field_list():
    from pathlib import Path
    # Paths are relative to the ai-layer folder (pytest.ini sets it as the root).
    # Every portal now has its own order list field list.
    sub_dealer = (Path("tools") / "sub_dealer" / "orders" / "tools.py").read_text(encoding="utf-8")
    assert "SUB_DEALER_ORDER_LIST_FIELDS" in sub_dealer
    retailer = (Path("tools") / "retailer" / "orders" / "tools.py").read_text(encoding="utf-8")
    assert "fields=" in retailer
    farmer = (Path("tools") / "farmer" / "orders" / "tools.py").read_text(encoding="utf-8")
    assert "FARMER_ORDER_LIST_FIELDS" in farmer
    dealer = (Path("tools") / "dealer" / "orders" / "tools.py").read_text(encoding="utf-8")
    assert "fields=DEALER_ORDER_LIST_FIELDS" in dealer
    partner = (Path("tools") / "partner" / "orders" / "tools.py").read_text(encoding="utf-8")
    assert "fields=PARTNER_ORDER_LIST_FIELDS" in partner
