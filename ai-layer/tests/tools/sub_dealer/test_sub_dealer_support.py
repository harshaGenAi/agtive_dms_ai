"""Sub-dealer support (SDL012): direction (mine vs retailers'), full dashboard, names for ids, every-page filters, totals, privacy."""
import json
from unittest import mock

import httpx

from tests.fixtures.sub_dealer.support import NOW, SECRETS, SPECS, TICKETS, TODAY, Backend
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics


def run(tool, args=None, backend=None):
    with mock.patch.object(order_metrics, "_today", return_value=TODAY), mock.patch.object(order_metrics, "_now", return_value=NOW):
        return json.loads(invoke(tool, args or {}, backend or Backend(), CTX).content)


def leaked(out):
    text = json.dumps(out)
    return [s for s in SECRETS if s in text] + [k for k in ("blob/", "raised_by_org_id", "assigned_org_id") if k in text]


def test_every_ticket_says_whose_it_is():
    out = run("list_sub_dealer_tickets")
    by = {r["ticket_number"]: r for r in out["data"]}
    assert by["T-1"]["direction"] == "raised_by_me" and by["T-1"]["with_me"] is False
    assert by["T-2"]["direction"] == "from_retailer" and by["T-2"]["with_me"] is True
    assert by["T-6"]["direction"] == "other" and by["T-6"]["with_me"] is True
    assert out["note"]["page_totals"]["by_direction"] == {"raised_by_me": 3, "from_retailer": 4, "other": 1}
    assert out["note"]["rows_total"] == 8
    assert not leaked(out), leaked(out)


def test_list_default_page_is_25_and_names_work_as_filters():
    backend = Backend()
    run("list_sub_dealer_tickets", {"status": "Open", "category": "Payments"}, backend)
    last = backend.requests[-1].url.params
    assert last["limit"] == "25" and last["status_id"] == "IS01" and last["category_id"] == "CAT02"
    assert run("list_sub_dealer_tickets", {"status": "Nonsense"})["ok"] is False


def test_filters_that_read_every_ticket():
    mine = run("list_sub_dealer_tickets", {"direction": "from_retailer", "open_only": True})
    assert sorted(r["ticket_number"] for r in mine["data"]) == ["T-2", "T-3", "T-7"] and mine["note"]["scan"]["complete"]
    old = run("list_sub_dealer_tickets", {"older_than_days": 7})
    assert sorted(r["ticket_number"] for r in old["data"]) == ["T-1", "T-3", "T-7", "T-8"]
    by = run("list_sub_dealer_tickets", {"raised_by": "kisan"})
    assert sorted(r["ticket_number"] for r in by["data"]) == ["T-3", "T-7"]


def test_dashboard_reads_the_two_statuses_the_backend_leaves_out():
    d = run("get_sub_dealer_ticket_dashboard")["data"]
    assert d["total"] == 8 and d["pending_customer"] == 1 and d["reopened"] == 1 and d["split_check"] is True
    assert d["unresolved"] == 6 and d["resolved_or_closed_pct"] == 25.0


def test_totals_read_every_ticket_and_split_by_direction():
    d = run("get_sub_dealer_ticket_totals")["data"]
    assert d["by_direction"]["from_retailer"] == {"tickets": 4, "open": 3}
    assert d["by_direction"]["raised_by_me"] == {"tickets": 3, "open": 2}
    open_with_me = [s for s in SPECS if s[6] == "SUB_DEALER" and s[3] not in ("IS05", "IS06")]
    assert d["open_with_me"] == len(open_with_me) == 3
    assert set(run("get_sub_dealer_ticket_totals", {"direction": "from_retailer"})["data"]["by_direction"]) == {"from_retailer"}


def test_totals_period_compare_and_a_half_comparison_is_refused():
    out = run("get_sub_dealer_ticket_totals", {"date_from": "2026-11-01", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    assert out["ok"] and "compare" in out["data"]
    assert run("get_sub_dealer_ticket_totals", {"compare_from": "2026-10-01"})["ok"] is False


def test_totals_read_beyond_one_page():
    many = [dict(TICKETS[1], ticket_id=f"m{i}", ticket_number=f"M-{i}") for i in range(130)]
    out = run("get_sub_dealer_ticket_totals", {}, Backend(many))
    assert out["note"]["scan"] == {"orders_read": 130, "orders_matching": 130, "complete": True}


def test_ticket_text_is_masked_and_the_person_object_keeps_only_a_name():
    out = run("get_sub_dealer_ticket", {"ticket_id": "tid1"})
    assert out["ok"] and not leaked(out), leaked(out)
    assert out["data"]["direction"] == "raised_by_me" and out["data"]["raised_by_user_name"] == "Self SD Owner"
    two = run("get_sub_dealer_ticket", {"ticket_id": "tid2"})
    assert not leaked(two) and two["data"]["comment_count"] == 1


def test_contact_is_the_public_care_line_and_open_now_is_worked_out():
    out = run("get_sub_dealer_support_contact")
    assert out["ok"] and out["data"]["open_now"] is True       # Tuesday 10:30 India


def test_lookups_count_the_options():
    out = run("get_sub_dealer_ticket_lookups")
    assert out["data"]["counts"]["statuses"] == 7


def test_no_tool_raises_on_an_odd_reply():
    calls = (("list_sub_dealer_tickets", {}), ("list_sub_dealer_tickets", {"open_only": True}), ("get_sub_dealer_ticket_totals", {}),
             ("get_sub_dealer_ticket_dashboard", {}), ("get_sub_dealer_ticket_lookups", {}), ("get_sub_dealer_ticket", {"ticket_id": "a"}),
             ("get_sub_dealer_support_contact", {}))
    for body in ([], None, "x", {"data": None}, {"data": {"odd": 1}}, {"data": [1, "a", None]}):
        for tool, args in calls:
            json.loads(invoke(tool, args, lambda r, b=body: httpx.Response(200, json=b), CTX).content)
