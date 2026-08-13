"""
NOVO PRECISION — MCC Production Dashboard
Flask + OPC-UA live reader · B&R PLC @ opc.tcp://192.168.150.2:4840
CP19-0304
"""

import sys, os, time, json, sqlite3, threading, argparse
from datetime import datetime, timedelta
from collections import deque
from flask import Flask, jsonify, render_template_string, request

parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true")
parser.add_argument("--demo", action="store_true", help="Simulate PLC data (no OPC-UA needed)")
args = parser.parse_args()

PLC_URL       = "opc.tcp://192.168.150.2:4840"
DB_PATH       = os.path.join(os.path.dirname(__file__), "novo_historian.db")
POLL_INTERVAL = 1.0

NODES = {
    # MM (Machine Manager) — verified by browse_deep.py
    "mm_status":         "ns=6;s=::AsGlobalPV:MM.Data.Status",
    "part_count":        "ns=6;s=::AsGlobalPV:MM.Data.TotalPartCount",
    "batch_part_count":  "ns=6;s=::AsGlobalPV:MM.Data.BatchPartCount",
    "batch_count":       "ns=6;s=::AsGlobalPV:MM.Data.BatchCount",
    "index_speed":       "ns=6;s=::AsGlobalPV:SystemSettings.Parameters.IndexSpeed",
    # Stations — .State and .Inputs.PartPresent
    "st1_state":         "ns=6;s=::AsGlobalPV:Station.Loading.State",
    "st1_part":          "ns=6;s=::AsGlobalPV:Station.Loading.Inputs.PartPresent",
    "st2_state":         "ns=6;s=::AsGlobalPV:Station.Positioning.State",
    "st2_part":          "ns=6;s=::AsGlobalPV:Station.Positioning.Inputs.PartPresent",
    "st3_state":         "ns=6;s=::AsGlobalPV:Station.VisionTest.State",
    "st3_part":          "ns=6;s=::AsGlobalPV:Station.VisionTest.Inputs.PartPresent",
    "st3_pass":          "ns=6;s=::AsGlobalPV:Station.VisionTest.Inputs.Pass",
    "st3_fail":          "ns=6;s=::AsGlobalPV:Station.VisionTest.Inputs.Fail",
    "st4_part":          "ns=6;s=::AsGlobalPV:Station.PressureTest.Inputs.PartPresent",
    "st4_psi":           "ns=6;s=::AsGlobalPV:Station.PressureTest.Inputs.PSILevel",
    "st5_state":         "ns=6;s=::AsGlobalPV:Station.PreLaser.State",
    "st5_part":          "ns=6;s=::AsGlobalPV:Station.PreLaser.Inputs.PartPresent",
    "st6_state":         "ns=6;s=::AsGlobalPV:Station.Laser.State",
    "st6_part":          "ns=6;s=::AsGlobalPV:Station.Laser.Inputs.PartPresent",
    "st6_ready":         "ns=6;s=::AsGlobalPV:Station.Laser.Inputs.Ready",
    "st6_pass":          "ns=6;s=::AsGlobalPV:Station.Laser.Inputs.Pass",
    "st6_fail":          "ns=6;s=::AsGlobalPV:Station.Laser.Inputs.Fail",
    "st6_complete":      "ns=6;s=::AsGlobalPV:Station.Laser.Inputs.Complete",
    "st7_state":         "ns=6;s=::AsGlobalPV:Station.PostLaser.State",
    "st7_part":          "ns=6;s=::AsGlobalPV:Station.PostLaser.Inputs.PartPresent",
}

STATUS_MAP = {0: "IDLE", 1: "RUNNING", 2: "PAUSED", 3: "ERROR", 4: "END OF JOB"}
STATION_STATE_MAP = {0: "IDLE", 1: "ACTIVE", 2: "DONE", 3: "ERROR"}

# ── DB ───────────────────────────────────────────────────────────────────────
def init_db():
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL, auto_state INTEGER, part_count INTEGER,
            batch_count INTEGER, cycle_time REAL
        );
        CREATE TABLE IF NOT EXISTS andon_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL, event TEXT, detail TEXT, level TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_snap_ts ON snapshots(ts);
    """)
    con.commit(); con.close()

def db_insert(d):
    ms = d.get("mm_status")
    if ms is None: ms = -1
    con = sqlite3.connect(DB_PATH)
    con.execute("INSERT INTO snapshots (ts,auto_state,part_count,batch_count,cycle_time) VALUES (?,?,?,?,?)",
        (time.time(), ms, d.get("part_count") or 0, d.get("batch_count") or 0, 0))
    con.commit(); con.close()

def db_log(event, detail, level="INFO"):
    con = sqlite3.connect(DB_PATH)
    con.execute("INSERT INTO andon_events (ts,event,detail,level) VALUES (?,?,?,?)",
                (time.time(), event, detail, level))
    con.commit(); con.close()

def db_query(sql, params=()):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(sql, params).fetchall()
    con.close()
    return [dict(r) for r in rows]

# ── Shift state ──────────────────────────────────────────────────────────────
shift_lock = threading.Lock()
shift = {
    "active": False,
    "start_ts": 0,
    "duration_hrs": 2.0,
    "target_parts": 0,
    "start_part_count": 0,
}

def start_shift(duration_hrs, target_parts, current_parts):
    with shift_lock:
        shift["active"] = True
        shift["start_ts"] = time.time()
        shift["duration_hrs"] = duration_hrs
        shift["target_parts"] = target_parts
        shift["start_part_count"] = current_parts
    reset_stop_tracker()
    db_log("SHIFT START",
           f"Duration: {duration_hrs}h, Target: {target_parts}, Parts at start: {current_parts}")

# ── Shared state ─────────────────────────────────────────────────────────────
state_lock = threading.Lock()
live_data = {}
opc_connected = False
opc_error = ""

# ── Pause/Stop tracker ──────────────────────────────────────────────────────
# Detects stops from 3 signals:
#   1. MM.Data.Status changing away from RUNNING
#   2. Station fail signals (Vision st3_fail, Laser st6_fail)
#   3. Any station state going to ERROR (3)
# All fields below are guarded by stop_log_lock.
_tracker = {
    "prev_status": None,
    "stop_start_ts": None,
    "prev_st3_fail": False,
    "prev_st6_fail": False,
    "prev_station_errors": set(),
}
stop_log = []
stop_log_lock = threading.Lock()

STATION_NAMES = {
    "st1": "Loading", "st2": "Positioning", "st3": "Vision Test",
    "st4": "Pressure Test", "st5": "Pre-Laser", "st6": "Laser", "st7": "Post-Laser",
}

def reset_stop_tracker():
    with stop_log_lock:
        stop_log.clear()
        _tracker["prev_status"] = None
        _tracker["stop_start_ts"] = None
        _tracker["prev_st3_fail"] = False
        _tracker["prev_st6_fail"] = False
        _tracker["prev_station_errors"] = set()

def _open_stop(reason, level="WARN"):
    now = time.time()
    _tracker["stop_start_ts"] = now
    stop_log.append({
        "start_ts": now, "end_ts": None, "duration_sec": 0,
        "from_state": "RUNNING", "to_state": reason,
    })
    db_log("MACHINE STOPPED", reason, level)

def _close_stop(reason="RESUMED"):
    now = time.time()
    dur = round(now - _tracker["stop_start_ts"], 1) if _tracker["stop_start_ts"] else 0
    if stop_log and stop_log[-1]["end_ts"] is None:
        stop_log[-1]["end_ts"] = now
        stop_log[-1]["duration_sec"] = dur
    _tracker["stop_start_ts"] = None
    db_log("MACHINE RESUMED", f"{reason} (stopped {dur}s)", "INFO")

def _has_open_stop():
    return bool(stop_log and stop_log[-1]["end_ts"] is None)

def track_poll(data):
    with stop_log_lock:
        now = time.time()
        mm = data.get("mm_status")
        st3_fail = bool(data.get("st3_fail"))
        st6_fail = bool(data.get("st6_fail"))

        # ── 1. MM.Data.Status transitions ──
        prev = _tracker["prev_status"]
        if mm is not None and prev is not None and mm != prev:
            old_l = STATUS_MAP.get(prev, f"?{prev}")
            new_l = STATUS_MAP.get(mm, f"?{mm}")
            if prev == 1 and mm != 1:
                if not _has_open_stop():
                    _open_stop(f"{old_l} → {new_l}", "ERROR" if mm == 3 else "WARN")
            elif prev != 1 and mm == 1:
                if _has_open_stop():
                    _close_stop(f"{old_l} → {new_l}")
        if mm is not None:
            _tracker["prev_status"] = mm

        # ── 2. Station fail signals (rising edge) ──
        if st3_fail and not _tracker["prev_st3_fail"]:
            if not _has_open_stop():
                _open_stop("VISION FAIL", "ERROR")
            elif stop_log:
                stop_log[-1]["to_state"] = "VISION FAIL"
        _tracker["prev_st3_fail"] = st3_fail

        if st6_fail and not _tracker["prev_st6_fail"]:
            if not _has_open_stop():
                _open_stop("LASER FAIL", "ERROR")
            elif stop_log:
                stop_log[-1]["to_state"] = "LASER FAIL"
        _tracker["prev_st6_fail"] = st6_fail

        # ── 3. Station states going to ERROR (3) ──
        cur_errors = set()
        for stk in ["st1","st2","st3","st5","st6","st7"]:
            if data.get(f"{stk}_state") == 3:
                cur_errors.add(stk)
        new_errors = cur_errors - _tracker["prev_station_errors"]
        cleared_errors = _tracker["prev_station_errors"] - cur_errors

        if new_errors:
            names = ", ".join(STATION_NAMES.get(s, s).upper() for s in sorted(new_errors))
            reason = f"{names} ERROR"
            if not _has_open_stop():
                _open_stop(reason, "ERROR")
            elif stop_log:
                stop_log[-1]["to_state"] = reason

        if cleared_errors and not cur_errors and _has_open_stop():
            if mm == 1 or (prev is not None and prev == 1):
                _close_stop("Station error cleared")

        _tracker["prev_station_errors"] = cur_errors

# ── OPC-UA ───────────────────────────────────────────────────────────────────
opc_read_errors = {}

def opcua_loop():
    global opc_connected, opc_error
    from asyncua.sync import Client
    poll_count = 0
    while True:
        try:
            print(f"[OPC-UA] Connecting to {PLC_URL}...")
            with state_lock: opc_connected = False; opc_error = "Connecting..."
            with Client(url=PLC_URL) as client:
                print("[OPC-UA] Connected.")
                db_log("OPC-UA Connected", PLC_URL)
                with state_lock: opc_connected = True; opc_error = ""
                nodes_obj = {}
                for k, v in NODES.items():
                    try:
                        nodes_obj[k] = client.get_node(v)
                    except Exception as e:
                        print(f"[OPC-UA] FAILED to get node {k} ({v}): {e}")
                        opc_read_errors[k] = f"get_node failed: {e}"
                print(f"[OPC-UA] Resolved {len(nodes_obj)}/{len(NODES)} nodes")
                while True:
                    data = {}
                    errs = {}
                    for k, node in nodes_obj.items():
                        try:
                            val = node.read_value()
                            data[k] = val
                        except Exception as e:
                            data[k] = None
                            errs[k] = str(e)
                    with state_lock:
                        live_data.update(data)
                        opc_read_errors.update(errs)
                    track_poll(data)
                    db_insert(data)
                    poll_count += 1
                    if poll_count <= 5 or poll_count % 30 == 0:
                        key_vals = {k: data.get(k) for k in ["mm_status","part_count","batch_count","batch_part_count","index_speed"]}
                        print(f"[OPC-UA] poll#{poll_count} key={key_vals}")
                        if errs:
                            print(f"[OPC-UA] read errors: {errs}")
                    time.sleep(POLL_INTERVAL)
        except Exception as e:
            print(f"[OPC-UA] Error: {e}. Retrying in 5s...")
            with state_lock: opc_connected = False; opc_error = str(e)
            db_log("OPC-UA Disconnected", str(e), "ERROR")
            time.sleep(5)

def _build_timeline(shift_dict, shift_active, shift_dur_sec, now):
    if not shift_active or shift_dur_sec <= 0:
        return []
    s_start = shift_dict["start_ts"]
    with stop_log_lock:
        stops = list(stop_log)
    segs = []
    for st in stops:
        s_pct = max(0, min(100, (st["start_ts"] - s_start) / shift_dur_sec * 100))
        end_ts = st["end_ts"] if st["end_ts"] else now
        e_pct = max(0, min(100, (end_ts - s_start) / shift_dur_sec * 100))
        if e_pct > s_pct:
            segs.append({"s": round(s_pct, 2), "e": round(e_pct, 2)})
    return segs

# ── Demo simulator ───────────────────────────────────────────────────────────
def demo_loop():
    """Simulates B&R PLC data — cycles parts through 7 stations, fakes occasional stops."""
    global opc_connected, opc_error
    import random, math

    with state_lock:
        opc_connected = True
        opc_error = "DEMO"

    part_count      = 0
    batch_part_count = 0
    batch_count     = 1
    index_speed     = 6.0
    tick            = 0          # quarter-second ticks
    # station cycle: each part takes ~16 ticks (4 s) to traverse all 7 stations
    CYCLE_TICKS     = 16
    # occasional downtime: pause for ~8 ticks every ~120 ticks
    next_pause_at   = random.randint(80, 150)
    pause_remaining = 0
    mm_status       = 1          # RUNNING

    station_phase   = 0          # 0..CYCLE_TICKS-1

    while True:
        time.sleep(0.25)
        tick += 1

        # ── downtime events ──────────────────────────────────────────────
        if pause_remaining > 0:
            mm_status = 2          # PAUSED
            pause_remaining -= 1
            if pause_remaining == 0:
                mm_status = 1
                next_pause_at = tick + random.randint(80, 160)
        elif tick >= next_pause_at:
            pause_remaining = random.randint(6, 20)
            mm_status = random.choice([2, 3])  # PAUSED or ERROR

        # ── advance index ────────────────────────────────────────────────
        if mm_status == 1:
            station_phase = (station_phase + 1) % CYCLE_TICKS
            if station_phase == 0:
                part_count      += 1
                batch_part_count += 1
                if batch_part_count >= 50:
                    batch_part_count = 0
                    batch_count     += 1

        # ── station states ───────────────────────────────────────────────
        # Each station lights up for 2 ticks in its slot within the cycle
        stations = {}
        for i in range(1, 8):
            slot_start = (i - 1) * 2
            active = mm_status == 1 and (slot_start <= station_phase < slot_start + 2)
            done   = mm_status == 1 and station_phase >= slot_start + 2
            state  = 1 if active else (2 if done else 0)
            # st3 (Vision) and st6 (Laser) add pass/fail signals
            extra  = {}
            if i == 3:
                extra = {"st3_pass": active, "st3_fail": False}
            elif i == 6:
                extra = {"st6_pass": active, "st6_fail": False,
                         "st6_ready": not active, "st6_complete": done}
            stations[f"st{i}_state"] = state
            stations[f"st{i}_part"]  = active or (i < 7 and done and station_phase < (i * 2))
            stations.update(extra)

        psi = round(45 + 10 * math.sin(tick * 0.3), 1) if mm_status == 1 else 0.0
        stations["st4_psi"] = psi
        stations["st4_part"] = mm_status == 1

        data = {
            "mm_status":        mm_status,
            "part_count":       part_count,
            "batch_part_count": batch_part_count,
            "batch_count":      batch_count,
            "index_speed":      index_speed,
            **stations,
        }

        with state_lock:
            live_data.update(data)

        track_poll(data)
        if tick % 4 == 0:      # ~once/second
            db_insert(data)


# ── Flask ────────────────────────────────────────────────────────────────────
app = Flask(__name__)

@app.route("/")
def index():
    return render_template_string(SCOREBOARD_HTML)

@app.route("/detail")
def detail():
    return render_template_string(DETAIL_HTML)

@app.route("/api/live")
def api_live():
    with state_lock:
        d = dict(live_data); conn = opc_connected; err = opc_error
    with shift_lock:
        s = dict(shift)

    now = time.time()
    mm_status = d.get("mm_status")
    if mm_status is None: mm_status = -1
    part_count = d.get("part_count") or 0
    index_speed = d.get("index_speed") or 0

    shift_active = s["active"]

    if shift_active:
        shift_elapsed_sec = now - s["start_ts"]
        shift_duration_sec = s["duration_hrs"] * 3600
        shift_remaining_sec = max(0, shift_duration_sec - shift_elapsed_sec)
        shift_progress = min(1.0, shift_elapsed_sec / shift_duration_sec) if shift_duration_sec > 0 else 0

        shift_actual = part_count - s["start_part_count"]
        shift_target = s["target_parts"]
        target_now = round(shift_target * shift_progress) if shift_target > 0 else 0
        delta = shift_actual - target_now

        # Downtime: count snapshot-seconds where machine wasn't running
        down_rows = db_query("SELECT COUNT(*) as c FROM snapshots WHERE ts>? AND auto_state!=1", (s["start_ts"],))
        run_rows = db_query("SELECT COUNT(*) as c FROM snapshots WHERE ts>? AND auto_state=1", (s["start_ts"],))
        down_sec = down_rows[0]["c"] if down_rows else 0
        run_sec = run_rows[0]["c"] if run_rows else 0

        # PPH from actual throughput (after 30s so we have some data)
        if shift_elapsed_sec > 30 and shift_actual > 0:
            pph = round(shift_actual / (shift_elapsed_sec / 3600), 1)
        else:
            pph = 0

        # Cycle time: average seconds per part from real throughput
        if shift_actual > 0 and run_sec > 0:
            avg_ct = round(run_sec / shift_actual, 1)
        else:
            avg_ct = 0

        efficiency = round((shift_actual / target_now) * 100, 1) if target_now > 0 else 0

        shift_start_dt = datetime.fromtimestamp(s["start_ts"])
        shift_end_dt = shift_start_dt + timedelta(hours=s["duration_hrs"])
    else:
        shift_elapsed_sec = 0; shift_duration_sec = 0; shift_remaining_sec = 0
        shift_progress = 0; shift_actual = 0; shift_target = 0; target_now = 0
        delta = 0; down_sec = 0; run_sec = 0; pph = 0; avg_ct = 0; efficiency = 0
        shift_start_dt = None; shift_end_dt = None

    return jsonify({
        "ts": datetime.now().strftime("%H:%M:%S"),
        "opc_connected": conn, "opc_error": err,
        "mm_status": mm_status,
        "machine_status": STATUS_MAP.get(mm_status, "NO DATA") if mm_status >= 0 else "WAITING",
        "part_count": part_count,
        "batch_count": d.get("batch_count") or 0,
        "batch_part_count": d.get("batch_part_count") or 0,
        "index_speed": index_speed,
        "pph": pph,
        "avg_cycle_time": avg_ct,

        "shift_active": shift_active,
        "shift_start": shift_start_dt.strftime("%I:%M %p") if shift_start_dt else "--",
        "shift_end": shift_end_dt.strftime("%I:%M %p") if shift_end_dt else "--",
        "shift_duration_hrs": s["duration_hrs"],
        "shift_elapsed_sec": int(shift_elapsed_sec),
        "shift_remaining_sec": int(shift_remaining_sec),
        "shift_progress": round(shift_progress * 100, 1),
        "shift_target": shift_target,
        "shift_target_now": target_now,
        "shift_actual": shift_actual,
        "shift_delta": delta,
        "shift_efficiency": efficiency,
        "shift_down_sec": down_sec,
        "shift_run_sec": run_sec,
        "shift_ended": (shift_elapsed_sec >= shift_duration_sec) if shift_active else False,

        "stations": {f"st{i}": {"state": d.get(f"st{i}_state") or 0,
                                 "part": bool(d.get(f"st{i}_part"))} for i in range(1,8)},
        "timeline": _build_timeline(s, shift_active, shift_duration_sec, now),
    })

@app.route("/api/shift/start", methods=["POST"])
def api_shift_start():
    body = request.get_json(force=True)
    dur = float(body.get("duration", 2))
    target = int(body.get("target", 0))
    with state_lock:
        pc = live_data.get("part_count") or 0
    start_shift(dur, target, pc)
    return jsonify({"ok": True})

@app.route("/api/debug")
def api_debug():
    with state_lock:
        d = dict(live_data); conn = opc_connected; err = opc_error
        errs = dict(opc_read_errors)
    return jsonify({
        "opc_connected": conn, "opc_error": err,
        "raw_values": {k: repr(v) for k, v in d.items()},
        "read_errors": errs,
        "node_ids": NODES,
    })

@app.route("/api/andon")
def api_andon():
    with shift_lock: s = shift["start_ts"]
    rows = db_query("SELECT ts,event,detail,level FROM andon_events WHERE ts>? ORDER BY ts DESC LIMIT 30", (s,))
    for r in rows: r["ts"] = datetime.fromtimestamp(r["ts"]).strftime("%H:%M:%S")
    return jsonify(rows)

@app.route("/api/stops")
def api_stops():
    with stop_log_lock:
        entries = list(stop_log)
    now = time.time()
    result = []
    for e in entries:
        dur = e["duration_sec"] if e["end_ts"] else round(now - e["start_ts"], 1)
        result.append({
            "start": datetime.fromtimestamp(e["start_ts"]).strftime("%I:%M:%S %p"),
            "end": datetime.fromtimestamp(e["end_ts"]).strftime("%I:%M:%S %p") if e["end_ts"] else "ONGOING",
            "duration_sec": dur,
            "duration_fmt": f"{int(dur//60)}m {int(dur%60)}s" if dur >= 60 else f"{int(dur)}s",
            "state": e["to_state"],
            "ongoing": e["end_ts"] is None,
        })
    return jsonify(result)


# ═══════════════════════════════════════════════════════════════════════════════
# SCOREBOARD — Manager's productivity view
# ═══════════════════════════════════════════════════════════════════════════════
SCOREBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NOVO Productivity Tracker — CP19-0304</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#111;--g:#22c55e;--r:#ef4444;--y:#eab308;--m:#6b7280;--w:#f5f5f5;--s:#1a1a1a;--b:#333}
body{background:var(--bg);color:var(--w);font-family:'Segoe UI',system-ui,sans-serif;min-height:100vh;display:flex;flex-direction:column}

/* Header */
.hdr{display:flex;justify-content:space-between;align-items:center;padding:8px 20px;border-bottom:1px solid var(--b);background:var(--s)}
.hdr-l{display:flex;align-items:center;gap:12px}
.brand{font-size:15px;font-weight:700}.brand span{color:#3b82f6}
.tag{font-size:10px;color:var(--m);font-family:monospace;background:#222;padding:2px 6px;border-radius:3px;border:1px solid var(--b)}
.hdr-r{display:flex;align-items:center;gap:12px}
.clk{font-family:monospace;font-size:13px;color:var(--m)}
.opc{font-size:10px;padding:2px 8px;border-radius:10px;display:flex;align-items:center;gap:4px}
.opc.on{color:var(--g);border:1px solid #166534}.opc.off{color:var(--r);border:1px solid #7f1d1d}
.opc-d{width:5px;height:5px;border-radius:50%;background:currentColor}
.nav{background:#222;border:1px solid var(--b);color:var(--m);padding:4px 12px;border-radius:5px;font-size:11px;text-decoration:none}
.nav:hover{background:#333;color:var(--w)}

/* Status bar */
.sts{padding:8px 20px;font-size:14px;font-weight:700;display:flex;justify-content:space-between;align-items:center}
.sts.running{background:#14532d;color:var(--g)}
.sts.idle{background:var(--s);color:var(--m)}
.sts.paused{background:#422006;color:var(--y)}
.sts.error{background:#450a0a;color:var(--r)}
.sts .el{font-family:monospace;font-weight:400;font-size:13px}

/* Alarm */
.alm{background:#450a0a;color:var(--r);padding:6px 20px;font-size:12px;font-weight:600;display:none}
.alm.show{display:block}

/* Shift info bar */
.shift-bar{display:flex;justify-content:space-between;align-items:center;padding:6px 20px;background:#1a1a2e;border-bottom:1px solid #2a2a4a;font-size:12px;color:#a0a0c0}
.shift-bar strong{color:var(--w);font-size:13px}

/* Progress track — time-synced strip */
.prog-wrap{padding:0 20px;background:var(--s);border-bottom:1px solid var(--b)}
.prog-track{height:8px;background:#333;border-radius:4px;overflow:hidden;margin:8px 0;position:relative}
.prog-pos{position:absolute;top:0;right:0;height:100%;background:rgba(0,0,0,.6);transition:width .5s;border-radius:0 4px 4px 0}
.prog-labels{display:flex;justify-content:space-between;font-size:10px;color:var(--m);padding-bottom:6px}

/* Big numbers */
.bigs{flex:1;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;min-height:0}
.big-half{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:20px 10px}
.big-num{font-size:clamp(56px,11vw,130px);font-weight:800;line-height:1;font-variant-numeric:tabular-nums}
.big-lbl{font-size:14px;color:var(--m);margin-top:6px;text-transform:uppercase;letter-spacing:.5px;text-align:center}
.big-sub{font-size:20px;font-weight:600;margin-top:4px}
.divider{width:1px;background:var(--b);align-self:stretch}

/* Delta badge */
.delta{font-size:clamp(18px,3vw,28px);font-weight:700;padding:6px 16px;border-radius:8px;margin-top:8px;display:inline-block}
.delta.ahead{background:#14532d;color:var(--g)}
.delta.behind{background:#450a0a;color:var(--r)}
.delta.on-track{background:#1a1a2e;color:#60a5fa}

/* Bottom metrics */
.bot{display:grid;grid-template-columns:repeat(5,1fr);border-top:1px solid var(--b)}
.bot-c{text-align:center;padding:14px 8px;border-right:1px solid var(--b)}
.bot-c:last-child{border-right:none}
.bot-v{font-size:clamp(18px,3vw,30px);font-weight:700;font-family:monospace}
.bot-l{font-size:11px;color:var(--m);margin-top:3px;text-transform:uppercase;letter-spacing:.3px}

/* Stop log */
.stop-panel{border-top:1px solid var(--b);background:var(--s);max-height:180px;overflow-y:auto}
.stop-hdr{display:flex;justify-content:space-between;align-items:center;padding:8px 20px;border-bottom:1px solid var(--b)}
.stop-hdr-l{font-size:11px;font-weight:600;color:var(--m);text-transform:uppercase;letter-spacing:.5px}
.stop-cnt{font-size:11px;color:var(--r);font-weight:700}
.stop-list{font-size:12px}
.stop-row{display:grid;grid-template-columns:90px 90px 70px 90px 1fr;padding:5px 20px;border-bottom:1px solid #222;align-items:center}
.stop-row.ongoing{background:#1a0a0a}
.stop-time{font-family:monospace;font-size:11px;color:var(--m)}
.stop-dur{font-family:monospace;font-size:12px;font-weight:700;color:var(--y)}
.stop-dur.ongoing{color:var(--r);animation:pulse 1.5s infinite}
.stop-state{font-size:10px;padding:2px 6px;border-radius:3px;font-weight:600;display:inline-block}
.stop-state.paused{background:#422006;color:var(--y)}
.stop-state.error{background:#450a0a;color:var(--r)}
.stop-state.idle{background:#1a1a1a;color:var(--m)}
.stop-empty{padding:14px 20px;text-align:center;color:#444;font-size:12px}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}

/* Shift setup */
.setup-row{display:flex;justify-content:center;gap:10px;padding:10px;border-top:1px solid var(--b);align-items:center;flex-wrap:wrap}
.setup-row label{font-size:12px;color:var(--m)}
.setup-row input{background:#222;border:1px solid var(--b);color:var(--w);padding:5px 10px;border-radius:5px;width:80px;font-size:13px;font-family:monospace;text-align:center}
.shift-btn{padding:7px 20px;border-radius:6px;font-size:12px;font-weight:600;cursor:pointer;border:none}
.shift-btn.go{background:#1e3a5f;border:1px solid #2563eb;color:#93c5fd}
.shift-btn.go:hover{background:#1e40af;color:white}
</style>
</head><body>

<div class="hdr">
  <div class="hdr-l"><div class="brand">NOVO <span>Productivity Tracker</span></div><div class="tag">CP19-0304</div></div>
  <div class="hdr-r">
    <span class="clk" id="clk">--:--:--</span>
    <div class="opc off" id="opc"><div class="opc-d"></div><span id="opcT">--</span></div>
    <a href="/detail" class="nav">Station Detail &rarr;</a>
  </div>
</div>

<div class="sts idle" id="sts">
  <span id="stsT">WAITING FOR PLC</span>
  <span class="el" id="stsEl"></span>
</div>

<div class="shift-bar">
  <span>Shift: <strong id="shStart">--</strong> &rarr; <strong id="shEnd">--</strong></span>
  <span>Duration: <strong id="shDur">--</strong></span>
  <span>Remaining: <strong id="shRem">--</strong></span>
</div>

<div class="prog-wrap">
  <div class="prog-track" id="progTrack"><div class="prog-pos" id="progPos"></div></div>
  <div class="prog-labels"><span>Shift start</span><span id="progPct">0%</span><span>Shift end</span></div>
</div>

<div class="bigs">
  <div class="big-half">
    <div class="big-num" id="targetNow" style="color:var(--m)">—</div>
    <div class="big-lbl">Plan (right now)</div>
    <div class="big-sub" style="color:var(--m)" id="targetEnd">Shift plan: —</div>
  </div>
  <div class="divider"></div>
  <div class="big-half">
    <div class="big-num" id="actual" style="color:var(--w)">—</div>
    <div class="big-lbl">Actual (this shift)</div>
    <div class="delta on-track" id="deltaB">—</div>
  </div>
</div>

<div class="bot">
  <div class="bot-c">
    <div class="bot-v" id="effV">—</div>
    <div class="bot-l">Efficiency</div>
  </div>
  <div class="bot-c">
    <div class="bot-v" id="pphV">—</div>
    <div class="bot-l">Parts / Hour</div>
  </div>
  <div class="bot-c">
    <div class="bot-v" id="ctV">—</div>
    <div class="bot-l">Cycle Time</div>
  </div>
  <div class="bot-c">
    <div class="bot-v" id="downV">—</div>
    <div class="bot-l">Downtime</div>
  </div>
  <div class="bot-c">
    <div class="bot-v" id="batchV">—</div>
    <div class="bot-l">Batch</div>
  </div>
</div>

<div class="stop-panel" id="stopPanel">
  <div class="stop-hdr">
    <span class="stop-hdr-l">Pause / Stop Log (This Shift)</span>
    <span class="stop-cnt" id="stopCnt">0 stops</span>
  </div>
  <div class="stop-list" id="stopList">
    <div class="stop-empty">No stops recorded this shift</div>
  </div>
</div>

<div class="setup-row">
  <label>Shift Duration (hrs):</label>
  <input type="number" id="inDur" value="2" step="0.5" min="0.5" max="12">
  <label>Shift Target (parts):</label>
  <input type="number" id="inTarget" value="200" step="1" min="1">
  <button class="shift-btn go" onclick="startShift()">Start / Restart Shift</button>
</div>

<script>
function fmt(s){if(s<0)s=0;const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),ss=Math.floor(s%60);return h+':'+String(m).padStart(2,'0')+':'+String(ss).padStart(2,'0')}
function txt(id,v){const e=document.getElementById(id);if(e)e.textContent=v}
const SC={'-1':'idle',0:'idle',1:'running',2:'paused',3:'error',4:'idle'};
const ST={'-1':'WAITING FOR PLC',0:'IDLE',1:'RUNNING',2:'PAUSED',3:'ERROR',4:'END OF JOB'};

async function poll(){
  try{
    const r=await fetch('/api/live');const d=await r.json();
    txt('clk',d.ts);

    // OPC connection indicator
    const o=document.getElementById('opc');o.className='opc '+(d.opc_connected?'on':'off');
    txt('opcT',d.opc_connected?'LIVE':d.opc_error||'OFF');

    // Machine status bar — use mm_status
    const ms=String(d.mm_status);
    const sb=document.getElementById('sts');sb.className='sts '+(SC[ms]||'idle');
    txt('stsT',ST[ms]||d.machine_status);

    if(d.shift_active){
      txt('stsEl',fmt(d.shift_elapsed_sec));
      txt('shStart',d.shift_start);
      txt('shEnd',d.shift_end);
      txt('shDur',d.shift_duration_hrs+'h');
      txt('shRem',fmt(d.shift_remaining_sec));

      // Progress bar — time-synced colored strip
      const pt=document.getElementById('progTrack');
      const pct=d.shift_progress;
      let grad='var(--g)';
      if(d.timeline&&d.timeline.length){
        const stops=[];
        stops.push('var(--g) 0%');
        for(const seg of d.timeline){
          stops.push('var(--g) '+seg.s+'%');
          stops.push('var(--r) '+seg.s+'%');
          stops.push('var(--r) '+seg.e+'%');
          stops.push('var(--g) '+seg.e+'%');
        }
        stops.push('var(--g) 100%');
        grad='linear-gradient(to right,'+stops.join(',')+')';
      }
      pt.style.background=grad;
      document.getElementById('progPos').style.width=(100-pct)+'%';
      txt('progPct',d.shift_progress+'%');

      // Big numbers
      txt('targetNow',d.shift_target_now.toLocaleString());
      txt('targetEnd','Shift plan: '+d.shift_target.toLocaleString());
      txt('actual',d.shift_actual.toLocaleString());

      // Delta
      const db=document.getElementById('deltaB');
      const delta=d.shift_delta;
      if(delta>0){db.textContent='+'+delta+' ahead';db.className='delta ahead'}
      else if(delta<0){db.textContent=delta+' behind';db.className='delta behind'}
      else{db.textContent='On track';db.className='delta on-track'}

      // Bottom metrics
      const ef=document.getElementById('effV');
      ef.textContent=d.shift_efficiency+'%';
      ef.style.color=d.shift_efficiency>=100?'var(--g)':d.shift_efficiency>=85?'var(--y)':'var(--r)';
      txt('pphV',d.pph);
      txt('ctV',d.avg_cycle_time?d.avg_cycle_time+'s':'--');
      txt('downV',fmt(d.shift_down_sec));
      txt('batchV',d.batch_part_count);
    }else{
      txt('stsEl','');
      txt('shStart','--');txt('shEnd','--');txt('shDur','--');txt('shRem','--');
      txt('progPct','0%');
      txt('targetNow','--');txt('targetEnd','Click Start Shift');
      document.getElementById('progTrack').style.background='#333';
      document.getElementById('progPos').style.width='0%';
      txt('actual',d.part_count.toLocaleString());
      const db=document.getElementById('deltaB');
      db.textContent='Total count';db.className='delta on-track';
      txt('effV','--');txt('pphV','--');txt('ctV','--');txt('downV','--');
      txt('batchV',d.batch_part_count);
    }
  }catch(e){console.error(e)}
}

async function startShift(){
  const dur=parseFloat(document.getElementById('inDur').value)||2;
  const target=parseInt(document.getElementById('inTarget').value)||0;
  if(target<1){alert('Enter a shift target > 0');return}
  if(!confirm('Start new shift?\nDuration: '+dur+'h\nTarget: '+target+' parts')) return;
  await fetch('/api/shift/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({duration:dur,target:target})});
}

async function pollStops(){
  try{
    const r=await fetch('/api/stops');const stops=await r.json();
    const cnt=document.getElementById('stopCnt');
    const list=document.getElementById('stopList');
    cnt.textContent=stops.length+' stop'+(stops.length!==1?'s':'');
    if(!stops.length){list.innerHTML='<div class="stop-empty">No stops recorded this shift</div>';return}
    let h='<div class="stop-row" style="color:var(--m);font-size:10px;font-weight:600;text-transform:uppercase;border-bottom:1px solid #333"><span>Started</span><span>Ended</span><span>Duration</span><span>State</span><span></span></div>';
    for(const s of stops.reverse()){
      const sl=s.state.toLowerCase();const sc=sl.includes('error')||sl.includes('fail')?'error':sl.includes('pause')?'paused':'idle';
      const oc=s.ongoing?' ongoing':'';
      h+='<div class="stop-row'+oc+'">';
      h+='<span class="stop-time">'+s.start+'</span>';
      h+='<span class="stop-time">'+(s.ongoing?'<span style="color:var(--r);font-weight:700">ONGOING</span>':s.end)+'</span>';
      h+='<span class="stop-dur'+oc+'">'+s.duration_fmt+'</span>';
      h+='<span><span class="stop-state '+sc+'">'+s.state+'</span></span>';
      h+='<span></span></div>';
    }
    list.innerHTML=h;
  }catch(e){}
}

setInterval(poll,1000);setInterval(pollStops,1000);poll();pollStops();
</script>
</body></html>"""


# ═══════════════════════════════════════════════════════════════════════════════
# DETAIL — Station view (for engineers, linked from scoreboard)
# ═══════════════════════════════════════════════════════════════════════════════
DETAIL_HTML = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MCC Station Detail — CP19-0304</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#0d1117;--s:#161b22;--s2:#1c2330;--b:#30363d;--t:#e6edf3;--m:#7d8590;--g:#3fb950;--r:#f85149;--y:#e3b341;--bl:#388bfd}
body{background:var(--bg);color:var(--t);font-family:'Segoe UI',system-ui,sans-serif;font-size:14px}
.hdr{background:var(--s);border-bottom:1px solid var(--b);padding:10px 20px;display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:100}
.hdr-l{display:flex;align-items:center;gap:12px}
.brand{font-size:15px;font-weight:700}.brand span{color:var(--bl)}
.tag{font-size:10px;color:var(--m);font-family:monospace;background:var(--s2);padding:2px 6px;border-radius:3px;border:1px solid var(--b)}
.hdr-r{display:flex;align-items:center;gap:12px}
.clk{font-size:13px;color:var(--m);font-family:monospace}
.opc{font-size:10px;padding:2px 8px;border-radius:10px;display:flex;align-items:center;gap:4px;border:1px solid var(--b)}
.opc.on{color:var(--g);border-color:#166534}.opc.off{color:var(--r);border-color:#7f1d1d}
.opc-d{width:5px;height:5px;border-radius:50%;background:currentColor}
.nav{background:var(--s2);border:1px solid var(--b);color:var(--m);padding:4px 12px;border-radius:5px;font-size:11px;text-decoration:none}
.nav:hover{background:#333;color:var(--t)}
.main{padding:16px 20px;display:grid;gap:14px}
.panel{background:var(--s);border:1px solid var(--b);border-radius:8px;padding:14px}
.ptitle{font-size:11px;font-weight:600;color:var(--m);text-transform:uppercase;letter-spacing:.7px;margin-bottom:12px}
.stgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
@media(max-width:800px){.stgrid{grid-template-columns:repeat(2,1fr)}}
.st{background:var(--s2);border:1px solid var(--b);border-radius:6px;padding:10px;position:relative}
.st.p{border-color:var(--g);background:#0c1e12}.st.f{border-color:var(--r);background:#1f0a0a}
.st.wide{grid-column:span 2}
.stn{font-size:9px;color:var(--m);font-family:monospace}.stname{font-size:11px;font-weight:600;margin:3px 0 6px}
.stb{display:inline-flex;align-items:center;gap:3px;font-size:10px;padding:2px 6px;border-radius:3px;font-weight:500}
.sb0{background:rgba(125,133,144,.12);color:var(--m)}.sb1{background:rgba(63,185,80,.12);color:var(--g)}.sb2{background:rgba(248,81,73,.12);color:var(--r)}
.bd{width:4px;height:4px;border-radius:50%;background:currentColor}
.pp{font-size:9px;color:var(--m);display:flex;align-items:center;gap:3px;margin-top:4px}
.ppd{width:6px;height:6px;border-radius:50%;background:var(--b);border:1px solid var(--m)}
.ppd.on{background:var(--y);border-color:var(--y)}
.sti{position:absolute;top:6px;right:6px;font-size:12px}
.alog{background:var(--s);border:1px solid var(--b);border-radius:8px;overflow:hidden}
.alog-h{padding:10px 14px;border-bottom:1px solid var(--b);font-size:11px;font-weight:600;color:var(--m);text-transform:uppercase;letter-spacing:.5px}
.alog-list{max-height:200px;overflow-y:auto}
.ai{padding:7px 14px;border-bottom:1px solid rgba(48,54,61,.4);display:flex;gap:8px;font-size:11px}
.asev{font-size:9px;padding:1px 4px;border-radius:2px;font-weight:700;flex-shrink:0}
.asev.error{background:#dc2626;color:white}.asev.info{background:#2563eb;color:white}
.ats{font-size:9px;color:var(--m);font-family:monospace;margin-top:1px}
</style></head><body>
<div class="hdr">
  <div class="hdr-l"><div class="brand">NOVO <span>Productivity Tracker</span></div><div class="tag">STATION DETAIL</div></div>
  <div class="hdr-r">
    <span class="clk" id="clk">--:--:--</span>
    <div class="opc off" id="opc"><div class="opc-d"></div><span id="opcT">--</span></div>
    <a href="/" class="nav">&larr; Scoreboard</a>
  </div>
</div>
<div class="main">
  <div class="panel">
    <div class="ptitle">7-Station Rotary Indexer · Live</div>
    <div class="stgrid" id="sg"></div>
  </div>
  <div class="alog">
    <div class="alog-h">Event Log (This Shift)</div>
    <div class="alog-list" id="alogL"><div style="padding:16px;text-align:center;color:var(--m);font-size:12px">Waiting...</div></div>
  </div>
</div>
<script>
const NAMES=['Loading','Positioning','Vision Test','Pressure Test','Pre-Laser','Laser Marking','Post-Laser'];
const SS={0:{c:'',b:'sb0',l:'IDLE',i:''},1:{c:'p',b:'sb1',l:'PASS',i:'&#10004;'},2:{c:'f',b:'sb2',l:'FAIL',i:'&#10008;'}};
function txt(id,v){const e=document.getElementById(id);if(e)e.textContent=v}
function buildStations(stations){
  const g=document.getElementById('sg');
  let h='';
  for(let i=1;i<=7;i++){
    const s=stations['st'+i];const info=SS[s.state]||SS[0];
    const wide=i===7?' wide':'';
    h+='<div class="st '+info.c+wide+'">';
    h+='<div class="stn">ST'+i+'</div><div class="stname">'+NAMES[i-1]+'</div>';
    h+='<div class="stb '+info.b+'"><div class="bd"></div>'+info.l+'</div>';
    h+='<div class="pp"><div class="ppd'+(s.part?' on':'')+'"></div>'+(s.part?'Part Present':'No Part')+'</div>';
    h+='<div class="sti">'+info.i+'</div></div>';
  }
  g.innerHTML=h;
}
async function poll(){
  try{
    const r=await fetch('/api/live');const d=await r.json();
    txt('clk',d.ts);
    const o=document.getElementById('opc');o.className='opc '+(d.opc_connected?'on':'off');
    txt('opcT',d.opc_connected?'LIVE':'OFF');
    buildStations(d.stations);
  }catch(e){}
}
async function pollAndon(){
  try{
    const r=await fetch('/api/andon');const rows=await r.json();
    const l=document.getElementById('alogL');
    if(!rows.length){l.innerHTML='<div style="padding:14px;text-align:center;color:var(--m);font-size:12px">No events this shift</div>';return}
    l.innerHTML=rows.map(r=>'<div class="ai"><span class="asev '+(r.level==='ERROR'||r.level==='CRITICAL'?'error':'info')+'">'+r.level+'</span><div><div>'+r.event+(r.detail?' — '+r.detail:'')+'</div><div class="ats">'+r.ts+'</div></div></div>').join('');
  }catch(e){}
}
setInterval(poll,1000);setInterval(pollAndon,3000);poll();pollAndon();
</script></body></html>"""


# ── Main ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 52)
    print("  MCC Production Dashboard — CP19-0304")
    print("=" * 52)
    init_db()
    db_log("System Start", "LIVE mode" if args.live else "Standby")

    if args.demo:
        print("[DEMO]  Simulated PLC data — no OPC-UA needed")
        threading.Thread(target=demo_loop, daemon=True).start()
    elif args.live:
        print(f"[OPC-UA] {PLC_URL}")
        threading.Thread(target=opcua_loop, daemon=True).start()
    else:
        print("[WARN] No --live or --demo flag. Pass --demo to simulate.")

    print(f"[HTTP]  http://localhost:5000")
    print(f"[HTTP]  http://localhost:5000/detail")
    print("=" * 52)

    import webbrowser
    threading.Timer(1.5, lambda: webbrowser.open("http://localhost:5000")).start()
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
