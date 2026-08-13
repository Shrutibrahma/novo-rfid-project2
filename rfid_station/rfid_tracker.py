"""
RFID Cycle Time Tracker — Vorne XL Style
STM32 + RC522 → USB Serial → This Dashboard

Usage:
  python rfid_tracker.py --port COM3          # live from STM32
  python rfid_tracker.py --port COM3 --key space   # live + spacebar as manual tap
  python rfid_tracker.py --demo               # simulated taps for testing
  python rfid_tracker.py --demo --demo-speed 3  # faster sim (tap every ~3s)
  python rfid_tracker.py --key space          # keyboard-only mode (no RFID)
"""

import sys, os, time, json, sqlite3, threading, argparse, random
from datetime import datetime, timedelta
from collections import deque
from flask import Flask, jsonify, render_template_string, request

parser = argparse.ArgumentParser(description="RFID Cycle Time Tracker")
parser.add_argument("--port", type=str, default=None, help="Serial port (e.g. COM3, /dev/ttyACM0)")
parser.add_argument("--baud", type=int, default=115200)
parser.add_argument("--demo", action="store_true", help="Run with simulated RFID taps")
parser.add_argument("--demo-speed", type=float, default=6.0, help="Avg seconds between demo taps")
parser.add_argument("--key", type=str, default=None,
                    help="Keyboard hotkey as manual tap (e.g. 'space', 'f1', 'enter'). Works alongside RFID.")
args = parser.parse_args()

DB_PATH = os.path.join(os.path.dirname(__file__), "rfid_cycles.db")

# ── Database ────────────────────────────────────────────────────────────────
def init_db():
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS taps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            card_uid TEXT,
            cycle_time REAL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_ts REAL NOT NULL,
            target_count INTEGER DEFAULT 0,
            duration_hrs REAL DEFAULT 2.0,
            label TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_taps_ts ON taps(ts);
    """)
    con.commit()
    con.close()

def db_exec(sql, params=()):
    con = sqlite3.connect(DB_PATH)
    con.execute(sql, params)
    con.commit()
    con.close()

def db_query(sql, params=()):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(sql, params).fetchall()
    con.close()
    return [dict(r) for r in rows]

# ── Session / Shift state ───────────────────────────────────────────────────
lock = threading.RLock()   # reentrant: demo_loop → record_tap both acquire this
session = {
    "active": False,
    "start_ts": 0,
    "duration_hrs": 2.0,
    "target_count": 0,
    "label": "",
}
taps = []          # list of {"ts": float, "uid": str, "cycle_time": float|None}
serial_connected = False
serial_error = ""

def start_session(duration_hrs, target_count, label=""):
    with lock:
        session["active"] = True
        session["start_ts"] = time.time()
        session["duration_hrs"] = duration_hrs
        session["target_count"] = target_count
        session["label"] = label
        taps.clear()
    db_exec("INSERT INTO sessions (start_ts, target_count, duration_hrs, label) VALUES (?,?,?,?)",
            (time.time(), target_count, duration_hrs, label))

def record_tap(uid):
    now = time.time()
    with lock:
        if not session["active"]:
            return
        cycle_time = None
        if taps:
            cycle_time = round(now - taps[-1]["ts"], 2)
        tap = {"ts": now, "uid": uid, "cycle_time": cycle_time}
        taps.append(tap)
    ct = cycle_time if cycle_time else 0
    db_exec("INSERT INTO taps (ts, card_uid, cycle_time) VALUES (?,?,?)", (now, uid, ct))

# ── Serial reader ───────────────────────────────────────────────────────────
def serial_loop():
    global serial_connected, serial_error
    import serial
    while True:
        try:
            print(f"[SERIAL] Opening {args.port} @ {args.baud}...")
            ser = serial.Serial(args.port, args.baud, timeout=1)
            serial_connected = True
            serial_error = ""
            print(f"[SERIAL] Connected to {args.port}")
            while True:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                if line.startswith("RFID:"):
                    parts = line.split(":")
                    if len(parts) >= 2:
                        uid = parts[1]
                        record_tap(uid)
                        print(f"[TAP] Card={uid} count={len(taps)}")
                elif line == "RFID_READY":
                    print("[SERIAL] STM32 RFID ready")
                elif line.startswith("HEARTBEAT:"):
                    pass  # alive signal
                else:
                    print(f"[SERIAL] {line}")
        except Exception as e:
            serial_connected = False
            serial_error = str(e)
            print(f"[SERIAL] Error: {e}. Retrying in 3s...")
            time.sleep(3)

# ── Demo mode (simulated taps) ──────────────────────────────────────────────
def demo_loop():
    global serial_connected, serial_error
    serial_connected = True
    serial_error = ""
    print(f"[DEMO] Simulating RFID taps every ~{args.demo_speed}s")
    demo_uid = "AABB1122"
    while True:
        jitter = random.gauss(args.demo_speed, args.demo_speed * 0.3)
        jitter = max(1.5, jitter)
        # Occasionally inject a slow cycle (yellow/red territory)
        if random.random() < 0.12:
            jitter = args.demo_speed * random.uniform(2.0, 4.0)  # way off → red
        elif random.random() < 0.15:
            jitter = args.demo_speed * random.uniform(1.3, 1.8)  # above avg → yellow
        time.sleep(jitter)
        with lock:
            if session["active"]:
                record_tap(demo_uid)
                ct = taps[-1]["cycle_time"] if taps and taps[-1]["cycle_time"] else "--"
                print(f"[DEMO TAP] #{len(taps)} cycle_time={ct}")

# ── Keyboard hotkey (manual tap) ────────────────────────────────────────────
def keyboard_loop():
    """Press --key (default: space) to manually register one cycle tap."""
    try:
        import keyboard as kb
    except ImportError:
        print("[KEYPAD] 'keyboard' library not installed. Run: pip install keyboard")
        return
    except Exception as e:
        print(f"[KEYPAD] Failed to load keyboard library: {e}")
        return

    hotkey = args.key.lower().strip()
    print(f"[KEYPAD] Manual tap key: '{hotkey}' — press it any time a cycle completes")

    _last_press = [0.0]  # debounce

    def on_press():
        now = time.time()
        if now - _last_press[0] < 1.0:   # 1-second debounce
            return
        _last_press[0] = now
        with lock:
            if not session["active"]:
                print("[KEYPAD] No active session — start one in the dashboard first")
                return
        record_tap("KEYPAD")
        with lock:
            ct = taps[-1]["cycle_time"] if taps and taps[-1]["cycle_time"] else "--"
        print(f"[KEYPAD] Manual tap #{len(taps)}  cycle_time={ct}s")

    try:
        kb.add_hotkey(hotkey, on_press)
    except Exception as e:
        print(f"[KEYPAD] Could not register hotkey '{hotkey}': {e}")
        print("[KEYPAD] On Windows, try running as Administrator for keyboard hotkeys.")
        return
    print(f"[KEYPAD] Listening for '{hotkey}' key...")
    kb.wait()   # blocks this thread forever

# ── Compute analytics ───────────────────────────────────────────────────────
def compute_stats():
    with lock:
        if not session["active"]:
            return {
                "active": False, "count": 0, "taps": [],
                "avg_ct": 0, "min_ct": 0, "max_ct": 0,
                "std_ct": 0, "yellow_threshold": 0, "red_threshold": 0,
            }
        tap_list = list(taps)
        s = dict(session)

    now = time.time()
    count = len(tap_list)
    elapsed = now - s["start_ts"]
    duration_sec = s["duration_hrs"] * 3600
    remaining = max(0, duration_sec - elapsed)
    progress = min(1.0, elapsed / duration_sec) if duration_sec > 0 else 0

    target_now = round(s["target_count"] * progress) if s["target_count"] > 0 else 0
    delta = count - target_now

    # Cycle times (skip first tap which has no cycle_time)
    cts = [t["cycle_time"] for t in tap_list if t["cycle_time"] is not None and t["cycle_time"] > 0]

    if cts:
        avg_ct = sum(cts) / len(cts)
        min_ct = min(cts)
        max_ct = max(cts)
        variance = sum((c - avg_ct) ** 2 for c in cts) / len(cts)
        std_ct = variance ** 0.5
    else:
        avg_ct = min_ct = max_ct = std_ct = 0

    # Thresholds: yellow = avg + 1 std, red = avg + 2 std
    yellow_threshold = avg_ct + std_ct if avg_ct > 0 else 0
    red_threshold = avg_ct + 2 * std_ct if avg_ct > 0 else 0

    # PPH
    pph = round(count / (elapsed / 3600), 1) if elapsed > 30 and count > 0 else 0

    # Efficiency
    efficiency = round((count / target_now) * 100, 1) if target_now > 0 else 0

    # Build tap data for chart (last 200 taps)
    chart_taps = []
    for i, t in enumerate(tap_list[-200:]):
        ct = t["cycle_time"]
        if ct is None:
            continue
        color = "green"
        if red_threshold > 0 and ct >= red_threshold:
            color = "red"
        elif yellow_threshold > 0 and ct >= yellow_threshold:
            color = "yellow"
        chart_taps.append({
            "n": i + 1 + max(0, len(tap_list) - 200),
            "ct": round(ct, 2),
            "color": color,
            "ts": datetime.fromtimestamp(t["ts"]).strftime("%H:%M:%S"),
        })

    return {
        "active": True,
        "count": count,
        "target_count": s["target_count"],
        "target_now": target_now,
        "delta": delta,
        "elapsed_sec": int(elapsed),
        "remaining_sec": int(remaining),
        "progress": round(progress * 100, 1),
        "duration_hrs": s["duration_hrs"],
        "shift_start": datetime.fromtimestamp(s["start_ts"]).strftime("%I:%M %p"),
        "shift_end": (datetime.fromtimestamp(s["start_ts"]) + timedelta(hours=s["duration_hrs"])).strftime("%I:%M %p"),
        "label": s["label"],
        "pph": pph,
        "efficiency": efficiency,

        "avg_ct": round(avg_ct, 2),
        "min_ct": round(min_ct, 2),
        "max_ct": round(max_ct, 2),
        "std_ct": round(std_ct, 2),
        "yellow_threshold": round(yellow_threshold, 2),
        "red_threshold": round(red_threshold, 2),

        "chart_taps": chart_taps,
        "last_ct": round(cts[-1], 2) if cts else 0,
    }


# ── Flask ───────────────────────────────────────────────────────────────────
app = Flask(__name__)

@app.route("/")
def index():
    return render_template_string(DASHBOARD_HTML)

@app.route("/api/live")
def api_live():
    stats = compute_stats()
    stats["ts"] = datetime.now().strftime("%H:%M:%S")
    stats["serial_connected"] = serial_connected
    stats["serial_error"] = serial_error
    stats["is_demo"] = args.demo
    return jsonify(stats)

@app.route("/api/session/start", methods=["POST"])
def api_session_start():
    body = request.get_json(force=True)
    dur = float(body.get("duration", 2))
    target = int(body.get("target", 0))
    label = body.get("label", "")
    start_session(dur, target, label)
    return jsonify({"ok": True})

@app.route("/api/history")
def api_history():
    rows = db_query("SELECT * FROM sessions ORDER BY start_ts DESC LIMIT 20")
    for r in rows:
        r["start_fmt"] = datetime.fromtimestamp(r["start_ts"]).strftime("%Y-%m-%d %I:%M %p")
    return jsonify(rows)


# ═════════════════════════════════════════════════════════════════════════════
# DASHBOARD HTML — Vorne XL style with cycle time chart
# ═════════════════════════════════════════════════════════════════════════════
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RFID Cycle Tracker — Smart Workstation</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#0a0a0f;--g:#22c55e;--r:#ef4444;--y:#eab308;--m:#6b7280;--w:#f0f0f0;--s:#141420;--s2:#1a1a2e;--b:#2a2a3a;--blue:#3b82f6;--cyan:#06b6d4}
body{background:var(--bg);color:var(--w);font-family:'Segoe UI',system-ui,sans-serif;min-height:100vh;display:flex;flex-direction:column}

/* Header */
.hdr{display:flex;justify-content:space-between;align-items:center;padding:10px 24px;border-bottom:1px solid var(--b);background:var(--s)}
.hdr-l{display:flex;align-items:center;gap:14px}
.brand{font-size:16px;font-weight:800;letter-spacing:-.5px}.brand span{color:var(--cyan)}
.tag{font-size:10px;color:var(--m);font-family:monospace;background:#1a1a2e;padding:3px 8px;border-radius:4px;border:1px solid var(--b)}
.hdr-r{display:flex;align-items:center;gap:14px}
.clk{font-family:monospace;font-size:14px;color:var(--m)}
.conn{font-size:10px;padding:3px 10px;border-radius:12px;display:flex;align-items:center;gap:5px}
.conn.on{color:var(--g);border:1px solid #166534}.conn.off{color:var(--r);border:1px solid #7f1d1d}
.conn-d{width:6px;height:6px;border-radius:50%;background:currentColor}

/* Status bar */
.sts-bar{padding:8px 24px;display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:600;background:var(--s2);border-bottom:1px solid var(--b)}

/* Shift info */
.shift-info{display:flex;justify-content:space-between;padding:6px 24px;background:var(--s);border-bottom:1px solid var(--b);font-size:12px;color:#8888aa}
.shift-info strong{color:var(--w)}

/* Progress */
.prog-wrap{padding:6px 24px;background:var(--s);border-bottom:1px solid var(--b)}
.prog-bar{height:6px;background:#333;border-radius:3px;overflow:hidden}
.prog-fill{height:100%;background:var(--cyan);transition:width .5s;border-radius:3px}
.prog-labels{display:flex;justify-content:space-between;font-size:10px;color:var(--m);margin-top:4px}

/* Big numbers */
.bigs{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;padding:20px 24px}
.big-half{text-align:center}
.big-num{font-size:clamp(48px,10vw,110px);font-weight:800;line-height:1;font-variant-numeric:tabular-nums}
.big-lbl{font-size:13px;color:var(--m);margin-top:6px;text-transform:uppercase;letter-spacing:.5px}
.big-sub{font-size:18px;font-weight:600;margin-top:4px;color:var(--m)}
.divider{width:1px;background:var(--b);align-self:stretch;margin:0 10px}
.delta{font-size:clamp(16px,2.5vw,24px);font-weight:700;padding:5px 14px;border-radius:8px;margin-top:8px;display:inline-block}
.delta.ahead{background:#14532d;color:var(--g)}.delta.behind{background:#450a0a;color:var(--r)}.delta.on-track{background:var(--s2);color:var(--blue)}

/* Metrics row */
.metrics{display:grid;grid-template-columns:repeat(5,1fr);border-top:1px solid var(--b);border-bottom:1px solid var(--b)}
.met{text-align:center;padding:14px 8px;border-right:1px solid var(--b)}
.met:last-child{border-right:none}
.met-v{font-size:clamp(18px,3vw,28px);font-weight:700;font-family:monospace}
.met-l{font-size:10px;color:var(--m);margin-top:3px;text-transform:uppercase;letter-spacing:.3px}

/* ── Cycle Time Chart ── */
.chart-wrap{flex:1;padding:16px 24px;display:flex;flex-direction:column;min-height:200px}
.chart-hdr{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
.chart-title{font-size:12px;font-weight:600;color:var(--m);text-transform:uppercase;letter-spacing:.5px}
.chart-legend{display:flex;gap:14px;font-size:10px;color:var(--m)}
.chart-legend span{display:flex;align-items:center;gap:4px}
.leg-dot{width:8px;height:8px;border-radius:2px}
.chart-area{flex:1;position:relative;background:var(--s);border:1px solid var(--b);border-radius:8px;overflow:hidden;min-height:180px}
canvas#ctChart{width:100%!important;height:100%!important;display:block}

/* Thresholds info */
.thresh-bar{display:flex;gap:20px;padding:8px 24px;background:var(--s);border-bottom:1px solid var(--b);font-size:11px;color:var(--m)}
.thresh-bar .tv{font-weight:700;font-family:monospace}
.thresh-bar .tg{color:var(--g)}.thresh-bar .ty{color:var(--y)}.thresh-bar .tr{color:var(--r)}

/* Setup row */
.setup{display:flex;justify-content:center;gap:12px;padding:12px 24px;border-top:1px solid var(--b);align-items:center;flex-wrap:wrap;background:var(--s)}
.setup label{font-size:11px;color:var(--m)}
.setup input{background:#1a1a2e;border:1px solid var(--b);color:var(--w);padding:5px 10px;border-radius:5px;width:90px;font-size:13px;font-family:monospace;text-align:center}
.setup input[type=text]{width:140px}
.btn{padding:8px 22px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer;border:none}
.btn-go{background:#1e3a5f;border:1px solid #2563eb;color:#93c5fd}
.btn-go:hover{background:#1e40af;color:white}
</style>
</head><body>

<div class="hdr">
  <div class="hdr-l">
    <div class="brand">RFID <span>Cycle Tracker</span></div>
    <div class="tag" id="modeTag">--</div>
  </div>
  <div class="hdr-r">
    <span class="clk" id="clk">--:--:--</span>
    <div class="conn off" id="conn"><div class="conn-d"></div><span id="connT">--</span></div>
  </div>
</div>

<div class="sts-bar" id="stsBar" style="color:var(--m)">
  <span id="stsT">WAITING</span>
  <span style="font-family:monospace;font-weight:400;font-size:12px" id="stsEl"></span>
</div>

<div class="shift-info">
  <span>Session: <strong id="shStart">--</strong> → <strong id="shEnd">--</strong></span>
  <span>Duration: <strong id="shDur">--</strong></span>
  <span>Remaining: <strong id="shRem">--</strong></span>
</div>

<div class="prog-wrap">
  <div class="prog-bar"><div class="prog-fill" id="progFill" style="width:0%"></div></div>
  <div class="prog-labels"><span>Start</span><span id="progPct">0%</span><span>End</span></div>
</div>

<div class="bigs">
  <div class="big-half">
    <div class="big-num" style="color:var(--m)" id="targetNow">—</div>
    <div class="big-lbl">Target (right now)</div>
    <div class="big-sub" id="targetEnd">Shift target: —</div>
  </div>
  <div class="divider"></div>
  <div class="big-half">
    <div class="big-num" id="actual">—</div>
    <div class="big-lbl">Cycles Completed</div>
    <div class="delta on-track" id="deltaB">—</div>
  </div>
</div>

<div class="metrics">
  <div class="met"><div class="met-v" id="effV">—</div><div class="met-l">Efficiency</div></div>
  <div class="met"><div class="met-v" id="pphV">—</div><div class="met-l">Cycles / Hour</div></div>
  <div class="met"><div class="met-v" id="avgCtV">—</div><div class="met-l">Avg Cycle Time</div></div>
  <div class="met"><div class="met-v" id="lastCtV">—</div><div class="met-l">Last Cycle</div></div>
  <div class="met"><div class="met-v" id="stdV">—</div><div class="met-l">Std Dev</div></div>
</div>

<div class="thresh-bar">
  <span>Avg: <span class="tv tg" id="thAvg">--</span>s</span>
  <span>Yellow (&gt;avg+1σ): <span class="tv ty" id="thYel">--</span>s</span>
  <span>Red (&gt;avg+2σ): <span class="tv tr" id="thRed">--</span>s</span>
  <span>Min: <span class="tv" id="thMin">--</span>s</span>
  <span>Max: <span class="tv" id="thMax">--</span>s</span>
</div>

<div class="chart-wrap">
  <div class="chart-hdr">
    <div class="chart-title">Cycle Time Per Tap</div>
    <div class="chart-legend">
      <span><div class="leg-dot" style="background:var(--g)"></div> Normal</span>
      <span><div class="leg-dot" style="background:var(--y)"></div> Above Avg (&gt;1σ)</span>
      <span><div class="leg-dot" style="background:var(--r)"></div> Way Off (&gt;2σ)</span>
      <span style="border-left:1px dashed var(--cyan);padding-left:8px;margin-left:4px"> — Avg line</span>
    </div>
  </div>
  <div class="chart-area">
    <canvas id="ctChart"></canvas>
  </div>
</div>

<div class="setup">
  <label>Duration (hrs):</label>
  <input type="number" id="inDur" value="2" step="0.5" min="0.5" max="12">
  <label>Target (cycles):</label>
  <input type="number" id="inTarget" value="100" step="1" min="1">
  <label>Label:</label>
  <input type="text" id="inLabel" value="" placeholder="e.g. Assembly Line 2">
  <button class="btn btn-go" onclick="startSession()">Start / Restart Session</button>
</div>

<script>
/* ── Helpers ─────────────────────────────── */
function fmt(s){if(s<0)s=0;const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),ss=Math.floor(s%60);return h+':'+String(m).padStart(2,'0')+':'+String(ss).padStart(2,'0')}
function txt(id,v){const e=document.getElementById(id);if(e)e.textContent=v}

/* ── Chart state ─────────────────────────── */
const canvas=document.getElementById('ctChart');
const ctx=canvas.getContext('2d');
let chartData=[];
let avgLine=0, yellowLine=0, redLine=0;

function drawChart(){
  const dpr=window.devicePixelRatio||1;
  const rect=canvas.parentElement.getBoundingClientRect();
  canvas.width=rect.width*dpr;
  canvas.height=rect.height*dpr;
  ctx.scale(dpr,dpr);
  const W=rect.width, H=rect.height;

  ctx.clearRect(0,0,W,H);

  if(!chartData.length){
    ctx.fillStyle='#444';ctx.font='14px system-ui';ctx.textAlign='center';
    ctx.fillText('Waiting for cycle data...',W/2,H/2);
    return;
  }

  const pad={t:20,r:16,b:30,l:56};
  const cw=W-pad.l-pad.r, ch=H-pad.t-pad.b;

  // Y range
  const maxCt=Math.max(...chartData.map(d=>d.ct), redLine*1.1)||10;
  const yScale=ch/maxCt;

  // X positions
  const n=chartData.length;
  const barW=Math.max(2, Math.min(24, (cw-n)/ n));
  const gap=Math.max(1, (cw-n*barW)/(n+1));

  // Grid lines
  ctx.strokeStyle='#222';ctx.lineWidth=0.5;
  for(let i=0;i<=5;i++){
    const y=pad.t+ch-ch*(i/5);
    ctx.beginPath();ctx.moveTo(pad.l,y);ctx.lineTo(W-pad.r,y);ctx.stroke();
    ctx.fillStyle='#555';ctx.font='10px monospace';ctx.textAlign='right';
    ctx.fillText((maxCt*i/5).toFixed(1)+'s',pad.l-6,y+3);
  }

  // Avg line (dashed cyan)
  if(avgLine>0){
    const ay=pad.t+ch-avgLine*yScale;
    ctx.strokeStyle='rgba(6,182,212,0.6)';ctx.lineWidth=1.5;ctx.setLineDash([6,4]);
    ctx.beginPath();ctx.moveTo(pad.l,ay);ctx.lineTo(W-pad.r,ay);ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle='rgba(6,182,212,0.8)';ctx.font='9px monospace';ctx.textAlign='left';
    ctx.fillText('AVG '+avgLine.toFixed(1)+'s',pad.l+4,ay-4);
  }

  // Yellow threshold line
  if(yellowLine>0){
    const yy=pad.t+ch-yellowLine*yScale;
    ctx.strokeStyle='rgba(234,179,8,0.3)';ctx.lineWidth=1;ctx.setLineDash([4,4]);
    ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(W-pad.r,yy);ctx.stroke();
    ctx.setLineDash([]);
  }

  // Red threshold line
  if(redLine>0){
    const ry=pad.t+ch-redLine*yScale;
    ctx.strokeStyle='rgba(239,68,68,0.3)';ctx.lineWidth=1;ctx.setLineDash([4,4]);
    ctx.beginPath();ctx.moveTo(pad.l,ry);ctx.lineTo(W-pad.r,ry);ctx.stroke();
    ctx.setLineDash([]);
  }

  // Bars
  const colors={green:'#22c55e',yellow:'#eab308',red:'#ef4444'};
  for(let i=0;i<n;i++){
    const d=chartData[i];
    const x=pad.l+gap+(barW+gap)*i;
    const bh=d.ct*yScale;
    const y=pad.t+ch-bh;
    ctx.fillStyle=colors[d.color]||colors.green;
    ctx.fillRect(x,y,barW,bh);

    // Cycle number label (every few bars)
    if(n<=40||(i%Math.ceil(n/30)===0)||i===n-1){
      ctx.fillStyle='#555';ctx.font='9px monospace';ctx.textAlign='center';
      ctx.fillText('#'+d.n,x+barW/2,H-pad.b+12);
    }
  }

  // Hover tooltip area (future enhancement)
}

/* ── Poll loop ──────────────────────────── */
async function poll(){
  try{
    const r=await fetch('/api/live');const d=await r.json();
    txt('clk',d.ts);

    // Connection
    const c=document.getElementById('conn');
    c.className='conn '+(d.serial_connected?'on':'off');
    txt('connT',d.serial_connected?(d.is_demo?'DEMO':'LIVE'):'DISCONNECTED');
    txt('modeTag',d.is_demo?'DEMO MODE':'LIVE');

    if(d.active){
      // Status bar
      const sb=document.getElementById('stsBar');
      sb.style.color=d.count>0?'var(--g)':'var(--cyan)';
      txt('stsT',d.count>0?'TRACKING — '+d.count+' cycles':'SESSION ACTIVE — waiting for first tap');
      txt('stsEl',fmt(d.elapsed_sec));

      // Shift info
      txt('shStart',d.shift_start);txt('shEnd',d.shift_end);
      txt('shDur',d.duration_hrs+'h');txt('shRem',fmt(d.remaining_sec));

      // Progress
      document.getElementById('progFill').style.width=d.progress+'%';
      txt('progPct',d.progress+'%');

      // Big numbers
      txt('targetNow',d.target_now.toLocaleString());
      txt('targetEnd','Shift target: '+d.target_count.toLocaleString());
      txt('actual',d.count.toLocaleString());

      // Delta
      const db=document.getElementById('deltaB');
      if(d.delta>0){db.textContent='+'+d.delta+' ahead';db.className='delta ahead'}
      else if(d.delta<0){db.textContent=d.delta+' behind';db.className='delta behind'}
      else{db.textContent='On track';db.className='delta on-track'}

      // Metrics
      const ef=document.getElementById('effV');
      ef.textContent=d.efficiency+'%';
      ef.style.color=d.efficiency>=100?'var(--g)':d.efficiency>=85?'var(--y)':'var(--r)';
      txt('pphV',d.pph);
      txt('avgCtV',d.avg_ct?d.avg_ct+'s':'--');
      const lc=document.getElementById('lastCtV');
      if(d.last_ct>0){
        lc.textContent=d.last_ct+'s';
        lc.style.color=d.last_ct>=d.red_threshold&&d.red_threshold>0?'var(--r)':
                       d.last_ct>=d.yellow_threshold&&d.yellow_threshold>0?'var(--y)':'var(--g)';
      }else{lc.textContent='--';lc.style.color='var(--m)'}
      txt('stdV',d.std_ct?'±'+d.std_ct+'s':'--');

      // Thresholds
      txt('thAvg',d.avg_ct||'--');
      txt('thYel',d.yellow_threshold||'--');
      txt('thRed',d.red_threshold||'--');
      txt('thMin',d.min_ct||'--');
      txt('thMax',d.max_ct||'--');

      // Chart data
      chartData=d.chart_taps||[];
      avgLine=d.avg_ct||0;
      yellowLine=d.yellow_threshold||0;
      redLine=d.red_threshold||0;
      drawChart();

    }else{
      const sb=document.getElementById('stsBar');
      sb.style.color='var(--m)';
      txt('stsT','NO ACTIVE SESSION');txt('stsEl','');
      txt('shStart','--');txt('shEnd','--');txt('shDur','--');txt('shRem','--');
      document.getElementById('progFill').style.width='0%';txt('progPct','0%');
      txt('targetNow','--');txt('targetEnd','Click Start Session');
      txt('actual','--');
      const db=document.getElementById('deltaB');db.textContent='--';db.className='delta on-track';
      txt('effV','--');txt('pphV','--');txt('avgCtV','--');txt('lastCtV','--');txt('stdV','--');
      txt('thAvg','--');txt('thYel','--');txt('thRed','--');txt('thMin','--');txt('thMax','--');
      chartData=[];drawChart();
    }
  }catch(e){console.error(e)}
}

async function startSession(){
  const dur=parseFloat(document.getElementById('inDur').value)||2;
  const target=parseInt(document.getElementById('inTarget').value)||0;
  const label=document.getElementById('inLabel').value;
  if(target<1){alert('Enter a target > 0');return}
  if(!confirm('Start new session?\\nDuration: '+dur+'h\\nTarget: '+target+' cycles'+(label?' ('+label+')':'')))return;
  await fetch('/api/session/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({duration:dur,target:target,label:label})});
}

window.addEventListener('resize',()=>{if(chartData.length)drawChart()});
setInterval(poll,1000);poll();
</script>
</body></html>"""


# ── Main ────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 56)
    print("  RFID Cycle Time Tracker — Smart Workstation")
    print("=" * 56)
    init_db()

    if args.demo:
        print("[MODE] Demo — simulated RFID taps")
        threading.Thread(target=demo_loop, daemon=True).start()
    elif args.port:
        print(f"[MODE] Live — serial port {args.port}")
        threading.Thread(target=serial_loop, daemon=True).start()
    else:
        print("[WARN] No --port or --demo specified. Dashboard will run but no data will come in.")
        print("       Use: python rfid_tracker.py --demo")
        print("       Or:  python rfid_tracker.py --port COM3")

    if args.key:
        print(f"[KEYPAD] Starting keyboard tap listener on '{args.key}'")
        threading.Thread(target=keyboard_loop, daemon=True).start()

    print(f"[HTTP] http://localhost:5001")
    print("=" * 56)

    import webbrowser
    threading.Timer(1.5, lambda: webbrowser.open("http://localhost:5001")).start()
    app.run(host="0.0.0.0", port=5001, debug=False, use_reloader=False)
