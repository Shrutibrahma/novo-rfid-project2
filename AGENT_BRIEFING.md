# NOVO PRECISION — AI Agent Briefing
> Hand this file to your AI agent. Everything it needs to know is here.

---

## What This Project Is

A production intelligence dashboard for a **7-station rotary indexer test-and-mark workstation**
built by iAutomation (project CP19-0304) and controlled by a **B&R PLC**.

The Python app (`novo_intelligence.py`) connects to the PLC via **OPC-UA**, logs data to SQLite,
runs ML analysis, and serves a live web dashboard at `http://localhost:5000`.

---

## Machine Layout — 7 Stations (Rotary Indexer)

| # | Station      | Function                                  |
|---|--------------|-------------------------------------------|
| 1 | Loading      | Part loaded onto fixture                  |
| 2 | Positioning  | Part aligned/located                      |
| 3 | Vision       | Keyence camera — pass/fail inspection     |
| 4 | Pressure     | Leak/pressure test (PSI + flow)           |
| 5 | Pre-Laser    | Staging before laser                      |
| 6 | Laser Mark   | Laser engraving/marking                   |
| 7 | Post-Laser   | Unload / final check                      |

---

## PLC Details

| Field            | Value                              |
|------------------|------------------------------------|
| Brand            | B&R Automation                     |
| Software         | Automation Studio 4.12             |
| PLC IP           | 192.168.150.2                      |
| OPC-UA Port      | 4840                               |
| OPC-UA URL       | opc.tcp://192.168.150.2:4840       |
| Namespace        | ns=6                               |
| Node format (globals) | ns=6;s=::AsGlobalPV:<varname> |
| Node format (tasks)   | ns=6;s=::<taskname>:<varname> |
| Project path     | C:\projects\MCC_051426             |
| Config           | XVGA_Standard / 5PPC2100_BY01_000  |

---

## Key OPC-UA Variables (from OpcUaMap.uad)

```
MM.Data.TotalPartCount       → total parts produced
MM.Data.BatchPartCount       → parts in current batch
MM.Data.BatchCount           → completed batches
MM.Data.Status               → 0=IDLE 1=RUNNING 2=PAUSED 3=ERROR 4=END_OF_JOB

Station.PressureTest.Inputs.PSILevel        → INT, pressure reading
Station.PressureTest.Inputs.InletFlowLevel  → INT, inlet flow
Station.PressureTest.Inputs.OutletFlowLevel → INT, outlet flow
Station.PressureTest.Inputs.PartPresent     → BOOL

Station.VisionTest.Inputs.Pass   → BOOL
Station.VisionTest.Inputs.Fail   → BOOL
Station.VisionTest.State         → USINT (0=IDLE 1=PASS 2=FAIL)

Station.Laser.Inputs.Pass        → BOOL
Station.Laser.Inputs.Fail        → BOOL
Station.Laser.Inputs.Ready       → BOOL
Station.Laser.Inputs.Complete    → BOOL
Station.Laser.State              → USINT

Station.Loading.State            → USINT
Station.Positioning.State        → USINT
Station.PreLaser.State           → USINT
Station.PostLaser.State          → USINT

SystemSettings.Parameters.IndexSpeed  → REAL, rotary indexer speed %

mm.cycletime   → REAL, seconds per cycle  (task variable)
mm.AutoState   → USINT                    (task variable)

alarmmgr.AlarmBits[0..399]  → BOOL array (task variable)
```

---

## File Structure

```
novo/
├── novo_intelligence.py   ← MAIN APP (Flask + OPC-UA + SQLite + ML)
├── requirements.txt       ← pip dependencies
├── run_demo.bat           ← Start in demo mode (no PLC needed)
├── run_live.bat           ← Start in live mode (PLC @ 192.168.150.2)
├── setup_new_pc.bat       ← First-time setup on a new PC
├── AGENT_BRIEFING.md      ← This file
└── novo_historian.db      ← Auto-created SQLite database at runtime
```

---

## How to Run

### First time on a new PC:
1. Install Python 3.11+ from https://python.org — CHECK "Add to PATH"
2. Double-click `setup_new_pc.bat`
3. Then run `run_demo.bat` or `run_live.bat`

### Demo mode (no PLC):
```
run_demo.bat
```
Simulates realistic PLC data with drift and random faults. Browser opens automatically.

### Live mode (PLC connected):
```
run_live.bat
```
Connects to `opc.tcp://192.168.150.2:4840`. PC must be on same network as PLC (192.168.150.x).

---

## Software Requirements (new PC)

| Software    | Version    | Where to get                      |
|-------------|------------|-----------------------------------|
| Python      | 3.11+      | https://python.org/downloads      |
| pip packages| auto       | installed by setup_new_pc.bat     |
| flask       | >=3.0.0    | auto                              |
| numpy       | >=1.26.0   | auto                              |
| scikit-learn| >=1.4.0    | auto                              |
| asyncua     | >=1.1.0    | auto (OPC-UA client)              |

No other software needed. No B&R software. No PLC tools. Just Python.

---

## Dashboard API Endpoints

| Endpoint          | Returns                                              |
|-------------------|------------------------------------------------------|
| GET /             | Full HTML dashboard                                  |
| GET /api/live     | Latest PLC values + OEE + ML results (JSON)         |
| GET /api/history  | Last 2 min of PSI, flow, cycle time trends (JSON)   |
| GET /api/cycles   | Last 100 cycle records from SQLite (JSON)            |
| GET /api/andon    | Last 50 andon/alarm events from SQLite (JSON)        |
| GET /api/oee_history | Per-minute OEE history for shift (JSON)           |

---

## SQLite Database Schema

**snapshots** — 1 row per second
```sql
ts, total_parts, batch_parts, batch_count, machine_status,
psi_level, inlet_flow, outlet_flow, vision_pass, vision_fail,
laser_pass, laser_fail, cycle_time, index_speed, alarms
```

**cycles** — 1 row per completed part
```sql
ts, cycle_time, psi_level, inlet_flow, outlet_flow,
vision_result, laser_result, good_part
```

**andon_events** — faults / alerts / connection events
```sql
ts, event, detail, level   (level = INFO / WARN / CRITICAL)
```

---

## ML Features (built in, no config needed)

| Feature              | Method                        | Trigger         |
|----------------------|-------------------------------|-----------------|
| Anomaly detection    | Rolling z-score on PSI        | Every 10 parts  |
| Failure prediction   | Logistic regression (sklearn) | Every 10 parts  |
| Quality drift        | Sliding window pass rate      | Every 10 parts  |
| Shift forecast       | Monte Carlo (1000 sims)       | Every 10 parts  |
| MTBF degradation     | Average fault gap history     | Every 10 parts  |
| Bottleneck ID        | Heuristic on fail + CT data   | Every 10 parts  |

---

## OEE Calculation

```
Availability  = running_seconds / total_shift_seconds
Performance   = takt_time / actual_cycle_time  (capped at 100%)
Quality       = good_parts / total_parts
OEE           = Availability × Performance × Quality
TEEP          = OEE × (shift_elapsed / 24h)

Takt Time     = (8 hrs × 3600) / 800 parts = 36 seconds
Shift Target  = 800 parts per 8-hour shift
```

---

## Known Variable Notes

- `MM.Data.*` appears under GlobalVariables in the UAD but `MM` is declared in the `mm` task.
  OPC-UA node path `ns=6;s=::AsGlobalPV:MM.Data.Status` is correct per B&R convention.
- `alarmmgr.AlarmBits` is a task variable → node: `ns=6;s=::alarmmgr:AlarmBits[0]`
- `Station.*` variables are global structs → node: `ns=6;s=::AsGlobalPV:Station.PressureTest.Inputs.PSILevel`
- All type definitions are in `C:\projects\MCC_051426\Logical\Main\Stations\Stations.typ`

---

## If You Need to Extend This

- Add more OPC-UA nodes → add to `NODES` dict at top of `novo_intelligence.py`
- Change shift target → edit `SHIFT_TARGET` constant (default: 800 parts)
- Change shift hours → edit `SHIFT_HRS` constant (default: 8.0)
- Change poll rate → edit `POLL_INTERVAL` (default: 1.0 second)
- Add new API endpoint → add `@app.route(...)` function
- Add new ML model → add to `_run_ml()` function, update `ml_state` dict
- Frontend changes → edit `HTML_DASHBOARD` string inside `novo_intelligence.py`

---

## Context: How This Was Built

This was developed by reading the actual B&R Automation Studio project files:
- `MCC_051426/Logical/Global.var` — global variable declarations
- `MCC_051426/Logical/Global.typ` — type definitions
- `MCC_051426/Logical/Main/Stations/Stations.typ` — all 7 station structs
- `MCC_051426/Logical/Alarms/alarmmgr/alarmmgr.var` — alarm array
- `MCC_051426/Logical/Main/mm/Variables.var` — mm task variables
- `MCC_051426/Physical/.../OpcUaMap.uad` — confirmed OPC-UA is enabled, exact node tree

The PLC was configured for OPC-UA by the integrator (iAutomation) and confirmed working.
