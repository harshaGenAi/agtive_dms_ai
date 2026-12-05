# Agent D: export of an answer, insight cards, proactive alerts

Tests: test_export.py 12, test_insights.py 14, test_alerts.py 24 (50 in all, all offline, all passing).

## What was built, and where

| File | What |
|---|---|
| app/files/export.py | `build_xlsx(answer, blocks)`, `build_pdf(answer, blocks, title="")`, `ExportError`, `safe_cell`, `sheet_name`, `parse_markdown` |
| app/routes/export.py | `make_router(current_context)`: POST /export |
| app/insights.py | `build_insights(results) -> list[card]` |
| app/alerts/__init__.py, rules.py, service.py, state.py | rules per portal, `evaluate_alerts`, `AlertState` repo |
| app/history/models_alerts.py | table `alert_state` (user_id, rule_id pk; snoozed_until, dismissed_at) |
| app/routes/alerts.py | `make_router(current_context)`: GET /alerts, POST /alerts/{rule_id}/snooze, POST /alerts/{rule_id}/dismiss |
| tests/app/test_export.py, test_insights.py, test_alerts.py | tests |

## Dependency

`reportlab` (installed here: 5.1.3). Add `reportlab` to requirements.txt (lead). openpyxl was already there.
The PDF uses the built-in Helvetica, so characters outside Latin-1 (for example Devanagari) may not draw. Embedding a
Unicode TTF is the follow-up if that matters.

## Routes (for the frontend)

All need `Authorization: Bearer <token>` like the other routes.

### POST /export
Request: `{"session_id": str(1..128), "message_index": int>=0, "format": "xlsx"|"pdf"}`.
`message_index` is the position in `messages` of GET /conversations/{session_id} (user and assistant messages both
count, so the first answer is index 1). It must be an assistant message.
Response 200: the file (binary). `Content-Type` is the xlsx or pdf type, `Content-Disposition: attachment;
filename="answer-YYYY-MM-DD.xlsx"` (name generated, never from user text), `Cache-Control: no-store`.
Errors: 404 (conversation missing or not the caller's, or index out of range), 400 (message is a user message),
422 (bad body, or nothing to export), 503 (no DATABASE_URL). Error body is `{"detail": "..."}`.
Caps: 5000 rows per sheet, 50 columns, PDF at most 30 pages (rows per table are halved until it fits).
Spreadsheet formula injection: any string cell starting with = + - @ tab or CR gets an apostrophe prefix. Numbers stay numbers.

### GET /alerts
Response: `{"items": [alert, ...], "checked": int, "failed": int}`.
alert: `{"rule_id": "partner.stuck_orders", "severity": "alert"|"warning"|"info", "title": str, "detail": str, "count": int, "figures": {name: number}}`.
Sorted alert, then warning, then info, then by count. At most 20. Snoozed and dismissed rules are left out. Works without a
database (nothing is hidden then). `failed` is how many rules errored (skipped); `checked` how many ran.
Heavier than a normal call: each rule is one tool run with the user's token (some read many pages), so the frontend
should call it on app open / pull-to-refresh, not on a timer. The tool-result cache absorbs repeats within its TTL.

### POST /alerts/{rule_id}/snooze
Request `{"days": 1..30}`. Response `{"rule_id": str, "hidden_until": ISO datetime}`.
### POST /alerts/{rule_id}/dismiss
No body. Hides the rule for 7 days (`DISMISS_DAYS`). Response `{"rule_id", "hidden_until"}`.
Both: 404 for an unknown rule or a rule that does not apply to the caller's portal/role; 422 on a bad `days` or id; 503
without a database. Per user (owner scoped by the token's user id).

## Alert rules per portal (tool names as registered)

Each rule runs only if its tool is offered to the user by `tools_for` (portal, menu module and role locks).

- PARTNER: partner.stuck_orders (list_stuck_orders, min_days 5), partner.low_stock (get_critical_stock_alerts),
  partner.expiring_stock (get_stock_aging, within 30 days), partner.overdue_invoices (get_invoice_totals),
  partner.payouts_waiting (get_payout_request_summary), partner.returns_waiting (get_return_totals),
  partner.onboarding_waiting (list_dealer_onboarding_requests, tab under_review),
  partner.orders_awaiting_approval (get_order_summary).
- DEALER: dealer.stuck_orders (list_my_stuck_orders), dealer.low_stock (get_my_critical_stock_alerts),
  dealer.expiring_stock (get_my_stock_aging), dealer.invoices_i_owe_overdue and dealer.invoices_owed_to_me_overdue
  (get_my_invoice_totals, received / issued sides), dealer.sub_dealer_requests (list_my_sub_dealer_requests, pending over 3 days).
- SUB_DEALER: sub_dealer.stuck_orders (list_sub_dealer_stuck_orders), sub_dealer.low_stock
  (get_sub_dealer_critical_stock_alerts), sub_dealer.expiring_stock (get_sub_dealer_stock_aging),
  sub_dealer.invoices_i_owe_overdue / invoices_owed_to_me_overdue (get_sub_dealer_invoice_totals),
  sub_dealer.retailer_onboarding_overdue (list_sub_dealer_retailer_onboarding_requests, overdue_only).
- RETAILER: retailer.low_stock (get_retailer_stock_summary), retailer.orders_awaiting_approval and
  retailer.pickup_waiting (list_retailer_customer_orders), retailer.overdue_invoices (get_retailer_invoice_totals).
- FARMER: farmer.ready_for_pickup (get_my_farmer_order_summary), farmer.overdue_invoices (get_my_farmer_invoice_totals).
- FPO: fpo.overdue_orders (list_my_fpo_orders, overdue_only), fpo.indents_to_receive (get_my_fpo_indent_fulfilment),
  fpo.overdue_invoices (get_my_fpo_invoice_totals).
- INFLUENCER: influencer.payouts (list_influencer_payout_requests), influencer.unread_notifications
  (get_influencer_unread_notification_count, from 5 unread).
- SUPER ADMIN (org type PLATFORM): super_admin.pending_payouts (admin_get_influencer_summary), super_admin.kyc_pending
  (admin_get_end_user_totals for Farmer, from 10 users; this one scans all farmers, so it is the heaviest rule).

Thresholds are constants at the top of app/alerts/rules.py. Alerts carry only counts, amounts and days, never names or
contacts (a defensive filter also drops contact-like keys from `figures`). A test checks every rule's tool exists, belongs
to the rule's portal, and that the arguments validate against the tool's schema.

## Insight detectors (app/insights.py)

`build_insights(results)` where each item is `{"tool","ok","data","note"}` from a tool message. Returns at most 3 cards
`{"type":"insight","severity","title","detail","figures","tool"}`, strongest first (severity, then size), no duplicate titles.
Detectors: period_change (data.compare from the totals tools: sales, orders, invoiced, cash, outstanding, past due,
cancelled), month_over_month (last two entries of by_month), overdue_orders (overdue_orders / open_orders), concentration
(top buyer of sales value, or of what is outstanding), past_due_share (past_due.amount / unpaid.outstanding), cancel_rate,
low_stock (critical stock alerts), stuck_orders (list_stuck_orders), returns_waiting. Minimum bases and percentages are
constants at the top of the file. Figures are copied or divided from the output; no names or contacts in a card.

## Wiring the lead must add to app/main.py

```python
from app.routes import alerts as alerts_routes, export as export_routes
...
app.include_router(export_routes.make_router(current_context))
app.include_router(alerts_routes.make_router(current_context))
```
No lifespan state is needed: the routes read `app.state.http`, `app.state.cache` and `app.state.history` (already set).
Optional: `app.state.alert_gate = asyncio.Semaphore(n)` (any async context manager) to share a concurrency limit with
the chat; if unset, alerts use their own bound of 4 rules at once. The `alert_state` table is created by
`create_history` because models_extra imports models_alerts (nothing to add). Rate limits for /export and /alerts are the lead's concern.

Insights, in the engine where tool messages are turned into sources (agent C's code), roughly:
```python
from app.insights import build_insights
results = []
for call, msg in tool_messages:           # the ToolMessages of this turn
    try:
        body = json.loads(msg.content)
    except ValueError:
        continue
    results.append({"tool": call["name"], "ok": bool(body.get("ok")), "data": body.get("data"), "note": body.get("note")})
result["insights"] = build_insights(results)
```
`build_insights` never raises on odd shapes and ignores failed results. If insights should persist with the answer, store
them next to `blocks` (not done here; no table change was in scope).

## README paragraph

> **Export, alerts and insight cards.** `POST /export` turns a stored answer (text, tables and charts) into an XLSX or a
> PDF for the owner of the chat (needs `DATABASE_URL`); cells that start with `=`, `+`, `-` or `@` are neutralised, sheets
> are capped at 5000 rows and PDFs at 30 pages. `GET /alerts` works out rules such as stuck orders, low or expiring stock,
> overdue invoices and waiting payouts, per portal, from the existing read tools with the caller's own token and tool
> locks; `POST /alerts/{rule_id}/snooze` and `/dismiss` hide a rule for that user (kept in the `alert_state` table, 503
> without a database). Alerts are pulled when the app asks: scheduled reports and WhatsApp or e-mail delivery need a
> long-lived background credential the backend does not give us, so they are out of scope. Answers can also carry up to
> three deterministic insight cards (`result["insights"]`, from `app/insights.py`) with figures copied from the tool output.

## Open points

- Alert detail strings are English only.
- A dismissal lasts 7 days (a permanent dismissal would hide a condition that comes back). Change `DISMISS_DAYS` if product wants otherwise.
- Rules that list rows (`limit` 100) give the longest wait only when every row was shown; otherwise the count is still exact (the tool's total).
- month_over_month compares the last two months of a split; if the latest month is still running, a drop can be partial. The detector only fires on a 20 percent or bigger fall against a base of 10,000 or more, but the lead may prefer to skip it when the last month is the current one.
- /export reads blocks from stored messages, so it works only for answers recorded after agent C's blocks are stored.
- PDF Latin-only font (see Dependency).
