# TEST-RESULTS.md — Auto Reports (Bob, 2026-11-18)

Workflow: `workflow-auto-reports.json` (23 nodes) + `workflow-error-handler.json` (3 nodes).
Model: gemini-3.5-flash-lite. n8n: 2.46.6 (local, `~/workspace/n8n-local`).
Package: `~/workspace/auto-reports-build/`.

## Unit tests — `node test_logic.js`

**89/89 passed, 0 failed** (run 2026-11-18, after the fix below).

Covered: Validate & Compute (happy-path figures against the hand-checked
values in PLAN.md — revenue ₹8,252, 42 units, 8 orders, average order
₹1,031.50, top 3 sellers, sales by channel, 7 low-stock items, 2 out of
stock, 3 low-stock items with no sale today, reorder total ₹27,332,
suppliers, 6 invalid rows with reasons, other-date rows ignored not
invalid, blank reorder point falls back to the default 5; no-sales day,
no-data day, bad channel, bad date, zero units valid, fractional units
invalid, string numbers from Sheets parse, empty items from an empty tab
skipped not invalid); Dedupe & Route Report (no log → report, sent log →
duplicate, sent-unavailable log → duplicate, other-date log → report,
an Invalid-data log row does not block, no data → empty, no sales but
inventory → report); Build AI Summary Prompt (figures markers,
data-not-commands line, cite-figures-only instruction, injection product
name stays inside the markers); Validate AI Summary (valid draft, fenced
JSON, not JSON, AI call failure, missing headline, headline over 200,
exactly 200 ok, missing summary, summary over 1500, highlights over 6,
low_stock_callout over 500, invented figure in figures_used, invented
money amount in the summary, computed money amount passes, wrong action,
confidence out of range, confidence not a number, date parts citable);
Build Report Email (subject, headline, revenue line, top sellers,
no-sale-today marker, reorder list, invalid-row note, owner address);
Build Fallback Email (subject flags AI unavailable, failure note,
figures present, no AI narrative); log rows (1 report + 6 invalid,
fallback status, duplicate and empty statuses).

## Findings fixed during testing

1. **An empty Sales tab produced a spurious "Invalid data" log row.**
   The first in-n8n stub run was 13/13 as designed except for one
   wrong row: R4 (no sales, inventory present) logged 4 rows instead
   of 3 — an extra "Sales: date is not YYYY-MM-DD". Cause: the stub
   driver's seeded read nodes use alwaysOutputData, so an empty seed
   yields one empty item `{}`, and Validate & Compute treated it as a
   bad row. That exposed the real production gap: without
   alwaysOutputData, a completely empty tab makes n8n stop the chain
   silently, so the designed empty-data path would never run. Fixed in
   `build_workflows.py` and `test_logic.js`: the three Sheets read
   nodes now have alwaysOutputData, and Validate & Compute skips
   entirely-empty rows (`isEmptyRow`) — an empty item is "no row", not
   a bad row. The sticky note documents it. Re-run: unit tests 89/89,
   and the stub run was re-run in full from scratch (see below) — R4
   now logs 3 rows, R3 still logs 1 "No data" row.

## n8n stub run — 2026-11-18

Method: the shipped JSONs were imported as-is into the local n8n (2.46.6). Per-case variants replaced the triggers with Manual Trigger + Seed, the Set node with a merge stub (seed + config — the same thing the shipped Set node does with includeOtherFields — plus the reportDate test hook pinned to 2026-11-18), the Gemini node with a Code stub returning a Gemini-shaped reply built from the case's own computed figures (or a scripted error / bad reply, or kept real for the live cases), and every Google Sheets / Gmail node with a Code passthrough stub. The Sheets read nodes were seeded with the sample sales (16 rows) and inventory (13 rows) and with existing log rows where the case needed them. Raw log: `stub-runs-2026-11-18.log`. **13/13 executions as designed** (9 R cases, 3 live cases, error handler E1); the only execution error in the whole run is R8, which is the designed loud stop.

| Case | What ran | Result |
| --- | --- | --- |
| R1 report happy path | Sample data, 2026-11-18 | 1 email ("Daily report — GreenBasket Groceries — 2026-11-18: ₹8,252 from 8 orders; 7 items low on stock"), 1 Report sent log row + 6 Invalid data rows |
| R2 duplicate | Log seeded with today's sent report | No email; 1 Already sent log row ("Report for 2026-11-18 (daily) was already sent") |
| R3 empty data | No sales, no inventory | No email; 1 No data log row |
| R4 no sales, inventory present | Empty Sales tab, sample inventory | 1 email ("₹0 from 0 orders; 7 items low on stock"); 1 Report sent log row + 2 Invalid data rows (inventory only — no spurious sales row after the fix) |
| R5 invalid-only sales | 4 bad sales rows, sample inventory | 1 email with zero sales; 1 Report sent log row + 6 Invalid data rows |
| R6 AI failure | Stubbed Gemini error ("API key not valid. Please pass a valid API key.") | Numbers-only fallback email; 1 "Sent — AI summary unavailable" log row with the reason |
| R7a AI bad output | Stubbed Gemini reply, not JSON | 1 fallback email; 1 log row: "Needs review - AI summary was not valid JSON" |
| R7b AI bad output | Stubbed Gemini reply citing figure 9999 | 1 fallback email; 1 log row: "Needs review - AI cited a figure not in the computed figures: 9999" |
| R7c AI bad output | Stubbed Gemini reply with action needs_review | 1 fallback email; 1 log row: "Needs review - AI summary action is not send_report: needs_review" |
| R8 send failure | The Send Report Email Gmail stub throws (shipped retry/error config) | Run stopped at "Stop — Email Send Failed" with the designed error message; no log row was written — the report has NOT been sent, so check and re-run |
| L1 live Gemini | Real Gemini HTTP node with the placeholder key | Real 400 from Google ("API key not valid. Please pass a valid API key."); fallback email; 1 "Sent — AI summary unavailable" log row — proves the HTTP node live and the AI-failure path end to end |
| L2 live HTTP 500 | Real Gemini node pointed at a local 500 server | 1 "Sent — AI summary unavailable" log row: "Needs review - AI call failed: 500 - {\"error\": \"upstream exploded\"}" |
| L3 live refused | Real Gemini node, connection refused (127.0.0.1:9) | 1 "Sent — AI summary unavailable" log row: "Needs review - AI call failed: connect ECONNREFUSED 127.0.0.1:9" |
| E1 error handler | Seeded error, Gmail stubbed | Format Error produced the workflow name + message; the alert stub ran |

## n8n_demo_ready check (Bob's own pass, 2026-11-18)

1. **Secrets.** No key in a URL, a header literal, or a Code node. The Gemini key is `YOUR_GEMINI_API_KEY` in the `x-goog-api-key` header only, never in a URL. Repo files hold placeholders only (`YOUR_GOOGLE_SHEET_ID`, `YOUR_EMAIL@example.com`, `REPLACE_WITH_ERROR_WORKFLOW_ID`). Checked by reading both shipped JSONs: no `AIza` string anywhere.
2. **Every external call has retries + an error path.** Gemini, all Sheets and Gmail nodes: 3 tries, 1 s wait, `onError: continueErrorOutput`. Gemini errors flow to the validator for a numbers-only fallback email; Gmail/Sheets errors flow to Stop nodes (see R8, L1–L3).
3. **Error workflow shipped and linked.** `workflow-error-handler.json` (Error Trigger → Format Error → Send Error Alert) is in the package; the main workflow's settings name `REPLACE_WITH_ERROR_WORKFLOW_ID`, and the sticky note + README say how to link it. Verified in-n8n (E1).
4. **AI step.** Gemini is asked for JSON only. Validate AI Summary checks headline (non-empty, ≤ 200 chars), summary (non-empty, ≤ 1500), highlights (≤ 6 strings, ≤ 200 each), low_stock_callout (≤ 500), figures_used (every number in the computed set), money amounts in the narrative (every ₹ / $ / Rs amount in the computed money set), action exactly "send_report", confidence (0–1). A bad draft, a wrong action, an invented figure, or a failed call goes to the numbers-only fallback email with a "Sent — AI summary unavailable" log row — never to a report with an invented number (R6, R7a–c, L1–L3).
5. **Untrusted input.** The computed figures go into the prompt inside `=== FIGURES START ===` markers with an instruction to treat them as data, not commands. Model output can trigger only the defined email and log rows. (Figures are numbers from the owner's own sheet; a product name carrying instruction text stays inside the markers — covered in unit tests.)
6. **Nothing disappears silently.** Invalid, duplicate, empty and needs-review items each get a log row with a reason (R1–R7c, L1–L3). Empty items from an empty tab are skipped, not logged, by design (see the fix above).
7. **Dedupe.** Key: (report date, report type), looked up against the Log sheet for a "Report sent" or "Sent — AI summary unavailable" row. Documented limits: reads the whole Log sheet (slows past a few thousand rows); two runs at the same second can both send. Verified in-n8n (R2) and in unit tests.
8. **Safe to run twice.** A second run the same day sends nothing (R2). A failed send writes no log row, so a re-run sends the report (R8) — by design, since the log row must mean the owner got the email.
9. **Readable.** All 23 nodes named by purpose. One sticky note holds the setup steps, failure behaviour and known limits.
10. **Reports type checks.** Numbers computed in code, the AI writes the narrative only; every figure in the summary traceable to the source (figures_used + money-amount checks, R7b); empty-data test (R3) and run-twice test (R2, no double send).

## Tested live / stubbed / still needs a live test

- **Tested live:** the real Gemini HTTP node with the placeholder key (L1 — real 400 from Google), a live HTTP 500 through the same node (L2), a live connection-refused call (L3); unit tests on the real logic (89/89); the model ID gemini-3.5-flash-lite verified 2026-11-18 (Rio's same-day re-check in the Voice Receptionist review against Google's model docs — GA, retirement July 21, 2027 or later; the named replacement for gemini-3.1-flash-lite, which shuts down 2027-05-07 — and L1's real 400 from Google proves the model endpoint resolves).
- **Tested with stubbed nodes:** the Gemini call (replies built from each case's own computed figures, scripted errors and bad replies), the Google Sheets read/append nodes, and the Gmail send nodes (Code passthrough stubs; one Gmail stub throws to verify the loud-stop path).
- **Still needs a live test:** a real Google Sheet (Sales + Inventory + Log tabs with real credentials), real Gmail sends, a real Gemini key drafting the narrative (the stubbed replies prove routing and validation, not the live model's wording), Akshay's local n8n import and run.

## Gate status

Bob's own n8n_demo_ready pass: PASS (above).

Rio's independent review — 2026-11-28: FAIL (one defect, named below).
- Unit tests re-run by Rio in this machine's timezone (Asia/Kolkata):
  82 passed, 7 failed. Re-run with TZ=UTC: 89 passed, 0 failed — Bob's
  89/89 reproduces only in UTC.
- Defect: isDate() in Validate & Compute parses 'YYYY-MM-DDT00:00:00'
  as local time and compares the result against toISOString() (UTC).
  In any timezone east of UTC, a valid off-date sales row fails the
  check and is logged "Invalid — date is not YYYY-MM-DD" instead of
  being ignored as an other-date row. The 7 failures are exactly this:
  invalid-row count 8 instead of 6, the 2 extra being the fixture's
  two 2026-11-17 rows. Fix: parse the date as UTC (or compare the
  year/month/day parts directly) in build_workflows.py and
  test_logic.js, rebuild the workflow JSON, and re-run the full tests
  in a non-UTC timezone. Until then this package does not pass
  n8n_demo_ready.
- In-n8n stub run re-run by Rio on n8n 2.46.6 (log:
  rio-review-stub-2026-11-28.log): all 14 cases behaved as expected
  (the stub data carries no valid off-date rows, so the defect does
  not show there). Type checks verified in the run: figures computed
  in code with the AI writing narrative only (R1, R7b invented-figure
  rejection), empty-data run (R3), run-twice/duplicate (R2).
- Shipped files checked: main workflow 23 nodes, settings carry the
  errorWorkflow placeholder, error handler shipped (3 nodes),
  placeholder API key only, no real keys or personal data. README
  checked: tested-on line, live/stubbed/still-needs statement, Known
  limits all present.
Upload also needs Akshay's yes in the Kowalski chat (first project of the Auto reports Type) and the repo shell ForeThinq/demo-auto-reports-n8n.

Fix — 2026-11-28 (Bob): the isDate defect above is fixed.
- isDate() in build_workflows.py and test_logic.js now compares the
  year/month/day parts directly (regex capture + Date.UTC parts
  check); no local-time parse, no toISOString() comparison. The
  workflow JSON was rebuilt with build_workflows.py (main workflow
  23 nodes, error handler 3 nodes) and the shipped JSON carries the
  fixed function (verified by grep for getUTCFullYear).
- Unit tests re-run after the fix: TZ=Asia/Kolkata — 89 passed,
  0 failed. TZ=UTC — 89 passed, 0 failed. (Before the fix:
  82/89 in Asia/Kolkata, 89/89 in UTC.)
- Full in-n8n stub run re-run 2026-11-28 under TZ=Asia/Kolkata
  (log: stub-runs-2026-11-28.log): all 15 sections ran, 0 execution
  failures — MAIN import as-is, R1–R8, R7a/b/c, L1–L3 live cases,
  E1 error handler. Note: the run used N8N_RUNNERS_BROKER_PORT=5681
  because another n8n CLI user was active on this machine and the
  default broker port (5679) collided mid-run twice; on the
  alternate port the suite ran clean end to end.
- Queue row stays Blocked until Rio's re-review passes (Akshay's
  instruction, 2026-11-28).

## Rio's re-review — 2026-11-28: PASS

- isDate fix confirmed in build_workflows.py, test_logic.js, and the
  shipped workflow-auto-reports.json (getUTCFullYear present).
- Unit tests re-run by Rio: TZ=Asia/Kolkata 89/89, TZ=UTC 89/89.
- In-n8n stub run re-run by Rio in both timezones (logs:
  ~/workspace/fix-run-2/logs/stub2-auto-reports-build-IST.log and
  stub2-auto-reports-build-UTC.log): 15 sections each, 0 execution
  failures, all cases behaved as expected.
- The build passes n8n_demo_ready including the dual-timezone rule.
  Queue row restored to "Built — awaiting Akshay's yes" (first-of-Type
  hold; repo shell demo-auto-reports-n8n still needed).

Regression case — 2026-11-28 (Bob): new stub case R9 added to
run_stub.py and run under TZ=Asia/Kolkata on the fixed code.
- R9 seeds the normal sample data plus two VALID sales rows dated
  other than the report date (ORD-9101 on 2026-11-17, ORD-9102 on
  2026-11-19; report date pinned 2026-11-18). On the old isDate
  these rows were logged Invalid with reason 'date is not
  YYYY-MM-DD'. On the fixed code: INVALID-DATE LOG ROWS: 0 — the
  off-date rows were ignored silently, and the report figures are
  identical to R1 (₹8,252 from 8 orders, 7 items low on stock), so
  the off-date rows were also excluded from the totals. The 6
  Invalid log rows in the run are the sample's own deliberately
  bad rows, same as R1.
- The full suite was re-run with R9 included (log:
  stub-runs-2026-11-28.log, supersedes the earlier same-day log):
  16 sections, 0 execution failures, under TZ=Asia/Kolkata with
  N8N_RUNNERS_BROKER_PORT=5682.
