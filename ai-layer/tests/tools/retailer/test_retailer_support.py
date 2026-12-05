"""Retailer support tickets (RET009): direction (mine vs farmers'), names for ids, full-page filters, totals, contact."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import invoke
from tools.partner.orders import metrics as order_metrics

CTX = None
TODAY = date(2026, 12, 4)
LOOKUPS = {"statuses": [{"id": "IS01", "name": "Open"}, {"id": "IS05", "name": "Resolved"}],
           "priorities": [{"id": "P1", "name": "High"}], "categories": [{"id": "C1", "name": "Orders"}]}


def ticket(i, status="IS01", day="2026-11-01", kind="RETAILER", by="Me Retail", assigned="RETAILER", phone=False):
    row = {"ticket_id": f"t{i}", "ticket_number": f"TKT-{i}", "subject": f"Subject {i}", "status_id": status,
           "priority_id": "P1", "category_id": "C1", "raised_by_org_type": kind, "raised_by_name": by,
           "assigned_role": assigned, "created_at": f"{day}T08:00:00+00:00", "updated_at": f"{day}T09:00:00+00:00",
           "description": "call me on 98765 43210 or a@b.com" if phone else "text"}
    return row


TICKETS = [ticket(1, assigned="DEALER"), ticket(2, "IS05", "2026-11-05", kind="FARMER", by="Ramu"),
           ticket(3, day="2026-11-25", kind="FARMER", by="Sita"), ticket(4, day="2026-11-28", phone=True)]


def backend(request):
    path, q = request.url.path, dict(request.url.params)
    if path.endswith("/tickets/lookups"):
        return httpx.Response(200, json={"data": LOOKUPS})
    if path.endswith("/tickets/dashboard"):
        return httpx.Response(200, json={"data": {"total": 4, "open": 3, "resolved": 1}})
    if "/tickets/t" in path:
        t = next(x for x in TICKETS if x["ticket_id"] == path.rsplit("/", 1)[-1])
        return httpx.Response(200, json={"data": {**t, "comments": [], "escalations": []}})
    rows = TICKETS
    if q.get("status_id"):
        rows = [t for t in rows if t["status_id"] == q["status_id"]]
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})


def run(tool, args, fn=backend):
    from tests.helpers import CTX as ctx
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args, fn, ctx).content)


def test_each_ticket_says_which_way_it_goes():
    out = run("list_retailer_tickets", {})
    got = {t["ticket_number"]: (t["direction"], t["with_me"]) for t in out["data"]}
    assert got == {"TKT-1": ("raised_by_me", False), "TKT-2": ("from_customer", True),
                   "TKT-3": ("from_customer", True), "TKT-4": ("raised_by_me", True)}
    assert out["note"]["page_totals"]["by_direction"] == {"raised_by_me": 2, "from_customer": 2}


def test_direction_filter_reads_every_page_and_counts_exactly():
    out = run("list_retailer_tickets", {"direction": "from_customer", "open_only": True})
    assert [t["ticket_number"] for t in out["data"]] == ["TKT-3"] and out["note"]["rows_total"] == 1


def test_status_name_and_unknown_name():
    assert [t["ticket_number"] for t in run("list_retailer_tickets", {"status": "resolved"})["data"]] == ["TKT-2"]
    bad = run("list_retailer_tickets", {"status": "Bogus"})
    assert bad["ok"] is False and "Open" in bad["error"]


def test_older_than_and_raised_by():
    assert [t["ticket_number"] for t in run("list_retailer_tickets", {"older_than_days": 20})["data"]] == ["TKT-1"]
    assert [t["ticket_number"] for t in run("list_retailer_tickets", {"raised_by": "sita"})["data"]] == ["TKT-3"]


def test_totals_split_by_direction_and_filter():
    data = run("get_retailer_ticket_totals", {})["data"]
    assert data["tickets"]["count"] == 4 and data["tickets"]["open"] == 3
    assert data["by_direction"] == {"raised_by_me": {"tickets": 2, "open": 2}, "from_customer": {"tickets": 2, "open": 1}}
    assert data["open_with_me"] == 2
    mine = run("get_retailer_ticket_totals", {"direction": "from_customer"})["data"]
    assert mine["tickets"]["count"] == 2
    assert run("get_retailer_ticket_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_totals_with_an_empty_reply_do_not_raise():
    empty = lambda r: httpx.Response(200, json={"data": LOOKUPS if r.url.path.endswith("lookups") else []})
    assert run("get_retailer_ticket_totals", {}, empty)["ok"] is True
    assert run("list_retailer_tickets", {"open_only": True}, empty)["ok"] is True


def test_dashboard_adds_the_two_missing_statuses():
    out = run("get_retailer_ticket_dashboard", {})
    assert out["data"]["pending_customer"] == 0 and out["data"]["unresolved"] == 3


def test_ticket_text_is_masked_and_carries_direction():
    out = run("get_retailer_ticket", {"ticket_id": "t4"})["data"]
    assert "98765" not in out["description"] and "a@b.com" not in out["description"]
    assert out["direction"] == "raised_by_me"
