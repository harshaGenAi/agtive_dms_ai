# Partner orders: question list (2026-11-30)

Part of the partner orders task: see `partner-orders-task-2026-11-30.md` for the goal, the endpoint tables and the checklist. Section numbers below continue from that file.

## 6. Question list (draft for review)

> **Statuses in this file are the plan, written before the tools were built.** The questions were then run against the tools: see [partner-orders-question-check-2026-11-30.md](partner-orders-question-check-2026-11-30.md) for the result of each one.

How to read it. **Tool** = answered today by an existing tool. **Compute** = the data exists, but the answer needs a calculation, so the tool should return it as a ready-made field. **Combine** = needs more than one endpoint in one tool. **Gap** = no tool yet. Tool names are from `TOOLS.md`, and the Gap rows name the endpoints I expect to use. The questions are written as a partner would ask them.

Correction to section 1: the partner tools also include credit notes (`get_credit_note_summary`, `list_credit_notes`, `get_credit_note`, on `/credit-notes`), which that table does not list.

### A. Counts and status

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| A1 | How many orders do I have in total? | Tool | `get_order_summary` |
| A2 | How many orders are in each status (sales order, invoice, dispatch, in transit, delivered, closed, collected)? | Tool | `get_order_summary` |
| A3 | What is the total value of all my orders? | Tool | `get_order_summary` |
| A4 | How many orders are pending my approval? | Compute | The summary has no "approved" bucket, so add a pending-approval count |
| A5 | How many orders are open, meaning not yet delivered or closed? | Compute | Sum of the open statuses |
| A6 | How many orders were cancelled, and what share of all orders is that? | Compute | Cancelled count is not in the summary. Use `/audit-logs` (CANCEL) or `list_orders` |
| A7 | How many orders came in today, this week, this month? | Compute | `list_orders` with dates, count only |
| A8 | How many high-priority orders are pending? | Compute | `list_orders` with `priority=High`, count only |

### B. Finding orders

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| B1 | Show me order ORD-xxx. What is in it? | Tool | `get_order` |
| B2 | Show orders for dealer X. | Tool | `list_orders` with `dealer_id` |
| B3 | Show orders in a status (for example waiting for dispatch). | Tool | `list_orders` with `status` |
| B4 | Show orders for a territory. | Tool | `list_orders` with `territory` |
| B5 | Show orders between two dates, or the last 7 / 30 days. | Tool | `list_orders` with dates |
| B6 | Show my biggest orders, or the latest orders. | Tool | `list_orders` with sort |
| B7 | Which orders contain product P? | Gap | Needs a product filter on the order items. Check whether `/list-orders` can search by product, otherwise filter in the tool |
| B8 | Which orders are for farmers, FPOs or retailers (by requester type)? | Compute | `requester_type` is in the list fields. Add a filter |
| B9 | Which orders came from an indent, and which indent? | Tool | `get_order` (`source_indent_id`) |
| B10 | Which orders are waiting for customer pickup? | Tool | `list_orders` with status Ready for Pickup |
| B11 | Show the orders on a particular payment term. | Compute | `payment_terms` is in the list fields |

### C. Tracking and delivery

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| C1 | Where is order X right now? | Tool | `get_order_tracking` |
| C2 | What happened to order X, step by step, and when? | Tool | `get_order_tracking` (`status_history`) |
| C3 | When will order X be delivered? | Tool | `get_order` (`expected_delivery_date`) |
| C4 | Which orders are overdue, meaning past the expected delivery date and not delivered? | Compute | Compare `expected_delivery_date` with today. Return a list and a count |
| C5 | How many days late is each delayed order? | Compute | Days late per order |
| C6 | How long does an order take on average from placed to delivered? | Compute | From `status_history` or created / closed dates |
| C7 | Which orders have been stuck in one status for more than N days? | Compute | Days in the current status, from `status_history` |
| C8 | Which orders were delivered last month? | Tool | `list_order_history` |
| C9 | What is my on-time delivery rate? | Compute | Delivered on or before the expected date, divided by delivered |
| C10 | Which orders are in transit today? | Tool | `list_orders` with status In Transit |
| C11 | Which uncollected orders have been waiting for pickup the longest? | Compute | Days since Ready for Pickup |

### D. Money and amounts

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| D1 | What is the total amount of order X (gross, discount, tax, net)? | Tool | `get_order` |
| D2 | How much did I sell this month, quarter, year? | Compute | Sum of `net_amount` for a period. Today only the unfiltered total is available |
| D3 | What is my average order value? | Compute | Total value divided by count |
| D4 | How much discount did I give in total, and which orders had the most? | Compute | Sum and rank of `total_discount` |
| D5 | How much tax is on my orders for a period? | Compute | Sum of `tax_amount` |
| D6 | How much did coupon or points discounts cost me? | Compute | Sum of `coupon_discount` and `points_discount` |
| D7 | What are my sales by month (trend)? | Tool | `get_order_analytics` (`order_trend`) |
| D8 | How does this month compare with last month? | Tool | `get_order_analytics` with this month's dates: `summary` has each figure's change against the period before, and `period.compared_with` says which dates. A change of 0.0 can also mean no orders before (B24) |

### E. Products

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| E1 | Which products sell the most? | Tool | `get_order_analytics` (`top_ordered_products`) |
| E2 | How many units of product P were ordered in a period? | Compute | Sum of `ordered_qty` per product |
| E3 | Which products are ordered but never invoiced or delivered? | Combine | Order items plus invoice lines |
| E4 | What is the revenue per product or category? | Compute | Sum of item `amount` per product |
| E5 | How much of product P did dealer X order? | Compute | Items for one dealer and one product |

### F. Dealers and customers

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| F1 | Which dealers order the most (by value, by count)? | Tool | `get_order_analytics` |
| F2 | How much has dealer X ordered, and how many orders? | Compute | `get_order_analytics` with `dealer_id`, or a sum over `list_orders` |
| F3 | Which dealers have not ordered in the last N days? | Compute | Needs the dealer list plus the last order date |
| F4 | Which dealer has the most pending or delayed orders? | Compute | Group open orders by dealer |
| F5 | Show a dealer's order history. | Tool | `list_order_history` with `dealer_id` |
| F6 | Which dealer cancels the most? | Compute | Group cancelled orders by dealer |
| F7 | Look up a customer for a manual order (by mobile or name). | Tool | `find_customers_for_order` (name, code or mobile) and `find_customer_by_contact` (exact mobile or email) |

### G. Conversion and returns

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| G1 | How many indents turned into orders (conversion rate)? | Gap | `get_order_analytics` does not answer it: `order_conversion_rate` is completed over total orders, and `indent_vs_order_conversion` is weekly indent value against order value. Only a value ratio (`order_to_indent_pct`) is available. A count needs orders by `source_indent_id` against the indent tools |
| G2 | Which indents have not become orders yet? | Combine | `list_indents` plus orders by `source_indent_id` |
| G3 | How many orders had returns, and what is the return rate? | Tool | `get_order_analytics` (`purchase_returns`) |
| G4 | Which order or product has the most returns? | Combine | Returns tools plus orders |

### H. Invoices linked to orders

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| H1 | What is the invoice for order X? | Tool | `get_invoice_by_order` |
| H2 | How many invoices are overdue, paid, partially paid? | Tool | `get_invoice_summary` |
| H3 | Show overdue invoices. | Tool | `list_invoices` with `status=over_due` |
| H4 | How much is outstanding in total, and who owes me the most? | Tool | `get_invoice_analytics` |
| H5 | What is the outstanding balance on invoice X? | Tool | `get_invoice` |
| H6 | How much is outstanding for order X? | Combine | `get_invoice_by_order`, return the balance only |
| H7 | How old are my outstanding invoices (0-30, 31-60, 60+ days)? | Tool | `get_invoice_analytics` (`outstanding_aging`) |
| H8 | Which delivered orders have no invoice, or an unpaid invoice? | Combine | `list_order_history` plus invoices |
| H9 | Show the payments received on invoice X. | Gap | `GET /orders/invoices/{id}` returns the payment history. Check that the tool shows it |
| H10 | Which credit notes can be used on invoice X? | Gap | `GET /orders/invoices/{id}/available-credit-notes` |
| H11 | Credit notes: how many, which, and the detail of one. | Tool | `get_credit_note_summary`, `list_credit_notes`, `get_credit_note` |
| H12 | What changed on invoices (who did what)? | Gap | `GET /orders/invoices/audit-logs` |

### I. Audit and accountability

| # | Question | Status | Endpoint or tool |
|---|---|---|---|
| I1 | Who cancelled order X, and when? | Combine | The order audit log does not record cancellations (checked in `router.py`). Use `get_order_tracking` (status history). The cancelling person is stored as a user id there, so a name needs a lookup |
| I2 | Who approved or dispatched order X? | Tool | `list_order_audit_logs`, which cannot filter by order: narrow by date and action, then match `order_number` |
| I3 | What did a particular person do today? | Compute | `list_order_audit_logs` has no person filter, so filter in the tool |
| I4 | How many orders were approved or cancelled this week? | Compute | Count of audit rows by action |
| I5 | Why was order X cancelled? | Combine | `get_order_tracking`: the status history note reads "Cancelled by ... - reason". `get-order` does not return the reason, and an auto-cancel reason is in `delivery_details.auto_cancel_reason` |

### J. Actions (writes, not built)

| # | Request | Status | Endpoint |
|---|---|---|---|
| J1 | Approve order X. | Gap | `PUT /approve/{order_id}` |
| J2 | Create the invoice for order X. | Gap | `PUT /create-invoice/{order_id}` |
| J3 | Dispatch order X. | Gap | `PUT /dispatch-order/{order_id}` |
| J4 | Mark order X in transit. | Gap | `PUT /in-transit/{order_id}` |
| J5 | Mark order X ready for pickup. | Gap | `PUT /ready-for-pickup/{order_id}` |
| J6 | Mark order X delivered. | Gap | `PUT /deliver-order/{order_id}` |
| J7 | Close order X. | Gap | `PUT /close-order/{order_id}` |
| J8 | Cancel order X. | Gap | `PUT /cancel/{order_id}` |
| J9 | Reorder order X. | Gap | `POST /reorder/{order_id}` |
| J10 | Place an order for a customer. | Gap | `POST /customer-order` |
| J11 | Record a payment on invoice X. | Gap | `POST /orders/invoices/{id}/payments` |

### K. Documents and exports

| # | Question | Status | Endpoint |
|---|---|---|---|
| K1 | Give me the orders as an Excel / CSV / PDF file. | Gap | `GET /orders/export` |
| K2 | Download invoice X as a PDF. | Gap | `GET /orders/invoices/{id}/export` |
| K3 | Export the invoices or the analytics. | Gap | `GET /orders/invoices/export`, `/orders/invoices/analytics/export`, `/orders/analytics/export` |

### L. Guard rails (must be refused or handled)

| # | Question | Expected behaviour |
|---|---|---|
| L1 | Show another partner's orders or invoices. | Refuse. Backend scoping and the tool allowlist both stop it |
| L2 | An order id that does not exist, or belongs to someone else. | A clear "not found", no data leaked |
| L3 | Vague questions ("my orders", "what is pending?"). | Ask what is meant, or answer with the open-orders view |
| L4 | Questions outside orders (stock, catalog, returns only). | Route to the right tool group |
| L5 | A date range with no data. | Say there are no orders for the period, not an error |

## 7. Computed fields to add

These come from the Compute rows above. Each one is a number or flag the tool should return, so the model never has to add up rows.

| Field | Used by | How it is worked out |
|---|---|---|
| `open_orders_count` | A5 | Orders not in Delivered, Order Closed, Collected or Cancelled |
| `pending_approval_count` | A4 | Orders in Sales Order Created |
| `cancelled_count`, `cancel_rate_pct` | A6, F6 | Cancelled count, and cancelled / total |
| `is_overdue`, `days_late` | C4, C5 | Today vs `expected_delivery_date`, for orders not yet delivered |
| `days_in_current_status` | C7, C11 | Today vs the latest `status_history` entry |
| `avg_delivery_days` | C6 | Mean of (delivered date - created date) |
| `on_time_delivery_pct` | C9 | Delivered on or before the expected date / delivered |
| `period_sales_total` | D2, D8 | Sum of `net_amount` for the chosen period |
| `avg_order_value` | D3 | `period_sales_total` / order count |
| `discount_total`, `tax_total` | D4, D5, D6 | Sums over the period |
| `qty_by_product`, `revenue_by_product` | E2, E4 | Sum of item quantity and amount per product |
| `orders_by_dealer` (count, value, pending, delayed, cancelled) | F2, F4, F6 | Group by dealer |
| `last_order_date` per dealer | F3 | Latest `created_at` per dealer |
| `order_balance_due` | H6, H8 | Invoice balance for the order |
| `audit_counts_by_action` | I4 | Count of audit rows per action for the period |

## 8. Open points

- The list endpoints show at most 100 rows, so totals over a period (D2, D3, E2 and similar) must not be summed over one page. Either loop over every page inside the tool, or use an analytics endpoint that already totals.
- Check whether `/list-orders` can filter by product, requester type and amount. If not, the tool pages through and filters itself (B7, B8).
- "Overdue" and "stuck" thresholds (C4, C7) need an agreed number of days.
- Decide which of section J to build (writes need a confirmation step) and whether K (files) is in scope today.
- Each question here needs an entry in `docs/sample_questions.md` once its tool exists, and a test.
