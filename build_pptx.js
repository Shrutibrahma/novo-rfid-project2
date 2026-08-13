const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in

// Colors
const NAVY  = "0A2463";
const SKY   = "3D9BE9";
const WHITE = "FFFFFF";
const OFF   = "F8F9FB";
const DARK  = "1C1C2E";
const GRAY  = "5A6474";
const LGRAY = "DEE3EA";
const GREEN = "15803D";
const RED   = "B91C1C";

const F = "Calibri";

// ── shared header bar ─────────────────────────────────────────────────────────
function header(s, title) {
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 0.65,
    fill: { color: NAVY }, line: { color: NAVY }
  });
  s.addText(title, {
    x: 0.35, y: 0, w: 9.3, h: 0.65,
    fontFace: F, fontSize: 20, bold: true, color: WHITE,
    valign: "middle", margin: 0
  });
}

// ── image placeholder ─────────────────────────────────────────────────────────
function imgBox(s, x, y, w, h, label) {
  s.addShape(pres.shapes.RECTANGLE, {
    x, y, w, h,
    fill: { color: "EBF1FB" },
    line: { color: SKY, pt: 1.5, dashType: "dash" }
  });
  s.addText("[ " + label + " ]", {
    x, y, w, h,
    fontFace: F, fontSize: 12, color: SKY, italic: true,
    align: "center", valign: "middle", margin: 0
  });
}

// ── bullet helper ─────────────────────────────────────────────────────────────
// items = array of strings  |  sub-items = { text, indent: true }
function bullets(s, x, y, w, h, items, size = 13) {
  const runs = [];
  items.forEach((item, i) => {
    const isObj = typeof item === "object";
    const txt   = isObj ? item.text : item;
    const sub   = isObj && item.sub;
    runs.push({
      text: txt,
      options: {
        bullet: sub ? { indent: 27 } : true,
        fontSize: sub ? size - 1.5 : size,
        color: sub ? GRAY : DARK,
        bold: false,
        breakLine: i < items.length - 1
      }
    });
  });
  s.addText(runs, { x, y, w, h, fontFace: F, valign: "top", margin: 0 });
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 1 — TITLE
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: NAVY };

  s.addText("MCC Production Intelligence Dashboard", {
    x: 0.5, y: 1.4, w: 9, h: 1.6,
    fontFace: F, fontSize: 38, bold: true, color: WHITE,
    valign: "top", margin: 0
  });

  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.5, y: 3.15, w: 4.5, h: 0.05,
    fill: { color: SKY }, line: { color: SKY }
  });

  s.addText("Intern Update  —  Shrut Brahma", {
    x: 0.5, y: 3.3, w: 9, h: 0.45,
    fontFace: F, fontSize: 17, color: "9BBFDF", margin: 0
  });

  s.addText("Novo Precision   |   iAutomation CP19-0304   |   May 2026", {
    x: 0.5, y: 4.9, w: 9, h: 0.35,
    fontFace: F, fontSize: 11, color: "5B7A9A", margin: 0
  });
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 2 — PROJECT GOALS
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Project Goals");

  bullets(s, 0.5, 0.82, 9, 4.5, [
    "Build a live production dashboard for the 7-station rotary indexer (CP19-0304)",
    { text: "Machine: B&R PLC controlled via OPC-UA at 192.168.150.2:4840", sub: true },
    "Connect directly to the PLC — no manual data entry, no spreadsheets",
    { text: "25 OPC-UA nodes polled every 1 second", sub: true },
    "Give operators real-time shift visibility",
    { text: "Live machine status · parts made vs. target · efficiency · downtime", sub: true },
    "Log every data point to a local database for trend analysis",
    { text: "SQLite historian — snapshots, cycle records, alarm events", sub: true },
    "Add ML-based anomaly detection and shift forecasting on top of the live data",
  ], 13.5);
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 3 — CURRENT CONDITION  (left: bullets, right: image placeholder)
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Summary of Current Condition");

  // sub-header labels
  s.addText("Before", {
    x: 0.5, y: 0.75, w: 4.5, h: 0.32,
    fontFace: F, fontSize: 12, bold: true, color: RED, margin: 0
  });

  bullets(s, 0.5, 1.10, 4.4, 4.2, [
    "No real-time visibility into machine status",
    "Part counts tracked manually on paper",
    "No way to know if shift was ahead or behind",
    "Downtime was never measured or recorded",
    "Machine errors disappeared with no log",
    "No data on individual station performance",
    "Zero historical data to analyze or report on",
  ], 12.5);

  // divider
  s.addShape(pres.shapes.LINE, {
    x: 5.05, y: 0.75, w: 0, h: 4.55,
    line: { color: LGRAY, width: 1 }
  });

  s.addText("Machine / Dashboard screenshot", {
    x: 5.2, y: 0.75, w: 4.55, h: 0.32,
    fontFace: F, fontSize: 12, bold: true, color: SKY, margin: 0
  });

  imgBox(s, 5.2, 1.10, 4.55, 4.2, "Add screenshot of machine or dashboard here");
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 4 — PROBLEMS
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Summary of Problems");

  const problems = [
    {
      n: "1", head: "OPC-UA node paths were completely undocumented",
      body: [
        "The B&R PLC had no published node map",
        "Had to write browse_plc.py + browse_deep.py to scan the live address space",
        "Found and verified all 25 variable paths manually",
      ]
    },
    {
      n: "2", head: "PLC was offline most of development",
      body: [
        "Machine unavailable = no way to test any code changes",
        "Built a full Demo Mode to simulate realistic PLC data offline",
        "Included drift, random faults, and state changes",
      ]
    },
    {
      n: "3", head: "Raw part count is not useful for a shift",
      body: [
        "PLC stores a lifetime cumulative total — not shift-relative",
        "Built a snapshot system: capture count at shift start",
        "All metrics calculated as delta from that snapshot",
      ]
    },
    {
      n: "4", head: "No way to see machine stops or errors",
      body: [
        "Status code alone doesn't tell you what happened during the shift",
        "Added a color-coded progress strip (green / yellow / red per time unit)",
        "Added an andon event log capturing every pause, error, and reconnect",
      ]
    },
  ];

  problems.forEach((p, i) => {
    const col = i % 2;
    const row = Math.floor(i / 2);
    const x = 0.35 + col * 4.95;
    const y = 0.82 + row * 2.35;

    // problem number + heading
    s.addText(p.n + ".  " + p.head, {
      x, y, w: 4.6, h: 0.44,
      fontFace: F, fontSize: 12.5, bold: true, color: NAVY,
      valign: "top", margin: 0
    });
    // thin rule
    s.addShape(pres.shapes.LINE, {
      x, y: y + 0.46, w: 4.3, h: 0,
      line: { color: LGRAY, width: 1 }
    });
    // bullet points
    const runs = p.body.map((b, bi) => ({
      text: b,
      options: { bullet: true, breakLine: bi < p.body.length - 1 }
    }));
    s.addText(runs, {
      x, y: y + 0.56, w: 4.6, h: 1.60,
      fontFace: F, fontSize: 11.5, color: DARK,
      valign: "top", margin: 0
    });
  });
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 5 — TARGET CONDITION / SOLUTION  (right side: image placeholder)
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Target Condition / Planned Solution");

  s.addText("What I built:", {
    x: 0.5, y: 0.78, w: 4.5, h: 0.30,
    fontFace: F, fontSize: 12, bold: true, color: NAVY, margin: 0
  });

  bullets(s, 0.5, 1.12, 4.4, 4.15, [
    "novo_intelligence.py — single Python app, ~1000 lines",
    { text: "Flask web server + OPC-UA polling + SQLite + ML all in one file", sub: true },
    "OPC-UA layer reads 25 nodes every second via asyncua",
    { text: "Machine status, part counts, all 7 station states, PSI, vision pass/fail", sub: true },
    "Scoreboard page — live shift KPIs",
    { text: "Target vs Actual · Delta · Efficiency % · PPH · Cycle Time · Downtime", sub: true },
    "Station detail page — one card per station",
    { text: "State + part-present indicator for each of the 7 stations", sub: true },
    "ML engine runs every 10 cycles",
    { text: "Anomaly detection · failure prediction · Monte Carlo shift forecast · MTBF", sub: true },
  ], 12.5);

  // divider
  s.addShape(pres.shapes.LINE, {
    x: 5.05, y: 0.75, w: 0, h: 4.55,
    line: { color: LGRAY, width: 1 }
  });

  s.addText("Dashboard screenshot", {
    x: 5.2, y: 0.75, w: 4.55, h: 0.32,
    fontFace: F, fontSize: 12, bold: true, color: SKY, margin: 0
  });

  imgBox(s, 5.2, 1.10, 4.55, 4.2, "Add dashboard screenshot here");
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 6 — EXPECTED IMPACT
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Expected Impact");

  bullets(s, 0.5, 0.82, 9, 4.6, [
    "Operators see live shift status — no more guessing or manual tallying",
    { text: "Machine state, parts made, and whether they are ahead or behind target is visible every second", sub: true },
    "Every second of downtime is now captured and measurable",
    { text: "IDLE, PAUSED, and ERROR time are all logged automatically from shift start", sub: true },
    "Quality defects can be predicted before they happen",
    { text: "PSI levels, vision pass rates, and flow data feed the ML model — anomalies flagged early", sub: true },
    "Historical data exists for the first time",
    { text: "SQLite historian stores every cycle — enables trend reports, SPC, and future MES integration", sub: true },
    "Infrastructure is ready to connect to Power BI or any enterprise system",
    { text: "REST API endpoints serve all live data — plug anything in without changing the dashboard", sub: true },
  ], 13);
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 7 — IMPLEMENTATION PLAN & TIMING
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Implementation Plan & Timing");

  const rows = [
    ["Days 1–2", "Read B&R project files",        "Global.var, Stations.typ, OpcUaMap.uad — mapped every PLC variable"],
    ["Day 3",    "OPC-UA node discovery",          "Wrote browse_plc.py + browse_deep.py; found all 25 node paths on live PLC"],
    ["Day 4",    "OPC-UA polling engine",          "asyncua client in novo_intelligence.py — reads all nodes every 1 second"],
    ["Day 5",    "SQLite + Flask skeleton",        "Created historian schema (snapshots, cycles, andon_events) + route stubs"],
    ["Days 6–7", "Scoreboard UI + shift tracker",  "Big-number KPIs, pro-rated live target, efficiency, downtime, progress strip"],
    ["Day 8",    "Station detail page",            "7 station cards — live state + part-present from OPC-UA"],
    ["Day 9",    "ML engine",                      "Anomaly detection, failure prediction (sklearn), Monte Carlo forecast"],
    ["Day 10",   "Demo mode + docs + polish",      "Offline simulator, INSTRUCTIONS.txt, AGENT_BRIEFING.md, floor testing"],
  ];

  // header row
  const hdrY = 0.76;
  [[0.35, 1.1, "Day"], [1.55, 2.0, "Task"], [3.65, 6.0, "What I did"]].forEach(([x, w, lbl]) => {
    s.addText(lbl, {
      x, y: hdrY, w, h: 0.30,
      fontFace: F, fontSize: 11, bold: true, color: NAVY,
      valign: "middle", margin: 0
    });
  });
  s.addShape(pres.shapes.LINE, {
    x: 0.35, y: hdrY + 0.30, w: 9.3, h: 0,
    line: { color: NAVY, width: 1 }
  });

  rows.forEach(([day, task, what], i) => {
    const y = 1.10 + i * 0.555;
    if (i % 2 === 1) {
      s.addShape(pres.shapes.RECTANGLE, {
        x: 0.35, y, w: 9.3, h: 0.52,
        fill: { color: "EDF2F8" }, line: { color: "EDF2F8" }
      });
    }
    s.addText(day, { x: 0.40, y, w: 1.1, h: 0.52, fontFace: F, fontSize: 11, bold: true, color: SKY, valign: "middle", margin: 0 });
    s.addText(task, { x: 1.56, y, w: 2.0, h: 0.52, fontFace: F, fontSize: 11.5, bold: true, color: DARK, valign: "middle", margin: 0 });
    s.addText(what, { x: 3.66, y, w: 5.88, h: 0.52, fontFace: F, fontSize: 11, color: GRAY, valign: "middle", margin: 0 });
    s.addText("✔", { x: 9.54, y, w: 0.28, h: 0.52, fontFace: F, fontSize: 13, bold: true, color: GREEN, align: "center", valign: "middle", margin: 0 });
  });

  // bottom rule + status
  s.addShape(pres.shapes.LINE, {
    x: 0.35, y: 5.53, w: 9.3, h: 0,
    line: { color: LGRAY, width: 1 }
  });
  s.addText("Status:  COMPLETE — Dashboard deployed and running live on the factory floor", {
    x: 0.35, y: 5.56, w: 9.3, h: 0.28,
    fontFace: F, fontSize: 11, bold: true, color: GREEN, margin: 0
  });
}

// ═════════════════════════════════════════════════════════════════════════════
// SLIDE 8 — KEY LEARNINGS
// ═════════════════════════════════════════════════════════════════════════════
{
  const s = pres.addSlide();
  s.background = { color: OFF };
  header(s, "Key Learnings");

  bullets(s, 0.5, 0.82, 9, 4.6, [
    "Always browse the live PLC — never trust the documentation",
    { text: "AlarmMgr, cycletime, AutoState did not exist on this machine. browse_deep.py was the only way to know.", sub: true },
    "Build an offline demo mode before anything else",
    { text: "PLC unavailability would have killed the whole two weeks without it", sub: true },
    "Show relative numbers, not raw totals",
    { text: "Snapshot at shift start + delta from there. The lifetime part counter means nothing to an operator.", sub: true },
    "Industrial UX needs big numbers and high contrast",
    { text: "Operators glance at the screen wearing gloves — not using a mouse. Huge text, minimal clicks.", sub: true },
    "SQLite is more than enough for a 1-second historian",
    { text: "Zero config, zero maintenance, queryable, survives restarts. No need for anything heavier.", sub: true },
    "ML models need a cold-start grace period",
    { text: "Logistic regression needs ≥ 10 cycles. Show '--' until then — never show 0% or an error to operators.", sub: true },
  ], 13);
}

// ── write file ────────────────────────────────────────────────────────────────
pres.writeFile({ fileName: "C:\\Users\\shrut\\Downloads\\novo\\novo\\novo\\Novo_Intern_Review_v2.pptx" })
  .then(() => console.log("Done: Novo_Intern_Review.pptx"))
  .catch(e => { console.error(e); process.exit(1); });
