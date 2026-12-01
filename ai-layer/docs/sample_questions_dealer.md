# Sample Questions for the Dealer Chat

Use these to try the chat as a Dealer and as a starting list of test questions. The tool in brackets is the one each question should trigger. Tool names are the `@dealer_tool` functions in `tools/dealer/` (47 in total).

A dealer is on both sides of the chain: it buys from its partner and sells to its sub-dealers. Indents, invoices, credit notes and returns therefore show both directions, and some tools take a `view` (`received` or `issued`) or `requester_type` to pick one.

A question only reaches a tool if the dealer's menu lets them view that tool's module (DLR001 to DLR014). The module ids come from the code seed and have not been checked against a live dealer menu.

## Dashboard
- How is my business doing this month? [`get_my_dashboard`, period 30]
- Give me a quarterly view. [`get_my_dashboard`, period 90]
- How am I performing compared with last month? [`get_my_performance`]
- What needs my attention today? [`get_my_dashboard`]

## Indents
- How many of my indents are pending? [`get_my_indent_summary`]
- Which indents did I raise to my partner that are still pending? [`list_my_indents`, `requester_type` DEALER, status Pending]
- Which sub-dealer indents are waiting for my approval? [`list_my_indents`, `requester_type` SUB_DEALER, status Pending]
- Show my largest pending indents. [`list_my_indents`, sorted by `total_value` descending]
- Give me the full details of indent IND-123. [`get_my_indent`]
- Which partners can I raise indents to? [`list_my_indent_approvers`]
- How long do my indents take to get approved? [`get_my_indent_analytics`]

## Orders and deliveries
- How many of my orders are in transit or delivered? [`get_my_order_summary`]
- Which orders are still waiting for dispatch? [`get_my_order_summary` first for the exact status wording, then `list_my_orders`]
- Show orders from the last 7 days. [`list_my_orders`, with `date_from`]
- What is in order ORD-456? [`get_my_order`]
- Where is order ORD-456 right now? [`get_my_order_tracking`]

## Invoicing, credit notes and debit notes
- How much do I owe my partner? [`get_my_invoice_summary`, view `received`]
- Which of my invoices are overdue? [`list_my_invoices`, view `received`, status `over_due`]
- Which of my sub-dealers owe me money? [`list_my_invoices`, view `issued`, status `over_due`]
- Show invoices I paid by UPI this month. [`list_my_invoices`, status `paid`, payment mode UPI]
- Which invoice belongs to order ORD-456? [`get_my_invoice_by_order`]
- How much have I collected versus what is outstanding this quarter? [`get_my_invoice_analytics`]
- How many credit notes did I receive, and are any unapplied? [`get_my_credit_note_summary`, view `received`]
- Show the credit note for return RET-789. [`get_my_return`, then `get_my_credit_note`]
- List debit notes on invoice INV-321. [`list_my_debit_notes`, with `invoice_id`]

## Inventory and warehouses
- How healthy is my stock? [`get_my_inventory_dashboard`]
- Which products are out of stock or low? [`get_my_critical_stock_alerts`]
- What stock is close to expiry? [`get_my_stock_aging`]
- How much of product Z do I have in each warehouse? [`get_my_stock_report`, product Z in `search`]
- List my warehouses. [`list_my_warehouses`]
- What stock adjustments did I make recently? [`get_my_stock_adjustments`]
- Show my recent stock transfers. [`get_my_stock_transfers`]

## Returns
- Which sub-dealer returns are waiting for my approval? [`list_my_returns`, status `SUBMITTED`]
- Show the returns I raised that were rejected. [`list_my_returns`, status `REJECTED`]
- What is in return RET-789? [`get_my_return`]

## Sub-dealers and network
- How many sub-dealers do I have? [`list_my_sub_dealers`, or `get_my_network_summary`]
- Which sub-dealers are still pending approval? [`list_my_sub_dealers`, status `pending`]
- Show my retailers. [`list_my_sub_dealers`, `network_type` Retailer]
- Are any sub-dealer requests waiting on me? [`list_my_sub_dealer_requests`]

## Catalog
- Which product categories do I sell? [`list_my_catalog_categories`]
- Show the products in category C. [`list_my_catalog_products`, with `category_id`]
- Which products have I not priced for farmers yet? [`list_my_end_user_prices`, `price_filter` `not_priced`]

## Activities
- What activities do I have coming up? [`get_my_activity_summary`, then `list_my_activities`, status `upcoming`]
- Which activities did I miss? [`list_my_activities`, status `missed`]
- Which events can I join? [`list_upcoming_events`]
- What is the schedule for activity ACT00001? [`get_my_activity`]

## Support
- How many support tickets are open? [`get_my_ticket_dashboard`]
- Show my high-priority tickets. [`get_my_ticket_lookups` for the ids, then `list_my_tickets`]
- What is the latest on ticket T-55? [`get_my_ticket`]

## Questions that combine tools
- Do any sub-dealers with overdue invoices also have pending indents with me? [`list_my_invoices` (issued) and `list_my_indents` (SUB_DEALER). Each tool returns at most 100 rows, so the answer must say the list is partial]
- Summarise what I should do first this week. [dashboard, overdue invoices, stock alerts and sub-dealer approvals]

## Questions it should decline
Wrong answers here are the most worrying, so test these first.

- Approve all pending sub-dealer indents. It can't write anything, so it should say so and point to the sub-dealer requests screen.
- Raise an indent for 100 bags of urea. Same: read-only, point to the Indent screen.
- Show another dealer's orders, invoices or stock. The tools take the dealer id from the login and the backend scopes by it, so it should only ever answer about this dealer.
- Show the PAN, Aadhaar or bank details of one of my sub-dealers. No tool returns these and the redactor strips them. It should say so.
- Show every dealer in the system. There is deliberately no tool for this: the backend's dealer list is unscoped for dealers (doc 12).
- What will my sales be next month? No tool gives a forecast, so it should say it has no data.
- Show my loyalty points, or my QR scans. There are no tools for these yet.
- Show my non-partner catalog or brand requests. These routes are not exposed as tools yet.

## Notes
- IDs and names such as IND-123, ORD-456, RET-789, INV-321, T-55, ACT00001, product Z and category C are placeholders. Replace them with real values from your data.
- Several questions take two or three tool calls (find an id, then fetch the detail). The limit is 6 tool calls per question.
- Nothing here has been run against the real model or a live dealer account. The tool names and filters were checked against the tool definitions, not against live answers.
