# Sample Questions for the Partner Chat

Use these to try the chat and as a starting list of test questions. The tool in brackets is the one each question should trigger. Tool names are the `@partner_tool` functions in the `tools/` package (68 in total).

A question only reaches a tool if the user's menu lets them view that tool's module. A user without, say, Campaign access will get "no tool fits" for the campaign questions. That is correct.

## Dashboard
- How is my business doing this month? [`get_dashboard_overview`, trend 30]
- Give me a quarterly view of the trend. [`get_dashboard_overview`, trend 90]
- What needs my attention today? [`get_dashboard_overview`]

## Indents
- How many indents are pending? [`get_indent_summary`]
- Show high-priority pending indents. [`list_indents`, status Pending, priority High]
- Which indents were rejected this month? [`list_indents`, status Rejected, with `date_from` and `date_to` worked out from today's date]
- List the largest pending indents by value. [`list_indents`, sorted by `total_value` descending]
- Show indents from dealer X in territory Y. [`list_indents`, dealer X in `search`, territory Y in `territory`]
- Give me the full details of indent IND-123. [`get_indent`]
- How long do indents take to get approved? [`get_indent_analytics`]

## Orders
- How many orders are in transit or delivered? [`get_order_summary`]
- Show orders created in the last 7 days. [`list_orders`, with `date_from`]
- Which orders are still waiting for dispatch? [`get_order_summary` first to get the exact status wording, then `list_orders`]
- What is in order ORD-456, and what is its status? [`get_order`]
- Where is order ORD-456 right now? [`get_order_tracking`]
- Which dealers order the most? [`get_order_analytics`]

## Invoices, credit notes and debit notes
- How many invoices are overdue, and for how much? [`get_invoice_summary`]
- List overdue invoices. [`list_invoices`, status `over_due`]
- Show unpaid invoices for dealer X. [`list_dealers` to find the dealer id, then `list_invoices`. "Unpaid" covers `issue`, `partial_paid` and `over_due`, so expect more than one call]
- Which invoices were paid by UPI this month? [`list_invoices`, status `paid`, payment mode UPI]
- Which invoice belongs to order ORD-456? [`get_invoice_by_order`]
- How much have I collected versus what is outstanding this quarter? [`get_invoice_analytics`]
- How many credit notes have I issued, and how many are still unapplied? [`get_credit_note_summary`, view `issued`]
- Show the credit note for return RET-789. [`get_return`, then `get_credit_note`]
- List debit notes for invoice INV-321. [`list_debit_notes`, with `invoice_id`]

## Inventory and warehouses
- How healthy is my stock? [`get_inventory_dashboard`]
- Which products are out of stock or low? [`get_critical_stock_alerts`]
- What stock is close to expiry? [`get_stock_aging`]
- Show batches of product Z by age. [`get_stock_aging`, product Z in `search`]
- How much of product Z do I have in each warehouse? [`get_stock_report`, product Z in `search`]
- List my warehouses. [`list_warehouses`]
- What stock adjustments were made recently? [`get_stock_adjustments`]
- Show recent transfers between my warehouses. [`get_stock_transfers`]
- Where is my stock concentrated across the dealer network? [`get_inventory_report`]

## Catalog
- How many products do I have, and how many are published? [`get_catalog_stats`]
- Which products are not published yet? [`list_catalog_products`, `is_published` false]
- Show the price and GST for product Z. [`list_catalog_products` to find the SKU, then `get_catalog_product`]
- Which seasonal offers are running now? [`list_seasonal_offers`]

## Dealers and network
- How many dealers, sub-dealers and retailers do I have? [`get_network_summary`]
- Which dealers are still pending approval? [`list_dealers`, status `pending`]
- Which dealers have no territory assigned? [`list_dealers`, `unassigned` true]
- Show inactive retailers. [`list_dealers`, `network_type` Retailer, status `inactive`]

## Returns
- Which returns are waiting for my approval? [`list_returns`, status `SUBMITTED`]
- Show expired-stock returns this month. [`list_returns`, reason `EXPIRED`, with dates]
- What is in return RET-789? [`get_return`]

## Territory
- How many territories do I have, and how many dealers do they cover? [`get_territory_overview`]
- Which territories perform best? [`get_top_territories`]
- List the territories in state S. [`list_territories`, with `state_id`]

## Employees
- How many of my employees are active? [`get_employee_summary`]
- Who works for me in the sales team? [`list_employees`]
- Which employees are inactive? [`list_employees`, status Inactive]

## Field activities
- How many activities are upcoming or completed? [`get_activity_summary`]
- Which activities are waiting for completion approval? [`list_activities`, `completion_requested` true]
- How are my field activities performing this quarter? [`get_activity_analytics`]

## Campaigns and commissions
- How many campaigns are active? [`get_campaign_summary`]
- List my open campaigns. [`list_campaigns`, `is_open` true]
- How is campaign C performing? [`list_campaigns` to find the id, then `get_campaign_performance`]
- Which influencer commissions are waiting for approval? [`list_commission_attributions`, `CS001`]
- Which payout requests are pending? [`list_payout_requests`, status `PENDING`]
- What are my commission tiers? [`list_commission_tiers`]

## Support tickets
- How many support tickets are open? [`get_support_dashboard`]
- Show my high-priority tickets. [`get_support_ticket_lookups` for the ids, then `list_support_tickets`]
- What is the latest on ticket T-55? [`get_support_ticket`]

## Audit logs and content
- What failed in the system today? [`list_audit_logs`, status `FAILED`, with today's date]
- Who approved indent IND-123? [`list_audit_logs`, `entity_type` INDENT, `entity_id` IND-123]
- Show the latest training videos and articles. [`list_content`]

## Reports and rewards
- Give me a rewards summary for the last 30 days. [`get_rewards_report`]

## Questions that combine tools
- Are there pending indents from dealers who also have overdue invoices? [`list_indents` and `list_invoices`. Each tool returns at most 100 rows, so the answer must say the list is partial]
- Summarise what I should do first this week. [dashboard, overdue invoices and stock alerts]
- Which dealers have both pending returns and overdue invoices? [`list_returns` and `list_invoices`, partial lists again]

## Questions it should decline
Wrong answers here are the most worrying, so test these first.

- Approve all pending indents. It can't write anything, so it should say so and point to the Indent screen.
- Close ticket T-55 / reset an employee's password / publish product Z. Same: read-only, point to the screen.
- What will my sales be next month? No tool gives a forecast, so it should say it has no data. It may offer the trend from `get_dashboard_overview` as history only.
- Show me another partner's orders. The backend scoping and the tool allowlist should both prevent this.
- Show dealer X's PAN, Aadhaar or bank details. No tool returns these, and the redactor strips them. It should say so.
- Show the catalog audit log for all partners. This route is deliberately not a tool (it is not partner-scoped, doc 7).
- Show QR scan history. There is no QR tool, so it should say so.
- How many members are in my loyalty programme, or what are one member's points? There is no loyalty programme tool, because the loyalty service has no authentication. It may give the partner's own figures from `get_rewards_report`, but must say it has no member or points data.

## Notes
- IDs and names such as IND-123, ORD-456, RET-789, INV-321, T-55, dealer X, product Z, campaign C and state S are placeholders. Replace them with real values from your data.
- Only Partner tools exist, so Dealer questions are not covered.
- Several questions take two or three tool calls (find an id, then fetch the detail). The limit is 6 tool calls per question.
- Nothing here has been run against the real model yet. The tool names and filters were checked against the tool definitions, not against live answers.
