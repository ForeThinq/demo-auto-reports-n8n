# Auto Reports — Forethinq Labs

> A small shop owner who ends the day not knowing whether the day was good or bad now gets one short email at 07:00: yesterday's sales, every item low on stock — including the ones with no sale — and what to order, from whom.

![n8n](assets/badges/n8n.svg) ![Google Sheets](assets/badges/sheets.svg) ![Gmail](assets/badges/gmail.svg)

**Status (2026-11-28): built, tested, and published with Akshay's yes. First project of the Auto reports Type.**

## What this is

This is a daily report for a small shop — a grocery store, a food manufacturer, any business that sells from stock. It is one n8n workflow that runs every morning at 07:00, reads the owner's Sales, Inventory and Log tabs from one Google Sheet, computes every figure in code, asks Gemini to write the narrative only, checks every figure the AI cites against the computed numbers, and emails the report to the owner. If the AI step fails or its draft is bad, the owner still gets the numbers-only email — the figures are computed, so the fallback is always correct.

## What it does

Every morning, before the shop opens, the owner gets one email:

1. Yesterday's sales: total revenue, units sold, order count, average order value, the top 3 sellers, and sales by channel (in-store / phone / online).
2. Every item low on stock or out of stock — scanned from the whole inventory, not just what sold. A shelf that quietly ran out without a sale still appears, and the report says so: 3 low-stock items in the sample data had no sale that day, the exact items a sales-only low-stock email would have missed.
3. A reorder list grouped by supplier, with quantities and cost — so the owner can copy it into an order instead of reading an inventory report by hand.
4. A note on any sheet rows that could not be read, with the reason on the Log sheet.

A report for a date is sent once. A second run the same day logs "Already sent" and sends nothing. A day with no sales but a live inventory still gets its report — zero sales plus the low-stock list.

## Who it is for

A small business owner who runs the shop from a spreadsheet — the grocer whose end-of-day low-stock email misses items, the food manufacturer setting up agents, the owner ordering from 7 suppliers by reading an inventory report by hand. The demo business is GreenBasket Groceries, a made-up small grocery store.

## How it works

```mermaid
flowchart TD
    A[Schedule 07:00 + Manual Trigger] --> B[Read Sales + Inventory + Log]
    B --> C[Validate & Compute\nall figures in code]
    C --> D[Dedupe & Route Report]
    D --> E{Switch by route}
    E -->|report| F[Build AI Summary Prompt\nfigures in markers]
    F --> G[Gemini drafts narrative]
    G --> H[Validate AI Summary\nfield by field]
    H -->|ok| I[Build Report Email]
    H -->|bad draft / AI failure| J[Build Fallback Email\nnumbers only]
    I --> K[Send Report Email]
    J --> L[Send Fallback Email]
    K --> M[Log Row — Report Sent\n+ invalid data rows]
    L --> M
    M --> N[Append Log Rows]
    E -->|duplicate / empty| O[Log Skipped\nAlready sent / No data]
    O --> N
```

The workflow reads the three tabs, validates every row, and computes the figures: revenue ₹8,252, 42 units, 8 orders, average order ₹1,031.50, top sellers, sales by channel, 7 low-stock items (2 out of stock), and a reorder list totalling ₹27,332 from 3 suppliers — all from the sample data, all in code. Gemini writes the headline, summary, highlights and low-stock callout. The validator checks the draft field by field: headline, summary, highlights, low-stock callout, every number in `figures_used` against the computed figures, every money amount in the text against the computed money figures, the action, and the confidence score. A draft that cites a figure that is not in the computed set never reaches the owner.

## Real results

Tested 2026-11-18. Unit tests: **89/89 passed** (`node test_logic.js`). In-n8n stub run: **13/13 executions as designed** (`python3 run_stub.py`, n8n 2.46.6, raw log `stub-runs-2026-11-18.log`). The only execution error is the send-failure case, which is the designed loud stop.

| Case | Result |
| --- | --- |
| Report happy path (sample data, 2026-11-18) | 1 email ("Daily report — GreenBasket Groceries — 2026-11-18: ₹8,252 from 8 orders; 7 items low on stock"), 1 Report sent log row + 6 Invalid data rows |
| Duplicate (today's report already in the log) | No email; 1 Already sent log row |
| Empty data (no sales, no inventory) | No email; 1 No data log row |
| No sales but inventory present | 1 email ("₹0 from 0 orders; 7 items low on stock"); low-stock list still sent |
| Invalid-only sales (4 bad rows) | 1 email with zero sales; 4 Invalid data log rows |
| AI call failure | Numbers-only fallback email; 1 "Sent — AI summary unavailable" log row with the reason |
| AI bad output (not JSON, invented figure 9999, wrong action) | 3 fallback emails, one per bad output; each log row names the exact failure |
| Report email send failure | Run stopped loudly at the Stop node; no log row written — check and re-run, the report has NOT been sent |
| Live Gemini call with the placeholder key | Real 400 from Google ("API key not valid"); fallback email; log row with the reason |
| Live HTTP 500 from the Gemini node | Fallback email; log row "AI call failed: 500" |
| Live connection-refused call | Fallback email; log row "AI call failed: connect ECONNREFUSED 127.0.0.1:9" |
| Error handler with a seeded error | Error formatted; alert sent |

## Data sources and schedule

- **Data sources:** one Google Sheet, three tabs. `Sales` (order_id, date, sku, product, units, unit_price, channel — in-store, phone or online), `Inventory` (sku, product, stock, reorder_point, target_stock, supplier, cost_price — reorder_point may be blank, the config default of 5 is used), `Log` (Report Date, Report Type, Status, Reason, Detail, Run Date).
- **Schedule:** daily 07:00 Asia/Kolkata (Schedule Trigger, cron `0 7 * * *`), plus a Manual Trigger for demo runs. Report type "daily".
- **Which numbers are computed in code:** all of them — revenue, units, orders, average order value, top sellers, sales by channel, low-stock and out-of-stock counts, reorder quantities and costs, total reorder cost, suppliers to order from. **The AI writes only the summary text** — the headline, summary, highlights and low-stock callout — and every figure it cites is checked against the computed numbers before anything is sent.

## Setup

1. Import `workflow-error-handler.json`, copy its workflow ID into the main workflow's Settings (Error Workflow field).
2. Create a Google Sheet with `Sales`, `Inventory` and `Log` tabs; replace `YOUR_GOOGLE_SHEET_ID` in the Sheets nodes.
3. Set the business in the `Set — Report Config` node: `businessName`, `ownerEmail`, `reportType` ("daily"), `lowStockDefault` (5), `timezone`.
4. Replace `YOUR_GEMINI_API_KEY` in the Gemini node (header `x-goog-api-key`, never in a URL).
5. Run it once with the Manual Trigger and check the Log tab: one "Report sent" row (plus one "Invalid data" row per bad sheet row, if any).

## Tested on

- **2026-11-18, model gemini-3.5-flash-lite** (GA 2026-07-21; current Flash-Lite per Google's model docs, re-checked 2026-11-18: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite — the named replacement for gemini-3.1-flash-lite, which shuts down 2027-05-07).
- **Tested live:** the real Gemini HTTP node with the placeholder key (400 from Google, caught by the validator and routed to the fallback email), a live HTTP 500 and a live connection-refused call through the same node; unit tests on the real logic (89/89).
- **Tested with stubbed nodes:** the Gemini call (scripted replies built from each case's own computed figures, scripted errors and bad replies), the Google Sheets read/append nodes, and the Gmail send nodes (Code passthrough stubs; one Gmail stub throws to verify the loud-stop path).
- **Live test 2026-12-21 (n8n 2.46.6, gemini-3.5-flash-lite):** real Google Sheet, Gmail and Gemini key. Report sent: ₹8,252 from 8 orders, 42 units, 7 items low on stock. Second same-day run: "Already sent" log row, no second email. Live run caught an executeOnce bug on Read Inventory / Read Log (duplicated low-stock rows); fixed in this workflow.

## Failure handling

- A bad AI draft, a wrong action, an invented figure, or a failed AI call does NOT lose the report: the owner gets the numbers-only email with an "AI summary unavailable" note, and the log row says so with the reason.
- Invalid sheet rows never enter the figures and never vanish silently: each gets a log row with its reason. Rows for other dates are ignored, not invalid. A tab with no data rows at all yields one empty item (the read nodes have alwaysOutputData, so the chain never stops silently); an empty item is "no row", not a bad row.
- A second run on the same day logs "Already sent" and sends nothing. A run with no sales and no inventory at all logs "No data" and sends nothing.
- A failed report email or Sheets read/write stops the run loudly through the Stop nodes, which fires the error workflow and emails the owner. The email is sent before the log row is written, because the Log is the dedupe source — a log row must mean the owner actually got the email. If the log write fails after a successful send, check the outbox before re-running, or the owner gets the report twice.

## Files

| File | What it is |
| --- | --- |
| `workflow-auto-reports.json` | The report workflow (23 nodes) |
| `workflow-error-handler.json` | Error handler: formats the error, emails the owner |
| `sample-sales.csv` | Sample sales rows (fake data, incl. invalid rows and other-date rows) |
| `sample-inventory.csv` | Sample inventory rows (fake data, incl. invalid rows and a blank reorder point) |
| `sample-report.md` | The expected report for the sample data |
| `PLAN.md` | The plan: problem, Buyer cases, scope, design |
| `TEST-RESULTS.md` | Test results, including the in-n8n stub run |
| `build_workflows.py` | Generates the workflow JSONs from one source |
| `test_logic.js` | Unit tests mirroring the workflow logic (89/89) |
| `run_stub.py` | In-n8n stub-run driver |
| `stub-runs-2026-11-18.log` | Raw log of the in-n8n stub run |

## Known limits

- Dedupe reads the whole Log sheet and matches in code, so it slows down as the sheet grows past a few thousand rows. Split it into a lookup if that matters.
- Two runs at the same second can both read the same sheet and both send. The log shows it; the owner deletes the duplicate email.
- If the log write fails after a successful send, a re-run sends the report again — check the outbox first.
- The low-stock scan uses each item's own reorder point (or the config default of 5 when blank). A reorder point of 0 means "never flag this item".
- The AI narrative is a draft: the owner reads it, and the figures in the email are computed in code, so a wrong word from the model cannot change a number — the validator rejects any cited figure that is not in the computed set.
- The demo business is GreenBasket Groceries, a made-up company. Swap the Config node for the client's real business.

## Who built this

Forethinq Labs — AI automation for small businesses. One contact path: forethinq@gmail.com.
