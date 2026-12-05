# Partner orders: question check (2026-11-30)

Every order-management read question from the questions file (groups A to G and I, 59 questions) was asked of the real tools, running against a made-up partner order book and a fake backend (`ai-layer/tests/fixtures/partner/orders.py`). The answer taken from the tool output was compared with the truth, worked out directly from the data. The checks are in `ai-layer/tests/tools/partner/test_partner_order_questions.py`.

**Not covered by this check:** the live backend and real data, and the model's own wording of the answer. The invoice questions (group H), writes (J), exports (K) and guard rails (L) are outside it.

- **VALID**: the tool output answers it and matches the truth.
- **PARTIAL**: answerable only in part, with caveats, or with arithmetic left to the model.
- **GAP**: the tools cannot answer it.

**Result: 59 questions. 52 valid, 4 partial, 3 gap, 0 wrong.**

| # | Question | Result | Tools used | Why |
|---|---|---|---|---|
| A1 | How many orders do I have in total? | VALID | get_order_summary | total 14 |
| A2 | How many orders are in each status? | VALID | get_order_summary, list_orders | 7 counts from the summary, the other 3 from list_orders totals {'APPROVED': 1, 'Ready for Pickup': 1, 'CANCELLED': 2} |
| A3 | What is the total value of all my orders? | VALID | get_order_summary | 96547.5 |
| A4 | How many orders are pending my approval? | VALID | get_order_summary | 2 |
| A5 | How many orders are open (not delivered or closed)? | VALID | list_orders | 7, from list_orders status=processing |
| A6 | How many orders were cancelled, and what share of all orders is that? | VALID | get_order_summary | 2 cancelled, 14.3% of all orders, both ready-made in the summary |
| A7 | How many orders came in today, in the last 7 days, this month? | VALID | list_orders | counts from list_orders totals |
| A8 | How many high-priority orders are pending? | VALID | list_orders | 3 |
| B1 | Show me order SO-004. What is in it? | VALID | get_order | number, status and lines |
| B2 | Show orders for dealer Green Agro. | VALID | list_orders | 5 orders, by name or by id |
| B3 | Show orders that are dispatched. | VALID | list_orders | ['SO-005'] |
| B4 | Show orders in the North territory. | VALID | list_orders | 8 orders |
| B5 | Show orders from the last 7 days / last 30 days. | VALID | list_orders | both windows match |
| B6 | Show my three biggest orders. | VALID | list_orders | ['SO-008', 'SO-006', 'SO-004'] |
| B7 | Which orders contain the product Urea? | VALID | list_orders | 7 orders, read by the tool across all pages (14 orders scanned) |
| B8 | Which orders are from farmers? | VALID | list_orders | ['SO-007', 'SO-011'] |
| B9 | Which orders came from an indent, and which indent? | VALID | list_orders | 4 orders with an indent |
| B10 | Which orders are waiting for customer pickup? | VALID | list_orders | ['SO-007'] |
| B11 | Show orders on credit payment terms. | VALID | list_orders | 10 orders, filtered by the tool |
| C1 | Where is order SO-006 right now? | VALID | get_order_tracking | Out for Delivery for 7.1 days |
| C2 | What happened to order SO-005, step by step, and when? | VALID | get_order_tracking | 4 steps |
| C3 | When will order SO-006 be delivered? | VALID | get_order | 2026-12-02 |
| C4 | Which orders are overdue? | VALID | list_orders | ['SO-002', 'SO-004', 'SO-005'] |
| C5 | How many days late is each delayed order? | VALID | list_orders | {'SO-004': 3, 'SO-005': 6, 'SO-002': 10} |
| C6 | How long does an order take on average, placed to delivered? | VALID | list_order_history | 8.0 days over 4 orders |
| C7 | Which orders have been stuck in one status for more than 5 days? | VALID | list_stuck_orders | [('SO-002', 20.1), ('SO-005', 12.1), ('SO-004', 10.1), ('SO-006', 7.1), ('SO-007', 6.1)], exact days from each order's status history |
| C8 | Which orders were delivered in November? | VALID | list_order_history | ['SO-008', 'SO-009', 'SO-010'], filtered on the delivery day (the placed-date filter would have missed SO-008, placed in October) |
| C9 | What is my on-time delivery rate? | VALID | list_order_history | 50.0% of 4 delivered orders |
| C10 | Which orders are in transit today? | VALID | list_orders | ['SO-006'] |
| C11 | Which uncollected orders have been waiting for pickup the longest? | VALID | list_stuck_orders | [('SO-007', 6.1)], exact |
| D1 | What is the amount of order SO-008 (gross, discount, tax, net)? | VALID | get_order | net 36750.0 |
| D2 | How much did I sell this month? | VALID | get_order_totals | 50452.5 over 10 orders, cancelled orders left out (2 cancelled, 3045.0) |
| D3 | What is my average order value? | VALID | get_order_summary, get_order_totals | 7791.88, without cancelled orders (the backend's own figure includes them) |
| D4 | How much discount did I give, and which orders had the most? | VALID | get_order_totals, list_orders | 800.0 in total; most discount on ['SO-008', 'SO-004'] |
| D5 | How much tax is on my orders this month? | VALID | get_order_totals | 2402.5 |
| D6 | How much did coupon and points discounts cost me? | VALID | get_order_totals | coupons 0.0, points 0.0 |
| D7 | What are my sales by month (trend)? | VALID | get_order_totals | {'2026-10': (2, 43050.0), '2026-11': (10, 50452.5)} |
| D8 | How does this month compare with last month? | VALID | get_order_totals | orders 400.0%, value 17.2% against calendar October |
| E1 | Which products sell the most? | VALID | get_order_analytics | ['Urea', 'Zinc', 'DAP']; units include cancelled orders |
| E2 | How many units of Urea were ordered this month? | VALID | get_order_totals | 92.0 units, cancelled orders left out |
| E3 | Which products are ordered but not yet delivered? | VALID | get_order_totals | {'Urea': 90.0, 'Zinc': 25.0, 'DAP': 6.0}, from the open orders |
| E4 | What is the revenue per product? | VALID | get_order_totals | {'Urea': 27600.0, 'Zinc': 9750.0, 'DAP': 11000.0}, cancelled orders left out |
| E5 | How much Urea did Green Agro order this month? | VALID | get_order_totals | 60.0 units, cancelled orders left out |
| F2 | How much has Green Agro ordered, and how many orders? | VALID | list_orders | 5 orders, 60585.0 (ready-made page total, valid while the dealer has 100 orders or fewer) |
| F3 | Which dealers have not ordered in the last 30 days? | GAP | list_orders | the order tools only see dealers that have orders (4); a dealer with no orders cannot be found without the dealer list (network tools) |
| F5 | Show Kisan Mart's order history. | VALID | list_order_history | ['SO-010', 'SO-014'] |
| F7 | Find a customer for a manual order, and check whether a mobile is already an account. | VALID | find_customers_for_order, find_customer_by_contact | search by name, lookup by mobile in any format, a taken number without a name, an unknown number is null, a one-letter search is refused |
| F1 | Which dealers order the most? | VALID | get_order_totals | most orders {'dealer': 'Green Agro', 'orders': 4}; by value [('Green Agro', 58695.0), ('Kisan Mart', 22995.0), ('Sunrise Traders', 10395.0)] |
| F4 | Which dealer has the most pending or delayed orders? | VALID | get_order_totals | most open {'dealer': 'Green Agro', 'open': 3}, most overdue {'dealer': 'Sunrise Traders', 'overdue': 2} |
| F6 | Which dealer cancels the most? | VALID | get_order_totals | {'dealer': 'Green Agro', 'cancelled': 1} |
| G1 | How many indents turned into orders (conversion rate)? | GAP | get_order_analytics | no count of indents that became orders: order_conversion_rate is completed over total orders; only a value ratio (order_to_indent_pct) exists |
| G2 | Which indents have not become orders yet? | GAP |  | needs the indent tools and the source_indent_id of every order; the order tools do not list indents |
| G3 | How many orders had returns, and what is the return rate? | PARTIAL | get_order_analytics | returns raised (2) and their value (1200) are right; returns are not linked to orders here, so 'orders with returns' and a per-order rate are not available |
| G4 | Which order or product has the most returns? | PARTIAL | get_order_analytics | the most returned product (Zinc) is right; which order has the most returns is not available |
| I1 | Who cancelled order SO-012, and when? | PARTIAL | get_order_tracking | when (16 Nov) and why are right; who is not available: the history stores a user id, and the audit log never records a cancellation |
| I2 | Who approved and who dispatched order SO-005? | VALID | list_order_audit_logs | [('APPROVE', 'Asha'), ('DISPATCH', 'Ravi')], found by order_number on the page (the log has no order filter) |
| I3 | What did Ravi do on 23 November? | VALID | list_order_audit_logs | [('SO-006', 'IN_TRANSIT')] |
| I4 | How many orders were approved or cancelled in the last 7 days? | PARTIAL | list_order_audit_logs | approved (1) is right; cancelled shows 0 but 1 order(s) were cancelled, because the audit log never records cancellations |
| I5 | Why was order SO-013 cancelled? | VALID | get_order_tracking | automatic and manual cancel reasons both come from get_order_tracking |
