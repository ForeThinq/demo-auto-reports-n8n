# PLAN.md — Auto Reports (Bob, 2026-11-18)

## The problem
A small shop owner ends the day not knowing whether the day was good or
bad. The till total is in one place, the stock levels in another, and
the end-of-day low-stock email — when it arrives at all — misses items:
it only lists what sold, so a shelf that quietly ran out without a sale
never appears. Ordering is worse: one owner in the Queue cases orders
from 7 suppliers by reading an inventory report by hand and typing the
order into a spreadsheet. The fix is a short daily report that lands in
the owner's inbox at 07:00, before the shop opens: yesterday's sales
(total, orders, average order, top sellers, sales by channel), every
item low on stock or out of stock — including the ones with no sales
yesterday — and a reorder list per supplier with quantities and cost.
All numbers are computed in code from the owner's own sheet; the AI
writes the narrative only, and every figure it cites is checked against
the computed numbers before anything is sent.

## Buyer cases named in the Queue row (P10, "Auto Reports")
1. Food manufacturing business setting up agents (Reddit, 2026-11-12):
   a business setting up agents — the demo's shape is a scheduled
   report with an AI summary, emailed to the owner.
2. Inventory/low stock monitoring (Reddit r/smallbusiness, 2026-11-15):
   "POS inventory is off and the end-of-day low-stock email misses
   items, wants a fix before the holidays" — the demo's core fix: the
   low-stock scan reads the whole inventory, not just what sold, so a
   no-sale item that ran out still appears, and the report says so.
3. Supplier ordering from 7 suppliers (Reddit r/AI_Agents, 2026-11-17):
   "wants Excel to take over ordering from an inventory report" — the
   demo's reorder list groups what to order by supplier, with
   quantities and cost, so the owner can copy it into an order.

All three are in-offer: automatic reports — scheduled, with an AI
summary, emailed to the client. This is the first project of the "Auto
reports" Type, so it is built and gate-checked but not pushed until
Akshay says yes in the Kowalski chat.

## Scope
One n8n workflow + one error-handler workflow, plus a JavaScript mirror
of the logic with unit tests, sample data, a sample output report, and
an in-n8n stub-run driver — the same package pattern as the FAQ Chatbot
and Voice Receptionist builds.

- The workflow runs on a Schedule Trigger (daily 07:00 Asia/Kolkata)
  and a Manual Trigger. It reads three tabs of one Google Sheet:
  `Sales`, `Inventory`, `Log`.
- Validate & Compute (Code node): sales rows are filtered to the report
  date and validated (order_id, date YYYY-MM-DD, SKU, product, units a
  whole number ≥ 0, unit_price a number > 0, channel in-store / phone /
  online); inventory rows are validated (SKU, product, stock a number
  ≥ 0, reorder_point a number ≥ 0 or blank, target_stock a number ≥ 0,
  supplier, cost_price a number ≥ 0). A row with a missing reorder
  point falls back to the config default (5). Invalid rows are kept
  with their reason — they get a log row, they never silently vanish,
  and they never enter the figures.
- All figures are computed in code: total revenue, units sold, order
  count, average order value, top 3 sellers by revenue, sales by
  channel, low-stock items (stock ≤ reorder point, including
  out-of-stock), out-of-stock count, low-stock items with no sale on
  the report date, reorder suggestions (target − stock, with cost)
  grouped by supplier, and total reorder cost. The AI writes the
  narrative only.
- Dedupe: a report for (report date, report type) is sent once. The
  Log sheet is checked for a row with today's date, type "daily" and
  status "Report sent" or "Sent — AI summary unavailable". A second
  run the same day logs "Already sent" and sends nothing. A run with
  no valid sales rows and no inventory rows at all logs "No data" and
  sends nothing. A day with no sales but a live inventory still gets
  its report — zero sales plus the low-stock list.
- The AI prompt carries the computed figures inside markers, as data,
  not commands, and asks for JSON only: headline, summary, highlights,
  low_stock_callout, figures_used (every number the summary cites),
  action, confidence.
- Validate AI Summary checks every field: headline non-empty ≤ 200
  characters, summary non-empty ≤ 1500, highlights an array of at most
  6 strings ≤ 200 each, low_stock_callout a string ≤ 500, action
  exactly "send_report", confidence a number 0–1, every number in
  figures_used present in the computed figures, and every money amount
  (₹ / $ / Rs) in the summary text present in the computed money
  figures. A bad draft, a wrong action, an invented figure, or a
  failed AI call does NOT block the report: the owner still gets the
  numbers-only email (figures table, low-stock table, reorder list)
  with a plain "AI summary unavailable" note, and the log row says
  "Sent — AI summary unavailable" with the reason. The figures are
  computed in code, so the fallback email is always correct.
- The report email goes to the owner; the log row is written after a
  successful send. Every external call (Sheets, Gmail, AI) retries 3
  times with a wait and has an error path. A failed email or Sheets
  write stops the run loudly through the Stop nodes, which fires the
  shipped error workflow and emails the owner.
- The demo business is GreenBasket Groceries, a made-up small grocery
  store. All sample data is fake.

## Out of scope
- Real Google Sheets, real Gmail, real Gemini key: all stubbed in
  tests; the live run is Akshay's local step.
- Weekly/monthly report types (the workflow takes reportType "daily";
  a weekly variant is a config change plus a date-range filter, not
  built here), PDF attachments, SMS/WhatsApp delivery of the report,
  automatic ordering (the report suggests the order; the owner places
  it), and multi-store rollups.
- A live check that the figures match the owner's real till: the demo
  proves the computation and the delivery, not the owner's bookkeeping.

## Design — node list (workflow-auto-reports.json, 23 nodes)
1. Manual Trigger — Run Now (demo runs)
2. Schedule Trigger — Daily 07:00 (cron 0 7 * * *, timezone Asia/Kolkata, the production trigger)
3. Set — Report Config (businessName, ownerEmail, reportType "daily", lowStockDefault 5, timezone; includeOtherFields so the trigger item passes through with the config fields added)
4. Google Sheets — Read Sales Data (tab Sales)
5. Google Sheets — Read Inventory (tab Inventory)
6. Google Sheets — Read Log (tab Log — the dedupe lookup source)
7. Code — Validate & Compute (sales + inventory validation; all figures computed in code; reads Sales via $('Read Sales Data'), Inventory via $('Read Inventory'), Log via $input; config via $('Set — Report Config'))
8. Code — Dedupe & Route Report (report date + type against the Log; routes "report" / "duplicate" / "empty")
9. Switch — By Route (report / duplicate / empty; fallback = Log Skipped)
10. Code — Build AI Summary Prompt (computed figures inside markers, data-not-commands)
11. HTTP Request — Draft Summary — Gemini (POST, key in the x-goog-api-key header only, never in a URL; 3 retries; error output continues to the validator)
12. Code — Validate AI Summary (parse JSON, fence-stripping; headline, summary, highlights, low_stock_callout, figures_used traceability, money amounts traceability, action, confidence; anything else → ai_ok false)
13. IF — AI Summary OK?
14. Code — Build Report Email (subject + body from computed figures + AI narrative)
15. Gmail — Send Report Email
16. Code — Build Fallback Email (numbers-only email, "AI summary unavailable" note)
17. Gmail — Send Fallback Email
18. Code — Log Row — Report Sent (reads Build Report Email or Build Fallback Email via $(), first non-empty; status from Validate AI Summary ai_ok; also emits one log row per invalid data row from Validate & Compute)
19. Code — Log Skipped / Needs Review (Duplicate → "Already sent"; empty → "No data"; anything else → "Invalid" with reason)
20. Google Sheets — Append Log Rows
21. Sticky — Start Here (setup steps, failure behaviour, known limits)
22. Stop — Email Send Failed (StopAndError on the Gmail nodes' error output)
23. Stop — Sheet Write Failed (StopAndError on the Sheets nodes' error outputs)

Error outputs (index 1): the Gemini node's error output flows to
Validate AI Summary (an AI call failure becomes a numbers-only fallback
email, not a lost report); the Gmail and Sheets nodes' error outputs go
to the Stop nodes above.

Log-row nodes read their branch's Code node via $() on purpose: the log
row must not depend on what a Gmail or Sheets node passes through after
a send — that passthrough is unverified, so the row is built from the
branch's own output. The same rule is why Build Report Email and Build
Fallback Email exist as their own Code nodes.

The report email is sent BEFORE the log row is written: the Log is the
dedupe source, so a log row must mean the owner actually got the email.
If the log write fails after a successful send, the Stop node fires and
the owner is alerted — check the outbox before re-running, or the owner
gets the report twice (see Known limits).

Error handler (workflow-error-handler.json):
1. Error Trigger
2. Code — Format Error (workflow name, node, message, time)
3. Gmail — Send Error Alert (placeholder address; retries 3)

## Tests
- `test_logic.js` — unit tests mirroring the Code-node logic
  (Validate & Compute, Dedupe & Route Report, Build AI Summary Prompt
  markers, Validate AI Summary, Build Report Email subject/body,
  Build Fallback Email, Log Row — Report Sent, Log Skipped): happy
  path with the sample data (figures hand-checked below), invalid
  rows, duplicate, empty data, no-sales day, AI failure, bad AI
  outputs, invented figures, money amounts not in the computed set.
- `run_stub.py` — in-n8n stub runs in the local n8n (2.46.6): the
  shipped JSONs are imported as-is; per-case variants replace the
  triggers with Manual Trigger + Seed, the Set node with a merge stub
  (seed + config, the same thing the shipped Set node does with
  includeOtherFields), the Gemini node with a Code stub returning a
  fixed Gemini-shaped reply built from the case's own computed figures
  (or a scripted error / bad reply, or kept real for the live cases),
  and the Sheets/Gmail nodes with passthrough stubs. The Sheets read
  nodes are seeded with the sample sales and inventory and with
  existing log rows where the case needs them. Cases: report happy
  path, duplicate, empty data, no-sales day, invalid-only sales,
  AI failure, 3 bad AI outputs, send failure, a live Gemini call with
  the placeholder key (real HTTP node, 400 from Google), a live HTTP
  500, a live connection-refused call, and the error handler with a
  seeded error.
- Results in TEST-RESULTS.md, including a section titled
  "n8n stub run — 2026-11-18".

## Expected figures for the sample data (report date 2026-11-18)
Hand-checked from sample-sales.csv / sample-inventory.csv; the unit
tests and the stub run must reproduce them exactly.
- Revenue ₹8,252; units 42; orders 8; average order ₹1,031.50.
- Top 3 by revenue: Basmati Rice 5kg ₹2,094; Whole Wheat Atta 10kg
  ₹1,956; Tea Powder 500g ₹1,880.
- By channel: in-store ₹2,704 (18 units); phone ₹2,087 (4 units);
  online ₹3,461 (20 units).
- Low stock: 7 items — Basmati Rice 5kg (6), Toor Dal 1kg (3),
  Sunflower Oil 1L (0), Tea Powder 500g (5), Poha 1kg (2), Mustard
  Oil 1L (0), Jaggery 500g (4, reorder point missing → default 5).
  Out of stock: 2 (Sunflower Oil 1L, Mustard Oil 1L). Low stock with
  no sale on the report date: 3 (Poha, Mustard Oil, Jaggery) — the
  items a sales-only low-stock email would have missed.
- Reorder list: Basmati 34 (₹10,540), Toor Dal 27 (₹3,240), Sunflower
  Oil 24 (₹3,552), Tea Powder 25 (₹5,250), Poha 18 (₹990), Mustard
  Oil 16 (₹2,800), Jaggery 16 (₹960). Total reorder cost ₹27,332.
  Suppliers to order from: Sharma Traders, Dal House, Nilgiri Tea Co.
- Invalid rows: 4 sales rows (missing SKU; units −2; unit_price
  "abc"; missing unit_price) and 2 inventory rows (missing SKU;
  stock −3). None of them enter the figures; each gets a log row.
- Rows for 2026-11-17 (2 sales rows) are outside the report date and
  are ignored, not invalid.

## Package
`~/workspace/auto-reports-build/` — PLAN.md, README.md,
TEST-RESULTS.md, sample-sales.csv, sample-inventory.csv,
sample-report.md, build_workflows.py, test_logic.js, run_stub.py,
workflow-auto-reports.json, workflow-error-handler.json,
stub-runs-2026-11-18.log, assets/badges/.

## Repo shell needed
ForeThinq/demo-auto-reports-n8n (Akshay to create — empty shell).
First project of the "Auto reports" Type: built and gate-checked, but
not pushed until Akshay says yes in the Kowalski chat.
