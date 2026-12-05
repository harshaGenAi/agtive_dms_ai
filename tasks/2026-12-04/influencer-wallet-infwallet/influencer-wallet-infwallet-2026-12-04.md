# Influencer Wallet (IN-W), 2026-12-04

## Goal and scope

Earnings, balances, ledger and payouts of the influencer, as ready-made answers: totals for a period, each entry typed so a payout is never counted twice, payout status with waits. In scope: the seven `/wallet/my-*` reads. Out of scope: `POST /wallet/payout-requests` (write), the partner-side and Super Admin wallet routes, and the commission tier (no influencer-side route).

## Base endpoint

`{BASE}/wallet/...` (campaign_service/wallet_router.py), header `Authorization: Bearer <user token>`. Every `my-*` route uses `_influencer_svc`: the influencer is resolved from the caller's own user_id and every query filters on that influencer id (ledger detail by ledger id plus own influencer id).

## Backend endpoints

| Method and path | Use | Status |
|---|---|---|
| GET `/wallet/my-wallet-summary` | wallet card | Tool |
| GET `/wallet/my-wallets`, `/wallet/my-wallets/{partner_id}` | balance per partner | Tool |
| GET `/wallet/my-total-amount` | total ever paid out | Tool |
| GET `/wallet/my-transactions` (search, partner_name, transaction_date, skip, limit) | ledger | Tool |
| GET `/wallet/my-transactions/{ledger_id}` | one ledger entry | Tool |
| GET `/wallet/my-payout-requests` | payout history (no paging) | Tool |
| POST `/wallet/payout-requests` | ask for a payout | Skipped (write) |
| partner and Super Admin routes (`/wallet/transactions`, `/payout-requests...`, commission attributions) | other portals | Skipped |

## Tools before the rework

All seven passed the backend answer through: `get_influencer_wallet_summary`, `list_influencer_partner_wallets`, `get_influencer_partner_wallet`, `get_influencer_total_paid_out`, `list_influencer_wallet_transactions` (default 10 rows), `get_influencer_wallet_transaction`, `list_influencer_payout_requests`.

## Tool by tool

### get_influencer_wallet_summary
- **Endpoint and inputs**: `/wallet/my-wallet-summary`, none. 4 fields from the backend.
- **Kept (4)**: available_balance, total_earnings, total_withdrawn, pending_payouts (text decimals become numbers).
- **Removed**: none.
- **Added (3)**: balance_after_pending_payouts (available minus pending requests), withdrawn_pct_of_earnings, means (all partners; earnings net of reversals; pending requests are not yet taken from the balance).
- **Notes**: IN-W5.

### list_influencer_partner_wallets
- **Endpoint and inputs**: `/wallet/my-wallets`, none. 5 fields per wallet.
- **Kept (4)**: partner_id, balance, updated_at (as updated_on).
- **Removed**: wallet_id, influencer_id (internal ids), updated_at timestamp (day only).
- **Added**: partner_name (looked up from the payout requests and the newest 100 ledger entries; the route has only the id: IN-W4), days_since_update; note `wallet_totals` (partners, total_balance, partners_with_balance, largest_balance).
- **Result**: 5 backend fields -> 5 fields (partner_id, partner_name, balance, updated_on, days_since_update).

### get_influencer_partner_wallet
- **Endpoint and inputs**: `/wallet/my-wallets/{partner_id}` (404 when the influencer has no wallet there). Same fields as above.

### get_influencer_total_paid_out
- **Endpoint and inputs**: `/wallet/my-total-amount`, none. 2 fields; kept total_amount as `total_paid_out`; removed influencer_id.

### list_influencer_wallet_transactions
- **Endpoint and inputs**: `/wallet/my-transactions`; search, partner_name, transaction_date (exact day), skip, limit (default 25).
- **Total fields from the backend**: 15.
- **Kept (10)**: ledger_id, partner_id, partner_name, amount, closing_balance, remarks (masked for phone, email, PAN, GST), transaction_date (as date), order_id, plus the two worked out below.
- **Removed (not added)**: internal ids: wallet_id, influencer_id, reference_id; raw codes: transaction_type_id, reference_type (replaced by entry_type); created_at (duplicate of the date); payment_type (unclear, may hold a payment instrument).
- **Added (2)**: entry_type (commission, commission_reversal, payout_requested, payout_settled), balance_effect (signed change to the balance: credit plus, settled payout minus, a request none).
- **Tool note**: `page_totals` for the page (entries, commission_earned, commission_reversed, net_commission, payouts_paid, payout_requests, net_balance_change) and rows_total. Why the typing: a payout writes two "Redeem" entries, "Payout requested" (balance unchanged) and "Payout settled" (balance reduced); adding all of them double counts (IN-W2).

### get_influencer_wallet_totals (new)
- **Why**: "how much did I earn last month", "which partner paid most", "when was I last paid". The ledger route has no totals and no date range, only one exact day.
- **Inputs**: date_from, date_to (applied here on the entry date), partner_name (sent to the backend). A date that is not YYYY-MM-DD is ignored and the note says so.
- **Added**: commission_earned, commission_reversed, net_commission, payouts_paid, payout_requests, net_balance_change, entries, credits, avg_commission, by_month and by_partner (commission, paid_out, entries), biggest_credits (5), last_credit_on, last_payout_on, closing_balance_at_end.
- **Tool note**: `scan` (entries_read, entries_matching, complete, warning when the 2,000 entry cap is hit; the newest entries are read first).

### get_influencer_wallet_transaction
- **Endpoint and inputs**: `/wallet/my-transactions/{ledger_id}`. 8 fields from the backend.
- **Kept (8)**: transaction_id, partner, date, closing_balance, remark (masked), order_id, current_commission_tier, and `total_order_commission_earned` renamed `lifetime_commission_with_partner`.
- **Added**: means. The backend field is the lifetime commission under that partner (`get_ledger_sum` over all of the influencer's Earn entries), not the commission of the order (IN-W3).

### list_influencer_payout_requests
- **Endpoint and inputs**: `/wallet/my-payout-requests`, none, returns every request (no paging).
- **Total fields from the backend**: 18.
- **Kept (10)**: payout_request_id, partner_id, partner_name, campaign_name, requested_amount, available_balance_at_request, receivable_amount, review_remarks (masked), requested_at/reviewed_at/settled_at (as days), status_id (as status, with a readable name).
- **Removed (not added)**: bank details and references: bank_account_id, settlement_reference (bank transfer reference); internal ids: wallet_id, influencer_id, reviewed_by; influencer_name (the caller).
- **Added (5)**: status (Pending review, Approved not yet paid, Rejected, Paid), days_waiting (open requests), days_to_review, days_to_settle; note `payout_totals` over every request: counts and amounts for pending, approved_not_paid, paid, rejected, still_to_receive and oldest_waiting_days.
- **Notes**: IN-W6 (no paging; totals are exact because they are computed before the row cap).

## New tools

`get_influencer_wallet_totals` (above).

## Questions

| Question | Status | Tool |
|---|---|---|
| What is my balance / how much have I earned in total | Tool | get_influencer_wallet_summary |
| How much can I still request after pending payouts | Compute | get_influencer_wallet_summary |
| Balance with each partner / with partner X | Tool | list_influencer_partner_wallets, get_influencer_partner_wallet |
| How much have I been paid so far | Tool | get_influencer_total_paid_out |
| Show my transactions / on one day / for one partner | Tool | list_influencer_wallet_transactions |
| How much did I earn last month / this year | Compute | get_influencer_wallet_totals |
| Which partner paid me the most / earnings by month | Compute | get_influencer_wallet_totals |
| When was I last paid / last credited | Compute | get_influencer_wallet_totals |
| Was any commission reversed | Compute | get_influencer_wallet_totals (commission_reversed) |
| Details of one transaction / my tier | Tool | get_influencer_wallet_transaction (tier name only) |
| Was my payout approved / how long has it waited | Tool | list_influencer_payout_requests |
| How much is still to come to me from payouts | Compute | list_influencer_payout_requests (payout_totals) |
| Commission per order / per campaign | Combine | campaigns module (`list_influencer_campaign_orders`) |
| My bank account or UPI | Skipped | never exposed |
| Request a payout | Skipped | write |

## Backend fixes

| Id | Impact | Status | Problem (file, line) | AI layer today |
|---|---|---|---|---|
| IN-W1 | Medium | Open | `wallet_router.py` ~179: the ledger has no date range, only `transaction_date` as one exact day, and no totals | the totals tool reads every page and filters here |
| IN-W2 | Medium | Open | `wallet_service.py` ~327 and ~507: a payout writes two WTT002 entries (requested and settled) with the same amount; the ledger cannot be summed by type | entries are typed from the remark; only settled ones move the balance |
| IN-W3 | Medium | Open | `wallet_service.py` ~292: `total_order_commission_earned` is the lifetime commission with the partner, not the order's | renamed `lifetime_commission_with_partner`, explained in `means` |
| IN-W4 | Low | Open | `/wallet/my-wallets` returns only `partner_id`, no partner name | names are looked up from payouts and recent ledger entries; null when not found |
| IN-W5 | Low | Open | `get_my_wallet_summary`: `total_earnings` includes negative reversal entries, `available_balance` is not earnings minus withdrawn when payouts are pending or balances went negative after a reversal | `means` says so |
| IN-W6 | Medium | Open | `/wallet/my-payout-requests` has no paging or status filter and sends `bank_account_id`, `settlement_reference` and `reviewed_by` to the influencer | whitelisted; totals computed over all rows |
| IN-W7 | Low | Open | `wallet_service.py` ~230 reversals can make a wallet balance negative (documented in the code) | shown as is |

## Checklist

- [x] 7 tools reworked, 1 new, role gates kept
- [x] every page read in the totals tool (cap 20 pages of 100, reported)
- [x] removed fields listed
- [x] tests: `ai-layer/tests/tools/influencer/test_influencer_wallet.py` (15), fixture `influencer_wallet_fixture.py`
- [x] privacy asserted (bank account id, settlement reference, reviewer id, internal wallet and influencer ids, phones and emails in remarks)
- [ ] `tools/influencer/TOOLS.md` rows: see `tools-md-rows.md`

## Offline question check

Fake ledger of 8 entries (two partners, a reversal, a requested and a settled payout) plus a 250 entry ledger for paging: earned, reversed, net, paid, requested, by month and partner, last credit and payout dates and the closing balance equal the plain-code answers; payout totals equal the sums of the fixture. No WRONG found.
