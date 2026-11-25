import type { ToolInfo } from "../api/types";

/**
 * Starter questions, keyed by the tool that answers them. A question is offered only if the
 * signed-in user can use that tool, so nobody is shown something the assistant can't answer.
 * Order = priority. Add a line here when a new tool deserves a starter.
 */
const STARTERS: [tool: string, question: string][] = [
  // Platform admin (Super Admin)
  ["admin_get_system_stats", "Give me the platform stats"],
  ["admin_get_order_analytics", "How are orders doing across the platform?"],
  ["admin_get_invoice_analytics", "Summarise invoices across the platform"],
  ["admin_get_inventory_analytics", "How does stock look across the platform?"],
  ["admin_get_campaign_analytics", "How are the campaigns performing?"],
  ["admin_get_reward_analytics", "How are rewards being used?"],

  // Dashboards / overviews
  ["get_my_dashboard", "Give me an overview of my dashboard"],
  ["get_retailer_dashboard", "Give me an overview of my dashboard"],
  ["get_sub_dealer_dashboard", "Give me an overview of my dashboard"],
  ["get_dashboard_overview", "Give me an overview of the business"],
  ["get_influencer_kpi_summary", "How are my campaigns performing?"],

  // Orders
  ["get_my_order_summary", "How are my orders doing?"],
  ["get_retailer_order_summary", "How are my orders doing?"],
  ["get_sub_dealer_order_summary", "How are my orders doing?"],
  ["get_order_summary", "How are orders doing overall?"],
  ["get_my_fpo_order_summary", "How are my orders doing?"],
  ["list_my_orders", "Show my recent orders"],
  ["list_retailer_orders", "Show my recent orders"],
  ["list_sub_dealer_orders", "Show my recent orders"],
  ["list_orders", "Show the latest orders"],
  ["list_my_fpo_orders", "Show my recent orders"],

  // Indents
  ["list_my_indents", "Which indents are pending?"],
  ["list_retailer_indents", "Which indents are pending?"],
  ["list_sub_dealer_indents", "Which indents are pending?"],
  ["list_indents", "Which indents are pending?"],
  ["list_my_fpo_indents", "Which indents are pending?"],

  // Stock
  ["get_my_critical_stock_alerts", "Which items are running low on stock?"],
  ["get_sub_dealer_critical_stock_alerts", "Which items are running low on stock?"],
  ["get_critical_stock_alerts", "Which items are running low on stock?"],
  ["get_my_inventory_dashboard", "How does my stock look?"],
  ["get_sub_dealer_inventory_dashboard", "How does my stock look?"],
  ["get_inventory_dashboard", "How does the stock look?"],

  // Money
  ["get_my_invoice_summary", "Summarise my invoices"],
  ["get_retailer_invoice_summary", "Summarise my invoices"],
  ["get_sub_dealer_invoice_summary", "Summarise my invoices"],
  ["get_invoice_summary", "Summarise the invoices"],
  ["get_influencer_wallet_summary", "What's in my wallet?"],
  ["list_influencer_payout_requests", "Show my payout requests"],
  ["get_my_farmer_reward_points", "How many reward points do I have?"],

  // Network
  ["get_my_network_summary", "Summarise my sub-dealer network"],
  ["get_network_summary", "Summarise the dealer network"],
  ["get_sub_dealer_network_summary", "Summarise my retailer network"],
  ["get_my_fpo_farmer_summary", "How many farmers are in my FPO?"],

  // Activities, events, campaigns
  ["list_upcoming_events", "What events are coming up?"],
  ["list_fpo_open_events", "What events are open to join?"],
  ["list_influencer_upcoming_events", "What events are coming up?"],
  ["list_influencer_new_campaigns", "Are there new campaigns for me?"],
  ["list_campaigns", "Show the active campaigns"],

  // Farmer
  ["get_my_farmer_cart", "What's in my cart?"],
  ["list_my_farmer_coupons", "Which coupons can I use?"],

  // Support (last: useful, but rarely the first thing people ask)
  ["list_my_tickets", "Show my open tickets"],
  ["list_retailer_tickets", "Show my open tickets"],
  ["list_sub_dealer_tickets", "Show my open tickets"],
  ["list_my_fpo_tickets", "Show my open tickets"],
  ["list_influencer_tickets", "Show my open tickets"],
  ["list_support_tickets", "Show the open support tickets"],
  ["list_my_farmer_support_tickets", "Show my support tickets"],
];

/** Shown when the tool list can't be loaded or nothing above matches the user's tools. */
const GENERIC = ["What can you help me with?", "Show me my recent orders", "Give me a quick summary of my account"];

export function suggestionsFor(tools: ToolInfo[], limit = 6): string[] {
  const available = new Set(tools.map((t) => t.name));
  const picked: string[] = [];
  for (const [tool, question] of STARTERS) {
    if (available.has(tool) && !picked.includes(question)) picked.push(question);
    if (picked.length === limit) break;
  }
  return picked.length ? picked : GENERIC;
}

/** What the welcome screen shows before the tool list arrives, or if it fails. */
export const FALLBACK_SUGGESTIONS = GENERIC;
