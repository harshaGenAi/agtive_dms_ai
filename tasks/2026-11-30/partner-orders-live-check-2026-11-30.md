# Partner orders: live check with the real LLM (2026-11-30)

The order questions were asked of the real chat endpoint (`POST /chat`, the real LLM) as the live partner account, and each answer was checked against the partner's live order data. The harness is `ai-layer/live_check/` (see its README). Per-question results: `ai-layer/live_check/results/merged-2026-11-30/merged.md` (git-ignored, it holds real order data).

## Result

**59 questions: 45 pass, 1 flaky, 5 info (answer recorded, no truth to compare with), 8 skipped (the live data has nothing to ask about), 0 fail.**

This is the latest result of each question after four runs: the first two questions, a full run of the other 57, a re-run of the 15 that did not pass, and a final run of the four that had changed. Two runs reached a fresh verdict only after a check or a tool was fixed (below), so the first full run is not the headline: it was 31 pass, 5 partial, 8 fail, 5 info, 8 skip.

## What the first full run found, and what it turned out to be

| Question | First verdict | What it really was |
|---|---|---|
| A1, A2, A3, A5 | fail | **The backend contradicts itself** (see below). The chat reported the summary's figure; the list gives another. |
| A2 | fail | My check split table cells at the bar, so "Delivered \| 8" was not matched. Fixed. |
| B3 | fail | **A tool problem.** "Show me my invoice orders" returned the first 10 of 15, because the backend's default page is 10. `list_orders` now asks for 25 unless told otherwise, and says so in its description. |
| B4 | fail | My prompt ended "...territory", so the model put the extra word in the filter and found nothing. Prompt changed. |
| B5, C5, D7 | fail / partial | My check was too strict: "last 7 days" can start on the 23rd, a table row can be longer than my window, a bullet owns the numbers on its line. Relaxed. |
| B7 | fail | The filter is "part of the name, any case", so "Cotton Test" counts for "cotton". My truth was an exact match. Fixed. |
| C1, D1, I3, I4 | partial / fail | The model used a different valid tool than I expected, or my question asked for something narrower than the model answered. |
| E1 | partial | The model used the analytics' last 30 days; my truth was all orders. The prompt now says the scope. |
| G2 | info | On live data the indent tools can answer it, so nothing needs admitting. |

## Findings that need a decision

1. **The backend contradicts itself (B12, now confirmed and High).** `order-summary` says 33 orders worth ₹3,67,311.80. `list-orders` returns 29 orders worth ₹2,47,708.10. The summary counts 4 orders the list never returns.
   - **The same question gets different answers.** "What is the total value of all my orders?" was asked four times in one run: three answers said ₹2,47,708.10 (the model used `get_order_totals`), one said ₹3,67,311.80 (it used `get_order_summary`). Which number a partner sees depends on which tool the model picks.
   - The harness now accepts either figure and writes a note when an answer used the other one.
2. **The deployed backend does not match the repo code (B32).** Audit rows return `performed_by` as an object with the person's email and picture link, not a name. The tool would have put that email into its counts; it now keeps only the name.
3. **I4 is flaky** (2 of 3 answers passed). The model answered "none approved, none cancelled" with no figure for "approved" in one of three answers. The live data has no approvals or cancellations in the window, so the audit log's blind spot (B3) was not tested here.
4. **An intermittent tool failure in A3 was seen once and not reproduced** in seven later asks. Tool calls are now saved in the results, so a repeat can be traced.

## What this run could not test

- **8 skipped questions** (B8, B10, B11, C3, C11, F6, I1, I5): the live partner has no farmer orders, nothing ready for pickup, no credit-terms order, no cancelled order, and the open order picked has no expected date. A partner with that data would get them asked.
- **5 info questions** (F3, G1 to G4) have no truth to compare with. Their answers were read: G1 correctly said indent conversion is not a count and gave the value ratio; F3, G2, G3 and G4 were answered from other tools (dealer, indent and returns tools).
- The live account is one test partner with 29 orders, so the figures are small. The scans that read many pages (`get_order_totals`) were not exercised at scale.
- A correct answer worded in an unexpected way can still read as a miss; the PARTIAL and FAIL answers were read by hand before any verdict was trusted.
