"""Dealer support tickets (DLR014): names for ids, filters that read every page, totals, contact."""
import json
from datetime import date
from unittest import mock

import httpx

from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

TODAY = date(2026, 11, 30)
LOOKUPS = {"statuses": [{"id": "IS01", "name": "Open"}, {"id": "IS05", "name": "Resolved"}],
           "priorities": [{"id": "P1", "name": "High"}], "categories": [{"id": "C1", "name": "Orders"}]}


def ticket(i, status="IS01", day="2026-11-01", by="Sub Dealer A"):
    return {"ticket_id": f"t{i}", "ticket_number": f"TKT-{i}", "subject": f"Subject {i}", "status_id": status,
            "priority_id": "P1", "category_id": "C1", "raised_by_name": by, "created_at": f"{day}T08:00:00+00:00",
            "updated_at": f"{day}T09:00:00+00:00"}


TICKETS = [ticket(1), ticket(2, "IS05", "2026-11-05"), ticket(3, day="2026-11-25", by="Sub Dealer B")]


def backend(request):
    path, q = request.url.path, dict(request.url.params)
    if path.endswith("/tickets/lookups"):
        return httpx.Response(200, json={"data": LOOKUPS})
    if path.endswith("/tickets/dashboard"):
        return httpx.Response(200, json={"data": {"total": 3, "open": 2, "resolved": 1}})
    rows = TICKETS
    if q.get("status_id"):
        rows = [t for t in rows if t["status_id"] == q["status_id"]]
    skip, limit = int(q.get("skip", 0)), int(q.get("limit", 10))
    return httpx.Response(200, json={"data": rows[skip:skip + limit], "total": len(rows)})


def run(tool, args):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY):
        return json.loads(invoke(tool, args, backend, CTX).content)


def test_a_status_name_is_turned_into_its_id():
    out = run("list_my_tickets", {"status": "resolved"})
    assert [t["ticket_number"] for t in out["data"]] == ["TKT-2"]


def test_an_unknown_status_name_is_refused_with_the_choices():
    out = run("list_my_tickets", {"status": "Bogus"})
    assert out["ok"] is False and "Open" in out["error"]


def test_open_only_and_age_read_every_page_and_count_exactly():
    out = run("list_my_tickets", {"open_only": True, "older_than_days": 7})
    assert [t["ticket_number"] for t in out["data"]] == ["TKT-1"] and out["note"]["rows_total"] == 1
    assert out["data"][0]["age_days"] == 29


def test_raised_by_filters_on_the_name():
    out = run("list_my_tickets", {"raised_by": "sub dealer b"})
    assert [t["ticket_number"] for t in out["data"]] == ["TKT-3"]


def test_totals_count_all_tickets_and_the_open_ones_by_age():
    data = run("get_my_ticket_totals", {})["data"]
    assert data["tickets"]["count"] == 3 and data["tickets"]["open"] == 2
    assert run("get_my_ticket_totals", {"compare_from": "2026-10-01"})["ok"] is False
