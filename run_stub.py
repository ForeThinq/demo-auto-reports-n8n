#!/usr/bin/env python3
"""In-n8n stub runs for the Auto Reports workflows, 2026-11-18.

Same method as the 2026-11-17 driver: (0) import the shipped main + error-handler
JSONs exactly as-is; (1) build per-case variants where the triggers are replaced
by Manual Trigger + Seed, the Set node with a merge stub (seed + config, the
same thing the shipped Set node does with includeOtherFields — plus the
reportDate test hook the shipped code supports, pinned to 2026-11-18 so the
run is reproducible on any date), the Gemini node with a Code stub returning a
Gemini-shaped reply built from the case's own computed figures (or a scripted
error / bad reply, or kept real for the live cases), and every Google Sheets /
Gmail node with a Code passthrough stub. The Sheets read nodes are seeded
with the sample sales and inventory (parsed from the shipped CSVs) and with
existing log rows where the case needs them.
Run: python3 run_stub.py [all|main|error]
"""
import copy, csv, json, os, sqlite3, subprocess, sys

N8N_DIR = os.path.expanduser("~/workspace/n8n-local")
BIN = os.path.join(N8N_DIR, "node_modules/.bin/n8n")
DB = os.path.join(N8N_DIR, "data/.n8n/database.sqlite")
PKG = os.path.expanduser("~/workspace/auto-reports-build")
OUT = PKG
ENV = dict(os.environ, N8N_USER_FOLDER=os.path.join(N8N_DIR, "data"))

MAIN_SRC = os.path.join(PKG, "workflow-auto-reports.json")
ERR_SRC = os.path.join(PKG, "workflow-error-handler.json")

def load_csv(name):
    with open(os.path.join(PKG, name), newline="") as f:
        return list(csv.DictReader(f))

def cli_import(path):
    p = subprocess.run([BIN, "import:workflow", f"--input={path}"], env=ENV,
                       capture_output=True, text=True, cwd=N8N_DIR)
    return p.returncode, (p.stdout + p.stderr).strip()[-200:]

def wid_for(name):
    db = sqlite3.connect(DB)
    row = db.execute("SELECT id FROM workflow_entity WHERE name=? ORDER BY createdAt DESC LIMIT 1", (name,)).fetchone()
    db.close()
    return row[0] if row else None

def cli_execute(wid):
    p = subprocess.run([BIN, "execute", f"--id={wid}", "--rawOutput"], env=ENV,
                       capture_output=True, text=True, cwd=N8N_DIR, timeout=600)
    i = p.stdout.find("{")
    try:
        res, _ = json.JSONDecoder().raw_decode(p.stdout[i:])
    except Exception:
        return None, p.stdout[-600:] + " || " + p.stderr[-600:]
    return (res.get("data") or res), ""

def out(rd, node, idx=0):
    e = rd.get(node)
    if not e:
        return None
    try:
        return [i.get("json", {}) for i in e[0]["data"]["main"][idx]]
    except Exception:
        return None

def out_all(rd, node):
    # all executions of the node (a node with several input branches runs
    # once per branch) and all input indices merged
    e = rd.get(node)
    if not e:
        return None
    rows = []
    try:
        for run in e:
            for idx in range(len(run["data"]["main"])):
                rows.extend(i.get("json", {}) for i in run["data"]["main"][idx])
    except Exception:
        return None
    return rows

def passthrough(node, js="return $input.all();"):
    return {"id": node["id"], "name": node["name"], "type": "n8n-nodes-base.code",
            "typeVersion": 2, "position": node.get("position", [0, 0]),
            "parameters": {"jsCode": js}}

def seeded_rows(node, rows):
    stub = passthrough(node, "return [" + ", ".join("{ json: " + json.dumps(r) + " }" for r in rows) + "];")
    stub["alwaysOutputData"] = True
    return stub

def build(src, label, seed_payload, transform, keep_error=None):
    wf = copy.deepcopy(json.load(open(src)))
    wf["name"] = label
    wf.get("settings", {}).pop("errorWorkflow", None)
    nodes = []
    stubbed = set()
    for n in wf["nodes"]:
        name = n["name"]
        if name == "Schedule Trigger — Daily 07:00":
            continue  # replaced by Manual Trigger + Seed below
        if name == "Manual Trigger — Run Now":
            nodes.append({"id": "mt-1", "name": "Manual Trigger", "type": "n8n-nodes-base.manualTrigger",
                          "typeVersion": 1, "position": n.get("position", [0, 0]), "parameters": {}})
            nodes.append({"id": "seed-1", "name": "Seed Test Input", "type": "n8n-nodes-base.code",
                          "typeVersion": 2, "position": [220, 0],
                          "parameters": {"jsCode": "return [{ json: " + json.dumps(seed_payload) + " }];"}})
        else:
            rep = transform(n)
            nodes.append(rep)
            if rep["type"] == "n8n-nodes-base.code" and n["type"] != "n8n-nodes-base.code":
                stubbed.add(name)
    wf["nodes"] = nodes
    conns = wf["connections"]
    conns.pop("Manual Trigger — Run Now", None)
    conns.pop("Schedule Trigger — Daily 07:00", None)
    conns["Manual Trigger"] = {"main": [[{"node": "Seed Test Input", "type": "main", "index": 0}]]}
    conns["Seed Test Input"] = {"main": [[{"node": "Set — Report Config", "type": "main", "index": 0}]]}
    # A Code stub has only one output: drop the shipped error-output
    # (index 1) connections for stubbed nodes, unless the case keeps them.
    keep_error = keep_error or set()
    for src_name, c in conns.items():
        if src_name in stubbed and src_name not in keep_error:
            c["main"] = c["main"][:1]
    path = os.path.join(OUT, "variant.json")
    json.dump(wf, open(path, "w"))
    return path

def run_case(label, path):
    rc, msg = cli_import(path)
    wid = wid_for(label)
    print(f"  import rc={rc} id={wid} {msg[:100]}")
    if not wid:
        print("  !! NOT IMPORTED"); return None
    data, err = cli_execute(wid)
    if data is None:
        print("  !! EXEC FAILED:", err); return None
    rd = data.get("resultData", {})
    run = rd.get("runData", {})
    print("  execution error:", rd.get("error"))
    print("  nodes ran:", ", ".join(run.keys()))
    return run

def cfg():
    return {"businessName": "GreenBasket Groceries",
            "ownerEmail": "owner@example.com",
            "reportType": "daily", "lowStockDefault": 5,
            "timezone": "Asia/Kolkata", "reportDate": "2026-11-18"}

# A correct-model stub: one Gemini-shaped reply per prompt item, built from
# that item's own computed figures. A fixed reply would cite figures that
# do not match a case with different data (R4/R5), so the stub reads the
# figures from the prompt and cites only those.
GEMINI_SOURCED_JS = """return $input.all().map(it => {
  const f = it.json.figures;
  const top = f.topSellers[0];
  const reply = {
    headline: 'Steady day: ' + f.totalRevenue + ' from ' + f.orderCount + ' orders; ' + f.lowStockCount + ' items low on stock',
    summary: 'GreenBasket took ' + f.totalRevenue + ' across ' + f.orderCount + ' orders on ' + f.reportDate +
      ', averaging ' + f.avgOrderValue + ' an order.' +
      (top ? ' ' + top.product + ' led sales at ' + top.revenue + '.' : ' No sales today.') +
      ' ' + f.lowStockCount + ' items are low on stock, ' + f.outOfStockCount + ' of them out of stock, and the reorder list totals ' + f.reorderTotalCost + '.',
    highlights: [
      top ? 'Top seller ' + top.product + ' at ' + top.revenue : 'No sales today',
      'Online led channels at ' + (f.byChannel.find(c => c.channel === 'online') || { revenue: 0 }).revenue,
      f.outOfStockCount + ' items out of stock'
    ],
    low_stock_callout: f.lowStock.length
      ? 'Order the out-of-stock items first. ' + f.lowStockNoSalesTodayCount + ' low-stock items had no sale today, so a sales-only report would have missed them.'
      : 'Nothing low on stock.',
    figures_used: [f.totalRevenue, f.orderCount, f.avgOrderValue, f.lowStockCount, f.outOfStockCount,
      f.reorderTotalCost].concat(top ? [top.revenue] : [])
      .concat([(f.byChannel.find(c => c.channel === 'online') || { revenue: 0 }).revenue])
      .concat([f.lowStockNoSalesTodayCount]),
    action: 'send_report', confidence: 0.9 };
  return { json: { candidates: [{ content: { parts: [{ text: JSON.stringify(reply) }] } }] } };
});"""

def gemini_bad_reply(kind):
    if kind == "not-json":
        return {"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]}
    if kind == "invented-figure":
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(
            {"headline": "Great day: sales hit 9999",
             "summary": "Sales were 9,999 today, far above the usual 8,252.",
             "highlights": ["Sales 9,999"], "low_stock_callout": "Order everything.",
             "figures_used": [9999, 8252], "action": "send_report", "confidence": 0.9})}]}}]}
    if kind == "wrong-action":
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(
            {"headline": "Steady day", "summary": "Sales were 8252 today.",
             "highlights": ["Top seller Basmati"], "low_stock_callout": "Order first.",
             "figures_used": [8252], "action": "needs_review", "confidence": 0.9})}]}}]}
    raise ValueError(kind)

RETRY = {"retryOnFail": True, "maxTries": 3, "waitBetweenTries": 1000,
         "onError": "continueErrorOutput"}

def main_transform(sales=None, inventory=None, log=None,
                   gemini_js=None, gemini_payload=None, fail_gmail=None,
                   gemini_url=None, keep_gemini=False):
    C = cfg()
    def t(n):
        name = n["name"]
        if name == "Set — Report Config":
            # The shipped Set node passes the trigger item through and adds
            # the config fields (includeOtherFields). The stub does the same.
            return passthrough(n, "return $input.all().map(it => ({ json: { ...it.json, " +
                               ", ".join(k + ": " + json.dumps(v) for k, v in C.items()) + " } }));")
        if name == "Read Sales Data":
            return seeded_rows(n, sales if sales is not None else [])
        if name == "Read Inventory":
            return seeded_rows(n, inventory if inventory is not None else [])
        if name == "Read Log":
            return seeded_rows(n, log if log is not None else [])
        if name == "HTTP Request — Draft Summary — Gemini":
            if keep_gemini:
                if gemini_url:
                    nn = copy.deepcopy(n)
                    nn["parameters"] = dict(nn["parameters"], url=gemini_url)
                    return nn
                return n
            if gemini_js:
                return passthrough(n, gemini_js)
            return passthrough(n, "return [{ json: " + json.dumps(gemini_payload) + " }];")
        if fail_gmail and name == fail_gmail:
            # throwing stub that carries the shipped Gmail node's own
            # retry/error settings, so the case tests the real config
            stub = passthrough(n, "throw new Error('SMTP connection refused (simulated send failure)');")
            stub.update(RETRY)
            return stub
        if n["type"] in ("n8n-nodes-base.googleSheets", "n8n-nodes-base.gmail"):
            return passthrough(n)
        return n
    return t

def show(label, rows, keys):
    if rows is None:
        print(f"  {label}: (node did not run)")
        return
    print(f"  {label}: {len(rows)} row(s)")
    for r in rows:
        print("   -", {k: r.get(k) for k in keys})

def main_cases():
    S = load_csv("sample-sales.csv")
    I = load_csv("sample-inventory.csv")
    print(f"  sample rows: {len(S)} sales, {len(I)} inventory")
    print("\n##### MAIN — import shipped files as-is")
    for p in (MAIN_SRC, ERR_SRC):
        rc, msg = cli_import(p)
        wf = json.load(open(p))
        print(f"  {os.path.basename(p)}: rc={rc} id={wid_for(wf['name'])} {msg[:100]}")

    def run(label, **kw):
        path = build(MAIN_SRC, label, {}, main_transform(**kw))
        return run_case(label, path)

    print("\n##### R1 report happy path (sample data, 2026-11-18)")
    rd = run("STUBRUN REPORTS R1 happy", sales=S, inventory=I, log=[],
             gemini_js=GEMINI_SOURCED_JS)
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        msg = out_all(rd, "Send Report Email")
        if msg:
            print("  email body first 6 lines:")
            for ln in msg[0].get("message", "").split("\n")[:6]:
                print("   |", ln)
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason", "Detail"))

    print("\n##### R2 duplicate (today's report already in the log)")
    sent = [{"Report Date": "2026-11-18", "Report Type": "daily", "Status": "Report sent",
             "Reason": "", "Detail": "Daily report", "Run Date": "2026-11-18"}]
    rd = run("STUBRUN REPORTS R2 duplicate", sales=S, inventory=I, log=sent,
             gemini_js=GEMINI_SOURCED_JS)
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        show("FALLBACK-EMAIL", out_all(rd, "Send Fallback Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R3 empty data (no sales, no inventory)")
    rd = run("STUBRUN REPORTS R3 empty", sales=[], inventory=[], log=[],
             gemini_js=GEMINI_SOURCED_JS)
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R4 no sales but inventory present (zero-sales day)")
    rd = run("STUBRUN REPORTS R4 no-sales", sales=[], inventory=I, log=[],
             gemini_js=GEMINI_SOURCED_JS)
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R5 invalid-only sales (4 bad rows), inventory valid")
    bad_sales = [r for r in S if r["order_id"] in ("ORD-9010", "ORD-9011", "ORD-9012", "ORD-9013")]
    rd = run("STUBRUN REPORTS R5 invalid-sales", sales=bad_sales, inventory=I, log=[],
             gemini_js=GEMINI_SOURCED_JS)
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R6 AI failure (stubbed Gemini error)")
    rd = run("STUBRUN REPORTS R6 ai-fail", sales=S, inventory=I, log=[],
             gemini_payload={"error": {"message": "API key not valid. Please pass a valid API key."}})
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        show("FALLBACK-EMAIL", out_all(rd, "Send Fallback Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R7a AI bad output — not JSON")
    rd = run("STUBRUN REPORTS R7a ai-bad-json", sales=S, inventory=I, log=[],
             gemini_payload=gemini_bad_reply("not-json"))
    if rd:
        show("FALLBACK-EMAIL", out_all(rd, "Send Fallback Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R7b AI bad output — invented figure 9999")
    rd = run("STUBRUN REPORTS R7b ai-invented", sales=S, inventory=I, log=[],
             gemini_payload=gemini_bad_reply("invented-figure"))
    if rd:
        show("FALLBACK-EMAIL", out_all(rd, "Send Fallback Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R7c AI bad output — wrong action")
    rd = run("STUBRUN REPORTS R7c ai-wrong-action", sales=S, inventory=I, log=[],
             gemini_payload=gemini_bad_reply("wrong-action"))
    if rd:
        show("FALLBACK-EMAIL", out_all(rd, "Send Fallback Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### R8 send failure — the Send Report Email Gmail stub throws (shipped retry/error config)")
    label = "STUBRUN REPORTS R8 send-fail"
    path = build(MAIN_SRC, label, {},
                 main_transform(sales=S, inventory=I, log=[], gemini_js=GEMINI_SOURCED_JS,
                                fail_gmail="Send Report Email"),
                 keep_error={"Send Report Email"})
    rd = run_case(label, path)
    if rd:
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status",))

    print("\n##### R9 off-date valid rows ignored silently — regression case for the isDate timezone defect")
    # Two VALID sales rows dated other than the report date (2026-11-18).
    # On the OLD isDate they were logged Invalid ('date is not
    # YYYY-MM-DD') under TZ=Asia/Kolkata. On the fixed code they must be
    # ignored silently: no Invalid log rows, report figures same as R1.
    extra = [
        {"order_id": "ORD-9101", "date": "2026-11-17", "sku": "SKU-101",
         "product": "Basmati Rice 5kg", "units": "3", "unit_price": "349.00",
         "channel": "in-store"},
        {"order_id": "ORD-9102", "date": "2026-11-19", "sku": "SKU-104",
         "product": "Sunflower Oil 1L", "units": "5", "unit_price": "165.00",
         "channel": "online"},
    ]
    rd = run("STUBRUN REPORTS R9 off-date", sales=S + extra, inventory=I,
             log=[], gemini_js=GEMINI_SOURCED_JS)
    if rd:
        rows = out_all(rd, "Append Log Rows") or []
        show("LOG-ROWS", rows, ("Status", "Reason", "Detail"))
        bad = [r for r in rows if "date is not YYYY-MM-DD" in str(r.get("Reason", ""))]
        print(f"  INVALID-DATE LOG ROWS: {len(bad)} (expected 0)")
        show("EMAIL", out_all(rd, "Send Report Email"), ("subject",))

    print("\n##### L1 LIVE Gemini node with the placeholder key (real HTTP node, 400 from Google)")
    label = "STUBRUN REPORTS L1 live-gemini-key"
    path = build(MAIN_SRC, label, {},
                 main_transform(sales=S, inventory=I, log=[], keep_gemini=True))
    rd = run_case(label, path)
    if rd:
        show("FALLBACK-EMAIL", out_all(rd, "Send Fallback Email"), ("subject",))
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

    print("\n##### L2 LIVE HTTP 500 — real Gemini node pointed at a local 500 server")
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    class Fail500(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.dumps({"error": "upstream exploded"}).encode()
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 8899), Fail500)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        label = "STUBRUN REPORTS L2 live-500"
        path = build(MAIN_SRC, label, {},
                     main_transform(sales=S, inventory=I, log=[], keep_gemini=True,
                                    gemini_url="http://127.0.0.1:8899/v1beta/models/gemini-3.5-flash-lite:generateContent"))
        rd = run_case(label, path)
        if rd:
            show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))
    finally:
        srv.shutdown()

    print("\n##### L3 LIVE fetch refused — real Gemini node, connection refused")
    label = "STUBRUN REPORTS L3 live-refused"
    path = build(MAIN_SRC, label, {},
                 main_transform(sales=S, inventory=I, log=[], keep_gemini=True,
                                gemini_url="http://127.0.0.1:9/v1beta/models/gemini-3.5-flash-lite:generateContent"))
    rd = run_case(label, path)
    if rd:
        show("LOG-ROWS", out_all(rd, "Append Log Rows"), ("Status", "Reason"))

def error_cases():
    print("\n##### E1 error handler with a seeded error (Gmail stubbed)")
    wf = copy.deepcopy(json.load(open(ERR_SRC)))
    wf["name"] = "STUBRUN REPORTS E1 error-handler"
    wf.get("settings", {}).pop("errorWorkflow", None)
    nodes = []
    for n in wf["nodes"]:
        if n["name"] == "Error Trigger":
            nodes.append({"id": "mt-1", "name": "Manual Trigger", "type": "n8n-nodes-base.manualTrigger",
                          "typeVersion": 1, "position": n.get("position", [0, 0]), "parameters": {}})
            nodes.append({"id": "seed-1", "name": "Seed Test Input", "type": "n8n-nodes-base.code",
                          "typeVersion": 2, "position": [220, 0],
                          "parameters": {"jsCode": "return [{ json: " + json.dumps(
                              {"workflow": {"name": "Auto Reports — Forethinq Labs"},
                               "message": "Test error: HTTP 500 from Gemini"}) + " }];"}})
        elif n["type"] == "n8n-nodes-base.gmail":
            nodes.append(passthrough(n))
        else:
            nodes.append(n)
    wf["nodes"] = nodes
    conns = wf["connections"]
    conns.pop("Error Trigger", None)
    conns["Manual Trigger"] = {"main": [[{"node": "Seed Test Input", "type": "main", "index": 0}]]}
    conns["Seed Test Input"] = {"main": [[{"node": "Format Error", "type": "main", "index": 0}]]}
    path = os.path.join(OUT, "variant.json")
    json.dump(wf, open(path, "w"))
    rd = run_case("STUBRUN REPORTS E1 error-handler", path)
    if rd:
        show("FORMAT-ERROR", out(rd, "Format Error"), ("workflow", "message"))
        print("  alert stub ran:", out(rd, "Send Error Alert — Gmail") is not None)

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("all", "main"):
        main_cases()
    if mode in ("all", "error"):
        error_cases()
    print("\nDone.")
