"""Insight cards: each detector with a realistic tool result, the quiet cases, the cap and the ordering."""
from app.insights import MAX_CARDS, build_insights


def item(tool, data, note=None, ok=True):
    return {"tool": tool, "ok": ok, "data": data, "note": note or {}}


def titles(results):
    return [c["title"] for c in build_insights(results)]


def test_compare_period_drop_in_sales():
    data = {"sales": {"orders": 70, "net_amount": 700000},
            "compare": {"earlier_period": {"date_from": "2026-10-01", "date_to": "2026-10-31"},
                        "net_amount": {"now": 700000, "before": 1000000, "change_pct": -30.0},
                        "orders": {"now": 70, "before": 72, "change_pct": -2.8}}}
    (card,) = build_insights([item("get_order_totals", data)])
    assert card["type"] == "insight" and card["severity"] == "warning" and card["tool"] == "get_order_totals"
    assert card["title"] == "Sales down 30% against the earlier period"
    assert card["figures"] == {"now": 700000.0, "before": 1000000.0, "change_pct": -30.0}


def test_compare_ignores_a_small_base_and_a_rise_in_sales():
    small = {"compare": {"net_amount": {"now": 100, "before": 500, "change_pct": -80.0},
                         "orders": {"now": 1, "before": 3, "change_pct": -66.7}}}
    assert build_insights([item("get_order_totals", small)]) == []
    rise = {"compare": {"net_amount": {"now": 2000000, "before": 1000000, "change_pct": 100.0}}}
    assert build_insights([item("get_order_totals", rise)]) == []


def test_compare_rise_in_a_bad_figure_and_a_missing_change():
    bad = {"compare": {"past_due_amount": {"now": 90000, "before": 50000, "change_pct": 80.0},
                       "outstanding": {"now": 5, "before": 0, "change_pct": None}}}
    (card,) = build_insights([item("get_invoice_totals", bad)])
    assert card["severity"] == "alert" and "up 80%" in card["title"]


def test_month_over_month_needs_two_months_with_a_real_base():
    months = [{"month": "2026-10", "orders": 40, "net_amount": 400000.0}, {"month": "2026-11", "orders": 20, "net_amount": 150000.0}]
    (card,) = build_insights([item("get_order_totals", {"by_month": months})])
    assert card["severity"] == "alert" and card["figures"]["change_pct"] == -62.5
    assert card["figures"]["month"] == "2026-11" and card["figures"]["previous_month"] == "2026-10"
    assert build_insights([item("get_order_totals", {"by_month": months[1:]})]) == []
    tiny = [{"month": "2026-10", "net_amount": 900.0}, {"month": "2026-11", "net_amount": 100.0}]
    assert build_insights([item("get_order_totals", {"by_month": tiny})]) == []


def test_overdue_orders_share():
    data = {"open_orders": 40, "overdue_orders": 12}
    (card,) = build_insights([item("get_order_totals", data)])
    assert card["title"] == "30% of open orders are overdue" and card["severity"] == "warning"
    assert build_insights([item("get_order_totals", {"open_orders": 5, "overdue_orders": 5})]) == []
    assert build_insights([item("get_order_totals", {"open_orders": 100, "overdue_orders": 5})]) == []


def test_one_buyer_accounts_for_most_of_the_sales():
    data = {"sales": {"net_amount": 1000000.0}, "by_dealer": {"dealers": 8, "top_by_value": [
        {"dealer": "A", "net_amount": 620000.0}, {"dealer": "B", "net_amount": 100000.0}]}}
    (card,) = build_insights([item("get_order_totals", data)])
    assert card["title"] == "One buyer accounts for 62% of the sales value" and card["severity"] == "warning"
    assert "A" not in str(card)  # no names
    few = {"sales": {"net_amount": 1000000.0}, "by_dealer": {"dealers": 2, "top_by_value": [{"net_amount": 900000.0}]}}
    assert build_insights([item("get_order_totals", few)]) == []


def test_concentration_of_what_is_outstanding():
    data = {"unpaid": {"count": 9, "outstanding": 500000.0},
            "by_dealer": {"dealers": 5, "top_by_outstanding": [{"dealer": "A", "outstanding": 400000.0}]}}
    (card,) = build_insights([item("get_invoice_totals", data)])
    assert card["severity"] == "alert" and "80%" in card["title"] and "outstanding" in card["title"]


def test_past_due_share_of_unpaid():
    data = {"unpaid": {"count": 12, "outstanding": 200000.0}, "past_due": {"count": 5, "amount": 70000.0}}
    (card,) = build_insights([item("get_invoice_totals", data)])
    assert card["title"] == "35% of the unpaid amount is past due" and card["figures"]["past_due_invoices"] == 5
    few = {"unpaid": {"count": 2, "outstanding": 200000.0}, "past_due": {"count": 2, "amount": 200000.0}}
    assert build_insights([item("get_invoice_totals", few)]) == []


def test_cancel_rate_needs_enough_orders():
    data = {"sales": {"orders": 80, "cancelled_orders": 20, "cancel_rate_pct": 20.0}}
    (card,) = build_insights([item("get_order_totals", data)])
    assert card["title"] == "20% of orders were cancelled" and card["figures"]["orders_total"] == 100
    small = {"sales": {"orders": 4, "cancelled_orders": 2, "cancel_rate_pct": 33.3}}
    assert build_insights([item("get_order_totals", small)]) == []


def test_stock_below_reorder_level():
    rows = [{"product_name": "Urea", "alert_type": "Out of Stock", "reorder_level": 50, "available_qty": 0},
            {"product_name": "DAP", "alert_type": "Low Stock", "reorder_level": 40, "available_qty": 12},
            {"product_name": "MOP", "alert_type": "Low Stock", "reorder_level": 30, "available_qty": 9}]
    (card,) = build_insights([item("get_critical_stock_alerts", rows, {"rows_shown": 3, "rows_total": 3})])
    assert card["severity"] == "alert" and card["figures"] == {"alerts": 3, "out_of_stock": 1}
    assert build_insights([item("get_critical_stock_alerts", rows[:2], {"rows_total": 2})]) == []


def test_stuck_orders_and_waiting_returns():
    rows = [{"order_number": f"SO-{i}", "days_in_current_status": d} for i, d in enumerate((21, 12, 9, 2))]
    (card,) = build_insights([item("list_stuck_orders", rows, {"rows_total": 4})])
    assert card["figures"] == {"orders": 4.0, "longest_days": 21.0, "min_days": 7}
    assert build_insights([item("list_stuck_orders", rows[:2], {"rows_total": 2})]) == []
    ret = {"waiting_for_decision": {"count": 6, "value": 42000, "oldest_days": 15}}
    (rc,) = build_insights([item("get_return_totals", ret)])
    assert rc["figures"] == {"returns": 6.0, "oldest_days": 15.0, "value": 42000.0}


def test_at_most_three_cards_strongest_first_and_no_duplicates():
    totals = {"sales": {"orders": 60, "net_amount": 1000000.0, "cancelled_orders": 40, "cancel_rate_pct": 40.0},
              "open_orders": 40, "overdue_orders": 30,
              "compare": {"net_amount": {"now": 300000, "before": 1000000, "change_pct": -70.0}},
              "by_dealer": {"dealers": 5, "top_by_value": [{"net_amount": 800000.0}]}}
    cards = build_insights([item("get_order_totals", totals), item("get_order_totals", totals)])
    assert len(cards) == MAX_CARDS
    assert [c["severity"] for c in cards] == sorted([c["severity"] for c in cards], key=["alert", "warning", "info"].index)
    assert cards[0]["severity"] == "alert" and len({c["title"] for c in cards}) == 3
    assert all(set(c) == {"type", "severity", "title", "detail", "figures", "tool"} for c in cards)


def test_failed_empty_or_odd_results_give_nothing():
    assert build_insights([]) == [] and build_insights(None) == []
    assert build_insights([item("get_order_totals", {"open_orders": 40, "overdue_orders": 30}, ok=False)]) == []
    assert build_insights([item("t", "text"), item("t", None), {"bad": 1}, "x"]) == []
    assert build_insights([item("t", {"compare": {"net_amount": "oops"}, "by_month": [1, 2], "by_dealer": []})]) == []


def test_cards_carry_no_contacts():
    data = {"sales": {"net_amount": 1000000.0}, "by_dealer": {"dealers": 4, "top_by_value": [
        {"dealer": "Ravi Traders", "mobile": "9876543210", "net_amount": 900000.0}]}}
    text = str(build_insights([item("get_order_totals", data)]))
    assert "Ravi" not in text and "9876543210" not in text
