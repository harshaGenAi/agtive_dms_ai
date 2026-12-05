"""The partner support-ticket tools (PRT015): what each keeps, drops, masks and adds."""
import json
from datetime import datetime, timezone
from unittest import mock

import httpx

from tests.fixtures.partner import support as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

NUM = lambda out: {r["ticket_number"][-4:]: r for r in out["data"]}
LIST_FLAGS = ("category", "priority", "is_open", "age_days", "days_to_resolve", "days_since_update", "comment_count",
              "last_comment_on", "escalation_count", "description_length", "has_attachment")


def run(tool, args=None, handler=F.backend, now=F.NOW):
    with mock.patch.object(order_metrics, "_today", return_value=F.TODAY), mock.patch.object(order_metrics, "_now", return_value=now):
        return json.loads(invoke(tool, args or {}, handler, CTX).content)


def recorded(tool, args=None):
    seen = []

    def handler(request):
        seen.append(request)
        return F.backend(request)

    return run(tool, args, handler), seen


# =================================== get_support_dashboard ===================================
def test_dashboard_keeps_the_six_counts_and_reads_the_two_missing_statuses():
    d = run("get_support_dashboard")["data"]
    assert (d["total"], d["open"], d["assigned"], d["in_progress"], d["resolved"], d["closed"]) == (10, 2, 2, 1, 2, 1)
    assert (d["pending_customer"], d["reopened"], d["split_check"]) == (1, 1, True)           # 2+2+1+1+2+1+1 = 10
    assert (d["unresolved"], d["resolved_or_closed_pct"]) == (7, 30.0)
    assert d["status_share_pct"]["pending_customer"] == 10.0 and d["status_share_pct"]["open"] == 20.0


def test_dashboard_split_check_is_false_when_the_counts_do_not_add_up():
    def handler(request):
        if request.url.path.endswith("/dashboard"):
            return httpx.Response(200, json={"data": {"total": 12, "open": 2, "assigned": 2, "in_progress": 1, "resolved": 2, "closed": 1}})
        return F.backend(request)

    assert run("get_support_dashboard", handler=handler)["data"]["split_check"] is False


def test_dashboard_still_answers_when_an_extra_read_fails():
    def handler(request):
        if request.url.path.endswith("/dashboard"):
            return F.backend(request)
        return httpx.Response(500, json={"detail": "boom"})

    out = run("get_support_dashboard", handler=handler)
    assert out["ok"] is True and out["data"]["total"] == 10 and "pending_customer" not in out["data"] and "not split" in out["note"]["split"]


# =================================== get_support_ticket_lookups ===================================
def test_lookups_are_kept_and_counted():
    d = run("get_support_ticket_lookups")["data"]
    assert d["counts"] == {"categories": 4, "priorities": 3, "statuses": 7, "resolution_types": 2, "help_topics": 2}
    assert d["statuses"][0] == {"id": "IS01", "name": "Open"}


# =================================== list_support_tickets ===================================
def test_list_keeps_19_fields_adds_11_and_never_returns_text_or_links():
    out, seen = recorded("list_support_tickets")
    assert seen[-1].url.params["limit"] == "25"
    row = out["data"][0]
    assert len([k for k in row if k not in LIST_FLAGS]) == 19
    for gone in ("description", "comments", "escalations", "resolution_notes", "attachment_url", "raised_by_org_id", "assigned_org_id",
                 "assigned_code", "freescout_conversation_id", "resolution_type_id", "help_topic_id"):
        assert gone not in row, gone
    assert "9876543210" not in json.dumps(out) and "example.com" not in json.dumps(out) and "storage" not in json.dumps(out)


def test_list_ticket_figures():
    rows = NUM(run("list_support_tickets", {"limit": 100}))
    assert (rows["0001"]["category"], rows["0001"]["priority"], rows["0001"]["is_open"], rows["0001"]["age_days"]) == ("Payments", "High", True, 11)
    assert (rows["0001"]["days_since_update"], rows["0001"]["comment_count"], rows["0001"]["has_attachment"]) == (11, 0, True)
    assert (rows["0003"]["comment_count"], rows["0003"]["escalation_count"], rows["0003"]["last_comment_on"]) == (3, 1, "2026-11-30")
    assert (rows["0005"]["is_open"], rows["0005"]["days_to_resolve"], rows["0005"]["age_days"]) == (False, 3, None)
    assert (rows["0006"]["days_to_resolve"], rows["0006"]["status_label"]) == (5, "Closed")                # resolved first, then closed
    assert (rows["0007"]["is_open"], rows["0007"]["age_days"], rows["0007"]["days_to_resolve"], rows["0007"]["escalation_count"]) == (True, 57, None, 2)
    assert rows["0008"]["age_days"] == 0 and rows["0010"]["description_length"] == len("Wrong price shown.")


def test_list_page_totals():
    t = run("list_support_tickets", {"limit": 100})["note"]["page_totals"]
    assert (t["tickets"], t["open"], t["oldest_open_days"], t["unassigned"]) == (10, 7, 57, 2)
    assert t["by_status"] == {"Open": 2, "Assigned": 2, "In Progress": 1, "Pending Customer": 1, "Resolved": 2, "Closed": 1, "Reopened": 1}
    assert "this page" in t["scope"]


def test_list_takes_a_status_priority_and_category_by_name_and_sends_the_ids():
    out, seen = recorded("list_support_tickets", {"status": "open", "priority": "high"})
    q = seen[-1].url.params
    assert (q["status_id"], q["priority_id"]) == ("IS01", "PR01") and sorted(NUM(out)) == ["0001"]
    out, seen = recorded("list_support_tickets", {"status": "progress", "category": "technical"})            # a part of a name is enough
    assert seen[-1].url.params["status_id"] == "IS03" and seen[-1].url.params["category_id"] == "CAT04" and sorted(NUM(out)) == ["0003"]
    _, seen = recorded("list_support_tickets", {"status_id": "IS05"})
    assert seen[-1].url.params["status_id"] == "IS05"                                                        # an id still works


def test_list_says_which_names_exist_when_the_name_is_wrong_or_ambiguous():
    bad = run("list_support_tickets", {"status": "frozen"})
    assert bad["ok"] is False and "Open, Assigned" in bad["error"]
    ambiguous = run("list_support_tickets", {"status": "re"})                                               # Resolved or Reopened
    assert ambiguous["ok"] is False and "Reopened" in ambiguous["error"]


def test_list_open_older_search_and_raiser_filters_read_every_ticket():
    open_ = run("list_support_tickets", {"open_only": True, "limit": 100})
    assert sorted(NUM(open_)) == ["0001", "0002", "0003", "0004", "0007", "0008", "0009"] and open_["note"]["rows_total"] == 7
    assert open_["note"]["scan"]["complete"] is True
    old = run("list_support_tickets", {"older_than_days": 7, "limit": 100})
    assert sorted(NUM(old)) == ["0001", "0003", "0004", "0007"]
    assert sorted(NUM(run("list_support_tickets", {"search": "payment", "limit": 100}))) == ["0001", "0004", "0008", "0009"]   # subject and category
    assert sorted(NUM(run("list_support_tickets", {"raised_by": "kisan", "limit": 100}))) == ["0003", "0006", "0009"]
    assert sorted(NUM(run("list_support_tickets", {"open_only": True, "raised_by": "kisan", "limit": 100}))) == ["0003", "0009"]


def test_list_filters_page_the_filtered_set():
    out = run("list_support_tickets", {"open_only": True, "skip": 5, "limit": 5})
    assert out["note"]["rows_total"] == 7 and len(out["data"]) == 2


# =================================== get_support_ticket ===================================
def test_detail_masks_personal_identifiers_in_the_text():
    d = run("get_support_ticket", {"ticket_id": F.TICKETS[0]["ticket_id"]})["data"]
    text = json.dumps(d)
    for raw in ("9876543210", "ravi.kumar@example.com", "ABCDE1234F"):
        assert raw not in text, raw
    assert d["description"].startswith("Paid 5000 yesterday.") and "3210" in d["description"] and "example.com" in d["description"]
    third = run("get_support_ticket", {"ticket_id": F.TICKETS[2]["ticket_id"]})["data"]
    assert "98765 43210" not in json.dumps(third) and "9000000001" not in json.dumps(third)
    resolved = run("get_support_ticket", {"ticket_id": F.TICKETS[4]["ticket_id"]})["data"]
    assert "9123456789" not in json.dumps(resolved) and resolved["resolution_notes"].startswith("Resolved after the data fix.")


def test_detail_keeps_23_fields_and_drops_ids_and_links():
    d = run("get_support_ticket", {"ticket_id": F.TICKETS[2]["ticket_id"]})["data"]
    assert len([k for k in d if k not in ("category", "priority", "is_open", "age_days", "days_to_resolve", "days_since_update", "comment_count",
                                          "last_comment_on", "escalation_count", "description_length", "has_attachment",
                                          "first_response_hours", "last_comment_by", "text_shortened")]) == 23
    for gone in ("raised_by_org_id", "attachment_url", "resolution_type_id", "help_topic_id", "assigned_org_id", "assigned_code", "freescout_conversation_id"):
        assert gone not in d, gone
    assert set(d["comments"][0]) == {"message", "is_internal_note", "commented_by_user_name", "commented_by_org_type", "created_at"}
    assert set(d["escalations"][0]) == {"from_role", "to_role", "reason", "escalated_at"}


def test_detail_figures():
    d = run("get_support_ticket", {"ticket_id": F.TICKETS[2]["ticket_id"]})["data"]
    assert (d["category"], d["priority"], d["status_label"], d["age_days"], d["days_since_update"]) == ("Technical", "High", "In Progress", 21, 1)
    assert (d["comment_count"], d["escalation_count"], d["last_comment_by"], d["first_response_hours"]) == (3, 1, "PARTNER", 25.0)
    assert d["comments"][2]["is_internal_note"] is True and d["text_shortened"] is False
    resolved = run("get_support_ticket", {"ticket_id": F.TICKETS[4]["ticket_id"]})["data"]
    assert (resolved["is_open"], resolved["days_to_resolve"], resolved["age_days"]) == (False, 3, None)
    none = run("get_support_ticket", {"ticket_id": F.TICKETS[0]["ticket_id"]})["data"]
    assert (none["first_response_hours"], none["last_comment_by"], none["comment_count"]) == (None, None, 0)       # nobody has replied


def test_detail_cuts_long_text_and_says_so():
    long = dict(F.TICKETS[1], description="word " * 400, comments=[F.comment("2026-11-26", "Asha Rao", "PARTNER", "x" * 900)])
    handler = lambda request: httpx.Response(200, json={"data": long})
    d = run("get_support_ticket", {"ticket_id": long["ticket_id"]}, handler=handler)["data"]
    assert len(d["description"]) <= 600 and d["description"].endswith("…") and len(d["comments"][0]["message"]) <= 400
    assert d["text_shortened"] is True and d["description_length"] == 2000


def test_detail_keeps_only_the_name_when_a_person_arrives_as_an_object():
    row = dict(F.TICKETS[1], assigned_user_name={"name": "Asha Rao", "email": "asha@example.com", "avatar_url": "https://img/a.png"})
    row["comments"] = [dict(row["comments"][0], commented_by_user_name={"name": "Asha Rao", "email": "asha@example.com"})]
    d = run("get_support_ticket", {"ticket_id": row["ticket_id"]}, handler=lambda r: httpx.Response(200, json={"data": row}))["data"]
    assert d["assigned_user_name"] == "Asha Rao" and d["comments"][0]["commented_by_user_name"] == "Asha Rao"
    assert "example.com" not in json.dumps(d) and "avatar" not in json.dumps(d)


def test_detail_of_an_unknown_ticket_is_a_clear_error():
    out = run("get_support_ticket", {"ticket_id": "nope"})
    assert out["ok"] is False and "Nothing found" in out["error"]


# =================================== get_support_contact ===================================
def test_contact_says_support_is_open_during_business_hours():
    d = run("get_support_contact")["data"]                                                          # Tuesday 10:30 India
    assert (d["open_now"], d["today_hours"]) == (True, "9:00 AM - 6:00 PM")
    assert (d["customer_care_number"], d["customer_care_hours"]) == ("1800-120-4567", "Mon-Sat, 9 AM - 6 PM")      # the public line, not masked
    assert (d["support_email"], d["email_response_time"]) == ("support@agripurchase.in", "Replies within 24 hours") and "customerCare" not in d


def test_contact_is_closed_in_the_evening_and_on_sunday():
    evening = datetime(2026, 12, 1, 14, 30, tzinfo=timezone.utc)                                    # 20:00 India
    assert run("get_support_contact", now=evening)["data"]["open_now"] is False
    sunday = run("get_support_contact", now=datetime(2026, 11, 29, 6, 0, tzinfo=timezone.utc))["data"]
    assert (sunday["open_now"], sunday["today_hours"]) == (False, "Closed")


def test_contact_with_hours_it_cannot_read_gives_no_answer_not_a_wrong_one():
    odd = {"customerCare": {"phone": "1", "displayHours": "x"}, "email": {"address": "a@b.in", "responseTimeNote": ""},
           "businessHours": [{"days": "Weekdays", "hours": "by appointment"}]}
    d = run("get_support_contact", handler=lambda r: httpx.Response(200, json={"data": odd}))["data"]
    assert d["open_now"] is None and d["today_hours"] is None


# =================================== get_support_totals ===================================
def test_totals_tickets_open_and_age():
    d = run("get_support_totals")["data"]
    assert d["tickets"] == {"count": 10, "open": 7, "resolved_or_closed": 3, "resolved_or_closed_pct": 30.0, "reopened": 1, "escalated": 2, "with_attachment": 2}
    o = d["open"]
    assert (o["count"], o["unassigned"], o["older_than_7_days"], o["no_update_for_7_days"]) == (7, 2, 4, 1)
    assert o["by_age"] == {"0-2 days": 1, "3-7 days": 2, "8-14 days": 1, "15-30 days": 2, "31+ days": 1}
    assert o["oldest"] == {"ticket_number": "SUP-2026-0007", "age_days": 57, "status": "Reopened"}


def test_totals_resolution_and_first_response():
    r = run("get_support_totals")["data"]["resolution"]
    assert (r["resolved_count"], r["avg_days_to_resolve"], r["fastest_days"], r["slowest_days"], r["resolved_within_3_days_pct"]) == (3, 3.3, 2, 5, 66.7)
    assert (r["avg_first_response_hours"], r["tickets_with_a_reply"]) == (25.0, 7)


def test_totals_groupings():
    d = run("get_support_totals")["data"]
    assert d["by_priority"] == {"High": 4, "Medium": 4, "Low": 2} and d["by_category"] == {"Payments": 4, "Orders": 2, "Product": 2, "Technical": 2}
    assert d["by_status"]["Open"] == 2 and d["by_status"]["Pending Customer"] == 1
    assert d["by_month"] == [{"month": "2026-10", "raised": 2, "resolved": 1}, {"month": "2026-11", "raised": 7, "resolved": 2},
                             {"month": "2026-12", "raised": 1, "resolved": 0}]
    assert d["top_raisers"] == [{"raised_by": "Green Agro", "tickets": 4, "open": 3}, {"raised_by": "Kisan Mart", "tickets": 3, "open": 2},
                                {"raised_by": "Sunrise Traders", "tickets": 3, "open": 2}]
    assert d["open_by_assignee"] == {"Asha Rao": 2, "Ravi Patil": 2, "Geetha Partner": 1}


def test_totals_keep_no_email_phone_or_link():
    text = json.dumps(run("get_support_totals"))
    for raw in ("9876543210", "example.com", "storage", "avatar"):
        assert raw not in text


def test_totals_for_a_period_filters_and_comparison():
    out, seen = recorded("get_support_totals", {"date_from": "2026-11-01", "date_to": "2026-11-30", "compare_from": "2026-10-01", "compare_to": "2026-10-31"})
    d = out["data"]
    assert d["tickets"]["count"] == 7 and d["compare"]["raised"] == {"now": 7, "before": 2, "change_pct": 250.0}
    assert d["compare"]["earlier_period"] == {"date_from": "2026-10-01", "date_to": "2026-10-31"}
    assert out["note"]["scan"]["complete"] is True
    high = run("get_support_totals", {"priority": "high"})["data"]
    assert high["tickets"]["count"] == 4 and high["by_priority"] == {"High": 4}


def test_totals_change_is_empty_not_zero_when_the_earlier_period_had_nothing():
    d = run("get_support_totals", {"date_from": "2026-11-01", "compare_from": "2025-01-01", "compare_to": "2025-01-31"})["data"]["compare"]
    assert d["raised"] == {"now": 8, "before": 0, "change_pct": None}


def test_totals_need_both_comparison_dates_and_a_real_name():
    assert run("get_support_totals", {"compare_from": "2026-10-01"})["ok"] is False
    assert run("get_support_totals", {"category": "no such"})["ok"] is False


def test_totals_with_no_tickets_do_not_divide_by_zero():
    empty = lambda r: httpx.Response(200, json={"data": LOOK if r.url.path.endswith("lookups") else [], "total": 0})
    LOOK = F.LOOKUPS
    d = run("get_support_totals", handler=empty)["data"]
    assert d["tickets"]["count"] == 0 and d["tickets"]["resolved_or_closed_pct"] is None and d["resolution"]["avg_days_to_resolve"] is None
    assert d["open"]["oldest"] is None
