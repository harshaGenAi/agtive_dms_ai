# Partner orders: backend fixes needed (2026-11-30)

A running list of backend problems found while building the partner order tools. At the end of the module this tells us which backend fixes are actually needed, and which problems the AI layer already works around.

Source of each entry: the backend code in `dms_backend-UAT/services/order_service/`, read while working on the tools. Most are not yet checked against a running system. The **Status** column says which.

- **Open**: a real problem, no fix yet.
- **To verify**: suspected from the code, needs a check with real data.
- **Fixed**: fixed in the backend (note the commit).

**Impact** is for the AI layer: **High** gives wrong or missing answers or exposes something it should not, **Medium** forces a workaround or limits what we can answer, **Low** is a cleanup.

How to add an entry: give it the next number, name the endpoint and the tool it was found in (section numbers refer to `partner-orders-task-2026-11-30.md`), give the file and line, say what goes wrong, and propose the fix.

## Fixes the AI layer now works around (do these later)

The AI layer answers these questions without the backend changing, at a cost. When a backend fix below is made, the matching workaround can be removed, and the tool gets simpler and faster. The workarounds read many pages, so the cost is time and load on the backend.

| Backend fix | Workaround in the AI layer | Questions | Cost of the workaround |
|---|---|---|---|
| B4 delivery-date filter on order history | `list_order_history` with `delivered_from` and `delivered_to` reads every completed order | C8 | up to 20 requests |
| B5 and B6 summary counts and value without cancelled orders | `get_order_summary` makes 3 extra reads (APPROVED, Ready for Pickup, every CANCELLED order) | A2, A6, D3 | 3 extra requests per call |
| B7 and B30 filters and totals | `get_order_totals` reads every page and works the figures out | D2 to D8, E2 to E5, F1, F4, F6 | up to 20 requests |
| B29 product and payment-terms filters | `list_orders` reads every page and filters | B7, B11 | up to 20 requests |
| B31 status changed at | `list_stuck_orders` reads the history of up to 40 orders | C7, C11 | up to 40 requests |
| B24 and B25 analytics change and cancelled orders | `get_order_totals` is used instead of analytics for money and product figures | D2, D8, E2 to E5 | as above |

## Backend fixes still needed, nothing in the AI layer can replace them

| Backend fix | Question left unanswered or partial | Why the AI layer cannot fix it |
|---|---|---|
| B3 cancellations are not audit-logged | I4: how many orders were cancelled this week (the audit log shows none) | the cancel is not in the audit log at all |
| B10 history notes hold a user id | I1: who cancelled an order | the history stores only a user id |
| B23 `order_conversion_rate` is not indent conversion | G1, G2: how many indents became orders | a real count needs the indent tools and a link from each order |
| B22 and B21 contact and customer privacy | none, but the tools hide what they can | the routes return more than they should |

## Summary

| # | Endpoint | Problem | Impact | Status |
|---|---|---|---|---|
| B1 | `GET /orders/get-order/{id}` | `dealer_info` returns the dealer's delivery PIN (`dealer_otp`) and credit limits to any caller | High | Open |
| B2 | `GET /orders/list-orders` | An invalid `dealer_id` is silently ignored, so every order comes back | High | Open |
| B3 | `GET /orders/audit-logs` | Cancellations and order placement are never written to the order audit log | High | Open |
| B4 | `GET /orders/order-history` | `date_from` and `date_to` filter the placed date, not the delivery date | High | Open |
| B5 | `GET /orders/order-summary` | No counts for Approved, Ready for Pickup or CANCELLED, so the counts do not add up to `total` | Medium | Open |
| B6 | `GET /orders/order-summary` | `total_value` includes cancelled orders | Medium | Open |
| B7 | `GET /orders/order-summary` | No date, dealer or status filter, so period totals are impossible | Medium | Open |
| B8 | `GET /orders/audit-logs` | No filter by order | Medium | Open |
| B9 | `GET /orders/tracking/{id}` | The fixed timeline has no Approved or Ready for Pickup step | Medium | Open |
| B10 | `GET /orders/tracking/{id}` | History notes store a user id, not a name | Medium | Open |
| B11 | `GET /orders/get-order/{id}` | The cancel reason and cancel time are stored but not returned | Medium | Open |
| B12 | `GET /orders/order-summary` and `/list-orders` | The summary and the list disagree: 33 against 29 orders on the live partner account | High | **Confirmed on live data** |
| B13 | `GET /orders/list-orders` | `dealer_name` and `dealer_code` hold other things (farmer name, walk-in mobile number) | Medium | Open |
| B14 | `GET /orders/audit-logs` | A reorder is logged as action CREATE, with an internal id in the text | Low | Open |
| B15 | `GET /orders/list-orders` | An unknown `sort_by` silently falls back to `created_at` | Low | Open |
| B16 | `GET /orders/order-summary` | A debug `print` writes the org id to the console on every call | Low | Open |
| B17 | `GET /orders/tracking/{id}` | `is_terminal` is true for Delivered, but the order still goes on to Order Closed | Low | To verify |
| B18 | order list and detail | Delivery and dispatch times are untyped JSON with mixed keys | Low | Open |
| B19 | `GET /orders/list-orders` | The list has no buyer contact for dealers and sub-dealers | Low | Open |
| B20 | order summary and list | Status naming differs between them (`dispatch` and `Dispatched`) | Low | Open |
| B21 | `GET /orders/manual-order-customers` | Returns every active farmer, FPO and influencer on the platform, with contact and address, to any partner | High | Open |
| B22 | `GET /orders/manual-order-customers/lookup` | Reveals whether any mobile or email is an account, and the holder's name, even for accounts the caller cannot order for | Medium | Open |
| B23 | `GET /orders/analytics` | `order_conversion_rate` is completed over total, not indent conversion, and `indent_vs_order_conversion` is not a conversion | Medium | Open |
| B24 | `GET /orders/analytics` | A change of 0.0 means both "no change" and "no orders before" | Medium | Open |
| B25 | `GET /orders/analytics` | Trend, top products and order values include cancelled orders | Medium | Open |
| B26 | `GET /orders/analytics` | The response does not say which dates it covers or compares with | Low | Open |
| B27 | `GET /orders/analytics` | Weekly buckets are labelled W1, W2... and the first and last week may be partial | Low | Open |
| B28 | `GET /orders/manual-order-customers` | No paging: each source is capped at `limit`, merged and cut | Low | Open |
| B29 | `GET /orders/list-orders` | No filter by product or payment terms | Medium | Open |
| B30 | order routes | No totals or grouping (sum of value, discount, tax; by month, dealer, product) over a period | Medium | Open |
| B31 | `GET /orders/list-orders` | The rows carry no `status_changed_at`, so "days in status" needs one history call per order | Medium | Open |
| B32 | `GET /orders/audit-logs` | The deployed backend returns `performed_by` as an object (`name`, `email`, `avatar_url`), not the name the repo code returns | Medium | Open |

## Details

### B1. The dealer's delivery PIN is returned by `get-order` (High, security)

- **Where:** `router.py:900` adds `dealer_info` to the response, built by `repository.py:343-405` (`get_dealer_info`), which includes `dealer_otp` (line 402) and `credit_limits_data`. The same shape is built at `repository.py:615`.
- **Problem:** `dealer_otp` is the PIN used to confirm a delivery. Any role that can open the order gets it in the API response, along with the dealer's mobile, email, GST number and credit limits.
- **Impact:** the PIN could be used to confirm a delivery on the dealer's behalf. The AI layer removes the field before the model sees it (the trimmer drops any key containing `otp`), but the API itself still sends it to the browser.
- **Suggested fix:** do not include `dealer_otp` in order responses. Return it only to the dealer who owns it. Return `credit_limits_data` only where the screen needs it.
- **AI layer today:** the field is removed by the trimmer and by the field list of `get_order` and `get_order_tracking`.
- **Found in:** 7.3, 7.5.

### B2. An invalid `dealer_id` returns every order (High)

- **Where:** `repository.py:1103-1110`. The dealer filter is wrapped in `try / except Exception: pass`.
- **Problem:** `dealer_id` must be a UUID. If it is not (a dealer code like `DC000029`, a typo, a name), the cast fails, the error is swallowed and the filter is dropped. The query returns all of the partner's orders.
- **Impact:** "orders for dealer X" answers with every order, and the model presents them as dealer X's. The same pattern is at `repository.py:1797` and `1838` (to check).
- **Suggested fix:** return 400 "invalid dealer id" for a value that is not a UUID. Better, also accept a dealer code.
- **AI layer today:** nothing. The tool passes the value through.
- **Found in:** 7.1.

### B3. Cancellations and order placement are never audit-logged (High)

- **Where:** `router.py:315-320` lists CREATE and CANCEL as order audit actions, and `router.py:325` offers them as filters. But audit entries are written only for approve (997), dispatch (1077), in transit (1102), ready for pickup (1155), collect (1180), deliver (1206), close (1460) and reorder (971). The cancel route (`router.py:1007`) and `customer-order` (`router.py:625`) write nothing. Invoice creation is logged by the invoice service.
- **Problem:** the order audit trail has no record of who cancelled an order or who placed it.
- **Impact:** "who cancelled order X" and "who created order X" cannot be answered from the audit log. The only trace of a cancel is the status history note (B10).
- **Suggested fix:** write CANCEL and CREATE entries, with the order number in the description. Backfill is not possible, so older cancels stay missing.
- **AI layer today:** the tool description says the log does not record cancellations and points to `get_order_tracking`.
- **Found in:** 7.4.

### B4. Order history filters the placed date, not the delivery date (High)

- **Where:** `router.py:746-751` calls the shared list with `status="completed"`, and `repository.py:1156-1159` applies `date_from` and `date_to` to `created_at`.
- **Problem:** "what was delivered last month" returns orders placed last month. An order placed in October and delivered in November is missed.
- **Impact:** wrong answers to the most natural history question.
- **Suggested fix:** for `order-history`, filter on the delivery date (`closed_at`, or a typed `delivered_at` column, see B18). Or add `delivered_from` and `delivered_to`.
- **AI layer today:** the tool description warns about it, and each row has `delivered_on`. That only helps for the page the model has.
- **Found in:** 7.6.

### B5. The summary has no counts for three statuses (Medium)

- **Where:** `repository.py:1587-1598`. Counts exist for Sales Order Created, Invoice, Dispatched, In Transit, Delivered, Order Closed and Collected. APPROVED, Ready for Pickup and CANCELLED are inside `total` but have no count.
- **Impact:** the counts do not add up to `total`. "How many are cancelled" needs a second call.
- **Suggested fix:** add `approved`, `ready_for_pickup` and `cancelled` counts.
- **AI layer today:** `approved_ready_or_cancelled` (the remainder), and the tool description sends the model to `list_orders` with `status` and `limit` 1 to split it.
- **Found in:** 7.2.

### B6. `total_value` includes cancelled orders (Medium)

- **Where:** `repository.py:1578-1585`. The sum covers every non-deleted order in the scope.
- **Impact:** the total order value and the average order value are overstated by the cancelled orders.
- **Suggested fix:** exclude CANCELLED from `total_value`, or return a separate `cancelled_value`.
- **AI layer today:** `avg_order_value` carries the same flaw, and the note `total_value_basis` says so.
- **Found in:** 7.2.

### B7. The summary cannot be filtered (Medium)

- **Where:** `router.py:273-285`. The route has no query parameters.
- **Impact:** "orders this month", "orders for dealer X" and "sales by month" cannot come from the summary. `list_orders` returns only a page, so a total over a period cannot be added up safely, and `get_order_analytics` is the only other source.
- **Suggested fix:** accept `date_from`, `date_to` and `dealer_id`, and return the counts and value for that scope.
- **AI layer today:** none. The tool description sends the model to `list_orders` and its `rows_total`.
- **Found in:** 7.2.

### B8. The order audit log cannot be filtered by order (Medium)

- **Where:** `router.py:323-364`. The scope is every order in the partner's network (`list_order_ids`), with filters only for action and dates.
- **Impact:** "who approved order X" means paging through the log and matching on the order number.
- **Suggested fix:** add an `entity_id` or `order_number` filter.
- **AI layer today:** `order_number` is parsed out of the description, and the model must page by date.
- **Found in:** 7.4.

### B9. The tracking timeline has no Approved or Ready for Pickup step (Medium)

- **Where:** `service.py:1274-1301`. The seller timeline (line 1283) is Sales Order Created, Invoice, Dispatched, In Transit, Delivered, CANCELLED, Order Closed. An order in a status that is not in the list falls back to the last index.
- **Problem:** for an APPROVED or Ready for Pickup order `current_step` is empty and six of the seven steps show as done.
- **Impact:** the `steps` and `current_step` output is wrong for those orders.
- **Suggested fix:** add the missing statuses to the timeline, and show only the steps that apply (pickup or delivery path).
- **AI layer today:** `steps` and `current_step` are dropped. The tool uses the status history instead.
- **Found in:** 7.5.

### B10. History notes hold a user id, not a name (Medium)

- **Where:** `repository.py:147-159` (`_append_status_history`) writes the note. `router.py` passes `str(current_user.user_id)` as the approver and canceller (for example `cancelled_by` at `router.py:1032`), and `repository.py:2292-2312` (`cancel_order`) puts it in the note ("Cancelled by <id>").
- **Impact:** nobody can tell who cancelled or approved an order from the tracking data.
- **Suggested fix:** store the person's name (and role) in the history entry, as well as the id.
- **AI layer today:** user ids are replaced with "a user" in the notes.
- **Found in:** 7.5.

### B11. The cancel reason and time are not returned by `get-order` (Medium)

- **Where:** `repository.py:2303` stores `order.cancellation_reason`, but the output builder `_fmt` (`router.py:155-260`) does not include it. Neither does it return the status history.
- **Impact:** the order detail cannot say why an order was cancelled.
- **Suggested fix:** return `cancellation_reason` and `cancelled_at` in the order response.
- **AI layer today:** `cancel_reason` is read out of the history note in `get_order_tracking`.
- **Found in:** 7.3, 7.5.

### B12. The order summary and the order list disagree (High, confirmed on live data)

- **Confirmed 2026-11-30**, on the live partner account (Portal Users / Partner), by the live test harness:

  | Source | Total | Sales Order Created | Invoice | In Transit | Delivered | Order Closed |
  |---|---|---|---|---|---|---|
  | `GET /orders/order-summary` | **33** | 2 | 16 | 3 | 8 | 4 |
  | `GET /orders/list-orders` | **29** | 0 | 15 | 2 | 8 | 4 |

  The summary counts 4 orders the list does not return (2 at Sales Order Created, 1 at Invoice, 1 at In Transit). `GET /orders/analytics` reports 24 orders for the last 30 days.
- **Impact:** the chat said "You have 33 orders" (from the summary) while the orders it can list number 29. Any question answered from the summary and any answered from the list can contradict each other for this partner. The live check recorded this as a warning, not as a model mistake.
- **Likely cause (not yet confirmed):** the summary is read from the partner's own isolated database (`service.py:322-328`, `partner_session`) while the list always reads the main database (`service.py:286`). A third possibility is a scope difference between `_scope_conditions` (summary) and the list's own filter.
- **Suggested fix:** read both from the same source with the same scope, then re-run the live check.
- **AI layer today:** nothing. `get_order_summary` reports the backend's number, and its `split_check` field shows when the three extra counts do not add up.
- **Found in:** 7.2, and the first live run.

### B12 (original note). Summary and list may read different databases (suspected before the live run)


- **Where:** `service.py:322-328` reads the summary from the partner's own database when the partner has an isolated one (`partner_session`). `service.py:286` (`list_orders`) always reads the main repository.
- **Impact:** for such a partner the summary count and the list total could disagree.
- **To verify:** compare `order-summary` `total` with `list-orders` `total` for a partner that has an isolated database.
- **Suggested fix:** use the same source for both.
- **Found in:** 7.2.

### B13. Buyer fields hold other things (Medium)

- **Where:** `router.py:109-119`. `dealer_name` is replaced by the farmer's name or the FPO's name depending on the requester, and for a walk-in customer `dealer_code` holds the customer's mobile number.
- **Impact:** a "code" field holds a phone number, and "dealer" means different things per row. A model answering "which dealer" can name a farmer, and the number is shown in a field that is not treated as contact data (so it is not masked).
- **Suggested fix:** return `buyer_name`, `buyer_code`, `buyer_type` and `buyer_mobile` as separate fields.
- **AI layer today:** none.
- **Found in:** 7.1.

### B14. A reorder is logged as CREATE with an internal id (Low)

- **Where:** `router.py:971-976`. `log_create` is used and the description is "Re-ordered items from order <order id>".
- **Impact:** it looks like an order placement, and the text has no order number. A reorder only fills the cart.
- **Suggested fix:** log it as REORDER with the order number.
- **Found in:** 7.4.

### B15. An unknown `sort_by` falls back silently (Low)

- **Where:** `repository.py:1164`. `getattr(OrderMaster, sort_by, OrderMaster.created_at)`.
- **Impact:** a misspelt column sorts by date and the caller is never told.
- **Suggested fix:** reject unknown sort columns with 400.
- **Found in:** 7.1.

### B16. A debug `print` on the summary route (Low)

- **Where:** `router.py:278`. `print(f"org_type: {org_type}, org_id: {org_id}")`.
- **Suggested fix:** remove it, or use the project logger as `CLAUDE.md` requires.
- **Found in:** 7.2.

### B17. `is_terminal` is true for Delivered (Low, to verify)

- **Where:** `service.py:76`. `TRACKING_TERMINAL_STATUSES` includes Delivered, but a delivered order is later closed (Order Closed).
- **Impact:** a screen that stops polling at `is_terminal` stops before the order is closed. May be intended.
- **Found in:** 7.5.

### B18. Delivery and dispatch details are untyped JSON (Low)

- **Where:** `dispatch_details` and `delivery_details` are JSON columns with different keys depending on who wrote them: `delivered_datetime` (typed in by a user) and `delivered_at` (set by the system), `dispatch_datetime` and `dispatched_at`, and walk-in details in the same block.
- **Impact:** there is no reliable top-level delivered or dispatched date to filter or sort on (B4).
- **Suggested fix:** typed `dispatched_at` and `delivered_at` columns, set by the system.
- **AI layer today:** reads `delivered_at`, falling back to `delivered_datetime`.
- **Found in:** 7.3, 7.6.

### B19. The list has no buyer contact for dealers and sub-dealers (Low)

- **Where:** `router.py:155-260`. The row has the dealer's name and code but no mobile. The mobile is only in `dealer_info` on the detail route.
- **Impact:** "mobile numbers of all the buyers" cannot be answered from the list.
- **Suggested fix:** return a contact mobile in the list row, or add a buyer-contacts route. Whether partners may see full numbers in the chat is an open question (the trimmer masks only keys named exactly `mobile`, `phone`, `email` or `contact_number`).
- **Found in:** 7.1.

### B20. Status names differ between the summary and the list (Low)

- **Where:** the summary uses keys like `dispatch` and `sales_order`, while the list filter wants `Dispatched` and `Sales Order Created`. `CANCELLED` and `APPROVED` are upper-case and the rest are title case.
- **Impact:** easy to filter with the wrong word.
- **Suggested fix:** one list of status names, used everywhere.
- **AI layer today:** the summary note `status_names` maps each key to the real status.
- **Found in:** 7.2.

### B21. The customer picker returns every farmer, FPO and influencer on the platform (High, privacy)

- **Where:** `service.py` `list_manual_order_customers` (about line 405) calls `list_end_user_customers` for all active farmers, FPOs and influencers, with no link to the partner. The route description says "platform-wide" (`router.py:581`).
- **Problem:** any partner, searching with no text, gets the first `limit` end users on the platform with name, mobile, email and address.
- **Impact:** a partner can browse other partners' customers. Through the chat it is easier to do in bulk.
- **Suggested fix:** limit end users to those who have ordered from this partner, or make the search text required and cap the result, or add a "my customers" scope.
- **AI layer today:** `find_customers_for_order` requires a search of two or more characters, drops the email, street address and pincode, and the trimmer masks the mobile.
- **Found in:** 7.8.

### B22. The contact lookup reveals who has an account (Medium)

- **Where:** `service.py` `lookup_manual_order_customer`. A match the caller cannot order for returns `{"id": None, "name": name, "customer_type": ..., "order_via": None}`.
- **Problem:** anyone allowed to place manual orders can test any mobile number or email and learn whether it is a platform account and the account holder's name, including accounts of other organisations.
- **Suggested fix:** for a match the caller cannot order for, return only "taken", not the name.
- **AI layer today:** the name is dropped for those matches.
- **Found in:** 7.9.

### B23. `order_conversion_rate` is not a conversion rate (Medium)

- **Where:** `repository.py:2151-2155` computes it as completed over total orders. `indent_vs_order_conversion` (`repository.py:2003`) is the value of indents raised and of orders placed in the same weeks, two independent totals.
- **Impact:** both names suggest "how many indents became orders", which they do not answer. A screen or a model reading the names gets the wrong meaning.
- **Suggested fix:** rename to `order_completion_rate` and `indent_value_vs_order_value`, and add a real conversion figure (indents that have an order, from `source_indent_id`).
- **AI layer today:** the tool description and `definitions` say what they are.
- **Found in:** 7.7.

### B24. A change of 0.0 is ambiguous (Medium)

- **Where:** `repository.py:82-87` (`_pct_change`) returns 0.0 when the earlier value is 0 or missing.
- **Impact:** "orders up from nothing" shows as no change. "How did this month compare with last" can be answered wrongly when last month was empty.
- **Suggested fix:** return null when there is nothing to compare with.
- **AI layer today:** `definitions` warns that 0.0 can mean either.
- **Found in:** 7.7.

### B25. Analytics includes cancelled orders (Medium)

- **Where:** `repository.py` `_order_trend`, `_top_ordered_products` (line 2078) and `_indent_vs_order_trend` (2003) use the scope conditions without excluding CANCELLED. Only the summary splits cancelled out.
- **Impact:** top products, the weekly trend and the order value overstate demand by the cancelled orders.
- **Suggested fix:** exclude CANCELLED, or return a cancelled figure alongside.
- **AI layer today:** `definitions` says cancelled orders are included.
- **Found in:** 7.7.

### B26. The response does not say which dates it covers (Low)

- **Where:** `repository.py:2127-2133`. With no dates the window is the last 30 days ending on the server date, and the comparison period is the same length just before. None of this is returned.
- **Impact:** a caller with no dates cannot tell what period the numbers describe.
- **Suggested fix:** return `period` with the dates used and the comparison dates.
- **AI layer today:** the tool works the dates out itself, in India time. Near midnight the server date can differ by a day.
- **Found in:** 7.7.

### B27. Weekly buckets are labelled W1, W2... and may be partial (Low)

- **Where:** `repository.py` `_week_buckets` (line 91) and the trend builders. Weeks start on Monday, and the first and last week of a period may cover only part of a week.
- **Impact:** comparing the first or last week with the others is misleading, and "W1" means nothing without `week_start`.
- **AI layer today:** the label is dropped and `definitions` mentions the partial weeks.
- **Found in:** 7.7.

### B28. The customer picker has no paging (Low)

- **Where:** `service.py` `list_manual_order_customers`. Each source is capped at `limit`, the two lists are merged, sorted by name and cut to `limit`.
- **Impact:** a customer past the cap cannot be reached by paging, only by a narrower search.
- **AI layer today:** the tool note says so.
- **Found in:** 7.8.

### B29. No filter by product or payment terms (Medium)

- **Where:** `repository.py:1046-1160` (`list`). The search matches order number, indent id and buyer name or code, and there is no product or payment-terms filter.
- **Impact:** "orders containing Urea" and "orders on credit terms" cannot be answered from one request.
- **Suggested fix:** add `product` and `payment_terms` filters.
- **AI layer today:** `list_orders` reads every page and filters in the tool (up to 2,000 orders).
- **Found in:** 7.12.

### B30. No totals or grouping over a period (Medium)

- **Where:** the order routes. `order-summary` has no filters, and `analytics` includes cancelled orders and gives no discount, tax, dealer or monthly figures.
- **Impact:** "how much did I sell this month", "discount given", "which dealer orders the most" and "sales by month" all need every order.
- **Suggested fix:** one summary route with the period, dealer and status filters returning counts and sums (net, discount, tax), and a `group_by` of month, dealer or product, with cancelled orders reported apart.
- **AI layer today:** `get_order_totals` reads every page and works the figures out (up to 2,000 orders, one request per 100).
- **Found in:** 7.10.

### B31. No "status changed at" on the order list (Medium)

- **Where:** `router.py` `_fmt`. A row has `updated_at` (any change) but not when the order reached its current status, which is in `status_history` only.
- **Impact:** "stuck for more than N days" needs one tracking request per open order.
- **Suggested fix:** return `status_changed_at` on each list row, and a `min_days_in_status` filter.
- **AI layer today:** `list_stuck_orders` reads the history of up to 40 open orders.
- **Found in:** 7.11.

### B32. The deployed backend does not match the repo code (Medium)

- **Found:** 2026-11-30, by the live test harness. `router.py:358` in the repo builds `performed_by` as a name string (`names.get(row.user_id) or "-"`), but the deployed backend returns `{"name": ..., "email": ..., "avatar_url": ...}` for every audit row.
- **Impact:** what the AI layer is built from (the repo) is not what it talks to. The tool assumed a string, so its per-person counts would have been built from the whole object, putting the person's email and picture link into the tool note.
- **AI layer today:** `list_order_audit_logs` keeps only the name, from either shape (`_person` in `order_metrics.py`), so the email and the link never reach the model.
- **Suggested fix:** decide which shape is right and make the repo and the deployment agree. Check the other order routes the same way (they may differ too); the live check will show more as it runs.
- **Found in:** 7.4, and the first live runs.

## At the end of the module

- Count what is still **Open** by impact, and send the High items first. B1 (the PIN) is a security item and should not wait for the rest.
- Move anything the AI layer now works around to a lower priority, and say so here.
- For each **To verify** item, run the check and change its status.
